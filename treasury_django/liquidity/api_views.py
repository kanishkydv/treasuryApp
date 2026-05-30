"""DRF API endpoints.

Endpoints:
  GET  /api/yields/              live curve from Treasury.gov
  GET  /api/snapshots/           list of stored daily snapshots (paginated)
  GET  /api/snapshots/<date>/    one snapshot by date
  GET  /api/orders/              your orders (or everyone's, if staff)
  POST /api/orders/              submit a new order
  GET  /api/orders/<order_id>/   one of your orders
"""
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Order, YieldSnapshot
from .serializers import OrderSerializer, YieldCurveSerializer, YieldSnapshotSerializer
from .treasury import get_yield_curve


class YieldCurveView(APIView):
    """GET /api/yields/ — the live curve, served from treasury.py's cache."""
    permission_classes = [IsAuthenticated]

    def get(self, _request):
        curve = get_yield_curve()
        return Response(YieldCurveSerializer(curve).data)


class SnapshotListView(generics.ListAPIView):
    """GET /api/snapshots/ — historical daily curves, newest first."""
    serializer_class = YieldSnapshotSerializer
    queryset         = YieldSnapshot.objects.all()


class SnapshotDetailView(generics.RetrieveAPIView):
    """GET /api/snapshots/<date>/ — single snapshot (date = YYYY-MM-DD)."""
    serializer_class = YieldSnapshotSerializer
    queryset         = YieldSnapshot.objects.all()
    lookup_field     = 'date'


class OrderListCreateView(generics.ListCreateAPIView):
    """GET  /api/orders/  — list (mine, or all if staff)
       POST /api/orders/ — submit a new order"""
    serializer_class = OrderSerializer

    def get_queryset(self):
        qs = Order.objects.select_related('user').all()
        if not self.request.user.is_staff:
            qs = qs.filter(user=self.request.user)
        return qs

    def create(self, request, *args, **kwargs):
        # Standard DRF flow, but return 201 with the saved order.
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderDetailView(generics.RetrieveAPIView):
    """GET /api/orders/<order_id>/ — one of your orders."""
    serializer_class = OrderSerializer
    lookup_field     = 'order_id'

    def get_queryset(self):
        qs = Order.objects.select_related('user').all()
        if not self.request.user.is_staff:
            qs = qs.filter(user=self.request.user)
        return qs
