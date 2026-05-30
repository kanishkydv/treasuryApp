"""Domain models for the liquidity desk."""
from decimal import Decimal
import secrets

from django.conf import settings
from django.db import models

from .constants import TENOR_CHOICES, SECURITY_TYPE_CHOICES


def _new_order_id() -> str:
    """Short, opaque, URL-safe identifier - easier to read than a UUID."""
    return f"ORD-{secrets.token_hex(4).upper()}"


class Order(models.Model):
    """A purchase order for a Treasury security at a specific tenor.

    `tenor` and `security_type` are stored separately even though one
    implies the other today - that way historical orders stay self-
    describing if Treasury ever reclassifies a maturity.

    `user` is PROTECT'd so deleting an account never deletes a financial
    record. If you need to deactivate a user, set `is_active=False` on
    the User row instead.
    """

    class Status(models.TextChoices):
        PENDING  = 'PENDING',  'Pending'
        FILLED   = 'FILLED',   'Filled'
        SETTLED  = 'SETTLED',  'Settled'
        REJECTED = 'REJECTED', 'Rejected'

    order_id      = models.CharField(max_length=32, unique=True, default=_new_order_id, editable=False)
    user          = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                      related_name='orders')
    tenor         = models.CharField(max_length=4,  choices=TENOR_CHOICES)
    security_type = models.CharField(max_length=8,  choices=SECURITY_TYPE_CHOICES,
                                     help_text="Treasury Bill, Note, or Bond.")
    amount        = models.DecimalField(max_digits=18, decimal_places=2)
    yield_locked  = models.DecimalField(max_digits=6,  decimal_places=4,
                                        help_text="Yield (%) snapshotted at order time.")
    status        = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    submitted_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-submitted_at']
        indexes = [
            models.Index(fields=['-submitted_at']),
            models.Index(fields=['user', '-submitted_at']),
        ]

    def __str__(self) -> str:
        return f"{self.order_id}, {self.tenor} {self.get_security_type_display()}, ${self.amount:,.0f}"

    @property
    def annual_income_est(self) -> Decimal:
        """Notional × locked yield. For bills this is the implied annual return
        (since bills are sold at discount, not coupon-paying); for notes/bonds
        it's roughly the annual coupon. Quick sanity number for the UI."""
        return (self.amount * self.yield_locked / Decimal('100')).quantize(Decimal('0.01'))


class YieldSnapshot(models.Model):
    """A single day's published Treasury yield curve, persisted for history.

    Unique by date - calling `get_or_create(date=...)` makes the daily
    capture idempotent. `yields` is a JSON dict keyed by tenor code.
    """
    date       = models.DateField(unique=True)
    source     = models.CharField(max_length=32, default='treasury.gov')
    yields     = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date']
        indexes = [models.Index(fields=['-date'])]

    def __str__(self) -> str:
        return f'YieldSnapshot({self.date} from {self.source})'
