from django.core.management.base import BaseCommand

from apps.payments.services import reconcile_pending


class Command(BaseCommand):
    help = "Check pending M-Pesa payments directly with Safaricom."

    def handle(self, *a, **o):
        self.stdout.write(f"Resolved {reconcile_pending()} payment(s).")
