
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.utils import audit
from apps.orders.models import Order, OrderItem
from apps.orders.services import (
    add_event,
    allowed_next,
    orders_visible_to,
    transition,
)
from apps.orders.tracking import tracking_steps
from apps.payments.models import (
    CustomerPaymentSubmission,
    LedgerEntry,
    Payment,
)
from apps.payments.services import (
    approve_customer_payment_submission as approve_submission_service,
    record_manual_payment,
    refund_order,
    reject_customer_payment_submission as reject_submission_service,
)
from apps.riders.models import Delivery
from apps.riders.services import assign_rider

from .access import staff_required
from .forms import ManualPaymentForm, RefundForm

User = get_user_model()


def _require_permission(user, permission):
    if not user.has_perm_code(permission):
        raise PermissionDenied(
            "You do not have permission to perform this action."
        )


def _assignable_staff():
    """Active ordinary staff, excluding Super Admins and riders."""
    return (
        User.objects.filter(
            is_staff_member=True,
            is_active=True,
            is_super_admin=False,
        )
        .exclude(roles__name="Rider")
        .distinct()
        .order_by("full_name", "email")
    )


def _eligible_riders():
    """Active staff accounts with the Rider role and required permissions."""
    candidates = (
        User.objects.filter(
            is_staff_member=True,
            is_active=True,
            is_super_admin=False,
            roles__name="Rider",
        )
        .distinct()
        .order_by("full_name", "email")
    )

    return [
        rider
        for rider in candidates
        if rider.has_perm_code("delivery.view_assigned")
        and rider.has_perm_code("delivery.update_progress")
    ]


@staff_required("orders.view")
def orders(request):
    qs = orders_visible_to(request.user).select_related("user")

    status = request.GET.get("status", "").strip()
    search = request.GET.get("q", "").strip()

    if status:
        qs = qs.filter(status=status)

    if search:
        qs = qs.filter(
            Q(number__icontains=search)
            | Q(customer_name__icontains=search)
            | Q(customer_phone__icontains=search)
            | Q(customer_email__icontains=search)
        )

    page = Paginator(qs.order_by("-created_at"), 30).get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "dashboard/orders.html",
        {
            "page": page,
            "status": status,
            "q": search,
        },
    )


@staff_required("orders.view")
def order_detail(request, number):
    order = get_object_or_404(
        orders_visible_to(request.user).select_related("user"),
        number=number,
    )

    events = order.events.select_related("user").order_by("-created_at")

    ledger = order.ledger.select_related("created_by").order_by(
        "-created_at"
    )

    payments = order.payments.order_by("-created_at")

    delivery = (
        Delivery.objects.filter(order=order)
        .select_related("rider", "assigned_by")
        .first()
    )

    next_steps = allowed_next(order, request.user)

    can_assign = (
        request.user.has_perm_code("orders.assign")
        and order.status == Order.CONFIRMED
    )

    can_assign_rider = (
        request.user.has_perm_code("orders.dispatch")
        and order.status == Order.READY
        and not order.is_collection
    )

    can_pick = (
        request.user.has_perm_code("orders.pick")
        and order.status == Order.PICKING
    )

    can_manual_pay = request.user.has_perm_code(
        "orders.confirm_payment"
    )

    can_refund = (
        request.user.has_perm_code("orders.refund")
        and order.amount_paid > 0
    )

    can_dispatch_info = request.user.has_perm_code("orders.dispatch")
    can_note = request.user.has_perm_code("orders.update")

    riders = _eligible_riders() if can_assign_rider else []

    return render(
        request,
        "dashboard/order_detail.html",
        {
            "order": order,
            "events": events,
            "ledger": ledger,
            "payments": payments,
            "delivery": delivery,
            "tracking_steps": tracking_steps(order),
            "allowed_next": next_steps,
            "next_steps": next_steps,
            "pay_form": ManualPaymentForm(),
            "refund_form": RefundForm(),
            "assignable": _assignable_staff() if can_assign else [],
            "riders": riders,
            "can_assign": can_assign,
            "can_assign_rider": can_assign_rider,
            "can_pick": can_pick,
            "can_manual_pay": can_manual_pay,
            "can_refund": can_refund,
            "can_dispatch_info": can_dispatch_info,
            "can_note": can_note,
        },
    )


@require_POST
@staff_required("orders.view")
def order_action(request, number):
    order = get_object_or_404(
        orders_visible_to(request.user),
        number=number,
    )

    action = request.POST.get("action", "").strip()

    try:
        if action == "transition":
            new_status = (
                request.POST.get("status")
                or request.POST.get("to")
                or ""
            ).strip()

            note = request.POST.get("note", "").strip()

            transition(
                order.pk,
                new_status,
                user=request.user,
                note=note,
                request=request,
            )

            messages.success(request, "Order status updated.")

        elif action == "manual_payment":
            _require_permission(
                request.user,
                "orders.confirm_payment",
            )

            form = ManualPaymentForm(request.POST)

            if not form.is_valid():
                raise ValidationError(
                    "Please correct the manual payment details."
                )

            record_manual_payment(
                order_id=order.pk,
                amount=form.cleaned_data["amount"],
                method=form.cleaned_data["method"],
                reference=form.cleaned_data["reference"],
                user=request.user,
                request=request,
            )

            messages.success(
                request,
                "Payment recorded successfully.",
            )

        elif action == "refund":
            _require_permission(request.user, "orders.refund")

            form = RefundForm(request.POST)

            if not form.is_valid():
                raise ValidationError(
                    "Please correct the refund details."
                )

            refund_order(
                order_id=order.pk,
                amount=form.cleaned_data["amount"],
                user=request.user,
                reason=form.cleaned_data["reason"],
                request=request,
            )

            messages.success(
                request,
                "Refund recorded in the ledger. The money must still be "
                "sent to the customer through the appropriate payment channel."
            )

        elif action == "assign":
            _require_permission(request.user, "orders.assign")

            staff_id = request.POST.get("staff", "").strip()

            if not staff_id:
                raise ValidationError(
                    "Please select a staff member."
                )

            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(
                    pk=order.pk
                )

                if locked_order.status != Order.CONFIRMED:
                    raise ValidationError(
                        "Staff can only be assigned to a confirmed order."
                    )

                staff_member = get_object_or_404(
                    _assignable_staff(),
                    pk=staff_id,
                )

                old_assignee = locked_order.assigned_to

                locked_order.assigned_to = staff_member
                locked_order.save(
                    update_fields=["assigned_to", "updated_at"]
                )

                event_note = (
                    f"Assigned to "
                    f"{staff_member.full_name or staff_member.email}."
                )

                if old_assignee and old_assignee.pk != staff_member.pk:
                    event_note = (
                        f"Reassigned from "
                        f"{old_assignee.full_name or old_assignee.email} "
                        f"to "
                        f"{staff_member.full_name or staff_member.email}."
                    )

                add_event(
                    locked_order,
                    note=event_note,
                    user=request.user,
                    public=False,
                )

                audit(
                    request,
                    "order.staff_assigned",
                    locked_order,
                    user=request.user,
                    assigned_to=staff_member.email,
                )

            messages.success(
                request,
                "Staff member assigned successfully.",
            )

        elif action == "pick":
            _require_permission(request.user, "orders.pick")

            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(
                    pk=order.pk
                )

                if locked_order.status != Order.PICKING:
                    raise ValidationError(
                        "Picking quantities can only be updated while "
                        "the order is being picked."
                    )

                items = list(
                    OrderItem.objects.select_for_update()
                    .filter(order=locked_order)
                    .order_by("pk")
                )

                if not items:
                    raise ValidationError(
                        "This order has no items to pick."
                    )

                changes = []

                for item in items:
                    field_name = f"picked_{item.pk}"

                    if field_name not in request.POST:
                        continue

                    raw_value = request.POST.get(
                        field_name, ""
                    ).strip()

                    try:
                        picked_qty = int(raw_value)
                    except (TypeError, ValueError):
                        raise ValidationError(
                            f"Enter a valid picked quantity for "
                            f"{item.product_name}."
                        )

                    if picked_qty < 0 or picked_qty > item.quantity:
                        raise ValidationError(
                            f"Picked quantity for {item.product_name} "
                            f"must be between 0 and {item.quantity}."
                        )

                    if picked_qty != item.picked_qty:
                        old_qty = item.picked_qty
                        item.picked_qty = picked_qty
                        item.save(update_fields=["picked_qty"])

                        changes.append(
                            f"{item.product_name}: {old_qty} → {picked_qty}"
                        )

                if not changes:
                    raise ValidationError(
                        "No picking quantity changes were submitted."
                    )

                summary = "; ".join(changes)

                add_event(
                    locked_order,
                    note=f"Picking quantities updated: {summary}"[:300],
                    user=request.user,
                    public=False,
                )

                audit(
                    request,
                    "order.picking_updated",
                    locked_order,
                    user=request.user,
                    changes=summary,
                )

            messages.success(
                request,
                "Picking quantities saved.",
            )

        elif action == "assign_rider":
            _require_permission(request.user, "orders.dispatch")

            if order.status != Order.READY or order.is_collection:
                raise ValidationError(
                    "Riders can only be assigned to delivery orders "
                    "that are ready for dispatch."
                )

            rider_id = (
                request.POST.get("rider")
                or request.POST.get("rider_id")
                or ""
            ).strip()

            if not rider_id:
                raise ValidationError(
                    "Please select a rider."
                )

            rider = next(
                (
                    candidate
                    for candidate in _eligible_riders()
                    if str(candidate.pk) == rider_id
                ),
                None,
            )

            if rider is None:
                raise ValidationError(
                    "The selected account is not an eligible rider."
                )

            assign_rider(
                order_id=order.pk,
                rider_id=rider.pk,
                actor=request.user,
                request=request,
            )

            messages.success(
                request,
                "Rider assigned successfully.",
            )

        elif action == "courier":
            _require_permission(request.user, "orders.dispatch")

            courier_info = request.POST.get(
                "courier_info", ""
            ).strip()

            if len(courier_info) > 250:
                raise ValidationError(
                    "Courier information cannot exceed 250 characters."
                )

            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(
                    pk=order.pk
                )

                locked_order.courier_info = courier_info
                locked_order.save(
                    update_fields=["courier_info", "updated_at"]
                )

                add_event(
                    locked_order,
                    note=(
                        f"Courier information updated: "
                        f"{courier_info or 'Cleared'}"
                    )[:300],
                    user=request.user,
                    public=False,
                )

                audit(
                    request,
                    "order.courier_info_updated",
                    locked_order,
                    user=request.user,
                    courier_info=courier_info,
                )

            messages.success(
                request,
                "Courier information updated.",
            )

        elif action == "note":
            _require_permission(request.user, "orders.update")

            note = request.POST.get("note", "").strip()

            if not note:
                raise ValidationError(
                    "Please enter an internal note."
                )

            if len(note) > 300:
                raise ValidationError(
                    "Internal notes cannot exceed 300 characters."
                )

            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(
                    pk=order.pk
                )

                existing_notes = locked_order.internal_notes.strip()

                locked_order.internal_notes = (
                    f"{existing_notes}\n{note}"
                    if existing_notes
                    else note
                )

                locked_order.save(
                    update_fields=["internal_notes", "updated_at"]
                )

                add_event(
                    locked_order,
                    note=note,
                    user=request.user,
                    public=False,
                )

                audit(
                    request,
                    "order.internal_note_added",
                    locked_order,
                    user=request.user,
                    note=note,
                )

            messages.success(
                request,
                "Internal note added.",
            )

        else:
            raise ValidationError(
                "Unknown order action."
            )

    except ValidationError as exc:
        messages.error(
            request,
            exc.messages[0] if hasattr(exc, "messages") else str(exc),
        )

    except PermissionDenied:
        raise

    return redirect(
        "dashboard:order_detail",
        number=order.number,
    )


@staff_required("orders.view")
def order_print(request, number):
    order = get_object_or_404(
        orders_visible_to(request.user).select_related("user"),
        number=number,
    )

    ledger = order.ledger.order_by("created_at")

    return render(
        request,
        "dashboard/order_print.html",
        {
            "order": order,
            "ledger": ledger,
        },
    )


@staff_required("payments.view")
def payments(request):
    qs = LedgerEntry.objects.select_related(
        "order",
        "created_by",
    )

    t = request.GET.get("type")

    if t in ("payment", "refund", "adjustment"):
        qs = qs.filter(entry_type=t)

    page = Paginator(qs, 30).get_page(
        request.GET.get("page")
    )

    pending = Payment.objects.filter(
        status=Payment.PENDING
    ).select_related("order")[:20]

    failed = Payment.objects.filter(
        status=Payment.FAILED
    ).select_related("order")[:20]

    can_review_submissions = request.user.has_perm_code(
        "orders.confirm_payment"
    )

    customer_submissions = []

    if can_review_submissions:
        customer_submissions = (
            CustomerPaymentSubmission.objects.filter(
                status=CustomerPaymentSubmission.PENDING
            )
            .select_related("order")
            .order_by("submitted_at")[:50]
        )

    return render(
        request,
        "dashboard/payments.html",
        {
            "page": page,
            "pending": pending,
            "failed": failed,
            "type": t,
            "customer_submissions": customer_submissions,
            "can_review_submissions": can_review_submissions,
        },
    )


@require_POST
@staff_required("orders.confirm_payment")
def approve_customer_payment_submission(request, submission_id):
    submission = get_object_or_404(
        CustomerPaymentSubmission,
        pk=submission_id,
    )

    try:
        approve_submission_service(
            submission_id=submission.pk,
            user=request.user,
            request=request,
            note=request.POST.get("note", "").strip(),
        )

        messages.success(
            request,
            "Customer M-Pesa payment verified and approved.",
        )

    except ValidationError as exc:
        messages.error(
            request,
            exc.messages[0] if hasattr(exc, "messages") else str(exc),
        )

    return redirect("dashboard:payments")


@require_POST
@staff_required("orders.confirm_payment")
def reject_customer_payment_submission(request, submission_id):
    submission = get_object_or_404(
        CustomerPaymentSubmission,
        pk=submission_id,
    )

    reason = request.POST.get("reason", "").strip()

    try:
        reject_submission_service(
            submission_id=submission.pk,
            user=request.user,
            reason=reason,
            request=request,
        )

        messages.success(
            request,
            "Customer M-Pesa payment submission rejected.",
        )

    except ValidationError as exc:
        messages.error(
            request,
            exc.messages[0] if hasattr(exc, "messages") else str(exc),
        )

    return redirect("dashboard:payments")
