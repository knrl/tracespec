"""Tests of --strength: which breaks it makes, and that it tells weak tests from strong ones without touching the project.
Run: python -m unittest test_strength   (from the tools folder)"""
import ast
import shutil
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
        sources = lambda: {n: b for n, b in env.files().items() if not n.startswith(".tracespec")}  # noqa: E731
        before = sources()
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("STRENGTH001", out)
        self.assertRegex(out, r"noticed (\d+) of \1 deliberate breaks")
        self.assertEqual(sources(), before)              # it worked in a copy
        env.reload()
        self.assertGreater(env.feat("add-cart")["strength"]["tried"], 0)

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
        env.write("shop/cart.rb", "def total(items)\n  1\nend\n")
        env.built_change("shop/cart.rb::@def total(items)")
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertIn("this language is not broken yet, so not measured: shop/cart.rb", out)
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


class BraceTests(unittest.TestCase):
    """Languages with braces: only text that is code is broken, and a break that does not build is not counted."""

    def made(self, text, suffix=".js"):
        import brace_breaks
        lines = text.count("\n") + 1
        return [(b["before"], b["after"]) for b in brace_breaks.breaks(text, suffix, [("f", 1, lines)])]

    def test_operators_and_values_are_broken_one_at_a_time(self):
        for line, broken in (("if (a > 100) {", "if (a >= 100) {"), ("if (a <= b) {", "if (a < b) {"), ("x = a === b;", "x = a !== b;"),
                             ("if (a != b) {", "if (a == b) {"), ("ok = a && b;", "ok = a || b;"), ("if (!found) {", "if (found) {"),
                             ("sum = a + b;", "sum = a - b;"), ("limit = 100;", "limit = 101;"), ("rate = 0.9;", "rate = 0.81;"),
                             ("return true;", "return false;"), ('throw new Error("no");', ";")):
            with self.subTest(line):
                self.assertIn((line, broken), self.made(line))

    def test_strings_comments_generics_and_arrows_are_left_alone(self):
        for text, suffix in (('s = "a > 1 && true";', ".js"), ("// if (a > 100) return true;", ".js"), ("/* a == b\n   c != 2 */", ".java"),
                             ("s = `total > ${limit}`;", ".js"), ("r = /a > [0-9]+/;", ".ts"), ('p = @"C:\\x "" > 1";', ".cs"),
                             ("Map<String, Integer> m;", ".java"), ("f = x => x;", ".js"), ("#include <a1.h>", ".c"), ("ch <- v;", ".go")):
            with self.subTest(text):
                self.assertEqual(self.made(text, suffix), [])

    def test_more_strings_stars_and_types_are_left_alone(self):
        for text, suffix in (('s = $@"a\n b > 1 ""c"" ";', ".cs"), ('s = @$"a\n b > 1";', ".cs"), ('s = R"(a > 1 " b == 2)";', ".cpp"),
                             ('s = R"x(a )" > 1)x";', ".cpp"), ("p = `\\`; q = `a > 1`;", ".go"), ("const f = s => /`/.test(s); const t = `a > 1`;", ".js"),
                             ("function * gen() {", ".js"), ("yield * other();", ".js"), ("import * as path from 'path';", ".js"),
                             ("export * from './a';", ".ts"), ("export type Mode = 1 | 2;", ".ts"), ("type Pair = { a: 1, b: true };", ".ts"),
                             ("export interface Row {\n  size: 10;\n  on: true;\n}", ".ts"), ("x = 1;" * 200, ".js")):
            with self.subTest(text[:40]):
                self.assertEqual(self.made(text, suffix), [])
        self.assertIn("if (n > 2) {", [b for b, _a in self.made("const f = s => /a\\/*b/.test(s);\nif (n > 2) {\n}", ".js")])

    def test_a_file_with_nothing_to_break_is_not_said_to_be_unused(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        env = test_kit.RealEnv(tmp.name)
        env.write("shop/types.ts", "export type Mode = 1 | 2;\n")
        env.built_change("shop/types.ts::@export type Mode = 1 | 2;")
        rc, out = env.run("--strength")
        self.assertNotIn("STRENGTH001", out, out)

    def test_two_tests_of_one_name_pass_only_when_both_do(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        env = test_kit.RealEnv(tmp.name)
        env.write("shop/cart.java", "int total(int a) {\n  return a + 1;\n}\n")
        env.write("run.py", "import pathlib\nstrong = 'a + 1;' in pathlib.Path('shop/cart.java').read_text()\n"
                            "case = '<testcase classname=\"t\" name=\"test_AC1_add\">%s</testcase>'\n"
                            "both = case % ('' if strong else '<failure message=\"no\"/>') + case % ''\n"
                            "pathlib.Path('.tracespec-junit.xml').write_text('<testsuite>' + both + '</testsuite>')\n")
        env.state["layout"]["testCmd"] = [sys.executable, "run.py"]
        env.save()
        env.built_change("shop/cart.java::@int total(int a) {")
        rc, out = env.run("--strength")
        self.assertIn("noticed 2 of 2", out)

    def test_a_break_changes_only_its_own_place(self):
        import brace_breaks
        text = 'a = "1 > 2";\nif (b > 3) {\n}\n'
        codes = [b["code"]() for b in brace_breaks.breaks(text, ".js", [("f", 1, 4)])]
        self.assertIn('a = "1 > 2";\nif (b >= 3) {\n}\n', codes)
        self.assertTrue(all(c.startswith('a = "1 > 2";\n') for c in codes))
        self.assertEqual(brace_breaks.breaks(text, ".js", [("f", 1, 1)]), [])     # only the lines of the symbols

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_a_javascript_change_is_measured_and_a_weak_test_is_found(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        env = test_kit.RealEnv(tmp.name)
        env.write("shop/cart.js", "function total(items) {\n  const sum = items.reduce((a, b) => a + b, 0);\n"
                                  "  return sum > 100 ? sum * 0.9 : sum;\n}\nmodule.exports = { total };\n")
        env.write("tests/cart.test.js", "const test = require('node:test');\nconst assert = require('node:assert');\n"
                                        "const { total } = require('../shop/cart');\n"
                                        "test('test_AC1_sum', () => assert.strictEqual(total([1, 2]), 3));\n"
                                        "test('test_AC2_discount', () => assert.strictEqual(total([200]), 180));\n")
        env.state["layout"]["testCmd"] = ["node", "--test", "--test-reporter=junit", "--test-reporter-destination=.tracespec-junit.xml",
                                          "tests/cart.test.js"]
        env.save()
        env.built_change("shop/cart.js::@function total(items) {")
        rc, out = env.run("--strength")
        self.assertEqual(rc, 0, out)
        self.assertIn("`return sum > 100 ? sum * 0.9 : sum;` becomes `return sum >= 100 ? sum * 0.9 : sum;`", out)     # no test at 100
        self.assertNotIn("becomes `const sum = items.reduce((a, b) => a - b, 0);`", out)                                # this one is noticed
        self.assertRegex(out, r"noticed [1-9]\d* of \d+ deliberate breaks")

    def test_a_break_that_does_not_build_is_not_counted(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        env = test_kit.RealEnv(tmp.name)
        env.write("shop/cart.java", "int total(int a) {\n  return a + 1;\n}\n")
        # a runner like a compiler: when the file is not as it was, there is no report
        env.write("build.py", "import pathlib, subprocess, sys\nif 'a + 1;' in pathlib.Path('shop/cart.java').read_text():\n"
                              "    sys.exit(subprocess.call([sys.executable, 'runtests.py']))\n")
        env.state["layout"]["testCmd"] = [sys.executable, "build.py"]
        env.save()
        env.built_change("shop/cart.java::@int total(int a) {")
        rc, out = env.run("--strength")
        self.assertNotIn("STRENGTH001", out, out)
        self.assertIn("noticed 0 of 0", out)
        self.assertIn("did not build", out)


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

    def test_installed_node_packages_are_linked_and_survive_the_copy(self):
        env = test_kit.RealEnv(self.tmp.name)
        env.git_init()
        env.write(".gitignore", "node_modules/\n")
        env.write("web/package.json", "{}")
        env.write("web/node_modules/x/package.json", "{}")
        env.write("web/node_modules/x/index.js", "x")
        with sandbox.copy_of(env.root) as folder:
            self.assertEqual((folder / "web/node_modules/x/index.js").read_text(), "x")
        self.assertFalse(folder.exists())
        self.assertEqual((env.root / "web/node_modules/x/index.js").read_text(), "x")         # deleting the copy took only the link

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
