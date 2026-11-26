
import json
import logging

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import (
    Http404,
    HttpResponseBadRequest,
    JsonResponse,
)
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.core.utils import normalize_phone, ratelimit
from apps.orders.access import order_for_request

from . import mpesa
from .forms import CustomerPaymentSubmissionForm
from .models import CustomerPaymentSubmission
from .services import alert_customer_payment_submission, handle_callback

log = logging.getLogger(__name__)


@ratelimit("pay", limit=10, window=300)
def pay(request, number):
    order = order_for_request(request, number)

    if request.method == "POST":
        with transaction.atomic():
            locked_order = (
                order.__class__.objects
                .select_for_update()
                .get(pk=order.pk)
            )

            pending_submission = CustomerPaymentSubmission.objects.filter(
                order=locked_order,
                status=CustomerPaymentSubmission.PENDING,
            ).first()

            if pending_submission:
                messages.info(
                    request,
                    "Your previous payment submission is awaiting verification. "
                    "Please wait for the shop to review it.",
                )
                return redirect("payments:pay", number=number)

            if not locked_order.can_pay_now or locked_order.balance <= 0:
                messages.error(
                    request,
                    "This order is not currently eligible for another payment submission.",
                )
                return redirect("payments:pay", number=number)

            form = CustomerPaymentSubmissionForm(
                request.POST,
                balance=locked_order.balance,
            )

            if form.is_valid():
                normalized_phone = normalize_phone(
                    form.cleaned_data["phone"]
                )

                if not normalized_phone:
                    form.add_error(
                        "phone",
                        "Enter a valid Kenyan mobile number.",
                    )
                else:
                    submission = CustomerPaymentSubmission.objects.create(
                        order=locked_order,
                        amount=form.cleaned_data["amount"],
                        phone=normalized_phone,
                        reference=form.cleaned_data["reference"],
                    )

                    transaction.on_commit(
                        lambda submission_id=submission.pk:
                            alert_customer_payment_submission(submission_id)
                    )

                    messages.success(
                        request,
                        "Your M-Pesa payment details have been submitted. "
                        "Your payment will remain pending until the shop verifies it.",
                    )
                    return redirect("payments:pay", number=number)

            order = locked_order

    else:
        form = CustomerPaymentSubmissionForm(
            initial={"phone": order.customer_phone},
            balance=order.balance,
        )

    pending_submission = CustomerPaymentSubmission.objects.filter(
        order=order,
        status=CustomerPaymentSubmission.PENDING,
    ).first()

    return render(
        request,
        "orders/pay.html",
        {
            "order": order,
            "form": form,
            "pending_submission": pending_submission,
            "mpesa_number": "0716 342 344",
        },
    )


@require_GET
def status(request, number):
    order = order_for_request(request, number)
    return JsonResponse({
        "payment_status": order.payment_status,
        "status": order.status,
        "payment_label": order.get_payment_status_display(),
    })


@csrf_exempt
@require_POST
def mpesa_callback(request, secret):
    expected = settings.MPESA.get("CALLBACK_SECRET")

    if not expected or not constant_time_compare(secret, expected):
        raise Http404

    try:
        payload = json.loads(request.body.decode("utf-8"))
        handle_callback(payload)
    except (ValueError, ValidationError):
        return HttpResponseBadRequest("bad request")
    except Exception:
        log.exception(
            "Callback processing error"
        )  # Reconciliation can recover failed processing.

    return JsonResponse({
        "ResultCode": 0,
        "ResultDesc": "Accepted",
    })
