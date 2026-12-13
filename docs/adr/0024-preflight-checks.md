# 0024 Preflight checks before a rehearsal or launch

Status: accepted. Date: 2026-10-28.

- `manage.py preflight --for staging|production` runs in the Render shell before a
  staging rehearsal and before every launch step. It prints one line per check
  (OK, WARN, FAIL) and exits with an error if anything failed.
- Checks: DEBUG off, https URLs, the Stripe key matches the environment (test key on
  staging, live key on production, never the end-to-end stand-in), webhook signing
  secret, email (real sender, team inbox, a backend that sends), object storage,
  admin (hidden path, two-factor login on, a superuser with a confirmed device),
  Sentry, backups (production only; staging has no cron jobs), Seller Profile,
  legal texts in force, active merchants with a default purchase price, at least one
  sellable part, shipping fee.
- Production is stricter: console email, no Sentry and no team inbox fail there and
  only warn on staging. Demo data (seed_demo's "Beispieldaten" seller,
  `@example.com` merchants, `.invalid` addresses) fails on production only.
- Read-only apart from the storage check, which writes, reads and deletes one small
  file under `preflight/`. That is the only way to know the bucket and keys work.
- Never prints a secret: only whether it is set and which kind it is.
- Not covered: whether Stripe accepts the key, whether the webhook endpoint in the
  Stripe dashboard lists the right events, whether mail is delivered (SPF/DKIM) and
  whether DNS and certificates work. Those stay on the checklist in
  `docs/deployment.md`.
