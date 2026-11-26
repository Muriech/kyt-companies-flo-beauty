import logging
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.services import notify
from apps.core.utils import audit
from apps.orders.models import Order
from apps.ambassadors.services import sync_commission
from apps.orders.services import add_event, confirm_after_payment

from . import mpesa
from .models import CustomerPaymentSubmission, LedgerEntry, Payment

log = logging.getLogger(__name__)


def initiate_mpesa(order_id, phone):
    """Send the STK prompt. Returns the Payment. Raises mpesa.MpesaError / ValidationError (safe messages)."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if not order.can_pay_now:
            raise ValidationError("This order cannot be paid for right now.")
        if order.balance <= 0:
            raise ValidationError("This order is already paid.")
        if order.payments.filter(status=Payment.PENDING, created_at__gt=timezone.now() - timedelta(seconds=90)).exists():
            raise ValidationError("A payment prompt was just sent. Check your phone, or wait a minute to try again.")
        payment = Payment.objects.create(order=order, amount=order.balance, phone=phone)
        order.payment_status = Order.PENDING
        order.save(update_fields=["payment_status", "updated_at"])
    try:
        data = mpesa.stk_push(phone, int(payment.amount), order.number, "FLO Beauty")
    except mpesa.MpesaError:
        _fail(payment.pk, "Could not send prompt")
        raise
    Payment.objects.filter(pk=payment.pk).update(
        checkout_request_id=data["CheckoutRequestID"], merchant_request_id=data.get("MerchantRequestID", ""))
    audit(None, "payment.initiated", payment, who="customer", order=order.number)
    payment.refresh_from_db()
    return payment


def _fail(payment_id, desc, code=None, raw=None):
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(pk=payment_id)
        if p.status != Payment.PENDING:
            return p
        p.status, p.result_desc, p.result_code = Payment.FAILED, desc[:250], code
        if raw is not None:
            p.raw_callback = raw
        p.save()
        order = Order.objects.select_for_update().get(pk=p.order_id)
        if order.payment_status != Order.PAID:
            order.payment_status = Order.FAILED if order.amount_paid <= 0 else Order.UNPAID
            order.save(update_fields=["payment_status", "updated_at"])
        add_event(order, "", f"M-Pesa payment failed: {desc[:120]}", public=True)
        audit(None, "payment.failed", p, who="mpesa", desc=desc[:120])
    return p


@transaction.atomic
def _succeed(payment_id, amount, receipt, raw=None):
    """Idempotent: a second call for the same payment changes nothing."""
    p = Payment.objects.select_for_update().get(pk=payment_id)
    if p.status == Payment.SUCCESS:
        return p, False
    order = Order.objects.select_for_update().get(pk=p.order_id)
    amount = Decimal(amount)
    p.status, p.result_code, p.result_desc = Payment.SUCCESS, 0, "Success"
    p.callback_amount = amount
    if receipt:
        p.mpesa_receipt = receipt
    if raw is not None:
        p.raw_callback = raw
    p.save()
    LedgerEntry.objects.create(order=order, payment=p, entry_type=LedgerEntry.PAYMENT, amount=amount, method="mpesa",
                               reference=receipt or "", note="M-Pesa STK payment")
    order.amount_paid += amount
    if order.amount_paid >= order.total:
        order.payment_status = Order.PAID
        order.save(update_fields=["amount_paid", "payment_status", "updated_at"])
        if order.status == Order.CANCELLED:
            _alert_staff(order, "was paid after it was cancelled. Refund the customer or reinstate the order.")
        else:
            confirm_after_payment(order, f"M-Pesa payment confirmed ({receipt or 'verified'})")
    else:
        order.payment_status = Order.UNPAID
        order.save(update_fields=["amount_paid", "payment_status", "updated_at"])
        add_event(order, "", f"Partial payment of KES {amount:,.2f} received; balance KES {order.balance:,.2f}")
        _alert_staff(order, f"received only KES {amount:,.2f} of KES {order.total:,.2f}.")
    audit(None, "payment.succeeded", p, who="mpesa", amount=amount, receipt=receipt or "")
    return p, True


def _alert_staff(order, text):
    from django.contrib.auth import get_user_model
    for u in get_user_model().objects.filter(is_staff_member=True, is_active=True):
        if u.has_perm_code("orders.refund") or u.has_perm_code("orders.confirm_payment"):
            notify(u, "Payment needs attention", f"Order {order.number} {text}", link=f"/dashboard/orders/{order.number}/", email=False)


def alert_customer_payment_submission(submission_id):
    """Notify authorised staff that a customer submitted M-Pesa details for verification."""
    try:
        submission = (
            CustomerPaymentSubmission.objects
            .select_related("order")
            .get(pk=submission_id)
        )

        from django.contrib.auth import get_user_model

        staff = get_user_model().objects.filter(
            is_staff_member=True,
            is_active=True,
        )

        message = (
            f"AWAITING VERIFICATION - Order {submission.order.number}. "
            f"Amount: KES {submission.amount:,.2f}. "
            f"M-Pesa transaction code: {submission.reference}. "
            f"Customer phone: {submission.phone}. "
            "Check the recipient M-Pesa account before approving. "
            "The order has NOT been marked as paid."
        )

        for user in staff:
            if user.has_perm_code("orders.confirm_payment"):
                try:
                    notify(
                        user,
                        "M-Pesa payment awaiting verification",
                        message,
                        link=f"/dashboard/orders/{submission.order.number}/",
                        email=False,
                    )
                except Exception:
                    log.exception(
                        "Could not notify staff user %s about submission %s",
                        user.pk,
                        submission.pk,
                    )

    except Exception:
        log.exception(
            "Could not process staff notification for payment submission %s",
            submission_id,
        )


def handle_callback(payload: dict):
    """Process an M-Pesa STK callback body. Safe to call many times with the same data."""
    cb = (payload.get("Body") or {}).get("stkCallback") or {}
    checkout_id = cb.get("CheckoutRequestID")
    if not checkout_id:
        raise ValidationError("Malformed callback")
    payment = Payment.objects.filter(checkout_request_id=checkout_id).first()
    if payment is None:
        log.warning("Callback for unknown CheckoutRequestID %s", checkout_id)
        return None
    if payment.status != Payment.PENDING:
        return payment  # duplicate callback: nothing to do
    code = int(cb.get("ResultCode", -1))
    if code != 0:
        return _fail(payment.pk, cb.get("ResultDesc", "Payment not completed"), code, payload)
    meta = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
    amount, receipt = meta.get("Amount"), meta.get("MpesaReceiptNumber")
    if amount is None or not receipt:
        log.error("Success callback without amount/receipt for %s", checkout_id)
        return payment
    Payment.objects.filter(pk=payment.pk).update(callback_amount=Decimal(str(amount)), raw_callback=payload,
                                                 mpesa_receipt=receipt if not Payment.objects.filter(mpesa_receipt=receipt).exists() else None)
    # Never trust the callback alone: ask Safaricom directly before marking the order paid.
    try:
        verified = mpesa.stk_query(checkout_id)
    except mpesa.MpesaError:
        verified = None
    if verified is None:
        log.info("Could not verify %s yet; reconciliation will finish it", checkout_id)
        return payment
    if verified["ResultCode"] != 0:
        return _fail(payment.pk, verified.get("ResultDesc", "Not completed"), verified["ResultCode"], payload)
    try:
        p, _ = _succeed(payment.pk, amount, receipt, payload)
    except IntegrityError:
        log.exception("Duplicate receipt %s", receipt)
        p = Payment.objects.get(pk=payment.pk)
    return p


def reconcile_pending(min_age_seconds=60, max_age_hours=24):
    """Ask Safaricom about payments that never got a (verified) callback."""
    now = timezone.now()
    qs = Payment.objects.filter(status=Payment.PENDING, checkout_request_id__isnull=False,
                                created_at__lt=now - timedelta(seconds=min_age_seconds),
                                created_at__gt=now - timedelta(hours=max_age_hours))
    done = 0
    for p in qs:
        try:
            res = mpesa.stk_query(p.checkout_request_id)
        except mpesa.MpesaError:
            continue
        if res is None:
            continue
        if res["ResultCode"] == 0:
            amount = p.callback_amount if p.callback_amount is not None else p.amount
            _succeed(p.pk, amount, p.mpesa_receipt, p.raw_callback)
        else:
            _fail(p.pk, res.get("ResultDesc", "Payment not completed"), res["ResultCode"])
        done += 1
    return done


@transaction.atomic
def record_manual_payment(order_id, amount, method, reference, user, request=None):
    """Staff records money received outside the website (till, bank transfer, cash at shop)."""
    order = Order.objects.select_for_update().get(pk=order_id)
    amount = Decimal(amount)
    if amount <= 0:
        raise ValidationError("Amount must be more than zero.")
    if not reference.strip():
        raise ValidationError("Enter the receipt / transaction reference.")
    try:
        with transaction.atomic():
            LedgerEntry.objects.create(order=order, entry_type=LedgerEntry.PAYMENT, amount=amount, method=method,
                                       reference=reference.strip(), note="Recorded by staff", created_by=user)
    except IntegrityError:
        raise ValidationError("That reference was already recorded.")
    order.amount_paid += amount
    if order.amount_paid >= order.total:
        order.payment_status = Order.PAID
        order.save(update_fields=["amount_paid", "payment_status", "updated_at"])
        confirm_after_payment(order, f"Payment recorded by staff ({method})")
    else:
        order.save(update_fields=["amount_paid", "updated_at"])
        add_event(order, "", f"Partial payment of KES {amount:,.2f} recorded", user=user)
    audit(request, "payment.manual", order, user=user, amount=amount, method=method, reference=reference)
    return order


@transaction.atomic
def refund_order(order_id, amount, user, reason, request=None):
    """Records a refund in the ledger. The money itself is sent back by you (M-Pesa/bank); this keeps the books right."""
    order = Order.objects.select_for_update().get(pk=order_id)
    amount = Decimal(amount)
    if amount <= 0 or amount > order.amount_paid:
        raise ValidationError(f"Refund must be between 0 and the amount paid (KES {order.amount_paid:,.2f}).")
    if not reason.strip():
        raise ValidationError("Please give a reason for the refund.")
    LedgerEntry.objects.create(order=order, entry_type=LedgerEntry.REFUND, amount=-amount, method="refund",
                               note=reason.strip()[:250], created_by=user)
    order.amount_paid -= amount
    if order.amount_paid == 0:
        order.payment_status = Order.REFUNDED
    order.save(update_fields=["amount_paid", "payment_status", "updated_at"])
    sync_commission(order)
    add_event(order, "", f"Refund of KES {amount:,.2f} recorded", user=user, public=False)
    audit(request, "payment.refund", order, user=user, amount=amount, reason=reason)
    return order

@transaction.atomic
def approve_customer_payment_submission(submission_id, user, request=None, note=""):
    """Approve a customer-submitted M-Pesa transaction after staff verifies it."""
    submission = CustomerPaymentSubmission.objects.select_for_update().get(
        pk=submission_id
    )

    if submission.status != CustomerPaymentSubmission.PENDING:
        raise ValidationError("This payment submission has already been reviewed.")

    order = Order.objects.select_for_update().get(pk=submission.order_id)

    if submission.amount <= 0:
        raise ValidationError("The submitted amount must be greater than zero.")

    if submission.amount > order.balance:
        raise ValidationError(
            f"The submitted amount exceeds the outstanding balance "
            f"of KES {order.balance:,.2f}."
        )

    try:
        with transaction.atomic():
            LedgerEntry.objects.create(
                order=order,
                entry_type=LedgerEntry.PAYMENT,
                amount=submission.amount,
                method="mpesa",
                reference=submission.reference,
                note="Customer M-Pesa payment verified by staff",
                created_by=user,
            )
    except IntegrityError:
        raise ValidationError(
            "This M-Pesa transaction reference has already been recorded."
        )

    submission.status = CustomerPaymentSubmission.APPROVED
    submission.reviewed_at = timezone.now()
    submission.reviewed_by = user
    submission.review_note = (note or "Payment verified and approved")[:250]
    submission.save(
        update_fields=[
            "status",
            "reviewed_at",
            "reviewed_by",
            "review_note",
        ]
    )

    order.amount_paid += submission.amount

    if order.amount_paid >= order.total:
        order.payment_status = Order.PAID
        order.save(
            update_fields=["amount_paid", "payment_status", "updated_at"]
        )
        confirm_after_payment(order, "Customer M-Pesa payment verified")
    else:
        order.save(update_fields=["amount_paid", "updated_at"])
        add_event(
            order,
            "",
            f"Verified partial M-Pesa payment of KES {submission.amount:,.2f}",
            user=user,
        )

    audit(
        request,
        "payment.customer_submission_approved",
        order,
        user=user,
        amount=submission.amount,
        reference=submission.reference,
    )

    customer = order.user
    if customer:
        transaction.on_commit(
            lambda: notify(
                user=customer,
                title="M-Pesa payment approved",
                message=(
                    f"Your payment of KES {submission.amount:,.2f} "
                    f"for order {order.number} has been verified."
                ),
                email=False,
            )
        )

    return order


@transaction.atomic
def reject_customer_payment_submission(
    submission_id, user, reason, request=None
):
    """Reject an unverified customer payment submission without recording a refund."""
    submission = CustomerPaymentSubmission.objects.select_for_update().get(
        pk=submission_id
    )

    if submission.status != CustomerPaymentSubmission.PENDING:
        raise ValidationError("This payment submission has already been reviewed.")

    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Please provide a reason for rejecting this submission.")

    if len(reason) > 250:
        raise ValidationError("The rejection reason cannot exceed 250 characters.")

    order = Order.objects.select_for_update().get(pk=submission.order_id)

    submission.status = CustomerPaymentSubmission.REJECTED
    submission.reviewed_at = timezone.now()
    submission.reviewed_by = user
    submission.review_note = reason
    submission.save(
        update_fields=[
            "status",
            "reviewed_at",
            "reviewed_by",
            "review_note",
        ]
    )

    add_event(
        order,
        "",
        f"Customer M-Pesa payment submission rejected: {reason}",
        user=user,
    )

    audit(
        request,
        "payment.customer_submission_rejected",
        order,
        user=user,
        reference=submission.reference,
        reason=reason,
    )

    customer = order.user
    if customer:
        transaction.on_commit(
            lambda: notify(
                user=customer,
                title="M-Pesa payment submission rejected",
                message=(
                    f"Your submitted payment for order {order.number} "
                    f"was not approved. Reason: {reason}"
                ),
                email=False,
            )
        )

    return order
