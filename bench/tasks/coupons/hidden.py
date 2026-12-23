import unittest

from shop import pricing

from bench_hidden.fixture import DAY, D, book, cart, refusal


def with_coupon(code, **lines):
    c = cart(**lines)
    c.apply_coupon(code)
    return c


class New(unittest.TestCase):
    def test_ten_percent(self):
        c = with_coupon("SAVE10", BOOK=2)
        self.assertEqual((c.discount(), c.subtotal()), (D("4.00"), D("40.00")))

    def test_ten_percent_is_rounded_half_up(self):
        self.assertEqual(with_coupon("SAVE10", PEN=1, CLIP=5).discount(), D("0.32"))

    def test_flat_from_exactly_twenty(self):
        self.assertEqual(with_coupon("FLAT5", BOOK=1).discount(), D("5.00"))
        self.assertEqual(refusal(cart(PEN=13).apply_coupon, "FLAT5"), "coupon_minimum")

    def test_flat_gives_nothing_while_the_cart_is_too_small(self):
        c = with_coupon("FLAT5", BOOK=1, PEN=1)
        c.remove("BOOK")
        self.assertEqual(c.discount(), D("0.00"))
        c.add("BOOK")
        self.assertEqual(c.discount(), D("5.00"))

    def test_spelling(self):
        self.assertEqual(with_coupon("  save10 ", BOOK=1).discount(), D("2.00"))

    def test_a_new_one_replaces_the_old_one(self):
        c = with_coupon("SAVE10", BOOK=2)
        c.apply_coupon("FLAT5")
        self.assertEqual(c.discount(), D("5.00"))

    def test_a_refused_one_leaves_the_old_one(self):
        c = with_coupon("SAVE10", PEN=2)
        self.assertEqual(refusal(c.apply_coupon, "NOPE"), "unknown_coupon")
        self.assertEqual(refusal(c.apply_coupon, "flat5"), "coupon_minimum")
        self.assertEqual(c.discount(), D("0.30"))

    def test_tax_and_shipping_look_at_the_value_after_it(self):
        self.assertEqual(pricing.total(with_coupon("SAVE10", BOOK=5), "AT"), D("114.90"))
        self.assertEqual(book().place(with_coupon("FLAT5", BOOK=2), "AT", DAY).total, D("48.90"))

    def test_no_coupon(self):
        self.assertEqual(cart(BOOK=1).discount(), D("0.00"))


class Kept(unittest.TestCase):
    def test_a_cart_without_a_coupon(self):
        self.assertEqual(pricing.total(cart(BOOK=5), "AT"), D("120.00"))
        self.assertEqual(pricing.total(cart(BOOK=1), "DE"), D("28.70"))
