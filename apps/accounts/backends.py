from django.contrib.auth import get_user_model

from apps.core.utils import normalize_phone


class EmailOrPhoneBackend:
    """Log in with email OR Kenyan phone number + password."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = (username or kwargs.get("email") or "").strip()
        if not identifier or not password:
            return None
        User = get_user_model()
        if "@" in identifier:
            qs = User.objects.filter(email__iexact=identifier)
        else:
            phone = normalize_phone(identifier)
            if not phone:
                User().set_password(password)  # keep timing similar
                return None
            qs = User.objects.filter(phone=phone)
        user = qs.first()
        if user is None:
            User().set_password(password)
            return None
        if user.check_password(password) and user.is_active:
            return user
        return None

    def get_user(self, user_id):
        User = get_user_model()
        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None
        return user if user.is_active else None
