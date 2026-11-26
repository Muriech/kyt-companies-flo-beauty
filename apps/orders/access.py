from django.http import Http404

from .models import Order


def order_for_request(request, number):
    """Customers see their own orders; guests see orders placed in this browser session. Everyone else gets 404."""
    order = Order.objects.filter(number=number).prefetch_related("items", "events").first()
    if order is None:
        raise Http404
    u = request.user
    if u.is_authenticated and not u.is_staff_member and order.user_id == u.pk:
        return order
    if order.pk in request.session.get("guest_orders", []):
        return order
    raise Http404
