from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.core.utils import audit

from .models import Ambassador, Commission, Payout

REF_KEY = "ref"


def capture_ref(request, slug):
    """Remember who sent this visitor (only approved ambassadors count)."""
    if slug and Ambassador.objects.filter(slug=slug, status=Ambassador.APPROVED).exists():
        request.session[REF_KEY] = slug


def ambassador_for_session(session, buyer=None):
    slug = session.get(REF_KEY)
    if not slug:
        return None
    amb = Ambassador.objects.filter(slug=slug, status=Ambassador.APPROVED).select_related("user").first()
    if amb is None or (buyer is not None and getattr(buyer, "pk", None) == amb.user_id):
        return None  # no commission on your own purchases
    return amb


def create_commission(order, amb):
    base = order.subtotal - order.discount
    amount = (base * amb.commission_percent / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return Commission.objects.create(ambassador=amb, order=order, base_amount=base, percent=amb.commission_percent, amount=amount)


def sync_commission(order):
    """Keep the commission in step with the order. Called whenever an order changes."""
    c = getattr(order, "commission", None) if order.ambassador_id else None
    if c is None:
        return
    if order.status == "cancelled" or order.payment_status == "refunded":
        new = Commission.CANCELLED
    elif order.status in ("delivered", "completed") and order.payment_status == "paid":
        new = Commission.EARNED
    else:
        new = Commission.PENDING
    if new != c.status and c.status != Commission.CANCELLED:
        c.status = new
        c.save(update_fields=["status", "updated_at"])


@transaction.atomic
def record_payout(ambassador_id, amount, method, reference, user, request=None):
    amb = Ambassador.objects.select_for_update().get(pk=ambassador_id)
    amount = Decimal(amount)
    if not reference.strip():
        raise ValidationError("Enter the M-Pesa/bank reference of the payment you sent.")
    if amount <= 0 or amount > amb.totals()["balance"]:
        raise ValidationError(f"Payout must be more than 0 and at most the balance owed (KES {amb.totals()['balance']:,.2f}).")
    p = Payout.objects.create(ambassador=amb, amount=amount, method=method, reference=reference.strip(), created_by=user)
    audit(request, "ambassador.payout", amb, user=user, amount=amount, reference=reference)
    return p
