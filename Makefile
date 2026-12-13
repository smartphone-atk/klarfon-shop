SHELL := /bin/bash
COMPOSE := docker compose -f infra/docker-compose.yml
API := apps/api

.PHONY: up down logs seed test lint format check e2e

## Start the full stack (creates infra/.env on first run)
up: infra/.env
	$(COMPOSE) up -d --build --wait
	@echo "Storefront: http://localhost:3000   Admin: http://localhost:8000/admin/   Mail: http://localhost:8025"

infra/.env:
	python3 infra/make_env.py

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

seed:
	$(COMPOSE) exec api python manage.py seed_demo

## Backend tests on the host against the Postgres container
test: infra/.env
	set -a; source infra/.env; set +a; \
	export DATABASE_URL="$${DATABASE_URL/@postgres:/@localhost:}"; \
	cd $(API) && python -m pytest -q
	cd apps/storefront && npm test

lint:
	cd $(API) && ruff check . && ruff format --check .
	cd apps/storefront && npm run typecheck

format:
	cd $(API) && ruff check --fix . && ruff format .

## Browser test of the whole shop with a Stripe stand-in (see e2e/)
E2E_COMPOSE := docker compose -f infra/docker-compose.yml -f infra/docker-compose.e2e.yml
e2e: infra/.env
	$(E2E_COMPOSE) up -d --build --wait
	$(E2E_COMPOSE) exec -T api python manage.py seed_demo
	cd e2e && npm ci && npx playwright install chromium && npx playwright test
