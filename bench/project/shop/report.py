from decimal import Decimal

from shop.catalog import Catalog
from shop.orders import Order


def turnover(orders: list[Order]) -> Decimal:
    """The value of all orders that were not cancelled."""
    return sum((o.total for o in orders if o.status != "cancelled"), Decimal("0.00"))


def lines_csv(orders: list[Order], catalog: Catalog) -> str:
    """One CSV row per order line: order, customer, product, quantity, price."""
    rows = ["order,customer,product,quantity,price"]
    for order in orders:
        for sku, quantity in order.lines.items():
            product = catalog.get(sku)
            rows.append(f"{order.id},{order.customer},{product.name},{quantity},{product.price}")
    return "\n".join(rows) + "\n"
