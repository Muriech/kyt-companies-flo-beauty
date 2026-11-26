import re
import unicodedata
from decimal import Decimal

from apps.core.models import BusinessSettings

from .models import DeliveryDestination


COUNTIES = [
    "Baringo", "Bomet", "Bungoma", "Busia", "Elgeyo-Marakwet",
    "Embu", "Garissa", "Homa Bay", "Isiolo", "Kajiado",
    "Kakamega", "Kericho", "Kiambu", "Kilifi", "Kirinyaga",
    "Kisii", "Kisumu", "Kitui", "Kwale", "Laikipia", "Lamu",
    "Machakos", "Makueni", "Mandera", "Marsabit", "Meru",
    "Migori", "Mombasa", "Murang'a", "Nairobi", "Nakuru",
    "Nandi", "Narok", "Nyamira", "Nyandarua", "Nyeri",
    "Samburu", "Siaya", "Taita-Taveta", "Tana River",
    "Tharaka-Nithi", "Trans Nzoia", "Turkana", "Uasin Gishu",
    "Vihiga", "Wajir", "West Pokot",
]


class DeliveryError(Exception):
    """Customer-friendly delivery pricing or availability error."""

    pass


def normalize_location(value):
    """
    Normalize a county or town name for exact alias matching.

    Examples:
        'Murang'a'       -> 'muranga'
        'MURANG'A'       -> 'muranga'
        '  Nairobi  '    -> 'nairobi'
        'Thika-Town'     -> 'thikatown'

    This does not perform partial or substring matching.
    """
    if not value:
        return ""

    value = unicodedata.normalize("NFKD", str(value))
    value = "".join(
        character
        for character in value
        if not unicodedata.combining(character)
    )

    value = value.casefold()

    return "".join(
        character
        for character in value
        if character.isalnum()
    )


def parse_aliases(value):
    """
    Read aliases stored one per line.

    Empty lines are ignored. Each alias is normalized before matching.
    """
    if not value:
        return set()

    return {
        normalize_location(line)
        for line in value.splitlines()
        if normalize_location(line)
    }


def _check_global_suspension(settings_obj):
    """Prevent new delivery orders when all deliveries are suspended."""
    if not settings_obj.delivery_suspended:
        return

    reason = settings_obj.delivery_suspension_reason.strip()

    if reason:
        raise DeliveryError(
            f"Delivery is temporarily unavailable. {reason}"
        )

    raise DeliveryError(
        "Delivery is temporarily unavailable. "
        "Please choose shop collection or contact us."
    )


def _check_destination_availability(destination):
    """Reject inactive or suspended destinations."""
    if not destination.is_active:
        raise DeliveryError(
            f"Delivery to {destination.name} is currently unavailable. "
            "Please choose another destination or shop collection."
        )

    if destination.is_suspended:
        reason = destination.suspension_reason.strip()

        if reason:
            raise DeliveryError(
                f"Delivery to {destination.name} is temporarily suspended. "
                f"{reason}"
            )

        raise DeliveryError(
            f"Delivery to {destination.name} is temporarily suspended. "
            "Please choose another destination or shop collection."
        )


def find_destination(county, town):
    """
    Find the configured destination for a county and town.

    Matching order:
    1. County-wide destination with an exact county alias.
    2. Destination with an exact town alias.
    3. The configured fallback destination.

    Inactive and suspended destinations are still considered matches.
    This prevents a suspended or deactivated destination from silently
    falling through to the fallback tariff.
    """
    normalized_county = normalize_location(county)
    normalized_town = normalize_location(town)

    if not normalized_county:
        raise DeliveryError("Please choose your county.")

    if not normalized_town:
        raise DeliveryError("Please enter your town.")

    destinations = list(
        DeliveryDestination.objects.all().order_by(
            "sort_order",
            "name",
            "pk"
        )
    )

    # 1. County-wide matching.
    # County-wide rules take priority over town aliases.
    for destination in destinations:
        if not destination.is_county_wide:
            continue

        county_aliases = parse_aliases(destination.county_aliases)

        if normalized_county in county_aliases:
            return destination

    # 2. Exact town alias matching.
    for destination in destinations:
        if destination.is_fallback or destination.is_county_wide:
            continue

        town_aliases = parse_aliases(destination.town_aliases)

        if normalized_town in town_aliases:
            return destination

    # 3. Fallback for destinations without another matching zone.
    fallback = next(
        (
            destination
            for destination in destinations
            if destination.is_fallback
        ),
        None
    )

    if fallback is None:
        raise DeliveryError(
            "We do not have a delivery tariff configured for your "
            "destination yet. Please contact us or choose shop collection."
        )

    return fallback


def quote(
    delivery_method,
    county="",
    town="",
    estate="",
    address="",
    lat=None,
    lng=None,
):
    """
    Calculate the customer's delivery charge.

    Returns:
        {
            "fee": Decimal,
            "distance_km": None,
            "destination": DeliveryDestination | None,
        }

    Collection:
        Always free and remains available during delivery suspensions.

    Delivery:
        Uses the configured destination tariff. No Google Routes API
        request or road-distance calculation is required.
    """

    # Collection is independent of delivery availability.
    if delivery_method == "collection":
        return {
            "fee": Decimal("0.00"),
            "distance_km": None,
            "destination": None,
        }

    if delivery_method != "delivery":
        raise DeliveryError(
            "Please select a valid delivery method."
        )

    settings_obj = BusinessSettings.load()

    # Global suspension applies only to new delivery orders.
    _check_global_suspension(settings_obj)

    if not county:
        raise DeliveryError("Please choose your county.")

    if not town:
        raise DeliveryError("Please enter your town.")

    # Resolve the destination, including inactive and suspended matches.
    destination = find_destination(county, town)

    # Do not allow a disabled destination to fall through to another tariff.
    _check_destination_availability(destination)

    return {
        "fee": destination.customer_fee.quantize(Decimal("0.01")),
        "distance_km": None,
        "destination": destination,
    }
