"""Tests of --strength: which breaks it makes, and that it tells weak tests from strong ones without touching the project.
Run: python -m unittest test_strength   (from the tools folder)"""
import ast
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import sandbox  # noqa: E402
import strength  # noqa: E402
import test_kit  # noqa: E402


def changes(code, *names):
    return {(b["before"], b["after"]) for b in strength.breaks(textwrap.dedent(code), list(names))}


class BreakTests(unittest.TestCase):
    def test_every_kind_of_break(self):
        found = changes("""\
            def f(a, b):
                if a > b and not a in b:
                    raise ValueError("x")
                a.append(b)
                a.n += 1
                return round(a * 0.5) if a is None else True
            """, "f")
        for pair in [("a > b", "a >= b"), ("not a in b", "a in b"), ("a in b", "a not in b"), ("raise ValueError('x')", "pass"),
                     ("a.append(b)", "pass"), ("a.n += 1", "a.n -= 1"), ("a * 0.5", "a / 0.5"), ("0.5", "0.45"), ("1", "2"),
                     ("a is None", "a is not None"), ("True", "False"), ("round(a * 0.5)", "a * 0.5")]:
            self.assertIn(pair, found)
        self.assertTrue(any(after == "return None" for _b, after in found))

    def test_what_is_left_alone(self):
        code = """\
            import logging
            @decorated(1 + 1)
            def f(a: Opt[1] = None):
                "doc"
                logging.info("n %s", 1 + 1)
                print(a > 1)
                return None
            def g():
                return []
            if __name__ == "__main__":
                n = 1 + 1
            """
        self.assertEqual(changes(code, "f", "g", "<module>"), set())
        self.assertEqual(changes(code, "gone"), set())

    def test_only_the_named_symbol_is_broken(self):
        code = """\
            LIMIT = 3
            class A:
                size = 5
                def one(self):
                    return self.x > 1
                def two(self):
                    return self.x < 2
            """
        self.assertEqual(changes(code, "A"), {("5", "6")})
        self.assertEqual(changes(code, "<module>"), {("3", "4")})
        self.assertIn(("self.x < 2", "self.x <= 2"), changes(code, "A.two"))
        self.assertNotIn(("self.x > 1", "self.x >= 1"), changes(code, "A.two"))

    def test_each_break_is_one_change_and_the_next_starts_clean(self):
        code = "def f(a, b):\n    if a > b:\n        raise ValueError\n    return a + b\n"
        found = strength.breaks(code, ["f"])
        clean = ast.unparse(ast.parse(code)).split("\n")
        self.assertGreater(len(found), 3)
        for b in found + found:
            broken = b["code"]().split("\n")
            self.assertEqual(sum(x != y for x, y in zip(clean, broken)), 1, b)

    def test_every_symbol_gets_its_turn(self):
        found = [{"path": "a.py", "symbol": s, "rank": r} for s in "xyz" for r in (3, 0, 1)]
        first = strength.in_turn(found, 4)
        self.assertEqual([(b["symbol"], b["rank"]) for b in first], [("x", 0), ("y", 0), ("z", 0), ("x", 1)])
        self.assertEqual(len(strength.in_turn(found, 99)), 9)


class StrengthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def env(self, **kw):
        return test_kit.RealEnv(self.tmp.name, **kw)

    def test_strong_tests_notice_every_break(self):
        env = self.env()
        env.built_change()
        before = env.files()
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("STRENGTH001", out)
        self.assertRegex(out, r"noticed (\d+) of \1 deliberate breaks")
        self.assertEqual(env.files(), before)            # it worked in a copy

    def test_weak_tests_are_found(self):
        env = self.env(tests=test_kit.WEAK)
        env.built_change()
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertIn("STRENGTH001 warning [agent] shop/cart.py:6: no test of AC-1, AC-2 notices when `result > 100` becomes `result >= 100`", out)
        self.assertIn("`raise ValueError('negative price')` becomes `pass`", out)

    def test_a_test_that_does_not_run_the_code(self):
        env = self.env(tests="def test_AC1_a(): pass\ndef test_AC2_b(): pass\n")
        env.built_change()
        rc, out = env.run("--strength")
        self.assertIn("STRENGTH001 warning [agent] shop/cart.py: the tests of AC-1, AC-2 pass even when this file cannot be loaded", out)
        self.assertIn("noticed 0 of 0", out)

    def test_an_endless_loop_counts_as_noticed(self):
        env = self.env(code="def total(items):\n    n, i = 0, 0\n    while i < 2:\n        n += items[0]\n        i += 1\n    return n\n",
                       tests="from shop.cart import total\n\n\ndef test_AC1_a():\n    assert total([3]) == 6\n\n\ndef test_AC2_b():\n    assert total([1]) == 2\n")
        env.built_change()
        old = sandbox.run_tests
        self.addCleanup(setattr, sandbox, "run_tests", old)
        seen = []

        def short(project, copy, layout, extra=None, timeout=900):
            r = old(project, copy, layout, extra, min(timeout, 3))
            seen.append(r[1])
            return r
        sandbox.run_tests = short
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertIn("timeout", seen)
        self.assertNotIn("`i += 1` becomes", out)

    def test_target_and_limit(self):
        env = self.env(tests=test_kit.WEAK)
        env.archived_change()
        for target in ("FR-1", "AC-1", "checkout", "shop/cart.py", "shop/cart.py::total", "shop/cart.py:5"):
            rc, out = env.run("--strength", target, "--limit", "1")
            self.assertEqual(rc, 0, out)
            self.assertIn("of 1 deliberate breaks", out)
            self.assertIn("possible; --limit N tries more", out)
        self.assertEqual(env.run("--strength", "nothing-like-this")[0], 2)
        self.assertEqual(env.run("--strength")[0], 2)            # no active change and no target

    def test_not_measured_is_said_and_never_looks_like_a_pass(self):
        env = self.env()
        env.add_change("add-cart", test_kit.test_flow.DELTA_1, test_kit.test_flow.TASKS_OPEN)
        rc, out = env.run("--strength")
        self.assertEqual(rc, 2)
        self.assertIn("NOT MEASURED: no code is linked", out)
        env.tasks_file("add-cart").write_text(test_kit.test_flow.TASKS_DONE_1.rstrip("\n") + " symbols: shop/cart.py::total\n")
        env.reload()
        env.state["layout"]["testCmd"] = [sys.executable, "-c", "raise SystemExit(1)"]
        env.save()
        rc, out = env.run("--strength")
        self.assertEqual(rc, 2)
        self.assertIn("NOT MEASURED: the tests do not run in a copy", out)
        self.assertEqual(env.codes(5).get("STRENGTH002", "warning"), "warning")
        env.state["layout"]["strength"] = False
        env.save()
        rc, out = env.run("--strength")
        self.assertEqual(rc, 2)
        self.assertIn("layout.strength is false", out)

    def test_other_languages_are_named(self):
        env = self.env()
        env.write("shop/cart.js", "function total(items) {\n  return 1;\n}\n")
        env.built_change("shop/cart.js::@function total(items) {")
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertIn("not Python, so not measured: shop/cart.js", out)
        self.assertNotIn("STRENGTH002", env.codes(5))

    def test_gate_5_asks_for_a_measurement_of_the_current_code(self):
        env = self.env()
        env.built_change()
        self.assertEqual(env.codes(5).get("STRENGTH002"), "warning")
        self.assertEqual(env.run("--strength", "--limit", "1")[0], 0)
        self.assertNotIn("STRENGTH002", env.codes(5))
        env.replace("shop/cart.py", '"""The sum', '"""Sum')
        self.assertEqual(env.codes(5).get("STRENGTH002"), "warning")
        env.reload()
        env.state["layout"]["strength"] = False
        env.save()
        self.assertNotIn("STRENGTH002", env.codes(5))


class SandboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def test_the_copy_has_the_projects_files_and_not_the_ignored_ones(self):
        env = test_kit.RealEnv(self.tmp.name)
        env.git_init()
        env.write("shop/new.py", "x = 1\n")
        env.write("__pycache__/junk.pyc", "x")
        with sandbox.copy_of(env.root) as folder:
            self.assertEqual((folder / "shop/new.py").read_text(), "x = 1\n")
            self.assertTrue((folder / "tests/test_cart.py").is_file())
            self.assertFalse((folder / "__pycache__").exists())
            self.assertFalse((folder / ".git").exists())
            kept = folder
        self.assertFalse(kept.exists())

    def test_without_git_the_build_folders_stay_out(self):
        env = test_kit.RealEnv(self.tmp.name)
        env.write("node_modules/x/index.js", "x")
        with sandbox.copy_of(env.root) as folder:
            self.assertTrue((folder / "shop/cart.py").is_file())
            self.assertFalse((folder / "node_modules").exists())

    def test_the_tests_run_against_the_copy(self):
        env = test_kit.RealEnv(self.tmp.name)
        layout = common.layout_of(env.root)[0]
        with sandbox.copy_of(env.root) as folder:
            (folder / "shop/cart.py").write_text("def total(items):\n    return 0\n")
            cases, why = sandbox.run_tests(env.root, folder, layout)
            self.assertEqual((why, {c["status"] for c in cases}), ("", {"fail"}))
        self.assertFalse((env.root / ".tracespec-junit.xml").exists())

    def test_a_hanging_run_is_stopped(self):
        env = test_kit.RealEnv(self.tmp.name)
        env.write("tests/test_cart.py", "import time\n\n\ndef test_AC1_a():\n    time.sleep(60)\n")
        with sandbox.copy_of(env.root) as folder:
            self.assertEqual(sandbox.run_tests(env.root, folder, common.layout_of(env.root)[0], timeout=2), (None, "timeout"))


if __name__ == "__main__":
    unittest.main()
