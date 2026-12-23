"""Tests of --go: whole changes driven by nothing but what it prints, and the commands that record findings, skips and checks.
Run: python -m unittest test_go   (from the tools folder)"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import current  # noqa: E402
import records  # noqa: E402
import test_flow  # noqa: E402
import test_kit  # noqa: E402
import test_next  # noqa: E402

HALF = "def total(items):\n    return sum(items) * 0.8\n"
RIGHT = "def total(items):\n    result = sum(items)\n    return result * 0.8 if result > 100 else result\n"
TESTS = test_next.TESTS_2.replace("    assert total([100]) == 100\n", "    assert total([100]) == 100\n    assert total([101]) < 90\n")
NO_LIMIT = test_next.TESTS_2.replace("    assert total([100]) == 100\n", "    assert total([200]) == 160\n")


class GoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.env = test_kit.RealEnv(self.tmp.name)
        self.commands = 0

    def go(self, *args, rc=0):
        """What the coordinator does: one command, and it goes as far as it can."""
        self.commands += 1
        got, out = self.env.run(*args, "--go")
        self.assertEqual(got, rc, out)
        return out

    def ran(self, out):
        return re.findall(r"^> (\S+)", out, re.M)

    def start(self, **kw):
        """A second change on a project with one archived change, up to the approval."""
        self.env.archived_change()
        self.go("--new", "add-discount", "--title", "Discount")
        d = self.env.root / ".tracespec/changes/add-discount"
        (d / "specs/checkout").mkdir(parents=True)
        (d / "proposal.md").write_text(test_flow.PROPOSAL.format(name="add-discount"))
        (d / "design.md").write_text(test_flow.DESIGN)
        (d / "tasks.md").write_text(kw.get("tasks", "- [ ] T-1 Discount (serves D-1, FR-1, FR-3, AC-1, AC-3, FR-2, AC-2)\n"))
        (d / "specs/checkout/spec.md").write_text(test_flow.DELTA_2.replace("135", "120"))
        return d

    def approve(self):
        return self.go("--approve", "change", "--by", "Kim", "--words", "yes, go")

    def built(self):
        """The same change with its tests and code in place, just before the review."""
        d = self.start()
        self.approve()
        self.env.write("tests/test_cart.py", TESTS)
        self.go()
        self.env.write("shop/cart.py", RIGHT)
        return d, self.go()


class GoTests(GoCase):
    def test_a_number_that_only_stood_in_a_test_file_before_the_change_is_not_a_test(self):
        self.env.write("tests/test_samples.py", "SAMPLE = 'def test_AC3_x(): pass'\n\n\ndef test_other():\n    assert SAMPLE\n")
        self.start()
        self.assertIn("write new tests for AC-3", self.approve())
        self.env.write("tests/test_cart.py", TESTS)
        self.assertNotIn("write new tests for", self.go())

    def test_AC37_a_whole_change_in_seven_commands(self):
        env = self.env
        env.git_init()
        self.start()
        out = self.go()
        for text in ('ask the one question: "Approve the proposal v1.0?"', "+ FR-3 Orders over 100 get 10% off", "+ AC-3 total([150]) is 120",
                     "was: Total is the sum of items", "- FR-2 Gift cards are accepted (goes away: Gift cards are dropped)", "ASM-1 Integers only",
                     "Files: shop/cart.py (changed)", "FR-3 has the limit 100"):
            self.assertIn(text, out)
        out = self.approve()
        self.assertIn("start the agent tracespec-test-writer", out)
        self.assertIn("write new tests for AC-3; change the tests of AC-1 to the new behaviour; delete the tests of AC-2", out)
        self.assertIn(f"Project: {env.root.resolve().as_posix()}", out)

        env.write("tests/test_cart.py", TESTS)
        out = self.go()
        self.assertEqual(self.ran(out), ["--gate", "--task-start"])
        self.assertIn("Criteria before this attempt: AC-1 fail, AC-3 fail", out)
        self.assertIn(".tracespec/specs/checkout/spec.md", out)
        self.assertEqual(self.ran(self.go()), [])                          # the coder was not started: the same step, and no new attempt

        env.write("shop/cart.py", RIGHT)
        out = self.go()
        self.assertEqual(self.ran(out), ["--task-done", "--gate", "--strength"])
        self.assertIn("start the agent tracespec-reviewer", out)
        self.assertIn("while it works, write docs/features/add-discount.md", out)

        self.assertEqual(env.run("--review", "none")[0], 0)                # the reviewer itself
        env.write_overview("add-discount")
        out = self.go()
        self.assertEqual(self.ran(out), ["--archive"])
        for text in ("REPORT", "added FR-3, AC-3; changed FR-1, AC-1; withdrawn FR-2, AC-2", "2 of 2 criteria pass", "coding attempts: T-1 1",
                     "findings: none", "files: shop/cart.py, tests/test_cart.py", '"TraceSpec: add-discount (FR-1, FR-2, FR-3)"'):
            self.assertIn(text, out)
        self.assertRegex(out, r"noticed (\d+) of \1 deliberate breaks")
        self.assertEqual(self.commands, 7)

    def test_a_failed_attempt_needs_an_idea_and_leaves_a_record(self):
        env, d = self.env, self.start()
        self.approve()
        env.write("tests/test_cart.py", TESTS)
        self.go()
        env.write("shop/cart.py", HALF)
        out = self.go()
        self.assertIn("NOT DONE: no passing test for AC-1", out)
        self.assertIn("NEXT: T-1: attempt 1 of 3 did not finish it", out)
        self.assertIn("This attempt: only above 100", self.go("--task-start", "T-1", "--note", "only above 100"))
        env.write("shop/cart.py", RIGHT)
        self.assertIn("T-1 done", self.go())
        rows = [r[1:4] for r in records.attempts(d / "build_loop.md", "T-1")]
        self.assertEqual(rows, [["AC-1 fail, AC-3 fail", "", "no passing test for AC-1"], ["AC-1 fail, AC-3 pass", "only above 100", "done"]])

    def test_a_corrected_test_is_judged_without_a_new_attempt(self):
        env = self.env
        self.start()
        self.approve()
        env.write("tests/test_cart.py", TESTS.replace("== 120", "== 121"))
        self.go()
        env.write("shop/cart.py", RIGHT)
        self.assertIn("did not finish it", self.go())
        env.write("tests/test_cart.py", TESTS)
        self.assertIn("T-1 done", self.go())

    def test_a_task_that_breaks_another_test_is_not_done(self):
        env = self.env
        env.write("tests/test_old.py", "from shop.cart import total\n\n\ndef test_old():\n    assert total([1, 1]) == 2\n")
        self.start()
        self.approve()
        env.write("tests/test_cart.py", TESTS)
        self.go()
        env.write("shop/cart.py", RIGHT.replace("    return", "    if len(items) == 2 and result == 2:\n        return 0\n    return"))
        out = self.go()
        self.assertIn("NOT DONE: 1 other test(s) fail", out)
        self.assertIn("FAIL test_old::test_old", out)

    def test_tests_that_do_not_count_stop_it(self):
        self.start()
        self.approve()
        self.env.write("tests/test_cart.py", TESTS + "\n\ndef test_more():\n    pass\n")
        out = self.go(rc=1)
        self.assertIn("TEST005 error", out)
        self.assertIn("STOPPED: check the tests before any code is written", out)
        self.assertIn("goes back to tracespec-test-writer", out)

    def test_a_break_that_no_test_notices_has_to_be_settled(self):
        env, d = self.env, self.start()
        self.approve()
        env.write("tests/test_cart.py", NO_LIMIT)
        self.go()
        env.write("shop/cart.py", RIGHT)
        out = self.go()
        self.assertRegex(out, r"NEXT: settle ST-1(, ST-\d+)*: no test notices when this code breaks")
        self.assertIn("`100` becomes `101`", out)
        env.write_overview("add-discount")
        self.assertIn("NOT ARCHIVED: 2 review finding(s) still open: ST-1, ST-2", env.run("--archive")[1])      # nobody gets around it
        env.write("tests/test_cart.py", TESTS)
        self.assertIn("NEXT: the independent review", self.go())
        self.assertEqual({f["outcome"] for f in records.findings((d / "review_log.md").read_text())}, {"fixed"})

    def test_tests_that_passed_too_early_are_shown_to_the_reviewer(self):
        env = self.env
        self.start()
        self.approve()
        env.write("tests/test_cart.py", TESTS.replace("== 120", "> 1"))
        self.assertIn("TEST006 warning [agent] AC-3", self.go())
        env.write("shop/cart.py", RIGHT)
        out = self.go()
        self.assertIn("NEXT: settle ST-1", out)
        out = self.go("--settle", *re.findall(r"^ +(ST-\d+) shop", out, re.M), "--as", "not-a-problem", "--note", "only for this test")
        self.assertIn("Look at these first, their tests passed before the code was written: AC-3", out)

    def test_AC26_findings_and_who_may_settle_them(self):
        env = self.env
        d, out = self.built()
        env.write_overview("add-discount")
        self.assertIn("recorded: IR-1, IR-2, IR-3", env.run("--review", "slow | cart", "odd name", "no limit")[1])
        self.assertIn("NEXT: settle IR-1, IR-2, IR-3", self.go())
        for args in (["--settle", "IR-1"], ["--settle", "IR-1", "--as", "fine", "--note", "x"], ["--settle", "IR-1", "--as", "fixed"],
                     ["--settle", "IR-9", "--as", "not-a-problem", "--note", "x"], ["--settle", "IR-1", "--as", "follow-up", "--note", "later"], ["--review"]):
            self.assertEqual(env.run(*args)[0], 2, args)
        rc, out = env.run("--settle", "IR-1", "--as", "fixed", "--note", "T-2")
        self.assertEqual(rc, 1)
        self.assertIn("neither the code nor the tests changed since IR-1", out)
        env.write("shop/cart.py", '"""The cart."""\n' + RIGHT)
        self.assertEqual(env.run("--settle", "IR-1", "--as", "fixed", "--note", "T-2")[0], 0)
        self.assertIn("NEXT: settle IR-2, IR-3", self.go())
        self.go("--settle", "IR-2", "--as", "not-a-problem", "--note", "the project's style")
        out = self.go("--settle", "IR-3", "--as", "follow-up", "--by", "Kim", "--words", "next month")
        self.assertIn("Changed since your review: shop/cart.py", out)
        self.assertTrue(d.exists())
        self.assertEqual(env.run("--review", "none")[0], 0)
        out = self.go()
        self.assertIn("findings: 1 fixed, 1 not a problem, 1 follow-up", out)
        self.assertIn("left for later: IR-3 no limit (Kim: next month)", out)

    def test_only_some_checks_can_be_skipped_and_the_report_says_so(self):
        env = self.env
        d, out = self.built()
        env.write_overview("add-discount")
        for args in (["--skip", "review"], ["--skip", "tests", "--by", "Kim", "--words", "x"], ["--skip", "review", "--by", "Kim"]):
            self.assertEqual(env.run(*args)[0], 2, args)
        out = self.go("--skip", "review", "--by", "Kim", "--words", "I read it myself")
        self.assertEqual(self.ran(out), ["--archive"])
        self.assertIn("skipped: review: Kim: I read it myself", out)

    def test_AC37_the_checks_of_the_project(self):
        env = self.env
        env.write("lint.py", "import sys\nbad = 'tab' in open('shop/cart.py').read()\nprint('tab found' if bad else 'clean')\nsys.exit(bad)\n")
        env.state["checks"] = [{"name": "lint", "cmd": f'"{sys.executable}" lint.py'}, {"name": "list", "cmd": [sys.executable, "lint.py"]}]
        env.save()
        self.start()
        self.approve()
        env.write("tests/test_cart.py", TESTS)
        self.go()
        env.write("shop/cart.py", RIGHT + "# tab\n")
        out = self.go(rc=1)
        self.assertIn("FAIL lint\n  tab found", out)
        self.assertIn("STOPPED: the project's own checks", out)
        env.write("shop/cart.py", RIGHT)
        out = self.go()
        self.assertEqual(self.ran(out), ["--gate", "--checks", "--strength"])
        self.assertIn("ok   lint\nok   list", out)

    def test_no_checks_and_one_that_cannot_start(self):
        env = self.env
        self.assertIn("no checks are configured", env.run("--checks")[1])
        env.state["checks"] = [{"name": "gone", "cmd": ["no-such-program-here"]}]
        env.save()
        rc, out = env.run("--checks")
        self.assertEqual(rc, 1)
        self.assertIn("FAIL gone", out)

    def test_a_build_that_somebody_has_to_approve(self):
        env = self.env
        env.state["approveBuild"] = True
        env.save()
        d = self.start_with_build_approval()
        out = self.go()
        self.assertIn("NEXT: ask the developer to approve the build", out)
        rc, out = env.run("--archive")
        self.assertEqual(rc, 1)
        self.assertIn("nobody approved this build", out)
        out = self.go("--approve", "build", "--by", "Kim", "--words", "looks right")
        self.assertEqual(self.ran(out), ["--archive"])
        self.assertFalse(d.exists())

    def start_with_build_approval(self):
        env = self.env
        env.built_change()
        self.assertEqual(env.run("--approve", "build", "--by", "Kim", "--words", "yes")[0], 0)
        rc, out = env.run("--archive", "--ir-open", "0")
        self.assertEqual(rc, 0, out)
        env.archived_change = lambda: None                                 # it is there already
        d, _out = self.built()
        env.write_overview("add-discount")
        self.assertEqual(env.run("--review", "none")[0], 0)
        return d

    def test_a_command_that_fails_is_not_followed_by_anything(self):
        self.start()
        self.go("--approve", "change", rc=2)
        self.assertIn("ask the developer for the approval", self.env.run("--next")[1])

    def test_tests_that_cannot_run_stop_it_at_once(self):
        env = self.env
        env.state["layout"]["testCmd"] = [sys.executable, "-c", "raise SystemExit('no such runner')"]
        env.save()
        rc, out = env.run("--new", "one", "--go")
        self.assertEqual(rc, 2)
        out = self.go(rc=1)
        self.assertIn("STOPPED: record the tests that exist before the change", out)
        self.assertIn("no such runner", out)

    def test_no_active_change(self):
        self.env.archived_change()
        self.assertIn("NEXT: start a change", self.go())

    def test_from_the_command_line(self):
        self.env.archived_change()
        check = Path(__file__).resolve().parent / "check.py"
        p = subprocess.run([sys.executable, str(check), str(self.env.root), "--new", "b", "--tier", "small", "--go"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("next free IDs: FR-3, NFR-1, AC-3, NG-1", p.stdout)
        self.assertTrue(p.stdout.isascii())
        folder = re.search(r"from (\S+/templates/)", p.stdout).group(1)
        self.assertTrue((Path(folder) / "small_proposal.md").is_file())


ROW_3 = "| AC-3 | FR-3 | total([150]) is 120 | Q-1 |\n"
ROW_4 = "| AC-4 | FR-3 | total([200]) is 160 | Q-1 |\n"
OTHER_WORDS = ("specs/checkout/spec.md", "total([1,2]) is 3 with no discount", "total([1,2]) is 3, without any discount")
EARLY = "\n\ndef test_AC4_more():\n    assert total([200]) > 1\n"          # passes before the code is there


class LaterCase(GoCase):
    def ok(self, *args):
        rc, out = self.env.run(*args)
        self.assertEqual(rc, 0, out)
        return out

    def version(self, d, *edits):
        """Version 1.1 with these edits (file, old text, new text), approved again."""
        for name, old, new in (("proposal.md", "Version: 1.0", "Version: 1.1"), *edits):
            text = (d / name).read_text()
            self.assertIn(old, text)
            (d / name).write_text(text.replace(old, new))
        self.ok("--approve", "change", "--by", "Kim", "--words", "yes, that too")

    def lines(self, out):
        return [line.strip() for line in out.splitlines()]


class LaterCriteriaTests(LaterCase):
    """Criteria that come, or change, after gate 3 has passed; and what counts as a coding attempt."""

    def named(self, code, out):
        """The criteria that the findings with this code name."""
        return {ac for line in out.splitlines() if code in line for ac in re.findall(r"AC-\d+", line)}

    def one_open_attempt(self, d):
        attempts = records.attempts(d / "build_loop.md", "T-1")
        self.assertEqual(len(attempts), 1)
        self.assertTrue(records.is_open(attempts[0]))

    def started(self):
        """Change S with gate 3 passed, attempt 1 of T-1 open and no code written."""
        d = self.start()
        self.approve()
        self.env.write("tests/test_cart.py", TESTS)
        self.assertIn("attempt 1 of 3", self.go())
        return d

    def with_AC4(self):
        """Version 1.1 adds AC-4 to T-1 while its first attempt is open, with a test that passes already."""
        d = self.started()
        self.version(d, ("specs/checkout/spec.md", ROW_3, ROW_3 + ROW_4), ("tasks.md", "AC-3,", "AC-3, AC-4,"))
        self.env.write("tests/test_cart.py", TESTS + EARLY)
        return d, self.go()

    def test_AC19_a_criterion_that_came_later_is_judged_before_its_code(self):
        d, out = self.with_AC4()
        self.assertIn("> --gate 3", self.lines(out))
        self.assertEqual(self.named("TEST006", out), {"AC-4"})
        self.one_open_attempt(d)

    def test_AC20_the_reviewer_looks_at_the_later_criterion_first(self):
        self.with_AC4()
        self.env.write("shop/cart.py", RIGHT)
        out = self.go()
        self.assertIn("NEXT: the independent review", out)
        first = [line for line in self.lines(out) if line.startswith("Look at these first")]
        self.assertEqual([re.findall(r"AC-\d+", line) for line in first], [["AC-4"]])

    def first(self, out):
        """The criteria that the reviewer is asked to look at first."""
        self.assertIn("NEXT: the independent review", out)
        [line] = [line for line in self.lines(out) if line.startswith("Look at these first")]
        return set(re.findall(r"AC-\d+", line))

    def early_AC3(self):
        """Change S with gate 3 passed, where the test of AC-3 passed before the code was written."""
        d = self.start()
        self.approve()
        self.env.write("tests/test_cart.py", TESTS.replace("== 120", "> 1"))
        self.assertEqual(self.named("TEST006", self.go()), {"AC-3"})
        return d

    def test_AC19_AC20_an_early_test_is_still_known_after_the_second_gate(self):
        d = self.early_AC3()
        self.version(d, ("specs/checkout/spec.md", ROW_3, ROW_3 + ROW_4), ("tasks.md", "AC-3,", "AC-3, AC-4,"))
        self.env.write("tests/test_cart.py", TESTS.replace("== 120", "> 1") + EARLY)
        self.assertEqual(self.named("TEST006", self.go()), {"AC-4"})
        self.env.write("tests/test_cart.py", TESTS + EARLY.replace("> 1", "== 160"))         # strong ones, or --strength asks first
        self.env.write("shop/cart.py", RIGHT)
        self.assertEqual(self.first(self.go()), {"AC-3", "AC-4"})

    def test_AC19_AC20_an_early_test_of_a_criterion_that_is_gone_is_forgotten(self):
        d = self.early_AC3()
        self.version(d, ("specs/checkout/spec.md", ROW_3, ROW_4), ("tasks.md", "AC-3,", "AC-4,"))
        tests = TESTS.replace("test_AC3_discount", "test_AC4_discount").replace("total([150]) == 120", "total([200]) == 160")
        self.env.write("tests/test_cart.py", tests.replace("== 160", "> 1"))
        self.assertEqual(self.named("TEST006", self.go()), {"AC-4"})
        self.env.write("tests/test_cart.py", tests)
        self.env.write("shop/cart.py", RIGHT)
        self.assertEqual(self.first(self.go()), {"AC-4"})

    def test_AC19_a_change_that_only_removes_passes_gate_3_once(self):
        d = self.start(tasks="- [ ] T-1 No gift cards (serves D-1, FR-2, AC-2)\n")
        (d / "specs/checkout/spec.md").write_text("# Delta: checkout\n## REMOVED" + test_flow.DELTA_2.split("## REMOVED")[1])
        self.assertIn("delete the tests of AC-2", self.approve())
        self.env.write("tests/test_cart.py", test_kit.STRONG.split("\n\n\ndef test_AC2")[0] + "\n")
        out = self.go()
        self.assertEqual(self.lines(out).count("> --gate 3"), 1)
        self.assertIn("NEXT: T-1", out)
        self.assertNotIn("> --gate 3", self.lines(self.go()))
        self.env.write("shop/cart.py", "# no gift cards\n" + test_kit.CART)
        out = self.go()
        self.assertIn("T-1 done", out)
        self.assertNotIn("> --gate 3", self.lines(out))

    def test_AC23_an_attempt_of_030_goes_on(self):
        d, root = self.started(), self.env.root
        entry = self.env.feat("add-discount")
        self.assertTrue(entry.pop("judged"))
        self.env.save()
        self.assertTrue(current.noted(root, "add-discount:T-1:tree"))
        self.assertTrue(current.noted(root, "add-discount:T-1:code"))
        current.note(root, "add-discount:T-1:code", None)
        self.assertIsNone(current.noted(root, "add-discount:T-1:code"))
        out = self.go()
        self.assertNotIn("> --gate 3", self.lines(out))
        self.assertIn("attempt 1 of 3", out)
        self.one_open_attempt(d)
        self.env.write("shop/cart.py", RIGHT)
        self.assertIn("--task-done", self.ran(self.go()))

    def test_AC21_criteria_that_were_judged_are_not_judged_again(self):
        d = self.started()
        self.env.write("shop/cart.py", RIGHT.replace("if result > 100", "if 100 < result < 200"))      # does not do AC-4 yet
        self.ok("--task-done", "T-1")
        tasks = (d / "tasks.md").read_text()
        self.version(d, ("specs/checkout/spec.md", ROW_3, ROW_3 + ROW_4),
                     ("tasks.md", tasks, tasks.rstrip("\n") + "\n- [ ] T-2 No upper end (serves FR-3, AC-4, needs T-1)\n"))
        self.env.write("tests/test_cart.py", TESTS + EARLY.replace("> 1", "== 160"))
        out = self.go()
        self.assertIn("> --gate 3", self.lines(out))
        self.assertEqual((self.named("TEST006", out) | self.named("TEST007", out)) & {"AC-1", "AC-3"}, set(), out)
        self.assertIn("NEXT: T-2", out)

    def test_AC22_a_new_wording_whose_test_passes_is_reported_and_does_not_stop(self):
        d, _out = self.built()
        self.version(d, OTHER_WORDS)
        out = self.go()
        self.assertIn("> --gate 3", self.lines(out))
        self.assertEqual(self.named("TEST006", out), {"AC-1"})
        self.assertNotIn("TEST007", out)
        self.assertNotIn("STOPPED", out)
        self.assertIn("NEXT: the independent review", out)

    def test_AC24_only_code_ends_an_attempt(self):
        d = self.started()
        self.env.write("tests/test_cart.py", TESTS + "# a note\n")
        self.assertIn("attempt 1 of 3", self.go())
        self.one_open_attempt(d)
        self.env.write("shop/cart.py", RIGHT)
        self.assertIn("--task-done", self.ran(self.go()))

    def test_AC56_a_living_criterion_that_the_new_code_breaks(self):
        env = self.env
        living = ("from shop.cart import total\n\n\ndef test_AC1_sum():\n    assert total([1, 2]) == 3\n\n\n"
                  "def test_AC2_gift_card():\n    assert total([200]) == 180\n")
        env.write("tests/test_cart.py", living)
        with mock.patch.object(test_flow, "DELTA_1", test_flow.DELTA_1.replace("a gift card pays", "total([200]) is 180")):
            d = self.start(tasks="- [ ] T-1 Discount (serves D-1, FR-3, AC-3)\n")
        (d / "specs/checkout/spec.md").write_text(test_flow.DELTA_2.replace("135", "120").split("## MODIFIED")[0])
        self.approve()
        tests = living + "\n\ndef test_AC3_discount():\n    assert total([150]) == 120\n"
        env.write("tests/test_cart.py", tests)
        self.assertIn("attempt 1 of 3", self.go())
        env.write("shop/cart.py", RIGHT)
        out = self.go()
        self.assertIn("NOT DONE: 1 other test(s) fail", out)
        self.assertIn("FAIL test_cart::test_AC2_gift_card", out)

        changed = ("## MODIFIED\n### Criteria\n| ID | Covers | Given / When / Then | Source |\n|---|---|---|---|\n"
                   "| AC-2 | FR-2 | total([200]) is 160 | Q-1 |\n")
        self.version(d, ("specs/checkout/spec.md", ROW_3, ROW_3 + changed), ("tasks.md", "AC-3)", "AC-3, AC-2)"))
        env.write("tests/test_cart.py", tests.replace("== 180", "== 160"))
        out = self.go()
        self.assertEqual(self.named("TEST006", out), {"AC-2"})
        self.assertNotIn("TEST007", out)
        self.assertIn("T-1 done", out)


class NextReviewTests(LaterCase):
    """What changes after a review is reviewed again, and only that."""

    def reviewed(self, finding="the name is odd"):
        """Change S with its overview and a review: the finding IR-1, or none."""
        d, _out = self.built()
        self.env.write_overview("add-discount")
        self.ok("--review", finding)
        return d

    def edited(self):
        """A new function after the review, and IR-1 settled as fixed."""
        d = self.reviewed()
        self.env.write("shop/cart.py", RIGHT + "\n\ndef later():\n    return 1\n")
        self.ok("--settle", "IR-1", "--as", "fixed", "--note", "T-1")
        return d

    def not_a_problem(self):
        self.ok("--settle", "IR-1", "--as", "not-a-problem", "--note", "the project's style")

    def archives(self, d):
        self.assertEqual(self.ran(self.go())[-1], "--archive")
        self.assertFalse(d.exists())

    def test_AC23_a_change_of_030_is_not_judged_or_reviewed_again(self):
        self.reviewed()
        self.not_a_problem()
        entry = self.env.feat("add-discount")
        entry.pop("judged", None)
        entry.pop("reviewed", None)
        self.env.save()
        self.env.write("shop/cart.py", "# the cart\n" + RIGHT)
        out = self.go()
        self.assertNotIn("> --gate 3", self.lines(out))
        self.assertNotIn("tracespec-reviewer", out)
        self.assertNotIn("Changed since your review", out)

    def test_AC25_code_written_after_the_review_is_reviewed(self):
        d = self.edited()
        out = self.go()
        self.assertNotIn("--archive", self.ran(out))
        self.assertTrue(d.exists())
        self.assertIn("send the tracespec-reviewer that reviewed before", out)
        self.assertIn("Changed since your review: shop/cart.py", self.lines(out))
        self.assertIn("Settled as fixed: IR-1", self.lines(out))

    def reviewed_in_git(self):
        """Change S in a repository, reviewed without findings. shop/old.py had an uncommitted edit when the change began."""
        self.env.write("shop/old.py", "A = 1\n")
        self.env.git_init()
        self.env.archived_change()
        self.env.archived_change = lambda: None              # it is there already
        self.env.write("shop/old.py", "A = 2\n")
        with mock.patch.object(test_flow, "DESIGN", test_flow.DESIGN.replace("| shop/cart.py |", "| shop/** |")):
            return self.reviewed("none")

    def asks_for(self, d, path):
        out = self.go()
        self.assertNotIn("--archive", self.ran(out))
        self.assertTrue(d.exists())
        self.assertIn(f"Changed since your review: {path}", self.lines(out))

    def test_AC25_a_new_file_that_no_task_recorded(self):
        d = self.reviewed_in_git()
        self.env.write("shop/fees.py", "FEE = 1\n")
        self.asks_for(d, "shop/fees.py")

    def test_AC25_a_new_file_that_was_committed_after_the_review(self):
        d = self.reviewed_in_git()
        self.env.write("shop/fees.py", "FEE = 1\n")
        test_flow.commit(self.env.root, "fees")
        self.asks_for(d, "shop/fees.py")

    def test_AC25_a_file_that_was_edited_before_the_change_began(self):
        d = self.reviewed_in_git()
        self.env.write("shop/old.py", "A = 3\n")
        self.asks_for(d, "shop/old.py")

    def test_AC25_a_file_that_git_knows_is_deleted(self):
        d = self.reviewed_in_git()
        (self.env.root / "shop/old.py").unlink()
        self.asks_for(d, "shop/old.py")

    def test_AC25_a_file_that_git_does_not_know_is_deleted(self):
        d = self.reviewed_in_git()
        self.env.write("shop/fees.py", "FEE = 1\n")
        self.asks_for(d, "shop/fees.py")
        self.ok("--review", "none")
        (self.env.root / "shop/fees.py").unlink()
        self.asks_for(d, "shop/fees.py")

    def test_AC28_a_commit_of_what_was_reviewed_needs_no_review(self):
        d = self.reviewed_in_git()
        test_flow.commit(self.env.root, "the change")
        self.archives(d)

    def test_AC26_a_review_without_findings_closes_it(self):
        d = self.edited()
        self.assertIn("Changed since your review: shop/cart.py", self.go())
        self.ok("--review", "none")
        self.archives(d)

    def test_AC26_a_finding_that_was_fixed_asks_for_another_review(self):
        d = self.edited()
        self.go()
        self.ok("--review", "nobody calls later()")
        self.env.write("shop/cart.py", RIGHT)
        self.ok("--settle", "IR-2", "--as", "fixed", "--note", "T-1")
        out = self.go()
        self.assertTrue(d.exists())
        self.assertIn("Changed since your review: shop/cart.py", self.lines(out))

    def test_AC27_the_archive_does_not_close_without_the_next_review(self):
        d = self.edited()
        rc, out = self.env.run("--archive")
        self.assertEqual(rc, 1, out)
        self.assertIn("NOT ARCHIVED", out)
        self.assertIn("shop/cart.py", out)
        self.ok("--skip", "review", "--by", "Kim", "--words", "I read it myself")
        self.ok("--archive")
        self.assertFalse(d.exists())

    def test_AC28_nothing_changed_after_the_review(self):
        d = self.reviewed()
        self.not_a_problem()
        self.archives(d)

    def test_AC28_only_a_comment_in_a_test_changed_after_the_review(self):
        d = self.reviewed()
        self.not_a_problem()
        self.env.write("tests/test_cart.py", TESTS + "# a note\n")
        self.archives(d)

    def test_AC55_a_criterion_got_another_text_after_the_review(self):
        d = self.reviewed("none")
        self.version(d, OTHER_WORDS)
        out = self.go()
        self.assertNotIn("--archive", self.ran(out))
        self.assertTrue(d.exists())
        self.assertIn("Changed since your review: AC-1", self.lines(out))


class NewTests(LaterCase):
    """What --new prints, so that the next message can hold the whole proposal."""

    def test_AC29_the_template_is_printed_with_name_title_and_numbers(self):
        self.env.archived_change()
        out = self.go("--new", "add-x", "--tier", "small", "--title", "Add x")
        self.assertIn("# Proposal: Add x", self.lines(out))
        self.assertIn("Change: add-x", self.lines(out))
        self.assertRegex(out, r"\| FR-3 \|")
        self.assertRegex(out, r"\| AC-3 \| FR-3 \|")
        for heading in ("Request", "Questions", "Existing code facts", "Interfaces the tests call", "Affected areas", "Tasks"):
            self.assertIn(f"## {heading}", self.lines(out))
        self.assertEqual([p for p in re.findall(r"<<.*?>>", out) if "change" in p], [])
        self.assertNotRegex(out, r"(FR|AC)-<<")

    def test_AC30_what_to_ask_and_the_four_templates_of_the_standard_tier(self):
        self.env.archived_change()
        out = self.go("--new", "add-x", "--tier", "small", "--title", "Add x")
        for text in ("must never happen", "real example", "assumption", "exactly at each limit"):
            self.assertIn(text, out)
        out = self.go("--new", "add-y", "--tier", "standard", "--title", "Add y")
        for name in ("proposal.md", "delta_spec.md", "design.md", "tasks.md"):
            self.assertIn(name, out)
        self.assertNotRegex(out, r"(?m)^\s*# Proposal")

    def test_AC31_the_living_rules_of_the_files_that_are_named(self):
        self.env.archived_change()
        out = self.go("--new", "add-x", "--tier", "small", "--context", "shop/cart.py", "docs/new.md")
        for text in ("FR-1 [checkout] Total is the sum of items", "AC-1 total([1,2]) is 3", "docs/new.md: no rule is linked to it"):
            self.assertIn(text, out)

    def test_AC32_the_skill_file_is_small_and_names_the_first_command(self):
        skill = Path(__file__).resolve().parent.parent / "SKILL.md"
        self.assertLessEqual(len(skill.read_bytes()), 7400)
        text = skill.read_text(encoding="utf-8")
        self.assertIn("--new <name>", text)
        self.assertIn("--context", text)
        self.assertTrue([line for line in text.splitlines() if "--amend" in line and "never" in line and "--approve" in line])

    def test_AC33_at_most_40_lines_of_living_rules(self):
        self.env.archived_change()
        files = ["shop/cart.py"]
        lines = self.lines(self.env.run("--context", *files)[1])
        files += [f"docs/n{n:02}.md" for n in range(len(lines), 40)]                 # each one is a line: no rule is linked to it
        lines = self.lines(self.env.run("--context", *files)[1])
        self.assertEqual(len(lines), 40)
        out = self.go("--new", "add-x", "--tier", "small", "--context", *files)
        self.assertEqual([line for line in lines if line not in self.lines(out)], [])
        self.assertNotRegex(out, r"and \d+ more")
        self.assertEqual(self.lines(self.env.run("--context", *files, "docs/last.md")[1])[:40], lines)
        shown = self.lines(self.go("--new", "add-y", "--tier", "small", "--context", *files, "docs/last.md"))
        self.assertEqual([line for line in lines if line not in shown], [])
        self.assertNotIn("docs/last.md: no rule is linked to it", shown)
        self.assertIn("and 1 more", shown[shown.index(lines[-1]) + 1])

    def test_AC34_a_folder_that_is_not_set_up(self):
        check = Path(__file__).resolve().parent / "check.py"
        with tempfile.TemporaryDirectory() as tmp:
            p = subprocess.run([sys.executable, str(check), tmp, "--new", "add-x", "--tier", "small", "--go"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertEqual(list(Path(tmp).iterdir()), [])
            self.assertIn("--init", p.stdout)
            self.assertIn("confirm the layout with the developer", p.stdout)


if __name__ == "__main__":
    unittest.main()
