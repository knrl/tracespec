"""Tests of --new and --next: a whole change, driven only by what --next says, and the side roads.
Run: python -m unittest test_next   (from the tools folder)"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import current  # noqa: E402
import steps  # noqa: E402
import test_flow  # noqa: E402
import test_kit  # noqa: E402

TESTS_2 = '''\
from shop.cart import total


def test_AC1_no_discount():
    assert total([1, 2]) == 3
    assert total([100]) == 100


def test_AC3_discount():
    assert total([150]) == 120
'''
TASKS = "- [ ] T-1 Skeleton (serves D-1)\n- [ ] T-2 Discount (serves FR-1, FR-3, AC-1, AC-3, FR-2, AC-2, needs T-1)\n"


class NextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.env = test_kit.RealEnv(self.tmp.name)

    def next(self, *args):
        rc, out = self.env.run("--next", *args)
        self.assertEqual(rc, 0, out)
        return out

    def expect(self, text, *args):
        out = self.next(*args)
        self.assertIn(text, out.split("NEXT: ")[1], out)
        for name in re.findall(r"workflows/([\w-]+\.md)", out):
            self.assertTrue((test_flow.HERE.parent / "workflows" / name).is_file(), f"{name} does not exist")
        return out

    def ok(self, *args):
        rc, out = self.env.run(*args)
        self.assertEqual(rc, 0, out)
        return out

    def start(self, tasks=TASKS):
        """A project with one archived change and a second one, approved, with nothing built."""
        env = self.env
        env.archived_change()
        self.ok("--new", "add-discount", "--title", "Discount")
        d = env.root / ".tracespec/changes/add-discount"
        (d / "specs/checkout").mkdir(parents=True)
        (d / "proposal.md").write_text(test_flow.PROPOSAL.format(name="add-discount"))
        (d / "design.md").write_text(test_flow.DESIGN)
        (d / "tasks.md").write_text(tasks)
        (d / "specs/checkout/spec.md").write_text(test_flow.DELTA_2.replace("135", "120"))
        return d

    def test_a_whole_change(self):
        env = self.env
        env.archived_change()
        out = self.expect("start a change")
        self.assertIn("no active change", out)
        out = self.ok("--new", "add-discount", "--tier", "standard", "--title", "Discount")
        self.assertIn("baseline recorded: 2 tests", out)
        self.assertEqual(env.feat("add-discount")["title"], "Discount")
        self.expect("clarify the request")
        d = env.root / ".tracespec/changes/add-discount"
        (d / "specs/checkout").mkdir(parents=True)
        (d / "proposal.md").write_text(test_flow.PROPOSAL.format(name="add-discount").replace("confirmed", "open"))
        (d / "design.md").write_text(test_flow.DESIGN)
        (d / "tasks.md").write_text(TASKS)
        (d / "specs/checkout/spec.md").write_text(test_flow.DELTA_2.replace("135", "120"))
        self.assertIn("SPEC007 [developer]", self.expect("fix what the check found"))
        (d / "proposal.md").write_text(test_flow.PROPOSAL.format(name="add-discount"))
        self.expect("ask the developer for the approval")
        self.assertEqual(env.approve()[0], 0)

        self.expect("T-1, before any test")
        self.ok("--task-start", "T-1")
        self.ok("--task-done", "T-1")
        out = self.expect("new tests for AC-3; change the tests of AC-1 to the new behaviour; delete the tests of AC-2")
        self.assertIn("tasks 1/2", out)
        env.write("tests/test_cart.py", TESTS_2.replace("== 100", "== 90"))
        self.expect("check the tests before any code is written")
        self.ok("--gate", "3")
        self.assertIn("--task-start T-2", self.expect("T-2: Discount"))
        self.ok("--task-start", "T-2")
        out = self.expect("T-2 (started already)")
        self.assertIn("coding attempt 1 of 3", out)
        self.assertNotIn("--task-start", out)
        env.write("tests/test_cart.py", TESTS_2)
        env.write("shop/cart.py", "def total(items):\n    result = sum(items)\n    return result * 0.8 if result > 100 else result\n")
        self.ok("--task-done", "T-2")

        self.expect("check the whole build")
        self.ok("--gate", "4")
        self.expect("would the tests notice wrong code?")
        self.ok("--strength")
        self.expect("the independent review")
        log = d / "review_log.md"
        head = log.read_text() + "\n## Independent review\n\n| ID | Finding | Outcome | Why |\n|---|---|---|---|\n"
        log.write_text(head + "| IR-1 | Slow | | |\n| IR-2 | Odd name | not a problem | style |\n")
        self.assertNotIn("IR-2", self.expect("settle IR-1"))
        log.write_text(head + "| IR-1 | Slow | fixed | T-3 |\n")
        self.expect("the developer overview docs/features/add-discount.md")
        env.write_overview("add-discount")
        self.expect("close the change")
        self.ok("--archive", "--ir-open", "0")
        self.expect("start a change")
        self.assertIsNone(current.noted(env.root, "add-discount:gate4"))

    def test_a_change_of_code_or_documents_asks_for_the_checks_again(self):
        env = self.env
        env.built_change()
        self.expect("check the whole build")
        self.ok("--gate", "4")
        self.expect("would the tests notice")
        env.replace("shop/cart.py", "The sum", "Sum")
        self.expect("check the whole build")
        self.ok("--gate", "4")
        tasks = env.tasks_file("add-cart")
        tasks.write_text(tasks.read_text() + "- [x] T-3 More (serves AC-1)\n")
        self.expect("the approved documents were edited")
        self.ok("--amend", "--note", "one more task")
        self.expect("check the whole build")

    def test_the_small_tier(self):
        env = self.env
        env.write("tests/test_cart.py", "from shop.cart import total\n\n\ndef test_old():\n    assert total([1]) == 1\n")
        self.ok("--new", "small-one", "--tier", "small")
        self.assertIn("one file: small_proposal.md", self.expect("clarify the request"))
        proposal = env.root / ".tracespec/changes/small-one/proposal.md"
        proposal.write_text(test_flow.SMALL)
        self.expect("ask the developer for the approval")
        self.assertEqual(env.approve()[0], 0)
        self.expect("T-1, before any test")
        self.ok("--task-start", "T-1")
        self.ok("--task-done", "T-1")
        acs = sorted(set(re.findall(r"AC-\d+", test_flow.SMALL)))
        self.expect("new tests for " + ", ".join(acs))
        env.write("tests/test_cart.py", env.read("tests/test_cart.py") + "".join(
            f"\n\ndef test_{a.replace('-', '')}_x():\n    assert total([1, 2]) == 3\n" for a in acs))
        self.ok("--gate", "3")
        self.expect("T-2")
        self.ok("--task-start", "T-2")
        env.replace("shop/cart.py", "The sum", "Sum")
        self.ok("--task-done", "T-2")
        self.expect("check the whole build")
        self.ok("--gate", "4")
        self.expect("would the tests notice")

    def test_strength_can_be_off(self):
        env = self.env
        env.built_change()
        env.reload()
        env.state["layout"]["strength"] = False
        env.save()
        self.ok("--gate", "4")
        self.expect("the independent review")

    def test_a_rule_changed_after_the_approval(self):
        d = self.start()
        self.assertEqual(self.env.approve()[0], 0)
        spec = d / "specs/checkout/spec.md"
        spec.write_text(spec.read_text().replace("is 120", "is 121"))
        out = self.expect("fix what the check found")
        self.assertIn("SPEC010 [developer]", out)
        self.assertIn("workflows/update.md", out)

    def test_three_attempts_and_then_the_developer(self):
        d = self.start()
        self.assertEqual(self.env.approve()[0], 0)
        self.ok("--task-start", "T-1")
        self.ok("--task-done", "T-1")
        self.env.write("tests/test_cart.py", TESTS_2.replace("== 100", "== 90"))
        self.ok("--gate", "3")
        log = "| Task and attempt | Evidence |\n|---|---|\n| T-1, attempt 1 | x |\n| T-2, attempt 1 | x |\n| T-2, attempt 2 | x |\n"
        (d / "build_loop.md").write_text(log)
        self.assertIn("coding attempt 3 of 3", self.expect("T-2"))
        (d / "build_loop.md").write_text(log + "| T-2, attempt 3 | x |\n")
        self.expect("T-2 is not done after 3 coding attempts")

    def test_tasks_that_wait_for_each_other(self):
        self.start(TASKS + "- [ ] T-3 More (serves AC-1, needs T-9)\n")
        self.assertEqual(self.env.approve()[0], 0)
        tasks = self.env.tasks_file("add-discount")
        tasks.write_text(tasks.read_text().replace("- [ ] T-1", "- [x] T-1").replace("- [ ] T-2", "- [x] T-2"))
        self.env.write("tests/test_cart.py", TESTS_2)
        self.expect("T-3 wait for tasks that do not exist")

    def test_no_baseline_yet(self):
        self.start()
        (self.env.root / ".tracespec/changes/add-discount/baseline.json").unlink()
        self.assertEqual(self.env.approve()[0], 0)
        self.expect("record the tests that exist before the change")
        self.ok("--baseline")
        self.expect("T-1, before any test")

    def test_drift_is_shown_until_the_change_writes_code_itself(self):
        self.env.archived_change()
        self.assertNotIn("DRIFT", self.next())
        self.env.replace("shop/cart.py", "The sum", "Sum")
        self.assertIn("DRIFT: checkout (1)", self.next())

    def test_other_changes_and_unknown_names(self):
        self.start()
        self.assertIn("still unfinished: add-discount", self.ok("--new", "second"))
        self.assertIn("also unfinished: add-discount", self.next())
        self.assertIn("ask the developer for the approval", self.next("--change", "add-discount"))
        self.assertIn("there is no change 'nope'", self.next("--change", "nope"))

    def test_new_refuses_a_bad_name(self):
        self.env.archived_change()
        for args in (["--new"], ["--new", "Bad Name"], ["--new", "../x"], ["--new", "archive"], ["--new", "ok", "--tier", "huge"]):
            self.assertEqual(self.env.run(*args)[0], 2, args)
        rc, out = self.env.run("--new", "add-cart")
        self.assertEqual(rc, 2)
        self.assertIn("(archived)", out)

    def test_no_test_command_leads_to_the_set_up(self):
        self.env.state["layout"]["testCmd"] = []
        self.env.save()
        self.expect("the layout in .tracespec.json is not complete")

    def test_no_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            import contextlib
            import io

            import check
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(check.main([tmp, "--next"]), 2)
            self.assertIn("NEXT: set the project up", out.getvalue())


class ReviewLogTests(unittest.TestCase):
    def test_open_and_settled_findings(self):
        text = ("# Review log\n## Review notes\n| ID | Note |\n|---|---|\n| IR-9 | not here |\n## Independent review\n"
                "| ID | Finding | Outcome (fixed / not a problem / spec gap) | Why |\n|---|---|---|---|\n"
                "| IR-1 | a | **Fixed** | T-4 |\n| IR-2 | b | spec gap | asked |\n| IR-3 | c | | |\n| IR-<<n>> | d | fixed | |\n"
                "| IR-4 | e |\n| IR-5 | f | follow-up | later |\n## Skipped checks\n| IR-8 | x |\n")
        self.assertEqual(steps.open_reviews(text), (["IR-2", "IR-3", "IR-4"], 5))
        self.assertEqual(steps.open_reviews(None), ([], 0))


if __name__ == "__main__":
    unittest.main()
