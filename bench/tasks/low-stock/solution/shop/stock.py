import logging

from shop.errors import ShopError

log = logging.getLogger(__name__)


class Stock:
    """Units that can still be sold."""

    def __init__(self, levels=None, low_at=None, notify=None) -> None:
        self._levels: dict[str, int] = dict(levels or {})
        self._low_at: dict[str, int] = dict(low_at or {})
        self._notify = notify

    def level(self, sku: str) -> int:
        return self._levels.get(sku, 0)

    def reserve(self, sku: str, quantity: int) -> None:
        if self.level(sku) < quantity:
            raise ShopError("out_of_stock")
        before = self.level(sku)
        self._levels[sku] = before - quantity
        low = self._low_at.get(sku)
        if self._notify and low is not None and before > low >= before - quantity:
            try:
                self._notify(sku, before - quantity)
            except Exception:
                log.exception("the low stock notice for %s failed", sku)

    def release(self, sku: str, quantity: int) -> None:
        self._levels[sku] = self.level(sku) + quantity
