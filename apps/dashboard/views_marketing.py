import csv

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.ambassadors.models import Ambassador
from apps.ambassadors.services import record_payout
from apps.core.models import Subscriber
from apps.core.services import notify
from apps.core.utils import audit

from .access import staff_required
from .forms import AmbassadorForm, PayoutForm


@staff_required("ambassadors.manage")
def ambassadors(request):
    status = request.GET.get("status", "")
    qs = Ambassador.objects.select_related("user").annotate(order_count=Count("orders"))
    if status:
        qs = qs.filter(status=status)
    rows = [(a, a.totals()) for a in qs]
    return render(request, "dashboard/ambassadors.html", {"rows": rows, "status": status, "pending": Ambassador.objects.filter(status="pending").count()})


@staff_required("ambassadors.manage")
def ambassador_detail(request, pk):
    amb = get_object_or_404(Ambassador.objects.select_related("user"), pk=pk)
    old_status = amb.status
    form = AmbassadorForm(request.POST or None, instance=amb)
    if request.method == "POST" and form.is_valid():
        amb = form.save()
        audit(request, "ambassador.updated", amb, status=amb.status, commission=amb.commission_percent)
        if old_status != amb.status and amb.status == Ambassador.APPROVED:
            notify(amb.user, "You are now a FLO Beauty ambassador!", f"Your personal link: /a/{amb.slug}/ . Commission: {amb.commission_percent}%.", link="/ambassador/me/")
        messages.success(request, "Saved. A new commission rate only applies to future orders.")
        return redirect("dashboard:ambassador_detail", pk=pk)
    can_pay = request.user.has_perm_code("ambassadors.payout")
    return render(request, "dashboard/ambassador_detail.html", {
        "amb": amb, "form": form, "t": amb.totals(), "can_pay": can_pay, "pay_form": PayoutForm(),
        "commissions": amb.commissions.select_related("order")[:100], "payouts": amb.payouts.select_related("created_by")[:50]})


@require_POST
@staff_required("ambassadors.payout")
def ambassador_payout(request, pk):
    form = PayoutForm(request.POST)
    if form.is_valid():
        try:
            d = form.cleaned_data
            record_payout(pk, d["amount"], d["method"], d["reference"], request.user, request)
            messages.success(request, "Payout recorded. (Remember: this records money you already sent.)")
        except ValidationError as e:
            messages.error(request, e.messages[0])
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("dashboard:ambassador_detail", pk=pk)


@staff_required("promotions.manage")
def subscribers(request):
    qs = Subscriber.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(email__icontains=q)
    if request.GET.get("csv"):
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="subscribers.csv"'
        w = csv.writer(resp)
        w.writerow(["Email", "Subscribed on"])
        for s in qs.filter(is_active=True):
            w.writerow([s.email, s.created_at.date()])
        audit(request, "report.exported", None, report="subscribers")
        return resp
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    return render(request, "dashboard/subscribers.html", {"page": page, "q": q, "active": Subscriber.objects.filter(is_active=True).count()})


@require_POST
@staff_required("promotions.manage")
def subscriber_delete(request, pk):
    s = get_object_or_404(Subscriber, pk=pk)
    audit(request, "subscriber.deleted", None, email=s.email)
    s.delete()
    messages.success(request, "Subscriber removed.")
    return redirect("dashboard:subscribers")
