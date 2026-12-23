"""Tests of the checks for sentences that can be read in two ways (SPEC016, SPEC017).
Run: python -m unittest test_clarity   (from the tools folder)"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clarity  # noqa: E402
import test_flow  # noqa: E402


class ClarityTests(unittest.TestCase):
    def codes(self, rule, criterion):
        with tempfile.TemporaryDirectory() as tmp:
            env = test_flow.Env(tmp)
            delta = test_flow.DELTA_1.replace("Total is the sum of items", rule).replace("total([1,2]) is 3", criterion)
            env.add_change("add-cart", delta, test_flow.TASKS_OPEN)
            rc, out = env.run("--gate", "2")
            self.assertEqual(rc, 0, out)                        # warnings: the developer decides
            return {line.split()[0] for line in out.splitlines() if line.startswith("SPEC01")}

    def test_vague_words(self):
        self.assertEqual(self.codes("The total appears quickly", "total([1,2]) is 3"), {"SPEC016"})
        self.assertEqual(self.codes("Total is the sum of items", "a bad price is handled properly, etc."), {"SPEC016"})
        self.assertEqual(self.codes("The button says `Pay fast` or \"as needed\"", "total([1,2]) is 3"), set())

    def test_fast_only_flagged_in_english_sentences(self):
        self.assertEqual(self.codes("Die Antwort kommt fast immer sofort", "total([1,2]) is 3"), set())
        self.assertEqual(self.codes("The page loads fast", "total([1,2]) is 3"), {"SPEC016"})

    def test_a_limit_needs_a_criterion_at_exactly_that_value(self):
        self.assertEqual(self.codes("Orders over 100 get 10% off", "total([150]) is 135"), {"SPEC017"})
        self.assertEqual(self.codes("Orders over 100 get 10% off", "total([100.00]) is 100 and total([100.01]) is 90.01"), set())
        self.assertEqual(self.codes("Orders over 5,000 get 10% off", "total([5000]) is 5000"), set())

    def test_what_counts_as_a_limit(self):
        for text, found in (("10 or more units", ["10"]), ("10 units or more", ["10"]), ("at least 3 letters and at most 20", ["3", "20"]),
                            ("total >= 100.00", ["100.00"]), ("18 years or older", ["18"]), ("from 10 units on", ["10"]), ("less than two", []),
                            ("10% off above 100", ["100"]), ("the tax is 19%", []), ("see FR-1 and AC-12", []), ("not more than 5", ["5"])):
            self.assertEqual(clarity.limits(text), found, text)

    def test_numbers(self):
        self.assertEqual(clarity.numbers("AC-7: total([1,200]) is 1,200.50, not 3"), {1200.0, 1200.5, 3.0})


if __name__ == "__main__":
    unittest.main()
