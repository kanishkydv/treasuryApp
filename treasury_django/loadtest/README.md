# Load testing

Locust file targeting the REST API. Two user classes:

- **`LiquidityDeskUser`** - a regular trader. Weighted toward `POST /api/orders/` since that's the write-heavy hot path (curve lookup -> validation -> row insert).
- **`StaffUser`** - admin reading the full order book. Realistic mix has far fewer of these.

## Quick start

```bash
# 1. App + demo users up
make run        # in one terminal
make seed       # in another (creates alice / bob / admin)

# 2. Install locust (one-time)
pip install locust

# 3. Web UI mode - open http://localhost:8089
locust -f loadtest/locustfile.py --host http://localhost:8000

# 4. Or headless - 50 users ramping at 10/s for 60s
locust -f loadtest/locustfile.py --host http://localhost:8000 \
       --users 50 --spawn-rate 10 --run-time 60s --headless --print-stats
```

## What to look for

- **p95 latency on `POST /api/orders/`** under sustained load. Anything over a few hundred ms is the curve lookup blocking - that's exactly the case Celery beat exists to prevent (warm cache means the lookup is sub-millisecond).
- **Error rate** during the first second of a run, before the cache primes. With Celery beat keeping the cache warm in prod, this should be flat.
- **`GET /api/orders/` scaling** as the orders table grows - the `(user, submitted_at desc)` index in `Order.Meta` keeps the per-user query fast.

## Notes

- Locust isn't pulled in by `requirements.txt` - it's only in `requirements-dev.txt` so it doesn't bloat production images.
- The demo creds (`alice/alice`) are passed via HTTP Basic. Production would use API tokens or session cookies.
