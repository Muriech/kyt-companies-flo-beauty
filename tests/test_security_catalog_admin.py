import io
import threading
from unittest.mock import patch
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TransactionTestCase, override_settings
from PIL import Image

from apps.catalog.models import Product, Variant
from apps.inventory.models import StockMovement
from apps.inventory.services import InsufficientStock, change_stock
from apps.orders.models import Order

from .helpers import Base


def png_bytes(size=(10, 10), fmt="PNG"):
    b = io.BytesIO()
    Image.new("RGB", size, "pink").save(b, fmt)
    return b.getvalue()


class SecurityTests(Base):
    def test_csrf_enforced(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.post("/account/login/", {"identifier": "a@b.co", "password": "x"}).status_code, 403)
        self.assertEqual(c.post("/cart/add/", {"variant_id": 1}).status_code, 403)
        self.assertEqual(c.post("/staff/login/", {"identifier": "a@b.co", "password": "x"}).status_code, 403)

    def test_login_and_register_rate_limited(self):
        self.make_customer()
        codes = [self.client.post("/account/login/", {"identifier": "amina@example.com", "password": "bad"}).status_code for _ in range(16)]
        self.assertEqual(codes[-1], 429)
        self.client.logout()
        cache = __import__("django").core.cache.cache
        cache.clear()
        for i in range(10):
            self.client.post("/account/register/", {"full_name": "x"})
        self.assertEqual(self.client.post("/account/register/", {"full_name": "x"}).status_code, 429)

    def test_per_account_lockout_even_from_different_ips(self):
        self.make_customer()
        with patch("apps.accounts.views._verify_customer_login_turnstile", return_value=True):
            for i in range(8):
                Client(REMOTE_ADDR=f"10.0.0.{i}", HTTP_HOST="127.0.0.1").post("/account/login/", {"identifier": "amina@example.com", "password": "bad"})
            r = Client(REMOTE_ADDR="10.0.0.99", HTTP_HOST="127.0.0.1").post("/account/login/", {"identifier": "amina@example.com", "password": "Str0ngPass!"})
        self.assertContains(r, "Too many attempts")

    def test_xss_escaped(self):
        p, v = self.make_product(name="<script>alert(1)</script>", sku="XSS")
        self.assertNotContains(self.client.get("/shop/"), "<script>alert(1)</script>")

    def test_open_redirect_blocked(self):
        self.make_customer()
        with patch("apps.accounts.views._verify_customer_login_turnstile", return_value=True):
            r = self.client.post("/account/login/", {"identifier": "amina@example.com", "password": "Str0ngPass!", "next": "https://evil.example/"})
        self.assertRedirects(r, "/account/")

    def test_api_like_endpoints_require_auth(self):
        for url in ["/dashboard/", "/dashboard/orders/", "/dashboard/session/status/", "/account/", "/account/addresses/"]:
            self.assertEqual(self.client.get(url).status_code, 302, url)
        self.assertEqual(self.client.post("/dashboard/assistant/ask/", "{}", content_type="application/json").status_code, 302)

    def test_ai_never_invents_when_unconfigured_and_respects_perms(self):
        with override_settings(AI_API_KEY=""):
            r = self.client.post("/assistant/ask/", '{"message":"price of rose cream?"}', content_type="application/json")
        self.assertEqual(r.status_code, 503)
        self.assertIn("not set up", r.json()["error"])
        from apps.assistant import services
        p, v = self.make_product()
        packer = self.make_staff("p@example.com", roles=["Packing Staff"])
        captured = {}
        def fake(system, history, message):
            captured["system"] = system
            return "ok"
        with __import__("unittest").mock.patch.object(services, "_call", fake):
            services.admin_reply(packer, "sales?", [])
        self.assertNotIn("Sales (paid orders)", captured["system"])
        self.assertIn("Orders by status", captured["system"])
        with __import__("unittest").mock.patch.object(services, "_call", fake):
            services.customer_reply(self.make_customer(), "tell me about rose cream", [])
        self.assertIn("retail KES 1000.00", captured["system"])
        self.assertIn("never guess", captured["system"].lower())


class ProductManagementTests(Base):
    def setUp(self):
        super().setUp()
        self.boss = self.make_staff("stayboycode@gmail.com", super_admin=True)
        self.login_staff(self.boss)
        from apps.catalog.models import Category
        self.cat = Category.objects.create(name="Hair")

    def data(self, **kw):
        d = {"name": "Shea Butter", "sku": "sb-1", "category": self.cat.pk, "description": "x", "retail_price": "500", "wholesale_price": "400",
             "min_wholesale_qty": 12, "discount_percent": "0", "low_stock_threshold": 5, "is_active": "on", "initial_stock": 30}
        d.update(kw)
        return d

    def test_create_edit_product_with_stock_and_image(self):
        img = SimpleUploadedFile("a.png", png_bytes(), content_type="image/png")
        r = self.client.post("/dashboard/products/new/", {**self.data(), "image": img})
        p = Product.objects.get(sku="SB-1")
        self.assertRedirects(r, f"/dashboard/products/{p.pk}/")
        v = p.variants.get()
        self.assertEqual(v.stock_qty, 30)
        self.assertTrue(StockMovement.objects.filter(variant=v, kind="received", quantity=30).exists())
        self.assertTrue(p.image.name.startswith("products/"))
        self.client.post(f"/dashboard/products/{p.pk}/", self.data(retail_price="550"))
        p.refresh_from_db()
        self.assertEqual(p.retail_price, Decimal("550"))

    def test_bad_uploads_rejected(self):
        for name, content in [("evil.php", b"<?php echo 1;"), ("fake.png", b"not an image"), ("big.png", png_bytes() + b"0" * (16 * 1024 * 1024))]:
            f = SimpleUploadedFile(name, content, content_type="image/png")
            r = self.client.post("/dashboard/products/new/", {**self.data(sku=name), "image": f})
            self.assertEqual(Product.objects.count(), 0, name)

    def test_variants_and_per_variant_stock(self):
        self.client.post("/dashboard/products/new/", self.data())
        p = Product.objects.get()
        self.client.post(f"/dashboard/products/{p.pk}/options/new/", {"name": "1kg", "sku": "SB-1KG", "retail_price": "900", "wholesale_price": "", "is_active": "on", "initial_stock": 7})
        v = p.variants.get(sku="SB-1KG")
        self.assertEqual((v.stock_qty, v.retail_price), (7, Decimal("900")))

    def test_duplicate_sku_rejected_and_negative_price_rejected(self):
        self.client.post("/dashboard/products/new/", self.data())
        r = self.client.post("/dashboard/products/new/", self.data(name="Other"))
        self.assertEqual(Product.objects.count(), 1)
        r = self.client.post("/dashboard/products/new/", self.data(sku="NEW", retail_price="-5"))
        self.assertEqual(Product.objects.count(), 1)

    def test_price_edit_needs_price_permission(self):
        self.client.post("/dashboard/products/new/", self.data())
        p = Product.objects.get()
        stock_mgr = self.make_staff("sm@example.com", roles=["Stock Manager"])
        self.login_staff(stock_mgr)
        self.client.post(f"/dashboard/products/{p.pk}/", self.data(retail_price="1"))
        p.refresh_from_db()
        self.assertEqual(p.retail_price, Decimal("500"))

    def test_stock_adjust_never_negative_and_logged(self):
        self.client.post("/dashboard/products/new/", self.data())
        v = Variant.objects.get()
        self.client.post(f"/dashboard/inventory/{v.pk}/", {"kind": "adjustment", "quantity": "-100", "note": "x"})
        v.refresh_from_db()
        self.assertEqual(v.stock_qty, 30)
        self.client.post(f"/dashboard/inventory/{v.pk}/", {"kind": "adjustment", "quantity": "-4", "note": "damaged"})
        v.refresh_from_db()
        self.assertEqual(v.stock_qty, 26)
        self.assertEqual(StockMovement.objects.filter(variant=v).count(), 2)

    def test_product_with_orders_hidden_not_deleted(self):
        p, v = self.make_product("Sold", "S1")

        customer = self.make_customer()
        self.client.logout()
        self.client.force_login(customer)

        self.add_to_cart(v)
        self.place_order()
        self.assertEqual(Order.objects.count(), 1)

        self.client.logout()
        self.login_staff(self.boss)
        self.client.post(f"/dashboard/products/{p.pk}/delete/")

        p.refresh_from_db()
        self.assertFalse(p.is_active)

    def test_reports_render_and_csv(self):
        for u in ["/dashboard/reports/sales/", "/dashboard/reports/stock/", "/dashboard/reports/finance/", "/dashboard/payments/",
                  "/dashboard/audit/", "/dashboard/settings/", "/dashboard/staff/", "/dashboard/roles/", "/dashboard/customers/",
                  "/dashboard/coupons/", "/dashboard/destinations/", "/dashboard/pages/", "/dashboard/categories/", "/dashboard/brands/",
                  "/dashboard/products/", "/dashboard/inventory/", "/dashboard/orders/", "/dashboard/reviews/", "/dashboard/assistant/", "/dashboard/"]:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        for u in ["/dashboard/reports/sales/?csv=1", "/dashboard/reports/stock/?csv=1", "/dashboard/reports/finance/?csv=1"]:
            self.assertEqual(self.client.get(u)["Content-Type"], "text/csv")

    def test_crud_pages_create_coupon_rate_and_settings(self):
        self.client.post("/dashboard/coupons/new/", {"code": "x1", "percent_off": "5", "min_order": 0, "per_customer_limit": 1, "is_active": "on"})
        self.client.post("/dashboard/destinations/new/", {
            "name": "Test Destination",
            "county_aliases": "Test County",
            "town_aliases": "Test Town",
            "min_fee": "0",
            "max_fee": "250",
            "customer_fee": "250",
            "is_active": "on",
            "sort_order": "1",
        })
        from apps.orders.models import Coupon, DeliveryDestination
        self.assertEqual(
            (Coupon.objects.get().code, DeliveryDestination.objects.get(name="Test Destination").customer_fee),
            ("X1", Decimal("250")),
        )
        from apps.core.models import BusinessSettings
        s = BusinessSettings.load()
        r = self.client.post("/dashboard/settings/", {"business_name": "FLO", "tagline": "t", "address": "a", "phone": "0700", "email": "", "opening_hours": "", "currency": "KES", "tax_percent": "0",
                                                      "free_delivery_county": "Nairobi", "hero_title": "h", "hero_subtitle": "s", "facebook_url": "", "instagram_url": "", "tiktok_url": "",
                                                      "whatsapp_number": "254700000000", "low_stock_alert_email": "", "ai_enabled": "on", "default_commission_percent": "5", "footer_copyright_text": "KyT COMPANIES", "footer_notice": "All prices in KSH.", "ambassadors_enabled": "on"})
        self.assertEqual(r.status_code, 302)
        s.whatsapp_number = "254700000000"
        s.save(update_fields=["whatsapp_number"])
        self.assertContains(self.client.get("/contact/"), "wa.me/254700000000")

    def test_customer_management_by_staff(self):
        self.client.post("/dashboard/customers/new/", {"full_name": "Walk In", "phone": "0711111111", "email": "w@example.com", "password": "Str0ngPass!2026"})
        from django.contrib.auth import get_user_model
        c = get_user_model().objects.get(email="w@example.com")
        self.client.post(f"/dashboard/customers/{c.pk}/password/", {"password": "Another#Pass77"})
        c.refresh_from_db()
        self.assertTrue(c.check_password("Another#Pass77"))
        self.assertEqual(self.client.get(f"/dashboard/customers/{self.boss.pk}/").status_code, 404)  # staff are not customers

    def test_reviews_only_for_delivered_buyers_and_moderated(self):
        p, v = self.make_product("Rev", "RV1")
        cust = self.make_customer()
        self.client.logout()
        self.client.force_login(cust)
        self.client.post(f"/product/{p.slug}/review/", {"rating": 5, "comment": "great"})
        self.assertEqual(p.reviews.count(), 0)
        self.add_to_cart(v); self.place_order()
        Order.objects.update(status="delivered")
        self.client.post(f"/product/{p.slug}/review/", {"rating": 5, "comment": "great"})
        self.assertEqual(p.reviews.get().status, "pending")
        self.assertNotContains(self.client.get(p.get_absolute_url()), "great")
        self.client.logout(); self.login_staff(self.boss)
        self.client.post(f"/dashboard/reviews/{p.reviews.get().pk}/published/")
        self.assertContains(self.client.get(p.get_absolute_url()), "great")


class ConcurrencyTests(TransactionTestCase):
    """Real PostgreSQL row locking: many buyers, one item left."""
    def test_last_item_sold_exactly_once(self):
        from apps.catalog.models import Category
        c = Category.objects.create(name="C")
        p = Product.objects.create(name="Last", sku="L1", category=c, retail_price=10)
        v = Variant.objects.create(product=p, sku="L1", stock_qty=1)
        results, errors = [], []
        barrier = threading.Barrier(8)

        def buy():
            try:
                barrier.wait()
                change_stock(v.pk, -1, "sold")
                results.append("ok")
            except InsufficientStock:
                results.append("sold_out")
            except Exception as e:
                errors.append(repr(e))
            finally:
                connection.close()

        ts = [threading.Thread(target=buy) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        v.refresh_from_db()
        self.assertEqual(errors, [])
        self.assertEqual((results.count("ok"), results.count("sold_out"), v.stock_qty), (1, 7, 0))
        self.assertEqual(StockMovement.objects.filter(variant=v).count(), 1)

    def test_simultaneous_orders_for_limited_stock(self):
        from apps.catalog.models import Category
        from apps.orders.services import OrderError, create_order
        c = Category.objects.create(name="C2")
        p = Product.objects.create(name="Ltd", sku="LT", category=c, retail_price=100)
        v = Variant.objects.create(product=p, sku="LT", stock_qty=3)
        out = []
        barrier = threading.Barrier(6)

        def order(i):
            try:
                session = {"cart": {str(v.pk): 1}}
                class S(dict):
                    modified = False
                barrier.wait()
                o, created = create_order(session=S(session), user=None, info={"name": "A", "phone": "+254712345678", "delivery_method": "collection"},
                                          payment_method="mpesa", coupon_code="", idempotency_key=f"key{i}", quote={"fee": Decimal("0"), "distance_km": None})
                out.append("ok")
            except OrderError:
                out.append("fail")
            except Exception as e:
                out.append(repr(e))
            finally:
                connection.close()

        ts = [threading.Thread(target=order, args=(i,)) for i in range(6)]
        [t.start() for t in ts]; [t.join() for t in ts]
        v.refresh_from_db()
        self.assertEqual((out.count("ok"), out.count("fail"), v.stock_qty, Order.objects.count()), (3, 3, 0, 3), out)
