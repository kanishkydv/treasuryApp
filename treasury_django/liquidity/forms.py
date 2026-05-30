"""Forms for the liquidity desk."""
from decimal import Decimal

from django import forms

from .constants import TENOR_CHOICES


class OrderForm(forms.Form):
    """Submission form. Yield is *not* taken from the client - the view
    re-reads the current curve and stamps it onto the order at save time.
    """

    MIN_AMOUNT = Decimal('1000')
    MAX_AMOUNT = Decimal('1000000000000')  # $1T sanity cap

    tenor = forms.ChoiceField(
        choices=TENOR_CHOICES,
        widget=forms.HiddenInput,  # actual UI uses styled buttons; this is the source of truth
    )
    amount = forms.DecimalField(
        min_value=MIN_AMOUNT,
        max_value=MAX_AMOUNT,
        max_digits=18,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'placeholder': '0',
            'inputmode': 'decimal',
            'autocomplete': 'off',
        }),
        error_messages={
            'min_value': 'Minimum order size is $1,000.',
            'max_value': 'Order exceeds the maximum size.',
            'invalid':   'Enter a valid dollar amount.',
            'required':  'Enter an amount.',
        },
    )
