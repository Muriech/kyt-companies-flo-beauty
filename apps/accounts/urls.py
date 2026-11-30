from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .forms import CustomerPasswordResetForm

app_name = "accounts"

urlpatterns = [
    path("account/register/", views.register, name="register"),
    path("account/login/", views.customer_login, name="login"),
    path("account/logout/", views.customer_logout, name="logout"),
    path("account/forgot-password/", auth_views.PasswordResetView.as_view(
        template_name="accounts/password_reset.html", form_class=CustomerPasswordResetForm,
        email_template_name="accounts/password_reset_email.txt",
        subject_template_name="accounts/password_reset_subject.txt",
        success_url=reverse_lazy("accounts:password_reset_done")), name="password_reset"),
    path("account/forgot-password/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="accounts/password_reset_done.html"), name="password_reset_done"),
    path("account/reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="accounts/password_reset_confirm.html",
        success_url=reverse_lazy("accounts:password_reset_complete")), name="password_reset_confirm"),
    path("account/reset/done/", auth_views.PasswordResetCompleteView.as_view(
        template_name="accounts/password_reset_complete.html"), name="password_reset_complete"),
    path("staff/workspace/", views.staff_workspace_router, name="staff_router"),
    path("staff/identify/", views.staff_identity, name="staff_identity"),
    path("staff/login/", views.staff_login, name="staff_login"),
    path("staff/verify/", views.staff_otp, name="staff_otp"),
    path("staff/verify/resend/", views.staff_otp_resend, name="staff_otp_resend"),
    path("staff/logout/", views.staff_logout, name="staff_logout"),
]
