# Deployment on Render

Decisions: ADR 0012 (hosting, domains, deploys), 0013 (files, backups), 0014 (security,
monitoring). Everything below is done by the owner in the providers' dashboards.
Never paste keys into the repository, a chat or an issue.

Prices change. Check the current prices on each provider's pricing page before
creating anything.

## 1. Accounts

1. **Render**: create a workspace and connect GitHub (only the Klarfon repository).
2. **Hetzner Cloud**: create a project "Klarfon". Under Object Storage create three
   buckets in **Falkenstein (fsn1)**: `klarfon-files`, `klarfon-staging-files`,
   `klarfon-backups`. Keep them private. Enable versioning on all three if offered.
   Create S3 credentials (access key and secret key) and keep them for step 3.
3. **Sentry**: create an organisation and choose **EU (Frankfurt)** as data storage
   location. This cannot be changed later. Create two projects: **api** (Django) and
   **storefront** (Nuxt), and copy both DSNs. In each project: Settings > Security &
   Privacy > turn on **Prevent Storing of IP Addresses** and **Data Scrubber**.
4. **Email provider** (decided later): you need SMTP login data. It becomes one
   setting, `EMAIL_URL`: scheme `smtp+tls`, then SMTP login, SMTP key, host and port
   587, written as a URL as described in the django-environ docs ("Email settings").
   Set up SPF, DKIM and DMARC for `klarfon.de` as the provider describes.
5. **Backup key** on your own computer (install `age`, https://age-encryption.org):
   ```sh
   age-keygen -o klarfon-backup-key.txt
   ```
   The file holds the private key. Store it offline (password manager and a USB
   stick in a safe place). Without it, backups cannot be read. The printed line
   `Public key: age1...` is what the server gets.

## 2. Create the Blueprint

Render dashboard > New > Blueprint > choose the repository. Render reads
`render.yaml` and creates the project "klarfon" with the environments "production"
and "staging". The `production` branch does not exist yet; create it once from the
GitHub Actions tab with the workflow **Deploy production** (step 6).

Render asks for the values marked `sync: false`:

| Key | Value |
| --- | --- |
| `ADMIN_URL` | a path only you know, ending in `/`, e.g. `verwaltung-7f3k/` |
| `MERCHANT_ACCOUNT_ID`, `MERCHANT_DATA_SOURCE_ID` | from `docs/merchant-center-setup.md`, or leave empty for now |
| `BACKUP_AGE_RECIPIENT` | the `age1...` public key from step 1.5 |
| `NUXT_PUBLIC_SENTRY_DSN` | DSN of the Sentry project **storefront** (step 1.3), or empty |

## 3. Secrets in the environment groups

Render dashboard > Environment Groups > `klarfon-production` (and the same for
`klarfon-staging`, with **test** keys). Add:

| Key | Value |
| --- | --- |
| `STRIPE_SECRET_KEY` | production: live key, staging: test key (`sk_test_...`) |
| `STRIPE_WEBHOOK_SECRET` | from the webhook endpoint in step 5 |
| `EMAIL_URL` | from step 1.4; until then staging can use `consolemail://` |
| `TEAM_ALERT_EMAIL` | the team inbox for alerts |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | Hetzner S3 credentials |
| `SENTRY_DSN` | DSN of the Sentry project **api** (step 1.3) |

Check the remaining values in the group (bucket names, sender address) and change
them if yours differ. After saving, redeploy the services of that environment.

## 4. Domains and DNS

In Render, the services already carry their domains from `render.yaml`:

- `klarfon.de` and `klarfon.com` on `klarfon-shop` (Render adds the `www` variants)
- `api.klarfon.de` on `klarfon-api`
- `staging.klarfon.de` and `staging-api.klarfon.de` on the staging services

Each domain shows the DNS records to create at your registrar (apex: an A record;
subdomains: a CNAME to the service's `onrender.com` name). Remove AAAA records for
these names. Render issues the certificates itself once DNS resolves.
`klarfon.com` and all `www` names redirect permanently to `https://klarfon.de`.

When all domains work over HTTPS for a week, raise HSTS: `SECURE_HSTS_SECONDS` in
the group and `NUXT_HSTS_SECONDS` on the shop to `31536000`.

## 5. Stripe webhook

Stripe dashboard > Developers > Webhooks > Add endpoint:
`https://api.klarfon.de/api/v1/stripe/webhook/` (staging: `staging-api...` in test
mode). Events: `checkout.session.completed`,
`checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`,
`checkout.session.expired`, and for refunds (ADR 0022) `refund.updated` and
`refund.failed`. Copy the signing secret into `STRIPE_WEBHOOK_SECRET`.

## 6. Deploying

- **Staging** deploys by itself when a pull request is merged into `main` and CI is
  green.
- **Production**: GitHub > Actions > **Deploy production** > Run workflow. Empty input
  deploys the latest `main`. The workflow only moves `production` forward to a
  commit that is on `main`; Render deploys once CI passed for it. Migrations run
  before the new version starts; if they fail, the old version keeps running.
- **Rollback**: Render dashboard > service > Events > pick the last good deploy >
  Rollback. Then fix forward on `main`. Database migrations are not rolled back by
  this; write migrations that the previous version can live with.

Optional: GitHub > Settings > Environments > `production` > required reviewers, so a
second person confirms each production deploy.

## 7. First admin user and two-factor login

Render dashboard > `klarfon-api` > Shell:

```sh
python manage.py createsuperuser
python manage.py setup_2fa <username>
```

Scan the QR code with an authenticator app (e.g. Aegis, 2FAS, Google Authenticator).
The admin is at `https://api.klarfon.de/<ADMIN_URL>`. Lost phone: run `setup_2fa`
again from the Shell; it replaces the old device.

## 8. Monitoring

- **Errors**: Sentry emails new issues. Set an alert rule for "a new issue is
  created" to the team inbox.
- **Uptime**: add `https://klarfon.de/healthz` and `https://api.klarfon.de/healthz/`
  to an uptime monitor (e.g. UptimeRobot or Better Stack free plan), checked every
  5 minutes, alerts to the team inbox.
- **Business alerts** arrive at `TEAM_ALERT_EMAIL`: payment amount mismatch, webhook
  failures, blocked invoices, failed backups, merchant rejections and timeouts.

## 9. Backups and the restore drill

Render keeps point-in-time recovery for 3 days (Hobby) or 7 days (Pro): database >
Recovery. The cron job `klarfon-backup` stores an encrypted dump every night in
`klarfon-backups` (kept 35 days, plus the first of each month).

Restore drill, once per quarter, on your computer (never into production):

```sh
# 1. download the newest file from klarfon-backups (Hetzner console or any S3 tool)
age --decrypt -i klarfon-backup-key.txt klarfon-YYYYMMDD-HHMMSS.dump.age > klarfon.dump
# 2. restore into an empty local database
createdb klarfon_restore
pg_restore --no-owner --dbname=klarfon_restore klarfon.dump
# 3. check: latest order and invoice numbers are there
psql klarfon_restore -c "select number, created_at from orders_order order by id desc limit 3;"
psql klarfon_restore -c "select number from invoicing_invoice order by id desc limit 3;"
# 4. delete the decrypted copies
dropdb klarfon_restore && rm klarfon.dump
```

Write the date and result into the team notes. If the drill fails, fix the backup
first.

## 10. Before going live

Run the preflight in the API shell first, on staging before a rehearsal and on
production before launch (ADR 0024). It lists every gap it finds and ends with an
error while anything fails:

```sh
python manage.py preflight --for staging     # or: --for production
```

- [ ] `preflight --for production` passes without failures
- [ ] Real company data in Seller Profile (admin) and the lawyer's legal texts
- [ ] Tax advisor checked invoices (numbering, VAT lines, cancellation invoices)
- [ ] The staging rehearsal in `docs/staging-rehearsal.md` done, every step as
      described or with an issue open
- [ ] Email provider live, SPF/DKIM/DMARC pass (send a test to mail-tester.com)
- [ ] Restore drill done once
- [ ] Photos uploaded before this release cleaned once in the API shell:
      `python manage.py build_image_variants --clean-originals` (removes GPS and camera
      data; new uploads are cleaned automatically)
- [ ] Uptime monitor and Sentry alerts reach the team inbox
- [ ] `NUXT_PUBLIC_INDEXABLE` is not `false` on production; Search Console set up
