from django.urls import path

from . import views

app_name = "payments"
urlpatterns = [
    path("payments/pay/<str:number>/", views.pay, name="pay"),
    path("payments/status/<str:number>/", views.status, name="status"),
    path("payments/mpesa/callback/<str:secret>/", views.mpesa_callback, name="mpesa_callback"),
]
