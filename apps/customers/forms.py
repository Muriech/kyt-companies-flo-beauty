from django import forms
from django.contrib.auth import get_user_model

from apps.accounts.forms import BootstrapMixin
from apps.core.utils import normalize_phone
from apps.orders.delivery import COUNTIES

from .models import Address

User = get_user_model()


class ProfileForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "phone", "email"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()
        self.fields["phone"].required = True

    def clean_phone(self):
        p = normalize_phone(self.cleaned_data["phone"])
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


class AddressForm(BootstrapMixin, forms.ModelForm):
    county = forms.ChoiceField(choices=[("", "Select county")] + [(c, c) for c in COUNTIES])

    class Meta:
        model = Address
        fields = ["full_name", "phone", "county", "town", "estate", "street", "instructions", "is_default"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()

    def clean_phone(self):
        raw = self.cleaned_data.get("phone", "")
        if not raw:
            return ""
        p = normalize_phone(raw)
        if not p:
            raise forms.ValidationError("Enter a valid Kenyan phone number.")
        return p
