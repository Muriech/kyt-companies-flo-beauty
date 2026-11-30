import os
import time
from datetime import timedelta

from django.core import mail
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import StaffOTP

from .helpers import Base


def code_from_mail():
    return mail.outbox[-1].body.split("code is ")[1][:6]


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
)
class StaffLoginTests(Base):
    def setUp(self):
        super().setUp()
        self.staff = self.make_staff("staff@example.com", super_admin=True)

        previous_admin_email = os.environ.get("FLO_ADMIN_EMAIL")
        os.environ["FLO_ADMIN_EMAIL"] = self.staff.email

        def restore_admin_email():
            if previous_admin_email is None:
                os.environ.pop("FLO_ADMIN_EMAIL", None)
            else:
                os.environ["FLO_ADMIN_EMAIL"] = previous_admin_email

        self.addCleanup(restore_admin_email)

    def step1(self, email=None, pw="Str0ngPass!"):
        email = email or self.staff.email

        identity = self.client.post(
            "/staff/identify/",
            {"identifier": email},
        )

        if identity.status_code != 302:
            return identity

        return self.client.post(
            "/staff/login/",
            {"identifier": email, "password": pw},
        )

    def test_otp_login_flow(self):
        r = self.step1("boss@example.com" if False else self.staff.email)
        self.assertRedirects(r, "/staff/verify/")
        self.assertNotIn("_auth_user_id", self.client.session)  # password alone is not enough
        self.assertEqual(len(mail.outbox), 1)
        r = self.client.post("/staff/verify/", {"code": code_from_mail()})
        self.assertRedirects(r, "/dashboard/")
        self.assertEqual(self.client.get("/dashboard/").status_code, 200)

    def test_otp_not_stored_in_plain_text(self):
        self.step1(self.staff.email)
        self.assertNotIn(code_from_mail(), StaffOTP.objects.get().code_hash)

    def test_wrong_password_and_customer_blocked(self):
        self.assertContains(self.step1(self.staff.email, "nope"), "Wrong email or password")
        self.make_customer()
        self.assertContains(self.step1("amina@example.com", "Str0ngPass!"), "Staff account not found")
        self.assertEqual(len(mail.outbox), 0)

    def test_wrong_code_attempt_limit(self):
        self.step1(self.staff.email)
        good = code_from_mail()
        bad = "000000" if good != "000000" else "111111"
        for _ in range(5):
            self.client.post("/staff/verify/", {"code": bad})
        r = self.client.post("/staff/verify/", {"code": good})
        self.assertContains(r, "Too many wrong attempts")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_otp_expiry_and_single_use(self):
        self.step1(self.staff.email)
        code = code_from_mail()
        StaffOTP.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertContains(self.client.post("/staff/verify/", {"code": code}), "expired")
        self.step1(self.staff.email)
        code = code_from_mail()
        self.client.post("/staff/verify/", {"code": code})
        self.client.post("/staff/logout/")
        self.step1(self.staff.email)
        self.assertContains(self.client.post("/staff/verify/", {"code": code}), "not correct")  # old code is dead

    def test_resend_limit(self):
        self.step1(self.staff.email)
        for _ in range(3):
            self.client.post("/staff/verify/resend/")
        r = self.client.post("/staff/verify/resend/", follow=True)
        self.assertContains(r, "used all code resends")

    def test_absolute_60_minute_timeout(self):
        self.login_staff(self.staff)
        s = self.client.session
        s["staff_login_at"] = time.time() - 61 * 60
        s["staff_last_activity"] = time.time()
        s.save()
        self.assertRedirects(self.client.get("/dashboard/"), "/staff/login/", fetch_redirect_response=False)

    def test_idle_29_minute_timeout_and_activity_extends(self):
        self.login_staff(self.staff)
        s = self.client.session
        s["staff_last_activity"] = time.time() - 30 * 60
        s.save()
        self.assertRedirects(self.client.get("/dashboard/"), "/staff/login/", fetch_redirect_response=False)
        self.login_staff(self.staff)
        s = self.client.session
        s["staff_last_activity"] = time.time() - 20 * 60
        s.save()
        self.assertEqual(self.client.get("/dashboard/").status_code, 200)
        self.assertGreater(self.client.session["staff_last_activity"], time.time() - 5)

    def test_status_endpoint_does_not_extend_session(self):
        self.login_staff(self.staff)
        s = self.client.session
        s["staff_last_activity"] = time.time() - 10 * 60
        s.save()
        self.client.get("/dashboard/session/status/")
        self.assertLess(self.client.session["staff_last_activity"], time.time() - 9 * 60)

    def test_customer_session_not_limited_by_staff_rules(self):
        c = self.make_customer()
        self.client.force_login(c)
        self.assertEqual(self.client.get("/account/").status_code, 200)

    def test_customer_cannot_open_dashboard(self):
        self.client.force_login(self.make_customer())
        self.assertEqual(self.client.get("/dashboard/").status_code, 403)

    def test_staff_login_rate_limit(self):
        for _ in range(10):
            self.step1(self.staff.email, "bad")
        self.assertEqual(self.step1(self.staff.email, "bad").status_code, 429)
