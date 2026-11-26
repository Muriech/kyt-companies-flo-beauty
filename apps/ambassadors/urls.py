from django.urls import path

from . import views

app_name = "ambassadors"
urlpatterns = [
    path("a/<slug:slug>/", views.landing, name="landing"),
    path("ambassador/", views.about, name="about"),
    path("ambassador/apply/", views.apply, name="apply"),
    path("ambassador/me/", views.me, name="me"),
]
