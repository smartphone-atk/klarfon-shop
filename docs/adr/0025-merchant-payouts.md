# 0025 Merchant payouts

Status: accepted. Date: 2026-10-28. Extends ADR 0010 (merchant statement).

- Admin > Merchants > "Abrechnung": one row per merchant for a month (default: the
  previous month) with shipped and returned quantities, net, VAT, gross, the payout
  if recorded, and the CSV. Inactive merchants only appear with rows or a payout.
- What is owed for a month: the frozen purchase prices (`OrderLine.purchase_unit_cents`,
  never recalculated) of the lines whose shipment was marked shipped that month.
- Returns: a per-merchant setting "Rücksendungen abziehen" (default on), because the
  merchant contracts are not signed yet. When on, a refunded quantity of a shipped
  line is deducted in the month the refund went through (`Refund.settled_at`), as a
  negative "Rücksendung" row. Refunds of rejected or timed-out shipments never appear:
  those parts were never owed. Pending and failed refunds do not count.
- Purchase prices are taken as net. VAT per line at the order line's own rate, half
  up per line, then summed per rate (ADR 0003, provisional). Kleinunternehmer: no VAT.
  Changing a merchant's VAT status or return setting changes past statements too;
  paid months then show a difference.
- A line without a purchase price is shown as "FEHLT" and blocks the payout; it is
  never counted as 0 €.
- "Als bezahlt erfassen" (permission `merchants.add_merchantpayout`) records date,
  reference and the amounts at that moment (`MerchantPayout`, one per merchant and
  month, never edited or deleted, audit entry "payout.record"). Months with nothing to
  pay cannot be recorded. Later changes in a paid month show as "Differenz seit der
  Zahlung" on the page and in the CSV; they are settled by hand.
- Open for the tax advisor: credit note (Gutschrift) or the merchant's own invoice;
  whether the purchase price terms are net (assumed here); rounding per line or per
  rate. Open for the merchant contracts: returns deducted or not.
