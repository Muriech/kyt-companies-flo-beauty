from apps.payments.models import LedgerEntry

from .models import Order as O

GROUPS = [
    ("Order placed", [O.NEW]),
    ("Payment confirmed", None),
    ("Order confirmed", [O.CONFIRMED]),
    ("Picking", [O.ASSIGNED, O.PICKING, O.PICKING_VERIFIED]),
    ("Packing", [O.PACKAGING, O.PACKED, O.FINAL_VERIFICATION]),
    ("Ready for dispatch", [O.READY]),
    ("Dispatched", [O.DISPATCHED]),
    ("In transit", [O.IN_TRANSIT]),
    ("Delivered", [O.DELIVERED, O.COMPLETED]),
]


def tracking_steps(order):
    events = [e for e in order.events.all() if e.is_public and e.status]
    first_pay = LedgerEntry.objects.filter(order=order, entry_type="payment").order_by("created_at").first()
    steps = []
    for label, statuses in GROUPS:
        if statuses is None:
            at = first_pay.created_at if (first_pay and order.payment_status == O.PAID) else None
        else:
            at = next((e.created_at for e in events if e.status in statuses), None)
        if order.is_collection and label in ("Dispatched", "In transit"):
            continue
        steps.append({"label": label if not (order.is_collection and label == "Delivered") else "Collected", "at": at, "done": at is not None})
    return steps
