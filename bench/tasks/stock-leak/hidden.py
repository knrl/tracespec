import unittest

from bench_hidden.fixture import DAY, book, cart, refusal


class New(unittest.TestCase):
    def test_the_other_products_are_free_again(self):
        b = book(LAMP=0)
        self.assertEqual(refusal(b.place, cart(BOOK=2, PEN=5, LAMP=1), "DE", DAY), "out_of_stock")
        self.assertEqual([b.stock.level(s) for s in ("BOOK", "PEN", "LAMP")], [100, 100, 0])

    def test_trying_again_and_again(self):
        b = book(BOOK=3, LAMP=1)
        for _ in range(5):
            self.assertEqual(refusal(b.place, cart(BOOK=2, LAMP=2), "DE", DAY), "out_of_stock")
        self.assertEqual(b.place(cart(BOOK=3, LAMP=1), "DE", DAY).id, 1)


class Kept(unittest.TestCase):
    def test_no_order_is_recorded(self):
        b = book(LAMP=0)
        self.assertEqual(refusal(b.place, cart(LAMP=1, BOOK=2), "DE", DAY), "out_of_stock")
        self.assertEqual((b.orders, b.stock.level("BOOK")), ([], 100))

    def test_a_good_order(self):
        b = book(BOOK=2)
        b.place(cart(BOOK=2, PEN=1), "DE", DAY)
        self.assertEqual((b.stock.level("BOOK"), b.stock.level("PEN")), (0, 99))
