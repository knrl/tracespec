import csv
import io
from decimal import Decimal

from shop.catalog import Catalog
from shop.orders import Order


def turnover(orders: list[Order]) -> Decimal:
    """The value of all orders that were not cancelled."""
    return sum((o.total for o in orders if o.status != "cancelled"), Decimal("0.00"))


def _text(value: str) -> str:
    """A name that a spreadsheet will not run as a formula."""
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def lines_csv(orders: list[Order], catalog: Catalog) -> str:
    """One CSV row per order line: order, customer, product, quantity, price."""
    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(["order", "customer", "product", "quantity", "price"])
    for order in orders:
        for sku, quantity in order.lines.items():
            product = catalog.get(sku)
            rows.writerow([order.id, _text(order.customer), _text(product.name), quantity, product.price])
    return out.getvalue()
