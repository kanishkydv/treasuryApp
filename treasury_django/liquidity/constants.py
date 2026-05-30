"""Tenor (maturity) definitions used across the app.

The U.S. Treasury issues three different debt instruments along the curve:

  • Bills (1M–1Y)   - sold at a discount, no coupon, mature at face.
  • Notes (2Y–10Y)  - pay a semi-annual coupon.
  • Bonds (20Y, 30Y) - also pay a semi-annual coupon.

The mapping from maturity to instrument is fixed by Treasury, so we keep
it as static reference data rather than user-editable.
"""

# code, label,      years,  xml_field,   security_type
TENORS = [
    ('1M',  '1 Month',  1/12,  'BC_1MONTH',  'BILL'),
    ('3M',  '3 Month',  3/12,  'BC_3MONTH',  'BILL'),
    ('6M',  '6 Month',  6/12,  'BC_6MONTH',  'BILL'),
    ('1Y',  '1 Year',   1.0,   'BC_1YEAR',   'BILL'),
    ('2Y',  '2 Year',   2.0,   'BC_2YEAR',   'NOTE'),
    ('3Y',  '3 Year',   3.0,   'BC_3YEAR',   'NOTE'),
    ('5Y',  '5 Year',   5.0,   'BC_5YEAR',   'NOTE'),
    ('7Y',  '7 Year',   7.0,   'BC_7YEAR',   'NOTE'),
    ('10Y', '10 Year',  10.0,  'BC_10YEAR',  'NOTE'),
    ('20Y', '20 Year',  20.0,  'BC_20YEAR',  'BOND'),
    ('30Y', '30 Year',  30.0,  'BC_30YEAR',  'BOND'),
]

TENOR_CODES   = [t[0] for t in TENORS]
TENOR_CHOICES = [(t[0], t[1]) for t in TENORS]
TENOR_LABELS  = {t[0]: t[1] for t in TENORS}

# Security type -> which tenors belong to it, and how to describe it.
SECURITY_TYPES = [
    ('BILL', 'Treasury Bill', 'bill', 'no coupon, sold at discount'),
    ('NOTE', 'Treasury Note', 'note', 'semi-annual coupon'),
    ('BOND', 'Treasury Bond', 'bond', 'semi-annual coupon'),
]
SECURITY_TYPE_CHOICES = [(s[0], s[1]) for s in SECURITY_TYPES]
SECURITY_TYPE_SHORT   = {s[0]: s[2] for s in SECURITY_TYPES}  # 'bill' / 'note' / 'bond'
SECURITY_TYPE_LABEL   = {s[0]: s[1] for s in SECURITY_TYPES}  # 'Treasury Bill' / ...

TENOR_TO_SECURITY = {t[0]: t[4] for t in TENORS}
TENOR_TO_TYPE_SHORT = {code: SECURITY_TYPE_SHORT[stype] for code, stype in TENOR_TO_SECURITY.items()}


def tenor_groups():
    """Tenors bucketed by instrument type, in canonical (short->long) order.

    Returned as: [(group_label, group_desc, group_short, [(code, label), ...]), ...]
    """
    groups = []
    for stype_code, stype_label, _short, stype_desc in SECURITY_TYPES:
        members = [(t[0], t[1]) for t in TENORS if t[4] == stype_code]
        groups.append((stype_label + 's', stype_desc, stype_code, members))
    return groups
