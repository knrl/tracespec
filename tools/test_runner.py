"""Tests of scripts/run_tests.py: it runs every test, and nothing that went wrong passes for a success.
Run: python -m unittest test_runner   (from the tools folder)"""
import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "run_tests.py"

GOOD = """\
import unittest


class A(unittest.TestCase):
    def test_one(self): pass
    def test_two(self): pass
    def test_three(self): pass
    def test_four(self): pass
    @unittest.skip("not here")
    def test_five(self): pass
"""


@unittest.skipUnless(SCRIPT.is_file(), "only in the repository: the script is not installed")
class RunnerTests(unittest.TestCase):
    count = 0

    def result(self, *argv, **files):
        """Exit code and output for a folder with these test files. Their names differ each time: this process loads them too."""
        spec = importlib.util.spec_from_file_location("run_tests_script", SCRIPT)
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        path = list(sys.path)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for name, text in files.items():
                RunnerTests.count += 1
                (Path(tmp) / f"test_{name}{RunnerTests.count}.py").write_text(text)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = script.main(["--jobs", "2", *argv], Path(tmp))
        sys.path[:] = path
        return rc, out.getvalue()

    def test_every_test_runs_and_a_skipped_one_is_counted(self):
        rc, out = self.result(good=GOOD, more=GOOD.replace("class A", "class B").replace("    @unittest.skip(\"not here\")\n", ""))
        self.assertEqual(rc, 0, out)
        self.assertIn("10 tests, 0 failed, 1 skipped", out)

    def test_a_failure_is_shown_with_its_reason(self):
        rc, out = self.result(good=GOOD, bad=GOOD.replace("def test_two(self): pass", "def test_two(self): self.assertEqual(1, 2)"))
        self.assertEqual(rc, 1)
        self.assertIn("AssertionError: 1 != 2", out)
        self.assertIn("10 tests, 1 failed, 2 skipped", out)

    def test_a_process_that_ends_early_is_a_failure(self):
        rc, out = self.result(bad="import os\n" + GOOD.replace("def test_two(self): pass", "def test_two(self): os._exit(0)"))
        self.assertEqual(rc, 1)
        self.assertIn("TESTS RAN", out)

    def test_a_class_that_cannot_be_set_up_is_a_failure(self):
        rc, out = self.result(bad=GOOD.replace("    def test_one", "    @classmethod\n    def setUpClass(cls): raise OSError('no disk')\n    def test_one"))
        self.assertEqual(rc, 1)
        self.assertIn("no disk", out)

    def test_a_file_that_cannot_be_loaded_is_a_failure(self):
        rc, out = self.result(good=GOOD, bad="import no_such_module_here\n")
        self.assertEqual(rc, 1)
        self.assertIn("no_such_module_here", out)
        self.assertIn("5 tests, 1 failed, 1 skipped", out)

    def test_words_choose_tests(self):
        rc, out = self.result("t_t", "FOUR", good=GOOD)
        self.assertEqual(rc, 0, out)
        self.assertIn("3 tests, 0 failed, 0 skipped", out)
        self.assertEqual(self.result("nothing_like_this", good=GOOD)[0], 2)


if __name__ == "__main__":
    unittest.main()
