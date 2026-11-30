
import time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from apps.accounts.models import Permission, Role
from apps.catalog.models import Category, Product, Variant
from apps.core.models import BusinessSettings
from apps.orders.models import DeliveryDestination

User = get_user_model()


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.client.defaults["HTTP_HOST"] = "127.0.0.1"
        BusinessSettings.load()
        self.create_delivery_destinations()

    def create_delivery_destinations(self):
        destinations = [
            {
                "name": "Nairobi County",
                "county_aliases": "Nairobi\nNairobi County",
                "is_county_wide": True,
                "fee": "0.00",
            },
            {
                "name": "Kiambu, Ruiru & Thika",
                "town_aliases": "Kiambu\nKiambu Town\nRuiru\nThika",
                "fee": "200.00",
            },
            {
                "name": "Machakos, Athi River & Kitengela",
                "town_aliases": "Machakos\nAthi River\nKitengela",
                "fee": "250.00",
            },
            {
                "name": "Nakuru & Naivasha",
                "town_aliases": "Nakuru\nNaivasha",
                "fee": "350.00",
            },
            {
                "name": "Nyeri",
                "town_aliases": "Nyeri",
                "fee": "350.00",
            },
            {
                "name": "Kisumu & Eldoret",
                "town_aliases": "Kisumu\nEldoret",
                "fee": "450.00",
            },
            {
                "name": "Mombasa",
                "town_aliases": "Mombasa",
                "fee": "500.00",
            },
            {
                "name": "Other towns",
                "is_fallback": True,
                "fee": "500.00",
            },
        ]

        for item in destinations:
            fee = Decimal(item.pop("fee"))
            DeliveryDestination.objects.create(
                min_fee=Decimal("0.00"),
                max_fee=fee,
                customer_fee=fee,
                **item,
            )

    def make_product(self, name="Rose Cream", sku="RC1", retail="1000", wholesale="800", min_ws=6, stock=20, cat="Skincare", **kw):
        category, _ = Category.objects.get_or_create(name=cat)
        p = Product.objects.create(name=name, sku=sku, category=category, retail_price=Decimal(retail),
                                   wholesale_price=Decimal(wholesale) if wholesale else None, min_wholesale_qty=min_ws, **kw)
        v = Variant.objects.create(product=p, name="Default", sku=sku, stock_qty=stock)
        return p, v

    def make_customer(self, email="amina@example.com", phone="0712345678", password="Str0ngPass!", name="Amina Wanjiku"):
        return User.objects.create_customer(email, password, full_name=name, phone=phone)

    def make_staff(self, email="staff@example.com", perms=(), roles=(), super_admin=False):
        if super_admin:
            u = User.objects.create_super_admin(email, "Str0ngPass!", full_name="Boss")
        else:
            u = User.objects.create_staff(email, "Str0ngPass!", full_name="Staff " + email.split("@")[0])
            if perms:
                u.extra_permissions.set(Permission.objects.filter(codename__in=perms))
            for r in roles:
                u.roles.add(Role.objects.get(name=r))
        return u

    def login_staff(self, user):
        self.client.force_login(user, backend="apps.accounts.backends.EmailOrPhoneBackend")
        s = self.client.session
        s["active_staff_workspace"] = "kyt"
        s["staff_login_at"] = time.time()
        s["staff_last_activity"] = time.time()
        s["active_staff_workspace"] = "kyt"
        s.save()

    CHECKOUT = {"name": "Amina Wanjiku", "phone": "0712345678", "email": "amina@example.com", "delivery_method": "delivery",
                "county": "Nairobi", "town": "Nairobi", "estate": "CBD", "address": "Kimathi House", "payment_method": "mpesa"}

    def add_to_cart(self, variant, qty=1):
        return self.client.post("/cart/add/", {"variant_id": variant.pk, "qty": qty, "next": "cart"})

    def place_order(self, data=None):
        self.client.post("/checkout/", data or self.CHECKOUT)
        return self.client.post("/checkout/review/")
