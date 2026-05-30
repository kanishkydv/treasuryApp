"""Fetches the daily U.S. Treasury par yield curve.

Source: home.treasury.gov publishes an Atom/XML feed of the daily curve.
We parse the most recent entry and surface the rates by tenor.

Responses are cached via Django's cache framework for one hour; the source
updates once a day, so this is plenty fresh.

Every successful fetch also persists a YieldSnapshot row (idempotent by date)
so the dashboard can compare today against any past day.
"""
from __future__ import annotations

import logging
from datetime import datetime, date
from xml.etree import ElementTree as ET

import requests
from django.core.cache import cache

from .constants import TENORS

logger = logging.getLogger(__name__)

CACHE_KEY = 'treasury:yield_curve:v1'
CACHE_TTL_SECONDS = 60 * 60  # 1 hour
REQUEST_TIMEOUT = 10  # seconds

# XML namespaces used by the Treasury Atom feed.
NS = {
    'a': 'http://www.w3.org/2005/Atom',
    'm': 'http://schemas.microsoft.com/ado/2007/08/dataservices/metadata',
    'd': 'http://schemas.microsoft.com/ado/2007/08/dataservices',
}

# Used if the Treasury feed is unreachable so the demo never breaks.
FALLBACK_CURVE = {
    'as_of':  date.today().isoformat(),
    'source': 'fallback',
    'yields': {
        '1M': 4.31, '3M': 4.24, '6M': 4.15, '1Y': 4.02,
        '2Y': 3.89, '3Y': 3.86, '5Y': 3.94, '7Y': 4.06,
        '10Y': 4.19, '20Y': 4.51, '30Y': 4.44,
    },
}


def parse_treasury_xml(xml_bytes: bytes) -> list[dict]:
    """Parse a Treasury Atom-XML payload into a list of curve snapshots.

    Each returned dict has shape:
        {'as_of': 'YYYY-MM-DD', 'source': 'treasury.gov', 'yields': {tenor: rate}}

    Newest entries come last in the source feed; we preserve that order.
    Pulled out of the fetcher so unit tests can exercise it directly.
    """
    root = ET.fromstring(xml_bytes)
    entries = root.findall('a:entry', NS)
    snapshots: list[dict] = []
    for entry in entries:
        props = entry.find('a:content/m:properties', NS)
        if props is None:
            continue
        date_el = props.find('d:NEW_DATE', NS)
        if date_el is None or not (date_el.text or '').strip():
            continue

        as_of = date_el.text.strip()[:10]
        yields: dict[str, float] = {}
        for code, _label, _years, field, _stype in TENORS:
            cell = props.find(f'd:{field}', NS)
            if cell is not None and cell.text and cell.text.strip():
                try:
                    yields[code] = float(cell.text)
                except ValueError:
                    pass
        if yields:
            snapshots.append({'as_of': as_of, 'source': 'treasury.gov', 'yields': yields})
    return snapshots


def _fetch_year(year: int) -> list[dict]:
    """Hit the Treasury feed for a given year and return all daily snapshots."""
    url = (
        'https://home.treasury.gov/resource-center/data-chart-center/'
        'interest-rates/pages/xml'
        f'?data=daily_treasury_yield_curve&field_tdr_date_value={year}'
    )
    response = requests.get(
        url,
        headers={'Accept': 'application/xml,application/atom+xml'},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return parse_treasury_xml(response.content)


def _fetch_latest() -> dict:
    """Return the most recent daily snapshot from Treasury."""
    snapshots = _fetch_year(datetime.utcnow().year)
    if not snapshots:
        raise ValueError('Treasury feed contained no dated entries')
    return snapshots[-1]


def get_yield_curve(force_refresh: bool = False) -> dict:
    """Return the latest curve, hitting the in-process cache first.

    On a successful live fetch the result is also persisted as a
    YieldSnapshot (idempotent by date).
    """
    if not force_refresh:
        cached = cache.get(CACHE_KEY)
        if cached:
            return cached

    try:
        curve = _fetch_latest()
    except Exception as exc:
        logger.warning('Treasury fetch failed (%s); using fallback', exc)
        curve = FALLBACK_CURVE
        # Cache the fallback briefly so we don't hammer Treasury on every request.
        cache.set(CACHE_KEY, curve, timeout=5 * 60)
        return curve

    _persist_snapshot(curve)
    cache.set(CACHE_KEY, curve, timeout=CACHE_TTL_SECONDS)
    return curve


def fetch_year_for_backfill(year: int) -> list[dict]:
    """Public hook for the snapshot_curve management command."""
    return _fetch_year(year)


def _persist_snapshot(curve: dict) -> None:
    """Save a YieldSnapshot row for this curve if we don't already have one
    for the same date. Never raises - snapshotting is best-effort."""
    try:
        from .models import YieldSnapshot  # late import: avoids app-loading races
        from datetime import date as _date
        as_of = _date.fromisoformat(curve['as_of'])
        YieldSnapshot.objects.get_or_create(
            date=as_of,
            defaults={
                'source': curve.get('source', 'unknown'),
                'yields': curve.get('yields', {}),
            },
        )
    except Exception:
        logger.warning('Failed to persist yield snapshot', exc_info=True)


def chart_data(curve: dict) -> list[dict]:
    """Shape the curve for the front-end chart library.

    Returns one entry per tenor that actually has a published yield,
    in the canonical short->long order.
    """
    return [
        {'code': code, 'label': label, 'years': years, 'yield': curve['yields'][code]}
        for code, label, years, _field, _stype in TENORS
        if code in curve['yields']
    ]
