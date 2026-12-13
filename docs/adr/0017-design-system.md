# 0017 Design system from the website mockup

Status: accepted. Date: 2026-10-28.

- The look follows the Klarfon website mockup (Figma prototype "Klarfon – Website
  Mockup"). The file is not ours, so it was read from the prototype's screens; the
  values in `app/assets/css/tokens.css` were measured from them. Change the look
  there, never in components.
- Near-black (`#0a0a0a`) primary buttons and text, light grey borders and surfaces,
  Inter (self-hosted via `@fontsource-variable/inter`, no Google Fonts request).
- Quality grades have one colour each (`--grade-1` … `--grade-5`, plus soft
  backgrounds); the four logo dashes use the same colours. `QualityBars` shows a
  grade as five bars. Product cards take the grade colour for their frame.
- Shared parts: `AppHeader` (logo, main links, search, cart with count),
  `AppFooter` (black, four link columns, payment methods), `AppLogo`, `AppIcon`
  (inline SVG, no icon font).
- Where the mockup differs from our rules, the rules win: the score keeps the
  label "Klarfon-Qualitätsbewertung (eigene Einschätzung)" with the link "So
  bewerten wir" (no "DiagnoScore", no "Prüfbericht"); no "geprüft", seals or test
  badges; delivery to Germany only; warranty months come from the data; only
  payment methods we have switched on are shown (`NUXT_PUBLIC_PAYMENT_METHODS`).
- Added with the design: a simple search (`GET /api/v1/search/?q=`, every word
  must match a device, brand or part title; rate limited; `/suche` is `noindex`)
  and the info pages Reparatur and Über uns as editable pages with placeholder text.
  Not built: customer accounts, booking a repair, the "Prüfbericht".
- Built in three steps: design system on every page (this ADR), then the product
  page as in the mockup (ADR 0018), then the remaining pages. The mockup shows only
  the product page; the other pages use the same parts: page head with a lead
  sentence, bordered panels, rounded link chips, the card grid and `QualityScale`
  (the five grades, on the home page and "So bewerten wir").
- The merchant order page (Django, ADR 0009) uses the same colours, logo and
  buttons in its own stylesheet (`merchants/static/merchants/merchant.css`, no inline
  styles because of the CSP) with the system font, and shows the steps Bestätigen,
  Versenden, Versendet.
- HTML emails (customer, merchant, withdrawal) use the same colours, the logo with its
  four dashes (table cells, since email clients ignore CSS classes) and black buttons;
  a test keeps the old placeholder colours out. Plain-text versions are unchanged.
