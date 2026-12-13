# 0011 Legal pages, withdrawal button, structured data, sitemap, Merchant API, images

Status: accepted. Date: 2026-10-28.

## Legal pages
- Admin-edited, versioned texts (app `content`): Impressum, AGB, Widerrufsbelehrung,
  Datenschutz, Versand und Zahlung, quality method. A version is never edited or
  deleted; a change is a new version with an effective date.
- Admin text is escaped and rendered with a tiny format ("## " headings, "- " lists,
  paragraphs). No raw HTML from the admin reaches a page.
- Each order snapshots the AGB and Widerruf versions in force at checkout; the order
  confirmation email contains exactly those texts (durable medium).
- Seed data contains clearly marked placeholders. The lawyer's texts replace them.

## Withdrawal button (§356a BGB)
- /widerruf-erklaeren: step 1 "Vertrag widerrufen" (name, email, optional order number
  and message), step 2 "Widerruf bestätigen". Every declaration is stored, an immediate
  confirmation of receipt goes to the given email and the team is alerted. It is linked
  to an order when number and email match, but counts either way. Rate-limited per IP.
- Wording, required fields and whether this satisfies §356a BGB: lawyer review.

## Structured data and sitemap
- Product pages: Product + Offer (gross price, InStock, condition, free shipping to DE,
  GTIN only with a valid check digit) and BreadcrumbList; brand and model pages
  BreadcrumbList; home Organization. Never aggregateRating or reviews (the quality
  score is our own assessment), never the device maker as brand.
- Return policy markup waits for the final AGB return terms.
- /sitemap.xml lists only indexable pages; robots.txt blocks cart, order, withdrawal
  form and API, and blocks everything when NUXT_PUBLIC_INDEXABLE=false (staging).

## Merchant Center
- Push through Merchant API v1 (`products/v1 ... productInputs:insert` and delete),
  field names checked against Google's reference on 2026-10-28. Service account key
  file outside the repository. Only changed products are sent (hash per product);
  products that stop being sellable are deleted. Setup: docs/merchant-center-setup.md.

## Images
- PartImage uploads in the admin, at least 500 × 500 px (Google's minimum from
  31 Jan 2027), with alt text. Stored in MEDIA_ROOT/public and served only from there;
  invoices under MEDIA_ROOT stay private. Production should put a CDN or the reverse
  proxy in front of /media/ (session 8).
