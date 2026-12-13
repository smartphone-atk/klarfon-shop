# Klarfon

Online shop for smartphone spare parts. Django + DRF API, Nuxt storefront,
Stripe Checkout. Project brief and rules: `CLAUDE.md`. Decisions: `docs/adr/`.

## Start everything

Requirements: Docker with Compose, Make, Python 3.

```sh
make up      # first run creates infra/.env with random local secrets
make seed    # demo merchants and parts
```

- Storefront: http://localhost:3000/teile/iphone-13-display-incell
- Local email inbox (merchant and team emails): http://localhost:8025
- Django admin: http://localhost:8000/admin/ (create a user with
  `docker compose -f infra/docker-compose.yml exec api python manage.py createsuperuser`)

`make down` stops the stack. `make logs` follows the logs.

## Develop and test

Backend tests and lint run on the host, against the Postgres container:

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r apps/api/requirements-dev.txt
(cd apps/storefront && npm ci)
make test     # API tests, then storefront unit tests
make lint     # ruff + storefront typecheck
make format   # ruff autofix and format
```

CI runs the same checks on every pull request, plus the production deploy
check, both Docker image builds and the end-to-end test.

## End-to-end test

```sh
make e2e
```

Starts the stack with a local Stripe stand-in (`infra/docker-compose.e2e.yml`,
`e2e/stripe_fake.py`, test keys only) and runs a browser through the shop on a phone
viewport: device and product pages, cart, checkout, a signed payment webhook, the
order page, the confirmation email with invoice (Mailpit), the merchant email, the
withdrawal form, the legal pages and the security headers. Any console error, failed
request or CSP violation fails it. Afterwards `make up` returns to the normal stack.

## Stripe test payment

Put Stripe TEST keys into `infra/.env` (never live keys), then run `make up`
again and forward webhooks:

```sh
stripe listen --forward-to localhost:8000/api/v1/stripe/webhook/
```

Copy the printed `whsec_...` into `STRIPE_WEBHOOK_SECRET` in `infra/.env`,
run `make up` again and order with test card 4242 4242 4242 4242.

## Production

Hosting is Render (Frankfurt), defined in `render.yaml`; files and backups go to
Hetzner Object Storage. Setup, domains, deploys, rollback, two-factor admin login,
monitoring and the restore drill: `docs/deployment.md`.

Local Postgres is version 17 (same as production). The first `make up` after this
change starts with an empty local database; run `make seed` again.
