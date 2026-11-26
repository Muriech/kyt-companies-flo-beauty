from django import forms

from apps.accounts.forms import BootstrapMixin
from apps.core.models import BusinessSettings
from apps.core.utils import normalize_phone

from .delivery import COUNTIES
from .models import Order


class CheckoutForm(BootstrapMixin, forms.Form):
    name = forms.CharField(max_length=150, label="Full name")
    phone = forms.CharField(max_length=20, label="Phone number")
    email = forms.EmailField(required=False, label="Email (for your receipt)")
    delivery_method = forms.ChoiceField(choices=Order.DELIVERY_METHODS, widget=forms.RadioSelect, initial="delivery", label="How do you want your order?")
    county = forms.ChoiceField(choices=[("", "Select county")] + [(c, c) for c in COUNTIES], required=False)
    town = forms.CharField(max_length=100, required=False, label="Town")
    estate = forms.CharField(max_length=100, required=False, label="Estate / area")
    address = forms.CharField(max_length=250, required=False, label="Street / building / house details")
    lat = forms.DecimalField(required=False, widget=forms.HiddenInput, max_digits=9, decimal_places=6)
    lng = forms.DecimalField(required=False, widget=forms.HiddenInput, max_digits=9, decimal_places=6)
    notes = forms.CharField(max_length=250, required=False, label="Delivery instructions (optional)")
    payment_method = forms.ChoiceField(choices=[(Order.MPESA, "M-Pesa")], widget=forms.RadioSelect, initial="mpesa", label="Payment")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()
        for n in ("delivery_method", "payment_method"):
            self.fields[n].widget.attrs["class"] = "form-check-input"
        if BusinessSettings.load().cod_enabled:
            self.fields["payment_method"].choices = list(Order.PAYMENT_METHODS)

    def clean_phone(self):
        p = normalize_phone(self.cleaned_data["phone"])
        if not p:
            raise forms.ValidationError("Enter a valid Kenyan phone number, e.g. 0712345678.")
        return p

    def clean(self):
        d = super().clean()
        if d.get("delivery_method") == Order.DELIVERY:
            for f, msg in (("county", "Choose your county."), ("town", "Enter your town."), ("address", "Enter your delivery address.")):
                if not d.get(f):
                    self.add_error(f, msg)
        return d
