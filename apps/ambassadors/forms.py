from django import forms

from apps.accounts.forms import BootstrapMixin

from .models import Ambassador


class ApplyForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Ambassador
        fields = ["display_name", "bio", "social_link"]
        labels = {"display_name": "Your public name (or salon name)", "bio": "Tell us about yourself and your followers/clients", "social_link": "Instagram / TikTok / Facebook link"}
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._style()
