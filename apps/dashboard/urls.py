
from django.urls import path
from django.views.decorators.http import require_POST

from . import views_catalog as vc
from . import views_core as v
from . import views_marketing as vk
from . import views_misc as vm
from . import views_orders as vo
from . import views_people as vp
from apps.riders import views as vr
from .access import staff_required

app_name = "dashboard"

urlpatterns = [
    path("", v.home, name="home"),

    # Rider dashboard and delivery progress
    path("rider/", vr.rider_home, name="rider_home"),
    path(
        "rider/deliveries/<int:delivery_id>/progress/",
        vr.rider_update_progress,
        name="rider_update_progress",
    ),

    # Session and account
    path("session/status/", v.session_status, name="session_status"),
    path("session/keepalive/", v.session_keepalive, name="session_keepalive"),
    path("password/", v.change_password, name="change_password"),
    path("assistant/", v.assistant, name="assistant"),

    # Products & stock
    path("products/", vc.products, name="products"),
    path("products/new/", vc.product_create, name="product_create"),
    path("products/<int:pk>/", vc.product_edit, name="product_edit"),
    path("products/<int:pk>/delete/", vc.product_delete, name="product_delete"),
    path("products/<int:product_pk>/options/new/", vc.variant_edit, name="variant_new"),
    path("products/<int:product_pk>/options/<int:pk>/", vc.variant_edit, name="variant_edit"),
    path("products/<int:product_pk>/options/<int:pk>/delete/", vc.variant_delete, name="variant_delete"),
    path("products/<int:pk>/photos/", vc.product_image_add, name="product_image_add"),
    path("products/<int:pk>/photos/<int:image_pk>/delete/", vc.product_image_delete, name="product_image_delete"),

    # Marketing
    path("ambassadors/", vk.ambassadors, name="ambassadors"),
    path("ambassadors/<int:pk>/", vk.ambassador_detail, name="ambassador_detail"),
    path("ambassadors/<int:pk>/payout/", vk.ambassador_payout, name="ambassador_payout"),
    path("subscribers/", vk.subscribers, name="subscribers"),
    path("subscribers/<int:pk>/delete/", vk.subscriber_delete, name="subscriber_delete"),

    # Inventory & reviews
    path("inventory/", vc.inventory, name="inventory"),
    path("inventory/<int:pk>/", vc.stock_detail, name="stock_detail"),
    path("reviews/", vc.reviews, name="reviews"),
    path("reviews/<int:pk>/<str:status>/", vc.review_set, name="review_set"),

    # Orders & money
    path("orders/", vo.orders, name="orders"),
    path("orders/<str:number>/", vo.order_detail, name="order_detail"),
    path("orders/<str:number>/action/", vo.order_action, name="order_action"),
    path("orders/<str:number>/print/", vo.order_print, name="order_print"),
    path("payments/", vo.payments, name="payments"),

    # Customer M-Pesa payment verification
    path(
        "payments/submissions/<int:submission_id>/approve/",
        vo.approve_customer_payment_submission,
        name="payment_submission_approve",
    ),
    path(
        "payments/submissions/<int:submission_id>/reject/",
        vo.reject_customer_payment_submission,
        name="payment_submission_reject",
    ),

    # People
    path("customers/", vp.customers, name="customers"),
    path("customers/new/", vp.customer_create, name="customer_create"),
    path("customers/<int:pk>/", vp.customer_edit, name="customer_edit"),
    path("customers/<int:pk>/password/", vp.customer_reset_password, name="customer_reset_password"),
    path("staff/", vp.staff_list, name="staff_list"),
    path("staff/new/", vp.staff_create, name="staff_create"),
    path("staff/<int:pk>/", vp.staff_edit, name="staff_edit"),
    path("staff/<int:pk>/toggle/", vp.staff_toggle_active, name="staff_toggle"),
    path("staff/<int:pk>/password/", vp.staff_reset_password, name="staff_reset_password"),
    path("staff/<int:pk>/delete/", vp.staff_delete, name="staff_delete"),
    path("staff/recycle-bin/", vp.staff_recycle_bin, name="staff_recycle_bin"),
    path("staff/<int:pk>/restore/", vp.staff_restore, name="staff_restore"),
    path("roles/", vp.roles, name="roles"),
    path("roles/new/", vp.role_edit, name="role_new"),
    path("roles/<int:pk>/", vp.role_edit, name="role_edit"),
    path("roles/<int:pk>/delete/", vp.role_delete, name="role_delete"),

    # Settings, reports & audit
    path("settings/", vm.settings_view, name="settings"),
    path("website-customization/", vm.website_customization_view, name="website_customization"),

    # Dedicated Super Admin About Us editor
    path(
        "website-customization/about/",
        vm.about_page_edit,
        name="about_page_edit",
    ),

    path("audit/", vm.audit_log, name="audit"),
    path("reports/sales/", vm.report_sales, name="report_sales"),
    path("reports/stock/", vm.report_stock, name="report_stock"),
    path("reports/finance/", vm.report_finance, name="report_finance"),
]


for c in vm.CRUDS:
    guard = staff_required(c.perm)
    base = "categories" if c.key == "category" else f"{c.key}s"

    # List records
    urlpatterns.append(
        path(
            f"{base}/",
            guard(c.list),
            name=f"{c.key}_list",
        )
    )

    if c.can_add:
        urlpatterns.append(
            path(
                f"{base}/new/",
                guard(c.edit),
                name=f"{c.key}_new",
            )
        )

    if c.can_delete:
        urlpatterns.append(
            path(
                f"{base}/<int:pk>/delete/",
                require_POST(guard(c.delete)),
                name=f"{c.key}_delete",
            )
        )

    urlpatterns.append(
        path(
            f"{base}/<int:pk>/",
            guard(c.edit),
            name=f"{c.key}_edit",
        )
    )
