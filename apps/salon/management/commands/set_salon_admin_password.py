
import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.salon.access import (
    get_active_salon,
    get_salon_membership,
    is_authorized_super_admin,
)
from apps.salon.models import SalonAdminCredential


User = get_user_model()


class Command(BaseCommand):
    help = "Set the independent FLO Salon Super Admin password securely."

    def handle(self, *args, **options):
        email = input("Your Super Admin email: ").strip().lower()

        if not email:
            raise CommandError("An email address is required.")

        user = User.objects.filter(
            email__iexact=email,
            is_active=True,
            is_staff_member=True,
        ).first()

        if not user:
            raise CommandError(
                "No active staff account was found for that email."
            )

        salon = get_active_salon()

        if not salon:
            raise CommandError("No active FLO Salon was found.")

        if not is_authorized_super_admin(user):
            raise CommandError(
                "This account is not an authorized KyT Super Admin."
            )

        membership = get_salon_membership(user, salon)

        if not membership or not membership.is_salon_super_admin:
            raise CommandError(
                "This account is not an active FLO Salon Super Admin."
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Account eligibility verified. "
                "You may set the Salon password."
            )
        )

        while True:
            password = getpass.getpass(
                "New FLO Salon password: "
            )

            confirmation = getpass.getpass(
                "Confirm FLO Salon password: "
            )

            if password != confirmation:
                self.stdout.write(
                    self.style.ERROR(
                        "Passwords do not match. Try again."
                    )
                )
                continue

            if user.check_password(password):
                self.stdout.write(
                    self.style.ERROR(
                        "The FLO Salon password must differ from your "
                        "existing KyT password."
                    )
                )
                continue

            try:
                validate_password(password, user=user)

            except ValidationError as error:
                for message in error.messages:
                    self.stdout.write(
                        self.style.ERROR(message)
                    )
                continue

            break

        with transaction.atomic():
            credential, created = (
                SalonAdminCredential.objects.get_or_create(
                    user=user
                )
            )

            credential.set_password(password)
            credential.is_active = True
            credential.save()

        self.stdout.write(
            self.style.SUCCESS(
                "FLO Salon password saved successfully. "
                "Your existing KyT password has not been changed."
            )
        )
