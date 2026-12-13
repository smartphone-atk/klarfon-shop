# 0020 Catalogue import from CSV

Status: accepted. Date: 2026-10-28.

- Parts are added and updated in bulk from a CSV file: in the admin (Parts → "Aus
  CSV importieren") or with `manage.py import_catalogue datei.csv [--commit]`.
- One row = one part and its offer from one merchant. Column names are German and
  stable: `titel`, `teiletyp`, `marke`, `geraete` (several with `|`), `preis`,
  `haendler`, `haendler_artikelnr`, `bestand`, `zustand`, `bewertung` are required;
  `slug`, `kurzname`, `mwst` (percent, default 19), `ean`, `beschreibung`,
  `hersteller`, `hersteller_adresse`, `eu_kontakt`, `sicherheit`,
  `gewaehrleistung_monate` are optional. Each `daten: <Bezeichnung>` column is one
  row of technical data; an empty cell removes that row. The admin offers a template.
- Semicolon or comma separated, UTF-8 with or without BOM (Excel). Part types and
  conditions may be written as keys (`display`, `aftermarket`) or as the German
  labels (`Display`, `Nachbau`, `Aufbereitet`).
- Prices are typed in euros and turned into integer cents exactly
  (`pricing.money.parse_euros`): "119,90", "1.234,50" and "119.90" are read; anything
  ambiguous ("1.234", "12,345") is refused.
- Every row is checked with the model rules (GTIN, legal minimum warranty, grade 1 to
  5) before anything is saved. One bad row stops the whole file; the admin lists
  every error with line and column. "Prüfen" never saves.
- Existing parts are matched by slug (empty slug: made from the title) and updated;
  offers by part and merchant. Brands and devices are created when missing.
  Merchants are never created by the import, since they need contracts and purchase
  terms first. Offers of other merchants and the part's images are left alone.
- The whole file is saved in one transaction with an audit entry per part and offer
  ("part.import", "offer.import", before and after, the admin user as actor).
- Fixed on the way: audit snapshots stored many-to-many fields (a part's devices) as
  objects, so saving a part with devices in the admin failed; they are now lists of
  ids.
- Not included: images (still uploaded in the admin), deleting parts (switch them
  off instead), purchase terms.
