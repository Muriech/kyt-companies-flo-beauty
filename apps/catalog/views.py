from django.contrib import messages
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.models import Article, Banner
from apps.core.utils import ratelimit

from .models import Brand, Category, Product, Review, StockAlert, Variant, Wishlist


def _base_qs():
    return (Product.objects.visible().select_related("category", "brand").with_stock()
            .prefetch_related(Prefetch("variants", queryset=Variant.objects.filter(is_active=True))))


def _recent(request, exclude=None):
    ids = [i for i in request.session.get("recent", []) if i != exclude][:8]
    found = {p.pk: p for p in _base_qs().filter(pk__in=ids)}
    return [found[i] for i in ids if i in found]


def _sale_qs(qs):
    now = timezone.now()
    return qs.filter(discount_percent__gt=0).filter(Q(sale_ends_at__isnull=True) | Q(sale_ends_at__gt=now))


def home(request):
    qs = _base_qs()

    categories = (
        Category.objects.filter(is_active=True)
        .annotate(n=Count("products", filter=Q(products__is_active=True)))
        .prefetch_related(
            Prefetch(
                "products",
                queryset=Product.objects.filter(
                    is_active=True,
                    category__is_active=True,
                ).exclude(image="").only("image", "category_id")[:1],
                to_attr="homepage_products",
            )
        )[:8]
    )

    journal_articles = Article.objects.filter(
        is_published=True,
        published_at__lte=timezone.now(),
    ).order_by("-published_at")[:3]

    return render(request, "shop/home.html", {
        "featured": qs.filter(is_featured=True)[:8],
        "newest": qs[:8],
        "categories": categories,
        "wholesale": qs.filter(wholesale_price__isnull=False)[:4],
        "banners": Banner.live(),
        "recent": _recent(request),
        "on_sale": _sale_qs(qs)[:4],
        "journal_articles": journal_articles,
    })


def shop(request, category_slug=None, wholesale_only=False):
    qs = _base_qs()
    category = None
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug, is_active=True)
        qs = qs.filter(category=category)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(brand__name__icontains=q) | Q(description__icontains=q))
    brand = request.GET.get("brand")
    if brand:
        qs = qs.filter(brand__slug=brand)
    if wholesale_only:
        qs = qs.filter(wholesale_price__isnull=False)
    for key, op in (("min", "gte"), ("max", "lte")):
        try:
            qs = qs.filter(**{f"retail_price__{op}": float(request.GET[key])})
        except (KeyError, ValueError):
            pass
    if request.GET.get("in_stock"):
        qs = qs.filter(total_stock__gt=0)
    sort = request.GET.get("sort", "new")
    qs = qs.order_by({"price_low": "retail_price", "price_high": "-retail_price", "name": "name"}.get(sort, "-created_at"))
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "shop/shop.html", {
        "page": page, "category": category, "q": q, "sort": sort, "wholesale_only": wholesale_only,
        "categories": Category.objects.filter(is_active=True), "brands": Brand.objects.all(),
        "brand": brand, "querystring": params.urlencode(),
    })


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.visible().select_related("category", "brand"), slug=slug)
    variants = list(product.variants.filter(is_active=True))
    reviews = product.reviews.filter(status=Review.PUBLISHED).select_related("user")
    stats = reviews.aggregate(avg=Avg("rating"), n=Count("id"))
    can_review, my_review = False, None
    if request.user.is_authenticated and not request.user.is_staff_member:
        from apps.orders.models import OrderItem
        my_review = Review.objects.filter(product=product, user=request.user).first()
        can_review = my_review is None and OrderItem.objects.filter(
            order__user=request.user, variant__product=product, order__status__in=["delivered", "completed"]).exists()
    recent_ids = [i for i in request.session.get("recent", []) if i != product.pk]
    request.session["recent"] = [product.pk] + recent_ids[:11]
    wished = request.user.is_authenticated and not request.user.is_staff_member and Wishlist.objects.filter(user=request.user, product=product).exists()
    return render(request, "shop/product.html", {
        "gallery": product.gallery.all(), "recent": _recent(request, exclude=product.pk)[:4], "wished": wished,
        "product": product, "variants": variants, "reviews": reviews[:20], "stats": stats,
        "can_review": can_review, "my_review": my_review,
        "related": _base_qs().filter(category=product.category).exclude(pk=product.pk)[:4],
    })


@login_required
@require_POST
def submit_review(request, slug):
    product = get_object_or_404(Product, slug=slug)
    from apps.orders.models import OrderItem
    eligible = (not request.user.is_staff_member) and OrderItem.objects.filter(
        order__user=request.user, variant__product=product, order__status__in=["delivered", "completed"]).exists()
    if not eligible:
        messages.error(request, "You can review a product after your order has been delivered.")
    elif Review.objects.filter(product=product, user=request.user).exists():
        messages.error(request, "You have already reviewed this product.")
    else:
        try:
            rating = int(request.POST.get("rating", 0))
        except ValueError:
            rating = 0
        if not 1 <= rating <= 5:
            messages.error(request, "Please choose a rating from 1 to 5.")
        else:
            Review.objects.create(product=product, user=request.user, rating=rating, comment=request.POST.get("comment", "")[:2000])
            messages.success(request, "Thank you! Your review will appear once approved.")
    return redirect(product)


def sale(request):
    qs = _sale_qs(_base_qs())
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    ends = [p.sale_ends_at for p in qs if p.sale_ends_at]
    return render(request, "shop/sale.html", {"page": page, "ends_at": min(ends) if ends else None})


def brands(request):
    return render(request, "shop/brands.html", {"brands": Brand.objects.annotate(n=Count("products", filter=Q(products__is_active=True))).filter(n__gt=0)})


def brand_page(request, slug):
    brand = get_object_or_404(Brand, slug=slug)
    page = Paginator(_base_qs().filter(brand=brand), 12).get_page(request.GET.get("page"))
    return render(request, "shop/brand.html", {"brand": brand, "page": page})


def _back(request, default="catalog:shop"):
    ref = request.META.get("HTTP_REFERER", "")
    if ref and url_has_allowed_host_and_scheme(ref, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(ref)
    return redirect(default)


@require_POST
@login_required
def wishlist_toggle(request, pk):
    if request.user.is_staff_member:
        return _back(request)
    product = get_object_or_404(Product.objects.visible(), pk=pk)
    obj, created = Wishlist.objects.get_or_create(user=request.user, product=product)
    if not created:
        obj.delete()
        messages.info(request, "Removed from your wishlist.")
    else:
        messages.success(request, "Saved to your wishlist.")
    return _back(request)


@login_required
def wishlist(request):
    if request.user.is_staff_member:
        return redirect("dashboard:home")
    ids = list(request.user.wishlist.values_list("product_id", flat=True))
    items = {p.pk: p for p in _base_qs().filter(pk__in=ids)}
    return render(request, "customers/wishlist.html", {"items": [items[i] for i in ids if i in items]})


@require_POST
@ratelimit("stock-alert", limit=10, window=600)
def stock_alert(request):
    variant = get_object_or_404(Variant.objects.select_related("product"), pk=request.POST.get("variant_id") or 0, is_active=True)
    email = request.POST.get("email", "").strip().lower()
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email
    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Please enter a valid email address.")
        return redirect(variant.product)
    if variant.stock_qty > 0:
        messages.info(request, "Good news, it is already in stock!")
    else:
        StockAlert.objects.get_or_create(variant=variant, email=email, notified_at__isnull=True)
        messages.success(request, "We will email you as soon as it is back in stock.")
    return redirect(variant.product)

