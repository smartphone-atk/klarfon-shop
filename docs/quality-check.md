# Pre-launch quality check

Last run: 2026-10-28, production build of the storefront against the demo data
(`make seed`), Chromium 1243. Repeat before launch with real product photos and the
lawyer's texts, and after larger storefront changes.

## Method

- **Accessibility**: axe-core 4.14 (WCAG 2.0/2.1/2.2 A and AA plus best practices) on
  every page type, at 1280 px and 375 px width; check for horizontal scrolling on the
  phone width; keyboard pass with Tab and Enter only (skip link, visible focus on
  every stop, add to cart).
- **Speed, SEO, best practices**: Lighthouse 13.6, mobile defaults (simulated slow
  4G and CPU). Scores move by a few points between runs; judge by repeated runs.
- **SEO crawl**: every URL in `/sitemap.xml` has a unique title and description, a
  canonical without query, exactly one h1 and `index, follow`; product pages carry
  Product structured data.

## Result

Second run on 2026-10-28 after the mockup design (ADRs 0017, 0018), two runs per page:

| Page | Performance | Accessibility | Best practices | SEO | Page weight |
| --- | --- | --- | --- | --- | --- |
| Home | 99–100 | 100 | 100 | 100 | 250 KB |
| Brand (Apple) | 99–100 | 100 | 100 | 100 | 250 KB |
| Device (iPhone 13) | 98 | 100 | 100 | 100 | 317–332 KB |
| Product | 94–97 | 100 | 100 | 100 | 297 KB |
| Legal (AGB) | 99–100 | 100 | 100 | 100 | 246 KB |
| Search | 98–99 | 100 | 100 | 54 (noindex on purpose) | 310–329 KB |

axe: no violations on any page at either width, including every tab panel of the
product page; no horizontal scrolling. Largest contentful paint is the first product
image (2.2–2.7 s in Lighthouse's simulated mobile network); layout shift 0.

## Fixed in this check

Second run (design):

- The built JavaScript, CSS and fonts were served uncompressed. They are now
  pre-compressed at build time (`nitro.compressPublicAssets`, Brotli and gzip) and
  served by Accept-Encoding: the largest script 244 → 75 KB, the device page 684 →
  317 KB, its performance score 83–84 → 98. Render probably compresses responses at
  its edge as well (a community answer, not in Render's docs); the copies made at
  build time do not depend on that.
- The search page got a meta description.

First run:

- Skip link "Zum Inhalt springen" as first tab stop; visible focus outline on every
  focusable element; route changes announced to screen readers (`NuxtRouteAnnouncer`).
- Heading order: device pages get an h2 above the product cards; the order page has
  an h1 while loading and when the order is not found.
- Legal pages get their own meta descriptions instead of repeating the title.
- The first product cards on device pages load their images eagerly (the first with
  high priority), and product and device pages preconnect to the image host.

## Open

- Image sizes: done in ADR 0015 (WebP copies and `srcset`).
- The Sentry browser SDK is about 180 KB of the 520 KB scripts (before compression)
  and is loaded on every page, even without a DSN. Loading it on demand does not work
  with `@sentry/nuxt` (its own plugin imports the SDK); revisit if the product page
  drops below 90 with real photos.
- Colour contrast with the mockup design (ADR 0017): all pages restyled, axe finds
  no issues at 1280 and 375 px and no page scrolls sideways. Repeat the Lighthouse
  run with real product photos.
