import json
from decimal import Decimal
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import override_settings

from apps.orders.models import Order
from apps.payments import mpesa
from apps.payments.models import LedgerEntry, Payment
from apps.payments.services import handle_callback, initiate_mpesa, reconcile_pending, refund_order

from .helpers import Base

MP = {"ENVIRONMENT": "sandbox", "CONSUMER_KEY": "k", "CONSUMER_SECRET": "s", "SHORTCODE": "174379", "PASSKEY": "p",
      "CALLBACK_URL": "https://x.test/payments/mpesa/callback/sek/", "CALLBACK_SECRET": "sek", "TRANSACTION_TYPE": "CustomerPayBillOnline"}
PUSH = {"ResponseCode": "0", "CheckoutRequestID": "ws_CO_1", "MerchantRequestID": "mr1"}


def cb(checkout="ws_CO_1", code=0, amount=2000, receipt="QWE123ABC"):
    body = {"MerchantRequestID": "mr1", "CheckoutRequestID": checkout, "ResultCode": code,
            "ResultDesc": "ok" if code == 0 else "Request cancelled by user"}
    if code == 0:
        body["CallbackMetadata"] = {"Item": [{"Name": "Amount", "Value": amount}, {"Name": "MpesaReceiptNumber", "Value": receipt},
                                             {"Name": "PhoneNumber", "Value": 254712345678}]}
    return {"Body": {"stkCallback": body}}


@override_settings(MPESA=MP)
class PaymentTests(Base):
    def setUp(self):
        super().setUp()
        self.p, self.v = self.make_product(stock=10)
        self.add_to_cart(self.v, 2)
        self.place_order()
        self.order = Order.objects.get()
        self.stk = mock.patch("apps.payments.mpesa.stk_push", return_value=PUSH)
        self.query = mock.patch("apps.payments.mpesa.stk_query", return_value={"ResultCode": 0})
        self.stk.start(); self.query.start()
        self.addCleanup(self.stk.stop); self.addCleanup(self.query.stop)

    def pay(self):
        return initiate_mpesa(self.order.pk, "+254712345678")

    def test_initiate_creates_pending_payment_only(self):
        pay = self.pay()
        self.order.refresh_from_db()
        self.assertEqual((pay.status, pay.amount, pay.checkout_request_id), ("pending", Decimal("2000.00"), "ws_CO_1"))
        self.assertEqual((self.order.payment_status, self.order.status), ("pending", "new"))   # NOT paid by asking
        self.assertEqual(LedgerEntry.objects.count(), 0)

    def test_success_page_alone_never_marks_paid(self):
        self.pay()
        r = self.client.get(f"/payments/pay/{self.order.number}/")
        self.assertEqual(r.status_code, 200)
        self.order.refresh_from_db()
        self.assertNotEqual(self.order.payment_status, "paid")

    def test_successful_callback_confirms_order_and_writes_ledger(self):
        self.pay()
        r = self.client.post("/payments/mpesa/callback/sek/", json.dumps(cb()), content_type="application/json")
        self.assertEqual(r.json()["ResultCode"], 0)
        self.order.refresh_from_db()
        self.assertEqual((self.order.payment_status, self.order.status, self.order.amount_paid), ("paid", "confirmed", Decimal("2000.00")))
        e = LedgerEntry.objects.get()
        self.assertEqual((e.amount, e.reference, e.entry_type), (Decimal("2000.00"), "QWE123ABC", "payment"))
        self.assertEqual(Payment.objects.get().status, "success")

    def test_duplicate_callbacks_are_harmless(self):
        self.pay()
        for _ in range(4):
            self.client.post("/payments/mpesa/callback/sek/", json.dumps(cb()), content_type="application/json")
        self.order.refresh_from_db()
        self.assertEqual(LedgerEntry.objects.count(), 1)
        self.assertEqual(self.order.amount_paid, Decimal("2000.00"))
        self.assertEqual(self.order.events.filter(status="confirmed").count(), 1)
        self.v.refresh_from_db()
        self.assertEqual(self.v.stock_qty, 8)    # stock not reduced again

    def test_failed_callback_keeps_order_unpaid_and_allows_retry(self):
        self.pay()
        self.client.post("/payments/mpesa/callback/sek/", json.dumps(cb(code=1032)), content_type="application/json")
        self.order.refresh_from_db()
        self.assertEqual((self.order.payment_status, self.order.status), ("failed", "new"))
        self.assertEqual(Payment.objects.get().status, "failed")
        self.assertEqual(LedgerEntry.objects.count(), 0)
        with mock.patch("apps.payments.mpesa.stk_push", return_value={**PUSH, "CheckoutRequestID": "ws_CO_2"}):
            initiate_mpesa(self.order.pk, "+254712345678")
        self.assertEqual(Payment.objects.count(), 2)

    def test_wrong_secret_rejected(self):
        self.pay()
        r = self.client.post("/payments/mpesa/callback/wrong/", json.dumps(cb()), content_type="application/json")
        self.assertEqual(r.status_code, 404)
        self.order.refresh_from_db()
        self.assertNotEqual(self.order.payment_status, "paid")

    def test_callback_not_trusted_unless_safaricom_confirms(self):
        self.pay()
        with mock.patch("apps.payments.mpesa.stk_query", return_value={"ResultCode": 1032, "ResultDesc": "cancelled"}):
            handle_callback(cb())
        self.order.refresh_from_db()
        self.assertNotEqual(self.order.payment_status, "paid")
        self.assertEqual(LedgerEntry.objects.count(), 0)

    def test_unverifiable_callback_finished_by_reconciliation(self):
        self.pay()
        with mock.patch("apps.payments.mpesa.stk_query", side_effect=mpesa.MpesaError("down")):
            handle_callback(cb())
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "pending")
        Payment.objects.update(created_at=Payment.objects.get().created_at.replace(year=2020))
        Payment.objects.update(created_at=__import__("django").utils.timezone.now() - __import__("datetime").timedelta(minutes=5))
        self.assertEqual(reconcile_pending(), 1)
        self.order.refresh_from_db()
        self.assertEqual((self.order.payment_status, self.order.status), ("paid", "confirmed"))
        self.assertEqual(LedgerEntry.objects.get().reference, "QWE123ABC")

    def test_reconcile_marks_failed(self):
        self.pay()
        Payment.objects.update(created_at=__import__("django").utils.timezone.now() - __import__("datetime").timedelta(minutes=5))
        with mock.patch("apps.payments.mpesa.stk_query", return_value={"ResultCode": 1037, "ResultDesc": "timeout"}):
            reconcile_pending()
        self.assertEqual(Payment.objects.get().status, "failed")

    def test_underpayment_does_not_mark_paid(self):
        self.pay()
        handle_callback(cb(amount=500))
        self.order.refresh_from_db()
        self.assertEqual((self.order.payment_status, self.order.status, self.order.amount_paid), ("unpaid", "new", Decimal("500.00")))
        self.assertEqual(self.order.balance, Decimal("1500.00"))

    def test_manual_payment_submission_and_phone_validation(self):
        data = {"amount": "2000", "phone": "123", "reference": "INVALID123"}
        r = self.client.post(f"/payments/pay/{self.order.number}/", data, follow=True)
        self.assertContains(r, "valid Kenyan mobile number")

        data["phone"] = "0712345678"
        data["reference"] = "QWE123"
        r = self.client.post(f"/payments/pay/{self.order.number}/", data, follow=True)
        self.assertContains(r, "Your M-Pesa payment details have been submitted")
        self.assertContains(r, "pending until the shop verifies it")

        r = self.client.post(f"/payments/pay/{self.order.number}/", data, follow=True)
        self.assertContains(r, "previous payment submission is awaiting verification")

    def test_stranger_cannot_pay_or_poll_someone_elses_order(self):
        from django.test import Client
        self.assertEqual(Client().get(f"/payments/status/{self.order.number}/").status_code, 404)
        self.assertEqual(Client().post(f"/payments/pay/{self.order.number}/", {"phone": "0712345678"}).status_code, 404)

    def test_ledger_is_append_only(self):
        self.pay(); handle_callback(cb())
        e = LedgerEntry.objects.get()
        with self.assertRaises(PermissionError):
            e.delete()
        e.amount = 1
        with self.assertRaises(PermissionError):
            e.save()

    def test_refund_recorded_as_negative_entry(self):
        self.pay(); handle_callback(cb())
        boss = self.make_staff(super_admin=True)
        refund_order(self.order.pk, 500, boss, "damaged")
        self.order.refresh_from_db()
        self.assertEqual(self.order.amount_paid, Decimal("1500.00"))
        self.assertEqual(LedgerEntry.objects.filter(entry_type="refund").get().amount, Decimal("-500.00"))
        with self.assertRaises(ValidationError):
            refund_order(self.order.pk, 99999, boss, "too much")

    def test_manual_payment_needs_permission_and_unique_reference(self):
        sales = self.make_staff("s@example.com", roles=["Sales Staff"])
        packer = self.make_staff("p@example.com", roles=["Packing Staff"])
        self.login_staff(packer)
        self.client.post(f"/dashboard/orders/{self.order.number}/action/", {"action": "manual_payment", "amount": "2000", "method": "cash", "reference": "R1"})
        self.assertEqual(LedgerEntry.objects.count(), 0)
        self.login_staff(sales)
        self.client.post(f"/dashboard/orders/{self.order.number}/action/", {"action": "manual_payment", "amount": "2000", "method": "cash", "reference": "R1"})
        self.assertEqual(LedgerEntry.objects.count(), 1)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "paid")

    def test_not_configured_is_reported_honestly(self):
        with override_settings(MPESA={**MP, "CONSUMER_KEY": ""}):
            self.assertFalse(mpesa.configured())
            r = self.client.get(f"/payments/pay/{self.order.number}/")
            self.assertContains(r, "Send Money")
            self.assertContains(r, "0716 342 344")
            with self.assertRaises(mpesa.MpesaNotConfigured):
                mpesa._cfg()
