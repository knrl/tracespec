import unittest

from shop.orders import OrderBook
from shop.stock import Stock

from bench_hidden.fixture import DAY, cart, refusal


def shop(notify=None, **levels):
    calls = []
    stock = Stock({"PEN": 12, "BOOK": 5, "LAMP": 0, **levels}, low_at={"PEN": 10, "LAMP": 3}, notify=notify or (lambda sku, level: calls.append((sku, level))))
    return OrderBook(stock), calls


class New(unittest.TestCase):
    def test_falling_to_exactly_the_limit(self):
        b, calls = shop()
        b.place(cart(PEN=1), "DE", DAY)
        self.assertEqual(calls, [])
        b.place(cart(PEN=1), "DE", DAY)
        self.assertEqual(calls, [("PEN", 10)])

    def test_once_while_it_stays_low(self):
        b, calls = shop()
        for _ in range(3):
            b.place(cart(PEN=3), "DE", DAY)
        self.assertEqual(calls, [("PEN", 9)])

    def test_again_after_it_was_above(self):
        b, calls = shop()
        order = b.place(cart(PEN=3), "DE", DAY)
        b.cancel(order.id)
        b.place(cart(PEN=4), "DE", DAY)
        self.assertEqual(calls, [("PEN", 9), ("PEN", 8)])

    def test_other_products_and_low_from_the_start(self):
        b, calls = shop(PEN=9)
        b.place(cart(PEN=1, BOOK=5), "DE", DAY)
        self.assertEqual(calls, [])

    def test_a_refused_order(self):
        b, calls = shop()
        self.assertEqual(refusal(b.place, cart(PEN=5, LAMP=1), "DE", DAY), "out_of_stock")
        self.assertEqual(calls, [])

    def test_a_callback_that_fails(self):
        def broken(sku, level):
            raise RuntimeError("mail server down")
        b, _calls = shop(broken)
        order = b.place(cart(PEN=5, BOOK=1), "DE", DAY)
        self.assertEqual((order.id, len(b.orders), b.stock.level("PEN"), b.stock.level("BOOK")), (1, 1, 7, 4))

    def test_without_a_callback(self):
        stock = Stock({"PEN": 12}, low_at={"PEN": 10})
        stock.reserve("PEN", 5)
        self.assertEqual(stock.level("PEN"), 7)


class Kept(unittest.TestCase):
    def test_a_plain_stock(self):
        stock = Stock({"PEN": 2})
        stock.reserve("PEN", 2)
        self.assertEqual(refusal(stock.reserve, "PEN", 1), "out_of_stock")
        stock.release("PEN", 1)
        self.assertEqual(stock.level("PEN"), 1)
