# Klarfon

PROJECT: Klarfon - German online shop for smartphone spare parts (Berlin).
MODEL: dropshipping. Klarfon = seller of record (one invoice to the customer, owns
  warranty/returns). 3-5 local merchants ship directly to the customer.
  Klarfon pays the merchant an agreed PURCHASE PRICE after the sale (not a
  commission, no Stripe Connect).
ORDERS: one customer order -> one Fulfilment per merchant.
PRICING: purchase price per merchant (default) with per-part override;
  ALWAYS snapshot the price on the order line. Money = integer cents.
STACK: Django + DRF + PostgreSQL, Celery + Redis (only if needed),
  Nuxt 4 (SSR, German first, i18n-ready for en/ar), Stripe Checkout (hosted).
NOT IN MVP: custom Vue admin (use Django admin), merchant portal, DHL API,
  Arabic/RTL, B2B, batteries, sales-channel sync, Kubernetes.
QUALITY SCORE: shown as 'Klarfon-Qualitaetsbewertung (eigene Einschaetzung)'.
  Never use: geprueft, zertifiziert, unabhaengig, Testsieger, seal-style badges.
RULES: ask before commit/push/PR; commits authored by the user only; never
  mention any AI tool or assistant anywhere in the repo; go step by step; tests first for
  money, pricing and order-state code.

## Working rules

- Work step by step. One part per session. Propose first, build after approval.
- Ask before any commit, push or pull request. Never commit on my behalf unasked.
- Commits are authored by me only. Never mention any AI tool or assistant in code, commit
  messages, PR text, comments or docs. No co-author trailers.
- Write tests BEFORE code for: money math, purchase-price resolver, order and
  fulfilment state transitions, merchant magic-link isolation, webhook idempotency.
- Money is integer cents. VAT rates are data, not constants.
- Every non-trivial decision becomes a short file in docs/adr/.
- Keep CSS plain and readable (design tokens as CSS variables, logical properties
  for future RTL). No over-engineering.
- Verify library versions and API names from official docs at install time.
  Say clearly when something is unverified.

## Session start

Read this file and docs/adr/ first. Related skills: klarfon-money-rules,
klarfon-order-state-machine, klarfon-wording-guardrails.
