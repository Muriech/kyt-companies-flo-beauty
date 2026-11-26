
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.urls import reverse
from django.utils.text import slugify

from .validators import validate_product_image


def _unique_slug(model, base, instance_pk=None):
    slug = slugify(base)[:140] or "item"
    candidate, n = slug, 2
    while model.objects.filter(slug=candidate).exclude(pk=instance_pk).exists():
        candidate = f"{slug}-{n}"
        n += 1
    return candidate


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def save(self, *a, **kw):
        if not self.slug:
            self.slug = _unique_slug(Category, self.name, self.pk)
        super().save(*a, **kw)

    def __str__(self):
        return self.name


class Brand(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    logo = models.ImageField(
        upload_to="brands/",
        blank=True,
        validators=[validate_product_image]
    )

    class Meta:
        ordering = ["name"]

    def save(self, *a, **kw):
        if not self.slug:
            self.slug = _unique_slug(Brand, self.name, self.pk)
        super().save(*a, **kw)

    def __str__(self):
        return self.name


class ProductQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(is_active=True, category__is_active=True)

    def with_stock(self):
        return self.annotate(
            total_stock=Sum(
                "variants__stock_qty",
                filter=Q(variants__is_active=True)
            )
        )


class Product(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    sku = models.CharField("SKU", max_length=50, unique=True)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products"
    )

    brand = models.ForeignKey(
        Brand,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products"
    )

    description = models.TextField(blank=True)

    # Original uploaded product image
    image = models.ImageField(
        upload_to="products/%Y/%m/",
        blank=True,
        validators=[validate_product_image]
    )

    # Separate optimized WebP image
    optimized_image = models.ImageField(
        upload_to="products/optimized/",
        blank=True
    )

    # Online product image URL
    image_url = models.URLField(
        "Online product image URL",
        max_length=1000,
        blank=True,
        help_text="Paste a direct HTTPS image link. Optional if you upload an image."
    )

    retail_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    wholesale_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    min_wholesale_qty = models.PositiveIntegerField(
        default=6,
        help_text="Quantity at which the wholesale price starts to apply."
    )

    cost_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="What you pay per item. Used for stock value and profit reports."
    )

    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        help_text="Retail discount, 0-100."
    )

    sale_ends_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Optional. The discount stops automatically at this time. Leave blank for no end."
    )

    low_stock_threshold = models.PositiveIntegerField(default=5)
    is_active = models.BooleanField("Visible on website", default=True)
    is_featured = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(retail_price__gte=0),
                name="product_retail_nonneg"
            ),
            models.CheckConstraint(
                condition=Q(wholesale_price__isnull=True)
                | Q(wholesale_price__gte=0),
                name="product_wholesale_nonneg"
            ),
            models.CheckConstraint(
                condition=Q(discount_percent__gte=0)
                & Q(discount_percent__lte=100),
                name="product_discount_range"
            ),
        ]
        indexes = [
            models.Index(fields=["is_active", "-created_at"]),
            models.Index(fields=["is_featured"])
        ]

    def save(self, *a, **kw):
        if not self.slug:
            self.slug = _unique_slug(Product, self.name, self.pk)
        super().save(*a, **kw)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:product", args=[self.slug])

    @property
    def active_discount(self):
        """The discount that applies right now (0 once a timed sale has ended)."""
        from django.utils import timezone

        if self.sale_ends_at and timezone.now() >= self.sale_ends_at:
            return Decimal(0)

        return self.discount_percent

    @property
    def discounted_retail(self):
        return (
            self.retail_price
            * (Decimal(100) - self.active_discount)
            / Decimal(100)
        ).quantize(Decimal("0.01"))


class Variant(models.Model):
    """Everything is sold as a variant. Stock lives here."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants"
    )

    name = models.CharField(
        max_length=100,
        default="Default",
        help_text="e.g. 250ml, Shade 04, Pack of 12"
    )

    sku = models.CharField("SKU", max_length=60, unique=True)

    retail_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Leave blank to use the product price."
    )

    wholesale_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Leave blank to use the product wholesale price."
    )

    stock_qty = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(stock_qty__gte=0),
                name="variant_stock_nonneg"
            )
        ]

    def __str__(self):
        return (
            f"{self.product.name} - {self.name}"
            if self.name != "Default"
            else self.product.name
        )

    @property
    def base_retail(self):
        return (
            self.retail_price
            if self.retail_price is not None
            else self.product.retail_price
        )

    @property
    def base_wholesale(self):
        return (
            self.wholesale_price
            if self.wholesale_price is not None
            else self.product.wholesale_price
        )

    @property
    def retail_now(self):
        p = self.base_retail
        d = self.product.active_discount
        return (
            p * (Decimal(100) - d) / Decimal(100)
        ).quantize(Decimal("0.01"))

    @property
    def in_stock(self):
        return self.is_active and self.stock_qty > 0


class Review(models.Model):
    PENDING, PUBLISHED, HIDDEN = "pending", "published", "hidden"

    STATUS = [
        (PENDING, "Waiting for approval"),
        (PUBLISHED, "Published"),
        (HIDDEN, "Hidden")
    ]

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="reviews"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews"
    )

    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True, max_length=2000)

    status = models.CharField(
        max_length=10,
        choices=STATUS,
        default=PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "user"],
                name="one_review_per_user_product"
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="review_rating_range"
            ),
        ]


class ProductImage(models.Model):
    """Extra gallery photos (the main photo stays on Product.image)."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="gallery"
    )

    # Original gallery image
    image = models.ImageField(
        upload_to="products/%Y/%m/",
        validators=[validate_product_image]
    )

    # Separate optimized WebP gallery image
    optimized_image = models.ImageField(
        upload_to="products/optimized/",
        blank=True
    )

    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]


class Wishlist(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlist"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="wished_by"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="one_wish_per_product"
            )
        ]


class StockAlert(models.Model):
    """'Tell me when it is back' requests. Emailed once when stock returns."""

    variant = models.ForeignKey(
        Variant,
        on_delete=models.CASCADE,
        related_name="alerts"
    )

    email = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["variant", "email"],
                condition=Q(notified_at__isnull=True),
                name="one_open_alert"
            )
        ]
