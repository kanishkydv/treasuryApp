.DEFAULT_GOAL := help
.PHONY: help install install-dev migrate run shell superuser seed seed-snapshots \
        test test-property lint lint-fix celery-worker celery-beat loadtest clean \
        docker-build docker-solo docker-up docker-up-detached docker-down docker-logs docker-clean

VENV   := .venv
PYTHON := $(VENV)/bin/python
PIP    := $(VENV)/bin/pip
MANAGE := $(PYTHON) manage.py

help:  ## Show this help
	@awk 'BEGIN {FS = ":.*?## "} \
	     /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}' \
	     $(MAKEFILE_LIST)

# ── Local (venv) targets ─────────────────────────────────────────
$(VENV)/bin/activate: requirements.txt
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	@touch $(VENV)/bin/activate

install: $(VENV)/bin/activate  ## Install runtime dependencies

install-dev: install  ## Also install dev tools (hypothesis, locust)
	$(PIP) install -r requirements-dev.txt

migrate: install  ## Apply database migrations
	$(MANAGE) migrate

run: migrate  ## Run the dev server at :8000 (seeds users + snapshots on first run)
	$(MANAGE) seed_users     --if-empty
	$(MANAGE) seed_snapshots --if-empty
	$(MANAGE) runserver

shell: install  ## Open a Django shell
	$(MANAGE) shell

superuser: migrate  ## Create your own Django admin superuser
	$(MANAGE) createsuperuser

seed: migrate  ## Seed demo users (admin/admin, alice/alice, bob/bob)
	$(MANAGE) seed_users

seed-snapshots: migrate  ## Seed 90 days of synthetic historical curves
	$(MANAGE) seed_snapshots

test: install-dev  ## Run the full test suite (incl. hypothesis property tests)
	$(MANAGE) test liquidity --verbosity=2

test-property: install-dev  ## Run only the property-based tests
	$(MANAGE) test liquidity.tests.test_treasury_property --verbosity=2

lint: install-dev  ## Lint with ruff (no changes; exits non-zero on issues)
	$(VENV)/bin/ruff check .

lint-fix: install-dev  ## Auto-fix what ruff can safely fix, then re-format
	$(VENV)/bin/ruff check . --fix
	$(VENV)/bin/ruff format .

# ── Celery (local dev) ───────────────────────────────────────────
# Requires Redis running locally (e.g. `brew services start redis`) and
# CELERY_BROKER_URL/CACHE_URL exported. Easier path: `make docker-up`.
celery-worker: install  ## Start a Celery worker (needs Redis on :6379)
	$(VENV)/bin/celery -A treasury_app worker --loglevel=info

celery-beat: install  ## Start Celery beat (needs Redis on :6379)
	$(VENV)/bin/celery -A treasury_app beat --loglevel=info

# ── Load testing ─────────────────────────────────────────────────
loadtest: install-dev  ## Launch Locust against a running app (UI at :8089)
	$(VENV)/bin/locust -f loadtest/locustfile.py --host http://localhost:8000

clean:  ## Remove venv, database, staticfiles, and caches
	rm -rf $(VENV) db.sqlite3 data/db.sqlite3 staticfiles
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

# ── Docker targets ───────────────────────────────────────────────
docker-build:  ## Build the Docker image
	docker compose build

docker-solo:  ## Build + run as a single container on :8000 (no compose, no Redis)
	docker build -t treasury-liquidity:latest .
	docker run --rm -p 8000:8000 -v "$$(pwd)/data:/app/data" treasury-liquidity:latest

docker-up:  ## Start app + redis + celery worker + celery beat (full stack)
	docker compose up --build

docker-up-detached:  ## Same, in the background
	docker compose up --build -d

docker-down:  ## Stop all containers
	docker compose down

docker-logs:  ## Tail all container logs
	docker compose logs -f

docker-clean:  ## Stop everything and wipe the persisted DB
	docker compose down -v
	rm -rf data/
