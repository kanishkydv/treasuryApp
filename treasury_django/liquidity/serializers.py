"""DRF serializers for the public API."""
from decimal import Decimal

from rest_framework import serializers

from .constants import TENOR_CHOICES, TENOR_CODES, TENOR_TO_SECURITY
from .models import Order, YieldSnapshot
from .treasury import get_yield_curve


class YieldCurveSerializer(serializers.Serializer):
    """The 'live' Treasury curve. Read-only - sourced from treasury.py."""
    as_of  = serializers.CharField()
    source = serializers.CharField()
    yields = serializers.DictField(child=serializers.FloatField())


class YieldSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model  = YieldSnapshot
        fields = ['date', 'source', 'yields', 'created_at']


class OrderSerializer(serializers.ModelSerializer):
    """Order serializer used for both reads and writes.

    Writes accept only `tenor` and `amount`. Everything else - user,
    yield, security type, status, timestamps - is set server-side
    so a client can't forge a favourable rate or impersonate another user.
    """
    user                = serializers.CharField(source='user.username', read_only=True)
    security_type       = serializers.CharField(read_only=True)
    security_type_label = serializers.CharField(source='get_security_type_display', read_only=True)
    yield_locked        = serializers.DecimalField(read_only=True, max_digits=6, decimal_places=4)
    annual_income_est   = serializers.DecimalField(read_only=True, max_digits=18, decimal_places=2)
    status              = serializers.CharField(read_only=True)
    submitted_at        = serializers.DateTimeField(read_only=True)
    order_id            = serializers.CharField(read_only=True)

    tenor  = serializers.ChoiceField(choices=TENOR_CHOICES)
    amount = serializers.DecimalField(min_value=Decimal('1000'), max_value=Decimal('1000000000000'),
                                      max_digits=18, decimal_places=2)

    class Meta:
        model  = Order
        fields = [
            'order_id', 'user', 'tenor', 'security_type', 'security_type_label',
            'amount', 'yield_locked', 'annual_income_est', 'status', 'submitted_at',
        ]

    def create(self, validated_data):
        tenor  = validated_data['tenor']
        amount = validated_data['amount']
        request = self.context['request']

        # Server-stamped values
        curve = get_yield_curve()
        yield_locked = curve['yields'].get(tenor)
        if yield_locked is None:
            raise serializers.ValidationError({'tenor': f'No published yield for {tenor} today.'})

        return Order.objects.create(
            user=request.user,
            tenor=tenor,
            security_type=TENOR_TO_SECURITY[tenor],
            amount=amount,
            yield_locked=Decimal(str(yield_locked)),
        )
