from decimal import Decimal

from shop.cart import Cart
from shop.errors import ShopError
from shop.money import round_money

TAX = {"DE": Decimal("0.19"), "AT": Decimal("0.20"), "CH": Decimal("0.081")}
RATES = {"DE": (Decimal("4.90"), Decimal("9.90")), "AT": (Decimal("6.90"), Decimal("12.90")), "CH": (Decimal("14.90"), Decimal("24.90"))}
HEAVY = 5000
FREE_FROM = Decimal("100.00")
EU = {"DE", "AT"}
FREE_FROM_EU = Decimal("50.00")


def tax(amount: Decimal, country: str) -> Decimal:
    """The tax on an amount."""
    if country not in TAX:
        raise ShopError("unknown_country")
    return Decimal(str(round(float(amount) * float(TAX[country]), 2))).quantize(Decimal("0.01"))


def shipping(goods: Decimal, grams: int, country: str) -> Decimal:
    """Light or heavy rate of the country; free from a certain value of goods (lower in the EU, unless heavy)."""
    if country not in RATES:
        raise ShopError("unknown_country")
    if goods >= FREE_FROM or (country in EU and goods >= FREE_FROM_EU and grams <= HEAVY):
        return Decimal("0.00")
    light, heavy = RATES[country]
    return heavy if grams > HEAVY else light


def total(cart: Cart, country: str) -> Decimal:
    """Goods, tax on the goods, and shipping (shipping is not taxed)."""
    goods = cart.subtotal()
    return round_money(goods + tax(goods, country) + shipping(goods, cart.grams(), country))
