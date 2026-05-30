"""URL routes for the public REST API (mounted at /api/)."""
from django.urls import path

from . import api_views

app_name = 'liquidity_api'

urlpatterns = [
    path('yields/',                   api_views.YieldCurveView.as_view(),     name='yields'),
    path('snapshots/',                api_views.SnapshotListView.as_view(),   name='snapshots'),
    path('snapshots/<str:date>/',     api_views.SnapshotDetailView.as_view(), name='snapshot-detail'),
    path('orders/',                   api_views.OrderListCreateView.as_view(), name='orders'),
    path('orders/<str:order_id>/',    api_views.OrderDetailView.as_view(),    name='order-detail'),
]
