"""Tests of `check.py --init` and `check.py --doctor`. Run: python -m unittest test_doctor   (from the tools folder)"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import common  # noqa: E402
import doctor  # noqa: E402

CHECK = HERE / "check.py"
INSTALL = HERE.parent / "install.py"


def check(*args: str, cwd=None):
    p = subprocess.run([sys.executable, str(CHECK), *args], capture_output=True, text=True, cwd=cwd)
    return p.returncode, p.stdout + p.stderr


def levels(checks):
    return [level for level, _ in checks]


def messages(checks, level):
    return [m for lv, m in checks if lv == level]


def make_project(tmp: str, test_cmd=None) -> Path:
    root = Path(tmp) / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "src").mkdir()
    state = {"process": "tracespec", "changes": {}, "layout": {
        "tests": ["tests/**"], "code": ["src/**"], "testCmd": test_cmd or [sys.executable, "-c", "pass"]}}
    (root / common.STATE).write_text(json.dumps(state))
    return root


def install_agents(tmp: str) -> Path:
    agents = Path(tmp) / "agents"
    p = subprocess.run([sys.executable, str(INSTALL), "--skills-dir", str(Path(tmp) / "skills"), "--agents-dir", str(agents)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return agents


class InitTests(unittest.TestCase):
    def test_init_writes_the_layout_it_detects(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "pyproject.toml").write_text("[project]\nname='x'\n")
            rc, out = check(tmp, "--init")
            self.assertEqual(rc, 0, out)
            state = json.loads((Path(tmp) / common.STATE).read_text())
            self.assertEqual(state["changes"], {})
            self.assertIn("**/*.py", state["layout"]["code"])
            self.assertEqual(state["layout"]["testCmd"][:3], ["python", "-m", "pytest"])
            layout, problems = common.layout_of(Path(tmp))
            self.assertEqual(problems, [])

    def test_init_never_overwrites_and_refuses_inside_a_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp)
            before = (root / common.STATE).read_text()
            for folder in (root, root / "src"):
                rc, out = check(str(folder), "--init")
                self.assertEqual(rc, 2, out)
                self.assertIn("already exists", out)
            self.assertEqual((root / common.STATE).read_text(), before)

    def test_init_on_an_unknown_stack_says_what_to_fill_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = check(tmp, "--init")
            self.assertEqual(rc, 0, out)
            self.assertIn("not recognised", out)
            self.assertTrue((Path(tmp) / common.STATE).is_file())

    def test_init_needs_a_folder(self):
        rc, out = check(str(Path(tempfile.gettempdir()) / "no-such-folder-for-tracespec"), "--init")
        self.assertEqual(rc, 2)
        self.assertIn("not a folder", out)


class DoctorTests(unittest.TestCase):
    def test_a_ready_machine_and_project_have_no_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, agents = make_project(tmp), install_agents(tmp)
            checks = doctor.doctor(root, agents, run=False)
            self.assertNotIn("FAIL", levels(checks), checks)
            self.assertTrue(any("guard hook starts" in m for m in messages(checks, "ok")))      # the real hook was asked, and denied
            code, text = doctor.report(checks)
            self.assertEqual(code, 0)
            self.assertIn("Ready.", text)

    def test_a_test_file_that_cannot_be_loaded_is_a_problem(self):
        broken = {"full": "tests.test_cart", "name": "tests.test_cart", "status": "error", "reason": "collection failure", "ids": []}
        failing = {"full": "tests.test_a::test_b", "name": "test_b", "status": "fail", "reason": "AssertionError", "ids": []}
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp)
            for cases, warned in (([broken], 0), ([broken, failing], 1)):
                with mock.patch.object(doctor.results, "run_tests", return_value=(cases, None)):
                    checks = doctor.project_checks(root, run=True)
                self.assertIn("1 test file(s) could not be loaded, so their tests stay unseen: tests.test_cart", messages(checks, "FAIL")[0])
                self.assertEqual(len([m for m in messages(checks, "warn") if "1 tests, 1 failing" in m]), warned)
                self.assertNotIn("Ready.", doctor.report(checks)[1])

    def test_a_failing_test_alone_is_only_a_warning(self):
        failing = {"full": "tests.test_a::test_b", "name": "test_b", "status": "fail", "reason": "AssertionError", "ids": []}
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(doctor.results, "run_tests", return_value=([failing], None)):
                checks = doctor.project_checks(make_project(tmp), run=True)
            self.assertEqual(messages(checks, "FAIL"), [])
            self.assertIn("Ready.", doctor.report(checks)[1])

    def test_missing_agents_are_a_problem_with_the_fix_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            checks = doctor.doctor(make_project(tmp), Path(tmp) / "none", run=False)
            fails = messages(checks, "FAIL")
            self.assertEqual(len(fails), len(doctor.AGENTS))
            self.assertIn("python install.py", fails[0])

    def test_an_agent_file_of_another_version_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, agents = make_project(tmp), install_agents(tmp)
            found = doctor.agent_checks(agents, root, None)
            self.assertEqual([level for level, m in found if "version" in m], [], found)          # just installed
            coder = agents / "tracespec-coder.md"
            coder.write_text(coder.read_text(encoding="utf-8") + "\nAn instruction of an older version.\n", encoding="utf-8")
            warned = messages(doctor.agent_checks(agents, root, None), "warn")
            self.assertEqual(len(warned), 1, warned)
            self.assertIn("tracespec-coder", warned[0])
            self.assertIn("python install.py", warned[0])

    def test_a_model_or_an_effort_that_the_user_chose_is_shown_and_no_difference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, agents = make_project(tmp), install_agents(tmp)
            coder = agents / "tracespec-coder.md"
            fresh = coder.read_text(encoding="utf-8")
            coder.write_text(fresh.replace("\n---\n", "\nmodel: sonnet\neffort: medium\n---\n", 1), encoding="utf-8")
            found = doctor.agent_checks(agents, root, None)
            self.assertEqual(messages(found, "warn"), [])
            self.assertEqual([m for m in messages(found, "ok") if "your own" in m],
                             ["agent tracespec-coder installed, its guard hook starts (your own: model: sonnet, effort: medium)"])
            coder.write_text(fresh + "effort: medium\n", encoding="utf-8")                # not in the head: it does nothing there
            self.assertEqual(len(messages(doctor.agent_checks(agents, root, None), "warn")), 1)

    def test_a_hook_whose_python_is_gone_is_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, agents = make_project(tmp), install_agents(tmp)
            for f in agents.glob("*.md"):
                f.write_text(f.read_text().replace(Path(sys.executable).as_posix(), "C:/no/such/python.exe"))
            fails = messages(doctor.doctor(root, agents, run=False), "FAIL")
            self.assertEqual(len(fails), len(doctor.AGENTS))
            self.assertIn("does not exist", fails[0])

    def test_a_reviewer_that_could_write_is_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, layout = make_project(tmp), {"tests": ["tests/**"], "code": ["src/**"]}
            guard = INSTALL.parent / "tools" / "guard.py"
            self.assertIsNone(doctor.smoke_test(sys.executable, guard, "reviewer", root, layout))
            harmless = Path(tmp) / "guard.py"
            harmless.write_text("print('{}')\n")
            self.assertIn("let a write", doctor.smoke_test(sys.executable, harmless, "reviewer", root, layout)[1])

    def test_a_hook_that_needs_a_shell_is_named(self):
        old = '          command: "\\"C:/py/python.exe\\" \\"C:/skill dir/tools/guard.py\\" coder"\n'
        self.assertEqual(doctor.hook_command(old), (["C:/py/python.exe", "C:/skill dir/tools/guard.py", "coder"], True))
        with tempfile.TemporaryDirectory() as tmp:
            for name in doctor.AGENTS:
                (Path(tmp) / f"{name}.md").write_text(old)
            for system, level in (("nt", "FAIL"), ("posix", "warn")):
                with mock.patch.object(doctor, "os", mock.Mock()) as fake:
                    fake.name = system
                    found = doctor.agent_checks(Path(tmp), None, None)
                self.assertEqual(levels(found), [level] * len(doctor.AGENTS))
                self.assertIn("without Git Bash", found[0][1])

    def test_the_version_of_claude_code(self):
        for version, level, text in (((2, 1, 138), "FAIL", "let every call through"), ((2, 1, 139), "warn", "2.1.295 or newer stops it"),
                                     ((2, 1, 294), "warn", "2.1.295"), ((2, 1, 295), "ok", "2.1.295"), ((3, 0, 0), "ok", "3.0.0"),
                                     (None, "warn", "could not be read")):
            with mock.patch.object(doctor, "claude_version", return_value=version):
                got = doctor.claude_check()
            self.assertEqual(got[0], level, version)
            self.assertIn(text, got[1])

    def test_the_version_is_read_from_the_program(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict("os.environ", {"CLAUDE_CODE_EXECPATH": sys.executable}):
            self.assertEqual(doctor.claude_version(), sys.version_info[:3])          # any program that answers --version
            with mock.patch.dict("os.environ", {"CLAUDE_CODE_EXECPATH": str(Path(tmp) / "gone")}):
                self.assertIsNone(doctor.claude_version())

    def test_a_hook_that_lets_a_hidden_read_through_is_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, agents = make_project(tmp), install_agents(tmp)
            real = (Path(tmp) / "skills" / "tracespec").resolve().as_posix() + "/tools/guard.py"
            lax = Path(tmp) / "lax" / "guard.py"                     # a hook that starts but allows everything
            lax.parent.mkdir()
            lax.write_text("import sys\nsys.exit(0)\n")
            for f in agents.glob("*.md"):
                f.write_text(f.read_text().replace(real, lax.resolve().as_posix()))
            fails = messages(doctor.doctor(root, agents, run=False), "FAIL")
            self.assertTrue(any("let a read" in m for m in fails), fails)

    def test_tests_and_code_in_one_folder_are_probed_with_a_file_that_is_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp)
            layout = {"tests": ["tools/test_*.py"], "code": ["tools/*.py"]}
            (root / ".tracespec.json").write_text(json.dumps({"layout": layout, "changes": {}}))
            full = common.layout_of(root)[0]
            self.assertEqual(doctor.hidden_example(full, "test"), "tools/test_probe.py")
            self.assertEqual(doctor.hidden_example(full, "code"), "tools/probe.py")
            for role in ("coder", "tester"):
                self.assertIsNone(doctor.smoke_test(sys.executable, INSTALL.parent / "tools" / "guard.py", role, root, full))

    def test_a_test_command_that_is_not_installed_is_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, test_cmd=["no-such-test-runner-xyz", "run"])
            fails = messages(doctor.project_checks(root, run=False), "FAIL")
            self.assertTrue(any("not found on PATH" in m for m in fails), fails)

    def test_a_test_command_that_does_not_write_junit_is_a_problem_and_shows_why(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, test_cmd=[sys.executable, "-c", "import sys; sys.stderr.write('boom ' + 'here')"])
            fails = messages(doctor.project_checks(root, run=True), "FAIL")
            self.assertTrue(any("boom here" in m for m in fails), fails)

    def test_a_working_test_command_is_reported_with_its_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            xml = '<testsuite><testcase classname="t" name="test_AC1_a"/><testcase classname="t" name="test_AC2_b"/></testsuite>'
            root = make_project(tmp, test_cmd=[sys.executable, "-c", f"open('.tracespec-junit.xml','w').write({xml!r})"])
            ok = messages(doctor.project_checks(root, run=True), "ok")
            self.assertTrue(any("2 tests, all passing" in m for m in ok), ok)

    def test_a_corrupt_state_file_is_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp)
            (root / common.STATE).write_text("{not json")
            checks = doctor.doctor(root, Path(tmp) / "none", run=False)
            self.assertTrue(any("not valid JSON" in m for m in messages(checks, "FAIL")))

    def test_no_project_is_a_warning_that_points_at_init(self):
        with tempfile.TemporaryDirectory() as tmp:
            checks = doctor.doctor(None, install_agents(tmp), run=False)
            self.assertNotIn("FAIL", levels(checks), checks)
            self.assertTrue(any("--init" in m for m in messages(checks, "warn")))

    def test_the_command_line_exit_code_follows_the_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, test_cmd=["no-such-test-runner-xyz"])
            rc, out = check(str(root), "--doctor", "--no-run")
            self.assertEqual(rc, 1, out)
            self.assertIn("FAIL", out)
            self.assertIn("problem(s)", out)


if __name__ == "__main__":
    unittest.main()
