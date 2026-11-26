
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.catalog.models import Brand, Category, Variant
from apps.core.models import Article, AuditLog, Banner, BusinessSettings, ContentPage
from apps.core.utils import audit
from apps.orders.models import Coupon, DeliveryDestination, Order, OrderItem
from apps.payments import mpesa
from apps.payments.models import LedgerEntry

from . import forms as f
from .access import staff_required


class Crud:
    def __init__(
        self, key, model, form, perm, title, columns,
        can_delete=True, hint="", can_add=True
    ):
        self.key = key
        self.model = model
        self.form = form
        self.perm = perm
        self.title = title
        self.columns = columns
        self.can_delete = can_delete
        self.can_add = can_add
        self.hint = hint

    def _row(self, obj):
        out = []
        for _, attr in self.columns:
            v = attr(obj) if callable(attr) else getattr(obj, attr)
            out.append(
                "Yes" if v is True
                else "No" if v is False
                else ("" if v is None else v)
            )
        return out

    def list(self, request):
        rows = [(o, self._row(o)) for o in self.model.objects.all()]
        return render(
            request,
            "dashboard/crud_list.html",
            {
                "c": self,
                "rows": rows,
                "headers": [h for h, _ in self.columns],
            },
        )

    def edit(self, request, pk=None):
        obj = get_object_or_404(self.model, pk=pk) if pk else None

        if obj is None and not self.can_add:
            raise PermissionDenied

        form = self.form(
            request.POST or None,
            request.FILES or None,
            instance=obj,
        )

        if request.method == "POST" and form.is_valid():
            saved = form.save()
            audit(request, f"{self.key}.saved", saved)
            messages.success(request, "Saved.")
            return redirect(f"dashboard:{self.key}_list")

        return render(
            request,
            "dashboard/crud_form.html",
            {"c": self, "form": form, "obj": obj},
        )

    def delete(self, request, pk):
        if not self.can_delete:
            messages.error(
                request,
                "This record cannot be deleted. Deactivate it instead."
            )
            return redirect(f"dashboard:{self.key}_list")

        obj = get_object_or_404(self.model, pk=pk)

        try:
            audit(request, f"{self.key}.deleted", obj)
            obj.delete()
            messages.success(request, "Deleted.")
        except Exception:
            messages.error(
                request,
                "This item is in use and cannot be deleted."
            )

        return redirect(f"dashboard:{self.key}_list")


CRUDS = [
    Crud(
        "category",
        Category,
        f.CategoryForm,
        "categories.manage",
        "Categories",
        [("Name", "name"), ("Visible", "is_active")],
    ),

    Crud(
        "brand",
        Brand,
        f.BrandForm,
        "categories.manage",
        "Brands",
        [("Name", "name")],
    ),

    Crud(
        "coupon",
        Coupon,
        f.CouponForm,
        "promotions.manage",
        "Coupons",
        [
            ("Code", "code"),
            (
                "Discount",
                lambda c: f"{c.percent_off}%"
                if c.percent_off else f"KES {c.amount_off}"
            ),
            ("Used", lambda c: f"{c.used_count}/{c.usage_limit or '∞'}"),
            ("Active", "is_active"),
        ],
    ),

    Crud(
        "destination",
        DeliveryDestination,
        f.DeliveryDestinationForm,
        "delivery.configure",
        "Delivery destinations & fees",
        [
            ("Destination", "name"),
            ("County-wide", "is_county_wide"),
            ("Customer fee (KES)", "customer_fee"),
            ("Active", "is_active"),
            ("Suspended", "is_suspended"),
            ("Fallback", "is_fallback"),
        ],
        can_delete=False,
        can_add=True,
        hint=(
            "Configure customer delivery fees by destination. "
            "Use exact town aliases or county-wide matching where appropriate. "
            "Deactivate or suspend destinations instead of deleting them. "
            "Shop collection remains free."
        ),
    ),

    Crud(
        "banner",
        Banner,
        f.BannerForm,
        "settings.manage",
        "Homepage banners",
        [
            ("Title", "title"),
            ("Order", "position"),
            ("Showing", "is_active"),
        ],
        hint=(
            "Slides shown at the top of your home page. "
            "Best image size: wide, about 1600 x 500."
        ),
    ),

    Crud(
        "article",
        Article,
        f.ArticleForm,
        "settings.manage",
        "Blog / beauty tips",
        [
            ("Title", "title"),
            ("Published", "is_published"),
            ("Date", lambda a: a.published_at.date()),
        ],
        hint="Articles appear at /blog/ once ticked as published.",
    ),

    Crud(
        "page",
        ContentPage,
        f.ContentPageForm,
        "settings.manage",
        "Website pages",
        [
            ("Page", "title"),
            ("Address", lambda p: p.slug),
        ],
        can_delete=False,
        hint="Edit the About, FAQ and policy pages shown on your website.",
    ),
]


# ------------------------------------------------------------------
# Settings & integrations


@staff_required("settings.manage")
def settings_view(request):
    s = BusinessSettings.load()
    form = f.SettingsForm(request.POST or None, instance=s)

    if request.method == "POST" and form.is_valid():
        form.save()
        audit(
            request,
            "settings.changed",
            s,
            fields=",".join(form.changed_data),
        )
        messages.success(request, "Settings saved.")
        return redirect("dashboard:settings")

    c = settings.MPESA

    status = [
        (
            "M-Pesa payments",
            mpesa.configured(),
            f"Environment: {c['ENVIRONMENT']}. Needs MPESA_* values in the .env file.",
        ),
        (
            "Google Maps (directions and location)",
            bool(settings.GOOGLE_MAPS_API_KEY),
            "Used for map and directions features. Destination delivery fees no longer depend on road-distance pricing.",
        ),
        (
            "Google Maps (map on checkout)",
            bool(settings.GOOGLE_MAPS_BROWSER_KEY),
            "Optional. GOOGLE_MAPS_BROWSER_KEY.",
        ),
        (
            "Email sending",
            settings.EMAIL_BACKEND.endswith("smtp.EmailBackend"),
            "Needs EMAIL_HOST, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD. Without it, emails only print in the server log, and staff login codes will not arrive.",
        ),
        (
            "AI assistant",
            bool(settings.AI_API_KEY),
            "Needs AI_API_KEY.",
        ),
        (
            "Redis / background jobs",
            bool(settings.REDIS_URL),
            "Needs REDIS_URL.",
        ),
    ]

    return render(
        request,
        "dashboard/settings.html",
        {"form": form, "status": status},
    )


@staff_required("settings.manage")
def website_customization_view(request):
    s = BusinessSettings.load()

    form = f.WebsiteCustomizationForm(
        request.POST or None,
        request.FILES or None,
        instance=s,
    )

    if request.method == "POST" and form.is_valid():
        saved = form.save()
        audit(
            request,
            "website.customization.changed",
            saved,
            fields=",".join(form.changed_data),
        )
        messages.success(request, "Website customization saved.")
        return redirect("dashboard:website_customization")

    return render(
        request,
        "dashboard/website_customization.html",
        {
            "form": form,
            "content_pages": [
                {"label": "About Us", "page": ContentPage.objects.filter(slug="about").first()},
                {"label": "FAQs", "page": ContentPage.objects.filter(slug="faq").first()},
                {"label": "Returns & Refunds", "page": ContentPage.objects.filter(slug="returns-policy").first()},
                {"label": "Privacy Policy", "page": ContentPage.objects.filter(slug="privacy-policy").first()},
                {"label": "Terms & Conditions", "page": ContentPage.objects.filter(slug="terms-and-conditions").first()},
                {"label": "Delivery Policy", "page": ContentPage.objects.filter(slug="delivery-policy").first()},
            ],
        },
    )


# ------------------------------------------------------------------
# Dedicated About Us editor
# Super Admin only through settings.manage permission.


@staff_required("settings.manage")
def about_page_edit(request):
    page, _ = ContentPage.objects.get_or_create(
        slug="about",
        defaults={
            "title": "About KyT COMPANIES",
            "body": "",
        },
    )

    form = f.AboutPageForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=page,
    )

    if request.method == "POST" and form.is_valid():
        saved = form.save()

        audit(
            request,
            "about_page.updated",
            saved,
            fields=",".join(form.changed_data),
        )

        messages.success(
            request,
            "About Us page saved successfully."
        )
        return redirect("dashboard:about_page_edit")

    return render(
        request,
        "dashboard/about_page_form.html",
        {
            "form": form,
            "page": page,
        },
    )


# ------------------------------------------------------------------
# Audit log


@staff_required("audit.view")
def audit_log(request):
    qs = AuditLog.objects.select_related("user")
    q = request.GET.get("q", "").strip()

    if q:
        qs = qs.filter(
            Q(action__icontains=q)
            | Q(user_label__icontains=q)
            | Q(object_label__icontains=q)
        )

    page = Paginator(qs, 50).get_page(request.GET.get("page"))

    return render(
        request,
        "dashboard/audit.html",
        {"page": page, "q": q},
    )


# ------------------------------------------------------------------
# Report date range


def _range(request):
    today = timezone.localdate()

    try:
        start = date.fromisoformat(request.GET.get("from", ""))
    except ValueError:
        start = today - timedelta(days=29)

    try:
        end = date.fromisoformat(request.GET.get("to", ""))
    except ValueError:
        end = today

    tz = timezone.get_current_timezone()

    return (
        start,
        end,
        timezone.make_aware(
            datetime.combine(start, datetime.min.time()), tz
        ),
        timezone.make_aware(
            datetime.combine(end + timedelta(days=1), datetime.min.time()), tz
        ),
    )


# ------------------------------------------------------------------
# Sales report


@staff_required("reports.sales")
def report_sales(request):
    start, end, a, b = _range(request)

    paid = (
        Order.objects.filter(
            created_at__gte=a,
            created_at__lt=b,
            payment_status=Order.PAID,
        )
        .exclude(status=Order.CANCELLED)
    )

    daily = list(
        paid.annotate(d=TruncDate("created_at"))
        .values("d")
        .annotate(n=Count("id"), total=Sum("total"))
        .order_by("d")
    )

    totals = paid.aggregate(
        n=Count("id"),
        total=Sum("total"),
        delivery=Sum("delivery_fee"),
        discount=Sum("discount"),
    )

    lines = OrderItem.objects.filter(order__in=paid)

    split = {
        r["is_wholesale"]: r
        for r in lines.values("is_wholesale").annotate(
            units=Sum("quantity"),
            revenue=Sum("line_total"),
        )
    }

    top = (
        lines.values("product_name")
        .annotate(units=Sum("quantity"), revenue=Sum("line_total"))
        .order_by("-revenue")[:10]
    )

    staff = (
        Order.objects.filter(
            created_at__gte=a,
            created_at__lt=b,
            status__in=["delivered", "completed"],
        )
        .exclude(assigned_to=None)
        .values("assigned_to__full_name")
        .annotate(n=Count("id"))
        .order_by("-n")
    )

    cost = lines.filter(unit_cost__isnull=False).aggregate(
        rev=Sum("line_total"),
        cost=Sum(
            ExpressionWrapper(
                F("unit_cost") * F("quantity"),
                output_field=DecimalField(
                    max_digits=14,
                    decimal_places=2,
                ),
            )
        ),
    )

    profit = (
        cost["rev"] - cost["cost"]
        if cost["rev"] is not None and cost["cost"] is not None
        else None
    )

    if request.GET.get("csv"):
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = (
            f'attachment; filename="sales_{start}_{end}.csv"'
        )

        w = csv.writer(resp)
        w.writerow(["Date", "Orders", "Sales (KES)"])

        for r in daily:
            w.writerow([r["d"], r["n"], r["total"]])

        audit(request, "report.exported", None, report="sales")
        return resp

    return render(
        request,
        "dashboard/report_sales.html",
        {
            "start": start,
            "end": end,
            "daily": daily,
            "totals": totals,
            "wholesale": split.get(True),
            "retail": split.get(False),
            "top": top,
            "staff": staff,
            "profit": profit,
            "profit_items": cost["rev"],
        },
    )


# ------------------------------------------------------------------
# Stock report


@staff_required("reports.inventory")
def report_stock(request):
    variants = Variant.objects.select_related("product").filter(
        product__is_active=True
    )

    rows, cost_total, retail_total, no_cost = [], Decimal(0), Decimal(0), 0

    for v in variants:
        cost = v.product.cost_price
        retail = v.stock_qty * v.base_retail
        retail_total += retail

        if cost is not None:
            cost_total += cost * v.stock_qty
        elif v.stock_qty:
            no_cost += 1

        rows.append(
            (v, cost * v.stock_qty if cost is not None else None, retail)
        )

    if request.GET.get("csv"):
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="stock.csv"'

        w = csv.writer(resp)
        w.writerow(["Product", "SKU", "Stock", "Cost value", "Retail value"])

        for v, c, r in rows:
            w.writerow([
                str(v),
                v.sku,
                v.stock_qty,
                c if c is not None else "",
                r,
            ])

        audit(request, "report.exported", None, report="stock")
        return resp

    low = [
        r for r in rows
        if 0 < r[0].stock_qty <= r[0].product.low_stock_threshold
    ]

    return render(
        request,
        "dashboard/report_stock.html",
        {
            "rows": rows,
            "cost_total": cost_total,
            "retail_total": retail_total,
            "no_cost": no_cost,
            "low": low,
            "out": [r for r in rows if r[0].stock_qty == 0],
        },
    )


# ------------------------------------------------------------------
# Financial report


@staff_required("reports.financial")
def report_finance(request):
    start, end, a, b = _range(request)

    entries = LedgerEntry.objects.filter(
        created_at__gte=a,
        created_at__lt=b,
    )

    by_method = (
        entries.values("entry_type", "method")
        .annotate(total=Sum("amount"), n=Count("id"))
        .order_by("entry_type", "method")
    )

    net = entries.aggregate(t=Sum("amount"))["t"] or Decimal(0)

    if request.GET.get("csv"):
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = (
            f'attachment; filename="ledger_{start}_{end}.csv"'
        )

        w = csv.writer(resp)
        w.writerow([
            "Time", "Order", "Type", "Method", "Reference", "Amount"
        ])

        for e in entries.select_related("order"):
            w.writerow([
                e.created_at.isoformat(),
                e.order.number,
                e.entry_type,
                e.method,
                e.reference,
                e.amount,
            ])

        audit(request, "report.exported", None, report="ledger")
        return resp

    unpaid = (
        Order.objects.filter(
            payment_status__in=["unpaid", "pending", "failed"]
        )
        .exclude(status="cancelled")
        .aggregate(n=Count("id"), t=Sum("total"))
    )

    return render(
        request,
        "dashboard/report_finance.html",
        {
            "start": start,
            "end": end,
            "by_method": by_method,
            "net": net,
            "unpaid": unpaid,
        },
    )
