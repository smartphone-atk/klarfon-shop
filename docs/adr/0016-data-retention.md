# 0016 Data retention cleanup

Status: accepted, periods to be confirmed by the lawyer. Date: 2026-10-28.

A nightly Render cron job runs `manage.py purge_old_data` (`--dry-run` only counts).

| Data | Removed | Why this period |
| --- | --- | --- |
| Guest carts (and lines) | 31 days after creation | the cart cookie is issued once and lives 30 days; afterwards nobody can reach the cart |
| Merchant link token hashes | 90 days after the link expired | until then the merchant still sees "Link abgelaufen"; the fulfilment itself stays |
| Expired admin sessions | when expired | Django's own session cleanup |

Kept, not touched by the job: orders and their lines, fulfilments, payments, invoices,
the audit log and withdrawal declarations. These are business records with legal
retention duties (commercial and tax law, up to 10 years for invoices and accounting
records). Deleting or anonymising them after their period ends is a separate,
later step once the lawyer and tax advisor confirm the periods.
