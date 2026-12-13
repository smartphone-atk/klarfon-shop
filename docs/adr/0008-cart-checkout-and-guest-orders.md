# 0008 Cart, checkout and guest order access

Status: accepted. Date: 2026-10-28.

## Cart
- Guest carts live on the server. The browser holds a random token in an httpOnly,
  SameSite=Lax cookie (Secure in production); only its sha256 hash is stored.
- Lines are 1 to 20 per part and must be sellable in that quantity when added.
  A line that stops being sellable is shown as unavailable, not charged, and blocks
  checkout until it is changed or removed.
- Cart calls run in the browser only; cart pages are never rendered on the server
  and are noindex.
- Cart mutations rely on SameSite=Lax against cross-site requests; there is no CSRF
  token. Impact of abuse would be an unwanted cart line, never a payment.

## Checkout
- Checkout reads the cart, creates the pending order (snapshots as in ADR 0005),
  issues a guest access code and opens Stripe Checkout. The cart is kept until the
  order is paid, so returning from Stripe allows a second attempt.
- Shipping: one ShippingPolicy row in the admin (fee per order, optional free-from
  amount). The fee is 0 EUR until decided. It is stored on the order, sent to Stripe
  as a shipping option and part of the webhook amount check.
  VAT on shipping is a question for the tax advisor.
- A paid event records one Payment per Stripe PaymentIntent and empties the cart.

## Guest order page
- /bestellung/{number}?code=... is the customer's link (Stripe success URL, later
  the emails). The code is 32 random bytes; only its hash is stored and compared in
  constant time. A wrong or missing code looks exactly like an unknown order (404).
- The page shows status, lines, totals and shipment status with tracking. It shows
  no email, address or merchant data, is noindex and sends no referrer.

## Closed gaps (2026-10-28)
- A failed Stripe call cancels the new order at once (audited, actor "checkout"); the
  cart stays and the customer can simply try again.
- Each order remembers the cart it was placed from. When any of its orders is paid,
  the ordered parts leave that cart, even if a newer pending order was started from
  it in another tab. Parts added after the checkout stay in the cart.
