from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("blog/", views.blog, name="blog"),
    path("blog/<slug:slug>/", views.article, name="article"),
    path("newsletter/", views.newsletter, name="newsletter"),
    path("newsletter/unsubscribe/<str:token>/", views.unsubscribe, name="unsubscribe"),
]
