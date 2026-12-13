# 0014 Admin security, headers and monitoring

Status: accepted. Date: 2026-10-28.

## Admin
- Two-factor login with `django-otp` (TOTP, 1.7.5): the admin site requires a verified
  device in production (`ADMIN_REQUIRE_2FA`). Devices are set up with
  `manage.py setup_2fa <username>`, which prints a QR code for an authenticator app.
  A user with exactly one device does not have to pick it on the login form; the code
  is still checked against that device only.
- Admin login attempts are limited per client IP (`ADMIN_LOGIN_RATE`); django-otp also
  throttles wrong codes per device.
- Admin path comes from `ADMIN_URL` (not `/admin/` in production). This only reduces
  noise from scanners; 2FA is the real protection.

## Headers
- Django 6 built-in CSP (`SECURE_CSP`): `default-src 'self'`, no framing, no plugins.
  HSTS starts at one hour and is raised to one year after HTTPS is confirmed on all
  domains.
- Storefront sets CSP, frame, referrer and permissions headers from a server
  middleware. Nuxt's hydration needs inline scripts, so `script-src` allows
  `'unsafe-inline'` but no other origins. Nonces can come later. Images are allowed
  from any https origin; local Docker adds `http://localhost:8000`
  (`NUXT_CSP_IMG_SRC`).
- Django pages use no inline styles or scripts (merchant page CSS is a static file).
- Checked in a browser against the production images: admin with 2FA, merchant
  CSS, all storefront pages and the cart run without CSP violations.

## Monitoring
- Errors: Sentry, EU data region (Frankfurt; chosen when creating the organisation and
  not changeable later), one project each for API and storefront, no tracing, no
  session replay, IP addresses not stored (project setting).
- Reports carry the error and the path only. Guest order links have the access code
  in their query, so every URL loses its query; cookies, cookie/referrer headers,
  bodies and local variables are never sent. Both SDKs use `data_collection` with
  everything off, plus our own scrubbing before sending (`config/sentry.py`,
  `app/utils/privacy.ts`). Checked against real SDK output in tests and in the
  production image.
- Storefront: `@sentry/nuxt` 11.9.0, enabled only when `NUXT_PUBLIC_SENTRY_DSN` is
  set; the CSP then allows `connect-src` to that DSN's ingest origin only. Source maps
  are not uploaded (would need an auth token at build time), so browser stack traces
  are minified. Installing it needs `npm install --legacy-peer-deps` once, because
  npm wrongly checks its optional `nitro` 3 peer against our Vite 8; `npm ci` works
  normally with the lockfile.
- Data protection: the privacy policy must mention error reporting to Sentry
  (processor in the EU, data processing agreement with Sentry). Lawyer review.
- Health: `/healthz/` on the API checks the database; `/healthz` on the storefront
  checks that Nuxt answers. Render uses them for deploys; an external uptime monitor
  checks both every few minutes.
- Business alerts by email to `TEAM_ALERT_EMAIL`: webhook amount mismatch, webhook
  processing errors (Stripe retries; the event is not marked as handled), blocked
  invoices, failed backups.
