# 0002 URL structure

Status: accepted. Date: 2026-10-28.

## Decision
- German has no language prefix. English and Arabic come later under /en and /ar
  (@nuxtjs/i18n, strategy prefix_except_default).
- Product pages: /teile/{slug}
- Brand pages: /geraete/{brand}. Model pages: /geraete/{brand}/{model}.
  The /geraete prefix keeps device slugs from colliding with fixed pages.
- No trailing slash. "/path/" redirects (301) to "/path"; the query is kept.
- Query parameters are German: ?typ= filters the part type, ?seite= is the page.
- Filtered listings are "noindex, follow" with the canonical on the unfiltered page.
  Page 2 and later stay indexable with a self canonical. A page past the end is 404.
- A brand or model without sellable parts has no page (404), to avoid thin pages.
- A part's former slugs are kept and redirect (301) to the current slug. A slug that
  still redirects to another part cannot be reused.
