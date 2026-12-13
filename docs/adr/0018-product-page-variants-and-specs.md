# 0018 Product page: quality variants and technical data

Status: accepted. Date: 2026-10-28.

- The product page follows the mockup (ADR 0017): framed picture in the grade
  colour, score box, "Qualität wählen" tiles, quantity stepper, tabs and "Das könnte
  auch passen".
- Quality variants are found automatically: sellable parts of the same part type
  for exactly the same devices. Every variant stays its own part with its own page,
  URL, price and offer; the tiles are links, not a selector. Order: best grade
  first, equal grades the dearer part first. A part that cannot be bought shows no
  tiles. A part for other devices too (e.g. iPhone 13 and 14) is not a variant of
  one for the iPhone 13 only.
- `Part.variant_name_de` is the short tile name ("Soft-OLED"); empty shows the
  condition.
- Technical data are free rows per part (`PartSpec`: label, value, position, label
  unique per part), edited inline in the admin. The comparison table lines up rows
  with the same label across the variants; a missing value shows "–". The tabs
  "Technische Daten" and "Vergleich" are left out when there is nothing to show.
- "Das könnte auch passen": up to four other sellable parts for one of the same
  devices, cheapest first, without the variants.
- Facts come from the data, not from the mockup: warranty months from the offer,
  delivery in Germany only, no delivery time promise yet, the score label stays
  "Klarfon-Qualitätsbewertung (eigene Einschätzung)" with "So bewerten wir". The
  mockup's "Einbau im Laden buchen" becomes a link to the Reparatur page (no
  booking). Manufacturer and safety data (GPSR) stay visible below the tabs.
- Tabs follow the WAI-ARIA pattern (arrow keys, Home, End); all panels are in the
  server HTML.
