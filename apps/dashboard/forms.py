
from django import forms
from django.contrib.auth import get_user_model, password_validation

from apps.accounts.forms import BootstrapMixin
from apps.accounts.models import Permission, Role
from apps.catalog.models import Brand, Category, Product, Variant
from apps.ambassadors.models import Ambassador
from apps.core.models import Article, Banner, BusinessSettings, ContentPage
from apps.core.utils import normalize_phone
from apps.inventory.models import StockMovement
from apps.orders.delivery import COUNTIES
from apps.orders.models import Coupon, DeliveryDestination, DeliveryRate

User = get_user_model()
DT = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")


class BS(BootstrapMixin):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()


class CategoryForm(BS, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "is_active"]


class BrandForm(BS, forms.ModelForm):
    class Meta:
        model = Brand
        fields = ["name", "description", "logo"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class CouponForm(BS, forms.ModelForm):
    starts_at = forms.DateTimeField(required=False, widget=DT, input_formats=["%Y-%m-%dT%H:%M"])
    ends_at = forms.DateTimeField(required=False, widget=DT, input_formats=["%Y-%m-%dT%H:%M"])

    class Meta:
        model = Coupon
        fields = [
            "code", "description", "percent_off", "amount_off", "min_order",
            "starts_at", "ends_at", "usage_limit", "per_customer_limit",
            "registered_only", "is_active"
        ]

    def clean(self):
        d = super().clean()
        if not d.get("percent_off") and not d.get("amount_off"):
            raise forms.ValidationError("Enter either a percentage or a fixed amount.")
        if d.get("percent_off") and d["percent_off"] > 100:
            self.add_error("percent_off", "Percentage cannot be above 100.")
        return d


class DeliveryRateForm(BS, forms.ModelForm):
    class Meta:
        model = DeliveryRate
        fields = ["min_km", "max_km", "fee"]

    def clean(self):
        d = super().clean()
        if d.get("min_km") is not None and d.get("max_km") is not None and d["max_km"] <= d["min_km"]:
            raise forms.ValidationError("Maximum km must be more than minimum km.")
        return d


class DeliveryDestinationForm(BS, forms.ModelForm):
    class Meta:
        model = DeliveryDestination
        fields = [
            "name",
            "county_aliases",
            "town_aliases",
            "is_county_wide",
            "min_fee",
            "max_fee",
            "customer_fee",
            "is_active",
            "is_suspended",
            "suspension_reason",
            "is_fallback",
            "sort_order",
        ]
        widgets = {
            "county_aliases": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "One county alias per line",
            }),
            "town_aliases": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "One town alias per line",
            }),
            "suspension_reason": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Explain why delivery is temporarily unavailable",
            }),
        }
        help_texts = {
            "county_aliases": "County names and aliases, one per line.",
            "town_aliases": "Exact town names and alternative spellings, one per line.",
            "is_county_wide": "Apply this tariff to the entire configured county.",
            "min_fee": "Suggested minimum customer delivery fee in KSh.",
            "max_fee": "Suggested maximum customer delivery fee in KSh.",
            "customer_fee": "Actual delivery fee charged to the customer.",
            "is_suspended": "Temporarily stop new deliveries to this destination.",
            "suspension_reason": "Reason displayed to customers.",
            "is_fallback": "Use this destination when no specific destination matches.",
            "sort_order": "Controls display and matching order.",
        }


class ContentPageForm(BS, forms.ModelForm):
    class Meta:
        model = ContentPage
        fields = ["title", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 14})}


class AboutPageForm(BS, forms.ModelForm):
    """Dedicated editor for the rich About Us page."""

    class Meta:
        model = ContentPage
        fields = [
            "title",
            "introduction",
            "who_we_are",
            "our_story",
            "mission",
            "vision",
            "why_choose_us",
            "core_values",
            "beauty_philosophy",
            "closing_message",
            "hero_image",
            "story_image",
        ]

        widgets = {
            "introduction": forms.Textarea(attrs={"rows": 4}),
            "who_we_are": forms.Textarea(attrs={"rows": 5}),
            "our_story": forms.Textarea(attrs={"rows": 6}),
            "mission": forms.Textarea(attrs={"rows": 4}),
            "vision": forms.Textarea(attrs={"rows": 4}),
            "why_choose_us": forms.Textarea(attrs={"rows": 5}),
            "core_values": forms.Textarea(attrs={"rows": 5}),
            "beauty_philosophy": forms.Textarea(attrs={"rows": 5}),
            "closing_message": forms.Textarea(attrs={"rows": 4}),
        }


class WebsiteCustomizationForm(BS, forms.ModelForm):
    class Meta:
        model = BusinessSettings
        fields = [
            # Business identity and contact details
            "business_name", "tagline", "address", "phone",
            "email", "opening_hours",
            "whatsapp_number", "facebook_url", "instagram_url",
            "tiktok_url",

            # Logo, favicon and brand colours
            "logo", "favicon", "primary_color", "accent_color",
            "background_color", "text_color", "footer_color",

            # Header and location bar
            "show_location_bar", "location_bar_text",
            "show_business_phone_in_header",

            # Homepage hero
            "show_hero", "hero_title", "hero_subtitle",
            "hero_image", "show_hero_buttons",
            "hero_button_text", "hero_secondary_button_text",

            # Homepage highlights
            "show_highlights",
            "highlight_1_title", "highlight_1_text",
            "highlight_2_title", "highlight_2_text",
            "highlight_3_title", "highlight_3_text",

            # Homepage sections
            "show_categories", "categories_heading",
            "show_sale_section", "sale_heading",
            "sale_badge_text", "sale_link_text",
            "show_featured_section", "featured_heading",
            "show_wholesale_section", "wholesale_heading",
            "wholesale_link_text",
            "show_recent_section", "recent_heading",
            "show_newest_section", "newest_heading",

            # Newsletter and footer
            "show_newsletter", "newsletter_heading",
            "newsletter_text", "newsletter_button_text",
            "footer_copyright_text", "footer_notice",
            "show_whatsapp_button", "show_social_links",
        ]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "tagline": forms.Textarea(attrs={"rows": 2}),
            "hero_subtitle": forms.Textarea(attrs={"rows": 3}),
            "location_bar_text": forms.Textarea(attrs={"rows": 2}),
            "primary_color": forms.TextInput(attrs={"type": "color"}),
            "accent_color": forms.TextInput(attrs={"type": "color"}),
            "background_color": forms.TextInput(attrs={"type": "color"}),
            "text_color": forms.TextInput(attrs={"type": "color"}),
            "footer_color": forms.TextInput(attrs={"type": "color"}),
        }


class SettingsForm(BS, forms.ModelForm):
    class Meta:
        model = BusinessSettings
        exclude = [
            "updated_at",
            "business_name", "tagline", "address", "phone",
            "email", "opening_hours", "whatsapp_number",
            "facebook_url", "instagram_url", "tiktok_url",
            "logo", "favicon", "primary_color", "accent_color",
            "background_color", "text_color", "footer_color",
            "show_location_bar", "location_bar_text",
            "show_business_phone_in_header",
            "show_hero", "hero_title", "hero_subtitle",
            "hero_image", "show_hero_buttons",
            "hero_button_text", "hero_secondary_button_text",
            "show_highlights",
            "highlight_1_title", "highlight_1_text",
            "highlight_2_title", "highlight_2_text",
            "highlight_3_title", "highlight_3_text",
            "show_categories", "categories_heading",
            "show_sale_section", "sale_heading",
            "sale_badge_text", "sale_link_text",
            "show_featured_section", "featured_heading",
            "show_wholesale_section", "wholesale_heading",
            "wholesale_link_text",
            "show_recent_section", "recent_heading",
            "show_newest_section", "newest_heading",
            "show_newsletter", "newsletter_heading",
            "newsletter_text", "newsletter_button_text",
            "show_whatsapp_button", "show_social_links",
        ]


PRICE_FIELDS = [
    "retail_price", "wholesale_price", "min_wholesale_qty",
    "discount_percent", "sale_ends_at", "cost_price"
]


class ProductForm(BS, forms.ModelForm):
    sale_ends_at = forms.DateTimeField(
        required=False,
        widget=DT,
        input_formats=["%Y-%m-%dT%H:%M"],
        label="Sale ends at",
        help_text="Optional. The discount stops by itself at this time."
    )
    initial_stock = forms.IntegerField(
        min_value=0,
        required=False,
        initial=0,
        label="Opening stock quantity",
        help_text="Only when creating the product."
    )

    class Meta:
        model = Product
        fields = [
            "name", "sku", "category", "brand", "description", "image",
            "retail_price", "wholesale_price", "min_wholesale_qty",
            "discount_percent", "sale_ends_at", "cost_price",
            "low_stock_threshold", "is_active", "is_featured"
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)
        self.fields["category"].queryset = Category.objects.all()

        if self.instance.pk:
            del self.fields["initial_stock"]
        elif user is not None and not user.has_perm_code("inventory.adjust"):
            del self.fields["initial_stock"]

        if user is not None and self.instance.pk and not user.has_perm_code("products.edit_prices"):
            for f in PRICE_FIELDS:
                self.fields[f].disabled = True
                self.fields[f].help_text = "You do not have permission to change prices."

    def clean_sku(self):
        sku = self.cleaned_data["sku"].strip().upper()
        if Variant.objects.filter(
            sku=sku
        ).exclude(product=self.instance if self.instance.pk else None).exists():
            raise forms.ValidationError("This SKU is already used by a variant.")
        return sku

    def clean(self):
        d = super().clean()
        w, r = d.get("wholesale_price"), d.get("retail_price")
        if w is not None and r is not None and w > r:
            self.add_error(
                "wholesale_price",
                "Wholesale price should not be higher than the retail price."
            )
        return d


class VariantForm(BS, forms.ModelForm):
    initial_stock = forms.IntegerField(
        min_value=0,
        required=False,
        initial=0,
        label="Opening stock"
    )

    class Meta:
        model = Variant
        fields = ["name", "sku", "retail_price", "wholesale_price", "is_active"]

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)

        if self.instance.pk or (
            user is not None and not user.has_perm_code("inventory.adjust")
        ):
            del self.fields["initial_stock"]

        if user is not None and self.instance.pk and not user.has_perm_code("products.edit_prices"):
            for f in ("retail_price", "wholesale_price"):
                self.fields[f].disabled = True

    def clean_sku(self):
        sku = self.cleaned_data["sku"].strip().upper()
        if Product.objects.filter(
            sku=sku
        ).exclude(pk=self.instance.product_id).exists():
            raise forms.ValidationError("This SKU is already used by a product.")
        return sku


class StockAdjustForm(BS, forms.Form):
    KINDS = [
        (StockMovement.RECEIVED, "Stock received (add)"),
        (StockMovement.RETURNED, "Customer return (add)"),
        (StockMovement.ADJUSTMENT, "Correction (add or remove)")
    ]
    kind = forms.ChoiceField(choices=KINDS)
    quantity = forms.IntegerField(
        help_text="Use a minus number only for corrections, e.g. -3 for 3 damaged items."
    )
    note = forms.CharField(max_length=200, required=False)

    def clean(self):
        d = super().clean()
        q, k = d.get("quantity"), d.get("kind")
        if q is not None:
            if q == 0:
                self.add_error("quantity", "Quantity cannot be zero.")
            elif k != StockMovement.ADJUSTMENT and q < 0:
                self.add_error("quantity", "Use 'Correction' to remove stock.")
        return d


class CustomerForm(BS, forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "phone", "email", "is_active"]

    def clean_phone(self):
        p = normalize_phone(self.cleaned_data["phone"] or "")
        if not p:
            raise forms.ValidationError("Enter a valid Kenyan phone number.")
        if User.objects.filter(phone=p).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this phone number.")
        return p

    def clean_email(self):
        e = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=e).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return e


class CustomerCreateForm(CustomerForm):
    password = forms.CharField(
        widget=forms.PasswordInput,
        min_length=12,
        help_text="Give this password to the customer; they can change it after logging in."
    )

    class Meta(CustomerForm.Meta):
        fields = ["full_name", "phone", "email", "password"]

    def clean_password(self):
        pw = self.cleaned_data["password"]
        candidate_user = User(
            full_name=self.cleaned_data.get("full_name", ""),
            email=self.cleaned_data.get("email", ""),
            phone=self.cleaned_data.get("phone", ""),
        )
        password_validation.validate_password(pw, user=candidate_user)
        return pw


class StaffForm(BS, forms.ModelForm):
    roles = forms.ModelMultipleChoiceField(
        queryset=Role.objects.all(),
        required=False,
        widget=forms.CheckboxSelectMultiple
    )
    password = forms.CharField(
        widget=forms.PasswordInput,
        required=False,
        help_text="Leave blank to generate a temporary password automatically."
    )

    class Meta:
        model = User
        fields = ["full_name", "email", "phone"]

    def __init__(self, *a, can_assign_roles=False, creating=False, **kw):
        super().__init__(*a, **kw)
        self.fields["roles"].widget.attrs["class"] = "form-check-input"
        self.fields["phone"].required = False

        if not can_assign_roles:
            del self.fields["roles"]

        if not creating:
            del self.fields["password"]
        else:
            self.fields["password"].widget.attrs["autocomplete"] = "new-password"

    def clean_email(self):
        e = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=e).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return e

    def clean_phone(self):
        raw = self.cleaned_data.get("phone")
        if not raw:
            return None
        p = normalize_phone(raw)
        if not p:
            raise forms.ValidationError("Enter a valid Kenyan phone number.")
        if User.objects.filter(phone=p).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this phone number.")
        return p

    def clean_password(self):
        pw = self.cleaned_data.get("password")
        if pw:
            candidate_user = self.instance if self.instance.pk else User()
            candidate_user.full_name = self.cleaned_data.get("full_name", "")
            candidate_user.email = self.cleaned_data.get("email", "")
            candidate_user.phone = self.cleaned_data.get("phone", "")
            password_validation.validate_password(pw, user=candidate_user)
        return pw


class SetPasswordForm(BS, forms.Form):
    password = forms.CharField(
        widget=forms.PasswordInput,
        min_length=12,
        label="New password"
    )

    def __init__(self, *args, user=None, **kwargs):
        self.target_user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        pw = self.cleaned_data["password"]
        password_validation.validate_password(pw, user=self.target_user)
        return pw


class RoleForm(BS, forms.ModelForm):
    class Meta:
        model = Role
        fields = ["name", "description"]


class ManualPaymentForm(BS, forms.Form):
    amount = forms.DecimalField(min_value=1, decimal_places=2, max_digits=12)
    method = forms.ChoiceField(choices=[
        ("till", "M-Pesa Till (paid at shop)"),
        ("cash", "Cash"),
        ("bank", "Bank transfer"),
        ("mpesa_manual", "M-Pesa (other)")
    ])
    reference = forms.CharField(max_length=60, help_text="Receipt or transaction code")


class RefundForm(BS, forms.Form):
    amount = forms.DecimalField(min_value=1, decimal_places=2, max_digits=12)
    reason = forms.CharField(max_length=250)


class BannerForm(BS, forms.ModelForm):
    starts_at = forms.DateTimeField(
        required=False,
        widget=DT,
        input_formats=["%Y-%m-%dT%H:%M"]
    )
    ends_at = forms.DateTimeField(
        required=False,
        widget=DT,
        input_formats=["%Y-%m-%dT%H:%M"]
    )

    class Meta:
        model = Banner
        fields = [
            "title", "subtitle", "image", "link", "button_text",
            "position", "is_active", "starts_at", "ends_at"
        ]

    def clean_image(self):
        from apps.catalog.validators import validate_product_image
        img = self.cleaned_data.get("image")
        if img and hasattr(img, "content_type"):
            validate_product_image(img)
        return img


class ArticleForm(BS, forms.ModelForm):
    published_at = forms.DateTimeField(
        widget=DT,
        input_formats=["%Y-%m-%dT%H:%M"],
        label="Publish date"
    )

    class Meta:
        model = Article
        fields = [
            "title", "excerpt", "body", "image",
            "is_published", "published_at"
        ]
        widgets = {"body": forms.Textarea(attrs={"rows": 14})}

    def clean_image(self):
        from apps.catalog.validators import validate_product_image
        img = self.cleaned_data.get("image")
        if img and hasattr(img, "content_type"):
            validate_product_image(img)
        return img


class AmbassadorForm(BS, forms.ModelForm):
    class Meta:
        model = Ambassador
        fields = ["display_name", "status", "commission_percent", "bio", "social_link"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

    def clean_commission_percent(self):
        c = self.cleaned_data["commission_percent"]
        if not 0 <= c <= 50:
            raise forms.ValidationError("Commission must be between 0 and 50 percent.")
        return c


class PayoutForm(BS, forms.Form):
    amount = forms.DecimalField(min_value=1, decimal_places=2, max_digits=12)
    method = forms.ChoiceField(choices=[
        ("mpesa", "M-Pesa"),
        ("bank", "Bank transfer"),
        ("cash", "Cash")
    ])
    reference = forms.CharField(
        max_length=60,
        help_text="The M-Pesa/bank code of the money you sent"
    )
