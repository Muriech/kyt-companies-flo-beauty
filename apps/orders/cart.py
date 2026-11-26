"""Session cart. Only variant ids and quantities are stored; prices are always recalculated from the database."""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError

from apps.catalog.models import Variant
from apps.catalog.pricing import unit_price
from apps.core.models import BusinessSettings

from .models import Coupon

MAX_PER_LINE = 1000


@dataclass
class Line:
    variant: Variant
    qty: int
    unit: Decimal
    is_wholesale: bool
    problem: str = ""

    @property
    def total(self):
        return (self.unit * self.qty).quantize(Decimal("0.01"))


def raw_cart(session):
    cart = session.get("cart")
    if not isinstance(cart, dict):
        cart = {}
        session["cart"] = cart
    return cart


def add(session, variant, qty):
    cart = raw_cart(session)
    key = str(variant.pk)
    cart[key] = min(cart.get(key, 0) + qty, MAX_PER_LINE)
    session.modified = True


def set_qty(session, variant_id, qty):
    cart = raw_cart(session)
    if qty <= 0:
        cart.pop(str(variant_id), None)
    else:
        cart[str(variant_id)] = min(qty, MAX_PER_LINE)
    session.modified = True


def clear(session):
    session["cart"] = {}
    session.pop("coupon", None)
    session.modified = True


def get_lines(session):
    cart = raw_cart(session)
    ids = [int(k) for k in cart if str(k).isdigit()]
    variants = {v.pk: v for v in Variant.objects.filter(pk__in=ids).select_related("product", "product__category")}
    lines = []
    for vid in ids:
        v = variants.get(vid)
        qty = cart[str(vid)]
        if v is None or not v.is_active or not v.product.is_active or not v.product.category.is_active:
            cart.pop(str(vid), None)
            session.modified = True
            continue
        unit, wholesale = unit_price(v, qty)
        problem = ""
        if v.stock_qty <= 0:
            problem = "Out of stock"
        elif qty > v.stock_qty:
            problem = f"Only {v.stock_qty} left"
        lines.append(Line(v, qty, unit, wholesale, problem))
    return lines


def summarize(lines, user=None, coupon_code="", delivery_fee=Decimal("0.00")):
    s = BusinessSettings.load()
    subtotal = sum((l.total for l in lines), Decimal("0.00"))
    discount, coupon, coupon_error = Decimal("0.00"), None, ""
    if coupon_code:
        coupon = Coupon.objects.filter(code=coupon_code.strip().upper()).first()
        try:
            if coupon is None:
                raise ValidationError("That coupon code is not valid.")
            discount = coupon.validate_for(subtotal, user)
        except ValidationError as e:
            coupon_error, coupon, discount = e.messages[0], None, Decimal("0.00")
    taxable = subtotal - discount
    tax = (taxable * s.tax_percent / Decimal(100)).quantize(Decimal("0.01"))
    total = (taxable + tax + delivery_fee).quantize(Decimal("1"), rounding=ROUND_HALF_UP).quantize(Decimal("0.01"))  # whole shillings (M-Pesa)
    return {"subtotal": subtotal, "discount": discount, "tax": tax, "delivery_fee": delivery_fee, "total": total,
            "coupon": coupon, "coupon_error": coupon_error, "has_problem": any(l.problem for l in lines)}
