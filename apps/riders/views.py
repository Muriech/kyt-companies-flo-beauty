
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.riders.models import Delivery
from apps.riders.services import update_delivery_progress

from apps.dashboard.access import staff_required


@staff_required("delivery.view_assigned")
def rider_home(request):
    """
    Show only deliveries assigned to the logged-in rider.
    """
    deliveries = (
        Delivery.objects
        .filter(rider=request.user)
        .select_related("order", "assigned_by")
        .prefetch_related("events")
        .order_by("-created_at")
    )

    context = {
        "deliveries": deliveries,
        "total_deliveries": deliveries.count(),
        "active_deliveries": deliveries.filter(
            status__in=[
                Delivery.Status.ASSIGNED,
                Delivery.Status.DISPATCHED,
                Delivery.Status.IN_TRANSIT,
            ]
        ).count(),
        "completed_deliveries": deliveries.filter(
            status__in=[
                Delivery.Status.CUSTOMER_RECEIVED,
                Delivery.Status.FINALIZED,
            ]
        ).count(),
    }

    return render(request, "dashboard/rider_home.html", context)


@require_POST
@staff_required("delivery.update_progress")
def rider_update_progress(request, delivery_id):
    """
    Update progress on a delivery assigned to the logged-in rider.
    """
    new_status = request.POST.get("status", "").strip()

    try:
        update_delivery_progress(
            delivery_id=delivery_id,
            rider=request.user,
            new_status=new_status,
            request=request,
        )
        messages.success(request, "Delivery progress updated successfully.")

    except ValidationError as exc:
        messages.error(
            request,
            exc.messages[0] if hasattr(exc, "messages") else str(exc),
        )

    except PermissionDenied:
        raise

    return redirect("dashboard:rider_home")
