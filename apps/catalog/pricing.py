"""Server-side pricing. The browser never supplies a price."""
from decimal import Decimal


def unit_price(variant, qty):
    """Return (unit_price, is_wholesale) for buying `qty` of this variant."""
    retail = variant.retail_now
    wholesale = variant.base_wholesale
    if wholesale is not None and qty >= variant.product.min_wholesale_qty and wholesale < retail:
        return Decimal(wholesale).quantize(Decimal("0.01")), True
    return retail, False
