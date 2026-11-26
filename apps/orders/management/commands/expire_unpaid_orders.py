from django.core.management.base import BaseCommand

from apps.orders.services import expire_unpaid_orders


class Command(BaseCommand):
    help = "Cancel unpaid M-Pesa orders older than 30 minutes and return their stock."

    def handle(self, *a, **o):
        self.stdout.write(f"Expired {expire_unpaid_orders()} order(s).")
