/** A Wix current cart in our cart shape (app/composables/useCart.ts), in integer cents. */
import type { CartState } from '../../shared/types/cart'
import type { Catalog } from './catalog.ts'
import { amountToCents } from './money.ts'

// Names as in @wix/auto_sdk_ecom_current-cart (Cart, LineItem).
interface WixPrice { amount?: string }
export interface WixLineItem {
  _id?: string | null
  quantity?: number
  catalogReference?: { catalogItemId?: string }
  productName?: { original?: string, translated?: string | null }
  price?: WixPrice
  availability?: { status?: string }
}
export interface WixCart { lineItems?: WixLineItem[] }

function cents(price: WixPrice | undefined): number | null {
  try {
    return amountToCents(price?.amount)
  } catch {
    return null
  }
}

export function toCartState(cart: WixCart, catalog: Catalog): CartState {
  const lines = (cart.lineItems ?? []).map((item) => {
    const id = item.catalogReference?.catalogItemId ?? ''
    const qty = item.quantity ?? 0
    const unit = cents(item.price) ?? 0
    return {
      slug: catalog.slugFor(id) ?? id,
      title: item.productName?.translated || item.productName?.original || '',
      qty,
      unit_gross_cents: unit,
      line_gross_cents: unit * qty,
      available: item.availability?.status === 'AVAILABLE' && cents(item.price) !== null,
    }
  })
  const items = lines.reduce((sum, l) => sum + l.line_gross_cents, 0)
  // Shipping depends on the delivery address, which Wix only has at checkout: show
  // "calculated at checkout" rather than a figure (or "free") that may be wrong.
  return {
    lines,
    items_gross_cents: items,
    shipping_cents: 0,
    total_cents: items,
    checkout_ready: lines.length > 0 && lines.every((l) => l.available),
    shipping_known: false,
  }
}

/** The cart line holding this product, if any. */
export function lineIdFor(cart: WixCart, productId: string): string | null {
  return cart.lineItems?.find((l) => l.catalogReference?.catalogItemId === productId)?._id ?? null
}
