from django.conf import settings
from django.db import models
from django.db.models import Q


class Address(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="addresses")
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15, blank=True)
    county = models.CharField(max_length=60)
    town = models.CharField(max_length=100)
    estate = models.CharField(max_length=100, blank=True)
    street = models.CharField("Street / building / house details", max_length=250)
    instructions = models.CharField("Delivery instructions", max_length=250, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "id"]
        constraints = [models.UniqueConstraint(fields=["user"], condition=Q(is_default=True), name="one_default_address")]

    def save(self, *a, **kw):
        if self.is_default:
            Address.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(is_default=False)
        elif not Address.objects.filter(user=self.user).exclude(pk=self.pk).exists():
            self.is_default = True
        super().save(*a, **kw)

    def __str__(self):
        return f"{self.street}, {self.town}"
