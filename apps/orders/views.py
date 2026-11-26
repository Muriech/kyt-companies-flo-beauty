import uuid
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import Variant
from apps.core.utils import normalize_phone, ratelimit

from . import cart as cartlib
from . import delivery
from .access import order_for_request
from .forms import CheckoutForm
from .models import Order
from .services import OrderError, create_order
from .tracking import tracking_steps


def _int(value, default=1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ cart

def cart_view(request):
    lines = cartlib.get_lines(request.session)
    summary = cartlib.summarize(lines, request.user, request.session.get("coupon", ""))
    return render(request, "shop/cart.html", {"lines": lines, "s": summary, "coupon_code": request.session.get("coupon", "")})


@require_POST
def cart_add(request):
    variant = get_object_or_404(Variant.objects.select_related("product", "product__category"), pk=_int(request.POST.get("variant_id"), 0))
    qty = max(_int(request.POST.get("qty"), 1), 1)
    if not (variant.is_active and variant.product.is_active and variant.product.category.is_active):
        raise Http404
    in_cart = cartlib.raw_cart(request.session).get(str(variant.pk), 0)
    if variant.stock_qty <= 0:
        messages.error(request, f"Sorry, {variant} is out of stock.")
    elif in_cart + qty > variant.stock_qty:
        cartlib.set_qty(request.session, variant.pk, variant.stock_qty)
        messages.warning(request, f"Only {variant.stock_qty} of {variant} available. We set your cart to that amount.")
    else:
        cartlib.add(request.session, variant, qty)
        messages.success(request, f"Added {variant} to your cart.")
    if request.POST.get("next") == "cart":
        return redirect("orders:cart")
    return redirect(request.META.get("HTTP_REFERER") or "orders:cart")


@require_POST
def cart_update(request):
    variant = get_object_or_404(Variant, pk=_int(request.POST.get("variant_id"), 0))
    qty = _int(request.POST.get("qty"), 1)
    if qty > variant.stock_qty:
        qty = variant.stock_qty
        messages.warning(request, f"Only {variant.stock_qty} available.")
    cartlib.set_qty(request.session, variant.pk, qty)
    return redirect("orders:cart")


@require_POST
def cart_remove(request):
    cartlib.set_qty(request.session, _int(request.POST.get("variant_id"), 0), 0)
    return redirect("orders:cart")


@require_POST
def cart_clear(request):
    cartlib.clear(request.session)
    return redirect("orders:cart")


@require_POST
@ratelimit("coupon", limit=20, window=300)
def coupon_apply(request):
    code = request.POST.get("code", "").strip().upper()
    lines = cartlib.get_lines(request.session)
    s = cartlib.summarize(lines, request.user, code)
    if s["coupon"]:
        request.session["coupon"] = code
        messages.success(request, f"Coupon {code} applied.")
    else:
        request.session.pop("coupon", None)
        messages.error(request, s["coupon_error"] or "Enter a coupon code.")
    return redirect("orders:cart")


@require_POST
def coupon_remove(request):
    request.session.pop("coupon", None)
    return redirect("orders:cart")


# ------------------------------------------------------------------ checkout

def _initial_from_user(request):
    u = request.user
    if u.is_authenticated and not u.is_staff_member:
        init = {"name": u.full_name, "phone": u.phone or "", "email": u.email}
        aid = request.GET.get("address")
        addr = u.addresses.filter(pk=aid).first() if aid and aid.isdigit() else u.addresses.filter(is_default=True).first()
        if addr:
            init.update(county=addr.county, town=addr.town, estate=addr.estate, address=addr.street,
                        lat=addr.latitude, lng=addr.longitude, notes=addr.instructions)
            if addr.phone:
                init["phone"] = addr.phone
        return init
    return {}


def checkout(request):
    lines = cartlib.get_lines(request.session)
    if not lines:
        messages.info(request, "Your cart is empty.")
        return redirect("catalog:shop")
    if any(l.problem for l in lines):
        messages.error(request, "Please fix the stock problems in your cart first.")
        return redirect("orders:cart")
    data = request.session.get("checkout")
    form = CheckoutForm(request.POST or None, initial=data or _initial_from_user(request))
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        request.session["checkout"] = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in d.items() if v is not None}
        request.session["checkout_key"] = request.session.get("checkout_key") or uuid.uuid4().hex
        return redirect("orders:checkout_review")
    addresses = request.user.addresses.all() if request.user.is_authenticated and not request.user.is_staff_member else []
    from django.conf import settings
    return render(request, "shop/checkout.html", {"form": form, "lines": lines, "addresses": addresses,
                                                   "s": cartlib.summarize(lines, request.user, request.session.get("coupon", "")),
                                                   "maps_key": settings.GOOGLE_MAPS_BROWSER_KEY})


def _info(data):
    lat = Decimal(data["lat"]) if data.get("lat") else None
    lng = Decimal(data["lng"]) if data.get("lng") else None
    return {"name": data["name"], "phone": data["phone"], "email": data.get("email", ""),
            "delivery_method": data["delivery_method"], "county": data.get("county", ""), "town": data.get("town", ""),
            "estate": data.get("estate", ""), "address": data.get("address", ""), "lat": lat, "lng": lng,
            "notes": data.get("notes", "")}


@ratelimit("checkout", limit=20, window=300)
def checkout_review(request):
    data = request.session.get("checkout")
    lines = cartlib.get_lines(request.session)
    if not data or not lines:
        return redirect("orders:checkout")
    info = _info(data)
    quote_error, quote = "", None
    try:
        quote = delivery.quote(info["delivery_method"], info["county"], info["town"], info["estate"], info["address"], info["lat"], info["lng"])
    except delivery.DeliveryError as e:
        quote_error = str(e)
    coupon = request.session.get("coupon", "")
    summary = cartlib.summarize(lines, request.user, coupon, quote["fee"] if quote else Decimal("0.00"))
    if request.method == "POST":
        if quote is None:
            messages.error(request, quote_error)
        elif summary["has_problem"]:
            messages.error(request, "Some items in your cart are no longer available in that quantity.")
            return redirect("orders:cart")
        else:
            try:
                order, created = create_order(
                    session=request.session, user=request.user if request.user.is_authenticated and not request.user.is_staff_member else None,
                    info=info, payment_method=data.get("payment_method", Order.MPESA), coupon_code=coupon,
                    idempotency_key=request.session.get("checkout_key"), quote=quote)
            except OrderError as e:
                messages.error(request, str(e))
                return redirect("orders:cart")
            if not order.user_id:
                ids = request.session.get("guest_orders", [])
                request.session["guest_orders"] = ids + [order.pk]
            cartlib.clear(request.session)
            for k in ("checkout", "checkout_key"):
                request.session.pop(k, None)
            if order.payment_method == Order.MPESA:
                return redirect("payments:pay", number=order.number)
            messages.success(request, "Order placed! We will confirm it shortly.")
            return redirect("orders:detail", number=order.number)
    return render(request, "shop/checkout_review.html", {"info": info, "lines": lines, "s": summary, "quote": quote,
                                                         "quote_error": quote_error, "payment_method": data.get("payment_method")})


# ------------------------------------------------------------------ customer order pages

@login_required
def my_orders(request):
    if request.user.is_staff_member:
        return redirect("dashboard:home")
    return render(request, "customers/orders.html", {"orders": request.user.orders.all()[:100]})


def detail(request, number):
    order = order_for_request(request, number)
    return render(request, "orders/detail.html", {"order": order, "steps": tracking_steps(order),
                                                  "maps_link": _maps_link(order)})


def _maps_link(order):
    if order.latitude is not None and order.longitude is not None:
        return f"https://www.google.com/maps/search/?api=1&query={order.latitude},{order.longitude}"
    return ""


@ratelimit("track", limit=15, window=300)
def track(request):
    order, error = None, ""
    if request.method == "POST":
        number = request.POST.get("number", "").strip().upper()
        phone = normalize_phone(request.POST.get("phone", ""))
        order = Order.objects.filter(number=number, customer_phone=phone).prefetch_related("events").first() if phone else None
        if order is None:
            error = "We could not find an order with that number and phone."
    return render(request, "orders/track.html", {"order": order, "error": error,
                                                 "steps": tracking_steps(order) if order else [],
                                                 "maps_link": _maps_link(order) if order else ""})


def receipt(request, number):
    order = order_for_request(request, number)
    return render(request, "orders/receipt.html", {"order": order})
