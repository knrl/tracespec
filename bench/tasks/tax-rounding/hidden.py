import unittest

from shop import pricing
from shop.money import round_money

from bench_hidden.fixture import DAY, D, book, cart, refusal


class New(unittest.TestCase):
    def test_the_reported_case(self):
        self.assertEqual(pricing.tax(D("4.50"), "DE"), D("0.86"))
        self.assertEqual(book().place(cart(PEN=3), "DE", DAY).total, D("10.26"))

    def test_another_country(self):
        self.assertEqual(pricing.tax(D("25.00"), "CH"), D("2.03"))

    def test_every_amount_up_to_forty(self):
        wrong = [(c, n) for c, rate in pricing.TAX.items() for n in range(4000) if pricing.tax(D(n) / 100, c) != round_money(D(n) / 100 * rate)]
        self.assertEqual(wrong, [])


class Kept(unittest.TestCase):
    def test_other_amounts(self):
        self.assertEqual(pricing.tax(D("100.00"), "DE"), D("19.00"))
        self.assertEqual(str(pricing.tax(D("0"), "AT")), "0.00")
        self.assertEqual(refusal(pricing.tax, D("1.00"), "XX"), "unknown_country")
