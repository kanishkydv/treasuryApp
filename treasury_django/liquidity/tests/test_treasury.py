"""Tests for the Treasury yield-curve fetcher and XML parser.

The XML feed is the most fragile piece of the system - schema drift on
Treasury's side is the most likely cause of a production outage - so this
file exercises it heavily.
"""
from pathlib import Path
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase

from liquidity import treasury


FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'treasury_sample.xml'


class ParseTreasuryXmlTests(TestCase):
    """Direct tests on parse_treasury_xml - no network, no DB."""

    @classmethod
    def setUpTestData(cls):
        cls.xml_bytes = FIXTURE.read_bytes()

    def test_returns_all_dated_entries_in_feed_order(self):
        snapshots = treasury.parse_treasury_xml(self.xml_bytes)
        dates = [s['as_of'] for s in snapshots]
        self.assertEqual(dates, ['2026-05-28', '2026-05-29', '2026-05-30'])

    def test_each_snapshot_has_required_shape(self):
        snapshots = treasury.parse_treasury_xml(self.xml_bytes)
        for snap in snapshots:
            self.assertIn('as_of', snap)
            self.assertIn('source', snap)
            self.assertIn('yields', snap)
            self.assertEqual(snap['source'], 'treasury.gov')
            self.assertIsInstance(snap['yields'], dict)

    def test_parses_yields_as_floats(self):
        snapshots = treasury.parse_treasury_xml(self.xml_bytes)
        may29 = next(s for s in snapshots if s['as_of'] == '2026-05-29')
        self.assertAlmostEqual(may29['yields']['10Y'], 4.19)
        self.assertAlmostEqual(may29['yields']['1M'],  4.31)
        self.assertAlmostEqual(may29['yields']['30Y'], 4.44)

    def test_skips_missing_or_empty_cells(self):
        """The 2026-05-30 entry has a null 3M and is missing most tenors;
        only 1M and 10Y should be present, and the snapshot should still survive."""
        snapshots = treasury.parse_treasury_xml(self.xml_bytes)
        may30 = next(s for s in snapshots if s['as_of'] == '2026-05-30')
        self.assertIn('1M',  may30['yields'])
        self.assertIn('10Y', may30['yields'])
        self.assertNotIn('3M',  may30['yields'])  # m:null="true"
        self.assertNotIn('5Y',  may30['yields'])  # not present at all
        # And it doesn't crash the rest of the feed:
        self.assertEqual(len(snapshots), 3)

    def test_empty_feed_returns_empty_list(self):
        empty = b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"></feed>'
        self.assertEqual(treasury.parse_treasury_xml(empty), [])


class GetYieldCurveTests(TestCase):
    """Higher-level tests on get_yield_curve, with the HTTP call mocked."""

    def setUp(self):
        cache.clear()

    @patch('liquidity.treasury._fetch_latest')
    def test_returns_latest_snapshot_on_success(self, mock_fetch):
        mock_fetch.return_value = {
            'as_of': '2026-05-29', 'source': 'treasury.gov',
            'yields': {'10Y': 4.19},
        }
        curve = treasury.get_yield_curve(force_refresh=True)
        self.assertEqual(curve['source'], 'treasury.gov')
        self.assertEqual(curve['yields']['10Y'], 4.19)

    @patch('liquidity.treasury._fetch_latest', side_effect=Exception('boom'))
    def test_falls_back_when_fetch_raises(self, _mock_fetch):
        curve = treasury.get_yield_curve(force_refresh=True)
        self.assertEqual(curve['source'], 'fallback')
        # Fallback always includes the canonical 11 tenors.
        self.assertEqual(len(curve['yields']), 11)

    @patch('liquidity.treasury._fetch_latest')
    def test_caches_repeated_calls(self, mock_fetch):
        mock_fetch.return_value = {
            'as_of': '2026-05-29', 'source': 'treasury.gov', 'yields': {'10Y': 4.19},
        }
        treasury.get_yield_curve(force_refresh=True)
        treasury.get_yield_curve()
        treasury.get_yield_curve()
        # Only the first call should have hit the source.
        self.assertEqual(mock_fetch.call_count, 1)

    @patch('liquidity.treasury._fetch_latest')
    def test_persists_a_snapshot_on_successful_fetch(self, mock_fetch):
        from liquidity.models import YieldSnapshot
        mock_fetch.return_value = {
            'as_of': '2026-05-29', 'source': 'treasury.gov',
            'yields': {'10Y': 4.19, '1M': 4.31},
        }
        treasury.get_yield_curve(force_refresh=True)
        snap = YieldSnapshot.objects.get(date='2026-05-29')
        self.assertEqual(snap.source, 'treasury.gov')
        self.assertEqual(snap.yields['10Y'], 4.19)
