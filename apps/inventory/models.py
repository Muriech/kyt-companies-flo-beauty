from django.conf import settings
from django.db import models


class StockMovement(models.Model):
    RECEIVED, SOLD, ADJUSTMENT, RELEASED, RETURNED = "received", "sold", "adjustment", "released", "returned"
    KINDS = [(RECEIVED, "Stock received"), (SOLD, "Sold / reserved for order"), (ADJUSTMENT, "Manual adjustment"),
             (RELEASED, "Released (order cancelled/expired)"), (RETURNED, "Customer return")]
    variant = models.ForeignKey("catalog.Variant", on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=12, choices=KINDS)
    quantity = models.IntegerField(help_text="+ adds stock, - removes stock")
    balance_after = models.PositiveIntegerField()
    reference = models.CharField(max_length=60, blank=True)
    note = models.CharField(max_length=200, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def save(self, *a, **kw):
        if self.pk:
            raise PermissionError("Stock history cannot be edited.")
        super().save(*a, **kw)

    def delete(self, *a, **kw):
        raise PermissionError("Stock history cannot be deleted.")
