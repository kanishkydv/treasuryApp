"""Load test for the liquidity desk API.

Run with the app already up (e.g. `make run` or `make docker-up`) and demo
users seeded (`make seed`).

    locust -f loadtest/locustfile.py --host http://localhost:8000

Open http://localhost:8089 for the Locust web UI, or run headless:

    locust -f loadtest/locustfile.py --host http://localhost:8000 \\
           --users 50 --spawn-rate 10 --run-time 60s --headless

The traffic mix is weighted toward POST /api/orders/ since that's the
endpoint most likely to be the bottleneck in production - every request
acquires the cached curve, validates input, and writes a row.
"""
from __future__ import annotations

import random

from locust import HttpUser, between, task

TENORS = ['1M', '3M', '6M', '1Y', '2Y', '3Y', '5Y', '7Y', '10Y', '20Y', '30Y']
AMOUNTS = [100_000, 250_000, 500_000, 1_000_000, 5_000_000, 10_000_000]


class LiquidityDeskUser(HttpUser):
    """A user that submits orders, inspects their history, and peeks at the curve."""

    # Real desk operators don't hammer keys - pace requests realistically.
    wait_time = between(0.3, 1.5)

    def on_start(self):
        # HTTP Basic for the API. Demo creds - created by `make seed`.
        self.client.auth = ('alice', 'alice')

    @task(6)
    def submit_order(self):
        # The bulk of the load. Order endpoint is the hottest write path.
        payload = {
            'tenor':  random.choice(TENORS),
            'amount': random.choice(AMOUNTS),
        }
        with self.client.post(
            '/api/orders/', json=payload, name='POST /api/orders/',
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f'expected 201, got {response.status_code}: {response.text[:200]}')

    @task(3)
    def list_my_orders(self):
        self.client.get('/api/orders/', name='GET /api/orders/')

    @task(2)
    def get_current_curve(self):
        self.client.get('/api/yields/', name='GET /api/yields/')

    @task(1)
    def list_snapshots(self):
        self.client.get('/api/snapshots/', name='GET /api/snapshots/')


class StaffUser(HttpUser):
    """A staff user - sees every order. Low weight; rarer in real traffic."""
    weight = 1   # vs default 1 on LiquidityDeskUser; tune via --tags or weights
    wait_time = between(1, 4)

    def on_start(self):
        self.client.auth = ('admin', 'admin')

    @task
    def list_all_orders(self):
        self.client.get('/api/orders/?page_size=50', name='GET /api/orders/ (admin)')
