from django.urls import path

from apps.salon import views

app_name = "salon"

urlpatterns = [
    path("", views.salon_website_home, name="website_home"),
    path("website/whatsapp/", views.salon_whatsapp_redirect, name="whatsapp_redirect"),
    path("website/posts/", views.salon_website_posts, name="website_posts"),
    path(
        "website/posts/<slug:slug>/",
        views.salon_website_post_detail,
        name="website_post_detail",
    ),
]
