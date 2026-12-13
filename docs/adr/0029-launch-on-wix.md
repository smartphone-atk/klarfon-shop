# 0029 Launch with Wix as the shop backend

Status: accepted. Date: 2026-11-09.

- Goal now: start selling fast. One supplying shop plus the Berlin market cover the
  parts; orders are placed with them by hand. The merchant routing, links, payouts
  and invoicing of our own backend are not needed at this size.
- Decision: Wix Headless. Wix holds products, stock, cart, checkout, payments, orders
  and the sales channels; our Nuxt storefront (the Figma design, ADR 0017/0018) shows
  them through the official `@wix/sdk` packages. First version kept small (product,
  brand and device pages, cart, Wix checkout and confirmation); comparison table,
  search and our own order page come back after launch.
- Rejected: a plain Wix template shop (does not match our design; the product page
  with quality variants does not exist there), and a new Next.js storefront on Wix
  Headless (same backend, but the finished design would be built again).
- Our Django backend stays in the repository, finished and tested, for the switch back
  once orders grow. Products are maintained in our admin and exported with "Als
  Wix-CSV exportieren" (or `manage.py export_wix_csv`, `--no-media` until our image
  URLs are public) in Wix's import format for the new product catalog. Rules and
  limits are in `catalog/wix_export.py`; the Wix settings are in `docs/wix-launch.md`.
- Open: package names and APIs checked in the Wix docs when the storefront work
  starts; legal texts and withdrawal button (lawyer); Wix invoices (tax advisor); how
  orders come back into our system when we switch.
