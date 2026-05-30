"""Integration tests for the dashboard view - auth, order submission, per-user filtering."""
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from liquidity.models import Order

User = get_user_model()


FAKE_CURVE = {
    'as_of':  '2026-05-29',
    'source': 'test',
    'yields': {
        '1M': 4.31, '3M': 4.24, '6M': 4.15, '1Y': 4.02,
        '2Y': 3.89, '3Y': 3.86, '5Y': 3.94, '7Y': 4.06,
        '10Y': 4.19, '20Y': 4.51, '30Y': 4.44,
    },
}


def patch_curve():
    return patch('liquidity.views.get_yield_curve', return_value=FAKE_CURVE)


class DashboardAuthTests(TestCase):
    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse('liquidity:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_logged_in_user_sees_dashboard(self):
        User.objects.create_user('alice', password='pw')
        self.client.login(username='alice', password='pw')
        with patch_curve():
            response = self.client.get(reverse('liquidity:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Constant-maturity yield curve')


class OrderSubmissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user('alice', password='pw')

    def setUp(self):
        self.client.login(username='alice', password='pw')

    def test_valid_post_creates_an_order_owned_by_the_current_user(self):
        with patch_curve():
            response = self.client.post(reverse('liquidity:dashboard'),
                                        {'tenor': '10Y', 'amount': '1000000'})
        self.assertEqual(response.status_code, 302)  # PRG redirect
        order = Order.objects.get()
        self.assertEqual(order.user, self.alice)
        self.assertEqual(order.tenor, '10Y')
        self.assertEqual(order.security_type, 'NOTE')
        self.assertEqual(order.amount, Decimal('1000000'))
        # Yield comes from the server-side curve, not from the request body.
        self.assertEqual(order.yield_locked, Decimal('4.1900'))

    def test_yield_is_locked_server_side_even_if_client_sends_one(self):
        with patch_curve():
            self.client.post(reverse('liquidity:dashboard'),
                             {'tenor': '10Y', 'amount': '1000000',
                              'yield_locked': '99.99'})  # malicious client
        order = Order.objects.get()
        self.assertEqual(order.yield_locked, Decimal('4.1900'))

    def test_amount_below_minimum_is_rejected(self):
        with patch_curve():
            response = self.client.post(reverse('liquidity:dashboard'),
                                        {'tenor': '10Y', 'amount': '500'})
        self.assertEqual(Order.objects.count(), 0)
        # Form errors are shown via the messages framework; redirect either way is fine.
        self.assertIn(response.status_code, (200, 302))


class PerUserVisibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user('alice', password='pw')
        cls.bob   = User.objects.create_user('bob',   password='pw')
        cls.admin = User.objects.create_superuser('admin', password='pw')

        Order.objects.create(user=cls.alice, tenor='10Y', security_type='NOTE',
                             amount=Decimal('1000000'), yield_locked=Decimal('4.19'))
        Order.objects.create(user=cls.bob,   tenor='2Y',  security_type='NOTE',
                             amount=Decimal('500000'),  yield_locked=Decimal('3.89'))

    def test_regular_user_only_sees_their_own_orders(self):
        self.client.login(username='alice', password='pw')
        with patch_curve():
            response = self.client.get(reverse('liquidity:dashboard'))
        orders = response.context['orders']
        self.assertEqual({o.user for o in orders}, {self.alice})
        self.assertFalse(response.context['is_staff_view'])

    def test_staff_user_sees_every_order(self):
        self.client.login(username='admin', password='pw')
        with patch_curve():
            response = self.client.get(reverse('liquidity:dashboard'))
        orders = response.context['orders']
        users = {o.user for o in orders}
        self.assertEqual(users, {self.alice, self.bob})
        self.assertTrue(response.context['is_staff_view'])


class FilterAndStatsTests(TestCase):
    """Exercises the filter parsing, queryset narrowing, and summary stats."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user('alice', password='pw')
        # A varied book to filter through:
        Order.objects.create(user=cls.alice, tenor='1M',  security_type='BILL',
                             amount=Decimal('100000'),  yield_locked=Decimal('4.31'))
        Order.objects.create(user=cls.alice, tenor='10Y', security_type='NOTE',
                             amount=Decimal('1000000'), yield_locked=Decimal('4.19'))
        Order.objects.create(user=cls.alice, tenor='2Y',  security_type='NOTE',
                             amount=Decimal('250000'),  yield_locked=Decimal('3.89'),
                             status='FILLED')
        Order.objects.create(user=cls.alice, tenor='30Y', security_type='BOND',
                             amount=Decimal('500000'),  yield_locked=Decimal('4.44'))

    def setUp(self):
        self.client.login(username='alice', password='pw')

    def _get(self, **params):
        with patch_curve():
            return self.client.get(reverse('liquidity:dashboard'), params)

    def test_no_filters_returns_full_book(self):
        r = self._get()
        self.assertEqual(len(r.context['orders']), 4)
        self.assertEqual(r.context['stats']['total_count'], 4)
        self.assertFalse(r.context['has_active_filter'])

    def test_filter_by_security_type_narrows_to_matching_rows(self):
        r = self._get(security_type='NOTE')
        orders = r.context['orders']
        self.assertEqual(len(orders), 2)
        self.assertTrue(all(o.security_type == 'NOTE' for o in orders))
        self.assertTrue(r.context['has_active_filter'])

    def test_filter_by_status_narrows_to_matching_rows(self):
        r = self._get(status='FILLED')
        orders = r.context['orders']
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0].status, 'FILLED')

    def test_invalid_filter_values_are_ignored(self):
        # Bad security type and bad status - both should fall through silently.
        r = self._get(security_type='WHATEVER', status='NONSENSE')
        self.assertEqual(len(r.context['orders']), 4)
        self.assertFalse(r.context['has_active_filter'])

    def test_stats_reflect_filtered_set_not_full_book(self):
        r = self._get(security_type='NOTE')
        stats = r.context['stats']
        # Two NOTE orders: $1,000,000 @ 4.19 and $250,000 @ 3.89
        self.assertEqual(stats['total_count'], 2)
        self.assertEqual(stats['total_notional'], Decimal('1250000'))
        # Weighted yield: (1_000_000 * 4.19 + 250_000 * 3.89) / 1_250_000 = 4.130
        self.assertAlmostEqual(float(stats['weighted_avg_yield']), 4.130, places=2)
        # The full book has a bill and a bond too, but those shouldn't appear here.
        self.assertEqual(stats['count_bills'], 0)
        self.assertEqual(stats['count_notes'], 2)
        self.assertEqual(stats['count_bonds'], 0)

    def test_stats_handle_empty_filtered_set_without_dividing_by_zero(self):
        r = self._get(status='REJECTED')   # no rejected orders in this book
        self.assertEqual(len(r.context['orders']), 0)
        stats = r.context['stats']
        self.assertEqual(stats['total_count'], 0)
        self.assertEqual(stats['total_notional'], Decimal('0'))
        self.assertIsNone(stats['weighted_avg_yield'])

    def test_total_unfiltered_count_is_independent_of_filters(self):
        r = self._get(security_type='BILL')
        self.assertEqual(len(r.context['orders']), 1)
        self.assertEqual(r.context['total_unfiltered'], 4)

    def test_segments_carry_per_type_notional_and_percent(self):
        # Book totals to $1,850,000:
        #   bills $100k (5.405%), notes $1,250k (67.568%), bonds $500k (27.027%)
        r = self._get()
        segments = {seg['code']: seg for seg in r.context['stats']['segments']}

        self.assertEqual(segments['bill']['notional'], Decimal('100000'))
        self.assertEqual(segments['note']['notional'], Decimal('1250000'))
        self.assertEqual(segments['bond']['notional'], Decimal('500000'))

        self.assertAlmostEqual(segments['bill']['pct'], 5.41,  places=1)
        self.assertAlmostEqual(segments['note']['pct'], 67.57, places=1)
        self.assertAlmostEqual(segments['bond']['pct'], 27.03, places=1)

        # Percentages always cover 100% (give or take a rounding hair).
        total_pct = sum(s['pct'] for s in r.context['stats']['segments'])
        self.assertAlmostEqual(total_pct, 100.0, places=1)

    def test_segments_are_safe_on_empty_book(self):
        r = self._get(status='REJECTED')  # no rejected orders -> empty filtered set
        for seg in r.context['stats']['segments']:
            self.assertEqual(seg['count'], 0)
            self.assertEqual(seg['notional'], Decimal('0'))
            self.assertEqual(seg['pct'], 0.0)
