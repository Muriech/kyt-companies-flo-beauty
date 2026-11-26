from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from apps.core.models import BusinessSettings
from apps.core.utils import audit

from .forms import ApplyForm
from .models import Ambassador
from .services import capture_ref


def landing(request, slug):
    """Personal link: remembers the ambassador, then shows the shop with their name on it."""
    amb = get_object_or_404(Ambassador, slug=slug, status=Ambassador.APPROVED)
    capture_ref(request, slug)
    from apps.catalog.views import _base_qs
    return render(request, "ambassadors/landing.html", {"amb": amb, "products": _base_qs().filter(is_featured=True)[:8] or _base_qs()[:8]})


def about(request):
    return render(request, "ambassadors/about.html", {"enabled": BusinessSettings.load().ambassadors_enabled})


@login_required
def apply(request):
    if request.user.is_staff_member:
        return redirect("dashboard:home")
    s = BusinessSettings.load()
    existing = Ambassador.objects.filter(user=request.user).first()
    if existing:
        return redirect("ambassadors:me")
    if not s.ambassadors_enabled:
        messages.info(request, "The ambassador programme is not accepting applications right now.")
        return redirect("ambassadors:about")
    form = ApplyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        amb = form.save(commit=False)
        amb.user = request.user
        amb.slug = Ambassador.make_slug(amb.display_name)
        amb.commission_percent = s.default_commission_percent
        amb.save()
        audit(request, "ambassador.applied", amb)
        messages.success(request, "Application received! We will review it and email you.")
        return redirect("ambassadors:me")
    return render(request, "ambassadors/apply.html", {"form": form})


@login_required
def me(request):
    amb = Ambassador.objects.filter(user=request.user).first()
    if amb is None:
        return redirect("ambassadors:apply")
    link = request.build_absolute_uri(f"/a/{amb.slug}/")
    return render(request, "ambassadors/me.html", {"amb": amb, "link": link, "t": amb.totals(),
                                                    "commissions": amb.commissions.select_related("order")[:50], "payouts": amb.payouts.all()[:20]})
