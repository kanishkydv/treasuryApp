from django.contrib import admin

from .models import Order


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display    = ('order_id', 'user', 'tenor', 'security_type', 'amount', 'yield_locked', 'status', 'submitted_at')
    list_filter     = ('status', 'security_type', 'tenor', 'user')
    search_fields   = ('order_id', 'user__username')
    readonly_fields = ('order_id', 'submitted_at', 'yield_locked', 'security_type', 'user')
    ordering        = ('-submitted_at',)
