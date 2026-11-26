
import os
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.core.tasks import send_email_task
from apps.core.utils import audit, client_ip, hit_limit, ratelimit

from .forms import LoginForm, OTPForm, RegisterForm
from .models import StaffOTP, StaffOTPRateLimitExceeded

from .workspaces import (
    workspace_for_request,
    user_allowed_in_workspace,
    staff_destination_for_user,
    staff_password_destination,
    has_kyt_workspace_access,
    is_salon_only_staff,
)

from apps.salon.access import (
    get_active_salon,
    get_salon_membership,
    is_authorized_super_admin,
)

from apps.salon.models import SalonAdminCredential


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

@ratelimit("login", limit=15, window=300)
def customer_login(request):

    if workspace_for_request(request) != "customer":
        return HttpResponseForbidden(
            "Customer login is available only on the FLO Beauty customer website."
        )

    if request.user.is_authenticated and not request.user.is_staff_member:
        return redirect("customers:account")

    form = LoginForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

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

                audit(request, "customer.login", user)

                return redirect(
                    _safe_next(request, "customers:account")
                )

    return render(
        request,
        "accounts/login.html",
        {
            "form": form,
            "next": request.GET.get("next", ""),
        },
    )


# ------------------------------------------------------------------
# Customer logout
# ------------------------------------------------------------------

@require_POST
def customer_logout(request):

    if request.user.is_authenticated:
        audit(request, "logout")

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


@ratelimit("staff-router", limit=10, window=300)
def staff_workspace_router(request):
    """
    Send everyone to the single shared staff login page.
    """
    return redirect("accounts:staff_login")



@ratelimit("staff-login", limit=10, window=300)
def staff_login(request):

    workspace = workspace_for_request(request)

    if workspace != "staff":
        return HttpResponseForbidden(
            "Staff login is available only through the shared staff workspace."
        )

    # Allow an authenticated user to submit credentials again
    # when switching between KyT and FLO Salon workspaces.
    form = LoginForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

        ident = form.cleaned_data["identifier"].strip().lower()
        password = form.cleaned_data["password"]

        if hit_limit("staff-id", ident, 6, 900):

            messages.error(
                request,
                "Too many attempts. Please wait 15 minutes.",
            )

        else:

            user = None
            selected_workspace = None

            # First check the existing KyT/staff password.
            if "@" in ident:

                user = authenticate(
                    request,
                    username=ident,
                    password=password,
                )

            if (
                user
                and user.is_active
                and user.is_staff_member
                and user_allowed_in_workspace(user, workspace)
            ):

                # Salon-only staff retain their existing password.
                if is_salon_only_staff(user):
                    selected_workspace = "salon"

                else:
                    selected_workspace = "kyt"

            else:

                user = None

            # If the normal password did not authenticate, check
            # the separate FLO Salon Super Admin credential.
            if user is None and "@" in ident:

                salon_user = User.objects.filter(
                    email__iexact=ident,
                    is_active=True,
                    is_staff_member=True,
                ).first()

                if salon_user:

                    salon = get_active_salon()

                    membership = (
                        get_salon_membership(salon_user, salon)
                        if salon
                        else None
                    )

                    if (
                        is_authorized_super_admin(salon_user)
                        and membership
                        and membership.is_salon_super_admin
                    ):

                        credential = (
                            SalonAdminCredential.objects.filter(
                                user=salon_user,
                                is_active=True,
                            ).first()
                        )

                        if (
                            credential
                            and credential.check_password(password)
                        ):
                            user = salon_user
                            selected_workspace = "salon"

            if (
                user is None
                or selected_workspace not in ("kyt", "salon")
            ):

                audit(
                    request,
                    "staff.login_failed",
                    who=ident,
                )

                messages.error(
                    request,
                    "Wrong email or password.",
                )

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
                    )

                    return redirect("accounts:staff_otp")

    return render(
        request,
        "accounts/staff_login.html",
        {"form": form},
    )


    workspace = workspace_for_request(request)

    if workspace != "staff":
        return HttpResponseForbidden(
            "Staff login is available only through the shared staff workspace."
        )

    # Already authenticated staff go to their appropriate dashboard.
    if (
        request.user.is_authenticated
        and user_allowed_in_workspace(request.user, workspace)
    ):
        return redirect(
            staff_destination_for_user(request.user)
        )

    form = LoginForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

        ident = form.cleaned_data["identifier"].strip().lower()

        if hit_limit("staff-id", ident, 6, 900):

            messages.error(
                request,
                "Too many attempts. Please wait 15 minutes.",
            )

        else:

            user = (
                authenticate(
                    request,
                    username=ident,
                    password=form.cleaned_data["password"],
                )
                if "@" in ident
                else None
            )

            if (
                user is None
                or not user.is_staff_member
                or not user_allowed_in_workspace(user, workspace)
            ):

                audit(
                    request,
                    "staff.login_failed",
                    who=ident,
                )

                messages.error(
                    request,
                    "Wrong email or password.",
                )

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
                    }

                    audit(
                        request,
                        "staff.password_ok_otp_sent",
                        user,
                        user=user,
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

    if (
        not pending
        or time.time() - pending.get("at", 0) > 15 * 60
    ):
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

    workspace = workspace_for_request(request)

    if (
        workspace != "staff"
        or not user_allowed_in_workspace(user, workspace)
    ):
        request.session.pop("pending_staff", None)
        return None

    if target_workspace == "kyt":

        if not has_kyt_workspace_access(user):
            request.session.pop("pending_staff", None)
            return None

    elif target_workspace == "salon":

        salon = get_active_salon()

        membership = (
            get_salon_membership(user, salon)
            if salon
            else None
        )

        if not membership:
            request.session.pop("pending_staff", None)
            return None

        if is_authorized_super_admin(user):
            if not membership.is_salon_super_admin:
                request.session.pop("pending_staff", None)
                return None

    return user


    pending = request.session.get("pending_staff")

    if (
        not pending
        or time.time() - pending["at"] > 15 * 60
    ):
        request.session.pop("pending_staff", None)
        return None

    user = User.objects.filter(
        pk=pending["id"],
        is_active=True,
        is_staff_member=True,
    ).first()

    workspace = workspace_for_request(request)

    if (
        workspace != "staff"
        or not user_allowed_in_workspace(user, workspace)
    ):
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

    pending = request.session.get("pending_staff", {})
    target_workspace = pending.get("workspace")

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

            # End any previously authenticated workspace session.
            logout(request)

            # Authenticate the user after successful OTP verification.
            login(
                request,
                user,
                backend=BACKEND,
            )

            # Lock this authenticated session to the selected workspace.
            request.session["active_staff_workspace"] = target_workspace

            now = time.time()

            request.session["staff_login_at"] = now
            request.session["staff_last_activity"] = now

            audit(
                request,
                "staff.login",
                user,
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

            request.session.pop(
                "pending_staff",
                None,
            )

            login(
                request,
                user,
                backend=BACKEND,
            )

            now = time.time()

            request.session["staff_login_at"] = now
            request.session["staff_last_activity"] = now

            audit(
                request,
                "staff.login",
                user,
            )

            # Direct staff to the correct temporary-password page.
            if user.must_change_password:

                messages.warning(
                    request,
                    "Please set your own password now.",
                )

                return redirect(
                    staff_password_destination(user)
                )

            # Direct staff to their appropriate dashboard.
            return redirect(
                staff_destination_for_user(user)
            )

        audit(
            request,
            "staff.otp_failed",
            user,
            user=user,
            result=result,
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

@ratelimit("staff-otp-resend", limit=5, window=900)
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
            "Too many login codes requested. Please wait 15 minutes before requesting another.",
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
        audit(request, "logout")

    logout(request)

    messages.info(
        request,
        "You have been signed out.",
    )

    return redirect("accounts:staff_login")
