from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.utils import audit
from apps.payments.models import LedgerEntry

from .forms import AddressForm, ProfileForm
from .models import Address


def customer_required(view):
    @login_required
    def wrapper(request, *a, **kw):
        if request.user.is_staff_member:
            return redirect("dashboard:home")
        return view(request, *a, **kw)
    wrapper.__name__ = view.__name__
    return wrapper


@customer_required
def account(request):
    return render(request, "customers/account.html", {"recent": request.user.orders.all()[:5],"addresses": request.user.addresses.all()[:3]})


@customer_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("customers:profile")
    return render(request, "customers/profile.html", {"form": form})


@customer_required
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    for f in form.fields.values():
        f.widget.attrs["class"] = "form-control"
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        audit(request, "customer.password_changed", user)
        messages.success(request, "Password changed.")
        return redirect("customers:account")
    return render(request, "customers/change_password.html", {"form": form})


@customer_required
def addresses(request):
    return render(request, "customers/addresses.html", {"addresses": request.user.addresses.all()})


@customer_required
def address_edit(request, pk=None):
    instance = get_object_or_404(Address, pk=pk, user=request.user) if pk else None
    form = AddressForm(request.POST or None, instance=instance,
                       initial={} if instance else {"full_name": request.user.full_name, "phone": request.user.phone})
    if request.method == "POST" and form.is_valid():
        addr = form.save(commit=False)
        addr.user = request.user
        addr.save()
        messages.success(request, "Address saved.")
        return redirect("customers:addresses")
    return render(request, "customers/address_form.html", {"form": form, "editing": bool(instance)})


@customer_required
@require_POST
def address_delete(request, pk):
    get_object_or_404(Address, pk=pk, user=request.user).delete()
    messages.success(request, "Address removed.")
    return redirect("customers:addresses")


@customer_required
def payment_history(request):
    entries = LedgerEntry.objects.filter(order__user=request.user, entry_type__in=["payment", "refund"]).select_related("order")[:100]
    return render(request, "customers/payments.html", {"entries": entries})


@customer_required
def notifications(request):
    items = list(request.user.notifications.all()[:50])
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return render(request, "customers/notifications.html", {"items": items})
