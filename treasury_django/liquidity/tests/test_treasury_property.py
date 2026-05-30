"""Property-based tests for the Treasury XML parser.

`tests/test_treasury.py` covers known-good inputs against a real fixture.
This file generates random shaped-but-valid Atom feeds and asserts
invariants that should hold for *any* well-formed payload - Treasury's
feed is the most likely thing to break in production, so we want the
parser to be defensive on inputs we haven't anticipated.
"""
from __future__ import annotations

from datetime import date

from django.test import SimpleTestCase
from hypothesis import HealthCheck, given, settings, strategies as st

from liquidity.constants import TENORS
from liquidity.treasury import parse_treasury_xml


TENOR_FIELDS = [t[3] for t in TENORS]   # ['BC_1MONTH', 'BC_3MONTH', ...]
TENOR_CODES  = [t[0] for t in TENORS]   # ['1M', '3M', ...]
FIELD_TO_CODE = {t[3]: t[0] for t in TENORS}

XML_HEADER = (
    '<?xml version="1.0" encoding="utf-8" standalone="yes"?>'
    '<feed xmlns="http://www.w3.org/2005/Atom" '
    'xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata" '
    'xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices">'
)
XML_FOOTER = '</feed>'


# ── Strategies ──────────────────────────────────────────────────────────
# A single rate cell: an explicit float, or null/missing.
rate_strategy = st.one_of(
    st.floats(min_value=0.0, max_value=20.0, allow_nan=False, allow_infinity=False),
    st.none(),
)

# A whole-day entry: ISO date + a sparse dict of tenor -> rate (or None for null).
entry_strategy = st.fixed_dictionaries({
    'date':   st.dates(min_value=date(2020, 1, 1), max_value=date(2030, 12, 31))
                  .map(lambda d: d.isoformat()),
    'yields': st.dictionaries(
        keys=st.sampled_from(TENOR_FIELDS),
        values=rate_strategy,
        max_size=len(TENOR_FIELDS),
    ),
})


def _entries_to_xml(entries: list[dict]) -> bytes:
    """Render a list of entry dicts into the Atom-feed shape Treasury uses."""
    parts = [XML_HEADER]
    for e in entries:
        parts.append('<entry><content type="application/xml"><m:properties>')
        parts.append(f'<d:NEW_DATE m:type="Edm.DateTime">{e["date"]}T00:00:00</d:NEW_DATE>')
        for field, value in e['yields'].items():
            if value is None:
                parts.append(f'<d:{field} m:type="Edm.Double" m:null="true"></d:{field}>')
            else:
                parts.append(f'<d:{field} m:type="Edm.Double">{value}</d:{field}>')
        parts.append('</m:properties></content></entry>')
    parts.append(XML_FOOTER)
    return ''.join(parts).encode('utf-8')


# ── Tests ───────────────────────────────────────────────────────────────
class TreasuryParserProperties(SimpleTestCase):
    """Universal invariants the parser must uphold."""

    @settings(max_examples=200, deadline=None,
              suppress_health_check=[HealthCheck.too_slow])
    @given(st.lists(entry_strategy, min_size=0, max_size=15))
    def test_never_raises_on_valid_shape(self, entries):
        # Property: the parser never raises on a well-formed Atom feed,
        # regardless of which tenors are present or which cells are null.
        parse_treasury_xml(_entries_to_xml(entries))

    @settings(max_examples=200, deadline=None)
    @given(st.lists(entry_strategy, min_size=1, max_size=15))
    def test_preserves_feed_order(self, entries):
        # Property: snapshots come out in the same order Treasury sent them.
        snapshots = parse_treasury_xml(_entries_to_xml(entries))
        valid_dates_in = [e['date'] for e in entries
                          if any(v is not None for v in e['yields'].values())]
        dates_out = [s['as_of'] for s in snapshots]
        self.assertEqual(dates_out, valid_dates_in)

    @settings(max_examples=200, deadline=None)
    @given(st.lists(entry_strategy, min_size=1, max_size=15))
    def test_null_and_missing_cells_are_dropped(self, entries):
        # Property: every yield in the output corresponds to a non-null
        # cell in the input - null/missing cells must be absent.
        snapshots = parse_treasury_xml(_entries_to_xml(entries))
        for entry, snap in zip(
            [e for e in entries if any(v is not None for v in e['yields'].values())],
            snapshots,
        ):
            expected_codes = {
                FIELD_TO_CODE[f] for f, v in entry['yields'].items() if v is not None
            }
            self.assertEqual(set(snap['yields'].keys()), expected_codes)

    @settings(max_examples=200, deadline=None)
    @given(st.lists(entry_strategy, min_size=1, max_size=15))
    def test_yields_are_floats_in_range(self, entries):
        # Property: every value the parser emits is a float in [0, 20].
        # If this ever fails it means the parser invented data.
        snapshots = parse_treasury_xml(_entries_to_xml(entries))
        for snap in snapshots:
            for value in snap['yields'].values():
                self.assertIsInstance(value, float)
                self.assertGreaterEqual(value, 0.0)
                self.assertLessEqual(value, 20.0)

    def test_empty_feed_returns_empty_list(self):
        self.assertEqual(parse_treasury_xml((XML_HEADER + XML_FOOTER).encode()), [])

    def test_malformed_xml_raises(self):
        # We want raises here so the *caller* (get_yield_curve) can decide
        # whether to fall back. Silently returning [] would mask outages.
        from xml.etree.ElementTree import ParseError
        with self.assertRaises(ParseError):
            parse_treasury_xml(b'<feed><entry><content></feed>')
