from django.db import transaction

from .models import SalonPermission, SalonRole, SalonProfile


SALON_PERMISSIONS = [
    ("salon.dashboard.view", "View salon dashboard", "Dashboard"),
    ("salon.profile.manage", "Manage salon profile", "Salon Settings"),
    ("salon.services.view", "View salon services", "Services"),
    ("salon.services.manage", "Create and manage salon services", "Services"),
    ("salon.hairstyles.view", "View hairstyles", "Hairstyles"),
    ("salon.hairstyles.manage", "Upload and manage hairstyles", "Hairstyles"),
    ("salon.gallery.manage", "Manage gallery images", "Gallery"),
    ("salon.promotions.view", "View salon promotions", "Marketing"),
    ("salon.promotions.manage", "Create and manage promotions", "Marketing"),
    ("salon.reviews.manage", "Moderate customer reviews", "Customer Reviews"),
    ("salon.staff.view", "View salon staff memberships", "Salon Staff"),
    ("salon.staff.manage", "Manage salon staff memberships", "Salon Staff"),
    ("salon.analytics.view", "View salon engagement analytics", "Analytics"),
]


SALON_PERMISSION_CODES = {item[0] for item in SALON_PERMISSIONS}


DEFAULT_SALON_ROLES = {
    "Salon Manager": (
        "Manages all FLO Salon operations and salon staff access.",
        SALON_PERMISSION_CODES,
    ),
    "Content Manager": (
        "Manages salon services, hairstyle content and promotions.",
        {
            "salon.dashboard.view",
            "salon.services.view",
            "salon.services.manage",
            "salon.hairstyles.view",
            "salon.hairstyles.manage",
            "salon.promotions.view",
            "salon.promotions.manage",
            "salon.analytics.view",
        },
    ),
    "Gallery Manager": (
        "Manages salon hairstyle photographs and gallery content.",
        {
            "salon.dashboard.view",
            "salon.hairstyles.view",
            "salon.gallery.manage",
        },
    ),
    "Stylist": (
        "Uploads and maintains hairstyle examples.",
        {
            "salon.dashboard.view",
            "salon.services.view",
            "salon.hairstyles.view",
            "salon.hairstyles.manage",
        },
    ),
    "Receptionist": (
        "Views salon services, promotions and customer reviews.",
        {
            "salon.dashboard.view",
            "salon.services.view",
            "salon.hairstyles.view",
            "salon.promotions.view",
        },
    ),
    "Marketing Assistant": (
        "Supports salon marketing, promotions and engagement reporting.",
        {
            "salon.dashboard.view",
            "salon.services.view",
            "salon.hairstyles.view",
            "salon.gallery.manage",
            "salon.promotions.view",
            "salon.promotions.manage",
            "salon.analytics.view",
        },
    ),
}


@transaction.atomic
def sync_salon_permissions_and_roles(sender=None, **kwargs):
    for code, label, group in SALON_PERMISSIONS:
        SalonPermission.objects.update_or_create(
            code=code,
            defaults={
                "label": label,
                "group": group,
            },
        )

    permission_map = {
        permission.code: permission
        for permission in SalonPermission.objects.filter(
            code__in=SALON_PERMISSION_CODES
        )
    }

    salons = SalonProfile.objects.filter(is_active=True)

    for salon in salons:
        for role_name, (description, permission_codes) in DEFAULT_SALON_ROLES.items():
            role, created = SalonRole.objects.get_or_create(
                salon=salon,
                name=role_name,
                defaults={
                    "description": description,
                    "is_system": True,
                },
            )

            # Only seed permissions when the role is first created.
            # Later Super Admin customizations are preserved.
            if created:
                role.permissions.set(
                    [
                        permission_map[code]
                        for code in permission_codes
                        if code in permission_map
                    ]
                )
