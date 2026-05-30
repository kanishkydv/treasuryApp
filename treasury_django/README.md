# Treasury Liquidity Desk (Django)

A small full-stack Django app for a bank's liquidity desk. It pulls the daily U.S. Treasury par yield curve, plots it (with optional historical overlays), lets a user submit a purchase order for a specific tenor and amount, and shows the history of orders submitted. Multi-user - each user sees their own book; admin/staff sees everyone's.

## Stack

| Layer | Choice | Why |
|---|---|---|
| Framework | Django 5 | ORM, forms, admin, auth, caching, and CSRF protection all built in. |
| API | Django REST Framework | Session + Basic auth, pagination, browsable API. |
| DB | SQLite locally, anything via `dj-database-url` in dev/prod | Zero-config persistence locally; portable URL syntax for Postgres elsewhere. |
| Cache + broker | Redis (Docker) / locmem (local) | Shared cache across web + worker; Celery broker on the same instance. |
| Background work | Celery + Celery Beat | Daily Treasury refresh runs in the worker, never on the request path. |
| Web server | gunicorn + WhiteNoise (Docker) / `runserver` (local) | Production-shaped image; comfy dev loop. |
| Treasury data | `home.treasury.gov` Atom feed | Parsed with the stdlib `ElementTree`, cached via `django.core.cache`. |
| Rendering | Django templates + Chart.js | Server-rendered HTML with a sprinkle of JS for the chart. |

## Running it

Pick whichever you prefer - both end up at <http://localhost:8000/>.

**With Make** (simplest, needs Python 3.10+):

```bash
make run                  # creates venv, installs deps, migrates, serves
make seed                 # in another terminal - create demo users
make seed-snapshots       # populate 90 days of synthetic historical curves
```

**With Docker (single container, no compose)** - simplest containerised path. No Redis, no Celery. The cache falls back to in-process locmem; the request path still has an inline Treasury fetch as the cold-cache safety net:

```bash
make docker-solo
# or by hand:
docker build -t treasury-liquidity .
docker run --rm -p 8000:8000 -v "$(pwd)/data:/app/data" treasury-liquidity
```

You lose the background curve refresh - that's the only thing the Celery stack adds.

**With Docker Compose** (full stack: app + Redis + Celery worker + Celery beat) - production-shaped, no Python install required:

```bash
make docker-up            # or: docker compose up --build
# In another terminal, seed once the container is up:
docker compose exec app python manage.py seed_users
docker compose exec app python manage.py seed_snapshots
```

Then log in at <http://localhost:8000/login/> with `alice / alice`, `bob / bob`, or `admin / admin`.

`make help` lists every target.

## Configuration

Per-environment config lives in `config/`:

```
config/
├── local.yml    # functional - sqlite, debug on
├── dev.yml      # template - fill in before deploying
└── prod.yml     # template - fill in before deploying
```

`APP_ENV` selects which file is loaded (default `local`):

```bash
APP_ENV=prod python manage.py runserver
```

Schema for each file:

```yaml
secret_key: <string>
debug: true | false
database:
  url: sqlite:///db.sqlite3
  # or: postgresql://USER:PASSWORD@HOST:5432/DBNAME
```

Environment variables (`SECRET_KEY`, `DATABASE_URL`, `DEBUG`) take precedence over the YAML - useful when the same image runs in multiple environments and only the secrets change.

## Auth model

Django's built-in `User` model. Each `Order` has a `user` FK protected with `on_delete=PROTECT` so deleting an account never deletes a financial record (deactivate via `is_active=False` instead).

- **Regular users** see only their own orders and submit on their own behalf.
- **Staff users** (`is_staff=True`) see every order - the history table grows a "User" column for them.
- The `/admin/` site is registered for `Order` and `YieldSnapshot` with sensible filters and search.

I considered a separate `Account` model (one account, many users) but it didn't seem worth the complexity at this scope. The natural extension if/when you need multiple traders sharing one institutional book is to add `Account` and switch `Order.user` -> `Order.account` + `Order.submitted_by`.

## Timezone

`TIME_ZONE = 'America/New_York'`, `USE_TZ = True`. Datetimes are stored as UTC in the DB and rendered as ET in templates (`EST`/`EDT` shown in timestamps via the `T` format spec).

## Historical curves

Every successful Treasury fetch persists a `YieldSnapshot` row (idempotent on `date`). The dashboard has a "Compare to" selector - when active, the chart overlays today's curve against the closest historical snapshot, the readout shows the bps move, and the tooltip shows both values plus the delta.

`make seed-snapshots` populates 90 days of deterministic synthetic data so the comparison UI has something to render on first run. For real historical backfill from Treasury: `python manage.py seed_snapshots --from-treasury`.

## REST API

Mounted at `/api/`. Session auth (cookies) or HTTP Basic. Browsable via DRF's UI.

| Method | Path | Description |
|---|---|---|
| `GET`  | `/api/yields/`              | Current live curve. |
| `GET`  | `/api/snapshots/`           | Paginated list of stored daily snapshots. |
| `GET`  | `/api/snapshots/<date>/`    | One snapshot (date = `YYYY-MM-DD`). |
| `GET`  | `/api/orders/`              | Your orders (everyone's if you're staff). |
| `POST` | `/api/orders/`              | Submit `{ "tenor": "10Y", "amount": 1000000 }`. |
| `GET`  | `/api/orders/<order_id>/`   | One of your orders. |

Example:

```bash
curl -u alice:alice http://localhost:8000/api/yields/
curl -u alice:alice -X POST http://localhost:8000/api/orders/ \
     -H 'Content-Type: application/json' \
     -d '{"tenor":"10Y","amount":1000000}'
```

## Order analytics

The order-history card opens with a summary strip and a filter bar:

- **Total notional** - `Σ(amount)` across the filtered set.
- **Weighted-avg yield** - `Σ(amount × yield_locked) / Σ(amount)`, computed in a single SQL aggregate. Renders as `-` for an empty set so divide-by-zero never reaches the template.
- **Orders count** with a thin concentration bar underneath - three segments (bills / notes / bonds) sized by notional share. Hover for the exact dollar amount per segment. Zero-share segments aren't rendered, so a filtered-to-one-type view shows a single full bar.

The filter bar exposes `security_type` (pills, auto-submit), `status` (dropdown, auto-submit), and a `date_from / date_to` range (manual Apply - auto-submitting on date entry would surprise users mid-pick).

Filters are query-string driven (`?security_type=NOTE&date_from=...`) so URLs are shareable and the back button works. Stats and the concentration bar reflect the filtered set, not the full book - otherwise the filters wouldn't show their work; the heading shows e.g. `(8 of 24)` to keep the absolute count visible.

The historical-curve comparison (`?compare=...`) and the filter params coexist - flipping a comparison preserves filters, and changing filters preserves the comparison. The "Clear filters" link drops filters but keeps the comparison.

## Layout

```
treasury_django/
├── Dockerfile, docker-compose.yml, Makefile, requirements.txt
├── config/
│   ├── local.yml          # sqlite, debug on
│   ├── dev.yml            # template, empty
│   └── prod.yml           # template, empty
├── manage.py
├── treasury_app/          # project: settings, urls, wsgi
└── liquidity/             # the one app
    ├── constants.py       # tenors + security-type mappings
    ├── treasury.py        # XML parser + cached fetcher + snapshot persister
    ├── models.py          # Order, YieldSnapshot
    ├── forms.py           # OrderForm
    ├── views.py           # dashboard (PRG, login_required)
    ├── serializers.py     # DRF serializers
    ├── api_views.py       # DRF endpoints
    ├── api_urls.py
    ├── urls.py            # dashboard route
    ├── admin.py
    ├── management/commands/
    │   ├── seed_users.py
    │   └── seed_snapshots.py
    ├── tests/
    │   ├── fixtures/treasury_sample.xml
    │   ├── test_treasury.py
    │   ├── test_views.py
    │   └── test_api.py
    ├── templates/
    │   ├── liquidity/{base,dashboard}.html
    │   └── registration/login.html
    └── static/liquidity/style.css
```

## Design decisions

- **Bills, Notes, and Bonds are surfaced separately.** A tenor uniquely determines the instrument (1M-1Y -> Bill, 2Y-10Y -> Note, 20Y-30Y -> Bond). The tenor selector is grouped under those three headers; `Order` stores `security_type` as its own column; the history table shows it as a coloured tag.
- **Yield is locked server-side.** The form (and the DRF serializer) accept only `tenor` and `amount`. The server re-reads the current curve and stamps the yield, security type, and user onto the row. Trusting any of those from the client would let a malicious user record a fictitious order or impersonate someone else.
- **Snapshots are best-effort.** A failed snapshot persist never fails the request - it's a side-effect, logged with `logger.warning`. The cached fallback curve is also never persisted (we don't want fake data in the historical table).
- **YAML for non-secret config, env vars for secrets.** Local dev gets everything from `config/local.yml`. Production sets `DATABASE_URL` and `SECRET_KEY` via env vars; the YAML is left as a template documenting the schema.
- **DRF over hand-rolled JSON.** The old `/api/yields/` was a one-liner; once a real endpoint surface emerged (snapshots, orders, both per-user and admin views), DRF starts paying for itself with pagination, authentication, and the browsable API.

## Background refresh (Celery)

The Treasury fetch shouldn't sit on a user's request path. In the Docker stack, three services share the image:

- **`app`** - gunicorn + WhiteNoise on `:8000`.
- **`celery-worker`** - executes background tasks.
- **`celery-beat`** - schedules them. `liquidity.tasks.refresh_yield_curve` runs Mon–Fri at 5:15pm ET (Treasury publishes by ~4:30pm), priming the Redis cache so the next user request reads it in microseconds.
- **`redis`** - broker + shared cache.

The inline `requests.get` in `treasury.py` stays as a safety net for the cold-cache case (e.g. very first request after a deploy) and for local dev where Redis isn't running. `make run` works without Redis; the cache is per-process locmem and refreshes on each fetch.

Force a refresh manually:

```bash
docker compose exec celery-worker celery -A treasury_app call liquidity.tasks.refresh_yield_curve
```

## Production rendering

The Dockerfile runs `collectstatic` at build time and serves with **gunicorn** + **WhiteNoise** (manifest storage = hashed filenames for cache-busting). Local dev still uses `runserver` via `make run`. To exercise the production path locally:

```bash
make docker-up           # gunicorn behind compose
```

## Tests

```bash
make test            # everything
make test-property   # only the Hypothesis property tests
```

Three test files:

- **`tests/test_treasury.py`** - fixture-driven parser tests, mocked-HTTP `get_yield_curve` (success / fallback / cache / snapshot side-effect).
- **`tests/test_treasury_property.py`** - Hypothesis property tests. Generates random Atom-shaped XML with arbitrary tenor presence, null cells, and date orderings; asserts the parser never raises, preserves feed order, drops null/missing cells, and never emits a yield outside the input.
- **`tests/test_views.py`** + **`tests/test_api.py`** - integration coverage for auth, the order flow, the server-side yield-lock, per-user filtering, the DRF endpoints, and the analytics layer (filter narrowing, weighted-yield math, concentration-bar percentages summing to 100%, empty-set divide-by-zero safety).

## Linting

```bash
make lint        # ruff check
make lint-fix    # auto-fix + format
```

Config in `ruff.toml`. Conservative starter set (`E`, `F`, `W`, `B`) - pyflakes errors, pycodestyle, and bugbear. Auto-generated migrations and the loadtest dir are excluded. Tighten later by adding `I` (isort), `UP` (pyupgrade), or `SIM` (simplify) to the `select` list.

## Load testing

Locust file at `loadtest/locustfile.py`. Two user classes - `LiquidityDeskUser` (weighted toward `POST /api/orders/`) and `StaffUser` (admin reads). See `loadtest/README.md` for invocation.

```bash
make loadtest        # Locust web UI on :8089
```

The whole point of the Celery setup above is to keep `POST /api/orders/` p95 flat under load - every order needs the current curve, and a cold cache hammering Treasury would tank latency.

## What I'd add with more time

- **`Account` multi-tenancy.** Multiple users sharing one institutional book - `Account` model, `Order.account` + `Order.submitted_by`, permissions on membership.
- **Order lifecycle.** Today everything stays `PENDING`. A real desk has `FILLED` -> `SETTLED` transitions with timestamps; another Celery task could simulate fills.
- **Observability.** Structured logging, Sentry hookup, request IDs through the worker, Celery task metrics.
