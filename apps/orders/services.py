
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.core.services import notify
from apps.core.utils import audit
from apps.inventory.models import StockMovement
from apps.inventory.services import InsufficientStock, change_stock

from apps.ambassadors.services import (
    ambassador_for_session,
    create_commission,
    sync_commission,
)

from . import cart as cartlib
from .models import Coupon, Order, OrderEvent, OrderItem


O = Order

BEFORE_DISPATCH = [
    O.NEW,
    O.PAYMENT_REVIEW,
    O.CONFIRMED,
    O.ASSIGNED,
    O.PICKING,
    O.PICKING_VERIFIED,
    O.PACKAGING,
    O.PACKED,
    O.FINAL_VERIFICATION,
    O.READY,
]


# Current status -> {next status: permission needed}
TRANSITIONS = {
    O.NEW: {
        O.PAYMENT_REVIEW: "orders.confirm_payment",
        O.CONFIRMED: "orders.confirm_payment",
    },
    O.PAYMENT_REVIEW: {
        O.CONFIRMED: "orders.confirm_payment",
    },
    O.CONFIRMED: {
        O.ASSIGNED: "orders.assign",
    },
    O.ASSIGNED: {
        O.PICKING: "orders.pick",
    },
    O.PICKING: {
        O.PICKING_VERIFIED: "orders.verify",
    },
    O.PICKING_VERIFIED: {
        O.PACKAGING: "orders.pack",
    },
    O.PACKAGING: {
        O.PACKED: "orders.pack",
    },
    O.PACKED: {
        O.FINAL_VERIFICATION: "orders.verify",
    },
    O.FINAL_VERIFICATION: {
        O.READY: "orders.verify",
    },
    O.READY: {
        O.DISPATCHED: "orders.dispatch",
        O.DELIVERED: "orders.deliver",
    },
    O.DISPATCHED: {
        O.IN_TRANSIT: "orders.dispatch",
    },
    O.IN_TRANSIT: {
        O.DELIVERED: "orders.deliver",
    },
    O.DELIVERED: {
        O.COMPLETED: "orders.deliver",
    },
}

for _s in BEFORE_DISPATCH:
    TRANSITIONS[_s] = {
        **TRANSITIONS.get(_s, {}),
        O.CANCELLED: "orders.update",
    }


BUTTON_LABELS = {
    O.PAYMENT_REVIEW: "Send to payment review",
    O.CONFIRMED: "Confirm order",
    O.ASSIGNED: "Mark as assigned",
    O.PICKING: "Start picking",
    O.PICKING_VERIFIED: "Verify picking",
    O.PACKAGING: "Start packaging",
    O.PACKED: "Mark as packed",
    O.FINAL_VERIFICATION: "Start final verification",
    O.READY: "Approve: ready for dispatch",
    O.DISPATCHED: "Mark as dispatched",
    O.IN_TRANSIT: "Mark in transit",
    O.DELIVERED: "Mark delivered / collected",
    O.COMPLETED: "Complete order",
    O.CANCELLED: "Cancel order",
}


CUSTOMER_NOTIFY = {
    O.CONFIRMED: "Your order has been confirmed",
    O.READY: "Your order is ready",
    O.DISPATCHED: "Your order is on its way",
    O.DELIVERED: "Your order has been delivered",
    O.CANCELLED: "Your order was cancelled",
}


class OrderError(Exception):
    """Message is safe to show to the customer."""


def allowed_next(order, user):
    """Return statuses this user may move the order to right now."""
    out = []

    for nxt, perm in TRANSITIONS.get(order.status, {}).items():
        if not user.has_perm_code(perm):
            continue

        if (
            nxt == O.DELIVERED
            and order.status == O.READY
            and not order.is_collection
        ):
            continue

        if nxt == O.DISPATCHED and order.is_collection:
            continue

        out.append((nxt, BUTTON_LABELS[nxt]))

    return out


def orders_visible_to(user):
    """
    Object-level rule:
    Managers see every order; fulfilment staff see orders assigned to them.
    """
    qs = Order.objects.all()

    if (
        user.has_perm_code("orders.assign")
        or user.has_perm_code("orders.update")
        or user.has_perm_code("orders.confirm_payment")
    ):
        return qs

    q = Q(assigned_to=user)

    if (
        user.has_perm_code("orders.dispatch")
        or user.has_perm_code("orders.deliver")
    ):
        q |= Q(
            status__in=[
                O.READY,
                O.DISPATCHED,
                O.IN_TRANSIT,
                O.DELIVERED,
            ]
        )

    return qs.filter(q)


def add_event(order, status="", note="", user=None, public=True):
    return OrderEvent.objects.create(
        order=order,
        status=status,
        note=note,
        user=user,
        is_public=public,
    )


@transaction.atomic
def create_order(
    *,
    session,
    user,
    info,
    payment_method,
    coupon_code,
    idempotency_key,
    quote,
):
    existing = (
        Order.objects.filter(idempotency_key=idempotency_key).first()
        if idempotency_key
        else None
    )

    if existing:
        return existing, False

    lines = cartlib.get_lines(session)

    if not lines:
        raise OrderError("Your cart is empty.")

    summary = cartlib.summarize(
        lines,
        user,
        coupon_code,
        quote["fee"],
    )

    if coupon_code and summary["coupon_error"]:
        raise OrderError(summary["coupon_error"])

    buyer = user if (user and user.is_authenticated) else None
    amb = ambassador_for_session(session, buyer)

    # Save the matched destination name as an order snapshot.
    destination = quote.get("destination")
    destination_name = destination.name if destination else ""

    try:
        with transaction.atomic():
            order = Order.objects.create(
                ambassador=amb,
                idempotency_key=idempotency_key or None,
                user=user if (user and user.is_authenticated) else None,

                customer_name=info["name"],
                customer_phone=info["phone"],
                customer_email=info.get("email", ""),

                delivery_method=info["delivery_method"],
                county=info.get("county", ""),
                town=info.get("town", ""),

                delivery_destination=destination_name,

                estate=info.get("estate", ""),
                address=info.get("address", ""),

                latitude=info.get("lat"),
                longitude=info.get("lng"),
                delivery_distance_km=quote["distance_km"],
                delivery_notes=info.get("notes", ""),

                subtotal=summary["subtotal"],
                discount=summary["discount"],
                tax=summary["tax"],
                delivery_fee=summary["delivery_fee"],
                total=summary["total"],

                coupon_code=(
                    summary["coupon"].code
                    if summary["coupon"]
                    else ""
                ),
                payment_method=payment_method,
            )

            for line in sorted(lines, key=lambda l: l.variant.pk):
                v = line.variant

                OrderItem.objects.create(
                    order=order,
                    variant=v,
                    product_name=str(v),
                    sku=v.sku,
                    unit_price=line.unit,
                    unit_cost=v.product.cost_price,
                    quantity=line.qty,
                    is_wholesale=line.is_wholesale,
                    line_total=line.total,
                )

                try:
                    change_stock(
                        v.pk,
                        -line.qty,
                        StockMovement.SOLD,
                        reference=order.number,
                        note="Reserved for order",
                    )
                except InsufficientStock as e:
                    raise OrderError(
                        f"Sorry, {e}. Please update your cart."
                    )

            if summary["coupon"]:
                used = (
                    Coupon.objects.filter(pk=summary["coupon"].pk)
                    .filter(
                        Q(usage_limit__isnull=True)
                        | Q(used_count__lt=F("usage_limit"))
                    )
                    .update(used_count=F("used_count") + 1)
                )

                if not used:
                    raise OrderError(
                        "That coupon has just reached its usage limit."
                    )

            add_event(order, O.NEW, "Order placed")

            if amb:
                create_commission(order, amb)

    except IntegrityError:
        existing = Order.objects.filter(
            idempotency_key=idempotency_key
        ).first()

        if existing:
            return existing, False

        raise

    audit(
        None,
        "order.created",
        order,
        user=user,
        total=order.total,
    )

    transaction.on_commit(
        lambda: _after_create(order.pk)
    )

    return order, True


def _after_create(order_pk):
    order = Order.objects.select_related("user").get(pk=order_pk)

    notify(
        order.user,
        f"Order {order.number} received",
        (
            f"Thank you {order.customer_name}! "
            f"We received your order {order.number} "
            f"(total KES {order.total:,.2f})."
        ),
        link=f"/account/orders/{order.number}/",
        email=(
            order.customer_email or None
            if not order.user
            else None
        ),
    )

    from django.contrib.auth import get_user_model

    for u in get_user_model().objects.filter(
        is_staff_member=True,
        is_active=True,
    ):
        if (
            u.has_perm_code("orders.confirm_payment")
            or u.has_perm_code("orders.assign")
        ):
            notify(
                u,
                "New order",
                f"{order.number} - KES {order.total:,.2f}",
                link=f"/dashboard/orders/{order.number}/",
                email=False,
            )


@transaction.atomic
def release_stock(order, user=None, note="Order cancelled"):
    for item in order.items.select_related("variant").order_by("variant_id"):
        change_stock(
            item.variant_id,
            item.quantity,
            StockMovement.RELEASED,
            user=user,
            reference=order.number,
            note=note,
        )


@transaction.atomic
def transition(order_id, new_status, user, request=None, note=""):
    """
    Move an order forward.

    Enforces permission, order rules, audit and customer notification.
    """
    order = Order.objects.select_for_update().get(pk=order_id)

    needed = TRANSITIONS.get(order.status, {}).get(new_status)

    if needed is None:
        raise ValidationError(
            f"An order that is '{order.get_status_display()}' "
            f"cannot move to '{dict(O.STATUSES)[new_status]}'."
        )

    if user is not None and not user.has_perm_code(needed):
        raise PermissionDenied(
            "You do not have permission for this step."
        )

    if (
        new_status == O.CONFIRMED
        and order.payment_status != O.PAID
        and order.payment_method != O.COD
    ):
        raise ValidationError(
            "Payment has not been received for this order yet."
        )

    if new_status == O.ASSIGNED and not order.assigned_to_id:
        raise ValidationError(
            "Choose a staff member to assign this order to first."
        )

    if new_status == O.DISPATCHED and order.is_collection:
        raise ValidationError(
            "This is a shop collection order; it does not get dispatched."
        )

    if (
        new_status == O.DELIVERED
        and order.status == O.READY
        and not order.is_collection
    ):
        raise ValidationError("Dispatch the order first.")

    if (
        new_status == O.PICKING_VERIFIED
        and order.items.exclude(picked_qty=F("quantity")).exists()
    ):
        raise ValidationError(
            "Every item must be fully picked before picking can be verified."
        )

    old = order.status
    order.status = new_status
    order.save(update_fields=["status", "updated_at"])

    if new_status == O.CANCELLED:
        release_stock(order, user)

        if order.amount_paid > 0:
            note = (
                (note + " " if note else "")
                + "Customer already paid: a refund is needed."
            )

    add_event(order, new_status, note, user)
    sync_commission(order)

    audit(
        request,
        "order.status_changed",
        order,
        user=user,
        old=old,
        new=new_status,
    )

    if new_status in CUSTOMER_NOTIFY:
        msg = f"{CUSTOMER_NOTIFY[new_status]} ({order.number})."

        transaction.on_commit(
            lambda: notify(
                order.user,
                CUSTOMER_NOTIFY[new_status],
                msg,
                link=f"/account/orders/{order.number}/",
                email=(
                    order.customer_email or None
                    if not order.user
                    else None
                ),
            )
        )

    return order


def confirm_after_payment(order, system_note="Payment confirmed"):
    """
    Called by the M-Pesa callback / manual payment once money is verified.
    Caller holds the order lock.
    """
    if order.status in (O.NEW, O.PAYMENT_REVIEW):
        order.status = O.CONFIRMED
        order.save(update_fields=["status", "updated_at"])

        add_event(order, O.CONFIRMED, system_note)

        audit(
            None,
            "order.status_changed",
            order,
            old="new",
            new=O.CONFIRMED,
            who="system",
        )

        transaction.on_commit(
            lambda: notify(
                order.user,
                "Payment received",
                f"We received your payment for {order.number}. Thank you!",
                link=f"/account/orders/{order.number}/",
                email=(
                    order.customer_email or None
                    if not order.user
                    else None
                ),
            )
        )


@transaction.atomic
def expire_unpaid_orders(minutes=30):
    """Cancel M-Pesa orders never paid, freeing their stock."""
    cutoff = timezone.now() - timedelta(minutes=minutes)
    n = 0

    for oid in Order.objects.filter(
        status=O.NEW,
        payment_method=O.MPESA,
        created_at__lt=cutoff,
        payment_status__in=[
            O.UNPAID,
            O.FAILED,
            O.PENDING,
        ],
    ).values_list("pk", flat=True):

        order = Order.objects.select_for_update().get(pk=oid)

        if order.status != O.NEW or order.payment_status == O.PAID:
            continue

        order.status = O.CANCELLED
        order.save(update_fields=["status", "updated_at"])

        release_stock(
            order,
            note="Unpaid order expired",
        )

        add_event(
            order,
            O.CANCELLED,
            "Cancelled automatically: payment not received in time",
        )

        sync_commission(order)

        audit(
            None,
            "order.expired",
            order,
            who="system",
        )

        n += 1

    return n
