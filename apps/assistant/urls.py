from django.urls import path

from . import views

app_name = "assistant"
urlpatterns = [
    path("assistant/ask/", views.ask, name="ask"),
    path("dashboard/assistant/ask/", views.admin_ask, name="admin_ask"),
]
