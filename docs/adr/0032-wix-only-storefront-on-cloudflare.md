# 0032 Storefront on Wix alone, on Cloudflare Workers

Status: accepted. Date: 2026-12-13. Follows ADR 0030 and 0031.

- A test address runs the storefront with the sp-atk.de Wix store and without our
  Django API: Cloudflare Workers, Worker name `klarfon`
  (https://klarfon.smartphoneatkberlin.workers.dev). Render (ADR 0012) stays as it is.
- Build: `NITRO_PRESET=cloudflare_module npm run build` in `apps/storefront`. With
  that preset Nitro writes the Workers config (`nitro.cloudflare.deployConfig`) and
  merges `wrangler.jsonc` into it; `npx wrangler deploy` deploys. Other builds are not
  affected. Sentry is not set up for Workers (its server config is Node only); the
  DSN is empty there anyway.
- Settings are in `wrangler.jsonc` (`vars`): `NUXT_SHOP_BACKEND=wix`, the store's Wix
  visitor client ID (not secret, ADR 0030), an empty `NUXT_API_ORIGIN`, the site URL
  and `NUXT_PUBLIC_INDEXABLE=false`.
- Without our API (`NUXT_SHOP_BACKEND=wix` and an empty `NUXT_API_ORIGIN`), the API
  route answers what Django would answer from `server/wix/placeholder.ts`: legal and
  info pages show "Dieser Text wird vor dem Start ergänzt."; the withdrawal form and
  the order page say they are not available (503).
- Open before going live: the legal texts (lawyer) and the seller in the Impressum
  (orders go to the sp-atk.de Wix store), the withdrawal button (ADR 0029), Sentry on
  Workers, and whether Wix needs the new address as an allowed redirect domain for
  checkout.
