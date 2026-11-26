import hashlib
from decimal import Decimal, ROUND_HALF_UP

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.catalog.models import Brand, Category, Product, Variant


# These are provisional sample prices. Adjust them through the dashboard.
# All products are sample listings, not confirmation of physical stock.

CATALOGUE = {
    "Makeup": {
        "brands": ["Maybelline", "L'Oreal Paris", "NYX Professional Makeup", "Revlon"],
        "base": 850,
        "step": 250,
        "items": [
            "Fit Me Matte Foundation",
            "Hydrating Liquid Foundation",
            "Full Coverage Foundation",
            "Daily Wear Concealer",
            "Full Coverage Concealer",
            "Loose Setting Powder",
            "Pressed Face Powder",
            "Matte Lipstick",
            "Cream Finish Lipstick",
            "Liquid Matte Lip Color",
            "High Shine Lip Gloss",
            "Volumizing Mascara",
            "Waterproof Eyeliner",
            "Eyeshadow Palette",
            "Face Primer",
            "Makeup Setting Spray",
            "Liquid Blush",
            "Powder Blush",
            "Face Highlighter",
            "Contour Palette",
            "Color Correcting Concealer",
            "Brow Defining Pencil",
            "Brow Gel",
            "Makeup Remover",
        ],
    },
    "Skincare": {
        "brands": ["Nivea", "Garnier", "Neutrogena", "The Ordinary"],
        "base": 700,
        "step": 200,
        "items": [
            "Gentle Facial Cleanser",
            "Foaming Face Wash",
            "Vitamin C Brightening Serum",
            "Hyaluronic Acid Serum",
            "Niacinamide Serum",
            "Daily Face Moisturizer",
            "Oil Free Moisturizer",
            "SPF 50 Sunscreen",
            "SPF 30 Daily Sunscreen",
            "Exfoliating Face Scrub",
            "Hydrating Face Mask",
            "Clay Face Mask",
            "Micellar Cleansing Water",
            "Facial Toner",
            "Retinol Night Serum",
            "Eye Contour Cream",
            "Acne Control Gel",
            "Gentle Makeup Remover",
            "Aloe Vera Face Gel",
            "Overnight Repair Cream",
            "Lip Care Balm",
            "Pore Refining Toner",
            "Brightening Face Cream",
            "Daily Facial Care Set",
        ],
    },
    "Haircare": {
        "brands": ["Cantu", "Aunt Jackie's", "SheaMoisture", "TRESemmé"],
        "base": 650,
        "step": 250,
        "items": [
            "Moisturizing Shampoo",
            "Hydrating Conditioner",
            "Leave In Conditioner",
            "Curl Activating Cream",
            "Curl Defining Gel",
            "Hair Growth Oil",
            "Argan Hair Oil",
            "Coconut Hair Oil",
            "Deep Conditioning Treatment",
            "Hair Repair Mask",
            "Anti Dandruff Shampoo",
            "Hair Food Cream",
            "Edge Control Gel",
            "Hair Styling Mousse",
            "Heat Protection Spray",
            "Hair Relaxer Kit",
            "Scalp Treatment Oil",
            "Hair Detangling Spray",
            "Shea Butter Hair Cream",
            "Hair Strengthening Serum",
            "Dry Shampoo",
            "Hair Shine Spray",
            "Braiding Gel",
            "Hair Treatment Set",
        ],
    },
    "Fragrances": {
        "brands": ["Lattafa", "Armaf", "Rasasi", "Body Fantasies"],
        "base": 900,
        "step": 350,
        "items": [
            "Women's Eau de Parfum",
            "Men's Eau de Parfum",
            "Unisex Eau de Parfum",
            "Floral Body Mist",
            "Vanilla Body Mist",
            "Fresh Citrus Perfume",
            "Oud Fragrance",
            "Amber Fragrance",
            "Sweet Floral Fragrance",
            "Long Lasting Body Spray",
            "Pocket Perfume",
            "Perfume Gift Set",
            "Women's Roll On Perfume",
            "Men's Roll On Perfume",
            "Luxury Fragrance Collection",
            "Fresh Daily Wear Cologne",
            "Oriental Fragrance",
            "Fruity Body Spray",
            "Perfumed Hair Mist",
            "Fragrance Oil",
            "Travel Perfume Set",
            "Premium Perfume Spray",
            "Evening Wear Fragrance",
            "Everyday Signature Perfume",
        ],
    },
    "Body Care": {
        "brands": ["Dove", "Vaseline", "Nivea", "Palmer's"],
        "base": 450,
        "step": 150,
        "items": [
            "Daily Body Lotion",
            "Intensive Moisture Lotion",
            "Cocoa Butter Body Lotion",
            "Body Butter",
            "Shea Butter Body Cream",
            "Vitamin E Body Oil",
            "Coconut Body Oil",
            "Exfoliating Body Scrub",
            "Hydrating Shower Gel",
            "Refreshing Body Wash",
            "Moisturizing Beauty Soap",
            "Antibacterial Bath Soap",
            "Hand and Body Cream",
            "Foot Repair Cream",
            "Petroleum Jelly",
            "Body Polishing Scrub",
            "Deodorant Roll On",
            "Antiperspirant Spray",
            "Body Care Gift Set",
            "Dry Skin Repair Cream",
            "Hand Moisturizing Lotion",
            "After Shower Body Oil",
            "Body Cleansing Bar",
            "Stretch Mark Care Lotion",
        ],
    },
    "Nail Care": {
        "brands": ["Essie", "OPI", "Sally Hansen", "Kiss"],
        "base": 300,
        "step": 100,
        "items": [
            "Classic Nail Polish",
            "Gel Effect Nail Polish",
            "Quick Dry Nail Polish",
            "Nail Polish Remover",
            "Nail Strengthener",
            "Nail Growth Treatment",
            "Cuticle Oil",
            "Cuticle Remover",
            "French Manicure Kit",
            "Artificial Nail Set",
            "Press On Nails",
            "Nail Glue",
            "Nail Art Decoration Kit",
            "Nail Buffer Block",
            "Nail File Set",
            "Base Coat Polish",
            "Glossy Top Coat",
            "Matte Top Coat",
            "Nail Care Treatment Set",
            "Nail Repair Serum",
            "Nail Polish Collection",
            "Nail Art Brushes",
            "Manicure Tool Set",
            "Pedicure Care Set",
        ],
    },
    "Beauty Accessories": {
        "brands": ["Real Techniques", "Beautyblender", "Ardell", "Kiss"],
        "base": 250,
        "step": 150,
        "items": [
            "Professional Makeup Brush Set",
            "Foundation Brush",
            "Powder Makeup Brush",
            "Blending Makeup Sponge",
            "Beauty Blender Sponge Set",
            "Angled Contour Brush",
            "Eyeshadow Brush Set",
            "Makeup Application Puff",
            "Strip Eyelashes",
            "Individual Eyelashes",
            "Magnetic Eyelashes",
            "Eyelash Adhesive",
            "Eyebrow Shaping Kit",
            "Makeup Travel Bag",
            "Cosmetic Storage Organizer",
            "Portable Makeup Mirror",
            "Stainless Steel Tweezers",
            "Eyelash Curler",
            "Makeup Mixing Palette",
            "Facial Cleansing Brush",
            "Reusable Makeup Remover Pads",
            "Makeup Spatula Set",
            "Hair Sectioning Clips",
            "Beauty Tool Starter Kit",
        ],
    },
    "Oral & Personal Care": {
        "brands": ["Colgate", "Oral-B", "Sensodyne", "Gillette"],
        "base": 250,
        "step": 100,
        "items": [
            "Daily Toothpaste",
            "Whitening Toothpaste",
            "Sensitive Teeth Toothpaste",
            "Fresh Breath Mouthwash",
            "Soft Toothbrush",
            "Electric Toothbrush Head",
            "Dental Floss",
            "Tongue Cleaner",
            "Travel Dental Care Kit",
            "Manual Toothbrush Set",
            "Daily Shaving Cream",
            "Sensitive Skin Shaving Gel",
            "Disposable Razor Set",
            "Moisturizing Shaving Balm",
            "Personal Care Travel Set",
            "Underarm Deodorant",
            "Daily Hygiene Wipes",
            "Cotton Wool Pads",
            "Cotton Buds",
            "Personal Care Gift Set",
            "After Shave Lotion",
            "Body Cleansing Wipes",
            "Gentle Personal Wash",
            "Daily Care Essentials Kit",
        ],
    },
}


class Command(BaseCommand):
    help = "Safely import the MAISON BELLE sample beauty catalogue."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview the import without changing the database.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]

        total = sum(len(data["items"]) for data in CATALOGUE.values())
        created = 0
        skipped = 0
        brands_created = 0
        categories_created = 0

        self.stdout.write(
            self.style.NOTICE(
                f"MAISON BELLE catalogue: {total} sample products planned."
            )
        )

        try:
            with transaction.atomic():
                for category_name, data in CATALOGUE.items():
                    category = None

                    if not dry_run:
                        category, category_created = Category.objects.get_or_create(
                            name=category_name,
                            defaults={"is_active": True},
                        )
                        categories_created += int(category_created)

                    for index, item_name in enumerate(data["items"]):
                        brand_name = data["brands"][index % len(data["brands"])]

                        identity = (
                            f"MAISON-BELLE|{category_name}|"
                            f"{brand_name}|{item_name}"
                        )
                        digest = hashlib.sha256(
                            identity.encode("utf-8")
                        ).hexdigest()[:12].upper()

                        sku = f"MB-{digest}"
                        variant_sku = f"{sku}-V1"

                        if Product.objects.filter(sku=sku).exists():
                            skipped += 1
                            continue

                        if dry_run:
                            created += 1
                            continue

                        brand, brand_created = Brand.objects.get_or_create(
                            name=brand_name,
                        )
                        brands_created += int(brand_created)

                        retail = Decimal(
                            data["base"] + (index % 6) * data["step"]
                        ).quantize(Decimal("0.01"))

                        wholesale = (
                            retail * Decimal("0.82")
                        ).quantize(
                            Decimal("0.01"),
                            rounding=ROUND_HALF_UP,
                        )

                        if Variant.objects.filter(sku=variant_sku).exists():
                            raise CommandError(
                                f"Variant SKU conflict: {variant_sku}. "
                                "Import cancelled to protect existing data."
                            )

                        product = Product.objects.create(
                            name=f"{brand_name} {item_name}",
                            sku=sku,
                            category=category,
                            brand=brand,
                            description=(
                                "Sample MAISON BELLE catalogue listing. "
                                "Confirm the exact product specifications, "
                                "packaging and final selling price before sale."
                            ),
                            retail_price=retail,
                            wholesale_price=wholesale,
                            min_wholesale_qty=6,
                            low_stock_threshold=5,
                            is_active=True,
                            is_featured=False,
                            metadata={
                                "sample_catalogue": "MAISON BELLE",
                                "price_status": "temporary",
                                "inventory_status": "sample_not_verified",
                            },
                        )

                        Variant.objects.create(
                            product=product,
                            name="Default",
                            sku=variant_sku,
                            stock_qty=0,
                            is_active=True,
                        )

                        created += 1

                if dry_run:
                    transaction.set_rollback(True)

        except Exception as exc:
            raise CommandError(
                f"Catalogue import failed. Database transaction rolled back: {exc}"
            ) from exc

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Catalogue import summary"))
        self.stdout.write(f"Products planned/created: {created}")
        self.stdout.write(f"Existing products skipped: {skipped}")

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    "DRY RUN ONLY: No database records were changed."
                )
            )
        else:
            self.stdout.write(f"New categories: {categories_created}")
            self.stdout.write(f"New brands: {brands_created}")
            self.stdout.write(
                self.style.SUCCESS(
                    "Import completed. All new variants have zero stock."
                )
            )
