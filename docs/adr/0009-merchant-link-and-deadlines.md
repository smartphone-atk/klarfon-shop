# 0009 Merchant magic link, emails and deadlines

Status: accepted. Date: 2026-10-28.

## Decision
- When an order is paid, each Fulfilment gets a link token (32 random bytes; only the
  sha256 is stored) and its merchant one plain-text email: order number, deadline,
  link, delivery name and address, the merchant's own lines with their article number
  and the agreed purchase price. Never the customer's email, phone or other merchants.
- Emails are sent after the database transaction commits. A failed send leaves
  notified_at empty and the deadline run retries it.
- The merchant page is a server-rendered Django page (/haendler/auftrag/{token}/):
  confirm, report shipment (carrier and tracking), or reject with a reason. All changes
  go through the state machine and the audit log (actor "merchant").
- Isolation: the token is the only key; the page never takes an id from the request.
  Tests prove a token for A can neither read nor change B.
- Link lifetime: 14 days from the order. After shipped, rejected or timed out the page
  is read-only. Expired links return 410.
- Deadlines (admin-editable FulfilmentPolicy): one reminder after 12 h, timeout after
  24 h. The reminder carries a fresh link (the raw token is not stored). A timeout or
  rejection emails the team (TEAM_ALERT_EMAIL); nothing is cancelled or refunded
  automatically.
- process_fulfilment_deadlines runs every 5 minutes (a scheduler container locally,
  cron in production, session 8). No Celery yet.
- Page protection: Django CSRF on every form, a per-IP rate limit, noindex,
  no-store and Referrer-Policy same-origin. "no-referrer" was rejected: browsers then
  send "Origin: null" on form posts and Django's CSRF check refuses them.
- Local email goes to Mailpit (http://localhost:8025). The real provider is chosen
  with hosting (session 8).

## Open
- What merchants may share with the customer in the parcel (packing slip, prices):
  merchant contract, lawyer.
- AVV with merchants, since they receive the customer's name and address.
