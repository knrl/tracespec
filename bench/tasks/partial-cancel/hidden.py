import unittest

from bench_hidden.fixture import DAY, D, book, cart, refusal


def placed(**lines):
    b = book()
    return b, b.place(cart(**lines), "AT", DAY)


class New(unittest.TestCase):
    def test_some_units(self):
        b, order = placed(BOOK=3, PEN=1)
        self.assertIs(b.cancel_units(order.id, "BOOK", 2), order)
        self.assertEqual((order.lines, order.status, order.total), ({"BOOK": 1, "PEN": 1}, "open", D("32.70")))
        self.assertEqual((b.stock.level("BOOK"), b.stock.level("PEN")), (99, 99))

    def test_a_whole_line(self):
        b, order = placed(BOOK=1, PEN=2)
        b.cancel_units(order.id, "PEN", 2)
        self.assertEqual((order.lines, order.total), ({"BOOK": 1}, D("30.90")))

    def test_shipping_can_come_back(self):
        b, order = placed(BOOK=5)
        self.assertEqual(order.total, D("120.00"))
        b.cancel_units(order.id, "BOOK", 1)
        self.assertEqual(order.total, D("102.90"))

    def test_the_last_unit(self):
        b, order = placed(BOOK=2)
        b.cancel_units(order.id, "BOOK", 1)
        before = order.total
        b.cancel_units(order.id, "BOOK", 1)
        self.assertEqual((order.status, order.total, b.stock.level("BOOK")), ("cancelled", before, 100))
        self.assertEqual(refusal(b.cancel, order.id), "not_open")

    def test_refusals_change_nothing(self):
        b, order = placed(BOOK=2, PEN=1)
        for args, code in (((1, "BOOK", 3), "bad_quantity"), ((1, "BOOK", 0), "bad_quantity"), ((1, "BOOK", -1), "bad_quantity"),
                           ((1, "LAMP", 1), "not_in_order"), ((2, "BOOK", 1), "unknown_order")):
            self.assertEqual(refusal(b.cancel_units, *args), code, args)
        self.assertEqual((order.lines, b.stock.level("BOOK"), order.status), ({"BOOK": 2, "PEN": 1}, 98, "open"))
        b.cancel(1)
        self.assertEqual(refusal(b.cancel_units, 1, "BOOK", 1), "not_open")
        self.assertEqual(b.stock.level("BOOK"), 100)

    def test_a_later_cancel_releases_only_what_is_left(self):
        b, order = placed(BOOK=3)
        b.cancel_units(1, "BOOK", 1)
        b.cancel(1)
        self.assertEqual(b.stock.level("BOOK"), 100)


class Kept(unittest.TestCase):
    def test_cancel(self):
        b, order = placed(BOOK=2)
        b.cancel(1)
        self.assertEqual((order.status, order.total, b.stock.level("BOOK")), ("cancelled", D("54.90"), 100))
