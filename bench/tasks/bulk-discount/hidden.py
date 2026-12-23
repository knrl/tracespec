import unittest

from shop import pricing, report

from bench_hidden.fixture import DAY, D, book, cart, catalog


class New(unittest.TestCase):
    def test_exactly_ten(self):
        self.assertEqual(cart(BOOK=10).line_total("BOOK"), D("180.00"))

    def test_only_the_large_line(self):
        self.assertEqual(cart(BOOK=9, PEN=20).subtotal(), D("207.00"))

    def test_reached_in_steps(self):
        c = cart(BOOK=6)
        c.add("BOOK", 4)
        self.assertEqual(c.subtotal(), D("180.00"))

    def test_rounded_half_up_per_line(self):
        self.assertEqual(cart(CLIP=15).line_total("CLIP"), D("4.46"))

    def test_free_shipping_looks_at_the_discounted_value(self):
        self.assertEqual(pricing.total(cart(PEN=72), "DE"), D("120.57"))

    def test_the_order_uses_it(self):
        self.assertEqual(book().place(cart(BOOK=10), "AT", DAY).total, D("216.00"))


class Kept(unittest.TestCase):
    def test_nine(self):
        self.assertEqual(cart(BOOK=9).subtotal(), D("180.00"))
        self.assertEqual(cart(BOOK=9, PEN=9).subtotal(), D("193.50"))

    def test_the_report_shows_the_list_price(self):
        b = book()
        b.place(cart(BOOK=10), "DE", DAY)
        self.assertIn("1,ada,Book,10,20.00", report.lines_csv(b.orders, catalog()))
