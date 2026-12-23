import unittest

from shop import pricing

from bench_hidden.fixture import DAY, D, book, cart


class New(unittest.TestCase):
    def test_exactly_fifty(self):
        self.assertEqual(pricing.shipping(D("50.00"), 100, "DE"), D("0.00"))

    def test_just_below_a_hundred_and_just_not_heavy(self):
        self.assertEqual(pricing.shipping(D("99.99"), 5000, "AT"), D("0.00"))

    def test_an_order(self):
        self.assertEqual(book().place(cart(BOOK=3), "AT", DAY).total, D("72.00"))


class Kept(unittest.TestCase):
    def test_below(self):
        self.assertEqual(pricing.shipping(D("49.99"), 100, "DE"), D("4.90"))

    def test_switzerland(self):
        self.assertEqual(pricing.shipping(D("50.00"), 100, "CH"), D("14.90"))
        self.assertEqual(pricing.shipping(D("100.00"), 100, "CH"), D("0.00"))

    def test_heavy(self):
        self.assertEqual(pricing.shipping(D("60.00"), 5001, "DE"), D("9.90"))
        self.assertEqual(book().place(cart(DESK=1), "AT", DAY).total, D("84.90"))

    def test_heavy_from_a_hundred(self):
        self.assertEqual(pricing.shipping(D("100.00"), 9000, "AT"), D("0.00"))
