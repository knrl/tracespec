import unittest

from datetime import date

from bench_hidden.fixture import book, cart, refusal


def filled():
    b = book()
    for customer, day in (("Ada", 3), ("bob", 1), ("Ada Li", 2), ("ada", 2), ("bob", 3)):
        b.place(cart(customer, PEN=1), "DE", date(2026, 3, day))
    b.cancel(2)
    return b


def ids(orders):
    return [o.id for o in orders]


class New(unittest.TestCase):
    def test_everything_newest_first(self):
        self.assertEqual(ids(filled().search()), [5, 1, 4, 3, 2])

    def test_customer(self):
        self.assertEqual(ids(filled().search(customer="ADA")), [1, 4])

    def test_status_and_several_filters(self):
        b = filled()
        self.assertEqual(ids(b.search(status="cancelled")), [2])
        self.assertEqual(ids(b.search(customer="bob", status="open")), [5])

    def test_both_days_are_included(self):
        b = filled()
        self.assertEqual(ids(b.search(first_day=date(2026, 3, 2), last_day=date(2026, 3, 3))), [5, 1, 4, 3])
        self.assertEqual(ids(b.search(first_day=date(2026, 3, 2), last_day=date(2026, 3, 2))), [4, 3])
        self.assertEqual(ids(b.search(last_day=date(2026, 3, 1))), [2])

    def test_pages(self):
        b = filled()
        self.assertEqual([ids(b.search(page=n, page_size=2)) for n in (1, 2, 3, 4)], [[5, 1], [4, 3], [2], []])
        self.assertEqual(len(b.search(page_size=100)), 5)

    def test_refusals(self):
        b = filled()
        for bad in ({"page": 0}, {"page": -1}, {"page_size": 0}, {"page_size": 101}):
            self.assertEqual(refusal(b.search, **bad), "bad_page", bad)
        self.assertEqual(refusal(b.search, first_day=date(2026, 3, 2), last_day=date(2026, 3, 1)), "bad_period")

    def test_the_book_does_not_change(self):
        b = filled()
        b.search().clear()
        self.assertEqual(ids(b.orders), [1, 2, 3, 4, 5])


class Kept(unittest.TestCase):
    def test_the_book(self):
        self.assertEqual((ids(filled().orders), filled().get(3).customer), ([1, 2, 3, 4, 5], "Ada Li"))
