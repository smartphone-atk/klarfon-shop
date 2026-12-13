# 0004 Local stack, settings and CI

Status: accepted. Date: 2026-10-27.

## Decision
- Settings split into base, dev and prod. Production must pass `check --deploy`.
  HSTS starts at one hour and is raised once HTTPS works on the real domain.
- One Compose file runs Postgres, the API (gunicorn) and the storefront (Nitro
  server). `make up` creates `infra/.env` with random local secrets on first run.
- The storefront forwards /api/** to Django through a server route whose target
  is runtime config (`NUXT_API_ORIGIN`), so one image works in every environment.
- WhiteNoise serves Django static files; no separate static server for now.
- CI on GitHub Actions: ruff, migration check, tests against Postgres, prod
  deploy check, storefront typecheck and build, both Docker image builds.
- Every Action is pinned to a full commit SHA with the version in a comment.
  Releases younger than two weeks are skipped.
- The CI database uses trust authentication, so no password is stored anywhere.

## Consequences
- Migrations run in the API container entrypoint. With more than one API
  replica this moves to a separate release step (session 8).
- Node 22 is used everywhere for now. Moving to Node 24 is a later, deliberate change.
- `npm audit` reports low-severity advisories in a transitive Nuxt dependency
  (deepmerge). Revisit with the next Nuxt update.

## End-to-end test (added 2026-10-28)
- Playwright 1.63 (`e2e/`) against the real Compose stack. Stripe is replaced by a
  small local stand-in; the API only accepts `STRIPE_API_BASE` together with a
  `sk_test_` key. Payment is simulated with a webhook signed with the test secret.
- Runs in CI as its own job; on failure the service logs and Playwright traces are
  kept for 7 days.
