from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from shop import pricing
from shop.cart import Cart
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

    def place(self, cart: Cart, country: str, day: date) -> Order:
        """Turn a cart into an order and reserve its products."""
        if not cart.lines:
            raise ShopError("empty_cart")
        amount = pricing.total(cart, country)
        if any(self.stock.level(sku) < quantity for sku, quantity in cart.lines.items()):
            raise ShopError("out_of_stock")
        for sku, quantity in cart.lines.items():
            self.stock.reserve(sku, quantity)
        order = Order(len(self.orders) + 1, cart.customer, country, day, dict(cart.lines), amount)
        self.orders.append(order)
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
