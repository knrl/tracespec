Customers want to cancel a part of an order, not only the whole order.

## Notes
- `book.cancel_units(order_id, sku, quantity)` cancels that many units of one product and returns the order.
- The units go back into stock. The total becomes what an order with the remaining units costs, with tax and shipping.
- A product with no units left disappears from `order.lines`.
- When nothing is left, the result is the same as after `cancel`: the status is `cancelled` and the total stays as it was.
- Refusals: more units than the order has, or fewer than 1: `bad_quantity`. A product that is not in the order: `not_in_order`. An order
  that is not open: `not_open`. An unknown order: `unknown_order`.
