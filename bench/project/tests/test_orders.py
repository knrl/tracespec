import unittest
from decimal import Decimal

from shop import report
from shop.errors import ShopError
from tests.helpers import DAY, book, cart, catalog


class OrderTests(unittest.TestCase):
    def test_place_reserves_stock(self):
        b = book()
        order = b.place(cart(BOOK=2), "DE", DAY)
        self.assertEqual((order.id, order.customer, order.status, order.total), (1, "ada", "open", Decimal("52.50")))
        self.assertEqual(b.stock.level("BOOK"), 98)

    def test_refusals(self):
        with self.assertRaises(ShopError):
            book().place(cart(), "DE", DAY)
        with self.assertRaises(ShopError):
            book(BOOK=1).place(cart(BOOK=2), "DE", DAY)
        with self.assertRaises(ShopError):
            book().get(1)

    def test_cancel_releases_stock_once(self):
        b = book()
        order = b.place(cart(BOOK=2), "DE", DAY)
        b.cancel(order.id)
        self.assertEqual((order.status, b.stock.level("BOOK")), ("cancelled", 100))
        with self.assertRaises(ShopError):
            b.cancel(order.id)

    def test_reports(self):
        b = book()
        b.place(cart(BOOK=2), "DE", DAY)
        b.cancel(b.place(cart(PEN=1), "DE", DAY).id)
        self.assertEqual(report.turnover(b.orders), Decimal("52.50"))
        self.assertEqual(report.lines_csv(b.orders, catalog()),
                         "order,customer,product,quantity,price\n1,ada,Book,2,20.00\n2,ada,Pen,1,1.50\n")
