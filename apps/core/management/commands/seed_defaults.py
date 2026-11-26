from django.core.management.base import BaseCommand

from apps.core.models import BusinessSettings, ContentPage

DEFAULTS = {
    "about": ("About Us", "FLO BEAUTY WHOLESALE & RETAIL is a beauty store in Nairobi CBD (Kimathi House, Second Floor, Shops 27 and 28).\n\nWe sell beauty products to retail customers and wholesale buyers, in the shop and online.\n\n(Edit this page in Dashboard > Website pages.)"),
    "faq": ("FAQs", "How do I pay?\nPay with M-Pesa at checkout. You will get a prompt on your phone.\n\nDo you deliver?\nDelivery inside Nairobi County is free. Outside Nairobi, the delivery fee is calculated from the road distance at checkout. You can also collect from our shop.\n\nHow do I get wholesale prices?\nWholesale prices apply automatically when you buy at least the wholesale minimum quantity shown on the product.\n\n(Edit this page in Dashboard > Website pages.)"),
    "privacy-policy": ("Privacy Policy", "DRAFT: replace with your own policy before launch. Explain what customer data you collect (name, phone, email, delivery address, order history), why, and how customers can ask for it to be corrected or deleted."),
    "terms-and-conditions": ("Terms and Conditions", "DRAFT: replace with your own terms before launch."),
    "delivery-policy": ("Delivery Policy", "Delivery inside Nairobi County is free. Outside Nairobi, the fee is calculated from the road distance at checkout. Shop collection is free.\n\nDRAFT: add your delivery times and conditions."),
    "returns-policy": ("Returns and Refund Policy", "DRAFT: replace with your own returns and refund policy before launch."),
}


class Command(BaseCommand):
    help = "Create default business settings and editable website pages (only if missing)."

    def handle(self, *args, **opts):
        BusinessSettings.load()
        for slug, (title, body) in DEFAULTS.items():
            ContentPage.objects.get_or_create(slug=slug, defaults={"title": title, "body": body})
        self.stdout.write(self.style.SUCCESS("Defaults ready."))
