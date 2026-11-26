from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path, re_path
from django.views.static import serve

from apps.core import views as core_views

handler403 = "apps.core.views.forbidden"

urlpatterns = [
    path("", include("apps.catalog.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.customers.urls")),
    path("", include("apps.orders.urls")),
    path("", include("apps.payments.urls")),
    path("", include("apps.assistant.urls")),
    path("", include("apps.core.urls")),
    path("", include("apps.ambassadors.urls")),
    path("salon/", include("apps.salon.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path("contact/", core_views.contact, name="contact"),
    path("health/", core_views.health, name="health"),
    path("<slug:slug>/", core_views.page, name="page"),
]
# Product images: served by Django here; in production Nginx serves /media/ directly (see deploy/nginx.conf).
urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})] if settings.DEBUG else []
