"""Tests of bench/: its tasks are sound, the harness judges and reports truthfully, and what a session used is counted right. A script plays
Claude.
Run: python -m unittest test_bench   (from the tools folder)"""
import argparse
import contextlib
import datetime
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
print(json.dumps({"subtype": "success", "is_error": False, "result": "done", "total_cost_usd": 0.5, "num_turns": 3, "session_id": "s-1",
                  "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "pip install x"}}] if "--add-dir" in sys.argv else [],
                  "modelUsage": {"a": {"inputTokens": 10, "outputTokens": 20, "cacheReadInputTokens": 5, "costUSD": 0.4,
                                       "contextWindow": 200000, "maxOutputTokens": 64000},
                                 "b": {"inputTokens": 1, "outputTokens": 2, "cacheCreationInputTokens": 7}}}))
'''


def load(name):
    spec = importlib.util.spec_from_file_location(f"bench_{name}", BENCH / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Transcript:
    """The lines of one transcript, with times in seconds after noon."""

    def __init__(self):
        self.lines = []

    def add(self, kind, at, content, **message):
        time = datetime.datetime(2026, 1, 2, 12, tzinfo=datetime.timezone.utc) + datetime.timedelta(seconds=at)
        self.lines.append({"type": kind, "timestamp": time.isoformat().replace("+00:00", "Z"), "effort": "high", "message": {"content": content, **message}})

    def call(self, at, number, new=0, read=0, output=0, thinking=0, tools=(), hour=False):
        """One request: `new` tokens written to the cache, `read` read from it, and the tools it called: (id, name, input)."""
        usage = {"input_tokens": 10, "cache_creation_input_tokens": new, "cache_read_input_tokens": read, "output_tokens": output,
                 "cache_creation": {"ephemeral_1h_input_tokens": new if hour else 0}, "output_tokens_details": {"thinking_tokens": thinking}}
        self.add("assistant", at - 1, [{"type": "text", "text": "SECRET plan"}], id=f"m{number}", usage=dict(usage, output_tokens=1))
        self.add("assistant", at, [{"type": "tool_use", "id": i, "name": name, "input": given} for i, name, given in tools], id=f"m{number}", usage=usage)

    def result(self, at, tool, size=0):
        self.add("user", at, [{"type": "tool_result", "tool_use_id": tool, "content": [{"type": "text", "text": "SECRET " * (size // 7)}]}])

    def write(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(x) for x in self.lines) + "\n{half a line", encoding="utf-8")
        return path


@unittest.skipUnless((BENCH / "usage.py").is_file(), "only in the repository: the benchmark is not installed")
class UsageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.usage = load("usage")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def measured(self, t):
        return self.usage.measure(t.write(self.dir / "a.jsonl"))

    def test_new_and_read_tokens_and_the_time_at_work(self):
        t = Transcript()
        t.call(0, 1, new=10000, output=100, thinking=40, tools=[("t1", "Read", {"file_path": "C:\\p\\shop\\cart.py"})])
        t.result(6, "t1", size=700)
        t.call(66, 2, new=1000, read=10000, output=50, tools=[("t2", "Bash", {"command": "SECRET"}), ("t3", "Bash", {"command": "SECRET"})])
        t.result(126, "t3")
        t.result(96, "t2")
        t.call(156, 3, new=100, read=11000, output=10)
        r = self.measured(t)
        self.assertEqual([r[k] for k in ("calls", "new", "again", "read", "output", "thinking")], [3, 11130, 0, 21000, 160, 40])
        self.assertEqual((r["first"], r["largest"], r["effort"], r["agent"]), (10010, 11110, "high", "main"))
        self.assertAlmostEqual(r["cost"], 30 + 1.25 * 11100 + 0.1 * 21000 + 5 * 160)
        self.assertEqual([round(r[k], 2) for k in ("model", "tools", "paused")], [1.5, 1.1, 0])      # tools side by side count once
        self.assertEqual(r["files"], [["cart.py", 1, 700]])

    def test_a_context_that_the_cache_had_lost_is_written_again(self):
        t = Transcript()
        t.call(0, 1, new=20000, output=10, tools=[("t1", "SubagentHandback", {})])
        t.result(0, "t1")
        t.call(600, 2, new=20500, output=10)
        r = self.measured(t)
        self.assertEqual((r["new"], r["again"]), (20520 - 10, 20010))
        self.assertEqual((r["paused"], r["model"]), (10, 0))                 # it waited for the next message

    def test_an_answer_without_a_tool_ends_the_turn_too(self):
        t = Transcript()
        t.call(0, 1, new=20000, output=10)
        t.call(120, 2, new=10, read=20000, output=10)
        r = self.measured(t)
        self.assertEqual((r["again"], r["paused"]), (0, 2))

    def test_a_compacted_context_is_new_and_not_written_again(self):
        t = Transcript()
        t.call(0, 1, new=90000, output=10)
        t.call(9, 2, new=12000, read=5000, output=10)
        r = self.measured(t)
        self.assertEqual((r["new"], r["again"], r["largest"]), (102020, 0, 90010))
        t.call(20, 3, new=1000, read=13000, output=10)                      # a little smaller, and most of it from the cache
        self.assertEqual(self.measured(t)["again"], 1000)

    def test_a_cache_of_an_hour_costs_more_to_write(self):
        t = Transcript()
        t.call(0, 1, new=1000, output=1, hour=True)
        self.assertEqual(self.measured(t)["cost"], 10 + 2000 + 5)

    def test_a_file_that_is_opened_again(self):
        t = Transcript()
        for n, (path, size) in enumerate((("/p/a/spec.md", 700), ("/p/b/spec.md", 70), ("/p/a/spec.md", 1400)), 1):
            t.call(n, n, new=10, output=1, tools=[(f"t{n}", "Read", {"file_path": path})])
            t.result(n, f"t{n}", size=size)
        r = self.measured(t)
        self.assertEqual((r["loaded"], r["reopened"]), (2170, 1400))
        self.assertEqual(r["files"], [["spec.md", 2, 2100], ["spec.md", 1, 70]])

    def test_a_copy_of_the_messages_does_not_count(self):
        t = Transcript()
        t.call(0, 1, new=1000, output=10, tools=[("t1", "Read", {"file_path": "/p/a.py"})])
        t.result(1, "t1", size=70)
        once = self.measured(t)
        copies = [dict(x, type="api-request-blob", timestamp="2026-01-02T13:00:00Z") for x in t.lines]
        t.lines += [*copies, {"type": "summary"}, ["no object"], {"type": "user", "message": None}]
        self.assertEqual(self.measured(t), once)

    def test_a_session_with_its_agents_and_none_of_their_text(self):
        t = Transcript()
        t.call(0, 1, new=5000, output=100, tools=[("t1", "Bash", {"command": "echo SECRET"})])
        t.write(self.dir / "projects/shop/11-22.jsonl")
        agent = Transcript()
        agent.call(5, 1, new=15000, output=300, thinking=200, tools=[("t1", "Read", {"file_path": "/p/cart.py"})])
        agent.result(6, "t1", size=7000)
        path = agent.write(self.dir / "projects/shop/11-22/subagents/agent-a1.jsonl")
        path.with_suffix(".meta.json").write_text('{"agentType": "tracespec-coder"}')
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir)}), contextlib.redirect_stdout(out):
            self.assertEqual(self.usage.main(["11-22"]), 0)
            self.assertEqual(self.usage.main(["no-such-session"]), 2)
            self.assertEqual(self.usage.main(["../shop/11-22"]), 2)
            self.assertEqual(self.usage.session(None), [])
        text = out.getvalue()
        self.assertRegex(text, r"(?m)^main +high +1 +5-5 ")
        self.assertRegex(text, r"(?m)^tracespec-coder +high +1 +15-15 ")
        self.assertRegex(text, r"(?m)^all +2 ")
        self.assertIn("thinking: 50% of the output", text)
        self.assertIn("tracespec-coder opened 7 KB, 0 KB of it from files that it had opened before: cart.py 1x 7 KB", text)
        self.assertNotIn("SECRET", text)


@unittest.skipUnless((BENCH / "run.py").is_file(), "only in the repository: the benchmark is not installed")
class BenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_py = load("run")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        config = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir)})         # never look into the real ~/.claude
        config.start()
        self.addCleanup(config.stop)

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

    def test_the_report_says_what_each_agent_used(self):
        for name, tokens in (("s-1", 5000), ("s-1/subagents/agent-a1", 15000), ("s-1/subagents/agent-a2", 25000)):
            t = Transcript()
            t.call(0, 1, new=tokens - 10, output=100)
            path = t.write(self.dir / f"projects/shop/{name}.jsonl")
            if "agent" in name:
                path.with_suffix(".meta.json").write_text('{"agentType": "tracespec-coder"}')
        row = self.session("tracespec", FAKE)
        self.assertEqual((row["session"], [a["agent"] for a in row["agents"]]), ("s-1", ["main", "tracespec-coder", "tracespec-coder"]))
        text = self.run_py.report([row, dict(row, run=2)])
        self.assertIn("| tracespec | main | 1 | 5 | 0 | 0 | 0 |", text)
        self.assertIn("| tracespec | tracespec-coder | 2 | 40 | 0 | 0 | 0 |", text)           # both agents of a session, not of both sessions
        self.assertNotIn("Where it went", self.run_py.report([dict(row, agents=[])]))

    def test_a_session_that_fails_is_named(self):
        r = self.session("plain", "print('no json')\nraise SystemExit(3)\n")
        self.assertEqual((r["solved"], r["usd"], r["problem"]), (False, None, "exit 3"))
        r = self.session("plain", "import json\nprint(json.dumps({'subtype': 'error_max_budget_usd', 'is_error': True}))\n")
        self.assertEqual(r["problem"], "error_max_budget_usd")
        self.assertIn("Sessions that did not end normally", self.run_py.report([r]))

    def test_the_agents_may_start_their_own_python(self):
        (self.dir / "agents").mkdir()
        (self.dir / "agents/tracespec-coder.md").write_text('hooks:\n          command: "C:/Py 3/python.exe"\n')
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir)}):
            self.assertIn('PowerShell(& "C:/Py 3/python.exe" *)', self.run_py.allowed("tracespec"))
            self.assertIn("Skill", self.run_py.allowed("tracespec"))
        self.assertFalse([t for t in self.run_py.allowed("plain") if "&" in t or t == "Skill"])
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir / "none")}):
            self.assertEqual(self.run_py.agent_python(), Path(sys.executable).as_posix())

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
