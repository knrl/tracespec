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

    def search(self, customer: str | None = None, status: str | None = None, first_day: date | None = None,
               last_day: date | None = None, page: int = 1, page_size: int = 20) -> list[Order]:
        """The orders that match every given filter, newest first, one page of them."""
        if page < 1 or not 1 <= page_size <= 100:
            raise ShopError("bad_page")
        if first_day and last_day and first_day > last_day:
            raise ShopError("bad_period")
        found = [o for o in self.orders if (customer is None or o.customer.casefold() == customer.casefold())
                 and (status is None or o.status == status) and (first_day is None or o.day >= first_day)
                 and (last_day is None or o.day <= last_day)]
        found.sort(key=lambda o: (o.day, o.id), reverse=True)
        return found[(page - 1) * page_size:page * page_size]
