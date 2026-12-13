# 0022 Refunds through Stripe

Status: accepted. Date: 2026-10-28. Invoice handling to be confirmed by the tax advisor.

- A person starts every refund: order page in the admin → "Erstatten". Lines of
  rejected or timed-out shipments are pre-filled; shipped lines are refunded only
  after a return (withdrawal). Lines of shipments still open (awaiting, confirmed)
  cannot be refunded, so a merchant never ships goods already paid back.
- Amount = frozen sale price of the chosen quantities (integer cents), never more than
  was bought; pending and succeeded refunds both count. Shipping goes back with the
  last line, or earlier when ticked, and only once.
- Order of steps: the `Refund` (with its lines) is written and audited first, then sent
  to Stripe with the idempotency key `refund-<id>`, so a retry never pays twice. A
  Stripe error marks the refund failed and frees the quantity.
- Only when Stripe reports `succeeded` (in the answer or later by the webhook events
  `refund.updated` / `refund.failed`) is the refund settled, exactly once:
  - the invoice in force gets a Stornorechnung, and a new invoice is issued for what
    the customer keeps (`Invoice.replaces` points to the cancelled one; one original
    invoice per order stays enforced by the database);
  - the order becomes "Storniert" when nothing is kept, or "Abgeschlossen" when every
    kept line is shipped;
  - the customer gets an email with the amount and both PDFs.
  If the invoice cannot be corrected (e.g. seller data missing), the money is still
  back; the team is alerted and the correction stays open. An order without invoice is
  refunded without one.
- The guest order page shows the refunded amount and links the invoice in force.
- Open: whether merchants keep their purchase price for returned goods (merchant
  contract); refunds stuck as "pending" without a Stripe id after a crash between the
  two steps have to be checked in the Stripe dashboard.
- A refund Stripe fails after it had succeeded: ADR 0026.
