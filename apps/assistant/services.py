
"""
FLO AI assistants for MAISON BELLE Beauty.

AI answers are grounded in database facts. The assistant must never invent
prices, stock, order status, delivery fees or payment status.
"""

import logging
import re
from datetime import timedelta

import requests
from django.conf import settings
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from apps.catalog.models import Product
from apps.core.models import BusinessSettings
from apps.orders.models import Order

log = logging.getLogger(__name__)

RULES = (
    "Rules: use ONLY the facts in the 'Live data' section. "
    "If the answer is not there, say you do not have that information "
    "and suggest contacting the shop. Never guess prices, stock, order "
    "status, delivery fees or payment status. Be brief and friendly. "
    "Prices are in Kenyan Shillings (KES)."
)


class AIUnavailable(Exception):
    pass


def _call(system, history, message):
    """Send a grounded conversation to Google Gemini."""

    if not settings.AI_API_KEY:
        raise AIUnavailable("The AI assistant is not set up yet.")

    contents = []

    # Safely process the last six conversation-history entries.
    if isinstance(history, list):
        for item in history[-6:]:
            if not isinstance(item, dict):
                continue

            role = item.get("role")
            content = item.get("content", "")

            if role in ("user", "assistant") and content:
                contents.append({
                    "role": "user" if role == "user" else "model",
                    "parts": [{"text": str(content)[:1500]}],
                })

    contents.append({
        "role": "user",
        "parts": [{"text": str(message)[:1000]}],
    })

    try:
        response = requests.post(
            settings.AI_API_URL,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": settings.AI_API_KEY,
            },
            timeout=(10, 60),
            json={
                "systemInstruction": {
                    "parts": [{"text": system}]
                },
                "contents": contents,
                "generationConfig": {
                    "maxOutputTokens": 600,
                    "temperature": 0.4,
                },
            },
        )

        response.raise_for_status()
        data = response.json()

        candidates = data.get("candidates", [])

        if not candidates:
            raise ValueError("Gemini returned no response candidates.")

        parts = candidates[0].get("content", {}).get("parts", [])

        answer = "".join(
            part.get("text", "")
            for part in parts
            if part.get("text")
        ).strip()

        if not answer:
            raise ValueError("Gemini returned an empty response.")

        return answer

    except Exception as exc:
        log.warning(
            "Gemini AI request failed (%s).",
            type(exc).__name__,
        )

        raise AIUnavailable(
            "The assistant is unavailable right now. Please try again shortly."
        )


def _keywords(text):
    return [
        word
        for word in re.findall(r"[a-zA-Z0-9]{3,}", text.lower())
    ][:6]


def _product_facts(message):
    query = Q()

    for word in _keywords(message):
        query |= (
            Q(name__icontains=word)
            | Q(brand__name__icontains=word)
            | Q(category__name__icontains=word)
            | Q(description__icontains=word)
        )

    products = (
        Product.objects.visible()
        .with_stock()
        .select_related("category", "brand")
    )

    products = (
        products.filter(query)[:8]
        if query
        else products.filter(is_featured=True)[:8]
    )

    lines = []

    for product in products:
        stock = (
            "in stock"
            if (product.total_stock or 0) > 0
            else "OUT OF STOCK"
        )

        wholesale = (
            f"; wholesale KES {product.wholesale_price} "
            f"from {product.min_wholesale_qty} units"
            if product.wholesale_price is not None
            else ""
        )

        lines.append(
            f"- {product.name} ({product.category.name}"
            f"{', ' + product.brand.name if product.brand else ''}): "
            f"retail KES {product.discounted_retail}{wholesale}; "
            f"{stock}. {product.description[:120]}"
        )

    return "\n".join(lines) or "No matching products found."


def customer_reply(user, message, history):
    """Generate a customer-facing answer using verified shop data."""

    business = BusinessSettings.load()

    facts = [
        (
            f"Shop: {business.business_name}. "
            f"Address: {business.address}. "
            f"Phone: {business.phone or 'not listed'}. "
            f"Hours: {business.opening_hours or 'not listed'}."
        ),
        (
            f"Delivery: free inside {business.free_delivery_county} County "
            "and free for shop collection. Outside, the fee depends on "
            "road distance and is shown at checkout."
        ),
        "Payment: M-Pesa at checkout.",
        "Products matching the question:\n" + _product_facts(message),
    ]

    match = re.search(r"FLO-[0-9A-F]{6}", message.upper())

    if match:
        if user.is_authenticated and not user.is_staff_member:
            order = Order.objects.filter(
                number=match.group(0),
                user=user,
            ).first()

            facts.append(
                (
                    f"Order {order.number}: "
                    f"status {order.get_status_display()}, "
                    f"payment {order.get_payment_status_display()}, "
                    f"total KES {order.total}."
                )
                if order
                else "That order number was not found on this customer's account."
            )
        else:
            facts.append(
                "The customer is not logged in, so order details cannot "
                "be shown. Tell them to log in or use the Track Order page."
            )

    system = (
        f"You are FLO, the shopping assistant for "
        f"{business.business_name}. {RULES}\n\n"
        "Live data:\n" + "\n".join(facts)
    )

    return _call(system, history, message)


def admin_reply(user, message, history):
    """Only data the staff member is already allowed to see is provided."""

    now = timezone.localtime()

    today = now.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    facts = []

    if user.has_perm_code("reports.sales"):
        paid = (
            Order.objects.filter(payment_status=Order.PAID)
            .exclude(status=Order.CANCELLED)
        )

        def total(queryset):
            return queryset.aggregate(
                amount=Sum("total"),
                count=Count("id"),
            )

        daily = total(paid.filter(created_at__gte=today))

        weekly = total(
            paid.filter(created_at__gte=today - timedelta(days=6))
        )

        monthly = total(
            paid.filter(
                created_at__gte=today.replace(day=1)
            )
        )

        facts.append(
            f"Sales (paid orders): today KES {daily['amount'] or 0} "
            f"({daily['count']} orders); last 7 days "
            f"KES {weekly['amount'] or 0} ({weekly['count']}); "
            f"this month KES {monthly['amount'] or 0} "
            f"({monthly['count']})."
        )

        from apps.orders.models import OrderItem

        top_products = (
            OrderItem.objects.filter(
                order__in=paid.filter(
                    created_at__gte=today - timedelta(days=29)
                )
            )
            .values("product_name")
            .annotate(units=Sum("quantity"))
            .order_by("-units")[:5]
        )

        facts.append(
            "Top products last 30 days: "
            + ", ".join(
                f"{item['product_name']} ({item['units']} units)"
                for item in top_products
            )
        )

    if user.has_perm_code("orders.view"):
        orders_by_status = (
            Order.objects.values_list("status")
            .annotate(count=Count("id"))
        )

        facts.append(
            "Orders by status: "
            + ", ".join(
                f"{dict(Order.STATUSES)[status]} {count}"
                for status, count in orders_by_status
            )
        )

    if user.has_perm_code("inventory.view"):
        from apps.catalog.models import Variant

        low_stock = (
            Variant.objects.filter(
                is_active=True,
                stock_qty__lte=F("product__low_stock_threshold"),
            )
            .select_related("product")[:15]
        )

        facts.append(
            "Low or out of stock: "
            + ", ".join(
                f"{variant} ({variant.stock_qty})"
                for variant in low_stock
            )
        )

    if not facts:
        facts.append(
            "This staff member has no permission to see sales, "
            "orders or stock data, so say you cannot help with business data."
        )

    system = (
        f"You are the business analyst assistant for "
        f"{BusinessSettings.load().business_name}. {RULES}\n\n"
        "Live data (the only data this staff member may see):\n"
        + "\n".join(facts)
    )

    return _call(system, history, message)
