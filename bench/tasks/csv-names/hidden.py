import unittest

import csv
import io

from shop import report

from bench_hidden.fixture import DAY, book, cart, catalog

HEAD = "order,customer,product,quantity,price\n"


def rows(customer="ada", **names):
    b = book()
    b.place(cart(customer, PEN=1), "DE", DAY)
    return report.lines_csv(b.orders, catalog(**names))


class New(unittest.TestCase):
    def test_a_comma(self):
        self.assertEqual(rows("Lovelace, Ada"), HEAD + '1,"Lovelace, Ada",Pen,1,1.50\n')
        self.assertEqual(rows(PEN="Pen, blue"), HEAD + '1,ada,"Pen, blue",1,1.50\n')

    def test_quotes_and_line_breaks_survive(self):
        self.assertEqual(list(csv.reader(io.StringIO(rows('Ada "the\nfirst"'))))[1][1], 'Ada "the\nfirst"')

    def test_formulas(self):
        for first in "=+-@":
            self.assertEqual(rows(first + "1+1"), HEAD + f"1,'{first}1+1,Pen,1,1.50\n")
        self.assertIn(",'=X,", rows(PEN="=X"))

    def test_a_formula_with_a_comma(self):
        self.assertEqual(rows("=SUM(1,2)"), HEAD + "1,\"'=SUM(1,2)\",Pen,1,1.50\n")


class Kept(unittest.TestCase):
    def test_plain_names(self):
        self.assertEqual(rows("Ada O'Neil-Smith"), HEAD + "1,Ada O'Neil-Smith,Pen,1,1.50\n")

    def test_no_orders(self):
        self.assertEqual(report.lines_csv([], catalog()), HEAD)
