# 0012 Hosting on Render, domains and deploys

Status: accepted. Date: 2026-10-28.

## Hosting
- Render, region Frankfurt, defined as a Blueprint in `render.yaml` (validated against
  Render's published JSON schema). Render terminates TLS and manages certificates, so
  there is no own reverse proxy or server to patch.
- Services per environment: `api` (Django, Docker), `storefront` (Nuxt SSR, Docker),
  Postgres 17 and cron jobs for merchant deadlines, the Merchant Center sync and
  backups. Local Compose and CI use Postgres 17 as well, matching the `pg_dump`
  shipped in the API image (Debian 13).
- Migrations run once per deploy as Render's pre-deploy command, never at container
  start. Locally the entrypoint still migrates (`RUN_MIGRATIONS=1` in Compose).
- Prices change; the plans in `render.yaml` are the smallest paid ones and can be
  raised in the dashboard. Costs are checked by the owner before creating the
  Blueprint.

## Domains
- `klarfon.de` (and `www.klarfon.de`) serve the storefront. `api.klarfon.de` serves
  Django: admin, merchant pages, product images and the Stripe webhook.
- `klarfon.com` and `www.klarfon.com` redirect permanently to `https://klarfon.de`
  (one canonical shop for search engines). The redirect is done by the storefront for
  any host other than the canonical one.

## Environments and deploys
- Staging: branch `main`, deploys automatically once CI checks pass, not indexable
  (`NUXT_PUBLIC_INDEXABLE=false`), Stripe test keys only.
- Production: branch `production`, also deploys only after checks pass. The branch
  moves only through the manual GitHub workflow "Deploy production", which
  fast-forwards it to a commit already on `main`. No force pushes.
- Secrets are entered in the Render dashboard (`sync: false`), never in the
  repository.

## Client IP behind the proxies
- Requests reach Django through Render's proxy, and storefront API calls also through
  the Nuxt proxy. Rate limits need the real client IP: the storefront forwards it in
  `X-Klarfon-Client-IP` together with a shared secret (`PROXY_SECRET`). Without a
  valid secret, Django uses the last `X-Forwarded-For` entry added by Render
  (`TRUST_X_FORWARDED_FOR`), else `REMOTE_ADDR`.
