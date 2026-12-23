When an order is refused because one product is out of stock, the other products of the cart stay reserved, although nobody bought them.

## Notes
- After a refused order the stock of every product is what it was before.
- The refusal stays `ShopError("out_of_stock")`, and no order is recorded.
