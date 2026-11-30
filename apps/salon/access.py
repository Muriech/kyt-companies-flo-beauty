
from functools import wraps
import os

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse

from apps.accounts.workspaces import staff_session_matches_workspace

from .models import SalonMembership, SalonProfile


# ============================================================
# ACTIVE SALON
# ============================================================

def get_active_salon():
    return (
        SalonProfile.objects
        .filter(is_active=True)
        .order_by("id")
        .first()
    )


# ============================================================
# SALON MEMBERSHIP
# ============================================================

def get_salon_membership(user, salon=None):
    if not user or not user.is_authenticated:
        return None

    salon = salon or get_active_salon()

    if salon is None:
        return None

    return (
        SalonMembership.objects
        .select_related("salon", "role")
        .prefetch_related("role__permissions")
        .filter(
            user=user,
            salon=salon,
            is_active=True
        )
        .first()
    )


# ============================================================
# KYT COMPANIES SUPER ADMIN
# ============================================================

def is_authorized_super_admin(user):
    """
    Checks the authorized KyT COMPANIES Super Admin.

    This account has platform-wide access, including FLO Salon.
    """

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or not user.is_staff_member
        or not user.is_super_admin
    ):
        return False

    configured_email = (
        os.environ.get("FLO_ADMIN_EMAIL", "").strip().lower()
    )

    if not configured_email:
        return False

    return user.email.strip().lower() == configured_email


# ============================================================
# FLO SALON SUPER ADMIN
# ============================================================

def is_salon_super_admin(user, salon=None):
    """
    Checks independent FLO Salon Super Admin authority.

    This does NOT grant access to KyT COMPANIES operations.
    """

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or not user.is_staff_member
    ):
        return False

    membership = get_salon_membership(user, salon)

    return bool(
        membership
        and membership.is_active
        and membership.is_salon_super_admin
    )


# ============================================================
# SALON PERMISSION CHECK
# ============================================================

def has_salon_permission(user, code, salon=None):
    """
    Access hierarchy:
    1. Authorized KyT Super Admin
    2. FLO Salon Super Admin
    3. Ordinary Salon staff with assigned role permission
    """

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or not user.is_staff_member
    ):
        return False

    if is_authorized_super_admin(user):
        return True

    membership = get_salon_membership(user, salon)

    if not membership:
        return False

    if membership.is_salon_super_admin:
        return True

    if not membership.role_id:
        return False

    return membership.role.permissions.filter(
        code=code
    ).exists()


# ============================================================
# SALON WORKSPACE SESSION CHECK
# ============================================================

def _require_salon_workspace(request):
    """
    Salon pages must only be accessed through a Salon session.
    """

    if not staff_session_matches_workspace(request, "salon"):
        return HttpResponseForbidden(
            "Access denied. Please sign in using the "
            "FLO Salon workspace."
        )

    return None


# ============================================================
# SALON STAFF ACCESS DECORATOR
# ============================================================

def salon_required(perm=None, any_of=None):
    """
    Protects FLO Salon dashboard and operational pages.

    Ordinary staff need an active membership and assigned role.
    FLO Salon Super Admin has full Salon access.
    KyT Super Admin can access Salon using a Salon session.
    """

    def decorator(view):

        @wraps(view)
        def wrapper(request, *args, **kwargs):

            user = request.user

            if (
                not user.is_authenticated
                or not user.is_active
                or not user.is_staff_member
            ):
                return redirect("accounts:staff_login")

            workspace_error = _require_salon_workspace(request)

            if workspace_error:
                return workspace_error

            salon = get_active_salon()

            if salon is None:
                return HttpResponseForbidden(
                    "FLO Salon has not been configured yet."
                )

            membership = get_salon_membership(user, salon)

            authorized_super_admin = (
                is_authorized_super_admin(user)
            )

            salon_admin = bool(
                membership
                and membership.is_salon_super_admin
            )

            if not membership and not authorized_super_admin:
                return HttpResponseForbidden(
                    "This account does not have an active "
                    "FLO Salon membership."
                )

            if (
                membership
                and not membership.role_id
                and not salon_admin
                and not authorized_super_admin
            ):
                return HttpResponseForbidden(
                    "Your FLO Salon role has not been assigned. "
                    "Contact the Super Admin."
                )

            request.salon = salon
            request.salon_membership = membership

            salon_password_url = reverse(
                "salon:change_password"
            )

            if (
                user.must_change_password
                and request.path != salon_password_url
            ):
                messages.warning(
                    request,
                    "Please change your temporary password "
                    "before continuing."
                )
                return redirect("salon:change_password")

            if perm and not has_salon_permission(
                user, perm, salon
            ):
                raise PermissionDenied

            if any_of and not any(
                has_salon_permission(user, code, salon)
                for code in any_of
            ):
                raise PermissionDenied

            return view(request, *args, **kwargs)

        return wrapper

    return decorator


# ============================================================
# FLO SALON STAFF ADMINISTRATION
# ============================================================

def salon_super_admin_required(view):
    """
    Protects FLO Salon staff administration.

    Allowed:
    - Authorized KyT COMPANIES Super Admin
    - FLO Salon Super Admin

    Only KyT Super Admin may appoint or remove Salon
    Super Admin authority through kyt_super_admin_required.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):

        user = request.user

        if (
            not user.is_authenticated
            or not user.is_active
            or not user.is_staff_member
        ):
            return redirect("accounts:staff_login")

        workspace_error = _require_salon_workspace(request)

        if workspace_error:
            return workspace_error

        salon = get_active_salon()

        if salon is None:
            return HttpResponseForbidden(
                "FLO Salon has not been configured yet."
            )

        authorized_super_admin = (
            is_authorized_super_admin(user)
        )

        salon_admin = is_salon_super_admin(user, salon)

        if not authorized_super_admin and not salon_admin:
            return HttpResponseForbidden(
                "Access denied. FLO Salon staff administration "
                "is restricted to authorized Salon administrators."
            )

        membership = get_salon_membership(user, salon)

        request.salon = salon
        request.salon_membership = membership

        salon_password_url = reverse(
            "salon:change_password"
        )

        if (
            user.must_change_password
            and request.path != salon_password_url
        ):
            messages.warning(
                request,
                "Please change your temporary password "
                "before continuing."
            )
            return redirect("salon:change_password")

        return view(request, *args, **kwargs)

    return wrapper


# ============================================================
# KYT COMPANIES SUPER ADMIN ONLY
# ============================================================

def kyt_super_admin_required(view):
    """
    Restrict sensitive Salon administration actions
    to the authorized KyT COMPANIES Super Admin.

    FLO Salon Super Admin cannot appoint or remove
    another Salon Super Admin.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):

        user = request.user

        if (
            not user.is_authenticated
            or not user.is_active
            or not user.is_staff_member
        ):
            return redirect("accounts:staff_login")

        workspace_error = _require_salon_workspace(request)

        if workspace_error:
            return workspace_error

        if not is_authorized_super_admin(user):
            return HttpResponseForbidden(
                "Access denied. Only the authorized "
                "KyT COMPANIES Super Admin can perform "
                "this action."
            )

        salon = get_active_salon()

        if salon is None:
            return HttpResponseForbidden(
                "FLO Salon has not been configured yet."
            )

        request.salon = salon
        request.salon_membership = get_salon_membership(
            user, salon
        )

        salon_password_url = reverse(
            "salon:change_password"
        )

        if (
            user.must_change_password
            and request.path != salon_password_url
        ):
            messages.warning(
                request,
                "Please change your temporary password "
                "before continuing."
            )
            return redirect("salon:change_password")

        return view(request, *args, **kwargs)

    return wrapper
