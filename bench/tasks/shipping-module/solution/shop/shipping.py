from decimal import Decimal

from shop.errors import ShopError

RATES = {"DE": (Decimal("4.90"), Decimal("9.90")), "AT": (Decimal("6.90"), Decimal("12.90")), "CH": (Decimal("14.90"), Decimal("24.90"))}
HEAVY = 5000
FREE_FROM = Decimal("100.00")


def shipping(goods: Decimal, grams: int, country: str) -> Decimal:
    """Light or heavy rate of the country; free from a certain value of goods."""
    if country not in RATES:
        raise ShopError("unknown_country")
    if goods >= FREE_FROM:
        return Decimal("0.00")
    light, heavy = RATES[country]
    return heavy if grams > HEAVY else light
