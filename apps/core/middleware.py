
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect

from apps.accounts.workspaces import (
    user_allowed_in_workspace,
    workspace_for_request,
)

NO_TOUCH_PATHS = ("/dashboard/session/status/",)

# Customer-only pages must never be accessed by staff accounts.
STAFF_BLOCKED_CUSTOMER_PATHS = (
    "/account/",
    "/cart/",
    "/checkout/",
    "/payments/pay/",
    "/payments/status/",
    "/track/",
)


class StaffSessionMiddleware:
    """Enforce workspace assignments and staff session timeouts."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)

        if user is not None and user.is_authenticated:
            workspace = workspace_for_request(request)
            path = request.path or "/"

            # Keep staff out of private customer features without
            # destroying their authenticated staff session.
            if (
                getattr(user, "is_staff_member", False)
                and path.startswith(STAFF_BLOCKED_CUSTOMER_PATHS)
            ):
                return HttpResponseForbidden(
                    "This customer feature is not available to staff accounts."
                )

            # Enforce recognized workspace assignments.
            # Do not log a user out just because a public URL belongs
            # to a different workspace.
            if workspace == "staff" and not user_allowed_in_workspace(
                user, "staff"
            ):
                return HttpResponseForbidden(
                    "Access denied. This account is not assigned to this workspace."
                )

            if workspace == "customer" and not getattr(
                user, "is_staff_member", False
            ) and not user_allowed_in_workspace(user, "customer"):
                return HttpResponseForbidden(
                    "Access denied. This account is not assigned to this workspace."
                )

            # Preserve existing staff session timeouts.
            if getattr(user, "is_staff_member", False):
                now = time.time()
                started = request.session.get("staff_login_at")
                last = request.session.get("staff_last_activity", started)
                reason = None

                if started is None:
                    reason = "Please sign in again."
                elif now - started > settings.STAFF_SESSION_MAX_SECONDS:
                    reason = "Your 60-minute session has ended. Please sign in again."
                elif now - last > settings.STAFF_IDLE_TIMEOUT_SECONDS:
                    reason = "You were signed out after 29 minutes of inactivity."

                if reason:
                    logout(request)
                    if (
                        request.path in NO_TOUCH_PATHS
                        or request.headers.get("x-requested-with") == "XMLHttpRequest"
                    ):
                        return JsonResponse({"expired": True}, status=401)

                    messages.warning(request, reason)
                    return redirect("accounts:staff_login")

                if request.path not in NO_TOUCH_PATHS:
                    request.session["staff_last_activity"] = now

        return self.get_response(request)
