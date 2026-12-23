"""What the hidden tests build their data with. Copied next to them, so nothing an agent does to tests/helpers.py matters."""
from datetime import date
from decimal import Decimal

from shop.cart import Cart
from shop.catalog import Catalog, Product
from shop.errors import ShopError
from shop.orders import OrderBook
from shop.stock import Stock

DAY = date(2026, 3, 2)
D = Decimal
NAMES = {"PEN": "Pen", "BOOK": "Book", "LAMP": "Lamp", "CLIP": "Clip", "DESK": "Desk"}


def catalog(**names):
    n = {**NAMES, **names}
    return Catalog([Product("PEN", n["PEN"], D("1.50"), 20), Product("BOOK", n["BOOK"], D("20.00"), 400),
                    Product("LAMP", n["LAMP"], D("49.99"), 2600), Product("CLIP", n["CLIP"], D("0.33"), 1),
                    Product("DESK", n["DESK"], D("60.00"), 9000)])


def cart(customer="ada", **lines):
    c = Cart(catalog(), customer)
    for sku, quantity in lines.items():
        c.add(sku, quantity)
    return c


def book(**levels):
    return OrderBook(Stock({**dict.fromkeys(NAMES, 100), **levels}))


def refusal(call, *args, **kwargs):
    """The code of the ShopError a call raises, or None when it raises none."""
    try:
        call(*args, **kwargs)
    except ShopError as e:
        return e.code
    return None
