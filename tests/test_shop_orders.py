import os
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from apps.catalog.models import Product, Variant
from apps.catalog.pricing import unit_price
from apps.inventory.models import StockMovement
from apps.orders import delivery
from apps.orders.models import Coupon, DeliveryDestination, Order
from apps.orders.services import expire_unpaid_orders, transition

from .helpers import Base


class CatalogCartTests(Base):
    def test_wholesale_and_retail_pricing(self):
        p, v = self.make_product()
        self.assertEqual(unit_price(v, 1), (Decimal("1000.00"), False))
        self.assertEqual(unit_price(v, 5), (Decimal("1000.00"), False))
        self.assertEqual(unit_price(v, 6), (Decimal("800.00"), True))

    def test_discount_applies_to_retail(self):
        p, v = self.make_product(discount_percent=Decimal("10"))
        self.assertEqual(unit_price(v, 1)[0], Decimal("900.00"))

    def test_variant_own_price_and_stock(self):
        p, v = self.make_product()
        v2 = Variant.objects.create(product=p, name="500ml", sku="RC1-500", retail_price=Decimal("1800"), stock_qty=3)
        self.assertEqual(unit_price(v2, 1)[0], Decimal("1800.00"))

    def test_cart_add_update_remove_clear_and_totals(self):
        p, v = self.make_product()
        self.add_to_cart(v, 2)
        r = self.client.get("/cart/")
        self.assertContains(r, "KES 2,000")
        self.client.post("/cart/update/", {"variant_id": v.pk, "qty": 6})
        self.assertContains(self.client.get("/cart/"), "KES 4,800")
        self.client.post("/cart/remove/", {"variant_id": v.pk})
        self.assertContains(self.client.get("/cart/"), "Your cart is empty")
        self.add_to_cart(v)
        self.client.post("/cart/clear/")
        self.assertEqual(self.client.session.get("cart"), {})

    def test_cart_limits_to_stock_and_blocks_out_of_stock(self):
        p, v = self.make_product(stock=3)
        self.add_to_cart(v, 10)
        self.assertEqual(self.client.session["cart"][str(v.pk)], 3)
        p2, v2 = self.make_product("Gone", "G1", stock=0)
        self.add_to_cart(v2)
        self.assertNotIn(str(v2.pk), self.client.session["cart"])

    def test_browser_cannot_set_price(self):
        p, v = self.make_product()
        self.client.post("/cart/add/", {"variant_id": v.pk, "qty": 1, "price": "1", "unit_price": "1", "total": "1"})
        self.assertContains(self.client.get("/cart/"), "KES 1,000")

    def test_inactive_product_hidden_and_not_buyable(self):
        p, v = self.make_product(is_active=False)
        self.assertEqual(self.client.get(p.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.post("/cart/add/", {"variant_id": v.pk, "qty": 1}).status_code, 404)

    def test_shop_search_filter_and_pages_render(self):
        p, v = self.make_product()
        self.make_product("Lip Gloss", "LG1", retail="300", wholesale="", cat="Makeup")
        for url in ["/", "/shop/", "/shop/wholesale/", "/shop/?q=gloss", "/shop/?min=500", "/shop/?sort=price_low&in_stock=1",
                    "/shop/category/makeup/", p.get_absolute_url(), "/about/", "/faq/", "/contact/", "/track/", "/cart/", "/health/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get("/shop/?q=gloss"), "Lip Gloss")
        self.assertNotContains(self.client.get("/shop/?q=gloss"), "Rose Cream")
        self.assertNotContains(self.client.get("/shop/wholesale/"), "Lip Gloss")

    def test_coupons(self):
        p, v = self.make_product()
        Coupon.objects.create(code="SAVE10", percent_off=Decimal("10"), min_order=500)
        Coupon.objects.create(code="OLD", percent_off=Decimal("10"), ends_at=timezone.now() - timezone.timedelta(days=1))
        Coupon.objects.create(code="BIG", amount_off=Decimal("100"), min_order=999999)
        self.add_to_cart(v, 1)
        self.assertContains(self.client.post("/cart/coupon/", {"code": "save10"}, follow=True), "applied")
        self.assertContains(self.client.get("/cart/"), "KES 900")
        self.assertContains(self.client.post("/cart/coupon/", {"code": "OLD"}, follow=True), "expired")
        self.assertContains(self.client.post("/cart/coupon/", {"code": "BIG"}, follow=True), "Spend at least")
        self.assertContains(self.client.post("/cart/coupon/", {"code": "NOPE"}, follow=True), "not valid")


class DeliveryTests(Base):
    def test_nairobi_and_collection_are_free(self):
        self.assertEqual(
            delivery.quote("delivery", "Nairobi", "Nairobi")["fee"],
            Decimal("0.00"),
        )
        self.assertEqual(delivery.quote("collection")["fee"], Decimal("0.00"))

    def test_configured_destination_tariffs_and_fallback(self):
        cases = [
            ("Kiambu", "Thika", Decimal("200.00")),
            ("Nakuru", "Nakuru", Decimal("350.00")),
            ("Mombasa", "Mombasa", Decimal("500.00")),
            ("Kajiado", "Loitokitok", Decimal("500.00")),
        ]
        for county, town, expected_fee in cases:
            with self.subTest(county=county, town=town):
                result = delivery.quote("delivery", county, town)
                self.assertEqual(result["fee"], expected_fee)
                self.assertIsNone(result["distance_km"])

    def test_suspended_destination_does_not_fall_through_to_fallback(self):
        from apps.orders.models import DeliveryDestination

        destination = DeliveryDestination.objects.get(
            name="Kiambu, Ruiru & Thika"
        )
        destination.is_suspended = True
        destination.save()

        with self.assertRaises(delivery.DeliveryError):
            delivery.quote("delivery", "Kiambu", "Thika")

    def test_global_suspension_blocks_delivery_but_not_collection(self):
        from apps.core.models import BusinessSettings

        settings_obj = BusinessSettings.load()
        settings_obj.delivery_suspended = True
        settings_obj.save()

        with self.assertRaises(delivery.DeliveryError):
            delivery.quote("delivery", "Nairobi", "Nairobi")

        self.assertEqual(
            delivery.quote("collection")["fee"],
            Decimal("0.00"),
        )

    def test_unmatched_destination_without_fallback_is_rejected(self):
        from apps.orders.models import DeliveryDestination

        DeliveryDestination.objects.filter(is_fallback=True).delete()

        with self.assertRaises(delivery.DeliveryError):
            delivery.quote("delivery", "Kajiado", "Loitokitok")


class CheckoutOrderTests(Base):
    def setUp(self):
        super().setUp()
        DeliveryDestination.objects.create(
            name="Nairobi",
            town_aliases="Nairobi",
            min_fee=Decimal("0"),
            max_fee=Decimal("0"),
            customer_fee=Decimal("0"),
        )

    def test_guest_checkout_nairobi_creates_order_and_reserves_stock(self):
        p, v = self.make_product(stock=10)
        self.add_to_cart(v, 2)
        r = self.client.post("/checkout/", self.CHECKOUT)
        self.assertRedirects(r, "/checkout/review/")
        r = self.client.get("/checkout/review/")
        self.assertContains(r, "FREE")
        r = self.client.post("/checkout/review/")
        o = Order.objects.get()
        self.assertRedirects(r, f"/payments/pay/{o.number}/")
        self.assertEqual((o.subtotal, o.delivery_fee, o.total, o.status, o.payment_status), (Decimal("2000"), 0, Decimal("2000"), "new", "unpaid"))
        v.refresh_from_db()
        self.assertEqual(v.stock_qty, 8)
        self.assertTrue(StockMovement.objects.filter(variant=v, kind="sold", quantity=-2, reference=o.number).exists())
        self.assertEqual(self.client.session["cart"], {})
        self.assertEqual(self.client.get(f"/account/orders/{o.number}/").status_code, 200)

    def test_double_submit_creates_one_order(self):
        p, v = self.make_product(stock=10)
        self.add_to_cart(v, 1)
        self.client.post("/checkout/", self.CHECKOUT)
        key = self.client.session["checkout_key"]
        s = self.client.session
        cart_backup = dict(s["cart"])
        self.client.post("/checkout/review/")
        s = self.client.session
        s["cart"], s["checkout"], s["checkout_key"] = cart_backup, {k: v_ for k, v_ in self.CHECKOUT.items()}, key
        s.save()
        self.client.post("/checkout/review/")
        self.assertEqual(Order.objects.count(), 1)
        v.refresh_from_db()
        self.assertEqual(v.stock_qty, 9)

    def test_other_customers_cannot_view_order(self):
        p, v = self.make_product()
        self.add_to_cart(v)
        self.place_order()
        o = Order.objects.get()
        from django.test import Client
        stranger = Client()
        self.assertEqual(stranger.get(f"/account/orders/{o.number}/").status_code, 404)
        other = self.make_customer("x@example.com", "0700000009")
        stranger.force_login(other)
        self.assertEqual(stranger.get(f"/account/orders/{o.number}/").status_code, 404)
        self.assertEqual(stranger.post("/track/", {"number": o.number, "phone": "0799999999"}).context["order"], None)
        self.assertEqual(stranger.post("/track/", {"number": o.number, "phone": "0712345678"}).context["order"], o)

    def test_logged_in_checkout_links_order_to_account(self):
        u = self.make_customer()
        self.client.force_login(u)
        p, v = self.make_product()
        self.add_to_cart(v)
        self.place_order()
        self.assertEqual(Order.objects.get().user, u)
        self.assertContains(self.client.get("/account/orders/"), Order.objects.get().number)

    def test_guest_order_attached_when_registering_in_same_browser(self):
        p, v = self.make_product()
        self.add_to_cart(v)
        self.place_order()
        self.client.post("/account/register/", {"full_name": "Amina", "phone": "0712345678", "email": "amina@example.com", "password": "Str0ngPass!2026", "confirm_password": "Str0ngPass!2026"}, HTTP_HOST="127.0.0.1")
        self.assertIsNotNone(Order.objects.get().user)

    def test_collection_order_free_delivery(self):
        p, v = self.make_product()
        self.add_to_cart(v)
        self.place_order({**self.CHECKOUT, "delivery_method": "collection", "county": "", "town": "", "address": ""})
        o = Order.objects.get()
        self.assertEqual((o.delivery_fee, o.is_collection), (0, True))

    def test_outside_nairobi_uses_configured_destination_fee(self):
        p, v = self.make_product()
        self.add_to_cart(v)
        data = {
            **self.CHECKOUT,
            "county": "Kiambu",
            "town": "Thika",
            "address": "Main St",
        }
        self.client.post("/checkout/", data)
        self.client.post("/checkout/review/")

        order = Order.objects.get()
        self.assertEqual(order.delivery_destination, "Kiambu, Ruiru & Thika")
        self.assertEqual(order.delivery_fee, Decimal("200.00"))
        self.assertEqual(order.total, Decimal("1200.00"))
        self.assertIsNone(order.delivery_distance_km)

    def test_totals_with_coupon_and_tax(self):
        from apps.core.models import BusinessSettings
        s = BusinessSettings.load(); s.tax_percent = Decimal("16"); s.save()
        Coupon.objects.create(code="TEN", percent_off=Decimal("10"))
        p, v = self.make_product()
        self.add_to_cart(v, 1)
        self.client.post("/cart/coupon/", {"code": "TEN"})
        self.place_order()
        o = Order.objects.get()
        self.assertEqual((o.subtotal, o.discount, o.tax, o.total), (Decimal("1000"), Decimal("100"), Decimal("144.00"), Decimal("1044.00")))
        self.assertEqual(Coupon.objects.get(code="TEN").used_count, 1)

    def test_price_change_after_cart_is_respected_server_side(self):
        p, v = self.make_product()
        self.add_to_cart(v)
        Product.objects.filter(pk=p.pk).update(retail_price=Decimal("1200"))
        self.place_order()
        self.assertEqual(Order.objects.get().total, Decimal("1200"))

    def test_cannot_oversell_when_stock_changed_after_cart(self):
        p, v = self.make_product(stock=5)
        self.add_to_cart(v, 5)
        self.client.post("/checkout/", self.CHECKOUT)
        Variant.objects.filter(pk=v.pk).update(stock_qty=2)
        self.client.post("/checkout/review/")
        self.assertEqual(Order.objects.count(), 0)
        v.refresh_from_db()
        self.assertEqual(v.stock_qty, 2)

    def test_expire_unpaid_returns_stock(self):
        p, v = self.make_product(stock=5)
        self.add_to_cart(v, 2)
        self.place_order()
        Order.objects.update(created_at=timezone.now() - timezone.timedelta(minutes=45))
        self.assertEqual(expire_unpaid_orders(), 1)
        v.refresh_from_db()
        self.assertEqual((v.stock_qty, Order.objects.get().status), (5, "cancelled"))


class FulfilmentTests(Base):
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
        self.p, self.v = self.make_product(stock=10)
        self.add_to_cart(self.v, 2)
        self.place_order({**self.CHECKOUT, "payment_method": "mpesa"})
        self.order = Order.objects.get()
        self.manager = self.make_staff("m@example.com", roles=["Sales Staff"])
        self.packer = self.make_staff("p@example.com", roles=["Packing Staff"])
        self.dispatcher = self.make_staff("d@example.com", roles=["Dispatch Staff"])
        self.boss = self.make_staff("boss@example.com", super_admin=True)

    def test_cannot_confirm_unpaid_mpesa_order(self):
        with self.assertRaises(ValidationError):
            transition(self.order.pk, "confirmed", self.manager)

    def test_full_lifecycle_with_permissions(self):
        from apps.payments.services import record_manual_payment
        record_manual_payment(self.order.pk, 2000, "till", "TILL123", self.manager)
        self.order.refresh_from_db()
        self.assertEqual((self.order.status, self.order.payment_status), ("confirmed", "paid"))
        with self.assertRaises(ValidationError):
            transition(self.order.pk, "assigned", self.manager)
        self.order.assigned_to = self.packer; self.order.save()
        transition(self.order.pk, "assigned", self.manager)
        with self.assertRaises(PermissionDenied):
            transition(self.order.pk, "picking", self.dispatcher)
        transition(self.order.pk, "picking", self.packer)
        with self.assertRaises(ValidationError):
            transition(self.order.pk, "picking_verified", self.packer)
        self.order.items.update(picked_qty=2)
        for st, who in [("picking_verified", self.packer), ("packaging", self.packer), ("packed", self.packer),
                        ("final_verification", self.packer), ("ready_for_dispatch", self.packer),
                        ("dispatched", self.dispatcher), ("in_transit", self.dispatcher), ("delivered", self.dispatcher), ("completed", self.dispatcher)]:
            transition(self.order.pk, st, who)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "completed")
        self.assertGreaterEqual(self.order.events.count(), 12)
        with self.assertRaises(ValidationError):
            transition(self.order.pk, "picking", self.boss)

    def test_cannot_skip_steps(self):
        with self.assertRaises(ValidationError):
            transition(self.order.pk, "dispatched", self.boss)

    def test_cancel_releases_stock_once(self):
        transition(self.order.pk, "cancelled", self.manager)
        self.v.refresh_from_db()
        self.assertEqual(self.v.stock_qty, 10)
        with self.assertRaises(ValidationError):
            transition(self.order.pk, "cancelled", self.manager)
        self.v.refresh_from_db()
        self.assertEqual(self.v.stock_qty, 10)

    def test_packing_staff_only_see_assigned_orders_via_ui(self):
        self.login_staff(self.packer)
        self.assertEqual(self.client.get(f"/dashboard/orders/{self.order.number}/").status_code, 404)
        self.order.assigned_to = self.packer; self.order.save()
        self.assertEqual(self.client.get(f"/dashboard/orders/{self.order.number}/").status_code, 200)

    def test_order_action_endpoint_enforces_permissions(self):
        self.order.assigned_to = self.packer; self.order.status = "confirmed"; self.order.save()
        self.login_staff(self.packer)
        self.client.post(f"/dashboard/orders/{self.order.number}/action/", {"action": "transition", "to": "assigned"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "confirmed")
        self.client.post(f"/dashboard/orders/{self.order.number}/action/", {"action": "refund", "amount": "10", "reason": "x"})
        self.assertEqual(self.order.ledger.count(), 0)
