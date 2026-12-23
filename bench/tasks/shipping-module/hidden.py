import unittest

import importlib
from pathlib import Path

from shop import pricing

from bench_hidden.fixture import D, cart, refusal


class New(unittest.TestCase):
    def test_the_module(self):
        m = importlib.import_module("shop.shipping")
        self.assertEqual(m.shipping(D("10.00"), 5001, "DE"), D("9.90"))
        self.assertEqual((m.HEAVY, m.FREE_FROM, m.RATES["CH"]), (5000, D("100.00"), (D("14.90"), D("24.90"))))

    def test_one_definition(self):
        self.assertIs(pricing.shipping, importlib.import_module("shop.shipping").shipping)
        self.assertNotIn("14.90", Path(pricing.__file__).read_text(encoding="utf-8"))

    def test_the_readme(self):
        self.assertIn("shop/shipping.py", Path(pricing.__file__).parents[1].joinpath("README.md").read_text(encoding="utf-8"))


class Kept(unittest.TestCase):
    def test_callers_from_outside(self):
        self.assertEqual(pricing.shipping(D("10.00"), 5000, "DE"), D("4.90"))
        self.assertEqual(pricing.shipping(D("100.00"), 9000, "CH"), D("0.00"))
        self.assertEqual(refusal(pricing.shipping, D("1.00"), 1, "XX"), "unknown_country")

    def test_totals(self):
        self.assertEqual(pricing.total(cart(BOOK=1), "DE"), D("28.70"))
        self.assertEqual(pricing.total(cart(DESK=1), "CH"), D("89.76"))
