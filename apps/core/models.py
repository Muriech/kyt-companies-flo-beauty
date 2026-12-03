
from django.conf import settings
from django.core.cache import cache
from django.db import models
from django.utils import timezone


BRANDING_UPLOAD_PATH = "branding/"
ABOUT_UPLOAD_PATH = "about/"


class BusinessSettings(models.Model):
    """Single row holding everything the owner can change without touching code."""

    business_name = models.CharField(
        max_length=120,
        default="KyT COMPANIES"
    )
    tagline = models.CharField(
        max_length=200,
        blank=True,
        default="Beauty products for wholesale and retail customers"
    )
    address = models.TextField(
        default="Kimathi House, Nairobi CBD, Second Floor, Shops 27 and 28, Nairobi, Kenya"
    )
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    opening_hours = models.CharField(max_length=200, blank=True)
    currency = models.CharField(max_length=5, default="KES")
    tax_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        help_text="VAT/tax added to orders. Leave 0 if prices already include tax or you charge none."
    )

    free_delivery_county = models.CharField(max_length=60, default="Nairobi")

    delivery_suspended = models.BooleanField(
        default=False,
        help_text="Temporarily stop customers from placing new delivery orders."
    )
    delivery_suspension_reason = models.TextField(
        blank=True,
        help_text="Reason displayed to customers when delivery is suspended."
    )

    shop_latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True
    )
    shop_longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True
    )

    hero_title = models.CharField(max_length=160, default="Beauty, delivered.")
    hero_subtitle = models.CharField(
        max_length=300,
        blank=True,
        default="Shop wholesale and retail beauty products from our Nairobi store."
    )

    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)

    whatsapp_number = models.CharField(
        max_length=30,
        blank=True,
        help_text="International format, e.g. 254712345678"
    )

    low_stock_alert_email = models.EmailField(blank=True)
    ai_enabled = models.BooleanField(default=True)

    cod_enabled = models.BooleanField(
        "Allow cash on delivery / pay at shop",
        default=False
    )

    ambassadors_enabled = models.BooleanField(
        "Brand ambassador programme open for applications",
        default=True
    )

    default_commission_percent = models.DecimalField(
        "Default ambassador commission %",
        max_digits=5,
        decimal_places=2,
        default=5
    )

    logo = models.ImageField(
        upload_to=BRANDING_UPLOAD_PATH,
        blank=True,
        help_text="Business logo displayed on the website."
    )
    favicon = models.ImageField(
        upload_to=BRANDING_UPLOAD_PATH,
        blank=True,
        help_text="Small browser tab icon."
    )

    primary_color = models.CharField(max_length=7, default="#4a1942")
    accent_color = models.CharField(max_length=7, default="#c0396b")
    background_color = models.CharField(max_length=7, default="#fbf6f3")
    text_color = models.CharField(max_length=7, default="#2b2230")
    footer_color = models.CharField(max_length=7, default="#4a1942")

    show_location_bar = models.BooleanField(default=True)
    location_bar_text = models.CharField(
        max_length=200,
        default="Kimathi House, Nairobi CBD · Shops 27 & 28"
    )
    show_business_phone_in_header = models.BooleanField(default=True)

    hero_image = models.ImageField(
        upload_to=BRANDING_UPLOAD_PATH,
        blank=True,
        help_text="Optional background image for the homepage hero."
    )
    hero_button_text = models.CharField(max_length=60, default="Shop now")
    hero_secondary_button_text = models.CharField(
        max_length=60,
        default="Wholesale deals"
    )
    show_hero = models.BooleanField(default=True)
    show_hero_buttons = models.BooleanField(default=True)

    highlight_1_title = models.CharField(
        max_length=100,
        default="Free delivery in Nairobi"
    )
    highlight_1_text = models.CharField(
        max_length=180,
        default="Or collect free from our CBD shop"
    )
    highlight_2_title = models.CharField(
        max_length=100,
        default="Pay with M-Pesa"
    )
    highlight_2_text = models.CharField(
        max_length=180,
        default="Secure prompt straight to your phone"
    )
    highlight_3_title = models.CharField(
        max_length=100,
        default="Wholesale & retail"
    )
    highlight_3_text = models.CharField(
        max_length=180,
        default="Better prices when you buy in bulk"
    )
    show_highlights = models.BooleanField(default=True)

    show_categories = models.BooleanField(default=True)
    categories_heading = models.CharField(
        max_length=100,
        default="Shop by category"
    )

    show_sale_section = models.BooleanField(default=True)
    sale_heading = models.CharField(max_length=100, default="On sale")
    sale_badge_text = models.CharField(max_length=60, default="Limited time")
    sale_link_text = models.CharField(max_length=60, default="See all deals")

    show_featured_section = models.BooleanField(default=True)
    featured_heading = models.CharField(max_length=100, default="Featured")

    show_wholesale_section = models.BooleanField(default=True)
    wholesale_heading = models.CharField(
        max_length=100,
        default="Wholesale deals"
    )
    wholesale_link_text = models.CharField(max_length=60, default="See all")

    show_recent_section = models.BooleanField(default=True)
    recent_heading = models.CharField(
        max_length=100,
        default="Recently viewed"
    )

    show_newest_section = models.BooleanField(default=True)
    newest_heading = models.CharField(
        max_length=100,
        default="New arrivals"
    )

    show_newsletter = models.BooleanField(default=True)
    newsletter_heading = models.CharField(
        max_length=120,
        default="Get beauty tips and offers"
    )
    newsletter_text = models.CharField(
        max_length=200,
        default="Join our mailing list. Unsubscribe any time."
    )
    newsletter_button_text = models.CharField(
        max_length=50,
        default="Subscribe"
    )

    footer_copyright_text = models.CharField(
        max_length=160,
        default="KyT COMPANIES",
        verbose_name="Footer copyright text",
        help_text="Displayed after the automatic copyright year."
    )
    footer_notice = models.CharField(
        max_length=120,
        default="All prices in KSH.",
        verbose_name="Footer notice",
        help_text="Additional text displayed beside the copyright."
    )

    show_whatsapp_button = models.BooleanField(default=True)
    show_social_links = models.BooleanField(default=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Business settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete("business_settings")

    @classmethod
    def load(cls):
        obj = cache.get("business_settings")
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set("business_settings", obj, 60)
        return obj

    @property
    def whatsapp_link(self):
        return (
            f"https://wa.me/{self.whatsapp_number}"
            if self.whatsapp_number
            else ""
        )


class ContentPage(models.Model):
    """Editable website pages: About Us, FAQs and policies."""

    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=150)

    body = models.TextField(
        help_text="Plain text. Blank lines start a new paragraph."
    )

    introduction = models.TextField(blank=True)
    who_we_are = models.TextField(blank=True)
    our_story = models.TextField(blank=True)
    mission = models.TextField(blank=True)
    vision = models.TextField(blank=True)
    why_choose_us = models.TextField(blank=True)
    core_values = models.TextField(blank=True)
    beauty_philosophy = models.TextField(blank=True)
    closing_message = models.TextField(blank=True)

    hero_image = models.ImageField(
        upload_to=ABOUT_UPLOAD_PATH,
        blank=True,
    )
    story_image = models.ImageField(
        upload_to=ABOUT_UPLOAD_PATH,
        blank=True,
    )

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class AuditLog(models.Model):
    """Append-only record of sensitive actions."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+"
    )
    user_label = models.CharField(max_length=200, blank=True)
    action = models.CharField(max_length=80, db_index=True)
    object_type = models.CharField(max_length=80, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    object_label = models.CharField(max_length=200, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionError("Audit logs cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Audit logs cannot be deleted.")


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications"
    )
    title = models.CharField(max_length=160)
    message = models.TextField(blank=True)
    link = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "is_read"])
        ]


class Banner(models.Model):
    """Homepage slides, managed from the dashboard."""

    title = models.CharField(max_length=120)
    subtitle = models.CharField(max_length=220, blank=True)
    image = models.ImageField(upload_to="banners/")
    link = models.CharField(
        max_length=200,
        blank=True,
        help_text="Where the button goes, e.g. /shop/sale/"
    )
    button_text = models.CharField(max_length=40, blank=True, default="Shop now")
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.title

    @classmethod
    def live(cls):
        now = timezone.now()
        return [
            banner
            for banner in cls.objects.filter(is_active=True)
            if (
                not banner.starts_at or banner.starts_at <= now
            ) and (
                not banner.ends_at or banner.ends_at > now
            )
        ]


class Article(models.Model):
    """Beauty tips / blog."""

    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    excerpt = models.CharField(max_length=300, blank=True)
    body = models.TextField(
        help_text="Plain text. Blank lines start a new paragraph."
    )
    image = models.ImageField(upload_to="blog/", blank=True)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-published_at"]

    def save(self, *a, **kw):
        from django.utils.text import slugify

        if not self.slug:
            base = slugify(self.title)[:150] or "post"
            slug, n = base, 2

            while Article.objects.filter(
                slug=slug
            ).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1

            self.slug = slug

        super().save(*a, **kw)

    def __str__(self):
        return self.title


class Subscriber(models.Model):
    email = models.EmailField(unique=True)
    token = models.CharField(max_length=40, unique=True, editable=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *a, **kw):
        if not self.token:
            import secrets
            self.token = secrets.token_urlsafe(24)

        self.email = self.email.strip().lower()
        super().save(*a, **kw)
class ActiveSession(models.Model):
    """Tracks authenticated sessions for activity monitoring."""

    class Workspace(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        KYT = "kyt", "KyT COMPANIES"
        SALON = "salon", "FLO Salon"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="activity_sessions",
    )

    workspace = models.CharField(
        max_length=20,
        choices=Workspace.choices,
        db_index=True,
    )

    session_key_hash = models.CharField(
        max_length=64,
        unique=True,
    )

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
    )

    user_agent = models.CharField(max_length=1000, blank=True)

    login_at = models.DateTimeField(default=timezone.now, db_index=True)
    last_seen = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    logged_out_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-last_seen"]
        indexes = [
            models.Index(
                fields=["workspace", "is_active", "last_seen"],
                name="activity_ws_active_seen_idx",
            ),
            models.Index(
                fields=["user", "workspace"],
                name="activity_user_ws_idx",
            ),
        ]

    def __str__(self):
        return f"{self.workspace} session - {self.user_id or 'Unknown user'}"
