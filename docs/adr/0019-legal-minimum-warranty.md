# 0019 Legal minimum warranty per offer

Status: accepted. Date: 2026-10-28.

- Klarfon sells to consumers, so the statutory warranty (Gewährleistung, § 438 and
  § 476 BGB) applies: 24 months for new goods. For used goods it may be shortened
  to 12 months, but only if the customer is told before ordering and agrees
  expressly and separately (§ 476 Abs. 2 BGB); a clause in the AGB alone is not
  enough. Until the lawyer has signed off on how the shop asks for that agreement,
  used parts should keep 24 months as well.
- Conditions "Original" and "Nachbau" count as new goods, "Aufbereitet"
  (refurbished) as used. An original part taken out of another device is entered
  as "Aufbereitet".
- Every offer now starts at 24 months. New goods can never go below 24, used parts
  never below 12: checked in the admin (clear message) and by a database
  constraint. Longer terms are allowed.
- The migration raises offers saved with the old default of 12 months: new goods
  to 24, used parts unchanged. This one-off change is not in the audit log.
- The product page shows the months from the offer, so it always shows at least
  the legal minimum.
