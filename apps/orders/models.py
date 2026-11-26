
import secrets
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Coupon(models.Model):
    code = models.CharField(max_length=30, unique=True)
    description = models.CharField(max_length=200, blank=True)
    percent_off = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    amount_off = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    min_order = models.DecimalField("Minimum order (KES)", max_digits=10, decimal_places=2, default=0)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Total times it can be used. Blank = unlimited."
    )
    per_customer_limit = models.PositiveIntegerField(default=1)
    registered_only = models.BooleanField(
        default=False,
        help_text="Only logged-in customers can use it."
    )
    used_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(percent_off__isnull=False) | Q(amount_off__isnull=False),
                name="coupon_has_value"
            )
        ]

    def save(self, *a, **kw):
        self.code = self.code.strip().upper()
        super().save(*a, **kw)

    def __str__(self):
        return self.code

    def validate_for(self, subtotal, user=None):
        """Validate a coupon and return its discount amount."""
        now = timezone.now()

        if not self.is_active:
            raise ValidationError("This coupon is not active.")

        if self.starts_at and now < self.starts_at:
            raise ValidationError("This coupon is not valid yet.")

        if self.ends_at and now > self.ends_at:
            raise ValidationError("This coupon has expired.")

        if self.usage_limit is not None and self.used_count >= self.usage_limit:
            raise ValidationError("This coupon has reached its usage limit.")

        if subtotal < self.min_order:
            raise ValidationError(
                f"Spend at least KES {self.min_order:,.0f} to use this coupon."
            )

        if self.registered_only and not (user and user.is_authenticated):
            raise ValidationError("Log in to use this coupon.")

        if (
            user
            and user.is_authenticated
            and Order.objects.filter(
                user=user,
                coupon_code=self.code
            ).exclude(status="cancelled").count() >= self.per_customer_limit
        ):
            raise ValidationError("You have already used this coupon.")

        return self.discount_for(subtotal)

    def discount_for(self, subtotal):
        if self.percent_off is not None:
            discount = subtotal * self.percent_off / Decimal(100)
        else:
            discount = self.amount_off

        return min(Decimal(discount).quantize(Decimal("0.01")), subtotal)


class DeliveryRate(models.Model):
    """
    Legacy road-distance delivery rates.

    Retained for compatibility with existing database records.
    New delivery pricing will use DeliveryDestination.
    """
    min_km = models.DecimalField(max_digits=7, decimal_places=1)
    max_km = models.DecimalField(max_digits=7, decimal_places=1)
    fee = models.DecimalField("Fee (KES)", max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["min_km"]
        constraints = [
            models.CheckConstraint(
                condition=Q(max_km__gt=models.F("min_km")),
                name="rate_max_gt_min"
            )
        ]

    def __str__(self):
        return f"{self.min_km}-{self.max_km} km: KES {self.fee}"


class DeliveryDestination(models.Model):
    """
    Configurable customer delivery tariff for a destination or destination zone.

    Supports exact town aliases, county-wide destinations, and one fallback
    destination for locations without another matching tariff.
    """

    name = models.CharField(max_length=120, unique=True)

    county_aliases = models.TextField(
        blank=True,
        help_text=(
            "Enter one county name or alias per line. "
            "Used for county-wide destinations."
        )
    )

    town_aliases = models.TextField(
        blank=True,
        help_text=(
            "Enter one town name or alias per line. "
            "Matching is exact, not partial."
        )
    )

    is_county_wide = models.BooleanField(
        default=False,
        help_text="Apply this destination to the listed counties."
    )

    min_fee = models.DecimalField(
        "Suggested minimum fee (KES)",
        max_digits=10,
        decimal_places=2
    )

    max_fee = models.DecimalField(
        "Suggested maximum fee (KES)",
        max_digits=10,
        decimal_places=2
    )

    customer_fee = models.DecimalField(
        "Actual customer delivery fee (KES)",
        max_digits=10,
        decimal_places=2
    )

    is_active = models.BooleanField(default=True)

    is_suspended = models.BooleanField(default=False)

    suspension_reason = models.TextField(blank=True)

    is_fallback = models.BooleanField(
        default=False,
        help_text=(
            "Use this tariff for destinations without another matching zone."
        )
    )

    sort_order = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Delivery destination"
        verbose_name_plural = "Delivery destinations"

    def clean(self):
        super().clean()

        if self.min_fee is not None and self.max_fee is not None:
            if self.min_fee > self.max_fee:
                raise ValidationError(
                    "The suggested minimum fee cannot exceed the maximum fee."
                )

        if self.customer_fee is not None:
            if self.customer_fee < 0:
                raise ValidationError(
                    "The customer delivery fee cannot be negative."
                )

            if self.min_fee is not None and self.customer_fee < self.min_fee:
                raise ValidationError(
                    "The actual customer fee cannot be below the suggested minimum."
                )

            if self.max_fee is not None and self.customer_fee > self.max_fee:
                raise ValidationError(
                    "The actual customer fee cannot exceed the suggested maximum."
                )

        if self.is_fallback:
            if (
                self.is_county_wide
                or self.county_aliases.strip()
                or self.town_aliases.strip()
            ):
                raise ValidationError(
                    "The fallback destination must not have county or town aliases."
                )

            duplicate = DeliveryDestination.objects.filter(
                is_fallback=True
            ).exclude(pk=self.pk)

            if duplicate.exists():
                raise ValidationError(
                    "Only one fallback destination is allowed."
                )

        if self.is_county_wide and not self.county_aliases.strip():
            raise ValidationError(
                "Enter at least one county alias for a county-wide destination."
            )

        if (
            not self.is_fallback
            and not self.is_county_wide
            and not self.town_aliases.strip()
        ):
            raise ValidationError(
                "Enter at least one town alias for this destination."
            )

    def __str__(self):
        return self.name


class Order(models.Model):
    NEW, PAYMENT_REVIEW, CONFIRMED, ASSIGNED = (
        "new",
        "payment_review",
        "confirmed",
        "assigned",
    )

    PICKING, PICKING_VERIFIED, PACKAGING, PACKED = (
        "picking",
        "picking_verified",
        "packaging",
        "packed",
    )

    FINAL_VERIFICATION, READY, DISPATCHED, IN_TRANSIT = (
        "final_verification",
        "ready_for_dispatch",
        "dispatched",
        "in_transit",
    )

    DELIVERED, COMPLETED, CANCELLED = (
        "delivered",
        "completed",
        "cancelled",
    )

    STATUSES = [
        (NEW, "New order"),
        (PAYMENT_REVIEW, "Payment review"),
        (CONFIRMED, "Order confirmed"),
        (ASSIGNED, "Assigned to staff"),
        (PICKING, "Picking"),
        (PICKING_VERIFIED, "Picking verified"),
        (PACKAGING, "Packaging"),
        (PACKED, "Packed"),
        (FINAL_VERIFICATION, "Final verification"),
        (READY, "Ready for dispatch"),
        (DISPATCHED, "Dispatched"),
        (IN_TRANSIT, "In transit"),
        (DELIVERED, "Delivered"),
        (COMPLETED, "Completed"),
        (CANCELLED, "Cancelled"),
    ]

    UNPAID, PENDING, PAID, FAILED, REFUNDED = (
        "unpaid",
        "pending",
        "paid",
        "failed",
        "refunded",
    )

    PAYMENT_STATUSES = [
        (UNPAID, "Unpaid"),
        (PENDING, "Waiting for M-Pesa"),
        (PAID, "Paid"),
        (FAILED, "Payment failed"),
        (REFUNDED, "Refunded"),
    ]

    MPESA, COD = "mpesa", "cod"

    PAYMENT_METHODS = [
        (MPESA, "M-Pesa"),
        (COD, "Pay on delivery / at shop"),
    ]

    DELIVERY, COLLECTION = "delivery", "collection"

    DELIVERY_METHODS = [
        (DELIVERY, "Delivery"),
        (COLLECTION, "Collect from shop"),
    ]

    number = models.CharField(
        max_length=20,
        unique=True,
        editable=False
    )

    idempotency_key = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders"
    )

    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=15)
    customer_email = models.EmailField(blank=True)

    delivery_method = models.CharField(
        max_length=12,
        choices=DELIVERY_METHODS,
        default=DELIVERY
    )

    county = models.CharField(max_length=60, blank=True)
    town = models.CharField(max_length=100, blank=True)

    delivery_destination = models.CharField(
        max_length=120,
        blank=True,
        help_text=(
            "Snapshot of the destination tariff used when the order was placed."
        )
    )

    estate = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=250, blank=True)

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True
    )

    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True
    )

    delivery_distance_km = models.DecimalField(
        max_digits=7,
        decimal_places=1,
        null=True,
        blank=True
    )

    delivery_notes = models.CharField(max_length=250, blank=True)

    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    coupon_code = models.CharField(max_length=30, blank=True)

    payment_method = models.CharField(
        max_length=10,
        choices=PAYMENT_METHODS,
        default=MPESA
    )

    payment_status = models.CharField(
        max_length=10,
        choices=PAYMENT_STATUSES,
        default=UNPAID,
        db_index=True
    )

    status = models.CharField(
        max_length=20,
        choices=STATUSES,
        default=NEW,
        db_index=True
    )

    ambassador = models.ForeignKey(
        "ambassadors.Ambassador",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders"
    )

    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_orders"
    )

    courier_info = models.CharField(
        "Rider / courier / tracking info",
        max_length=250,
        blank=True
    )

    estimated_delivery = models.CharField(
        max_length=120,
        blank=True,
        help_text="Staff-entered customer-facing delivery estimate."
    )

    delivery_message = models.CharField(
        max_length=500,
        blank=True,
        help_text="Customer-facing delivery update from staff."
    )

    customer_received_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the customer confirmed receipt of the order."
    )

    internal_notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["customer_phone"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(total__gte=0) & Q(amount_paid__gte=0),
                name="order_amounts_nonneg"
            )
        ]

    def save(self, *a, **kw):
        if not self.number:
            while True:
                number = "FLO-" + secrets.token_hex(3).upper()

                if not Order.objects.filter(number=number).exists():
                    self.number = number
                    break

        super().save(*a, **kw)

    def __str__(self):
        return self.number

    @property
    def balance(self):
        return max(self.total - self.amount_paid, Decimal(0))

    @property
    def is_collection(self):
        return self.delivery_method == self.COLLECTION

    @property
    def can_pay_now(self):
        return (
            self.payment_method == self.MPESA
            and self.status == self.NEW
            and self.payment_status != self.PAID
        )


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items"
    )

    variant = models.ForeignKey(
        "catalog.Variant",
        on_delete=models.PROTECT,
        related_name="order_items"
    )

    product_name = models.CharField(
        max_length=250,
        help_text="Product name snapshot, so history survives product edits."
    )

    sku = models.CharField(max_length=60)

    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    unit_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    quantity = models.PositiveIntegerField()
    is_wholesale = models.BooleanField(default=False)
    picked_qty = models.PositiveIntegerField(default=0)

    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="orderitem_qty_positive"
            )
        ]


class OrderEvent(models.Model):
    """Timeline: every status change with its time."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="events"
    )

    status = models.CharField(max_length=20, blank=True)
    note = models.CharField(max_length=300, blank=True)
    is_public = models.BooleanField(default=True)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
