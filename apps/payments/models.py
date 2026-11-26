
from django.conf import settings
from django.db import models
from django.db.models import Q


class Payment(models.Model):
    PENDING, SUCCESS, FAILED = "pending", "success", "failed"

    STATUSES = [
        (PENDING, "Pending"),
        (SUCCESS, "Successful"),
        (FAILED, "Failed"),
    ]

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.PROTECT,
        related_name="payments",
    )

    method = models.CharField(max_length=10, default="mpesa")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    phone = models.CharField(max_length=15)

    status = models.CharField(
        max_length=10,
        choices=STATUSES,
        default=PENDING,
        db_index=True,
    )

    merchant_request_id = models.CharField(max_length=60, blank=True)

    checkout_request_id = models.CharField(
        max_length=80,
        unique=True,
        null=True,
        blank=True,
    )

    mpesa_receipt = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True,
    )

    result_code = models.IntegerField(null=True, blank=True)
    result_desc = models.CharField(max_length=250, blank=True)

    callback_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    raw_callback = models.JSONField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.order.number} {self.amount} {self.status}"


class LedgerEntry(models.Model):
    """Permanent financial record. Never edited or deleted; mistakes are fixed with a new ADJUSTMENT/REFUND entry."""

    PAYMENT, REFUND, ADJUSTMENT = "payment", "refund", "adjustment"

    TYPES = [
        (PAYMENT, "Payment"),
        (REFUND, "Refund"),
        (ADJUSTMENT, "Adjustment"),
    ]

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.PROTECT,
        related_name="ledger",
    )

    payment = models.ForeignKey(
        Payment,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ledger",
    )

    entry_type = models.CharField(max_length=12, choices=TYPES)

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Positive = money in, negative = money out",
    )

    method = models.CharField(max_length=20, default="mpesa")
    reference = models.CharField(max_length=60, blank=True)
    note = models.CharField(max_length=250, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

        constraints = [
            models.UniqueConstraint(
                fields=["payment"],
                condition=Q(entry_type="payment"),
                name="one_ledger_entry_per_payment",
            ),
            models.UniqueConstraint(
                fields=["method", "reference"],
                condition=Q(entry_type="payment") & ~Q(reference=""),
                name="unique_payment_reference",
            ),
        ]

    def save(self, *a, **kw):
        if self.pk:
            raise PermissionError(
                "Ledger entries cannot be changed. Add an adjustment instead."
            )
        super().save(*a, **kw)

    def delete(self, *a, **kw):
        raise PermissionError(
            "Ledger entries cannot be deleted."
        )


class CustomerPaymentSubmission(models.Model):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"

    STATUSES = [
        (PENDING, "Awaiting verification"),
        (APPROVED, "Approved"),
        (REJECTED, "Rejected"),
    ]

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.PROTECT,
        related_name="payment_submissions",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    phone = models.CharField(max_length=15)

    reference = models.CharField(
        max_length=30,
        unique=True,
        help_text="Customer's M-Pesa transaction code.",
    )

    status = models.CharField(
        max_length=10,
        choices=STATUSES,
        default=PENDING,
        db_index=True,
    )

    submitted_at = models.DateTimeField(auto_now_add=True)

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_customer_payments",
    )

    review_note = models.CharField(
        max_length=250,
        blank=True,
    )

    class Meta:
        ordering = ["-submitted_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="customer_payment_amount_positive",
            ),
        ]

    def __str__(self):
        return (
            f"{self.order.number} - "
            f"{self.reference} - {self.status}"
        )
