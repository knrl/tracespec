import unittest
from decimal import Decimal

from shop.errors import ShopError
from tests.helpers import cart


class CartTests(unittest.TestCase):
    def test_lines_add_up(self):
        c = cart(PEN=2, BOOK=1)
        c.add("PEN")
        self.assertEqual(c.lines, {"PEN": 3, "BOOK": 1})
        self.assertEqual(c.subtotal(), Decimal("24.50"))
        self.assertEqual(c.grams(), 460)

    def test_remove(self):
        c = cart(PEN=2)
        c.remove("PEN")
        self.assertEqual(c.subtotal(), Decimal("0.00"))
        with self.assertRaises(ShopError):
            c.remove("PEN")

    def test_refuses_unknown_products_and_bad_quantities(self):
        for sku, quantity in (("NOPE", 1), ("PEN", 0), ("PEN", -1)):
            with self.assertRaises(ShopError):
                cart().add(sku, quantity)
