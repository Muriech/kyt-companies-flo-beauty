
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from apps.core.utils import normalize_phone


class Permission(models.Model):
    codename = models.CharField(max_length=60, unique=True)
    label = models.CharField(max_length=120)
    group = models.CharField(max_length=60)

    class Meta:
        ordering = ["group", "codename"]

    def __str__(self):
        return self.label


class Role(models.Model):
    name = models.CharField(max_length=60, unique=True)
    description = models.CharField(max_length=200, blank=True)
    permissions = models.ManyToManyField(
        Permission,
        blank=True,
        related_name="roles",
    )
    is_system = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")

        email = email.strip().lower()
        phone = extra.get("phone")
        extra["phone"] = normalize_phone(phone) or None if phone else None

        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_customer(self, email, password, **extra):
        return self._create(
            email,
            password,
            is_staff_member=False,
            **extra,
        )

    def create_staff(self, email, password, **extra):
        return self._create(
            email,
            password,
            is_staff_member=True,
            **extra,
        )

    def create_super_admin(self, email, password, **extra):
        return self._create(
            email,
            password,
            is_staff_member=True,
            is_super_admin=True,
            **extra,
        )


class User(AbstractBaseUser):
    """One table for customers and staff, kept apart by separate login flows."""

    email = models.EmailField(unique=True)
    phone = models.CharField(
        max_length=15,
        unique=True,
        null=True,
        blank=True,
    )
    full_name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    is_staff_member = models.BooleanField(default=False)
    is_super_admin = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)

    archived_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
    )
    archived_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="archived_staff_accounts",
    )
    was_active_before_archive = models.BooleanField(default=True)

    roles = models.ManyToManyField(
        Role,
        blank=True,
        related_name="users",
    )
    extra_permissions = models.ManyToManyField(
        Permission,
        blank=True,
        related_name="users",
    )

    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        indexes = [
            models.Index(fields=["is_staff_member", "is_active"]),
        ]

    def __str__(self):
        return self.full_name or self.email

    @property
    def first_name(self):
        return (self.full_name or self.email).split(" ")[0]

    def permission_codes(self):
        if not hasattr(self, "_perm_cache"):
            if not self.is_active or not self.is_staff_member:
                codes = set()

            elif self.is_super_admin:
                codes = {"*"}

            else:
                codes = set(
                    Permission.objects.filter(
                        roles__users=self,
                    ).values_list("codename", flat=True)
                )

                codes |= set(
                    self.extra_permissions.values_list(
                        "codename",
                        flat=True,
                    )
                )

                from .permissions import SUPER_ONLY
                codes -= SUPER_ONLY

            self._perm_cache = codes

        return self._perm_cache

    def has_perm_code(self, code):
        codes = self.permission_codes()
        return "*" in codes or code in codes


class StaffOTPRateLimitExceeded(Exception):
    """Raised when an account exceeds its OTP issuance limit."""


class StaffOTP(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="otps",
    )
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    resend_count = models.PositiveSmallIntegerField(default=0)
    used = models.BooleanField(default=False)

    @staticmethod
    def _hash(code):
        return salted_hmac(
            "flo.staff.otp",
            code,
            algorithm="sha256",
        ).hexdigest()

    @classmethod
    def issue(cls, user, resend_count=0):
        now = timezone.now()

        window_start = now - timedelta(
            seconds=settings.OTP_ISSUE_WINDOW_SECONDS
        )

        with transaction.atomic():
            # Lock this account so concurrent OTP requests
            # cannot bypass the account-wide limit.
            User.objects.select_for_update().get(pk=user.pk)

            recent_issues = cls.objects.filter(
                user_id=user.pk,
                created_at__gte=window_start,
            ).count()

            if recent_issues >= settings.OTP_MAX_ISSUES:
                raise StaffOTPRateLimitExceeded

            # Invalidate all previous unused codes.
            cls.objects.filter(
                user_id=user.pk,
                used=False,
            ).update(used=True)

            code = f"{secrets.randbelow(10**6):06d}"

            otp = cls.objects.create(
                user=user,
                code_hash=cls._hash(code),
                resend_count=resend_count,
                expires_at=now + timedelta(
                    seconds=settings.OTP_EXPIRY_SECONDS
                ),
            )

        return otp, code

    def verify(self, code):
        """Returns 'ok', 'expired', 'locked', 'used' or 'wrong'."""

        with transaction.atomic():
            otp = type(self).objects.select_for_update().get(pk=self.pk)

            if otp.used:
                self.used = True
                return "used"

            if timezone.now() > otp.expires_at:
                return "expired"

            if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
                self.attempts = otp.attempts
                return "locked"

            otp.attempts += 1

            if constant_time_compare(
                otp.code_hash,
                otp._hash(code.strip()),
            ):
                otp.used = True
                otp.save(update_fields=["attempts", "used"])
                self.attempts = otp.attempts
                self.used = True
                return "ok"

            otp.save(update_fields=["attempts"])
            self.attempts = otp.attempts

            return (
                "locked"
                if otp.attempts >= settings.OTP_MAX_ATTEMPTS
                else "wrong"
            )
