from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.utils.text import slugify


class Ambassador(models.Model):
    """A stylist / influencer who shares a personal link and earns commission on the orders it brings."""
    PENDING, APPROVED, SUSPENDED = "pending", "approved", "suspended"
    STATUSES = [(PENDING, "Waiting for approval"), (APPROVED, "Approved"), (SUSPENDED, "Suspended")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ambassador")
    slug = models.SlugField(max_length=60, unique=True)
    display_name = models.CharField(max_length=100)
    bio = models.TextField(blank=True, max_length=600)
    social_link = models.URLField(blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING, db_index=True)
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=5)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=Q(commission_percent__gte=0) & Q(commission_percent__lte=50), name="commission_range")]

    def __str__(self):
        return self.display_name

    @staticmethod
    def make_slug(name, exclude_pk=None):
        base = slugify(name)[:50] or "ambassador"
        slug, n = base, 2
        while Ambassador.objects.filter(slug=slug).exclude(pk=exclude_pk).exists():
            slug, n = f"{base}-{n}", n + 1
        return slug

    @property
    def is_active(self):
        return self.status == self.APPROVED

    def totals(self):
        c = self.commissions
        earned = c.filter(status=Commission.EARNED).aggregate(t=Sum("amount"))["t"] or Decimal(0)
        pending = c.filter(status=Commission.PENDING).aggregate(t=Sum("amount"))["t"] or Decimal(0)
        paid = self.payouts.aggregate(t=Sum("amount"))["t"] or Decimal(0)
        return {"pending": pending, "earned": earned, "paid": paid, "balance": earned - paid}


class Commission(models.Model):
    PENDING, EARNED, CANCELLED = "pending", "earned", "cancelled"
    STATUSES = [(PENDING, "Order placed"), (EARNED, "Earned"), (CANCELLED, "Cancelled")]
    ambassador = models.ForeignKey(Ambassador, on_delete=models.PROTECT, related_name="commissions")
    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT, related_name="commission")
    base_amount = models.DecimalField(max_digits=12, decimal_places=2, help_text="Order value after discount, before delivery and tax")
    percent = models.DecimalField(max_digits=5, decimal_places=2)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class Payout(models.Model):
    """Money sent to an ambassador. Append-only, like the finance ledger."""
    ambassador = models.ForeignKey(Ambassador, on_delete=models.PROTECT, related_name="payouts")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=30, default="mpesa")
    reference = models.CharField(max_length=60)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="payout_positive")]

    def save(self, *a, **kw):
        if self.pk:
            raise PermissionError("Payouts cannot be edited.")
        super().save(*a, **kw)

    def delete(self, *a, **kw):
        raise PermissionError("Payouts cannot be deleted.")
