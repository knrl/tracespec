from datetime import date
from decimal import Decimal

from shop.cart import Cart
from shop.catalog import Catalog, Product
from shop.orders import OrderBook
from shop.stock import Stock

DAY = date(2026, 3, 2)


def catalog() -> Catalog:
    return Catalog([Product("PEN", "Pen", Decimal("1.50"), 20), Product("BOOK", "Book", Decimal("20.00"), 400),
                    Product("LAMP", "Lamp", Decimal("49.99"), 2600)])


def cart(customer: str = "ada", **lines: int) -> Cart:
    c = Cart(catalog(), customer)
    for sku, quantity in lines.items():
        c.add(sku, quantity)
    return c


def book(**levels: int) -> OrderBook:
    return OrderBook(Stock(levels or {"PEN": 100, "BOOK": 100, "LAMP": 100}))
