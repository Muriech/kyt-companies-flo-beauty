
import os
from urllib.parse import urlparse

from django.conf import settings


def _host(value):
    return (value or "").strip().lower().rstrip(".")


def _email(value):
    return (value or "").strip().lower()


def workspace_for_request(request):
    """
    Identify the workspace being accessed.

    KyT staff, Salon staff and their shared authentication
    endpoints use the staff workspace.
    Customer pages remain in the customer workspace.
    """
    host = _host(request.get_host().split(":")[0])
    path = request.path or "/"

    # Shared staff workspace, including FLO Salon.
    if (
        path.startswith("/staff/")
        or path.startswith("/dashboard/")
        or path.startswith("/salon/")
    ):
        return "staff"

    customer_host = _host(urlparse(settings.SITE_URL).hostname)

    if customer_host and host == customer_host:
        return "customer"

    staff_hosts = {
        _host(os.environ.get("FLO_ADMIN_HOST")),
        _host(os.environ.get("FLO_STAFF1_HOST")),
        _host(os.environ.get("FLO_STAFF2_HOST")),
    }
    staff_hosts.discard("")

    if host in staff_hosts:
        return "staff"

    return None


def user_allowed_in_workspace(user, workspace):
    """
    Check whether an authenticated user may enter a workspace.
    """
    if not user or not user.is_authenticated or not user.is_active:
        return False

    if workspace == "customer":
        return not user.is_staff_member

    if workspace == "staff":
        if not user.is_staff_member:
            return False

        if user.is_super_admin:
            admin_email = _email(os.environ.get("FLO_ADMIN_EMAIL"))
            return bool(admin_email) and _email(user.email) == admin_email

        return True

    return False


def has_kyt_workspace_access(user):
    """
    Determine whether a staff account has a KyT COMPANIES role
    or direct KyT permissions.

    Super Admin accounts retain their existing privileged access.
    """
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or not user.is_staff_member
    ):
        return False

    if user.is_super_admin:
        admin_email = _email(os.environ.get("FLO_ADMIN_EMAIL"))
        return bool(admin_email) and _email(user.email) == admin_email

    return user.roles.exists() or user.extra_permissions.exists()


def is_salon_only_staff(user):
    """
    True when a staff member has an active Salon membership
    but no KyT workspace role or direct permissions.
    """
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or not user.is_staff_member
    ):
        return False

    from apps.salon.access import get_salon_membership

    membership = get_salon_membership(user)

    return bool(membership) and not has_kyt_workspace_access(user)


def staff_destination_for_user(user):
    """
    Select the correct destination after staff authentication.

    KyT staff and users with both types of access go to KyT.
    Salon-only staff go to the FLO Salon dashboard.
    """
    if has_kyt_workspace_access(user):
        return "dashboard:home"

    from apps.salon.access import get_salon_membership

    if get_salon_membership(user):
        return "salon:dashboard"

    # Preserve the existing default for other staff accounts.
    return "dashboard:home"


def staff_password_destination(user):
    """
    Choose the correct temporary-password page for the user.
    """
    if is_salon_only_staff(user):
        return "salon:change_password"

    return "dashboard:change_password"

def active_staff_workspace(request):
    """
    Return the workspace authenticated in the current staff session.
    """
    return request.session.get("active_staff_workspace")


def staff_session_matches_workspace(request, expected_workspace):
    """
    Ensure a staff session is restricted to its selected workspace.
    """
    return (
        expected_workspace in ("kyt", "salon")
        and active_staff_workspace(request) == expected_workspace
    )
