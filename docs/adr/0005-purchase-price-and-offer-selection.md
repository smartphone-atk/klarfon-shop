# 0005 Purchase price and offer selection

Status: accepted. Date: 2026-10-27.

## Purchase price
- PurchaseTerms belong to a merchant and optionally to one part. Part terms win
  over the merchant default. Validity dates are inclusive; an empty end is open.
- Kind is either a percentage of the NET sale price (basis points, at most 100 %)
  or a fixed amount in cents per unit. Values come from the merchant contracts.
- Percent results are rounded half up to a whole cent per unit (see ADR 0003).
- The database rejects overlapping terms for the same merchant (default) and for
  the same merchant and part (PostgreSQL exclusion constraints, btree_gist).
- Terms are never deleted in the admin. They are ended with a valid-to date.
- Each order line stores the unit purchase price and a reference
  (`terms:<id>:<kind>:<value>`). Later changes to terms never alter old orders.

## Offer selection
- Candidates: active offers of active merchants with enough stock AND valid terms.
- An offer without valid terms is not sellable and is not shown.
- Highest priority wins; ties go to the lowest purchase price, then the oldest offer.

## Not in the MVP
- Category rules, a simulator and approval steps for terms changes.
