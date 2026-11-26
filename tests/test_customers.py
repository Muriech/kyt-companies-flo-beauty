from django.contrib.auth import get_user_model
from django.core import mail

from apps.customers.models import Address

from .helpers import Base

User = get_user_model()
REG = {"full_name": "Amina Wanjiku", "phone": "0712 345 678", "email": "Amina@Example.com", "password": "Str0ngPass!", "confirm_password": "Str0ngPass!"}



        self.make_customer()
        r = self.client.post("/account/register/", {**REG, "phone": "0799000111"})
        self.assertContains(r, "email already exists")
 class CustomerAccountTests(Base):
    def test_registration_creates_real_hashed_account_and_logs_in(self):
        r = self.client.post("/account/register/", REG)
        self.assertRedirects(r, "/account/")
        u = User.objects.get(email="amina@example.com")
        self.assertEqual(u.phone, "+254712345678")
        self.assertNotEqual(u.password, "Str0ngPass!")
        self.assertTrue(u.password.startswith("pbkdf2_"))
        self.assertFalse(u.is_staff_member)
        self.assertEqual(self.client.get("/account/").status_code, 200)

    def test_duplicate_email_and_phone_rejected(self):       r = self.client.post("/account/register/", {**REG, "email": "other@example.com"})
        self.assertContains(r, "phone number already exists")
        self.assertEqual(User.objects.count(), 1)

    def test_invalid_phone_email_password(self):
        for bad, text in [({"phone": "12345"}, "valid Kenyan phone"), ({"email": "nope"}, "valid email"),
                          ({"password": "short", "confirm_password": "short"}, "at least 8"),
                          ({"confirm_password": "Different1!"}, "do not match")]:
            r = self.client.post("/account/register/", {**REG, **bad})
            self.assertContains(r, text)
        self.assertEqual(User.objects.count(), 0)

    def test_phone_formats_normalised(self):
        for i, raw in enumerate(["+254712345678", "0712345678", "254712345678", "0112345678"]):
            from apps.core.utils import normalize_phone
            self.assertTrue(normalize_phone(raw).startswith("+254"))
        self.assertEqual(normalize_phone("0112345678"), "+254112345678")

    def test_login_by_email_and_by_phone(self):
        self.make_customer()
        for ident in ["amina@example.com", "AMINA@example.com", "0712345678", "+254712345678", "254712345678"]:
            self.client.logout()
            r = self.client.post("/account/login/", {"identifier": ident, "password": "Str0ngPass!"})
            self.assertRedirects(r, "/account/", msg_prefix=ident)

    def test_wrong_password_and_staff_cannot_use_customer_login(self):
        self.make_customer()
        r = self.client.post("/account/login/", {"identifier": "amina@example.com", "password": "bad"})
        self.assertContains(r, "Wrong email/phone or password")
        self.make_staff()
        r = self.client.post("/account/login/", {"identifier": "staff@example.com", "password": "Str0ngPass!"})
        self.assertContains(r, "Staff accounts sign in")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout(self):
        self.client.force_login(self.make_customer())
        self.client.post("/account/logout/")
        self.assertRedirects(self.client.get("/account/"), "/account/login/?next=/account/")

    def test_password_reset_single_use(self):
        u = self.make_customer()
        self.client.post("/account/forgot-password/", {"email": u.email})
        self.assertEqual(len(mail.outbox), 1)
        link = [l for l in mail.outbox[0].body.splitlines() if "/account/reset/" in l][0].strip()
        path = "/" + link.split("/", 3)[3]
        r = self.client.get(path, follow=True)
        self.assertContains(r, "Choose a new password")
        r = self.client.post(r.request["PATH_INFO"], {"new_password1": "BrandNew#Pass9", "new_password2": "BrandNew#Pass9"})
        self.assertRedirects(r, "/account/reset/done/")
        u.refresh_from_db()
        self.assertTrue(u.check_password("BrandNew#Pass9"))
        self.assertContains(self.client.get(path, follow=True), "invalid or has expired")  # token cannot be reused

    def test_staff_get_no_public_reset_email(self):
        s = self.make_staff()
        self.client.post("/account/forgot-password/", {"email": s.email})
        self.assertEqual(len(mail.outbox), 0)

    def test_profile_update_and_conflicts(self):
        self.make_customer("b@example.com", "0722222222")
        u = self.make_customer()
        self.client.force_login(u)
        r = self.client.post("/account/profile/", {"full_name": "New Name", "phone": "0733333333", "email": "amina@example.com"})
        self.assertRedirects(r, "/account/profile/")
        u.refresh_from_db()
        self.assertEqual((u.full_name, u.phone), ("New Name", "+254733333333"))
        r = self.client.post("/account/profile/", {"full_name": "X", "phone": "0722222222", "email": "amina@example.com"})
        self.assertContains(r, "already uses this phone")

    def test_address_management_and_isolation(self):
        u, other = self.make_customer(), self.make_customer("o@example.com", "0700111222")
        self.client.force_login(u)
        data = {"full_name": "Amina", "phone": "", "county": "Nairobi", "town": "Nairobi", "estate": "Kilimani", "street": "Argwings Kodhek Rd", "instructions": ""}
        self.client.post("/account/addresses/new/", data)
        self.client.post("/account/addresses/new/", {**data, "estate": "Westlands", "is_default": "on"})
        self.assertEqual(u.addresses.count(), 2)
        self.assertEqual(u.addresses.filter(is_default=True).count(), 1)
        a = u.addresses.get(estate="Westlands")
        self.assertTrue(a.is_default)
        foreign = Address.objects.create(user=other, full_name="O", county="Nairobi", town="N", street="S")
        self.assertEqual(self.client.post(f"/account/addresses/{foreign.pk}/delete/").status_code, 404)
        self.client.post(f"/account/addresses/{a.pk}/delete/")
        self.assertEqual(u.addresses.count(), 1)
