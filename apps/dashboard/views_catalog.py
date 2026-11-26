
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, ProtectedError, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import Product, ProductImage, Review, Variant
from apps.catalog.image_utils import optimize_product_image
from apps.core.utils import audit
from apps.inventory.models import StockMovement
from apps.inventory.services import InsufficientStock, change_stock

from .access import staff_required
from .forms import ProductForm, StockAdjustForm, VariantForm


@staff_required("products.view")
def products(request):
    qs = Product.objects.select_related("category", "brand").with_stock()
    q = request.GET.get("q", "").strip()

    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q))

    if request.GET.get("status") == "hidden":
        qs = qs.filter(is_active=False)

    page = Paginator(qs, 25).get_page(request.GET.get("page"))

    return render(
        request,
        "dashboard/products.html",
        {"page": page, "q": q},
    )


@staff_required("products.create")
def product_create(request):
    form = ProductForm(
        request.POST or None,
        request.FILES or None,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            p = form.save()

            # Generate optimized WebP copy while preserving original.
            if p.image:
                optimize_product_image(p)

            v = Variant.objects.create(
                product=p,
                name="Default",
                sku=p.sku,
            )

            qty = form.cleaned_data.get("initial_stock") or 0

            if qty:
                change_stock(
                    v.pk,
                    qty,
                    StockMovement.RECEIVED,
                    user=request.user,
                    note="Opening stock",
                )

            audit(request, "product.created", p)

        messages.success(
            request,
            f"{p.name} created. Add size/shade options below if it has any.",
        )

        return redirect("dashboard:product_edit", pk=p.pk)

    return render(
        request,
        "dashboard/product_form.html",
        {"form": form, "product": None},
    )


@staff_required("products.edit")
def product_edit(request, pk):
    p = get_object_or_404(Product, pk=pk)

    form = ProductForm(
        request.POST or None,
        request.FILES or None,
        instance=p,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        changed = form.changed_data

        image_changed = "image" in changed

        form.save()

        if image_changed:
            optimize_product_image(p)

        audit(
            request,
            "product.edited",
            p,
            fields=",".join(changed),
        )

        messages.success(request, "Product saved.")

        return redirect("dashboard:product_edit", pk=p.pk)

    return render(
        request,
        "dashboard/product_form.html",
        {
            "form": form,
            "product": p,
            "variants": p.variants.all(),
            "gallery": p.gallery.all(),
        },
    )


@require_POST
@staff_required("products.delete")
def product_delete(request, pk):
    p = get_object_or_404(Product, pk=pk)

    try:
        name = p.name
        p.delete()

        audit(request, "product.deleted", None, name=name)

        messages.success(request, f"{name} deleted.")

    except ProtectedError:
        p.is_active = False
        p.save(update_fields=["is_active"])

        messages.warning(
            request,
            "This product has orders or stock history, so it cannot be "
            "deleted. It was hidden from the website instead.",
        )

    return redirect("dashboard:products")


@staff_required("products.edit")
def variant_edit(request, product_pk, pk=None):
    product = get_object_or_404(Product, pk=product_pk)

    instance = (
        get_object_or_404(Variant, pk=pk, product=product)
        if pk
        else Variant(product=product)
    )

    form = VariantForm(
        request.POST or None,
        instance=instance,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            v = form.save()

            qty = form.cleaned_data.get("initial_stock") or 0

            if qty and not pk:
                change_stock(
                    v.pk,
                    qty,
                    StockMovement.RECEIVED,
                    user=request.user,
                    note="Opening stock",
                )

            audit(request, "variant.saved", v)

        messages.success(request, "Option saved.")

        return redirect("dashboard:product_edit", pk=product.pk)

    return render(
        request,
        "dashboard/variant_form.html",
        {
            "form": form,
            "product": product,
            "editing": bool(pk),
        },
    )


@require_POST
@staff_required("products.edit")
def variant_delete(request, product_pk, pk):
    v = get_object_or_404(
        Variant,
        pk=pk,
        product_id=product_pk,
    )

    if v.product.variants.count() <= 1:
        messages.error(
            request,
            "A product needs at least one option.",
        )

    else:
        try:
            v.delete()
            messages.success(request, "Option deleted.")

        except ProtectedError:
            v.is_active = False
            v.save(update_fields=["is_active"])

            messages.warning(
                request,
                "This option has order or stock history, so it was "
                "switched off instead of deleted.",
            )

    return redirect("dashboard:product_edit", pk=product_pk)


@staff_required("inventory.view")
def inventory(request):
    qs = Variant.objects.select_related(
        "product"
    ).order_by("product__name", "name")

    flt = request.GET.get("show", "")

    if flt == "low":
        qs = qs.filter(
            stock_qty__gt=0,
            stock_qty__lte=F("product__low_stock_threshold"),
        )

    elif flt == "out":
        qs = qs.filter(stock_qty=0)

    q = request.GET.get("q", "").strip()

    if q:
        qs = qs.filter(
            Q(product__name__icontains=q) | Q(sku__icontains=q)
        )

    page = Paginator(qs, 30).get_page(request.GET.get("page"))

    return render(
        request,
        "dashboard/inventory.html",
        {
            "page": page,
            "show": flt,
            "q": q,
        },
    )


@staff_required("inventory.view")
def stock_detail(request, pk):
    v = get_object_or_404(
        Variant.objects.select_related("product"),
        pk=pk,
    )

    can_adjust = request.user.has_perm_code("inventory.adjust")

    form = StockAdjustForm(request.POST or None) if can_adjust else None

    if request.method == "POST":
        if not can_adjust:
            raise PermissionDenied

        if form.is_valid():
            d = form.cleaned_data

            try:
                m = change_stock(
                    v.pk,
                    d["quantity"],
                    d["kind"],
                    user=request.user,
                    note=d["note"],
                )

                audit(
                    request,
                    "stock.adjusted",
                    v,
                    change=d["quantity"],
                    kind=d["kind"],
                    balance=m.balance_after,
                )

                messages.success(
                    request,
                    f"Stock updated. Now {m.balance_after} in stock.",
                )

                return redirect(
                    "dashboard:stock_detail",
                    pk=v.pk,
                )

            except InsufficientStock as e:
                form.add_error(
                    "quantity",
                    f"That would make stock negative. "
                    f"Only {e.available} in stock.",
                )

    return render(
        request,
        "dashboard/stock_detail.html",
        {
            "v": v,
            "form": form,
            "movements": v.movements.select_related("user")[:100],
        },
    )


@staff_required("reviews.moderate")
def reviews(request):
    status = request.GET.get("status", "pending")

    qs = Review.objects.select_related("product", "user")

    if status != "all":
        qs = qs.filter(status=status)

    return render(
        request,
        "dashboard/reviews.html",
        {
            "reviews": qs[:100],
            "status": status,
        },
    )


@require_POST
@staff_required("reviews.moderate")
def review_set(request, pk, status):
    if status not in (Review.PUBLISHED, Review.HIDDEN):
        raise PermissionDenied

    r = get_object_or_404(Review, pk=pk)

    r.status = status
    r.save(update_fields=["status"])

    audit(request, "review.moderated", r, status=status)

    messages.success(request, f"Review {status}.")

    return redirect(
        request.META.get("HTTP_REFERER") or "dashboard:reviews"
    )


@require_POST
@staff_required("products.edit")
def product_image_add(request, pk):
    from apps.catalog.validators import validate_product_image

    p = get_object_or_404(Product, pk=pk)

    added = 0

    for f in request.FILES.getlist("images")[:10]:
        try:
            validate_product_image(f)

        except ValidationError as e:
            messages.error(
                request,
                f"{f.name}: {e.messages[0]}",
            )
            continue

        gallery_image = ProductImage.objects.create(
            product=p,
            image=f,
            position=p.gallery.count(),
        )

        # Generate a separate optimized WebP gallery image.
        if optimize_product_image(gallery_image):
            added += 1
        else:
            # The original image is still saved if optimization fails.
            added += 1
            messages.warning(
                request,
                f"{f.name} was uploaded, but its optimized copy "
                "could not be generated. The original is preserved.",
            )

    if added:
        audit(
            request,
            "product.gallery_added",
            p,
            count=added,
        )

        messages.success(
            request,
            f"{added} photo(s) added.",
        )

    return redirect(
        "dashboard:product_edit",
        pk=pk,
    )


@require_POST
@staff_required("products.edit")
def product_image_delete(request, pk, image_pk):
    img = get_object_or_404(
        ProductImage,
        pk=image_pk,
        product_id=pk,
    )

    # Delete original and optimized files from storage.
    if img.image:
        img.image.delete(save=False)

    if img.optimized_image:
        img.optimized_image.delete(save=False)

    img.delete()

    messages.success(request, "Photo removed.")

    return redirect(
        "dashboard:product_edit",
        pk=pk,
    )
