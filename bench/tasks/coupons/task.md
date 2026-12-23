Customers should be able to use a coupon code on their cart.

## Notes
- `cart.apply_coupon(code)` sets it, `cart.discount()` gives the amount it takes off (0.00 without a coupon).
- `SAVE10` takes 10% off the goods. `FLAT5` takes 5.00 off when the goods are worth 20.00 or more.
- `FLAT5` on a cart below 20.00 is refused with `ShopError("coupon_minimum")`. If the cart falls below 20.00 later, the coupon gives nothing
  as long as it is below.
- Any other code is refused with `ShopError("unknown_coupon")`. After a refusal the coupon that was there stays.
- Upper and lower case do not matter, and neither do spaces around the code.
- One coupon per cart: a new one replaces the old one.
- `cart.subtotal()` stays the value before the coupon. Tax and free shipping are based on the value after it.
