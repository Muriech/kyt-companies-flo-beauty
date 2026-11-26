
from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse

from apps.accounts.workspaces import (
    workspace_for_request,
    user_allowed_in_workspace,
    is_salon_only_staff,
    staff_session_matches_workspace,
);


def staff_required(perm=None, any_of=None):
    """
    Protect KyT COMPANIES staff dashboard views.

    Access requirements:
    - User must be authenticated.
    - User must be active.
    - User must be a staff member.
    - User must belong to the shared staff workspace.
    - FLO Salon-only staff cannot access KyT dashboard pages.
    - Required KyT permissions must be satisfied.
    """

    def deco(view):

        @wraps(view)
        def wrapper(request, *args, **kwargs):

            user = request.user

            # Require an authenticated and active staff account.
            if (
                not user.is_authenticated
                or not user.is_staff_member
                or not user.is_active
            ):
                return redirect("accounts:staff_login")

            # Validate the current workspace.
            workspace = workspace_for_request(request)

            if (
                workspace != "staff"
                or not user_allowed_in_workspace(user, workspace)
            ):
                return HttpResponseForbidden(
                    "Access denied. This account is not allowed "
                    "in the staff workspace."
                )
            if not staff_session_matches_workspace(request, "kyt"):
                return HttpResponseForbidden(
                    "Access denied. Please sign in using your "
                    "KyT COMPANIES password."
                )

            # Salon-only staff must use the FLO Salon dashboard.
            if is_salon_only_staff(user):
                return HttpResponseForbidden(
                    "Access denied. This account is assigned "
                    "to the FLO Salon workspace."
                )

            # Force staff to change temporary passwords.
            password_change_url = reverse(
                "dashboard:change_password"
            )

            if (
                user.must_change_password
                and request.path != password_change_url
            ):
                messages.warning(
                    request,
                    "Please change your temporary password before continuing.",
                )

                return redirect("dashboard:change_password")

            # Check a single required KyT permission.
            if perm and not user.has_perm_code(perm):
                raise PermissionDenied

            # Check whether the user has at least one required permission.
            if any_of and not any(
                user.has_perm_code(code)
                for code in any_of
            ):
                raise PermissionDenied

            return view(request, *args, **kwargs)

        return wrapper

    return deco
