"""Tests of what keeps a change quick: a run that still counts, only some of the tests, no flood of findings, one coder.
Run: python -m unittest test_speed   (from the tools folder)"""
import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402
import common  # noqa: E402
import current  # noqa: E402
import ledger  # noqa: E402
import results  # noqa: E402
import test_flow  # noqa: E402
import test_go  # noqa: E402
import test_kit  # noqa: E402

COUNTER = ".tracespec/cache/runs"
COUNTING = "os.makedirs('.tracespec/cache', exist_ok=True)\nopen('.tracespec/cache/runs', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
# a stand-in for pytest: `-k "AC1 or AC_1"` selects, a file that cannot be loaded is a collection error
PYTEST = test_kit.RUNNER.replace("rows = []\n", COUNTING + "words = sys.argv[sys.argv.index('-k') + 1].split(' or ') if '-k' in sys.argv else ['']\nrows, lost = [], []\n") \
    .replace("rows.append((module, \"load\", repr(e)))", "lost.append(module)") \
    .replace("if name.startswith(\"test_\") and callable(fn):", "if name.startswith('test_') and callable(fn) and any(w in name for w in words):") \
    .replace("    for c, n, err in rows:\n", "    for m in lost:\n        f.write('<testcase classname=\"\" name=\"tests.%s\"><error message=\"collection failure\"/></testcase>' % m)\n"
             "    if lost and '--continue-on-collection-errors' not in sys.argv:\n        rows = []\n    for c, n, err in rows:\n")


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.env = test_kit.RealEnv(self.tmp.name)
        self.env.write("runtests.py", test_kit.RUNNER.replace("rows = []\n", COUNTING + "rows = []\n"))
        self.env.write(COUNTER, "")

    def runs(self):
        """How often the test command ran since the last call."""
        n = len(self.env.read(COUNTER).splitlines())
        self.env.write(COUNTER, "")
        return n

    def pytest(self, *more):
        self.env.write("pytest", PYTEST)
        self.env.reload()
        self.env.state["layout"]["testCmd"] = [sys.executable, "pytest", *more]
        self.env.save()

    def results(self, *ids):
        """What an agent sees."""
        p = subprocess.run([sys.executable, str(HERE / "results.py"), str(self.env.root), *ids], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr


class LastRunTests(Case):
    def built(self):
        self.env.built_change()
        self.runs()

    def test_the_complete_run_of_an_agent_counts_for_the_gate(self):
        self.built()
        self.assertEqual(self.results()[0], 0)
        self.assertEqual(self.runs(), 1)
        rc, out = self.env.run("--gate", "4")
        self.assertEqual((rc, self.runs()), (0, 0), out)
        self.assertRegex(out, r"no file has changed since the test run of \d\d:\d\d")
        rc, out = self.env.run("--gate", "4", "--run")           # asked for: a new run
        self.assertEqual((rc, self.runs()), (0, 1), out)

    def test_any_changed_file_or_command_asks_for_a_new_run(self):
        self.built()
        self.env.write("shop/prices.json", "{}")
        self.env.reload()
        self.env.state["layout"]["protected"] = [".tracespec/**", "db/**"]
        self.env.save()
        edits = {"a protected file": lambda: self.env.write("db/schema.sql", "x"), "code": lambda: self.env.write("shop/cart.py", test_kit.CART + "\n"), "data": lambda: self.env.write("shop/prices.json", "[1]"),
                 "a new file": lambda: self.env.write("shop/more.txt", ""), "a lost file": lambda: (self.env.root / "shop/more.txt").unlink(),
                 "the command": lambda: (self.env.reload(), self.env.state["layout"].update(testEnv={"A": "1"}), self.env.save())}
        for what, edit in edits.items():
            with self.subTest(what):
                self.env.run("--gate", "4")
                self.runs()
                self.env.run("--gate", "4")
                self.assertEqual(self.runs(), 0)
                edit()
                self.env.run("--gate", "4")
                self.assertEqual(self.runs(), 1)

    def reused(self):
        """Whether gate 4 takes the last run, after a run that an agent made and then an edit of the code."""
        self.results()
        self.env.replace("shop/cart.py", "result * 0.9", "result * 0.8")
        self.runs()
        rc, out = self.env.run("--gate", "4")
        self.assertEqual(rc, 1, out)
        return self.runs() == 0

    def test_a_repository_around_the_project_that_ignores_it(self):
        inner = self.env.root / "home" / "project"
        inner.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.env.root / "home")], capture_output=True, check=True)
        self.env.write("home/.gitignore", "*\n")
        self.env = test_kit.RealEnv(str(inner))
        self.env.write("runtests.py", test_kit.RUNNER.replace("rows = []\n", COUNTING + "rows = []\n"))
        self.env.built_change()
        self.env.write(COUNTER, "")
        self.assertFalse(self.reused())

    def test_the_overviews_in_the_top_folder(self):
        self.built()
        self.env.reload()
        self.env.state["layout"]["overviewDir"] = "."
        self.env.save()
        self.assertFalse(self.reused())

    def test_a_nested_repository_and_an_ignored_file(self):
        self.env.git_init()
        self.built()
        self.env.write(".gitignore", self.env.read(".gitignore") + "local.cfg\n")
        self.env.write("vendor/lib.txt", "1")
        subprocess.run(["git", "init", "-q", str(self.env.root / "vendor")], capture_output=True, check=True)
        for rel in ("vendor/lib.txt", "local.cfg"):
            with self.subTest(rel):
                self.env.run("--gate", "4")
                self.runs()
                self.env.run("--gate", "4")
                self.assertEqual(self.runs(), 0)
                self.env.write(rel, "another text")
                self.env.run("--gate", "4")
                self.assertEqual(self.runs(), 1)

    def test_what_the_run_itself_writes_does_not_count(self):
        self.env.git_init()
        self.env.write(".gitignore", self.env.read(".gitignore") + "*.log\n")
        self.env.write("runtests.py", self.env.read("runtests.py") + "open('tests.log', 'a').write('ran')\n")
        self.built()
        self.results()
        self.runs()
        out = self.env.run("--gate", "4")[1]
        self.assertEqual(self.runs(), 0, out)
        self.env.write("tests.log", "edited by hand")            # what the run wrote counts from then on
        self.env.run("--gate", "4")
        self.assertEqual(self.runs(), 1)

    def test_other_files_that_change_during_a_run(self):
        """Without git, or when git does not ignore them, nobody knows whether the run did it."""
        during = {"deleted": "os.path.exists('data.ini') and os.remove('data.ini')\n", "edited": "open('data.ini', 'a').write('x')\n"}
        for git in (False, True):
            if git:
                self.env.git_init()
            for what, line in during.items():
                with self.subTest(what, git=git):
                    self.env.write("data.ini", "1")
                    self.env.write("runtests.py", test_kit.RUNNER.replace("rows = []\n", COUNTING + line + "rows = []\n"))
                    self.assertIsNone(self.last_after_a_run())

    def last_after_a_run(self):
        self.results()
        return results.last_run(self.env.root, common.layout_of(self.env.root)[0])

    def test_a_data_file_in_a_folder_that_a_repository_around_it_ignores(self):
        inner = self.env.root / "home" / "project"
        inner.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.env.root / "home")], capture_output=True, check=True)
        self.env.write("home/.gitignore", "*\n")
        self.env = test_kit.RealEnv(str(inner))
        self.env.write("data.ini", "1")
        self.assertIsNotNone(self.last_after_a_run())
        self.env.write("runtests.py", test_kit.RUNNER.replace("rows = []\n", "open('data.ini', 'a').write('x')\nrows = []\n"))
        self.assertIsNone(self.last_after_a_run())

    def test_another_setting_of_the_runner(self):
        self.built()
        with mock.patch.dict("os.environ", {"PYTEST_ADDOPTS": "-k cart"}):
            self.results()
        self.runs()
        self.env.run("--gate", "4")
        self.assertEqual(self.runs(), 1)

    def test_the_archive_always_runs_the_tests(self):
        self.built()
        self.env.write_overview("add-cart")
        self.results()
        self.runs()
        rc, out = self.env.run("--archive", "--ir-open", "0")
        self.assertEqual((rc, self.runs()), (0, 1), out)

    def test_a_failing_or_an_old_run_is_not_the_last_word(self):
        self.built()
        self.env.write("tests/test_cart.py", test_kit.STRONG.replace("== 180", "== 181"))
        for _ in range(2):                                      # it may have failed for a reason outside the project
            rc, out = self.env.run("--gate", "4")
            self.assertEqual((rc, self.runs()), (1, 1), out)
        self.env.write("tests/test_cart.py", test_kit.STRONG)
        self.results()
        self.runs()
        later = time.time() + results.KEEP + 60
        with mock.patch.object(results.time, "time", lambda: later):
            self.env.run("--gate", "4")
        self.assertEqual(self.runs(), 1)

    def test_an_audit_always_runs_the_tests(self):
        self.built()
        self.results()
        self.runs()
        self.env.run("--audit")
        self.assertEqual(self.runs(), 1)

    def test_a_part_of_the_tests_is_never_taken_for_all(self):
        self.pytest()
        self.built()
        self.assertEqual(self.results("AC-1")[0], 0)
        self.runs()
        rc, out = self.env.run("--gate", "4")
        self.assertEqual((rc, self.runs()), (0, 1), out)

    def test_a_task_is_judged_by_the_coders_own_run(self):
        d = self.env.add_change("add-cart", test_flow.DELTA_1, "- [ ] T-1 Total (serves D-1, FR-1, FR-2, AC-1, AC-2)\n")
        self.env.write("shop/cart.py", "def total(items):\n    return 0\n")
        self.assertEqual(self.env.approve()[0], 0)
        self.env.run("--baseline")
        self.assertEqual(self.env.run("--task-start", "T-1")[0], 0)
        self.env.write("shop/cart.py", test_kit.CART)
        self.results()
        self.runs()
        rc, out = self.env.run("--task-done", "T-1")
        self.assertEqual((rc, self.runs()), (0, 0), out)
        self.assertIn("shop/cart.py::total", (d / "tasks.md").read_text())
        rc, out = self.env.run("--gate", "4")                    # ticking the task is no change of the code
        self.assertEqual((rc, self.runs()), (0, 0), out)


class SomeTestsTests(Case):
    def test_only_the_tests_of_the_criterion_run(self):
        self.pytest()
        rc, out = self.results("AC-1")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.env.read(COUNTER).splitlines(), ["-k AC1"])
        self.assertIn("1 passed, 0 failed, 0 error, 0 skipped (the other tests were not run)", out)

    def test_an_id_without_a_test_is_looked_for_in_all_of_them(self):
        self.pytest()
        rc, out = self.results("AC-1", "AC-9")
        self.assertEqual((rc, self.runs()), (1, 2), out)
        self.assertIn("NO TEST for AC-9", out)
        self.assertIn("(2 tests in all)", out)

    def test_an_unknown_command_runs_everything(self):
        rc, out = self.results("AC-1")
        self.assertEqual((rc, self.runs()), (0, 1), out)
        self.assertIn("(2 tests in all)", out)

    def only(self, cmd, *ids):
        return results.only(self.env.root, dict(common.layout_of(self.env.root)[0], testCmd=cmd.split()), list(ids))

    def test_the_arguments_for_each_runner(self):
        self.env.write("tests/more.txt", "// for AC-12\nfunc TestAC12_b(t) {}\nvoid AC_12_c() {}\n")
        self.assertEqual(self.only("uv run pytest -q", "AC-1", "AC-2"), ["-k", "AC1 or AC2"])
        self.assertEqual(self.only("python -m pytest -k slow", "AC-1"), [])            # it selects already
        self.assertEqual(self.only("npx vitest run", "AC-12"), ["-t", "AC[-_]?0*12"])
        self.assertEqual(self.only("npx jest", "AC-12", "AC-13"), [])
        self.assertEqual(self.only("gotestsum ./...", "AC-12"), ["-run", "AC-12|AC12|AC_12"])
        self.assertEqual(self.only("dotnet test", "AC-1"), ["--filter", "FullyQualifiedName~AC1"])
        self.assertEqual(self.only("mvn -q test", "AC-1")[0], "-Dtest=*#*AC1*")
        self.assertEqual(self.only("make test", "AC-1"), [])
        self.assertEqual(self.only("pytest", "total"), [])                             # not an ID
        self.assertEqual(self.only("pytest", "AC-99"), [])                             # no file spells it: its name may be put together

    def test_every_spelling_is_asked_for(self):
        self.env.write("tests/test_more.py", "NAMES = ['AC-1 one item']\n\n\ndef test_AC001_padded():\n    pass\n")
        self.assertEqual(self.only("pytest", "AC-1"), ["-k", "AC-1 or AC001 or AC1"])

    def test_a_name_that_is_put_together_is_known_from_the_last_run(self):
        self.env.write("tests/test_more.py", "for n in (1, 7):\n    globals()[f'test_x_AC-{n}'] = lambda: None\n")
        self.assertEqual(self.only("pytest", "AC-1"), ["-k", "AC1"])
        self.results()
        self.assertEqual(self.only("pytest", "AC-1"), ["-k", "AC-1 or AC1"])
        self.assertEqual(self.only("pytest", "AC-7"), ["-k", "AC-7"])
        self.assertEqual(self.only("dotnet test", "AC-1"), [])

    def test_a_title_or_a_subtest_cannot_be_selected_by_function(self):
        self.env.write("tests/cart_test.go", 'func TestCart(t) {\n\tt.Run("AC1 keeps 100", keeps)\n}\n')
        self.assertEqual(self.only("gotestsum ./...", "AC-1"), [])
        self.assertEqual(self.only("dotnet test", "AC-1"), [])
        self.assertEqual(self.only("dotnet test", "AC-2"), ["--filter", "FullyQualifiedName~AC2"])


class ShortSuiteTests(Case):
    """A suite below 20 seconds runs once and completely; the output stays short."""

    def setUp(self):
        super().setUp()
        self.pytest()

    def complete(self, took):
        """A complete run, noted as if it had taken so many seconds; None: without its time."""
        self.results()
        note = json.loads(current.noted(self.env.root, "lastrun"))
        note.pop("took", None)
        current.note(self.env.root, "lastrun", json.dumps(note if took is None else dict(note, took=took)))

    def started(self, *ids):
        """The arguments of each run that `results.py` starts for these criteria, and what it prints."""
        self.env.write(COUNTER, "")
        rc, out = self.results(*ids)
        self.assertEqual(rc, 0, out)
        return self.env.read(COUNTER).splitlines(), out

    def last_run(self):
        return results.last_run(self.env.root, common.layout_of(self.env.root)[0])

    def test_AC49_a_short_suite_runs_once_and_completely(self):
        self.complete(took=19.9)
        self.env.write("tests/test_cart.py", test_kit.STRONG + "\n\ndef test_later():\n    pass\n")
        self.assertIsNone(self.last_run())
        self.assertEqual(self.started("AC-1")[0], [""])
        last = self.last_run()
        self.assertIsNotNone(last)
        self.assertEqual(len(last[0]), 3)

    def test_AC50_from_20_seconds_on_a_part_runs_and_the_last_line_says_so(self):
        self.complete(took=20)
        runs, out = self.started("AC-1")
        self.assertEqual(runs, ["-k AC1"])
        last = out.strip().splitlines()[-1]
        self.assertIn("without", last)
        self.assertIn("last step", last)
        self.assertNotIn("last step", self.results()[1])
        self.complete(took=1)
        self.assertNotIn("last step", self.started("AC-1")[1])              # a complete run, although it was asked for one criterion

    def test_AC51_a_part_runs_when_the_time_of_this_command_is_not_known(self):
        self.assertEqual(self.started("AC-1")[0], ["-k AC1"])               # no note
        self.complete(took=1)
        self.assertEqual(self.started("AC-1")[0], [""])                     # the note counts as long as nothing is missing or different
        self.complete(took=None)
        self.assertEqual(self.started("AC-1")[0], ["-k AC1"])
        self.complete(took=1)
        self.pytest("-q")
        self.assertEqual(self.started("AC-1")[0], ["-q -k AC1"])

    def test_AC53_a_test_that_is_known_to_fail_is_counted_and_not_named(self):
        self.env.write("tests/test_cart.py", test_kit.STRONG + "\n\ndef test_old():\n    assert False\n")
        self.env.state["layout"]["knownFailing"] = ["test_cart::test_old"]
        self.env.save()
        out = self.results()[1]
        self.assertNotIn("test_old", out)
        self.assertIn("2 passed, 1 failed, 0 error, 0 skipped", out)

    def test_AC54_at_most_ten_other_tests_that_fail_are_named(self):
        self.complete(took=1)
        for failing in (10, 11):
            with self.subTest(failing=failing):
                more = "".join(f"\n\ndef test_other_{n:02}():\n    assert False\n" for n in range(failing))
                self.env.write("tests/test_cart.py", test_kit.STRONG + more)
                out = self.started("AC-1")[1]
                self.assertIn("PASS  [AC-1]", out)
                self.assertIn("Other tests that fail:", out)
                self.assertEqual(len(set(re.findall(r"test_other_\d\d", out))), 10)
                self.assertEqual(re.findall(r"and \d+ more", out), ["and 1 more"] if failing == 11 else [])


class BaselineTests(Case):
    def new(self):
        return self.env.run("--new", "add-cart")

    def test_nothing_is_recorded_when_a_file_stopped_the_run(self):
        self.pytest()
        self.env.write("tests/test_old.py", "import no_such_module\n")
        rc, out = self.new()
        self.assertEqual(rc, 2, out)
        self.assertIn("NOT RECORDED: 1 test file(s) could not be loaded: tests.test_old, and no other test ran", out)
        self.assertIn("Add --continue-on-collection-errors to layout.testCmd", out)
        self.assertFalse((self.env.root / ".tracespec/changes/add-cart/baseline.json").exists())

    def test_a_warning_when_the_other_files_ran(self):
        self.pytest("--continue-on-collection-errors")
        self.env.write("tests/test_old.py", "import no_such_module\n")
        rc, out = self.new()
        self.assertEqual(rc, 0, out)
        self.assertIn("baseline recorded: 3 tests, 1 failing", out)
        self.assertIn("WARNING: the list of tests may be incomplete: 1 test file(s) could not be loaded: tests.test_old", out)
        self.assertNotIn("Add --continue", out)
        self.assertIn("Repair each file that could not be loaded", out)
        self.assertNotIn("knownFailing", out)

    def test_a_project_whose_only_test_file_is_broken_can_start(self):
        self.pytest("--continue-on-collection-errors")
        self.env.write("tests/test_cart.py", "import no_such_module\n")
        rc, out = self.new()
        self.assertEqual(rc, 0, out)
        self.assertIn("WARNING: the list of tests may be incomplete", out)

    def test_a_command_that_fails_without_a_failing_test(self):
        self.env.write("runtests.py", test_kit.RUNNER + "sys.exit(3)\n")
        rc, out = self.new()
        self.assertEqual(rc, 0, out)
        self.assertIn("WARNING: the list of tests may be incomplete: the test command ended with exit code 3, but no test failed", out)

    def test_a_complete_run_says_nothing(self):
        rc, out = self.new()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("WARNING", out)

    def test_the_python_preset_does_not_stop_at_one_file(self):
        self.env.write("pyproject.toml", "")
        self.assertIn(results.CARRY_ON, check.detect(self.env.root)["testCmd"])


class OldNumbersTests(Case):
    """Tests that name the criteria of another list, from before TraceSpec."""
    OLD = "\n\n".join(f"def test_AC{n}_old():\n    pass\n" for n in range(41, 49))

    def change(self):
        self.env.write("tests/test_old.py", self.OLD)
        self.env.add_change("add-cart", test_flow.DELTA_1, test_flow.TASKS_OPEN)
        self.assertEqual(self.env.run("--baseline")[0], 0)
        self.assertEqual(self.env.approve()[0], 0)

    def test_they_are_one_line_and_stop_nothing(self):
        self.change()
        _rc, out = self.env.run("--gate", "3")
        self.assertIn("TEST009 warning [agent] 8 test(s) from before this change name criteria that no spec defines "
                      "(AC-41, AC-42, AC-43, AC-44, AC-45 ...)", out)
        self.assertNotIn("TEST002", out)

    def test_a_new_test_with_an_unknown_number_is_still_an_error(self):
        self.change()
        self.env.write("tests/test_new.py", "def test_AC77_x():\n    pass\n")
        rc, out = self.env.run("--gate", "3")
        self.assertEqual(rc, 1)
        self.assertIn("TEST002 error [agent] a test names AC-77, which the spec does not define", out)
        self.assertEqual(out.count("TEST002"), 1)

    def test_no_old_number_no_warning(self):
        self.env.add_change("add-cart", test_flow.DELTA_1, test_flow.TASKS_OPEN)
        self.env.run("--baseline")
        self.assertNotIn("TEST009", self.env.run("--gate", "3")[1])

    def test_a_new_criterion_gets_a_number_that_no_test_has(self):
        self.assertIn("AC-3", self.env.run("--next-id", "AC")[1])            # test_AC1 and test_AC2 are there
        self.env.write("tests/test_old.py", self.OLD)
        self.assertIn("AC-49", self.env.run("--next-id", "AC")[1])
        self.env.write("tests/test_names.py", "for n in (60, 61):\n    globals()[f'test_AC{n}_x'] = lambda: None\n")
        self.env.run("--baseline", "--change", "x")
        self.results()                                                       # names that a runner puts together show in a run
        self.assertIn("AC-62", self.env.run("--next-id", "AC")[1])


class FindingTests(unittest.TestCase):
    def shown(self, n):
        f = check.Findings()
        for i in range(n):
            f.add("TEST002", "error", f"number {i}")
        f.add("TEST001", "error", "another")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            check.print_findings(f, "report.json")
        return out.getvalue().splitlines()

    def test_the_same_finding_again_and_again(self):
        lines = self.shown(141)
        self.assertEqual(len(lines), check.ALIKE + 2)
        self.assertIn("TEST001 error [agent] another", lines)
        self.assertEqual(lines[-1], "TEST002 error: 136 more like these (all of them: report.json)")

    def test_a_few_are_all_shown(self):
        self.assertEqual(len(self.shown(check.ALIKE)), check.ALIKE + 1)


class OneCoderTests(test_go.GoCase):
    def test_the_second_task_goes_to_the_same_coder(self):
        self.start(tasks="- [ ] T-1 Skeleton (serves D-1)\n- [ ] T-2 Discount (serves FR-1, FR-3, AC-1, AC-3, FR-2, AC-2, needs T-1)\n")
        out = self.approve()
        self.assertIn("start the agent tracespec-coder with exactly this", out)
        self.assertNotIn("built the task before", out)
        self.env.write("shop/cart.py", test_kit.CART + "\n\ndef later():\n    pass\n")
        self.go()
        self.env.write("tests/test_cart.py", test_go.TESTS)
        out = self.go()
        self.assertIn("NEXT: T-2", out)
        self.assertIn("send the tracespec-coder that built the task before", out)
        self.assertIn("start a new one only when it is gone", out)


class EditedLinesTests(Case):
    def test_only_the_lines_of_the_change_are_broken(self):
        env = self.env
        env.write("shop/cart.py", test_kit.CART.replace("result * 0.9", "result * 1.0"))
        env.write("tests/test_cart.py", test_kit.WEAK)
        env.git_init()
        env.built_change()
        env.write("shop/cart.py", test_kit.CART)
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertIn("shop/cart.py:6: ", out)                    # the edited line
        self.assertNotIn("negative price", out)                   # a line above it, in the same function
        rc, out = env.run("--strength", "shop/cart.py::total")    # asked for by name: all of it
        self.assertIn("negative price", out)

    def test_a_row_is_settled_although_an_older_line_reads_the_same(self):
        env = self.env
        old = "def subtotal(items):\n    result = sum(items)\n    return result\n"
        env.write("shop/cart.py", old)
        env.write("tests/test_cart.py", "from shop.cart import total\n\n\ndef test_AC1_a():\n    total([1])\n\n\ndef test_AC2_b():\n    total([2])\n")
        env.git_init()
        env.built_change(code="shop/cart.py::subtotal ;; shop/cart.py::total")
        env.write("shop/cart.py", old + "\n\ndef total(items):\n    result = sum(items)\n    return result\n")
        self.assertIn("to settle: ST-1", env.run("--strength")[1])
        env.write("tests/test_cart.py", env.read("tests/test_cart.py").replace("total([1])", "assert total([1]) == 1").replace("total([2])", "assert total([2]) == 2"))
        self.assertNotIn("to settle", env.run("--strength")[1])

    def test_a_break_that_was_not_tried_stays_open(self):
        env = self.env
        env.write("shop/cart.py", "")
        env.git_init()
        env.built_change(code="shop/cart.py::subtotal ;; shop/cart.py::total")
        env.write("shop/cart.py", "def subtotal(items):\n    result = sum(items)\n    return result\n\n\ndef total(items):\n    result = sum(items)\n    return result\n")
        env.write("tests/test_cart.py", "from shop.cart import subtotal, total\n\n\ndef test_AC1_a():\n    subtotal([1])\n\n\ndef test_AC2_b():\n    total([2])\n")
        self.assertIn("to settle: ST-1, ST-2", env.run("--strength")[1])
        env.write("tests/test_cart.py", env.read("tests/test_cart.py").replace("subtotal([1])", "assert subtotal([1]) == 1"))
        out = env.run("--strength", "--limit", "1")[1]
        self.assertIn("noticed 1 of 1", out)
        self.assertIn("ST-2", out)                               # the one in total() has the same words and was not tried

    def test_all_findings_of_a_target_are_shown(self):
        self.env.write("tests/test_cart.py", test_kit.WEAK)
        self.env.built_change()
        _rc, out = self.env.run("--strength", "shop/cart.py::total")
        self.assertGreater(out.count("STRENGTH001 warning"), check.ALIKE)
        self.assertNotIn("more like these", out)

    def test_the_lines_that_git_reports(self):
        env = self.env
        env.write("shop/old.py", "a = 1\nb = 2\nc = 3\nd = 4\n")
        env.git_init()
        start = ledger.head_commit(env.root)
        env.write("shop/old.py", "a = 1\nb = 5\nb2 = 6\nc = 3\n")
        env.write("shop/new.py", "a = 1\n")
        self.assertEqual(ledger.changed_lines(env.root, start, "shop/old.py"), {2, 3, 4, 5})      # and the two around the deleted one
        self.assertEqual(ledger.changed_lines(env.root, start, "shop/cart.py"), set())
        self.assertIsNone(ledger.changed_lines(env.root, start, "shop/new.py"))          # all of it
        self.assertIsNone(ledger.changed_lines(env.root, "0" * 40, "shop/old.py"))       # git cannot tell


if __name__ == "__main__":
    unittest.main()
