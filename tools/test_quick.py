"""Tests of --quick: what counts as a refactor or a bug fix, and everything it refuses.
Run: python -m unittest test_quick   (from the tools folder)"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow  # noqa: E402
import test_kit  # noqa: E402

# the committed code has a bug that no committed test sees: a cart of exactly 100 gets the discount
BUG = test_kit.CART.replace("result > 100", "result >= 100")
TESTS = test_kit.STRONG.replace("    assert total([100]) == 100\n", "")
FIX_TEST = "\n\ndef test_AC1_exactly_100():\n    assert total([100]) == 100\n"


class QuickTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.env = test_kit.RealEnv(self.tmp.name, tests=TESTS, code=BUG)
        self.env.archived_change()
        self.env.git_init()

    def quick(self):
        return self.env.run("--quick", "--note", "a small edit")

    def refused(self, text):
        before = self.env.files()
        rc, out = self.quick()
        self.assertEqual(rc, 1, out)
        self.assertIn("NOT QUICK", out)
        self.assertIn(text, out)
        self.assertEqual(self.env.files(), before)       # a refusal records nothing
        return out

    def fix(self):
        self.env.replace("shop/cart.py", "result >= 100", "result > 100")

    def add_test(self, text=FIX_TEST):
        self.env.write("tests/test_cart.py", self.env.read("tests/test_cart.py") + text)

    def ledger(self):
        lines = (self.env.root / ".tracespec/specs/checkout/history.jsonl").read_text().splitlines()
        return [json.loads(x) for x in lines]

    def test_a_refactor(self):
        self.env.replace("shop/cart.py", "    return result * 0.9 if result >= 100 else result\n", "    return _discounted(result)\n")
        self.env.write("shop/cart.py", self.env.read("shop/cart.py") +
                       "\n\ndef _discounted(result):\n    return result * 0.9 if result >= 100 else result\n")
        self.assertEqual(self.env.run("--audit", "--no-run")[0], 1)
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("QUICK OK (refactor): 2 tests pass", out)
        self.assertEqual(self.env.run("--audit")[0], 0)
        self.assertEqual(self.ledger()[-1]["note"], "quick, refactor: a small edit")
        self.assertIn("FR-1", self.env.run("--trace", "shop/cart.py::_discounted")[1])      # the new helper is linked like the code it came from

    def test_a_refactor_that_the_tests_cannot_vouch_for(self):
        self.fix()                                                    # it changes the behaviour at exactly 100, and no test looks there
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("CAREFUL: the tests noticed only", out)
        self.assertIn("notices when `result > 100` becomes `result >= 100`", out)
        self.env.reload()
        self.env.state["layout"]["strength"] = False
        self.env.save()
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("CAREFUL", out)

    def test_a_refactor_with_strong_tests(self):
        self.fix()
        self.add_test()
        self.assertEqual(self.quick()[0], 0)
        test_flow.commit(self.env.root, "fixed")
        self.env.replace("shop/cart.py", "The sum", "Sum")
        rc, out = self.quick()
        self.assertIn("QUICK OK (refactor)", out)
        self.assertNotIn("CAREFUL", out)

    def test_a_second_edit_before_the_commit(self):
        self.env.replace("shop/cart.py", "The sum", "Sum")
        self.assertEqual(self.quick()[0], 0)
        self.fix()
        self.add_test()
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("QUICK OK (bug fix)", out)
        self.assertEqual(self.env.run("--audit")[0], 0)
        rc, out = self.quick()                                        # again, with nothing new
        self.assertEqual(rc, 0, out)
        self.add_test("\n\ndef test_AC2_more():\n    assert total([300]) == 270\n")
        self.env.replace("tests/test_cart.py", "total([100]) == 100", "100 == total([100])")      # a test that is not committed is not a promise yet
        self.assertEqual(self.quick()[0], 0)
        self.env.replace("tests/test_cart.py", "== 180", "== 180.0")                              # this one is
        self.refused("tests/test_cart.py::test_AC2_gift_card is the test of AC-2")

    def test_an_edit_that_was_undone(self):
        before = self.env.read("shop/cart.py")
        self.env.replace("shop/cart.py", "The sum", "Sum")
        self.assertEqual(self.quick()[0], 0)
        self.env.write("shop/cart.py", before)
        self.assertEqual(self.env.run("--audit", "--no-run")[0], 1)
        self.assertIn("QUICK OK (undone)", self.quick()[1])
        self.assertEqual(self.env.run("--audit")[0], 0)

    def test_an_archive_or_reconfirm_that_is_not_committed(self):
        self.env.replace("shop/cart.py", "The sum", "Sum")
        self.assertEqual(self.env.run("--reconfirm", "checkout", "--note", "the wording")[0], 0)
        self.env.write("shop/other.py", "x = 1\n")
        self.refused("checkout: an archive or a reconfirm is not committed yet")
        test_flow.commit(self.env.root, "reconfirmed")
        self.env.write("shop/other.py", "x = 2\n")
        self.assertEqual(self.quick()[0], 0)

    def test_a_bug_fix_with_a_test_that_failed(self):
        self.fix()
        self.add_test()
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("QUICK OK (bug fix)", out)
        self.assertIn("fails on the committed code and passes now: test_cart::test_AC1_exactly_100", out)
        self.assertNotIn("CAREFUL", out)
        self.assertEqual(self.env.run("--audit")[0], 0)
        self.assertIn("test_AC1_exactly_100", self.env.run("--trace", "AC-1")[1])

    def test_a_bug_fix_that_changes_something_else_too(self):
        self.env.replace("tests/test_cart.py", "    assert total([0]) == 0\n", "")
        self.env.replace("tests/test_cart.py", "total([-1])", "total([-9])")
        test_flow.commit(self.env.root, "weaker tests")
        self.assertEqual(self.env.run("--reconfirm", "checkout", "--note", "weaker tests")[0], 0)
        test_flow.commit(self.env.root, "reconfirmed")
        self.fix()
        self.env.replace("shop/cart.py", "i < 0", "i <= 0")
        self.add_test()
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("cannot prove that nothing but the bug changed", out)
        self.assertIn("notices when `i <= 0` becomes `i < 0`", out)

    def test_a_test_that_never_failed_proves_nothing(self):
        self.fix()
        self.add_test("\n\ndef test_AC1_small():\n    assert total([3]) == 3\n")
        self.refused("no new test fails on the committed code")

    def test_a_test_that_needs_a_new_interface(self):
        self.env.write("shop/cart.py", self.env.read("shop/cart.py") + "\n\ndef count(items):\n    return len(items)\n")
        self.env.write("tests/test_count.py", "from shop.cart import count\n\n\ndef test_AC1_count():\n    assert count([1]) == 1\n")
        self.refused("the new tests cannot even load on the committed code")

    def test_the_new_test_names_a_criterion(self):
        self.fix()
        self.add_test(FIX_TEST.replace("AC1_", ""))
        self.assertIn("serves AC-1, AC-2", self.refused("names no criterion"))

    def test_the_criterion_exists(self):
        self.fix()
        self.add_test(FIX_TEST.replace("AC1_", "AC77_"))
        self.refused("names AC-77, which no living spec defines")

    def test_the_tests_of_a_criterion_are_the_promise(self):
        self.fix()
        self.env.replace("tests/test_cart.py", "== 180", "== 180.0")
        self.refused("tests/test_cart.py::test_AC2_gift_card is the test of AC-2")

    def test_a_failing_suite(self):
        self.env.replace("shop/cart.py", "* 0.9", "* 0.8")
        self.refused("test(s) fail")

    def test_drift_from_before_the_edit(self):
        self.env.replace("shop/cart.py", "The sum", "Sum")
        test_flow.commit(self.env.root, "outside the process")
        self.env.write("shop/other.py", "x = 1\n")
        self.refused("shop/cart.py::total had already changed before this edit")

    def test_an_edited_spec(self):
        p = self.env.spec_path()
        p.write_text(p.read_text().replace("sum of items", "product of items"))
        self.env.write("shop/other.py", "x = 1\n")
        self.refused("spec.md")

    def test_nothing_changed(self):
        self.refused("nothing differs from the last commit")

    def test_while_a_change_is_being_built(self):
        self.env.run("--new", "add-more")
        self.env.reload()
        self.env.state["changes"]["add-more"]["phase"] = "apply"
        self.env.save()
        self.fix()
        self.refused("add-more is being built in this folder")

    def test_only_new_tests(self):
        self.add_test("\n\ndef test_AC2_large():\n    assert total([1000]) == 900\n")
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("QUICK OK (new tests): 3 tests pass", out)
        self.assertEqual(self.env.run("--audit")[0], 0)

    def test_code_that_no_rule_covers(self):
        self.env.write("shop/util.py", "def twice(n):\n    return n + n + 1\n")
        test_flow.commit(self.env.root, "util")
        self.env.replace("shop/util.py", " + 1", "")
        self.env.write("tests/test_util.py", "from shop.util import twice\n\n\ndef test_twice():\n    assert twice(2) == 4\n")
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("QUICK OK (bug fix)", out)
        self.assertIn("nothing to record: no rule is linked to these files", out)

    def test_new_code_is_named(self):
        self.env.write("shop/util.py", "def twice(n):\n    return 2 * n\n")
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("new code that no rule covers: shop/util.py::twice", out)

    def test_a_moved_function_is_followed(self):
        code = self.env.read("shop/cart.py")
        self.env.write("shop/totals.py", code)
        self.env.write("shop/cart.py", "from shop.totals import total\n")
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("followed: shop/cart.py::total -> shop/totals.py::total", out)
        self.assertNotIn("new code", out)
        self.assertEqual(self.env.run("--audit")[0], 0)
        self.env.replace("shop/totals.py", "result >= 100", "result > 100")      # and edited in its new place, still not committed
        rc, out = self.quick()
        self.assertEqual(rc, 0, out)
        self.assertIn("notices when `result > 100` becomes `result >= 100`", out)
        self.assertNotIn("new code", out)
        self.assertEqual(self.env.run("--audit")[0], 0)

    def test_it_needs_a_commit_and_a_note(self):
        self.assertEqual(self.env.run("--quick")[0], 2)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            env = test_kit.RealEnv(tmp)
            rc, out = env.run("--quick", "--note", "x")
            self.assertEqual(rc, 1)
            self.assertIn("there is no git commit here", out)
            subprocess.run(["git", "init", "-q", tmp], capture_output=True, check=True)
            self.assertIn("there is no git commit here", env.run("--quick", "--note", "x")[1])


if __name__ == "__main__":
    unittest.main()
