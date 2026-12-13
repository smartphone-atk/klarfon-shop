# 0031 Reading the sp-atk.de Wix store

Status: accepted. Date: 2026-12-13. Extends ADR 0030.

- The storefront now reads the products of the existing sp-atk.de Wix store
  (Smart Phone ATK) instead of a Wix store filled by our export. Its data is laid out
  differently, so the adapter (`server/wix/catalog.ts`) learned a second layout. The
  first one keeps working unchanged.
- Devices: when a category named "Ersatzteile nach Gerät" exists, brands and models
  come only from that tree ("Ersatzteile nach Gerät > iPhone > iPhone 13 Pro",
  "… > Samsung > S-Serie > Galaxy S24 Ultra"). Models are the leaves; the brand is the
  category right under the root. "iPhone" is shown as the brand "Apple", so the URLs
  stay `/geraete/apple/iphone-13-pro` (ADR 0002). Wix's "brand" field is not read
  there: in this store it holds the supplier (D.D, Horizon, KBS).
- Part type: from a type category if present, otherwise from the product name
  ("… Display – …", "… Akku – …", "… Backcover – …"). Display cables are not
  displays. Batteries get the new type `battery` ("Akku"), because the store sells
  them; CLAUDE.md had batteries outside the MVP.
- Quality variants: same type and devices as in ADR 0018; the variant name is the
  text after the dash in the product name ("Soft OLED", "Incell", "Pulled Display").
  The store has no Klarfon quality score, so none is shown.
- Condition from the name where our labelled lines are missing: "Nachbau" or
  "OEM-Qualität" → Nachbau, "Original" or "Pulled" → Original. Open: whether used
  original parts ("Pulled") should rather be "Aufbereitet", and their warranty
  (ADR 0019).
- Wording: product texts written in that store mention the physical shop and
  "geprüft". `cleanWording` leaves out every sentence with Berlin, Neukölln,
  Sonnenallee, geprüft, zertifiziert, Testsieger or unabhängig, and cuts "aus Berlin"
  alone. The texts in Wix stay as they are.
- Only visible products in stock are listed, as before. In the sample of 2026-12-13
  the Samsung products in stock were hidden in Wix, so Samsung had no listed parts.
- Test data: `tests/fixtures/wix-sp-atk.json`, a real read of the store's categories
  and of some products (IDs shortened).
