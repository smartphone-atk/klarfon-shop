# 0030 Wix as the backend: an adapter behind our own API paths

Status: accepted. Date: 2026-11-09. Follows ADR 0029.

## Shape
- The pages keep calling `/api/v1/...` with the shapes they use today. With
  `NUXT_SHOP_BACKEND=wix` the storefront's own server answers the catalogue, search,
  cart, checkout and sitemap paths from Wix (`server/wix/`); every other path (legal
  pages, withdrawal button, order page) is still forwarded to `NUXT_API_ORIGIN`. With
  the default `klarfon` nothing changes. Switching back later is one setting.
- All Wix calls run on the server; the browser never talks to Wix and the CSP stays
  as it is (Wix images are https, already allowed).
- Packages, pinned exactly and checked from their published type definitions on
  2026-11-09: `@wix/sdk` 1.21.18 (OAuthStrategy, visitor tokens),
  `@wix/auto_sdk_stores_products-v-3` 1.0.244 (searchProducts, getProductBySlug),
  `@wix/auto_sdk_categories_categories` 1.0.151, `@wix/auto_sdk_ecom_current-cart`
  1.0.202 (cart, createCheckoutFromCurrentCart), `@wix/auto_sdk_redirects_redirects`
  1.0.60 (createRedirectSession). These are the modules inside `@wix/stores` /
  `@wix/ecom`; the meta packages now also pull in React components, which a Nuxt app
  should not carry.

## Data mapping (Wix Stores, new catalog)
- Device brand = product `brand` ("Apple"). Each device is a category named
  "<Brand> <Model>" ("Apple iPhone 13"); the part type is a category named like our
  type labels ("Display"). URL slugs are made from these names, so
  `/geraete/apple/iphone-13` keeps working.
- Our export (`catalog/wix_export.py`) writes the product description in fixed,
  labelled lines (Zustand, Gewährleistung, Klarfon-Qualitätsbewertung, Technische
  Daten, Hersteller, EU contact, safety notes). The adapter reads them back into the
  product page's fields; text it does not recognise stays the description, so a
  product edited in Wix still shows correctly, just with fewer details.
- Quality variants are computed as in ADR 0018: same part type and exactly the same
  devices.
- Money: Wix gives decimal strings ("119.9"); they are turned into integer cents
  without floating point.
- A cart line needs the product ID and, always, a `variantId` (Wix docs, Catalog V3
  e-commerce integration). For products without options we use their single default
  variant (`variantsInfo.variants[0]`); the docs do not say this explicitly.

## Visitors, cart, checkout
- Each browser gets Wix visitor tokens, kept only in an httpOnly cookie (`kf_wix`) and
  renewed by the SDK. The Wix client ID is not secret (it is meant for visitors).
- Checkout: create a checkout from the current cart, then a Wix redirect session; the
  customer pays on Wix's checkout page and comes back to `/danke`. Orders, invoices,
  emails, refunds and shipping rules are handled in Wix.
- The catalogue is read once and kept for 60 seconds per server process, enough for a
  few hundred parts. More than that needs search per request.

## Open
- Legal pages and the withdrawal button are still served by our Django API. Without it
  in production they need another home (static texts in the storefront, Wix Forms).
- Not tried against a real Wix site yet: needs the account and its client ID.
