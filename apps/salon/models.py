
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.text import slugify

from apps.catalog.validators import validate_product_image


def unique_salon_slug(model, salon, value, instance_pk=None):
    base = slugify(value)[:140] or "item"
    candidate = base
    number = 2

    while model.objects.filter(
        salon=salon,
        slug=candidate
    ).exclude(pk=instance_pk).exists():
        candidate = f"{base}-{number}"
        number += 1

    return candidate


# ============================================================
# FLO SALON BUSINESS PROFILE
# ============================================================

class SalonProfile(models.Model):
    name = models.CharField(max_length=150, default="FLO Salon")
    slug = models.SlugField(max_length=160, unique=True, blank=True)

    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)

    address = models.CharField(
        max_length=255,
        default="City View Building, Second Floor, Ngara"
    )
    city = models.CharField(max_length=100, default="Nairobi")
    country = models.CharField(max_length=100, default="Kenya")

    phone = models.CharField(max_length=30, default="+254 722 691 787")
    whatsapp_number = models.CharField(
        max_length=30,
        default="+254722691787"
    )
    email = models.EmailField(blank=True)

    logo = models.ImageField(
        upload_to="salon/logos/",
        blank=True,
        validators=[validate_product_image]
    )

    cover_image = models.ImageField(
        upload_to="salon/covers/",
        blank=True,
        validators=[validate_product_image]
    )

    website_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    facebook_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)

    opening_hours = models.JSONField(default=dict, blank=True)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Salon profile"
        verbose_name_plural = "Salon profiles"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:140] or "salon"
            candidate = base
            number = 2

            while SalonProfile.objects.filter(
                slug=candidate
            ).exclude(pk=self.pk).exists():
                candidate = f"{base}-{number}"
                number += 1

            self.slug = candidate

        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


# ============================================================
# SALON PERMISSIONS
# ============================================================

class SalonPermission(models.Model):
    code = models.CharField(max_length=100, unique=True)
    label = models.CharField(max_length=150)
    group = models.CharField(max_length=80)

    class Meta:
        ordering = ["group", "label"]

    def __str__(self):
        return self.label


# ============================================================
# SALON ROLES
# ============================================================

class SalonRole(models.Model):
    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="roles"
    )

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    permissions = models.ManyToManyField(
        SalonPermission,
        blank=True,
        related_name="roles"
    )

    is_system = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["salon", "name"],
                name="salon_role_name_uniq"
            )
        ]

    def __str__(self):
        return f"{self.salon.name} - {self.name}"


# ============================================================
# SALON STAFF MEMBERSHIP
# ============================================================

class SalonMembership(models.Model):
    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="memberships"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="salon_memberships"
    )

    role = models.ForeignKey(
        SalonRole,
        on_delete=models.PROTECT,
        related_name="memberships",
        null=True,
        blank=True
    )

    # Independent FLO Salon Super Admin authority.
    # This does NOT grant KyT platform-wide privileges.
    # Only the authorized KyT Super Admin should appoint
    # or remove this authority.
    is_salon_super_admin = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-joined_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["salon", "user"],
                name="salon_user_member_uniq"
            )
        ]

        indexes = [
            models.Index(fields=["salon", "is_active"]),
            models.Index(fields=["user", "is_active"]),
            models.Index(
                fields=["salon", "is_salon_super_admin", "is_active"],
                name="salon_admin_active_idx"
            ),
        ]

    def clean(self):
        if self.role_id and self.salon_id:
            if self.role.salon_id != self.salon_id:
                raise ValidationError({
                    "role": "This role belongs to another salon."
                })

        if self.is_salon_super_admin and not self.is_active:
            raise ValidationError({
                "is_salon_super_admin": (
                    "An inactive salon membership cannot be a "
                    "Salon Super Admin."
                )
            })

        if self.is_salon_super_admin and self.role_id:
            # A Salon Super Admin receives authority through
            # this membership flag, not through an ordinary role.
            pass

    def __str__(self):
        return f"{self.user} - {self.salon.name}"


# ============================================================
# SALON SERVICES
# ============================================================

class SalonService(models.Model):

    class Category(models.TextChoices):
        DREADLOCKS = "dreadlocks", "Dreadlocks"
        BRAIDS = "braids", "Braids and Plaiting"
        NATURAL_HAIR = "natural_hair", "Natural Hair"
        WIGS = "wigs", "Wigs"
        TREATMENTS = "treatments", "Hair Treatments"
        NAILS = "nails", "Nails"
        MAKEUP = "makeup", "Makeup"
        STYLING = "styling", "Hair Styling"
        OTHER = "other", "Other Beauty Services"

    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="services"
    )

    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, blank=True)

    category = models.CharField(
        max_length=30,
        choices=Category.choices,
        default=Category.OTHER
    )

    description = models.TextField(blank=True)

    price_from = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00")
    )

    price_to = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    duration_minutes = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    image = models.ImageField(
        upload_to="salon/services/",
        blank=True,
        validators=[validate_product_image]
    )

    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["salon", "slug"],
                name="salon_service_slug_uniq"
            ),
            models.CheckConstraint(
                condition=Q(price_from__gte=0),
                name="salon_service_price_nonneg"
            ),
            models.CheckConstraint(
                condition=Q(price_to__isnull=True)
                | Q(price_to__gte=0),
                name="salon_service_price_to_nonneg"
            ),
            models.CheckConstraint(
                condition=Q(price_to__isnull=True)
                | Q(price_to__gte=F("price_from")),
                name="salon_service_price_range_valid"
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_salon_slug(
                SalonService,
                self.salon,
                self.name,
                self.pk
            )

        super().save(*args, **kwargs)

    def clean(self):
        if self.price_to is not None and self.price_to < self.price_from:
            raise ValidationError({
                "price_to": "Maximum price cannot be below minimum price."
            })

    def __str__(self):
        return self.name


# ============================================================
# HAIRSTYLES
# ============================================================

class Hairstyle(models.Model):
    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="hairstyles"
    )

    service = models.ForeignKey(
        SalonService,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hairstyles"
    )

    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, blank=True)

    description = models.TextField(blank=True)

    image = models.ImageField(
        upload_to="salon/hairstyles/%Y/%m/",
        validators=[validate_product_image]
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    duration_minutes = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    is_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["salon", "slug"],
                name="salon_hairstyle_slug_uniq"
            ),
            models.CheckConstraint(
                condition=Q(price__isnull=True) | Q(price__gte=0),
                name="salon_hairstyle_price_nonneg"
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_salon_slug(
                Hairstyle,
                self.salon,
                self.name,
                self.pk
            )

        super().save(*args, **kwargs)

    def clean(self):
        if self.service_id and self.salon_id:
            if self.service.salon_id != self.salon_id:
                raise ValidationError({
                    "service": "This service belongs to another salon."
                })

    def __str__(self):
        return self.name


# ============================================================
# SALON GALLERY
# ============================================================

class GalleryImage(models.Model):
    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="gallery"
    )

    hairstyle = models.ForeignKey(
        Hairstyle,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="gallery_images"
    )

    service = models.ForeignKey(
        SalonService,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="gallery_images"
    )

    image = models.ImageField(
        upload_to="salon/gallery/%Y/%m/",
        validators=[validate_product_image]
    )

    caption = models.CharField(max_length=200, blank=True)
    position = models.PositiveIntegerField(default=0)

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "-created_at"]

    def clean(self):
        if self.hairstyle_id and self.salon_id:
            if self.hairstyle.salon_id != self.salon_id:
                raise ValidationError({
                    "hairstyle": "This hairstyle belongs to another salon."
                })

        if self.service_id and self.salon_id:
            if self.service.salon_id != self.salon_id:
                raise ValidationError({
                    "service": "This service belongs to another salon."
                })

    def __str__(self):
        return self.caption or f"Gallery image {self.pk}"


# ============================================================
# SALON PROMOTIONS
# ============================================================

class Promotion(models.Model):

    class DiscountType(models.TextChoices):
        PERCENT = "percent", "Percentage"
        FIXED = "fixed", "Fixed amount (KSh)"

    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="promotions"
    )

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, blank=True)
    description = models.TextField(blank=True)

    image = models.ImageField(
        upload_to="salon/promotions/",
        blank=True,
        validators=[validate_product_image]
    )

    discount_type = models.CharField(
        max_length=10,
        choices=DiscountType.choices,
        default=DiscountType.PERCENT
    )

    discount_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00")
    )

    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-starts_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["salon", "slug"],
                name="salon_promo_slug_uniq"
            ),
            models.CheckConstraint(
                condition=Q(discount_value__gte=0),
                name="salon_promo_value_nonneg"
            ),
            models.CheckConstraint(
                condition=(
                    ~Q(discount_type="percent")
                    | Q(discount_value__lte=100)
                ),
                name="salon_promo_percent_max"
            ),
            models.CheckConstraint(
                condition=Q(ends_at__gte=F("starts_at")),
                name="salon_promo_dates_valid"
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_salon_slug(
                Promotion,
                self.salon,
                self.title,
                self.pk
            )

        super().save(*args, **kwargs)

    @property
    def is_current(self):
        now = timezone.now()
        return (
            self.is_active
            and self.starts_at <= now <= self.ends_at
        )

    def __str__(self):
        return self.title


# ============================================================
# CUSTOMER REVIEWS
# ============================================================

class CustomerReview(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for approval"
        PUBLISHED = "published", "Published"
        HIDDEN = "hidden", "Hidden"

    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="reviews"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salon_reviews"
    )

    customer_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)

    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(max_length=2000)

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="salon_review_rating_valid"
            ),
            models.UniqueConstraint(
                fields=["salon", "user"],
                condition=Q(user__isnull=False),
                name="salon_user_review_uniq"
            ),
        ]

    def __str__(self):
        return f"{self.customer_name} - {self.rating}/5"


# ============================================================
# SALON ANALYTICS AND ACTIVITY LOGS
# ============================================================

class SalonActivity(models.Model):

    class EventType(models.TextChoices):
        PAGE_VIEW = "page_view", "Page view"
        SERVICE_VIEW = "service_view", "Service view"
        HAIRSTYLE_VIEW = "hairstyle_view", "Hairstyle view"
        PROMOTION_VIEW = "promotion_view", "Promotion view"
        WHATSAPP_CLICK = "whatsapp_click", "WhatsApp click"
        PHONE_CLICK = "phone_click", "Phone click"
        REVIEW_SUBMITTED = "review_submitted", "Review submitted"

    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="activities"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salon_activities"
    )

    event_type = models.CharField(
        max_length=30,
        choices=EventType.choices
    )

    page_path = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["salon", "event_type", "created_at"]
            ),
            models.Index(
                fields=["salon", "created_at"]
            ),
        ]

    def __str__(self):
        return f"{self.salon.name}: {self.event_type}"

# ============================================================
# FLO SALON WEBSITE POSTS
# ============================================================

class SalonPost(models.Model):

    class Category(models.TextChoices):
        BEAUTY_TIPS = "beauty_tips", "Beauty Tips"
        ANNOUNCEMENTS = "announcements", "Announcements"
        PROMOTIONS = "promotions", "Promotions"
        NEWS = "news", "News"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        UNPUBLISHED = "unpublished", "Unpublished"

    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="website_posts"
    )

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salon_website_posts"
    )

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, blank=True)

    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.BEAUTY_TIPS
    )

    excerpt = models.CharField(max_length=400, blank=True)
    body = models.TextField()

    cover_image = models.ImageField(
        upload_to="salon/posts/",
        blank=True,
        validators=[validate_product_image]
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT
    )

    is_featured = models.BooleanField(default=False)

    published_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["salon", "slug"],
                name="salon_post_slug_uniq"
            )
        ]

        indexes = [
            models.Index(
                fields=["salon", "status", "published_at"]
            ),
            models.Index(
                fields=["salon", "category", "status"]
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_salon_slug(
                SalonPost,
                self.salon,
                self.title,
                self.pk
            )

        super().save(*args, **kwargs)

    @property
    def is_publicly_visible(self):
        return (
            self.status == self.Status.PUBLISHED
            and self.published_at is not None
            and self.published_at <= timezone.now()
        )

    def __str__(self):
        return self.title

# ============================================================
# INDEPENDENT FLO SALON SUPER ADMIN CREDENTIAL
# ============================================================

class SalonAdminCredential(models.Model):
    """
    Separate FLO Salon login password.

    This credential does not change the user's KyT password.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="salon_admin_credential",
    )

    password_hash = models.CharField(max_length=256)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def set_password(self, raw_password):
        from django.contrib.auth.hashers import make_password

        self.password_hash = make_password(raw_password)

    def check_password(self, raw_password):
        from django.contrib.auth.hashers import check_password

        return (
            self.is_active
            and check_password(raw_password, self.password_hash)
        )

    def __str__(self):
        return f"FLO Salon credential for {self.user.email}"


# ============================================================
# FLO SALON CUSTOMER DIRECTORY
# ============================================================

class SalonCustomer(models.Model):
    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="customers",
    )

    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)

    preferred_services = models.ManyToManyField(
        SalonService,
        blank=True,
        related_name="preferred_by_customers",
    )

    preferred_hairstyles = models.ManyToManyField(
        Hairstyle,
        blank=True,
        related_name="preferred_by_customers",
    )

    notes = models.TextField(
        blank=True,
        help_text="Private notes for FLO Salon administrators.",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salon_customers_added",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        indexes = [
            models.Index(
                fields=["salon", "full_name"],
                name="salon_salon_salon_i_bf9e40_idx",
            ),
            models.Index(
                fields=["salon", "phone"],
                name="salon_salon_salon_i_9cec9a_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("salon", "phone"),
                name="salon_customer_phone_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.full_name} ({self.phone})"


# ============================================================
# FLO SALON CUSTOMER VISIT HISTORY AND PAYMENTS
# ============================================================

class SalonVisit(models.Model):

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PENDING = "pending", "Pending Verification"
        PARTIAL = "partial", "Partially Paid"
        PAID = "paid", "Paid"

    class PaymentMethod(models.TextChoices):
        MPESA = "mpesa", "M-Pesa"
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        BANK = "bank", "Bank Transfer"
        OTHER = "other", "Other"

    salon = models.ForeignKey(
        SalonProfile,
        on_delete=models.CASCADE,
        related_name="visits",
    )

    customer = models.ForeignKey(
        SalonCustomer,
        on_delete=models.PROTECT,
        related_name="visits",
    )

    visit_date = models.DateField(
        default=timezone.localdate,
        db_index=True,
    )

    services = models.ManyToManyField(
        SalonService,
        blank=True,
        related_name="customer_visits",
    )

    hairstyles = models.ManyToManyField(
        Hairstyle,
        blank=True,
        related_name="customer_visits",
    )

    amount_charged = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    # Only confirmed payments should be included here.
    amount_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
        db_index=True,
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.OTHER,
    )

    payment_reference = models.CharField(max_length=60, blank=True)

    payment_verified = models.BooleanField(default=False)

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salon_visit_payments_verified",
    )

    verified_at = models.DateTimeField(null=True, blank=True)

    notes = models.TextField(
        blank=True,
        help_text="Private notes about this customer's salon visit.",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salon_visits_recorded",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-visit_date", "-created_at"]

        constraints = [
            models.CheckConstraint(
                condition=Q(amount_charged__gte=0),
                name="salon_visit_charge_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(amount_paid__gte=0),
                name="salon_visit_paid_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(amount_paid__lte=F("amount_charged")),
                name="salon_visit_paid_not_overcharged",
            ),
        ]

        indexes = [
            models.Index(
                fields=["salon", "visit_date"],
                name="salon_salon_salon_i_2338b0_idx",
            ),
            models.Index(
                fields=["customer", "visit_date"],
                name="salon_salon_custome_8618a4_idx",
            ),
        ]

    def clean(self):
        super().clean()

        if self.customer_id and self.salon_id:
            if self.customer.salon_id != self.salon_id:
                raise ValidationError(
                    "The customer must belong to the same salon."
                )

    def __str__(self):
        return f"{self.customer.full_name} - {self.visit_date}"
