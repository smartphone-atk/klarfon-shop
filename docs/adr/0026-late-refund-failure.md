# 0026 A refund that fails after it succeeded

Status: accepted. Date: 2026-11-03. Extends ADR 0022.

- Stripe can report a refund as failed after it first reported it as succeeded, for
  example when the card was closed. Stripe then puts the money back into our Stripe
  balance (up to 30 days after the refund) and says to "arrange an alternative way to
  provide your customer with a refund" (docs.stripe.com/refunds, read 2026-11-03).
- By then the refund is settled: the invoice is corrected (cancellation and, if
  something is kept, a new invoice), the order state updated, the customer told. All
  of that stays, because the customer is still owed the money.
- The refund gets the status "Manuell zu erstatten" (`manual_due`) with Stripe's
  `failure_reason`. The team gets an alert; the customer gets one short email (sent
  once) that the refund to the card failed and that we will pay it another way.
- Admin > Erstattungen > the refund > "Manuell erstattet" records date, way (e.g.
  Überweisung) and reference (permission `payments.add_refund`, audit entry
  "refund.manual"); the status becomes "Manuell erstattet" (`manual`).
- Both statuses count as refunded everywhere: the lines cannot be refunded through
  Stripe a second time, later invoice corrections treat them as given back, the order
  page shows them as refunded, and the merchant statement (ADR 0025) still deducts a
  return.
- Once a refund is `manual_due` or `manual`, later Stripe updates for it change
  nothing (events can arrive out of order). A failure before settlement (pending, then
  failed) stays a plain "Fehlgeschlagen" as before: nothing was corrected, the lines
  can be refunded again.
