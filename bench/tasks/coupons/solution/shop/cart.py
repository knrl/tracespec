from decimal import Decimal

from shop.catalog import Catalog
from shop.errors import ShopError
from shop.money import round_money

NOTHING = Decimal("0.00")
FLAT_FROM = Decimal("20.00")
COUPONS = {
    "SAVE10": lambda goods: round_money(goods * Decimal("0.10")),
    "FLAT5": lambda goods: Decimal("5.00") if goods >= FLAT_FROM else NOTHING,
}


class Cart:
    """What a customer wants to buy: one line per product."""

    def __init__(self, catalog: Catalog, customer: str) -> None:
        self.catalog = catalog
        self.customer = customer
        self.lines: dict[str, int] = {}
        self.coupon: str | None = None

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
        return self.catalog.get(sku).price * self.lines[sku]

    def subtotal(self) -> Decimal:
        return sum((self.line_total(sku) for sku in self.lines), Decimal("0.00"))

    def apply_coupon(self, code: str) -> None:
        code = code.strip().upper()
        if code not in COUPONS:
            raise ShopError("unknown_coupon")
        if code == "FLAT5" and self.subtotal() < FLAT_FROM:
            raise ShopError("coupon_minimum")
        self.coupon = code

    def discount(self) -> Decimal:
        """What the coupon takes off the goods."""
        return COUPONS[self.coupon](self.subtotal()) if self.coupon else NOTHING

    def grams(self) -> int:
        return sum(self.catalog.get(sku).grams * n for sku, n in self.lines.items())
