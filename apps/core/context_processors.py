
import os
from urllib.parse import urlparse

from django.conf import settings

from .models import BusinessSettings


def site(request):
    ctx = {"site": BusinessSettings.load()}
    ctx["flo_salon_url"] = settings.FLO_SALON_PUBLIC_URL

    staff_host = os.environ.get("FLO_STAFF1_HOST", "").strip().lower()
    site_url = os.environ.get("SITE_URL", settings.SITE_URL)
    site_root = site_url.rstrip("/")
    ctx["staff_router_url"] = f"{site_root}/staff/workspace/"
    parsed_site = urlparse(site_url)

    if staff_host:
        scheme = parsed_site.scheme or "http"
        port = parsed_site.port
        port_part = f":{port}" if port else ""
        ctx["staff_login_url"] = (
            f"{scheme}://{staff_host}{port_part}/staff/login/"
        )
    else:
        ctx["staff_login_url"] = "/staff/login/"

    user = getattr(request, "user", None)

    # Defaults for dashboard navigation.
    ctx["is_rider_workspace"] = False

    if user is not None and user.is_authenticated:
        ctx["unread_notifications"] = user.notifications.filter(
            is_read=False
        ).count()

        if not getattr(user, "is_staff_member", False):
            ctx["wished_ids"] = set(
                user.wishlist.values_list("product_id", flat=True)
            )

        if getattr(user, "is_staff_member", False):
            ctx["user_perms"] = user.permission_codes()

            # Riders see their own delivery workspace, not the Admin sidebar.
            ctx["is_rider_workspace"] = (
                not user.is_super_admin
                and user.roles.filter(name="Rider").exists()
                and user.has_perm_code("delivery.view_assigned")
            )

    cart = request.session.get("cart", {})
    ctx["cart_count"] = (
        sum(cart.values()) if isinstance(cart, dict) else 0
    )

    return ctx
