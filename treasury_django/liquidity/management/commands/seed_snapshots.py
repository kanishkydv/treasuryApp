"""Seed synthetic historical yield-curve snapshots for the demo.

Real production data would come from the Treasury backfill - see the
`--from-treasury` flag, which pulls every business day in the current
year. The default (synthetic) path runs in milliseconds and works
offline, which is what we want for evaluating the comparison feature.

Usage:
    python manage.py seed_snapshots                    # 90 synthetic days
    python manage.py seed_snapshots --days 365
    python manage.py seed_snapshots --from-treasury    # live backfill
"""
from __future__ import annotations

import math
import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand

from liquidity.constants import TENOR_CODES
from liquidity.models import YieldSnapshot
from liquidity.treasury import fetch_year_for_backfill, get_yield_curve


class Command(BaseCommand):
    help = 'Seed historical yield-curve snapshots (synthetic by default).'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=90,
                            help='How many synthetic days back to generate (default 90).')
        parser.add_argument('--from-treasury', action='store_true',
                            help='Backfill from the live Treasury feed for the current year.')
        parser.add_argument('--if-empty', action='store_true',
                            help='Silently no-op if any snapshots already exist '
                                 '(used by `make run` so re-runs stay quiet and offline).')

    def handle(self, *_args, **options):
        if options['if_empty'] and YieldSnapshot.objects.exists():
            return  # silent skip - avoids the Treasury network call on every `make run`
        if options['from_treasury']:
            return self._from_treasury()
        return self._synthetic(options['days'])

    # ── Live backfill ───────────────────────────────────────────
    def _from_treasury(self):
        year = date.today().year
        self.stdout.write(f'Fetching {year} from Treasury ...')
        snapshots = fetch_year_for_backfill(year)
        created = 0
        for snap in snapshots:
            try:
                d = date.fromisoformat(snap['as_of'])
            except ValueError:
                continue
            _, was_created = YieldSnapshot.objects.get_or_create(
                date=d,
                defaults={'source': snap['source'], 'yields': snap['yields']},
            )
            if was_created:
                created += 1
        self.stdout.write(self.style.SUCCESS(
            f'  [+] inserted {created} new snapshots ({len(snapshots)} returned by Treasury).'
        ))

    # ── Synthetic generator ─────────────────────────────────────
    def _synthetic(self, days: int):
        # Anchor on today's curve (live or fallback) and walk backwards.
        today_curve = get_yield_curve()
        today = date.today()
        rng = random.Random(42)  # deterministic - re-running gives the same data

        created = 0
        for offset in range(1, days + 1):
            d = today - timedelta(days=offset)
            if YieldSnapshot.objects.filter(date=d).exists():
                continue

            # Plausible drift: rates trend ~30bps higher 90 days ago,
            # plus a small per-day per-tenor jitter so curves don't look identical.
            trend = 0.30 * (offset / max(days, 1))
            yields = {}
            for tenor in TENOR_CODES:
                base = today_curve['yields'].get(tenor)
                if base is None:
                    continue
                jitter = rng.uniform(-0.04, 0.04)
                # Make the long end move slightly more than the short end.
                slope_factor = 1.0 + (TENOR_CODES.index(tenor) / len(TENOR_CODES)) * 0.4
                yields[tenor] = round(base + trend * slope_factor + jitter, 2)

            YieldSnapshot.objects.create(
                date=d, source='synthetic-seed', yields=yields,
            )
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f'  [+] generated {created} synthetic snapshots covering the past {days} days.'
        ))
        self.stdout.write(self.style.WARNING(
            '  [!] Synthetic data - for evaluating the comparison UI only.'
        ))
