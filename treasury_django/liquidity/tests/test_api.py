"""Tests for the DRF API endpoints under /api/."""
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from liquidity.models import Order

User = get_user_model()


FAKE_CURVE = {
    'as_of': '2026-05-29', 'source': 'test',
    'yields': {
        '1M': 4.31, '3M': 4.24, '6M': 4.15, '1Y': 4.02,
        '2Y': 3.89, '3Y': 3.86, '5Y': 3.94, '7Y': 4.06,
        '10Y': 4.19, '20Y': 4.51, '30Y': 4.44,
    },
}


class ApiAuthTests(APITestCase):
    def test_unauthenticated_request_is_rejected(self):
        self.assertEqual(self.client.get('/api/yields/').status_code, 403)
        self.assertEqual(self.client.get('/api/orders/').status_code, 403)


class ApiYieldsTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user('alice', password='pw')

    def test_returns_current_curve(self):
        self.client.force_login(self.alice)
        with patch('liquidity.api_views.get_yield_curve', return_value=FAKE_CURVE):
            response = self.client.get('/api/yields/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['as_of'], '2026-05-29')
        self.assertEqual(response.data['yields']['10Y'], 4.19)


class ApiOrdersTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user('alice', password='pw')
        cls.bob   = User.objects.create_user('bob',   password='pw')
        cls.admin = User.objects.create_superuser('admin', password='pw')

        Order.objects.create(user=cls.alice, tenor='10Y', security_type='NOTE',
                             amount=Decimal('1000000'), yield_locked=Decimal('4.19'))
        Order.objects.create(user=cls.bob,   tenor='2Y',  security_type='NOTE',
                             amount=Decimal('500000'),  yield_locked=Decimal('3.89'))

    def test_list_returns_only_own_orders_for_regular_user(self):
        self.client.force_login(self.alice)
        response = self.client.get('/api/orders/')
        self.assertEqual(response.status_code, 200)
        users = {row['user'] for row in response.data['results']}
        self.assertEqual(users, {'alice'})

    def test_list_returns_all_orders_for_staff(self):
        self.client.force_login(self.admin)
        response = self.client.get('/api/orders/')
        users = {row['user'] for row in response.data['results']}
        self.assertEqual(users, {'alice', 'bob'})

    def test_post_creates_order_and_locks_yield_server_side(self):
        self.client.force_login(self.alice)
        with patch('liquidity.serializers.get_yield_curve', return_value=FAKE_CURVE):
            response = self.client.post('/api/orders/',
                                        {'tenor': '10Y', 'amount': '2000000',
                                         'yield_locked': '99.99'},  # ignored
                                        format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['user'], 'alice')
        self.assertEqual(response.data['tenor'], '10Y')
        self.assertEqual(response.data['security_type'], 'NOTE')
        self.assertEqual(Decimal(str(response.data['yield_locked'])), Decimal('4.1900'))

    def test_post_rejects_unknown_tenor(self):
        self.client.force_login(self.alice)
        with patch('liquidity.serializers.get_yield_curve', return_value=FAKE_CURVE):
            response = self.client.post('/api/orders/',
                                        {'tenor': '11Y', 'amount': '1000000'},
                                        format='json')
        self.assertEqual(response.status_code, 400)

    def test_post_rejects_amount_below_minimum(self):
        self.client.force_login(self.alice)
        with patch('liquidity.serializers.get_yield_curve', return_value=FAKE_CURVE):
            response = self.client.post('/api/orders/',
                                        {'tenor': '10Y', 'amount': '500'},
                                        format='json')
        self.assertEqual(response.status_code, 400)
