class ShopError(Exception):
    """A request the shop refuses. `code` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
