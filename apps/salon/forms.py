
from datetime import datetime
from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.core.utils import normalize_phone

from .models import (
    SalonRole,
    SalonProfile,
    SalonService,
    Hairstyle,
    GalleryImage,
    SalonPost,
    Promotion,
    SalonCustomer,
    SalonVisit,
    CustomerReview,
)

User = get_user_model()


class SalonStaffCreateForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        label="Full name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter staff member's full name",
        }),
    )

    email = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "staff@example.com",
        }),
    )

    phone = forms.CharField(
        max_length=30,
        required=False,
        label="Phone number",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "+254...",
        }),
    )

    role = forms.ModelChoiceField(
        queryset=SalonRole.objects.none(),
        label="FLO Salon role",
        empty_label="Select a Salon role",
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
    )

    def __init__(self, *args, salon=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.salon = salon

        if salon:
            self.fields["role"].queryset = (
                SalonRole.objects.filter(salon=salon).order_by("name")
            )

    def clean_full_name(self):
        full_name = self.cleaned_data["full_name"].strip()

        if len(full_name) < 2:
            raise forms.ValidationError(
                "Please enter the staff member's full name."
            )

        return full_name

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email address already exists."
            )

        return email

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()

        if not phone:
            return None

        normalized = normalize_phone(phone)

        if not normalized:
            raise forms.ValidationError(
                "Enter a valid phone number."
            )

        if User.objects.filter(phone=normalized).exists():
            raise forms.ValidationError(
                "This phone number is already registered."
            )

        return normalized

    def clean_role(self):
        role = self.cleaned_data["role"]

        if not self.salon or role.salon_id != self.salon.id:
            raise forms.ValidationError(
                "Select a valid role belonging to FLO Salon."
            )

        return role


class SalonPostForm(forms.ModelForm):
    published_at = forms.DateTimeField(
        required=False,
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            attrs={
                "class": "form-control",
                "type": "datetime-local",
            },
            format="%Y-%m-%dT%H:%M",
        ),
        label="Publication date and time",
        help_text="Leave blank to publish immediately when publishing.",
    )

    class Meta:
        model = SalonPost
        fields = [
            "title",
            "category",
            "excerpt",
            "body",
            "cover_image",
            "is_featured",
            "status",
            "published_at",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter article title",
            }),
            "category": forms.Select(attrs={
                "class": "form-control",
            }),
            "excerpt": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Write a short introduction",
            }),
            "body": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 12,
                "placeholder": "Write your article here",
            }),
            "cover_image": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "is_featured": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "status": forms.Select(attrs={
                "class": "form-control",
            }),
        }

    def clean_title(self):
        title = self.cleaned_data["title"].strip()

        if len(title) < 3:
            raise forms.ValidationError(
                "The title must contain at least 3 characters."
            )

        return title

    def clean_excerpt(self):
        return self.cleaned_data.get("excerpt", "").strip()

    def clean_body(self):
        body = self.cleaned_data["body"].strip()

        if len(body) < 10:
            raise forms.ValidationError(
                "Please write a little more content for this article."
            )

        return body

    def clean(self):
        cleaned_data = super().clean()

        status = cleaned_data.get("status")
        published_at = cleaned_data.get("published_at")

        if (
            status == SalonPost.Status.PUBLISHED
            and not published_at
        ):
            cleaned_data["published_at"] = timezone.now()

        return cleaned_data


class SalonProfileForm(forms.ModelForm):
    DAYS = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]

    opening_hours = forms.JSONField(
        required=False,
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = SalonProfile
        fields = [
            "name",
            "tagline",
            "description",
            "address",
            "city",
            "country",
            "phone",
            "whatsapp_number",
            "email",
            "logo",
            "cover_image",
            "website_url",
            "instagram_url",
            "facebook_url",
            "tiktok_url",
            "opening_hours",
            "is_active",
        ]

        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "tagline": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
            }),
            "address": forms.TextInput(attrs={"class": "form-control"}),
            "city": forms.TextInput(attrs={"class": "form-control"}),
            "country": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "whatsapp_number": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "logo": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "cover_image": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "website_url": forms.URLInput(attrs={"class": "form-control"}),
            "instagram_url": forms.URLInput(attrs={"class": "form-control"}),
            "facebook_url": forms.URLInput(attrs={"class": "form-control"}),
            "tiktok_url": forms.URLInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        existing_hours = self.instance.opening_hours or {}

        if not isinstance(existing_hours, dict):
            existing_hours = {}

        if self.is_bound:
            for day in self.DAYS:
                prefix = day.lower()

                if self.data.get(f"{prefix}_closed") == "on":
                    continue

                opening = self.data.get(
                    f"{prefix}_opening", ""
                ).strip()

                closing = self.data.get(
                    f"{prefix}_closing", ""
                ).strip()

                if opening and closing:
                    existing_hours[day] = (
                        f"{opening} - {closing}"
                    )
                elif opening or closing:
                    existing_hours[day] = ""

                elif day in existing_hours:
                    existing_hours.pop(day)

        for day in self.DAYS:
            prefix = day.lower()
            value = existing_hours.get(day, "")

            opening_time = ""
            closing_time = ""
            is_closed = value == "Closed"

            if isinstance(value, str) and " - " in value:
                opening_raw, closing_raw = value.split(" - ", 1)

                try:
                    opening_time = datetime.strptime(
                        opening_raw.strip(),
                        "%I:%M %p",
                    ).strftime("%H:%M")
                except ValueError:
                    opening_time = ""

                try:
                    closing_time = datetime.strptime(
                        closing_raw.strip(),
                        "%I:%M %p",
                    ).strftime("%H:%M")
                except ValueError:
                    closing_time = ""

            self.fields[f"{prefix}_opening"] = forms.TimeField(
                required=False,
                input_formats=["%H:%M"],
                widget=forms.TimeInput(attrs={
                    "type": "time",
                    "class": "form-control",
                }),
                initial=opening_time,
                label="Opening time",
            )

            self.fields[f"{prefix}_closing"] = forms.TimeField(
                required=False,
                input_formats=["%H:%M"],
                widget=forms.TimeInput(attrs={
                    "type": "time",
                    "class": "form-control",
                }),
                initial=closing_time,
                label="Closing time",
            )

            self.fields[f"{prefix}_closed"] = forms.BooleanField(
                required=False,
                initial=is_closed,
                widget=forms.CheckboxInput(attrs={
                    "class": "form-check-input",
                }),
                label="Closed",
            )

    def clean(self):
        cleaned_data = super().clean()
        hours = {}

        for day in self.DAYS:
            prefix = day.lower()

            opening = cleaned_data.get(f"{prefix}_opening")
            closing = cleaned_data.get(f"{prefix}_closing")
            closed = cleaned_data.get(f"{prefix}_closed")

            if closed:
                hours[day] = "Closed"
                continue

            if opening and closing:
                if closing <= opening:
                    self.add_error(
                        f"{prefix}_closing",
                        "Closing time must be later than opening time.",
                    )
                    continue

                hours[day] = (
                    f"{opening.strftime('%I:%M %p')} - "
                    f"{closing.strftime('%I:%M %p')}"
                )

            elif opening or closing:
                self.add_error(
                    f"{prefix}_closing" if opening else f"{prefix}_opening",
                    "Enter both times, or mark the day as closed.",
                )

        cleaned_data["opening_hours"] = hours
        return cleaned_data

    def clean_opening_hours(self):
        return self.cleaned_data.get("opening_hours") or {}


class SalonServiceForm(forms.ModelForm):

    class Meta:
        model = SalonService
        fields = [
            "name",
            "category",
            "description",
            "price_from",
            "price_to",
            "duration_minutes",
            "image",
            "is_active",
            "is_featured",
        ]

        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Knotless Braids",
            }),
            "category": forms.Select(attrs={
                "class": "form-control",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Describe this salon service...",
            }),
            "price_from": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
                "placeholder": "Starting price in KSh",
            }),
            "price_to": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
                "placeholder": "Maximum price in KSh (optional)",
            }),
            "duration_minutes": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "placeholder": "Duration in minutes",
            }),
            "image": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "is_featured": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()

        if len(name) < 2:
            raise forms.ValidationError(
                "Service name must contain at least 2 characters."
            )

        return name

    def clean(self):
        cleaned_data = super().clean()

        price_from = cleaned_data.get("price_from")
        price_to = cleaned_data.get("price_to")

        if price_from is not None and price_from < 0:
            self.add_error(
                "price_from",
                "Starting price cannot be negative."
            )

        if price_to is not None and price_to < 0:
            self.add_error(
                "price_to",
                "Maximum price cannot be negative."
            )

        if (
            price_from is not None
            and price_to is not None
            and price_to < price_from
        ):
            self.add_error(
                "price_to",
                "Maximum price cannot be below starting price."
            )

        return cleaned_data


class HairstyleForm(forms.ModelForm):

    class Meta:
        model = Hairstyle
        fields = [
            "service",
            "name",
            "description",
            "image",
            "price",
            "duration_minutes",
            "is_featured",
            "is_active",
        ]

        widgets = {
            "service": forms.Select(attrs={
                "class": "form-control",
            }),
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Knotless Braids",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Describe this hairstyle...",
            }),
            "image": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "price": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
                "placeholder": "Price in KSh (optional)",
            }),
            "duration_minutes": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "placeholder": "Duration in minutes",
            }),
            "is_featured": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def __init__(self, *args, salon=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.salon = salon

        self.fields["service"].required = False
        self.fields["service"].queryset = (
            SalonService.objects.filter(salon=salon).order_by("name")
            if salon else SalonService.objects.none()
        )

    def clean_name(self):
        name = self.cleaned_data["name"].strip()

        if len(name) < 2:
            raise forms.ValidationError(
                "Hairstyle name must contain at least 2 characters."
            )

        return name

    def clean(self):
        cleaned_data = super().clean()

        service = cleaned_data.get("service")
        price = cleaned_data.get("price")

        if service and self.salon and service.salon_id != self.salon.id:
            self.add_error(
                "service",
                "Select a service belonging to FLO Salon."
            )

        if price is not None and price < 0:
            self.add_error(
                "price",
                "Price cannot be negative."
            )

        return cleaned_data


class GalleryImageForm(forms.ModelForm):

    class Meta:
        model = GalleryImage
        fields = [
            "hairstyle",
            "service",
            "image",
            "caption",
            "position",
            "is_active",
        ]

        widgets = {
            "hairstyle": forms.Select(attrs={
                "class": "form-control",
            }),
            "service": forms.Select(attrs={
                "class": "form-control",
            }),
            "image": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "caption": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Describe this gallery photo...",
            }),
            "position": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def __init__(self, *args, salon=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.salon = salon

        self.fields["hairstyle"].required = False
        self.fields["service"].required = False

        self.fields["hairstyle"].queryset = (
            Hairstyle.objects.filter(salon=salon).order_by("name")
            if salon else Hairstyle.objects.none()
        )

        self.fields["service"].queryset = (
            SalonService.objects.filter(salon=salon).order_by("name")
            if salon else SalonService.objects.none()
        )

    def clean(self):
        cleaned_data = super().clean()

        hairstyle = cleaned_data.get("hairstyle")
        service = cleaned_data.get("service")

        if hairstyle and self.salon and hairstyle.salon_id != self.salon.id:
            self.add_error(
                "hairstyle",
                "Select a hairstyle belonging to FLO Salon."
            )

        if service and self.salon and service.salon_id != self.salon.id:
            self.add_error(
                "service",
                "Select a service belonging to FLO Salon."
            )

        return cleaned_data

class PromotionForm(forms.ModelForm):

    class Meta:
        model = Promotion
        fields = [
            "title",
            "description",
            "image",
            "discount_type",
            "discount_value",
            "starts_at",
            "ends_at",
            "is_active",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. December Beauty Special",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Describe this promotion...",
            }),
            "image": forms.ClearableFileInput(attrs={
                "class": "form-control",
                "accept": "image/*",
            }),
            "discount_type": forms.Select(attrs={
                "class": "form-control",
            }),
            "discount_value": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
            }),
            "starts_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={
                    "class": "form-control",
                    "type": "datetime-local",
                },
            ),
            "ends_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={
                    "class": "form-control",
                    "type": "datetime-local",
                },
            ),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

    def __init__(self, *args, salon=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.salon = salon

        self.fields["starts_at"].input_formats = [
            "%Y-%m-%dT%H:%M",
        ]
        self.fields["ends_at"].input_formats = [
            "%Y-%m-%dT%H:%M",
        ]

    def clean_title(self):
        title = self.cleaned_data["title"].strip()

        if len(title) < 2:
            raise forms.ValidationError(
                "Promotion title must contain at least 2 characters."
            )

        return title

    def clean(self):
        cleaned_data = super().clean()

        discount_type = cleaned_data.get("discount_type")
        discount_value = cleaned_data.get("discount_value")
        starts_at = cleaned_data.get("starts_at")
        ends_at = cleaned_data.get("ends_at")

        if discount_value is not None:
            if discount_value < 0:
                self.add_error(
                    "discount_value",
                    "Discount cannot be negative."
                )

            if (
                discount_type == Promotion.DiscountType.PERCENT
                and discount_value > 100
            ):
                self.add_error(
                    "discount_value",
                    "Percentage discount cannot exceed 100%."
                )

        if starts_at and ends_at and ends_at < starts_at:
            self.add_error(
                "ends_at",
                "Promotion end date must be after its start date."
            )

        return cleaned_data
# ============================================================
# FLO SALON CUSTOMER DIRECTORY FORM
# ============================================================

class SalonCustomerForm(forms.ModelForm):

    class Meta:
        model = SalonCustomer

        fields = [
            "full_name",
            "phone",
            "email",
            "preferred_services",
            "preferred_hairstyles",
            "notes",
        ]

        widgets = {
            "full_name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter customer's full name",
            }),
            "phone": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. 0712345678",
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control",
                "placeholder": "Optional email address",
            }),
            "preferred_services": forms.SelectMultiple(attrs={
                "class": "form-control",
            }),
            "preferred_hairstyles": forms.SelectMultiple(attrs={
                "class": "form-control",
            }),
            "notes": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Private notes for FLO Salon administrators",
            }),
        }

    def __init__(self, *args, salon=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.salon = salon

        self.fields["preferred_services"].queryset = (
            SalonService.objects.filter(
                salon=salon,
                is_active=True,
            ).order_by("name")
            if salon else SalonService.objects.none()
        )

        self.fields["preferred_hairstyles"].queryset = (
            Hairstyle.objects.filter(
                salon=salon,
                is_active=True,
            ).order_by("name")
            if salon else Hairstyle.objects.none()
        )

    def clean_full_name(self):
        name = self.cleaned_data["full_name"].strip()

        if len(name) < 2:
            raise forms.ValidationError(
                "Customer name must contain at least 2 characters."
            )

        return name

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        normalized = normalize_phone(phone)

        if not normalized:
            raise forms.ValidationError(
                "Enter a valid customer phone number."
            )

        existing = SalonCustomer.objects.filter(
            salon=self.salon,
            phone=normalized,
        )

        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise forms.ValidationError(
                "A customer with this phone number already exists."
            )

        return normalized
    
# ============================================================
# FLO SALON CUSTOMER VISIT FORM
# ============================================================

class SalonVisitForm(forms.ModelForm):

    class Meta:
        model = SalonVisit

        fields = [
            "customer",
            "visit_date",
            "services",
            "hairstyles",
            "amount_charged",
            "notes",
        ]

        widgets = {
            "customer": forms.Select(attrs={
                "class": "form-control",
            }),
            "visit_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "services": forms.SelectMultiple(attrs={
                "class": "form-control",
            }),
            "hairstyles": forms.SelectMultiple(attrs={
                "class": "form-control",
            }),
            "amount_charged": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "step": "0.01",
                "placeholder": "Enter amount charged",
            }),
            "notes": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Private notes about this visit",
            }),
        }

    def __init__(self, *args, salon=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.salon = salon

        self.fields["customer"].queryset = (
            SalonCustomer.objects.filter(
                salon=salon,
            ).order_by("full_name")
            if salon else SalonCustomer.objects.none()
        )

        self.fields["services"].queryset = (
            SalonService.objects.filter(
                salon=salon,
                is_active=True,
            ).order_by("name")
            if salon else SalonService.objects.none()
        )

        self.fields["hairstyles"].queryset = (
            Hairstyle.objects.filter(
                salon=salon,
                is_active=True,
            ).order_by("name")
            if salon else Hairstyle.objects.none()
        )

    def clean_amount_charged(self):
        amount = self.cleaned_data["amount_charged"]

        if amount < 0:
            raise forms.ValidationError(
                "Amount charged cannot be negative."
            )

        return amount

    def clean_customer(self):
        customer = self.cleaned_data["customer"]

        if self.salon and customer.salon_id != self.salon.id:
            raise forms.ValidationError(
                "Select a customer belonging to FLO Salon."
            )

        return customer

    def save(self, commit=True):
        visit = super().save(commit=False)

        if not self.salon:
            raise forms.ValidationError(
                "A salon must be selected before recording a visit."
            )

        visit.salon = self.salon

        if not visit.pk:
            visit.amount_paid = 0
            visit.payment_status = SalonVisit.PaymentStatus.UNPAID
            visit.payment_verified = False

        if commit:
            visit.save()
            self.save_m2m()

        return visit

class CustomerReviewForm(forms.ModelForm):
    class Meta:
        model = CustomerReview
        fields = [
            "customer_name",
            "email",
            "rating",
            "comment",
        ]

        widgets = {
            "customer_name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Enter your name",
                "maxlength": "150",
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control",
                "placeholder": "Your email address (optional)",
            }),
            "rating": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "1",
                "max": "5",
                "step": "1",
            }),
            "comment": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
                "maxlength": "2000",
                "placeholder": "Tell us about your FLO Salon experience...",
            }),
        }

    def clean_rating(self):
        rating = self.cleaned_data["rating"]

        if rating < 1 or rating > 5:
            raise forms.ValidationError(
                "Please select a rating between 1 and 5 stars."
            )

        return rating
