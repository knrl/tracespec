Tell the buyer when a product is running low.

## Notes
- `Stock(levels, low_at={"PEN": 10}, notify=callback)`; both new arguments are optional. The callback is called as `notify(sku, level)`.
- It is called once, when the level falls to the `low_at` of the product or below. While the level stays there it is not called again. After
  the level was above it again, the next fall counts again.
- A product without a `low_at` never notifies. A level that is low from the start does not either.
- An order that is refused never notifies.
- When the callback fails, the order goes through all the same.
