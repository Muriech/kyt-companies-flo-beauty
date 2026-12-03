
import os
import time

import requests

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.core.activity import (
    start_activity_session,
    end_activity_session,
)
from apps.core.tasks import send_email_task
from apps.core.utils import (
    audit,
    client_ip,
    hit_limit,
    ratelimit,
    normalize_phone,
)

from apps.salon.access import (
    get_active_salon,
    get_salon_membership,
    is_authorized_super_admin,
)
from apps.salon.models import SalonAdminCredential

from .forms import LoginForm, OTPForm, RegisterForm, StaffIdentityForm
from .models import StaffOTP, StaffOTPRateLimitExceeded
from .workspaces import (
    workspace_for_request,
    user_allowed_in_workspace,
    staff_destination_for_user,
    staff_password_destination,
    has_kyt_workspace_access,
    is_salon_only_staff,
)

User = get_user_model()
BACKEND = "apps.accounts.backends.EmailOrPhoneBackend"


def _safe_next(request, default):
    nxt = request.POST.get("next") or request.GET.get("next")

    if nxt and url_has_allowed_host_and_scheme(
        nxt,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return nxt

    return default


def claim_guest_orders(request, user):
    """
    Attach orders this browser placed as a guest to the account.
    """
    ids = request.session.pop("guest_orders", [])

    if ids:
        from apps.orders.models import Order

        Order.objects.filter(
            pk__in=ids,
            user__isnull=True,
        ).update(user=user)


# ------------------------------------------------------------------
# Customer registration
# ------------------------------------------------------------------

@ratelimit("register", limit=10, window=3600)
def register(request):

    if workspace_for_request(request) != "customer":
        return HttpResponseForbidden(
            "Customer registration is available only on the FLO Beauty customer website."
        )

    if request.user.is_authenticated and not request.user.is_staff_member:
        return redirect("customers:account")

    form = RegisterForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data

        user = User.objects.create_customer(
            d["email"],
            d["password"],
            full_name=d["full_name"],
            phone=d["phone"],
        )

        audit(request, "customer.registered", user, user=user)

        login(request, user, backend=BACKEND)

        claim_guest_orders(request, user)

        from apps.core.services import notify

        notify(
            user,
            "Welcome to FLO Beauty",
            f"Hi {user.first_name}, your account has been created. Happy shopping!",
            link="/account/",
        )

        messages.success(
            request,
            "Your account has been created. Welcome!",
        )

        return redirect(
            _safe_next(request, "customers:account")
        )

    return render(
        request,
        "accounts/register.html",
        {"form": form},
    )


# ------------------------------------------------------------------
# Customer login
# ------------------------------------------------------------------

def _verify_customer_login_turnstile(request):
    token = request.POST.get("cf-turnstile-response", "").strip()

    if not settings.TURNSTILE_SITE_KEY or not settings.TURNSTILE_SECRET_KEY or not token:
        return False

    try:
        response = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={
                "secret": settings.TURNSTILE_SECRET_KEY,
                "response": token,
            },
            timeout=5,
        )
        response.raise_for_status()
        result = response.json()
        return result.get("success") is True
    except (requests.RequestException, ValueError):
        return False


@ratelimit("login", limit=15, window=300)
def customer_login(request):

    if workspace_for_request(request) != "customer":
        return HttpResponseForbidden(
            "Customer login is available only on the FLO Beauty customer website."
        )

    if request.user.is_authenticated and not request.user.is_staff_member:
        return redirect("customers:account")

    form = LoginForm(request.POST or None)

    if (
        request.method == "POST"
        and form.is_valid()
        and not _verify_customer_login_turnstile(request)
    ):
        messages.error(
            request,
            "Please complete the security check and try again.",
        )

    elif request.method == "POST" and form.is_valid():

        ident = form.cleaned_data["identifier"].strip().lower()

        if hit_limit("login-id", ident, 8, 900):

            messages.error(
                request,
                "Too many attempts for this account. Please wait 15 minutes or reset your password.",
            )

        else:

            user = authenticate(
                request,
                username=ident,
                password=form.cleaned_data["password"],
            )

            if user is None:

                audit(
                    request,
                    "customer.login_failed",
                    who=ident,
                    workspace="customer",
                    login_stage="password",
                    outcome="failed",
                )

                messages.error(
                    request,
                    "Wrong email/phone or password.",
                )

            elif user.is_staff_member:

                messages.error(
                    request,
                    "Staff accounts sign in through the staff login page.",
                )

            else:

                login(request, user, backend=BACKEND)

                claim_guest_orders(request, user)
                start_activity_session(request, user, "customer")

                audit(
                    request,
                    "customer.login",
                    user,
                    user=user,
                    workspace="customer",
                    login_stage="password",
                    outcome="accepted",
                )

                return redirect(
                    _safe_next(request, "customers:account")
                )

    return render(
        request,
        "accounts/login.html",
        {
            "form": form,
            "next": request.GET.get("next", ""),
            "turnstile_site_key": settings.TURNSTILE_SITE_KEY,
        },
    )


# ------------------------------------------------------------------
# Customer logout
# ------------------------------------------------------------------

@require_POST
def customer_logout(request):

    if request.user.is_authenticated:
        end_activity_session(request)
        audit(
            request,
            "logout",
            user=request.user,
            workspace="customer",
            event_source="customer_logout",
            outcome="success",
        )

    logout(request)

    messages.info(
        request,
        "You have been logged out.",
    )

    return redirect("catalog:home")


# ------------------------------------------------------------------
# Staff login: password + email OTP
# ------------------------------------------------------------------

def _send_otp(user, resend_count=0):

    otp, code = StaffOTP.issue(
        user,
        resend_count,
    )

    send_email_task.delay(
        user.email,
        "Your FLO Beauty staff login code",
        (
            f"Your login code is {code}. "
            "It expires in 5 minutes. "
            "If you did not try to sign in, tell the Super Admin."
        ),
    )

    return otp


def _find_active_staff_identity(identifier):
    """
    Find an active staff account using its registered email or phone.

    The account must have valid KyT access or an active FLO Salon
    membership. Customer-only and unauthorized accounts are rejected.
    """
    identifier = (identifier or "").strip()

    if not identifier:
        return None

    if "@" in identifier:
        user = User.objects.filter(
            email__iexact=identifier,
            is_active=True,
            is_staff_member=True,
        ).first()
    else:
        normalized_phone = normalize_phone(identifier)

        if not normalized_phone:
            return None

        user = User.objects.filter(
            phone=normalized_phone,
            is_active=True,
            is_staff_member=True,
        ).first()

    if not user or not user_allowed_in_workspace(user, "staff"):
        return None

    if has_kyt_workspace_access(user):
        return user

    salon = get_active_salon()
    membership = (
        get_salon_membership(user, salon)
        if salon else None
    )

    if membership and membership.is_active:
        return user

    return None


def staff_workspace_router(request):
    """
    Send staff members to identity verification before password login.
    """
    return redirect("accounts:staff_identity")


@ratelimit("staff-identity", limit=10, window=300)
def staff_identity(request):
    """
    Verify that the visitor has an active KyT or FLO Salon staff account
    before allowing access to the password login page.
    """
    if workspace_for_request(request) != "staff":
        return HttpResponseForbidden(
            "Staff verification is available only through the shared staff workspace."
        )

    if request.user.is_authenticated and user_allowed_in_workspace(
        request.user, "staff"
    ):
        active_workspace = request.session.get("active_staff_workspace")

        if active_workspace == "salon":
            return redirect("salon:dashboard")

        if active_workspace == "kyt":
            return redirect("dashboard:home")

    form = StaffIdentityForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        identifier = form.cleaned_data["identifier"]

        if hit_limit("staff-identity-id", identifier.lower(), 6, 900):
            form.add_error(
                "identifier",
                "Too many attempts. Please wait 15 minutes before trying again.",
            )
        else:
            user = _find_active_staff_identity(identifier)

            if user is None:
                form.add_error(
                    "identifier",
                    "Staff account not found. The email address or phone "
                    "number is not registered to an active staff account. "
                    "Please check your details or contact your administrator.",
                )
                audit(request, "staff.identity_not_found", who=identifier)
            else:
                normalized_identifier = (
                    identifier.lower()
                    if "@" in identifier
                    else normalize_phone(identifier)
                )

                request.session["verified_staff_identity"] = {
                    "user_id": user.pk,
                    "identifier": normalized_identifier,
                    "at": time.time(),
                }

                audit(
                    request,
                    "staff.identity_verified",
                    user,
                    user=user,
                )

                return redirect("accounts:staff_login")

    return render(
        request,
        "accounts/staff_identity.html",
        {"form": form},
    )


@ratelimit("staff-login", limit=10, window=300)
def staff_login(request):

    workspace = workspace_for_request(request)

    if workspace != "staff":
        return HttpResponseForbidden(
            "Staff login is available only through the shared staff workspace."
        )

    if (
        request.user.is_authenticated
        and user_allowed_in_workspace(request.user, workspace)
    ):
        active_workspace = request.session.get("active_staff_workspace")
        if active_workspace == "salon":
            return redirect("salon:dashboard")
        if active_workspace == "kyt":
            return redirect("dashboard:home")

    identity = request.session.get("verified_staff_identity")

    if (
        not isinstance(identity, dict)
        or time.time() - identity.get("at", 0) > 600
    ):
        request.session.pop("verified_staff_identity", None)
        messages.info(
            request,
            "Please verify your staff email address or phone number first.",
        )
        return redirect("accounts:staff_identity")

    initial_identifier = identity.get("identifier", "")

    form = LoginForm(
        request.POST or None,
        initial={"identifier": initial_identifier},
    )

    if request.method == "POST" and form.is_valid():

        ident = form.cleaned_data["identifier"].strip().lower()

        verified_user = _find_active_staff_identity(ident)

        if (
            verified_user is None
            or str(verified_user.pk) != str(identity.get("user_id"))
        ):
            request.session.pop("verified_staff_identity", None)
            messages.error(
                request,
                "Your staff identity verification has expired or does not match. "
                "Please verify your email address or phone number again.",
            )
            return redirect("accounts:staff_identity")

        password = form.cleaned_data["password"]

        if hit_limit("staff-id", ident, 6, 900):
            messages.error(
                request,
                "Too many attempts. Please wait 15 minutes.",
            )
        else:
            user = None
            selected_workspace = None

            authenticated_user = authenticate(
                request,
                username=ident,
                password=password,
            )

            if (
                authenticated_user
                and authenticated_user.is_active
                and authenticated_user.is_staff_member
                and user_allowed_in_workspace(authenticated_user, workspace)
            ):
                salon = get_active_salon()
                membership = (
                    get_salon_membership(authenticated_user, salon)
                    if salon else None
                )

                independent_salon_admin = bool(
                    membership
                    and membership.is_active
                    and membership.is_salon_super_admin
                    and not is_authorized_super_admin(authenticated_user)
                )

                if not independent_salon_admin:
                    user = authenticated_user
                    selected_workspace = (
                        "salon"
                        if is_salon_only_staff(user)
                        else "kyt"
                    )

            if user is None:
                if "@" in ident:
                    salon_user = User.objects.filter(
                        email__iexact=ident,
                        is_active=True,
                        is_staff_member=True,
                    ).first()
                else:
                    normalized_phone = normalize_phone(ident)
                    salon_user = (
                        User.objects.filter(
                            phone=normalized_phone,
                            is_active=True,
                            is_staff_member=True,
                        ).first()
                        if normalized_phone else None
                    )

                if (
                    salon_user
                    and user_allowed_in_workspace(salon_user, workspace)
                ):
                    salon = get_active_salon()
                    membership = (
                        get_salon_membership(salon_user, salon)
                        if salon else None
                    )

                    if (
                        membership
                        and membership.is_active
                        and membership.is_salon_super_admin
                    ):
                        credential = SalonAdminCredential.objects.filter(
                            user=salon_user,
                            is_active=True,
                        ).first()

                        if credential and credential.check_password(password):
                            user = salon_user
                            selected_workspace = "salon"

            if user is None or selected_workspace not in ("kyt", "salon"):
                audit(
                    request,
                    "staff.login_failed",
                    who=ident,
                    workspace="unknown",
                    login_stage="password",
                    outcome="failed",
                )
                messages.error(request, "Wrong email or password.")
            else:
                try:
                    _send_otp(user)
                except StaffOTPRateLimitExceeded:
                    messages.error(
                        request,
                        "Too many login codes requested. Please wait 15 minutes before trying again.",
                    )
                else:
                    request.session["pending_staff"] = {
                        "id": user.pk,
                        "at": time.time(),
                        "workspace": selected_workspace,
                    }
                    audit(
                        request,
                        "staff.password_ok_otp_sent",
                        user,
                        user=user,
                        workspace=selected_workspace,
                        login_stage="password",
                        outcome="accepted",
                    )
                    return redirect("accounts:staff_otp")

    return render(
        request,
        "accounts/staff_login.html",
        {"form": form},
    )


# ------------------------------------------------------------------
# Pending staff account validation
# ------------------------------------------------------------------

def _pending_user(request):

    pending = request.session.get("pending_staff")

    if not isinstance(pending, dict):
        request.session.pop("pending_staff", None)
        return None

    issued_at = pending.get("at", 0)
    if not isinstance(issued_at, (int, float)) or time.time() - issued_at > 15 * 60:
        request.session.pop("pending_staff", None)
        return None

    target_workspace = pending.get("workspace")
    if target_workspace not in ("kyt", "salon"):
        request.session.pop("pending_staff", None)
        return None

    user = User.objects.filter(
        pk=pending.get("id"),
        is_active=True,
        is_staff_member=True,
    ).first()

    if user is None or workspace_for_request(request) != "staff":
        request.session.pop("pending_staff", None)
        return None

    if not user_allowed_in_workspace(user, "staff"):
        request.session.pop("pending_staff", None)
        return None

    if target_workspace == "kyt":
        if not has_kyt_workspace_access(user):
            request.session.pop("pending_staff", None)
            return None

    else:
        salon = get_active_salon()
        membership = get_salon_membership(user, salon) if salon else None

        if not membership or not membership.is_active:
            request.session.pop("pending_staff", None)
            return None

        if is_authorized_super_admin(user):
            if not membership.is_salon_super_admin:
                request.session.pop("pending_staff", None)
                return None
        elif has_kyt_workspace_access(user):
            request.session.pop("pending_staff", None)
            return None

    return user


# ------------------------------------------------------------------
# Staff OTP verification
# ------------------------------------------------------------------

@ratelimit("staff-otp", limit=20, window=300)
def staff_otp(request):

    user = _pending_user(request)

    if user is None:

        messages.warning(
            request,
            "Please enter your email and password first.",
        )

        return redirect("accounts:staff_login")

    form = OTPForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

        otp = StaffOTP.objects.filter(
            user=user,
            used=False,
        ).order_by("-created_at").first()

        result = (
            otp.verify(form.cleaned_data["code"])
            if otp
            else "expired"
        )

        if result == "ok":

            pending = request.session.get("pending_staff", {})
            target_workspace = pending.get("workspace")

            if target_workspace not in ("kyt", "salon"):
                request.session.pop("pending_staff", None)
                return redirect("accounts:staff_login")

            request.session.pop("pending_staff", None)

            login(
                request,
                user,
                backend=BACKEND,
            )

            request.session["active_staff_workspace"] = target_workspace

            now = time.time()

            request.session["staff_login_at"] = now
            request.session["staff_last_activity"] = now
            start_activity_session(request, user, target_workspace)

            audit(
                request,
                "staff.login",
                user,
                user=user,
                workspace=target_workspace,
                login_stage="otp",
                outcome="accepted",
            )

            if user.must_change_password:

                messages.warning(
                    request,
                    "Please set your own password now.",
                )

                if target_workspace == "salon":
                    return redirect("salon:change_password")

                return redirect("dashboard:change_password")

            if target_workspace == "salon":
                return redirect("salon:dashboard")

            return redirect("dashboard:home")

        audit(
            request,
            "staff.otp_failed",
            user,
            user=user,
            result=result,
            workspace=request.session.get("pending_staff", {}).get("workspace", "unknown"),
            login_stage="otp",
            outcome="failed",
        )

        messages.error(
            request,
            {
                "wrong": "That code is not correct.",
                "expired": "That code has expired. Request a new one.",
                "locked": "Too many wrong attempts. Request a new code.",
                "used": "That code was already used. Request a new one.",
            }[result],
        )

    return render(
        request,
        "accounts/staff_otp.html",
        {
            "form": form,
            "email": user.email,
        },
    )


# ------------------------------------------------------------------
# Staff OTP resend
# ------------------------------------------------------------------

@require_POST
def staff_otp_resend(request):

    user = _pending_user(request)

    if user is None:
        return redirect("accounts:staff_login")

    last = StaffOTP.objects.filter(
        user=user,
    ).order_by("-created_at").first()

    count = (
        last.resend_count + 1
        if last
        else 1
    )

    if last and last.resend_count >= settings.OTP_MAX_RESENDS:

        messages.error(
            request,
            "You have used all code resends. Please start again in a few minutes.",
        )

        request.session.pop(
            "pending_staff",
            None,
        )

        return redirect("accounts:staff_login")

    try:
        _send_otp(
            user,
            resend_count=count,
        )
    except StaffOTPRateLimitExceeded:
        messages.error(
            request,
            "Too many login codes requested. Please wait 15 minutes before trying again.",
        )
        return redirect("accounts:staff_otp")

    messages.info(
        request,
        "A new code has been sent to your email.",
    )

    return redirect("accounts:staff_otp")


# ------------------------------------------------------------------
# Staff logout
# ------------------------------------------------------------------

@require_POST
def staff_logout(request):

    if request.user.is_authenticated:
        end_activity_session(request)
        audit(
            request,
            "logout",
            user=request.user,
            workspace=request.session.get("active_staff_workspace", "unknown"),
            event_source="staff_logout",
            outcome="success",
        )

    logout(request)

    messages.info(
        request,
        "You have been signed out.",
    )

    return redirect("accounts:staff_login")
