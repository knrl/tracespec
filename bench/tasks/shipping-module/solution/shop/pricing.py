from decimal import Decimal

from shop.cart import Cart
from shop.errors import ShopError
from shop.money import round_money
from shop.shipping import shipping

TAX = {"DE": Decimal("0.19"), "AT": Decimal("0.20"), "CH": Decimal("0.081")}


def tax(amount: Decimal, country: str) -> Decimal:
    """The tax on an amount."""
    if country not in TAX:
        raise ShopError("unknown_country")
    return Decimal(str(round(float(amount) * float(TAX[country]), 2))).quantize(Decimal("0.01"))


def total(cart: Cart, country: str) -> Decimal:
    """Goods, tax on the goods, and shipping (shipping is not taxed)."""
    goods = cart.subtotal()
    return round_money(goods + tax(goods, country) + shipping(goods, cart.grams(), country))
