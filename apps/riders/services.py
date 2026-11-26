
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.services import notify
from apps.core.utils import audit
from apps.orders.models import Order, OrderEvent

from .models import Delivery, DeliveryEvent


User = get_user_model()


def _can_assign(actor):
    if (
        not actor
        or not actor.is_authenticated
        or not actor.is_active
        or not actor.is_staff_member
    ):
        return False

    return actor.has_perm_code("orders.dispatch")


def _validate_rider(rider):
    if not rider.is_active:
        raise ValidationError("This rider account is inactive.")

    if not rider.is_staff_member:
        raise ValidationError("The selected account is not a staff account.")

    if not rider.roles.filter(name="Rider").exists():
        raise ValidationError(
            "The selected staff member does not have the Rider role."
        )

    if not rider.has_perm_code("delivery.view_assigned"):
        raise ValidationError(
            "This account does not have rider delivery permissions."
        )


@transaction.atomic
def assign_rider(*, order_id, rider_id, actor, request=None):
    """
    Assign or reassign an eligible rider to an order ready for dispatch.
    All changes and history entries are saved atomically.
    """
    if not _can_assign(actor):
        raise PermissionDenied(
            "You do not have permission to assign delivery riders."
        )

    order = Order.objects.select_for_update().get(pk=order_id)

    if order.status != Order.READY:
        raise ValidationError(
            "A rider can only be assigned after the order is ready for dispatch."
        )

    if order.is_collection:
        raise ValidationError(
            "Shop collection orders cannot be assigned to riders."
        )

    rider = User.objects.select_for_update().get(pk=rider_id)
    _validate_rider(rider)

    delivery = (
        Delivery.objects.select_for_update()
        .filter(order=order)
        .first()
    )

    if delivery is None:
        delivery = Delivery.objects.create(
            order=order,
            rider=rider,
            assigned_by=actor,
            status=Delivery.Status.ASSIGNED,
        )

        event_type = DeliveryEvent.EventType.ASSIGNED
        note = f"Delivery assigned to {rider.full_name or rider.email}."

    else:
        if delivery.status != Delivery.Status.ASSIGNED:
            raise ValidationError(
                "This delivery has already been dispatched or closed. "
                "It cannot be reassigned through this operation."
            )

        if delivery.rider_id == rider.pk:
            return delivery

        previous_rider = delivery.rider

        delivery.rider = rider
        delivery.assigned_by = actor
        delivery.save(
            update_fields=["rider", "assigned_by", "updated_at"]
        )

        event_type = DeliveryEvent.EventType.REASSIGNED
        note = (
            f"Reassigned from "
            f"{previous_rider.full_name or previous_rider.email} "
            f"to {rider.full_name or rider.email}."
        )

    DeliveryEvent.objects.create(
        delivery=delivery,
        event_type=event_type,
        rider=rider,
        actor=actor,
        note=note,
    )

    audit(
        request,
        "delivery.rider_assigned",
        delivery,
        user=actor,
        order=order.number,
        rider=rider.email,
    )

    return delivery


@transaction.atomic
def update_delivery_progress(*, delivery_id, rider, new_status, request=None):
    """
    Allow a rider to update only their own delivery.

    Delivery progress:
    ASSIGNED -> DISPATCHED -> IN_TRANSIT -> CUSTOMER_RECEIVED

    The matching Order status and customer-visible order timeline
    are updated in the same database transaction.
    """

    if (
        not rider
        or not rider.is_authenticated
        or not rider.is_active
        or not rider.is_staff_member
    ):
        raise PermissionDenied("An active staff account is required.")

    if not rider.has_perm_code("delivery.update_progress"):
        raise PermissionDenied(
            "You do not have permission to update delivery progress."
        )

    delivery = (
        Delivery.objects.select_for_update()
        .filter(pk=delivery_id, rider=rider)
        .first()
    )

    if delivery is None:
        raise PermissionDenied(
            "This delivery is not assigned to your account."
        )

    order = Order.objects.select_for_update().get(
        pk=delivery.order_id
    )

    progress_steps = {
        Delivery.Status.ASSIGNED: {
            "next": Delivery.Status.DISPATCHED,
            "order_from": Order.READY,
            "order_to": Order.DISPATCHED,
            "event": DeliveryEvent.EventType.DISPATCHED,
            "note": "Rider dispatched the order.",
        },
        Delivery.Status.DISPATCHED: {
            "next": Delivery.Status.IN_TRANSIT,
            "order_from": Order.DISPATCHED,
            "order_to": Order.IN_TRANSIT,
            "event": DeliveryEvent.EventType.IN_TRANSIT,
            "note": "Rider started the delivery journey.",
        },
        Delivery.Status.IN_TRANSIT: {
            "next": Delivery.Status.CUSTOMER_RECEIVED,
            "order_from": Order.IN_TRANSIT,
            "order_to": Order.DELIVERED,
            "event": DeliveryEvent.EventType.CUSTOMER_RECEIVED,
            "note": "Rider confirmed that the customer received the order.",
        },
    }

    step = progress_steps.get(delivery.status)

    if not step or new_status != step["next"]:
        raise ValidationError(
            "This delivery progress update is not allowed. "
            "Please follow the delivery steps in order."
        )

    if order.status != step["order_from"]:
        raise ValidationError(
            "The order status does not match this delivery step. "
            "Please contact the administrator."
        )

    old_delivery_status = delivery.status

    delivery.status = new_status
    update_fields = ["status", "updated_at"]

    if new_status == Delivery.Status.DISPATCHED:
        delivery.dispatched_at = timezone.now()
        update_fields.append("dispatched_at")

    elif new_status == Delivery.Status.CUSTOMER_RECEIVED:
        delivery.customer_received_at = timezone.now()
        update_fields.append("customer_received_at")

    delivery.save(update_fields=update_fields)

    order.status = step["order_to"]
    order.save(update_fields=["status", "updated_at"])

    DeliveryEvent.objects.create(
        delivery=delivery,
        event_type=step["event"],
        rider=rider,
        actor=rider,
        note=step["note"],
    )

    OrderEvent.objects.create(
        order=order,
        status=order.status,
        note=step["note"],
        user=rider,
        is_public=True,
    )

    audit(
        request,
        "delivery.progress_updated",
        delivery,
        user=rider,
        order=order.number,
        old=old_delivery_status,
        new=new_status,
    )

    if new_status == Delivery.Status.CUSTOMER_RECEIVED:
        title = "Order delivered"
        message = (
            f"Your order {order.number} has been marked as delivered. "
            "Thank you for shopping with FLO BEAUTY."
        )

        transaction.on_commit(
            lambda: notify(
                order.user,
                title,
                message,
                link=f"/account/orders/{order.number}/",
                email=(
                    order.customer_email or None
                    if not order.user
                    else None
                ),
            )
        )

    return delivery
