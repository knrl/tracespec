"""Tests of --new, --next and the single commands of a change: the side roads. test_go.py drives whole changes with --go.
Run: python -m unittest test_next   (from the tools folder)"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import current  # noqa: E402
import records  # noqa: E402
import strength  # noqa: E402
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

    def test_AC37_a_whole_change(self):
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
        (d / "proposal.md").write_text(test_flow.PROPOSAL.format(name="add-discount").replace("ASM-1", "OPEN-1").replace("confirmed", "open"))
        (d / "design.md").write_text(test_flow.DESIGN)
        (d / "tasks.md").write_text(TASKS)
        (d / "specs/checkout/spec.md").write_text(test_flow.DELTA_2.replace("135", "120"))
        self.assertIn("SPEC007 [developer]", self.expect("fix what the check found"))
        (d / "proposal.md").write_text(test_flow.PROPOSAL.format(name="add-discount"))
        self.expect("ask the developer for the approval")
        self.assertEqual(env.approve()[0], 0)

        self.assertIn("--task-start T-1", self.expect("T-1: Skeleton"))
        self.ok("--task-start", "T-1")
        self.expect("T-1: Skeleton (serves D-1): attempt 1 of 3")
        self.ok("--task-done", "T-1")
        out = self.expect("new tests for AC-3; change the tests of AC-1 to the new behaviour; delete the tests of AC-2")
        self.assertIn("tasks 1/2", out)
        env.write("tests/test_cart.py", TESTS_2.replace("== 100", "== 90"))
        self.expect("check the tests before any code is written")
        self.ok("--gate", "3")
        self.assertIn("--task-start T-2", self.expect("T-2: Discount"))
        self.ok("--task-start", "T-2")
        out = self.expect("attempt 1 of 3")
        self.assertIn("send the tracespec-coder that built the task before", out)
        self.assertIn("AC-1 fail, AC-3 fail", out)
        self.assertNotIn("--task-start", out)
        env.write("tests/test_cart.py", TESTS_2)
        env.write("shop/cart.py", "def total(items):\n    result = sum(items)\n    return result * 0.8 if result > 100 else result\n")
        self.ok("--task-done", "T-2")

        self.expect("check the whole build")
        self.ok("--gate", "4")
        self.expect("would the tests notice wrong code?")
        self.ok("--strength")
        self.expect("settle ST-1: no test notices when this code breaks")
        self.ok("--settle", "ST-1", "--as", "not-a-problem", "--note", "nobody pays 100.5")
        self.assertNotIn("start the developer overview", self.expect("the independent review"))
        self.assertFalse(env.overview_path("add-discount").exists())
        self.ok("--overview")                                    # by hand it still makes the skeleton
        self.assertIn("## Key components", env.overview_path("add-discount").read_text())
        self.expect("the independent review")
        self.ok("--review", "Slow", "Odd name")
        self.ok("--settle", "IR-2", "--as", "not-a-problem", "--note", "style")
        self.assertNotIn("IR-2", self.expect("settle IR-1"))
        self.ok("--settle", "IR-1", "--as", "not-a-problem", "--note", "10 items at most")
        self.expect("write the developer overview docs/features/add-discount.md")
        env.write_overview("add-discount")
        self.expect("close the change")
        self.ok("--archive")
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
        self.assertIn("one document", self.expect("clarify the request"))
        proposal = env.root / ".tracespec/changes/small-one/proposal.md"
        proposal.write_text(test_flow.SMALL)
        self.expect("ask the developer for the approval")
        self.assertEqual(env.approve()[0], 0)
        self.expect("T-1:")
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
        self.ok("--task-start", "T-2")
        for n in (1, 2, 3):
            self.env.replace("shop/cart.py", "def total(items):", f"# try {n}\ndef total(items):")
            self.assertIn("--task-done T-2", self.expect("T-2: Discount"))
            rc, out = self.env.run("--task-done", "T-2")
            self.assertEqual(rc, 1)
            self.assertIn("FAIL test_cart::test_AC3_discount", out)
            if n < 3:
                self.assertIn('--task-start T-2 --note "', self.expect(f"T-2: attempt {n} of 3 did not finish it: no passing test for AC-1, AC-3"))
                rc, out = self.env.run("--task-start", "T-2")                       # the same thing again is not an attempt
                self.assertEqual(rc, 2)
                self.ok("--task-start", "T-2", "--note", f"idea {n}")
                self.ok("--task-start", "T-2")                                      # an open attempt is not counted twice
        self.expect("T-2 is not done after 3 coding attempts")
        rc, out = self.env.run("--task-start", "T-2", "--note", "again")
        self.assertEqual(rc, 1)
        self.assertIn("only the developer can allow another one", out)
        self.ok("--task-start", "T-2", "--note", "round first", "--by", "Kim")
        self.assertIn("This attempt: round first (allowed by Kim)", self.expect("attempt 4 of 4"))
        self.assertEqual((d / "build_loop.md").read_text().count("| T-2, attempt"), 4)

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
        self.expect("T-1: Skeleton")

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

    def test_new_without_a_test_command_writes_nothing(self):
        self.env.archived_change()
        self.env.state["layout"]["testCmd"] = []
        self.env.save()
        before = (self.env.root / ".tracespec.json").read_bytes()
        rc, out = self.env.run("--new", "add-x", "--tier", "small", "--go")
        self.assertEqual(rc, 2, out)
        self.assertIn("the layout in .tracespec.json is not complete", out)
        self.assertIn("workflows/discover.md", out)
        self.assertEqual((self.env.root / ".tracespec.json").read_bytes(), before)
        self.assertFalse((self.env.root / ".tracespec" / "changes" / "add-x").exists())
        self.env.state["layout"]["testCmd"] = "pytest -q"                  # a text, not a list: --new names the mistake, as --next does
        self.env.save()
        self.assertIn("layout.testCmd has the wrong type", self.env.run("--new", "add-x", "--tier", "small")[1])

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
    """The logs are tables that people and older versions wrote too."""

    def test_open_and_settled_findings(self):
        text = ("# Review log\n## Review notes\n| ID | Note |\n|---|---|\n| IR-9 | not here |\n## Independent review\n"
                "| ID | Finding | Outcome (fixed / not a problem / spec gap) | Why |\n|---|---|---|---|\n"
                "| IR-1 | a | **Fixed** | T-4 |\n| IR-2 | b | spec gap | asked |\n| IR-3 | c | | |\n| IR-<<n>> | d | fixed | |\n"
                "| IR-4 | e |\n| IR-5 | f | follow-up | later |\n## Skipped checks\n| IR-8 | x |\n")
        self.assertEqual(records.open_reviews(text), (["IR-2", "IR-3", "IR-4"], 5))
        self.assertEqual(records.open_reviews(None), ([], 0))

    def test_a_finding_about_a_shift_is_not_taken_for_a_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "review_log.md"
            log.write_text("# Review log\n")
            self.assertEqual(records.add_findings(log, "ST", ["`n << 2` becomes `n >> 2`", "`a << b` is new"]), ["ST-1", "ST-2"])
            self.assertEqual(records.open_reviews(log.read_text())[0], ["ST-1", "ST-2"])

    def test_rows_go_into_the_right_table_of_any_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "review_log.md"
            log.write_text("# Review log\n\n## Approvals\n\n| Document | Version |\n|---|---|\n| Proposal | 1 |\n\n## Review notes\n")    # an old one
            self.assertEqual(records.add_findings(log, "IR", ["a | b", "c"]), ["IR-1", "IR-2"])
            self.assertEqual(records.add_findings(log, "ST", ["d"]), ["ST-1"])
            records.add(log, records.APPROVALS, ["Build", "1"])
            self.assertEqual(records.settle(log, ["IR-1", "IR-9"], "fixed", "T-2"), ["IR-9"])
            self.assertEqual(records.open_reviews(log.read_text())[0], ["IR-1", "IR-2", "ST-1"])    # nothing was written
            self.assertEqual(records.settle(log, ["IR-1"], "fixed", "T-2"), [])
            found = records.findings(log.read_text())
            self.assertEqual((found[0]["text"], found[0]["outcome"], found[0]["open"]), ("a | b", "fixed", False))
            text = log.read_text()
            self.assertLess(text.index("| Build | 1 |"), text.index("## Review notes"))

    def test_breaks_that_were_found_again_noticed_or_not_tried(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "review_log.md"
            say = lambda line, a: f"shop/a.py:{line}: no test of AC-1 notices when `{a}` becomes `2` in `x = {a}`"  # noqa: E731
            self.assertEqual(records.record_breaks(log, [say(3, "1"), say(9, "1"), say(4, "5"), say(5, "7")], set(), strength.key), ["ST-1", "ST-2", "ST-3", "ST-4"])
            records.settle(log, ["ST-1"], "not a problem", "nobody sees it")
            again = records.record_breaks(log, [say(13, "1"), say(19, "1")], {strength.key(say(1, "7"))}, strength.key)     # the lines moved
            self.assertEqual(again, ["ST-2", "ST-4"])                          # ST-3 is noticed now, ST-4 was not tried
            self.assertEqual([f["outcome"] for f in records.findings(log.read_text())], ["not a problem", "", "fixed", ""])
            b = {"path": "shop/a.py", "line": 3, "before": "a > 1", "after": "a >= 1", "source": "if a > 1:"}
            self.assertEqual(strength.key(strength.describe(b, [])), strength.key(strength.describe(dict(b, line=9), ["AC-1", "AC-2"])))

    def test_attempts_in_a_log_kept_by_hand(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "build_loop.md"
            log.write_text("# Log\n\n| Task and attempt | Starting evidence | Hypothesis and criteria | Result and remaining failures | Next action |\n"
                           "|---|---|---|---|---|\n| T-1 / 1 | 3 fail | x | all pass | done |\n| T-2 / 1 | 2 fail | y | AC-3 | again |\n")
            self.assertEqual(len(records.attempts(log, "T-2")), 1)
            self.assertFalse(records.is_open(records.attempts(log, "T-2")[0]))
            self.assertEqual(records.start_attempt(log, "T-2", "AC-3 fail", "z", "2026-12-23"), 2)
            records.end_attempt(log, "T-1", "nothing is open for T-1")
            self.assertNotIn("nothing is open", log.read_text())
            records.end_attempt(log, "T-2", "done")
            self.assertEqual([a[3] for a in records.attempts(log, "T-2")], ["AC-3", "done"])


if __name__ == "__main__":
    unittest.main()
