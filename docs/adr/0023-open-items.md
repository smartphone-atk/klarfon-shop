# 0023 Open items in the admin

Status: accepted. Date: 2026-10-28.

- The admin start page shows a box "Offene Vorgänge" with a count per group; the
  page /admin/offen/ lists every item with a link to its order (and "Erstatten" or
  the refund where that is the next step). Read-only, computed on each visit
  (`orders.attention.needs_attention`).
- Groups, most urgent first:
  - confirmed but not shipped after the deadline (the deadline job only times out
    shipments still waiting for confirmation, so these would otherwise hang);
  - rejected or timed out, with quantities not refunded yet (ADR 0022);
  - refunded, but the invoice correction is blocked;
  - refund failed (last 30 days);
  - refund waiting for Stripe;
  - paid or completed without any invoice (e.g. seller data were missing);
  - waiting for the merchant to confirm.
- Nothing is sent or changed automatically; the box is a to-do list for the team.
- Added later (ADR 0026, 0027): refunds to repay by hand; withdrawals without a
  return, returns on their way and returns ready to refund, the last three with the
  14-day refund deadline.
