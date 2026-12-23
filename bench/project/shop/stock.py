from shop.errors import ShopError


class Stock:
    """Units that can still be sold."""

    def __init__(self, levels=None) -> None:
        self._levels: dict[str, int] = dict(levels or {})

    def level(self, sku: str) -> int:
        return self._levels.get(sku, 0)

    def reserve(self, sku: str, quantity: int) -> None:
        if self.level(sku) < quantity:
            raise ShopError("out_of_stock")
        self._levels[sku] = self.level(sku) - quantity

    def release(self, sku: str, quantity: int) -> None:
        self._levels[sku] = self.level(sku) + quantity
