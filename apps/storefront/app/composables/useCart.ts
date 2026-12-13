import type { CartState } from '../../shared/types/cart'

export type { CartLine, CartState } from '../../shared/types/cart'

const EMPTY: CartState = {
  lines: [], items_gross_cents: 0, shipping_cents: 0, total_cents: 0, checkout_ready: false,
}

/**
 * The guest cart lives on the server; the browser only holds an httpOnly cookie.
 * Calls run in the browser (the cart is never rendered on the server).
 */
export function useCart() {
  const cart = useState<CartState>('cart', () => ({ ...EMPTY }))
  const loaded = useState('cart-loaded', () => false)

  async function call(path: string, method: 'GET' | 'POST' | 'PATCH' | 'DELETE' = 'GET', body?: object) {
    cart.value = await $fetch<CartState>(`/api/v1/cart/${path}`, { method, body })
    loaded.value = true
    return cart.value
  }

  const count = computed(() => cart.value.lines.reduce((n, l) => n + l.qty, 0))

  return {
    cart,
    loaded,
    count,
    refresh: () => call(''),
    add: (slug: string, qty: number) => call('lines/', 'POST', { slug, qty }),
    setQty: (slug: string, qty: number) => call(`lines/${slug}/`, 'PATCH', { qty }),
    remove: (slug: string) => call(`lines/${slug}/`, 'DELETE'),
  }
}
