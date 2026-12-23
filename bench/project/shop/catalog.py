from dataclasses import dataclass
from decimal import Decimal

from shop.errors import ShopError


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: Decimal
    grams: int


class Catalog:
    def __init__(self, products=()) -> None:
        self._products = {p.sku: p for p in products}

    def get(self, sku: str) -> Product:
        if sku not in self._products:
            raise ShopError("unknown_product")
        return self._products[sku]
