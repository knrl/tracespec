from decimal import Decimal

from shop.catalog import Catalog
from shop.errors import ShopError
from shop.money import round_money

BULK_FROM = 10
BULK_FACTOR = Decimal("0.90")


class Cart:
    """What a customer wants to buy: one line per product."""

    def __init__(self, catalog: Catalog, customer: str) -> None:
        self.catalog = catalog
        self.customer = customer
        self.lines: dict[str, int] = {}

    def add(self, sku: str, quantity: int = 1) -> None:
        self.catalog.get(sku)
        if quantity < 1:
            raise ShopError("bad_quantity")
        self.lines[sku] = self.lines.get(sku, 0) + quantity

    def remove(self, sku: str) -> None:
        if sku not in self.lines:
            raise ShopError("not_in_cart")
        del self.lines[sku]

    def line_total(self, sku: str) -> Decimal:
        value = self.catalog.get(sku).price * self.lines[sku]
        return round_money(value * BULK_FACTOR) if self.lines[sku] >= BULK_FROM else value

    def subtotal(self) -> Decimal:
        return sum((self.line_total(sku) for sku in self.lines), Decimal("0.00"))

    def grams(self) -> int:
        return sum(self.catalog.get(sku).grams * n for sku, n in self.lines.items())
