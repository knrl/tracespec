"""Tests of the benchmark in bench/: its tasks are sound, and the harness judges and reports truthfully. A script plays Claude.
Run: python -m unittest test_bench   (from the tools folder)"""
import argparse
import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent / "bench"

FAKE = '''\
import json, pathlib, shutil, sys
prompt = sys.argv[sys.argv.index("-p") + 1]
if prompt.startswith("/tracespec"):
    assert pathlib.Path(".tracespec.json").is_file() and "--disable-slash-commands" not in sys.argv and "I approve" in prompt
    shutil.copytree(SOLUTION, ".", dirs_exist_ok=True)
else:
    assert not pathlib.Path(".tracespec.json").exists() and "--disable-slash-commands" in sys.argv and "tracespec" not in prompt.lower()
    pathlib.Path("shop/money.py").write_text("broken(")
print(json.dumps({"subtype": "success", "is_error": False, "result": "done", "total_cost_usd": 0.5, "num_turns": 3,
                  "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "pip install x"}}] if "--add-dir" in sys.argv else [],
                  "modelUsage": {"a": {"inputTokens": 10, "outputTokens": 20, "cacheReadInputTokens": 5, "costUSD": 0.4,
                                       "contextWindow": 200000, "maxOutputTokens": 64000},
                                 "b": {"inputTokens": 1, "outputTokens": 2, "cacheCreationInputTokens": 7}}}))
'''


@unittest.skipUnless((BENCH / "run.py").is_file(), "only in the repository: the benchmark is not installed")
class BenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("bench_run", BENCH / "run.py")
        cls.run_py = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.run_py)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def printed(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = self.run_py.main(list(argv))
        return rc, out.getvalue()

    def test_every_task_is_sound(self):
        rc, out = self.printed("--check")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("ok  "), 10)

    def test_an_unsound_task_is_found(self):
        bench = self.dir / "bench"
        shutil.copytree(BENCH, bench, ignore=shutil.ignore_patterns("results", "__pycache__"))
        hidden = bench / "tasks/stock-leak/hidden.py"
        hidden.write_text(hidden.read_text().replace("[100, 100, 0]", "[98, 95, 0]"))
        old = self.run_py.HERE
        self.addCleanup(setattr, self.run_py, "HERE", old)
        self.run_py.HERE = bench
        rc, out = self.printed("--check", "--tasks", "stock-leak")
        self.assertEqual(rc, 1)
        self.assertIn("New.test_the_other_products_are_free_again passes on the untouched project", out)
        self.assertIn("New.test_the_other_products_are_free_again fails on the reference solution", out)

    def session(self, arm, fake):
        (self.dir / "fake.py").write_text(fake.replace("SOLUTION", repr(str(BENCH / "tasks/coupons/solution"))))
        args = argparse.Namespace(max_usd=1.0, max_minutes=1, model=None)
        return self.run_py.session([sys.executable, str(self.dir / "fake.py")], "coupons", arm, 1, args, self.dir)

    def test_a_session_is_judged_by_what_it_left(self):
        good, bad = self.session("tracespec", FAKE), self.session("plain", FAKE)
        self.assertEqual((good["solved"], good["new"], good["problem"], good["usd"]), (True, good["newOf"], "", 0.5), good)
        self.assertEqual(good["tokens"], {"input": 11, "output": 22, "cacheRead": 5, "cacheWrite": 7})
        self.assertEqual((bad["solved"], bad["new"], bad["kept"], bad["problem"]), (False, 0, 0, ""), bad)
        self.assertIn("SAVE10", (self.dir / "coupons-tracespec-1.patch").read_text())
        text = self.run_py.report(self.run_py.load(self.dir))
        self.assertIn("| tracespec | 1 | 1 | 100% | 100% | 0.50 |", text)
        self.assertIn("| plain | 1 | 0 | 0% | 0% | 0.50 |", text)
        self.assertIn("too few to tell a real difference from chance", text)
        self.assertIn("- coupons, tracespec, run 1: 1, such as `Bash: pip install x`", text)
        self.assertNotIn("- coupons, plain, run 1: 1, such as", text)

    def test_a_session_that_fails_is_named(self):
        r = self.session("plain", "print('no json')\nraise SystemExit(3)\n")
        self.assertEqual((r["solved"], r["usd"], r["problem"]), (False, None, "exit 3"))
        r = self.session("plain", "import json\nprint(json.dumps({'subtype': 'error_max_budget_usd', 'is_error': True}))\n")
        self.assertEqual(r["problem"], "error_max_budget_usd")
        self.assertIn("Sessions that did not end normally", self.run_py.report([r]))

    def test_nothing_starts_without_yes(self):
        called = []
        self.addCleanup(setattr, self.run_py, "session", self.run_py.session)
        self.run_py.session = lambda *a: called.append(a)
        rc, out = self.printed("--claude", "claude", "--tasks", "coupons", "--runs", "3", "--max-usd", "2")
        self.assertIn("6 sessions", out)
        self.assertIn("at most 12 USD in all", out)
        self.assertEqual(called, [])
        with self.assertRaises(SystemExit):
            self.printed("--tasks", "nope")

    def test_the_tasks_do_not_give_their_tests_away(self):
        for arm in self.run_py.ARMS:
            self.run_py.prepare(self.dir / arm, arm)
            names = {p.name for p in (self.dir / arm).rglob("*")}
            self.assertFalse(names & {"hidden.py", "fixture.py", "solution", "task.md"})
        layout = json.loads((self.dir / "tracespec/.tracespec.json").read_text())["layout"]
        self.assertIn("pytest", layout["testCmd"])


if __name__ == "__main__":
    unittest.main()
