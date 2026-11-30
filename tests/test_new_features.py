import os
import io
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.ambassadors.models import Ambassador, Commission, Payout
from apps.ambassadors.services import record_payout
from apps.catalog.models import Brand, Product, ProductImage, StockAlert, Wishlist
from apps.core.models import Article, Banner, Subscriber
from apps.inventory.services import change_stock
from apps.orders.models import Order
from apps.orders.services import transition
from apps.payments.services import record_manual_payment, refund_order

from .helpers import Base


def png():
    b = io.BytesIO(); Image.new("RGB", (8, 8), "pink").save(b, "PNG"); return b.getvalue()


class AmbassadorTests(Base):
    def setUp(self):
        super().setUp()
        previous_admin_email = os.environ.get("FLO_ADMIN_EMAIL")
        os.environ["FLO_ADMIN_EMAIL"] = "boss@example.com"

        def restore_admin_email():
            if previous_admin_email is None:
                os.environ.pop("FLO_ADMIN_EMAIL", None)
            else:
                os.environ["FLO_ADMIN_EMAIL"] = previous_admin_email

        self.addCleanup(restore_admin_email)
        self.amb_user = self.make_customer("stylist@example.com", "0700000001", name="Stylist Sam")
        self.amb = Ambassador.objects.create(user=self.amb_user, slug="sam", display_name="Sam", status="approved", commission_percent=Decimal("10"))
        self.boss = self.make_staff("boss@example.com", super_admin=True)
        self.p, self.v = self.make_product(stock=20)

    def order_via_link(self, buyer_client=None):
        c = buyer_client or self.client
        self.assertEqual(c.get("/a/sam/").status_code, 200)
        c.post("/cart/add/", {"variant_id": self.v.pk, "qty": 2})
        c.post("/checkout/", self.CHECKOUT)
        c.post("/checkout/review/")
        return Order.objects.latest("id")

    def test_link_attributes_order_and_creates_commission(self):
        o = self.order_via_link()
        self.assertEqual(o.ambassador, self.amb)
        c = o.commission
        self.assertEqual((c.base_amount, c.percent, c.amount, c.status), (Decimal("2000"), Decimal("10"), Decimal("200.00"), "pending"))

    def test_ref_query_param_works_on_any_page(self):
        self.client.get("/shop/?ref=sam")
        self.assertEqual(self.client.session["ref"], "sam")

    def test_unapproved_or_unknown_ref_ignored(self):
        self.amb.status = "pending"; self.amb.save()
        self.client.get("/shop/?ref=sam"); self.client.get("/shop/?ref=nobody")
        self.assertNotIn("ref", self.client.session)
        self.assertEqual(self.client.get("/a/sam/").status_code, 404)

    def test_no_commission_on_own_purchase(self):
        self.client.force_login(self.amb_user)
        o = self.order_via_link()
        self.assertIsNone(o.ambassador)
        self.assertFalse(Commission.objects.exists())

    def test_commission_earned_only_after_delivery_and_paid(self):
        o = self.order_via_link()
        record_manual_payment(o.pk, o.total, "till", "T1", self.boss)
        o.refresh_from_db(); self.assertEqual(o.commission.status, "pending")
        o.assigned_to = self.boss; o.save()
        for st in ["assigned", "picking"]:
            transition(o.pk, st, self.boss)
        o.items.update(picked_qty=2)
        for st in ["picking_verified", "packaging", "packed", "final_verification", "ready_for_dispatch", "dispatched", "in_transit", "delivered"]:
            transition(o.pk, st, self.boss)
        o.commission.refresh_from_db()
        self.assertEqual(o.commission.status, "earned")
        self.assertEqual(self.amb.totals()["balance"], Decimal("200.00"))

    def test_cancelled_order_cancels_commission(self):
        o = self.order_via_link()
        transition(o.pk, "cancelled", self.boss)
        o.commission.refresh_from_db()
        self.assertEqual(o.commission.status, "cancelled")
        self.assertEqual(self.amb.totals()["pending"], 0)

    def test_commission_rate_change_not_retroactive(self):
        o = self.order_via_link()
        self.amb.commission_percent = Decimal("20"); self.amb.save()
        o.commission.refresh_from_db()
        self.assertEqual(o.commission.amount, Decimal("200.00"))

    def test_payout_limited_to_balance_and_immutable(self):
        o = self.order_via_link()
        Commission.objects.filter(order=o).update(base_amount=1000, amount=100, status="earned")
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            record_payout(self.amb.pk, 500, "mpesa", "X1", self.boss)
        with self.assertRaises(ValidationError):
            record_payout(self.amb.pk, 50, "mpesa", "", self.boss)
        p = record_payout(self.amb.pk, 60, "mpesa", "QX1", self.boss)
        self.assertEqual(self.amb.totals()["balance"], Decimal("40.00"))
        with self.assertRaises(PermissionError):
            p.delete()

    def test_apply_flow_and_approval(self):
        c = self.make_customer("new@example.com", "0700000002", name="New Person")
        self.client.force_login(c)
        r = self.client.post("/ambassador/apply/", {"display_name": "Glam by New", "bio": "Stylist", "social_link": "https://instagram.com/new"})
        self.assertRedirects(r, "/ambassador/me/")
        a = Ambassador.objects.get(user=c)
        self.assertEqual((a.status, a.slug), ("pending", "glam-by-new"))
        self.assertContains(self.client.get("/ambassador/me/"), "being reviewed")
        self.client.logout(); self.login_staff(self.boss)
        self.client.post(f"/dashboard/ambassadors/{a.pk}/", {"display_name": "Glam by New", "status": "approved", "commission_percent": "7.5", "bio": "", "social_link": ""})
        a.refresh_from_db()
        self.assertEqual((a.status, a.commission_percent), ("approved", Decimal("7.50")))

    def test_ambassador_dashboard_permissions(self):
        packer = self.make_staff("p@example.com", roles=["Packing Staff"])
        self.login_staff(packer)
        self.assertEqual(self.client.get("/dashboard/ambassadors/").status_code, 403)
        mgr = self.make_staff("m@example.com", perms=["ambassadors.manage"])
        self.login_staff(mgr)
        self.assertEqual(self.client.get(f"/dashboard/ambassadors/{self.amb.pk}/").status_code, 200)
        self.client.post(f"/dashboard/ambassadors/{self.amb.pk}/payout/", {"amount": 1, "method": "mpesa", "reference": "Z"})
        self.assertEqual(Payout.objects.count(), 0)      # manage != payout

    def test_commission_over_50_percent_rejected(self):
        self.login_staff(self.boss)
        self.client.post(f"/dashboard/ambassadors/{self.amb.pk}/", {"display_name": "Sam", "status": "approved", "commission_percent": "80", "bio": "", "social_link": ""})
        self.amb.refresh_from_db()
        self.assertEqual(self.amb.commission_percent, Decimal("10"))

    def test_public_pages(self):
        for u in ["/ambassador/", "/a/sam/"]:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        self.assertEqual(self.client.get("/ambassador/me/").status_code, 302)


class ShopFeatureTests(Base):
    def setUp(self):
        super().setUp()
        previous_admin_email = os.environ.get("FLO_ADMIN_EMAIL")
        os.environ["FLO_ADMIN_EMAIL"] = "boss@example.com"

        def restore_admin_email():
            if previous_admin_email is None:
                os.environ.pop("FLO_ADMIN_EMAIL", None)
            else:
                os.environ["FLO_ADMIN_EMAIL"] = previous_admin_email

        self.addCleanup(restore_admin_email)
        self.boss = self.make_staff("boss@example.com", super_admin=True)

    def test_wishlist_toggle_and_privacy(self):
        p, v = self.make_product()
        self.assertEqual(self.client.post(f"/wishlist/toggle/{p.pk}/").status_code, 302)   # guests are sent to log in
        self.assertEqual(Wishlist.objects.count(), 0)
        u = self.make_customer(); self.client.force_login(u)
        self.client.post(f"/wishlist/toggle/{p.pk}/")
        self.assertContains(self.client.get("/account/wishlist/"), p.name)
        self.client.post(f"/wishlist/toggle/{p.pk}/")
        self.assertEqual(Wishlist.objects.count(), 0)
        other = self.make_customer("o@example.com", "0700000003")
        Wishlist.objects.create(user=other, product=p)
        self.assertNotContains(self.client.get("/account/wishlist/"), p.name)

    def test_timed_sale_expires_by_itself(self):
        p, v = self.make_product(discount_percent=Decimal("20"), sale_ends_at=timezone.now() + timedelta(hours=2))
        self.assertEqual(v.retail_now, Decimal("800.00"))
        self.assertContains(self.client.get("/shop/sale/"), p.name)
        Product.objects.filter(pk=p.pk).update(sale_ends_at=timezone.now() - timedelta(minutes=1))
        v.refresh_from_db(); v.product.refresh_from_db()
        self.assertEqual(v.product.active_discount, 0)
        self.assertEqual(v.retail_now, Decimal("1000.00"))
        self.assertNotContains(self.client.get("/shop/sale/"), p.name)
        self.client.post("/cart/add/", {"variant_id": v.pk, "qty": 1})
        self.assertContains(self.client.get("/cart/"), "KES 1,000")

    def test_brand_pages(self):
        b = Brand.objects.create(name="Nouba", description="Italian cosmetics")
        p, v = self.make_product(brand=b)
        self.assertContains(self.client.get("/brands/"), "Nouba")
        r = self.client.get(f"/brand/{b.slug}/")
        self.assertContains(r, "Italian cosmetics"); self.assertContains(r, p.name)

    def test_gallery_upload_and_display(self):
        p, v = self.make_product()
        self.login_staff(self.boss)
        r = self.client.post(f"/dashboard/products/{p.pk}/photos/", {"images": [SimpleUploadedFile("a.png", png(), content_type="image/png"),
                                                                                   SimpleUploadedFile("bad.png", b"junk", content_type="image/png")]})
        self.assertEqual(p.gallery.count(), 1)
        self.client.logout()
        gallery_image = p.gallery.get()
        expected_image_url = gallery_image.optimized_image.url if gallery_image.optimized_image else gallery_image.image.url
        self.assertContains(self.client.get(p.get_absolute_url()), expected_image_url)
        self.login_staff(self.boss)
        self.client.post(f"/dashboard/products/{p.pk}/photos/{p.gallery.get().pk}/delete/")
        self.assertEqual(p.gallery.count(), 0)

    def test_back_in_stock_alert_emails_once(self):
        p, v = self.make_product(stock=0)
        self.client.post("/product/alert/", {"variant_id": v.pk, "email": "wait@example.com"})
        self.client.post("/product/alert/", {"variant_id": v.pk, "email": "wait@example.com"})
        self.assertEqual(StockAlert.objects.count(), 1)
        self.client.post("/product/alert/", {"variant_id": v.pk, "email": "nope"})
        self.assertEqual(StockAlert.objects.count(), 1)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            change_stock(v.pk, 5, "received")
        self.assertEqual([m.to for m in mail.outbox], [["wait@example.com"]])
        with self.captureOnCommitCallbacks(execute=True):
            change_stock(v.pk, -5, "adjustment"); change_stock(v.pk, 5, "received")
        self.assertEqual(len(mail.outbox), 1)          # not emailed again

    def test_recently_viewed(self):
        a, _ = self.make_product("A Product", "A1"); b, _ = self.make_product("B Product", "B1")
        self.client.get(a.get_absolute_url()); self.client.get(b.get_absolute_url())
        self.assertContains(self.client.get("/"), "Recently viewed")
        self.assertContains(self.client.get(b.get_absolute_url()), "A Product")

    def test_homepage_banner_live_window(self):
        img = SimpleUploadedFile("b.png", png(), content_type="image/png")
        Banner.objects.create(title="Mega Sale", image=img, link="/shop/sale/")
        Banner.objects.create(title="Old Banner", image=SimpleUploadedFile("c.png", png()), ends_at=timezone.now() - timedelta(days=1))
        r = self.client.get("/")
        self.assertContains(r, "Mega Sale"); self.assertNotContains(r, "Old Banner")

    def test_blog_only_shows_published(self):
        Article.objects.create(title="Hair Care 101", body="Wash gently.\n\nCondition.", is_published=True)
        Article.objects.create(title="Secret Draft", body="x", is_published=False)
        self.assertContains(self.client.get("/blog/"), "Hair Care 101")
        self.assertNotContains(self.client.get("/blog/"), "Secret Draft")
        self.assertEqual(self.client.get("/blog/hair-care-101/").status_code, 200)
        self.assertEqual(self.client.get("/blog/secret-draft/").status_code, 404)

    def test_newsletter_subscribe_unsubscribe_and_csv_permission(self):
        self.client.post("/newsletter/", {"email": "Fan@Example.com"})
        self.client.post("/newsletter/", {"email": "fan@example.com"})
        self.client.post("/newsletter/", {"email": "bad"})
        s = Subscriber.objects.get()
        self.assertEqual(s.email, "fan@example.com")
        self.assertContains(self.client.get(f"/newsletter/unsubscribe/{s.token}/"), "Unsubscribe")
        self.client.post(f"/newsletter/unsubscribe/{s.token}/")
        s.refresh_from_db(); self.assertFalse(s.is_active)
        packer = self.make_staff("p@example.com", roles=["Packing Staff"]); self.login_staff(packer)
        self.assertEqual(self.client.get("/dashboard/subscribers/?csv=1").status_code, 403)
        self.login_staff(self.boss)
        self.assertEqual(self.client.get("/dashboard/subscribers/?csv=1")["Content-Type"], "text/csv")

    def test_dashboard_banner_article_pages_and_nav(self):
        self.login_staff(self.boss)
        for u in ["/dashboard/banners/", "/dashboard/banners/new/", "/dashboard/articles/", "/dashboard/articles/new/", "/dashboard/ambassadors/", "/dashboard/subscribers/", "/dashboard/brands/new/"]:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        html = self.client.get("/dashboard/").content.decode()
        for link in ["/dashboard/ambassadors/", "/dashboard/banners/", "/dashboard/articles/", "/dashboard/subscribers/"]:
            self.assertIn(link, html)
        self.client.post("/dashboard/articles/new/", {"title": "Tips", "body": "b", "is_published": "on", "published_at": "2026-01-01T10:00", "excerpt": ""})
        self.assertTrue(Article.objects.filter(title="Tips", is_published=True).exists())
