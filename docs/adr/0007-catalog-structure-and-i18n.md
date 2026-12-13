# 0007 Catalog structure and translations

Status: accepted. Date: 2026-10-28.

## Decision
- Brand and DeviceModel are their own tables; a part links to every model it fits.
  They describe compatibility only ("passend für"), never who made the part.
- The former free-text brand and compatible-models fields are removed. There was no
  production data, so no data migration was written.
- Part types are fixed keys (display, back_cover, ...). The storefront translates them.
- The list API returns only sellable parts, through one query that must stay
  equivalent to the checkout's offer selection (a test checks both for every part).
- All storefront texts live in i18n/locales/de.json via @nuxtjs/i18n 10.6.0.
  vue-i18n reads "|" as a plural separator, so a literal pipe is written {'|'};
  a test guards this and the forbidden claim words for the quality score.
- Storefront unit tests use Node's built-in test runner (no extra dependency).
  vitest was dropped because npm 10 crashed while resolving its optional peers.
