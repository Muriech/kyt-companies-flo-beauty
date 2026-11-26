
import time
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import SetPasswordForm as DjangoSetPassword
from django.db.models import Count, F, Sum
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.catalog.models import Variant
from apps.core.utils import audit
from apps.customers.models import Address  # noqa: F401
from apps.orders.models import Order

from .access import staff_required


def _paid_sum(qs):
    return qs.aggregate(s=Sum("total"))["s"] or Decimal("0")


@staff_required()
def home(request):
    u = request.user

    # Send Riders to their dedicated dashboard.
    # Super Admin keeps access to the normal overview.
    if (
        not u.is_super_admin
        and u.roles.filter(name="Rider").exists()
        and u.has_perm_code("delivery.view_assigned")
    ):
        return redirect("dashboard:rider_home")

    ctx = {}
    now = timezone.localtime()
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if u.has_perm_code("reports.sales"):
        paid = Order.objects.filter(
            payment_status=Order.PAID
        ).exclude(status=Order.CANCELLED)

        ctx["sales"] = {
            "total": _paid_sum(paid),
            "today": _paid_sum(paid.filter(created_at__gte=start_today)),
            "week": _paid_sum(
                paid.filter(created_at__gte=start_today - timedelta(days=6))
            ),
            "month": _paid_sum(
                paid.filter(created_at__gte=start_today.replace(day=1))
            ),
        }

    if u.has_perm_code("orders.view"):
        by = dict(
            Order.objects.values_list("status").annotate(n=Count("id"))
        )

        processing = [
            Order.ASSIGNED,
            Order.PICKING,
            Order.PICKING_VERIFIED,
            Order.PACKAGING,
            Order.PACKED,
            Order.FINAL_VERIFICATION,
            Order.READY,
            Order.DISPATCHED,
            Order.IN_TRANSIT,
        ]

        ctx["orders"] = {
            "total": sum(by.values()),
            "new": by.get(Order.NEW, 0) + by.get(Order.PAYMENT_REVIEW, 0),
            "confirmed": by.get(Order.CONFIRMED, 0),
            "processing": sum(by.get(s, 0) for s in processing),
            "delivered": by.get(Order.DELIVERED, 0) + by.get(Order.COMPLETED, 0),
            "pending_payments": Order.objects.filter(
                payment_status__in=[
                    Order.UNPAID,
                    Order.PENDING,
                    Order.FAILED,
                ]
            ).exclude(status=Order.CANCELLED).count(),
            "paid": Order.objects.filter(
                payment_status=Order.PAID
            ).count(),
        }

        ctx["recent_orders"] = Order.objects.all()[:8]

    if u.has_perm_code("inventory.view"):
        active = Variant.objects.filter(
            is_active=True,
            product__is_active=True,
        )

        ctx["stock"] = {
            "out": active.filter(stock_qty=0).count(),
            "low": active.filter(
                stock_qty__gt=0,
                stock_qty__lte=F("product__low_stock_threshold"),
            ).count(),
        }

    if u.has_perm_code("customers.view"):
        from django.contrib.auth import get_user_model

        ctx["customer_count"] = get_user_model().objects.filter(
            is_staff_member=False
        ).count()

    if u.has_perm_code("ambassadors.manage"):
        from apps.ambassadors.models import Ambassador

        ctx["pending_ambassadors"] = Ambassador.objects.filter(
            status="pending"
        ).count()

    if u.has_perm_code("products.view"):
        from apps.catalog.models import Product

        ctx["product_count"] = Product.objects.count()

    return render(request, "dashboard/home.html", ctx)


@staff_required()
def session_status(request):
    """Polled by the page to show the 'about to sign out' warning."""

    now = time.time()
    s = request.session

    idle_left = settings.STAFF_IDLE_TIMEOUT_SECONDS - (
        now - s.get("staff_last_activity", now)
    )

    abs_left = settings.STAFF_SESSION_MAX_SECONDS - (
        now - s.get("staff_login_at", now)
    )

    return JsonResponse({
        "seconds_left": int(max(min(idle_left, abs_left), 0)),
        "limited_by_absolute": abs_left < idle_left,
        "warn_at": settings.STAFF_IDLE_WARNING_SECONDS,
    })


@require_POST
@staff_required()
def session_keepalive(request):
    request.session["staff_last_activity"] = time.time()
    return JsonResponse({"ok": True})


@staff_required()
def change_password(request):
    form = DjangoSetPassword(request.user, request.POST or None)

    for field in form.fields.values():
        field.widget.attrs["class"] = "form-control"

    if request.method == "POST" and form.is_valid():
        user = form.save()
        user.must_change_password = False
        user.save(update_fields=["must_change_password"])

        update_session_auth_hash(request, user)
        audit(request, "staff.password_changed", user)

        messages.success(request, "Your password has been changed.")
        return redirect("dashboard:home")

    return render(
        request,
        "dashboard/change_password.html",
        {"form": form},
    )


@staff_required("ai.admin")
def assistant(request):
    return render(request, "dashboard/assistant.html")
