// Our cart API's shape (/api/v1/cart/), shared with the Wix adapter (ADR 0030).
export interface CartLine {
  slug: string
  title: string
  qty: number
  unit_gross_cents: number
  line_gross_cents: number
  available: boolean
}

export interface CartState {
  lines: CartLine[]
  items_gross_cents: number
  shipping_cents: number
  total_cents: number
  checkout_ready: boolean
  // false: shipping is only known at checkout (Wix as the backend, ADR 0030).
  shipping_known?: boolean
}
