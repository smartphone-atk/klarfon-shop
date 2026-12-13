# 0033 Home page catalogue and grades for the four display types

Date: 2026-12-13
Status: accepted

## Context

The Wix-only shop (ADR 0032) reads sp-atk.de products. Their descriptions carry no
labelled Klarfon grade line, so every part showed without a grade, and the home page
only offered search and a device list. The sp-atk.de site sells iPhone displays in
four types that customers already know by name.

## Decision

- Grade from the product name for displays where the labelled line is missing
  (own assessment): ORG-Pulled ("Pulled Display") 5, OEM Soft-OLED
  ("Soft OLED Auto Diagnostic") 4, D.D Soft-OLED ("Soft OLED") 4, KBS Incell FHD
  ("Incell") 3. A labelled grade in the description still wins.
- New adapter route `/api/v1/popular/`: one row per part type (displays, back covers,
  cameras, charging ports, batteries), at most four parts, one per variant first,
  newest models first. iPhone displays are ordered best grade first.
- Home page sections: hero with search and popular searches, quality scale, catalogue
  tiles (iPhone display types, price list request, four part types), popular rows,
  device list, three points, WhatsApp help.
- Tile and row links go to the search page; there is no cross-device list page yet.

## Consequences

- Grades of other part types stay empty until they get a labelled line or a rule.
- The price list and newsletter tile opens a WhatsApp request; a real newsletter
  needs a sign-up service later.
