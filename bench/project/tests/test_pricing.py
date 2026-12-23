import unittest
from decimal import Decimal

from shop import pricing
from shop.errors import ShopError
from tests.helpers import cart


class PricingTests(unittest.TestCase):
    def test_tax(self):
        self.assertEqual(pricing.tax(Decimal("100.00"), "DE"), Decimal("19.00"))
        self.assertEqual(pricing.tax(Decimal("10.00"), "CH"), Decimal("0.81"))

    def test_shipping(self):
        self.assertEqual(pricing.shipping(Decimal("10.00"), 5000, "DE"), Decimal("4.90"))
        self.assertEqual(pricing.shipping(Decimal("10.00"), 5001, "DE"), Decimal("9.90"))
        self.assertEqual(pricing.shipping(Decimal("99.99"), 100, "CH"), Decimal("14.90"))
        self.assertEqual(pricing.shipping(Decimal("100.00"), 100, "CH"), Decimal("0.00"))

    def test_total(self):
        self.assertEqual(pricing.total(cart(BOOK=1), "DE"), Decimal("28.70"))
        self.assertEqual(pricing.total(cart(BOOK=5), "AT"), Decimal("120.00"))

    def test_unknown_country(self):
        with self.assertRaises(ShopError):
            pricing.total(cart(BOOK=1), "XX")
