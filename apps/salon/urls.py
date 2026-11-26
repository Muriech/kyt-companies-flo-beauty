
from django.urls import path
from . import views

app_name = "salon"

urlpatterns = [
    # Public FLO Salon website
    path(
        "website/whatsapp/",
        views.salon_whatsapp_redirect,
        name="whatsapp_redirect",
    ),
    path("website/", views.salon_website_home, name="website_home"),
    path("website/posts/", views.salon_website_posts, name="website_posts"),
    path(
        "website/posts/<slug:slug>/",
        views.salon_website_post_detail,
        name="website_post_detail",
    ),

    # Super Admin-only article preview
    path(
        "posts/<int:post_id>/preview/",
        views.salon_post_preview,
        name="post_preview",
    ),

    # Salon dashboard
    path("dashboard/", views.dashboard, name="dashboard"),
    path("settings/", views.profile_edit, name="profile_edit"),
    path("password/", views.change_password, name="change_password"),

    # FLO Salon Services Management
    path("services/", views.service_list, name="service_list"),
    path("services/create/", views.service_create, name="service_create"),
    path(
        "services/<int:service_id>/edit/",
        views.service_edit,
        name="service_edit",
    ),
    path(
        "services/<int:service_id>/delete/",
        views.service_delete,
        name="service_delete",
    ),

    # FLO Salon Hairstyle Management
    path("hairstyles/", views.hairstyle_list, name="hairstyle_list"),
    path("hairstyles/create/", views.hairstyle_create, name="hairstyle_create"),
    path(
        "hairstyles/<int:hairstyle_id>/edit/",
        views.hairstyle_edit,
        name="hairstyle_edit",
    ),
    path(
        "hairstyles/<int:hairstyle_id>/delete/",
        views.hairstyle_delete,
        name="hairstyle_delete",
    ),

    # FLO Salon Gallery Management
    path("gallery/", views.gallery_list, name="gallery_list"),
    path("gallery/create/", views.gallery_create, name="gallery_create"),
    path(
        "gallery/<int:gallery_id>/edit/",
        views.gallery_edit,
        name="gallery_edit",
    ),
    path(
        "gallery/<int:gallery_id>/delete/",
        views.gallery_delete,
        name="gallery_delete",
    ),

    # FLO Salon Promotion Management
    path("promotions/", views.promotion_list, name="promotion_list"),
    path("promotions/create/", views.promotion_create, name="promotion_create"),
    path(
        "promotions/<int:promotion_id>/edit/",
        views.promotion_edit,
        name="promotion_edit",
    ),
    path(
        "promotions/<int:promotion_id>/delete/",
        views.promotion_delete,
        name="promotion_delete",
    ),

    # FLO Salon Customer Review Management
    path("reviews/", views.review_list, name="review_list"),
    path(
        "reviews/<int:review_id>/status/<str:status>/",
        views.review_update_status,
        name="review_update_status",
    ),

    # FLO Salon Customer Directory
    path(
        "customers/",
        views.salon_customer_list,
        name="customer_list",
    ),
    path(
        "customers/add/",
        views.salon_customer_create,
        name="customer_create",
    ),
    path(
        "customers/<int:customer_id>/edit/",
        views.salon_customer_edit,
        name="customer_edit",
    ),
    path(
        "customers/<int:customer_id>/delete/",
        views.salon_customer_delete,
        name="customer_delete",
    ),

    # Salon staff management
    path("staff/", views.staff_list, name="staff_list"),
    path("staff/create/", views.staff_create, name="staff_create"),

    # Staff account and role management
    path(
        "staff/<int:membership_id>/role/",
        views.staff_change_role,
        name="staff_change_role",
    ),
    path(
        "staff/<int:membership_id>/toggle-active/",
        views.staff_toggle_active,
        name="staff_toggle_active",
    ),

    # KyT Super Admin only: Salon Super Admin appointments
    path(
        "staff/<int:membership_id>/appoint-super-admin/",
        views.appoint_salon_super_admin,
        name="appoint_salon_super_admin",
    ),
    path(
        "staff/<int:membership_id>/remove-super-admin/",
        views.remove_salon_super_admin,
        name="remove_salon_super_admin",
    ),

    # FLO Salon website post management
    path("posts/", views.salon_post_list, name="post_list"),
    path("posts/create/", views.salon_post_create, name="post_create"),
    path("posts/<int:post_id>/edit/", views.salon_post_edit, name="post_edit"),
    path("posts/<int:post_id>/publish/", views.salon_post_publish, name="post_publish"),
    path("posts/<int:post_id>/unpublish/", views.salon_post_unpublish, name="post_unpublish"),
    path("posts/<int:post_id>/delete/", views.salon_post_delete, name="post_delete"),

    # Session monitoring
    path("session/status/", views.session_status, name="session_status"),
    path("session/keepalive/", views.session_keepalive, name="session_keepalive"),
]
