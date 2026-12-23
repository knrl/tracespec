"""Tests of --context and of the hook that shows the linked rules while Claude reads or edits.
Run: python -m unittest test_context   (from the tools folder)"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import context  # noqa: E402
import test_kit  # noqa: E402

CODE = "LIMIT = 100\n\n\n" + test_kit.CART + "\n\ndef unrelated():\n    return 1\n"


class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.env = test_kit.RealEnv(cls.tmp.name, code=CODE)
        cls.env.archived_change()
        cls.n = 0

    def setUp(self):
        type(self).n += 1
        self.session = f"s{self.n}"                    # a conversation of its own for every test

    def call(self, tool, path="shop/cart.py", **given):
        extra = {k: given.pop(k) for k in ("agent_type", "agent_id") if k in given}
        return context.for_call({"session_id": self.session, "cwd": str(self.env.root), "tool_name": tool,
                                 "tool_input": {"file_path": str(self.env.root / path), **given}, **extra})

    def test_command(self):
        rc, out = self.env.run("--context", "shop/cart.py::total")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[:3], [
            "shop/cart.py::total", "  FR-1 [checkout] Total is the sum of items", "    AC-1 total([1,2]) is 3  (test: test_AC1_sum)"])
        self.assertIn("AC-2 a gift card pays", out)
        for target in ("shop/cart.py", "shop/cart.py:8", "FR-1", "AC-1", "tests/test_cart.py::test_AC1_sum"):
            rc, out = self.env.run("--context", target)
            self.assertEqual(rc, 0, out)
            self.assertIn("AC-1 total([1,2]) is 3", out)
        self.assertNotIn("AC-2", self.env.run("--context", "AC-1")[1])
        rc, out = self.env.run("--context", "shop/cart.py::unrelated")
        self.assertEqual((rc, out), (1, "shop/cart.py::unrelated: no rule is linked to it\n"))
        self.assertEqual(self.env.run("--context")[0], 2)

    def test_reading_gives_one_line_per_symbol_once(self):
        text = self.call("Read")
        self.assertIn("total: FR-1 Total is the sum of items; FR-2 Gift cards are accepted", text)
        self.assertNotIn("AC-1", text)
        self.assertNotIn("unrelated", text)
        self.assertEqual(self.call("Read"), "")
        self.assertIn("AC-1", self.call("Edit", old_string="result > 100", new_string="x"))

    def test_reading_a_part_of_the_file(self):
        self.assertEqual(self.call("Read", offset=1, limit=2), "")
        self.assertIn("total", self.call("Read", offset=5, limit=2))

    def test_editing_covered_code(self):
        text = self.call("Edit", old_string="result * 0.9", new_string="result * 0.8")
        self.assertIn("FR-1 [checkout] Total is the sum of items", text)
        self.assertIn("(test: test_AC1_sum)", text)
        self.assertEqual(self.call("Edit", old_string="result * 0.9", new_string="result * 0.8"), "")
        self.assertIn("FR-1", self.call("Edit", old_string="result * 0.9", new_string="x", agent_id="a1"))    # another context window

    def test_editing_other_code_is_silent(self):
        self.assertEqual(self.call("Edit", old_string="return 1", new_string="return 2"), "")
        self.assertEqual(self.call("Edit", old_string="LIMIT = 100", new_string="LIMIT = 1"), "")
        self.assertEqual(self.call("Edit", old_string="not in the file", new_string="x"), "")
        self.assertEqual(self.call("Edit", path="shop/__init__.py", old_string="", new_string="x"), "")
        self.assertEqual(self.call("Write", path="shop/new.py", content="x"), "")
        self.assertEqual(self.call("Bash", command="ls"), "")

    def test_several_edits_and_a_whole_file(self):
        self.assertIn("FR-1", self.call("MultiEdit", edits=[{"old_string": "return 1"}, {"old_string": "sum(items)"}]))
        self.session += "b"
        self.assertIn("FR-1", self.call("Write", content="x = 1\n"))

    def test_the_build_agents_are_left_alone(self):
        self.assertEqual(self.call("Edit", old_string="sum(items)", new_string="x", agent_type="tracespec-coder", agent_id="a"), "")

    def test_the_answer_stays_short(self):
        g = type("G", (), {"nodes": {"a.py::f": {"kind": "symbol"}}, "parents": {}, "children": {}})()
        g.nodes["T"] = {"kind": "task"}
        g.parents = {"a.py::f": [("built_by", "T")], "T": [("serves", f"FR-{n}") for n in range(1, 9)]}
        g.nodes.update({f"FR-{n}": {"kind": "rule", "cap": "c", "text": "word " * 100} for n in range(1, 9)})
        self.assertLess(len(context.brief(g, "a.py::f")), 300)
        self.assertIn("and 5 more", context.brief(g, "a.py::f"))
        self.assertLess(max(len(x) for x in context.full(g, ["a.py::f"])), 200)

    def hook(self, data):
        return subprocess.run([sys.executable, str(Path(context.__file__))], input=data, capture_output=True, timeout=60)

    def test_the_hook_speaks_claude_codes_format(self):
        call = {"session_id": self.session, "cwd": str(self.env.root), "tool_name": "Edit",
                "tool_input": {"file_path": "shop/cart.py", "old_string": "sum(items)", "new_string": "0"}}
        p = self.hook(json.dumps(call).encode())
        answer = json.loads(p.stdout)["hookSpecificOutput"]
        self.assertEqual((p.returncode, answer["hookEventName"]), (0, "PreToolUse"))
        self.assertIn("FR-1", answer["additionalContext"])
        self.assertNotIn("permissionDecision", answer)

    def test_the_hook_never_gets_in_the_way(self):
        for data in (b"", b"not json", b"[]", b'{"tool_name": "Edit"}', b'{"tool_name": "Edit", "tool_input": {"file_path": "Z:/no/such"}}'):
            p = self.hook(data)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""), data)

    def test_a_project_without_specs_is_silent(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            env = test_kit.RealEnv(tmp)
            self.assertEqual(context.for_call({"session_id": "x", "tool_name": "Read", "tool_input": {"file_path": str(env.root / "shop/cart.py")}}), "")
            self.assertFalse((env.root / ".tracespec").exists())


if __name__ == "__main__":
    unittest.main()
