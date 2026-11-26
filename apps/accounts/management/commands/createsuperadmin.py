import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

User = get_user_model()


class Command(BaseCommand):
    help = "Create the first Super Admin securely (asks for a password; nothing is hard-coded)."

    def add_arguments(self, parser):
        parser.add_argument("--email")
        parser.add_argument("--name")
        parser.add_argument("--phone", default="")

    def handle(self, *args, **opts):
        if User.objects.filter(is_super_admin=True).exists():
            self.stdout.write(self.style.WARNING("A Super Admin already exists. Use the dashboard to add more staff."))
            return
        email = (opts["email"] or input("Super Admin email: ")).strip().lower()
        name = opts["name"] or input("Full name: ").strip()
        if not email or not name:
            raise CommandError("Email and name are required.")
        while True:
            pw = getpass.getpass("Password (min 12 characters): ")
            pw2 = getpass.getpass("Confirm password: ")
            if pw != pw2:
                self.stdout.write("Passwords do not match, try again.")
                continue
            try:
                candidate_user = User(
                    email=email,
                    full_name=name,
                    phone=opts["phone"],
                )
                validate_password(pw, user=candidate_user)
            except ValidationError as e:
                self.stdout.write("\n".join(e.messages))
                continue
            break
        User.objects.create_super_admin(email, pw, full_name=name, phone=opts["phone"])
        self.stdout.write(self.style.SUCCESS(f"Super Admin {email} created. Sign in at /staff/login/"))
