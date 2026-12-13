# 0001 Framework versions

Status: accepted (Nuxt 4 confirmed 2026-10-27). Date: 2026-10-27.

## Decision
- Django 6.0.9, Django REST framework 3.18.3, psycopg 3.3.6, stripe-python 16.0.1.
- Nuxt 4.6.2 instead of Nuxt 3.

## Why
- Django 6.1 exists, but pytest-django 4.14 only declares support up to 6.0.
  DRF supports both. Moving to 6.1 is one line once the test tooling declares it.
- Nuxt 4 is the current major line (4.6.x, October 2026). Nuxt 3 only receives
  maintenance releases (3.21.11, August 2026). Starting on 3 means a migration later.
  4.6.3 was released on the day of this decision, so 4.6.2 is pinned.
- stripe-python 16 pins Stripe API version 2026-09-30.endive.

## Consequences
- CLAUDE.md now says Nuxt 4. Nuxt 4 uses the `app/` directory layout.
- Versions are pinned exactly. Upgrades are deliberate commits.
