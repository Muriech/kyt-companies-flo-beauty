from django.contrib import admin

from .models import Delivery, DeliveryEvent


class DeliveryEventInline(admin.TabularInline):
    model = DeliveryEvent
    extra = 0
    readonly_fields = ("event_type", "rider", "actor", "note", "created_at")
    can_delete = False


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "rider",
        "status",
        "assigned_at",
        "location_updated_at",
    )
    list_filter = ("status", "assigned_at")
    search_fields = (
        "order__number",
        "rider__email",
        "rider__full_name",
    )
    readonly_fields = (
        "assigned_at",
        "dispatched_at",
        "customer_received_at",
        "finalized_at",
        "location_updated_at",
    )
    inlines = [DeliveryEventInline]


@admin.register(DeliveryEvent)
class DeliveryEventAdmin(admin.ModelAdmin):
    list_display = (
        "delivery",
        "event_type",
        "rider",
        "actor",
        "created_at",
    )
    list_filter = ("event_type", "created_at")
    search_fields = ("delivery__order__number", "rider__email")
    readonly_fields = (
        "delivery",
        "event_type",
        "rider",
        "actor",
        "note",
        "created_at",
    )