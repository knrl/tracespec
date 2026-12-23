`pricing.py` does too much. Move shipping into its own module, `shop/shipping.py`.

## Notes
- Nothing changes for a customer.
- `shop.shipping` holds the function `shipping` and the constants `RATES`, `HEAVY` and `FREE_FROM`.
- Programs outside this repository call `pricing.shipping(...)`. That has to go on working.
- One definition only: no copy stays behind in `pricing.py`.
- The README lists every module.
