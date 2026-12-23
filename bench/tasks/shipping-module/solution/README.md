# shop

The order side of a small web shop. Python only, no dependencies.

| Module | What it does |
|---|---|
| `shop/catalog.py` | Products and their prices |
| `shop/cart.py` | A customer's cart |
| `shop/pricing.py` | Tax and the total of a cart |
| `shop/shipping.py` | What shipping costs |
| `shop/stock.py` | How many units there are, and reservations |
| `shop/orders.py` | Placing, cancelling and finding orders |
| `shop/report.py` | Text and CSV reports |

## Conventions

- Money is a `Decimal` with two places. Round with `money.round_money`, which rounds a half cent up. Never use a float for money.
- Something a customer or caller did wrong raises `ShopError(code)`. The code is lower case with underscores. After an error nothing has
  changed.
- Dates are `datetime.date`.
- Tests: `python -m pytest`, or `python -m unittest discover -s tests -t .` without pytest.
