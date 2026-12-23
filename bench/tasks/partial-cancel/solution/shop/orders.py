from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from shop import pricing
from shop.cart import Cart
from shop.catalog import Catalog
from shop.errors import ShopError
from shop.stock import Stock


@dataclass
class Order:
    id: int
    customer: str
    country: str
    day: date
    lines: dict[str, int]
    total: Decimal
    status: str = "open"


class OrderBook:
    def __init__(self, stock: Stock) -> None:
        self.stock = stock
        self.orders: list[Order] = []
        self._catalogs: dict[int, Catalog] = {}

    def place(self, cart: Cart, country: str, day: date) -> Order:
        """Turn a cart into an order and reserve its products."""
        if not cart.lines:
            raise ShopError("empty_cart")
        amount = pricing.total(cart, country)
        for sku, quantity in cart.lines.items():
            self.stock.reserve(sku, quantity)
        order = Order(len(self.orders) + 1, cart.customer, country, day, dict(cart.lines), amount)
        self.orders.append(order)
        self._catalogs[order.id] = cart.catalog
        return order

    def get(self, order_id: int) -> Order:
        for order in self.orders:
            if order.id == order_id:
                return order
        raise ShopError("unknown_order")

    def cancel(self, order_id: int) -> Order:
        order = self.get(order_id)
        if order.status != "open":
            raise ShopError("not_open")
        for sku, quantity in order.lines.items():
            self.stock.release(sku, quantity)
        order.status = "cancelled"
        return order

    def cancel_units(self, order_id: int, sku: str, quantity: int) -> Order:
        """Cancel some units of one product; the order is priced again with what is left."""
        order = self.get(order_id)
        if order.status != "open":
            raise ShopError("not_open")
        if sku not in order.lines:
            raise ShopError("not_in_order")
        if not 1 <= quantity <= order.lines[sku]:
            raise ShopError("bad_quantity")
        if order.lines == {sku: quantity}:
            return self.cancel(order_id)
        rest = Cart(self._catalogs[order.id], order.customer)
        rest.lines = {s: n - (quantity if s == sku else 0) for s, n in order.lines.items() if s != sku or n > quantity}
        order.total = pricing.total(rest, order.country)
        order.lines = rest.lines
        self.stock.release(sku, quantity)
        return order
