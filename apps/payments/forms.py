
from django import forms
from decimal import Decimal


class CustomerPaymentSubmissionForm(forms.Form):
    amount = forms.DecimalField(
        min_value=Decimal("1.00"),
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
            "min": "1.00",
            "placeholder": "Amount sent",
        }),
    )

    phone = forms.CharField(
        max_length=15,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "0712345678",
            "inputmode": "tel",
        }),
    )

    reference = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={
            "class": "form-control text-uppercase",
            "placeholder": "e.g. QAB12CDE34",
            "autocomplete": "off",
        }),
    )

    def __init__(self, *args, balance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.balance = balance

    def clean_amount(self):
        amount = self.cleaned_data["amount"]

        if self.balance is not None and amount > self.balance:
            raise forms.ValidationError(
                "The amount cannot exceed the outstanding order balance."
            )

        return amount

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        return phone

    def clean_reference(self):
        reference = self.cleaned_data["reference"].strip().upper()

        if not reference:
            raise forms.ValidationError(
                "Enter your M-Pesa transaction code."
            )

        if not reference.isalnum():
            raise forms.ValidationError(
                "The transaction code must contain only letters and numbers."
            )

        return reference
