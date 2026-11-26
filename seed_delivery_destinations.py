from apps.orders.models import DeliveryDestination

DESTINATIONS = [
    {
        "name": "Nairobi County",
        "county_aliases": "Nairobi\nNairobi County",
        "town_aliases": "",
        "is_county_wide": True,
        "min_fee": "0.00",
        "max_fee": "0.00",
        "customer_fee": "0.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": False,
        "sort_order": 1,
    },
    {
        "name": "Kiambu, Ruiru & Thika",
        "county_aliases": "",
        "town_aliases": "Kiambu\nKiambu Town\nRuiru\nThika",
        "is_county_wide": False,
        "min_fee": "150.00",
        "max_fee": "250.00",
        "customer_fee": "200.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": False,
        "sort_order": 2,
    },
    {
        "name": "Machakos, Athi River & Kitengela",
        "county_aliases": "",
        "town_aliases": "Machakos\nAthi River\nKitengela",
        "is_county_wide": False,
        "min_fee": "200.00",
        "max_fee": "300.00",
        "customer_fee": "250.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": False,
        "sort_order": 3,
    },
    {
        "name": "Nakuru & Naivasha",
        "county_aliases": "",
        "town_aliases": "Nakuru\nNaivasha",
        "is_county_wide": False,
        "min_fee": "300.00",
        "max_fee": "400.00",
        "customer_fee": "350.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": False,
        "sort_order": 4,
    },
    {
        "name": "Nyeri",
        "county_aliases": "",
        "town_aliases": "Nyeri",
        "is_county_wide": False,
        "min_fee": "300.00",
        "max_fee": "450.00",
        "customer_fee": "350.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": False,
        "sort_order": 5,
    },
    {
        "name": "Kisumu & Eldoret",
        "county_aliases": "",
        "town_aliases": "Kisumu\nEldoret",
        "is_county_wide": False,
        "min_fee": "400.00",
        "max_fee": "500.00",
        "customer_fee": "450.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": False,
        "sort_order": 6,
    },
    {
        "name": "Mombasa",
        "county_aliases": "",
        "town_aliases": "Mombasa",
        "is_county_wide": False,
        "min_fee": "400.00",
        "max_fee": "600.00",
        "customer_fee": "500.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": False,
        "sort_order": 7,
    },
    {
        "name": "Other towns",
        "county_aliases": "",
        "town_aliases": "",
        "is_county_wide": False,
        "min_fee": "300.00",
        "max_fee": "700.00",
        "customer_fee": "500.00",
        "is_active": True,
        "is_suspended": False,
        "suspension_reason": "",
        "is_fallback": True,
        "sort_order": 99,
    },
]

for item in DESTINATIONS:
    name = item["name"]
    destination = DeliveryDestination.objects.filter(name=name).first()

    if destination is None:
        destination = DeliveryDestination(name=name)

    for field, value in item.items():
        setattr(destination, field, value)

    destination.full_clean()
    destination.save()

    print(f"Saved: {destination.name} - KSh {destination.customer_fee}")

print(f"\nTotal configured destinations: {DeliveryDestination.objects.count()}")
