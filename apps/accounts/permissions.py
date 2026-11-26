
"""
Permission registry. The list below only declares what exists; who has what is stored in the
database (Role <-> Permission, User <-> Permission) and is edited by the Super Admin in the dashboard.
`super_only` permissions can never be delegated to anyone but the Super Admin.
"""
from django.db import transaction


# (codename, label, group, super_only)
PERMISSIONS = [
    ("users.view", "View staff accounts", "Staff & Users", False),
    ("users.create", "Create staff accounts", "Staff & Users", False),
    ("users.assign_roles", "Assign existing roles to staff", "Staff & Users", False),
    ("users.edit", "Edit staff accounts", "Staff & Users", False),
    ("users.suspend", "Suspend / activate staff accounts", "Staff & Users", False),
    ("users.reset_password", "Reset staff passwords", "Staff & Users", False),
    ("roles.manage", "Create roles and assign permissions", "Staff & Users", True),

    ("customers.view", "View customers", "Customers", False),
    ("customers.create", "Create customer accounts", "Customers", False),
    ("customers.edit", "Edit customer accounts", "Customers", False),
    ("customers.reset_password", "Reset customer passwords", "Customers", False),

    ("products.view", "View products", "Products", False),
    ("products.create", "Create products", "Products", False),
    ("products.edit", "Edit products", "Products", False),
    ("products.edit_prices", "Edit product prices", "Products", False),
    ("products.delete", "Delete products", "Products", False),
    ("categories.manage", "Manage categories and brands", "Products", False),

    ("inventory.view", "View stock levels and history", "Inventory", False),
    ("inventory.adjust", "Receive / adjust stock", "Inventory", False),

    ("orders.view", "View orders", "Orders", False),
    ("orders.update", "Add notes and cancel orders", "Orders", False),
    ("orders.assign", "Assign orders to staff", "Orders", False),
    ("orders.confirm_payment", "Review payment and confirm orders", "Orders", False),
    ("orders.pick", "Pick orders", "Fulfilment", False),
    ("orders.verify", "Verify picking and final packing", "Fulfilment", False),
    ("orders.pack", "Pack orders", "Fulfilment", False),
    ("orders.dispatch", "Dispatch and track deliveries", "Fulfilment", False),
    ("orders.deliver", "Mark orders delivered / completed", "Fulfilment", False),

    ("orders.refund", "Issue refunds", "Finance", False),
    ("payments.view", "View payments and ledger", "Finance", False),

    ("reports.sales", "View sales reports", "Reports", False),
    ("reports.inventory", "View inventory reports", "Reports", False),
    ("reports.financial", "View financial reports", "Reports", False),

    ("promotions.manage", "Manage coupons and promotions", "Marketing", False),
    ("reviews.moderate", "Moderate customer reviews", "Marketing", False),
    ("content.manage", "Edit website pages, banners and blog", "Website", False),

    ("ambassadors.manage", "Approve and manage brand ambassadors", "Marketing", False),
    ("ambassadors.payout", "Record ambassador payouts", "Finance", False),

    ("delivery.configure", "Configure delivery rates", "Settings", False),
    ("delivery.view_assigned", "View assigned deliveries", "Rider", False),
    ("delivery.update_progress", "Update assigned delivery progress", "Rider", False),
    ("delivery.update_location", "Submit rider GPS location", "Rider", False),

    ("settings.manage", "Change business settings", "Settings", True),
    ("audit.view", "View audit log", "Settings", True),
    ("ai.admin", "Use the admin AI assistant", "Settings", False),
]


PERMISSION_CODES = {p[0] for p in PERMISSIONS}
SUPER_ONLY = {p[0] for p in PERMISSIONS if p[3]}


DEFAULT_ROLES = {
    "Admin": (
        "Has only the functions the Super Admin ticks for them.",
        []
    ),

    "Sales Staff": (
        "Handles customers, orders and payments review.",
        [
            "products.view",
            "inventory.view",
            "orders.view",
            "orders.update",
            "orders.assign",
            "orders.confirm_payment",
            "customers.view",
            "customers.create",
            "customers.edit",
            "payments.view",
            "reports.sales",
            "reviews.moderate",
        ]
    ),

    "Stock Manager": (
        "Manages products and stock.",
        [
            "products.view",
            "products.create",
            "products.edit",
            "categories.manage",
            "inventory.view",
            "inventory.adjust",
            "reports.inventory",
        ]
    ),

    "Packing Staff": (
        "Picks and packs assigned orders.",
        [
            "orders.view",
            "orders.pick",
            "orders.pack",
            "orders.verify",
            "products.view",
        ]
    ),

    "Dispatch Staff": (
        "Dispatches and delivers orders.",
        [
            "orders.view",
            "orders.dispatch",
            "orders.deliver",
        ]
    ),

    "Rider": (
        "Views assigned deliveries, updates delivery progress and shares location.",
        [
            "delivery.view_assigned",
            "delivery.update_progress",
            "delivery.update_location",
        ]
    ),
}


@transaction.atomic
def sync_permissions_and_roles(sender=None, **kwargs):
    from .models import Permission, Role

    # Register or update all declared permissions.
    for code, label, group, _ in PERMISSIONS:
        Permission.objects.update_or_create(
            codename=code,
            defaults={
                "label": label,
                "group": group,
            }
        )

    # Remove permissions that are no longer declared.
    Permission.objects.exclude(
        codename__in=PERMISSION_CODES
    ).delete()

    # Create default roles when they do not already exist.
    for name, (desc, codes) in DEFAULT_ROLES.items():
        role, created = Role.objects.get_or_create(
            name=name,
            defaults={
                "description": desc,
                "is_system": True,
            }
        )

        # Only populate permissions when creating a new default role.
        if created and codes:
            role.permissions.set(
                Permission.objects.filter(codename__in=codes)
            )
