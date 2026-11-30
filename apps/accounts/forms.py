from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import PasswordResetForm

from apps.core.utils import normalize_phone

User = get_user_model()


class BootstrapMixin:
    def _style(self):
        for f in self.fields.values():
            w = f.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs["class"] = "form-check-input"
            elif isinstance(w, forms.Select):
                w.attrs["class"] = "form-select"
            else:
                w.attrs["class"] = "form-control"


class RegisterForm(BootstrapMixin, forms.Form):
    full_name = forms.CharField(max_length=150, label="Full name")
    phone = forms.CharField(max_length=20, label="Phone number", help_text="e.g. 0712 345 678 or +254712345678")
    email = forms.EmailField(label="Email address")
    password = forms.CharField(widget=forms.PasswordInput, label="Password", min_length=12, help_text="At least 12 characters.")
    confirm_password = forms.CharField(widget=forms.PasswordInput, label="Confirm password")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Please enter your full name.")
        return name

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try logging in.")
        return email

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data["phone"])
        if not phone:
            raise forms.ValidationError("Enter a valid Kenyan phone number, e.g. 0712345678 or +254712345678.")
        if User.objects.filter(phone=phone).exists():
            raise forms.ValidationError("An account with this phone number already exists. Try logging in.")
        return phone

    def clean(self):
        data = super().clean()
        pw, cpw = data.get("password"), data.get("confirm_password")
        if pw and cpw and pw != cpw:
            self.add_error("confirm_password", "Passwords do not match.")
        elif pw:
            try:
                candidate_user = User(
                    full_name=data.get("full_name", ""),
                    email=data.get("email", ""),
                    phone=data.get("phone", ""),
                )
                password_validation.validate_password(pw, user=candidate_user)
            except forms.ValidationError as e:
                self.add_error("password", e)
        return data


class StaffIdentityForm(BootstrapMixin, forms.Form):
    identifier = forms.CharField(
        max_length=254,
        label="Email address or phone number",
        widget=forms.TextInput(attrs={
            "placeholder": "Enter your registered email or phone number",
            "autocomplete": "username",
        }),
    )

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()

    def clean_identifier(self):
        return self.cleaned_data["identifier"].strip()


class LoginForm(BootstrapMixin, forms.Form):
    identifier = forms.CharField(label="Email or phone number")
    password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()


class OTPForm(BootstrapMixin, forms.Form):
    code = forms.CharField(max_length=6, min_length=6, label="6-digit code",
                           widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}))

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()


class CustomerPasswordResetForm(BootstrapMixin, PasswordResetForm):
    """Only customers can use the public reset form; staff passwords are reset by the Super Admin."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()

    def get_users(self, email):
        return (u for u in super().get_users(email) if not u.is_staff_member)
