from django.db.models.signals import post_migrate
from django.dispatch import receiver

from .models import SalonProfile
from .permissions import sync_salon_permissions_and_roles


@receiver(
    post_migrate,
    dispatch_uid="salon.initialize_permissions_and_roles",
)
def initialize_salon(sender, **kwargs):
    if sender.label != "salon":
        return

    SalonProfile.objects.get_or_create(
        slug="flo-salon",
        defaults={
            "name": "FLO Salon",
            "tagline": "Beauty, Style and Confidence",
            "address": "City View Building, Second Floor, Ngara",
            "city": "Nairobi",
            "country": "Kenya",
            "phone": "+254 722 691 787",
            "whatsapp_number": "254722691787",
            "is_active": True,
        },
    )

    sync_salon_permissions_and_roles()
