/**
 * Answers our API paths from Wix when NUXT_SHOP_BACKEND=wix (ADR 0030). Returns null
 * for every path it does not own (legal pages, withdrawal button, order page), which
 * the API route then forwards to NUXT_API_ORIGIN as before. Input is checked here,
 * before anything reaches Wix, with the same limits as our cart API.
 */
import { type Catalog } from './catalog.ts'
import { toCartState, type WixCart } from './cart.ts'
import { REPAIR_FORM_ID, repairNumber, repairSubmission } from './repair.ts'

export const MAX_QTY = 20 // apps/api/cart/services.py
// The legal pages every shop must have; their texts still come from our API.
const LEGAL_PAGES = ['impressum', 'agb', 'widerruf', 'datenschutz', 'versand-und-zahlung']

export interface WixApi {
  catalog(): Promise<Catalog>
  /** Product and variant for a cart line, null for an unknown or hidden product. */
  productVariant(slug: string): Promise<{ productId: string, variantId: string, ean: string } | null>
  cart(): Promise<WixCart>
  addToCart(productId: string, variantId: string, qty: number): Promise<void>
  setQty(productId: string, qty: number): Promise<void>
  removeLine(productId: string): Promise<void>
  checkoutUrl(email: string): Promise<string>
  /** One submission to a Wix form (repair requests, ADR 0034). */
  submitForm(formId: string, values: Record<string, string>): Promise<void>
}

export interface WixRequest {
  method: string
  path: string
  query: Record<string, unknown>
  body?: unknown
}
export interface WixResponse { status: number, body: unknown }

const ok = (body: unknown): WixResponse => ({ status: 200, body })
const notFound = (): WixResponse => ({ status: 404, body: { detail: 'Nicht gefunden.' } })
const invalid = (detail: string): WixResponse => ({ status: 400, body: { detail } })

function text(value: unknown): string {
  return typeof value === 'string' ? value.trim() : ''
}

function quantity(body: unknown): number | null {
  const qty = (body as { qty?: unknown } | undefined)?.qty
  return Number.isInteger(qty) && (qty as number) >= 1 && (qty as number) <= MAX_QTY ? (qty as number) : null
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

async function cartState(api: WixApi): Promise<WixResponse> {
  const [catalog, cart] = await Promise.all([api.catalog(), api.cart()])
  return ok(toCartState(cart, catalog))
}

export async function handleWix(req: WixRequest, api: WixApi): Promise<WixResponse | null> {
  const path = req.path.split('?')[0]!.replace(/\/?$/, '/')
  const method = req.method.toUpperCase()
  const m = (pattern: RegExp) => pattern.exec(path)

  if (method === 'GET') {
    if (path === '/api/v1/brands/') return ok((await api.catalog()).brands())
    let match = m(/^\/api\/v1\/devices\/([a-z0-9-]+)\/([a-z0-9-]+)\/$/)
    if (match) {
      const device = (await api.catalog()).device(match[1]!, match[2]!)
      return device ? ok(device) : notFound()
    }
    if (path === '/api/v1/parts/') {
      const page = Number(text(req.query.page) || '1')
      return ok((await api.catalog()).parts({
        brand: text(req.query.brand) || undefined,
        device: text(req.query.device) || undefined,
        type: text(req.query.type) || undefined,
        page: Number.isInteger(page) && page > 0 ? page : 1,
      }))
    }
    match = m(/^\/api\/v1\/parts\/([a-z0-9-]+)\/$/)
    if (match) {
      const catalog = await api.catalog()
      if (!catalog.productId(match[1]!)) return notFound()
      const variant = await api.productVariant(match[1]!).catch(() => null)
      const part = catalog.part(match[1]!, { ean: variant?.ean ?? '' })
      return part ? ok(part) : notFound()
    }
    if (path === '/api/v1/popular/') return ok((await api.catalog()).popular())
    if (path === '/api/v1/search/') return ok((await api.catalog()).search(text(req.query.q)))
    if (path === '/api/v1/sitemap/') return ok({ ...(await api.catalog()).sitemap(), legal: LEGAL_PAGES })
    if (path === '/api/v1/cart/') return cartState(api)
    return null
  }

  if (path === '/api/v1/cart/lines/' && method === 'POST') {
    const slug = text((req.body as { slug?: unknown } | undefined)?.slug)
    const qty = quantity(req.body)
    if (!slug || qty === null) return invalid(`Menge 1 bis ${MAX_QTY}.`)
    const variant = await api.productVariant(slug)
    if (!variant) return notFound()
    const cart = await api.cart()
    const inCart = cart.lineItems?.find((l) => l.catalogReference?.catalogItemId === variant.productId)?.quantity ?? 0
    if (inCart + qty > MAX_QTY) return invalid(`Höchstens ${MAX_QTY} Stück pro Teil.`)
    await api.addToCart(variant.productId, variant.variantId, qty)
    return cartState(api)
  }
  const line = m(/^\/api\/v1\/cart\/lines\/([a-z0-9-]+)\/$/)
  if (line && (method === 'PATCH' || method === 'DELETE')) {
    const productId = (await api.catalog()).productId(line[1]!)
    if (!productId) return notFound()
    if (method === 'DELETE') {
      await api.removeLine(productId)
      return cartState(api)
    }
    const qty = quantity(req.body)
    if (qty === null) return invalid(`Menge 1 bis ${MAX_QTY}.`)
    await api.setQty(productId, qty)
    return cartState(api)
  }
  if (path === '/api/v1/checkout/' && method === 'POST') {
    const email = text((req.body as { email?: unknown } | undefined)?.email)
    if (!EMAIL.test(email) || email.length > 254) return invalid('Bitte eine gültige E-Mail-Adresse angeben.')
    return ok({ checkout_url: await api.checkoutUrl(email) })
  }
  if (path === '/api/v1/reparatur/' && method === 'POST') {
    // Honeypot: bots fill the hidden field; they get a normal answer and nothing is sent.
    if (text((req.body as { website?: unknown } | undefined)?.website)) return ok({ id: repairNumber() })
    const id = repairNumber()
    const res = repairSubmission(req.body, id)
    if (!res.ok) return invalid(res.detail)
    await api.submitForm(REPAIR_FORM_ID, res.values)
    return ok({ id })
  }
  return null
}
