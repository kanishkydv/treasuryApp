"""Views for the liquidity desk.

A single Post/Redirect/Get dashboard handles the whole UX -
chart, order form, history - and a thin JSON endpoint exposes the curve
for anyone who wants to consume it programmatically.

Authentication: regular users see only their own orders; staff users
(is_staff=True) see every order across every user.
"""
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Sum
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .constants import (
    TENOR_LABELS, TENOR_TO_SECURITY, TENOR_TO_TYPE_SHORT,
    SECURITY_TYPE_LABEL, tenor_groups,
)
from .forms import OrderForm
from .models import Order, YieldSnapshot
from .treasury import chart_data, get_yield_curve


COMPARE_PRESETS = [
    ('none', 'None', 0),
    ('1w',   '1 week ago',    7),
    ('1m',   '1 month ago',   30),
    ('3m',   '3 months ago',  90),
]

VALID_SECURITY_TYPES = {'BILL', 'NOTE', 'BOND'}


# ── Comparison curve ─────────────────────────────────────────────
def _comparison_curve(compare_key: str):
    target_days = next((days for k, _, days in COMPARE_PRESETS if k == compare_key), 0)
    if target_days <= 0:
        return None
    target_date = date.today() - timedelta(days=target_days)
    snap = (YieldSnapshot.objects
            .filter(date__lte=target_date)
            .order_by('-date')
            .first())
    if not snap:
        return None
    return {
        'as_of':  snap.date.isoformat(),
        'source': snap.source,
        'yields': snap.yields,
    }


# ── Filters ──────────────────────────────────────────────────────
def _parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _parse_filters(request, valid_statuses):
    """Pull whitelisted filter values from the query string.

    Invalid values silently fall through to empty - keeps the URL forgiving
    and prevents query-param injection from breaking the page.
    """
    sec = (request.GET.get('security_type') or '').upper()
    sta = (request.GET.get('status') or '').upper()
    return {
        'security_type': sec if sec in VALID_SECURITY_TYPES else '',
        'status':        sta if sta in valid_statuses else '',
        'date_from':     _parse_date(request.GET.get('date_from')),
        'date_to':       _parse_date(request.GET.get('date_to')),
    }


def _apply_filters(qs, filters):
    if filters['security_type']:
        qs = qs.filter(security_type=filters['security_type'])
    if filters['status']:
        qs = qs.filter(status=filters['status'])
    if filters['date_from']:
        qs = qs.filter(submitted_at__date__gte=filters['date_from'])
    if filters['date_to']:
        qs = qs.filter(submitted_at__date__lte=filters['date_to'])
    return qs


def _compute_stats(qs):
    """Aggregate the summary strip - total notional, weighted-avg yield, counts,
    and per-type notional shares for the concentration bar."""
    agg = qs.aggregate(
        total_notional=Sum('amount'),
        weighted_yield_num=Sum(F('amount') * F('yield_locked')),
        total_count=Count('id'),
    )
    by_type = {row['security_type']: row
               for row in qs.values('security_type').annotate(
                   count=Count('id'),
                   notional=Sum('amount'),
               )}

    total_notional = agg['total_notional'] or Decimal('0')
    weighted_num   = agg['weighted_yield_num'] or Decimal('0')
    weighted_avg   = (weighted_num / total_notional) if total_notional else None

    def _segment(code: str, label: str) -> dict:
        row = by_type.get(code) or {}
        notional = row.get('notional') or Decimal('0')
        pct = float(notional) / float(total_notional) * 100 if total_notional else 0.0
        return {
            'code':     code.lower(),     # 'bill' / 'note' / 'bond' for CSS classes
            'label':    label,
            'count':    row.get('count', 0),
            'notional': notional,
            'pct':      round(pct, 2),
        }

    segments = [
        _segment('BILL', 'Bills'),
        _segment('NOTE', 'Notes'),
        _segment('BOND', 'Bonds'),
    ]

    return {
        'total_notional':     total_notional,
        'total_count':        agg['total_count'] or 0,
        'weighted_avg_yield': weighted_avg,
        'count_bills':        segments[0]['count'],
        'count_notes':        segments[1]['count'],
        'count_bonds':        segments[2]['count'],
        'segments':           segments,
    }


def _build_compare_links(filters, current_compare_key):
    """Each comparison preset gets a URL that preserves the active filters,
    so clicking a comparison pill doesn't blow away the user's filtering."""
    base = {}
    if filters['security_type']: base['security_type'] = filters['security_type']
    if filters['status']:        base['status']        = filters['status']
    if filters['date_from']:     base['date_from']     = filters['date_from'].isoformat()
    if filters['date_to']:       base['date_to']       = filters['date_to'].isoformat()

    links = []
    for key, label, _days in COMPARE_PRESETS:
        params = dict(base)
        if key != 'none':
            params['compare'] = key
        url = '?' + urlencode(params) if params else '?'
        links.append({'key': key, 'label': label, 'url': url, 'active': key == current_compare_key})
    return links


# ── Dashboard ────────────────────────────────────────────────────
@login_required
@require_http_methods(['GET', 'POST'])
def dashboard(request):
    """Single-page dashboard: yield curve, order form, and order history."""
    curve = get_yield_curve()

    if request.method == 'POST':
        form = OrderForm(request.POST)
        if form.is_valid():
            tenor = form.cleaned_data['tenor']
            amount = form.cleaned_data['amount']

            yield_locked = curve['yields'].get(tenor)
            if yield_locked is None:
                messages.error(request, f'No published yield for {tenor} today.')
                return redirect('liquidity:dashboard')

            order = Order.objects.create(
                user=request.user,
                tenor=tenor,
                security_type=TENOR_TO_SECURITY[tenor],
                amount=amount,
                yield_locked=Decimal(str(yield_locked)),
            )
            messages.success(
                request,
                f'Order {order.order_id} submitted '
                f'({order.tenor} {order.get_security_type_display()}).'
            )
            return redirect('liquidity:dashboard')
        for _field, errs in form.errors.items():
            for err in errs:
                messages.error(request, err)
    else:
        form = OrderForm(initial={'tenor': '10Y'})

    selected_tenor = form['tenor'].value() or '10Y'

    # Comparison curve from ?compare=...
    compare_key = request.GET.get('compare', 'none')
    if compare_key not in {k for k, _, _ in COMPARE_PRESETS}:
        compare_key = 'none'
    compare_curve = _comparison_curve(compare_key)

    # Per-user (or staff = everyone) order book
    is_staff_view = request.user.is_staff
    base_qs = Order.objects.select_related('user')
    if not is_staff_view:
        base_qs = base_qs.filter(user=request.user)

    # Filters + stats over the filtered queryset
    valid_statuses = {s for s, _ in Order.Status.choices}
    filters = _parse_filters(request, valid_statuses)
    filtered_qs = _apply_filters(base_qs, filters)
    stats = _compute_stats(filtered_qs)

    orders            = list(filtered_qs[:200])
    total_unfiltered  = base_qs.count()
    has_active_filter = any(filters.values())

    return render(request, 'liquidity/dashboard.html', {
        'curve':              curve,
        'curve_chart':        chart_data(curve),
        'compare_curve':      compare_curve,
        'compare_chart':      chart_data(compare_curve) if compare_curve else None,
        'compare_key':        compare_key,
        'compare_links':      _build_compare_links(filters, compare_key),
        'tenor_labels':       TENOR_LABELS,
        'tenor_type_short':   TENOR_TO_TYPE_SHORT,
        'tenor_groups':       tenor_groups(),
        'security_labels':    SECURITY_TYPE_LABEL,
        'form':               form,
        'selected_tenor':     selected_tenor,
        'selected_yield':     curve['yields'].get(selected_tenor),

        # Order history + analytics
        'orders':              orders,
        'is_staff_view':       is_staff_view,
        'stats':               stats,
        'total_unfiltered':    total_unfiltered,
        'has_active_filter':   has_active_filter,
        'filters': {
            'security_type': filters['security_type'],
            'status':        filters['status'],
            'date_from':     filters['date_from'].isoformat() if filters['date_from'] else '',
            'date_to':       filters['date_to'].isoformat() if filters['date_to'] else '',
        },
        'filterable_statuses': Order.Status.choices,
    })
