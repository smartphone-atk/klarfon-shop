/**
 * The real Wix calls behind WixApi (ADR 0030). Function and field names checked
 * against the published type definitions of the pinned packages on 2026-11-09.
 * Every call runs on the server with Wix visitor tokens; a browser's tokens live only
 * in an httpOnly cookie and are renewed by the SDK.
 */
import * as categories from '@wix/auto_sdk_categories_categories'
import * as currentCart from '@wix/auto_sdk_ecom_current-cart'
import * as submissions from '@wix/auto_sdk_forms_submissions'
import * as redirects from '@wix/auto_sdk_redirects_redirects'
import * as productsV3 from '@wix/auto_sdk_stores_products-v-3'
import { createClient, OAuthStrategy, type Tokens } from '@wix/sdk'

import { lineIdFor, type WixCart } from './cart.ts'
import { buildCatalog, type Catalog, type WixCategory, type WixProduct } from './catalog.ts'
import type { WixApi } from './handler.ts'

// Wix Stores' fixed app ID for cart lines (Catalog V3 e-commerce integration).
const STORES_APP_ID = '215238eb-22a5-4c36-9e7b-e7c08025e04e'
const STORES_TREE = { appNamespace: '@wix/stores' }
const PAGE_LIMIT = 100
const MAX_PAGES = 50 // 5,000 products; far beyond what one process should hold
const CATALOG_TTL_MS = 60_000

const MODULES = { productsV3, categories, currentCart, redirects, submissions }

function client(clientId: string, tokens?: Tokens) {
  return createClient({ modules: MODULES, auth: OAuthStrategy({ clientId, tokens }) })
}
type Client = ReturnType<typeof client>

async function allProducts(wix: Client): Promise<WixProduct[]> {
  const found: WixProduct[] = []
  let cursor: string | null | undefined
  for (let page = 0; page < MAX_PAGES; page++) {
    const res = await wix.productsV3.searchProducts(
      cursor ? { cursorPaging: { cursor, limit: PAGE_LIMIT } } : { cursorPaging: { limit: PAGE_LIMIT } },
      { fields: ['PLAIN_DESCRIPTION', 'MEDIA_ITEMS_INFO', 'DIRECT_CATEGORIES_INFO'] },
    )
    found.push(...(res.products as WixProduct[]))
    cursor = res.pagingMetadata?.cursors?.next
    if (!cursor) break
  }
  return found
}

async function allCategories(wix: Client): Promise<WixCategory[]> {
  const found: WixCategory[] = []
  let cursor: string | null | undefined
  for (let page = 0; page < MAX_PAGES; page++) {
    // treeReference only in the first request, the cursor afterwards (SDK docs).
    const res = cursor
      ? await wix.categories.searchCategories({ cursorPaging: { cursor, limit: PAGE_LIMIT } }, { treeReference: STORES_TREE })
      : await wix.categories.searchCategories({ cursorPaging: { limit: PAGE_LIMIT } }, { treeReference: STORES_TREE })
    found.push(...(res.categories as WixCategory[]))
    cursor = res.pagingMetadata?.cursors?.next
    if (!cursor) break
  }
  return found
}

// One catalogue per server process, rebuilt at most once a minute (ADR 0030). Read
// with the process's own visitor, not the customer's: the catalogue is public.
let cached: { at: number, catalog: Promise<Catalog> } | null = null
let catalogTokens: Tokens | undefined

export function loadCatalog(clientId: string, now = Date.now()): Promise<Catalog> {
  if (cached && now - cached.at < CATALOG_TTL_MS) return cached.catalog
  const wix = client(clientId, catalogTokens)
  const catalog = (async () => {
    catalogTokens = await wix.auth.generateVisitorTokens(catalogTokens)
    wix.auth.setTokens(catalogTokens)
    const [products, cats] = await Promise.all([allProducts(wix), allCategories(wix)])
    return buildCatalog(products, cats)
  })()
  cached = { at: now, catalog }
  catalog.catch(() => { cached = null }) // a failed load is not kept
  return catalog
}

/**
 * WixApi for one request. `tokens` are the browser's visitor tokens from its cookie;
 * `saveTokens` writes the (possibly renewed) tokens back.
 */
export function wixApi(opts: {
  clientId: string
  siteUrl: string
  tokens: Tokens | undefined
  saveTokens: (tokens: Tokens) => void
}): WixApi {
  const wix = client(opts.clientId, opts.tokens)
  let ready: Promise<void> | null = null
  const visitor = () => {
    ready ??= (async () => {
      const tokens = await wix.auth.generateVisitorTokens(opts.tokens)
      wix.auth.setTokens(tokens)
      opts.saveTokens(tokens)
    })()
    return ready
  }
  // A visitor without a cart gets an error from Wix: that is an empty cart.
  const currentCart = async (): Promise<WixCart> =>
    (await wix.currentCart.getCurrentCart().catch(() => null)) ?? { lineItems: [] }

  return {
    catalog: () => loadCatalog(opts.clientId),
    async productVariant(slug) {
      await visitor()
      const res = await wix.productsV3.getProductBySlug(slug).catch(() => null)
      const product = res?.product
      // A product without options has a single default variant; the Wix docs say
      // "always include the variantId" but not which one to take (ADR 0030).
      const variant = product?.variantsInfo?.variants?.[0]
      if (!product?._id || product.visible === false || !variant?._id) return null
      return { productId: product._id, variantId: variant._id, ean: variant.barcode ?? '' }
    },
    async cart() {
      await visitor()
      return currentCart()
    },
    async addToCart(productId, variantId, qty) {
      await visitor()
      await wix.currentCart.addToCurrentCart({
        lineItems: [{
          quantity: qty,
          catalogReference: { appId: STORES_APP_ID, catalogItemId: productId, options: { variantId } },
        }],
      })
    },
    async setQty(productId, qty) {
      await visitor()
      const id = lineIdFor(await currentCart(), productId)
      if (id) await wix.currentCart.updateCurrentCartLineItemQuantity([{ _id: id, quantity: qty }])
    },
    async removeLine(productId) {
      await visitor()
      const id = lineIdFor(await currentCart(), productId)
      if (id) await wix.currentCart.removeLineItemsFromCurrentCart([id])
    },
    async submitForm(formId, values) {
      await visitor()
      await wix.submissions.createSubmission({ formId, submissions: values })
    },
    async checkoutUrl(email) {
      await visitor()
      const { checkoutId } = await wix.currentCart.createCheckoutFromCurrentCart({ channelType: 'WEB', email })
      const base = opts.siteUrl.replace(/\/+$/, '')
      const { redirectSession } = await wix.redirects.createRedirectSession({
        ecomCheckout: { checkoutId },
        callbacks: { postFlowUrl: `${base}/warenkorb`, thankYouPageUrl: `${base}/danke` },
      })
      if (!redirectSession?.fullUrl) throw new Error('Wix returned no checkout URL')
      return redirectSession.fullUrl
    },
  }
}
