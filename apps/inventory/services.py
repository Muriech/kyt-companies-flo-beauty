from django.db import transaction

from apps.catalog.models import Variant

from .models import StockMovement


class InsufficientStock(Exception):
    def __init__(self, variant, available):
        self.variant, self.available = variant, available
        super().__init__(f"Only {available} of {variant} left in stock.")


@transaction.atomic
def change_stock(variant_id, delta, kind, user=None, reference="", note=""):
    """
    The ONLY way stock should change. Locks the variant row so two buyers cannot take the last item,
    refuses to go below zero, and writes a permanent history line.
    """
    variant = Variant.objects.select_for_update().select_related("product").get(pk=variant_id)
    old_qty = variant.stock_qty
    new_qty = variant.stock_qty + delta
    if new_qty < 0:
        raise InsufficientStock(variant, variant.stock_qty)
    variant.stock_qty = new_qty
    variant.save(update_fields=["stock_qty"])
    movement = StockMovement.objects.create(
        variant=variant, kind=kind, quantity=delta, balance_after=new_qty,
        reference=reference, note=note, user=user)
    if delta < 0 and new_qty <= variant.product.low_stock_threshold:
        transaction.on_commit(lambda: _low_stock_alert(variant.pk, new_qty))
    if old_qty == 0 and new_qty > 0:
        transaction.on_commit(lambda: _back_in_stock(variant.pk))
    return movement


def _back_in_stock(variant_id):
    from django.utils import timezone

    from apps.catalog.models import StockAlert
    from apps.core.services import notify
    v = Variant.objects.select_related("product").get(pk=variant_id)
    if v.stock_qty <= 0:
        return
    from django.conf import settings
    for a in StockAlert.objects.filter(variant=v, notified_at__isnull=True):
        notify(email=a.email, title=f"{v} is back in stock",
               message=f"Good news! {v} is available again: {settings.SITE_URL}{v.product.get_absolute_url()}")
        a.notified_at = timezone.now()
        a.save(update_fields=["notified_at"])


def _low_stock_alert(variant_id, qty):
    from apps.core.models import BusinessSettings
    from apps.core.services import notify
    v = Variant.objects.select_related("product").get(pk=variant_id)
    s = BusinessSettings.load()
    msg = f"{v} is low on stock: {qty} left."
    if s.low_stock_alert_email:
        notify(email=s.low_stock_alert_email, title="Low stock alert", message=msg)
    from django.contrib.auth import get_user_model
    for u in get_user_model().objects.filter(is_staff_member=True, is_active=True):
        if u.has_perm_code("inventory.view"):
            notify(u, "Low stock", msg, link="/dashboard/inventory/", email=False)
