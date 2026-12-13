# 0006 Audit log

Status: accepted. Date: 2026-10-27.

## Decision
- One append-only AuditLog table: time, actor (user or label such as "stripe"),
  action, object, before and after values.
- Entries are written inside the same database transaction as the change, so a
  rolled-back change leaves no entry and a committed change always has one.
- Logged now: every order and fulfilment state change, every admin add or change
  of merchants, parts, offers (including quality grade) and purchase terms.
- The audit log is read-only in the admin: no add, change or delete.

## Open
- Retention period, together with the invoice retention question for the tax advisor.
- Personal data: entries hold ids and field values, not customer addresses. Keep it so.
