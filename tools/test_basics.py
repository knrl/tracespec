"""Tests of the glob helpers, the guard and the safe test runner.
Run all tool tests: python -m unittest discover -s . -p "test_*.py"   (from the tools folder)"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402


def make_project(tmp: str, layout: dict | None = None) -> Path:
    root = Path(tmp)
    state = {"process": "tracespec", "activeChange": "x", "changes": {"x": {"phase": "propose"}}, "layout": layout or {}}
    (root / common.STATE).write_text(json.dumps(state), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "tests").mkdir(exist_ok=True)
    return root


class GlobTests(unittest.TestCase):
    def test_dir_and_file_patterns(self):
        self.assertTrue(common.matches("tests/a/b.py", ["tests"]))
        self.assertTrue(common.matches("tests", ["tests/**"]))
        self.assertFalse(common.matches("tests_old/a.py", ["tests"]))
        self.assertTrue(common.matches("a/b/test_x.py", ["**/test_*.py"]))
        self.assertTrue(common.matches("test_x.py", ["**/test_*.py"]))
        self.assertFalse(common.matches("a/b/x.py", ["**/test_*.py"]))

    def test_prefix(self):
        self.assertEqual(common.literal_prefix("src/**"), "src")
        self.assertEqual(common.literal_prefix("**/*.py"), "")
        self.assertEqual(common.literal_prefix("src/main/**"), "src/main")

    def test_a_visible_file_next_to_hidden_ones_may_be_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tools/test_*.py"], "code": ["tools/*.py"]})
            put(root, "tools/a.py", "tools/test_a.py")
            for role, command, expected in (
                    ("coder", "sed -n 1,5p tools/a.py", "allow"), ("tester", "sed -n 1,5p tools/test_a.py", "allow"),
                    ("coder", "cat tools/test_a.py", "deny"), ("coder", "cat tools/a.py tools/test_a.py", "deny"),
                    ("coder", "cd tools && cat test_a.py", "deny"), ("coder", "cat tools/{a,test_a}.py", "deny"),
                    ("coder", "cat tools/a.py/../test_a.py", "deny"), ("coder", "cat tools/*.py", "deny"),
                    ("tester", "cat tools/a.py", "deny"),
                    ("coder", f'"{sys.executable}" "{HERE / "results.py"}" "{root}"', "allow"),        # its own tool, in a folder named tools
                    ("tester", f'"{sys.executable}" "{(HERE / "results.py").as_posix()}" "{root}" AC-1', "allow"),
                    ("coder", f'"{sys.executable}" "{HERE / "results.py"}" "{root}"; cat tools/test_a.py', "deny")):
                self.assertEqual(guard(root, role, "Bash", command=command), expected, (role, command))

    def test_classify_test_beats_code(self):
        lay = {"tests": ["**/*.test.ts"], "code": ["src/**"], "protected": [".tracespec/**", "docs/features/**", ".tracespec.json"]}
        self.assertEqual(common.classify("src/a.test.ts", lay), "test")
        self.assertEqual(common.classify("src/a.ts", lay), "code")
        self.assertEqual(common.classify(".tracespec/specs/x/spec.md", lay), "protected")
        self.assertEqual(common.classify(".tracespec/changes/add/proposal.md", lay), "protected")
        self.assertEqual(common.classify("docs/features/add.md", lay), "protected")
        self.assertEqual(common.classify(".tracespec.json", lay), "protected")      # a leading dot must not be stripped
        self.assertEqual(common.classify("README.md", lay), "other")

    def test_ids(self):
        self.assertEqual(common.test_ids("test_AC3_and_ac_4 AC_5 FR-2 AC-3"), ["AC-3", "AC-5", "FR-2"])
        self.assertEqual(common.test_ids("test_package_3"), [])
        self.assertEqual(common.test_ids("TestAC31_RejectsEmptyCart testAC4KeepsOrder"), ["AC-31", "AC-4"])     # Go, JUnit 3
        self.assertEqual(common.test_ids("HVAC12 MAC1 test_IMAC_3"), [])


def guard(root: Path, role: str, tool: str, **tool_input):
    ev = {"cwd": str(root), "tool_name": tool, "tool_input": tool_input}
    p = subprocess.run([sys.executable, str(HERE / "guard.py"), role], input=json.dumps(ev),
                       capture_output=True, text=True)
    return "deny" if '"deny"' in p.stdout else "allow"


def put(root: Path, *names: str) -> None:
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("x\n")


class GuardTests(unittest.TestCase):
    def test_powershell(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            results = f'& "{sys.executable}" "{HERE / "results.py"}" "{root}" AC-1'
            for command, verdict in ((results, "allow"), ("Get-Content docs/a.md", "allow"), ("ls docs", "allow"),
                                     ("Get-Content tests/t.py", "deny"), ("gc .\\tests\\t.py", "deny"), ("Set-Content tests/t.py x", "deny"),
                                     ("Set-Content .tracespec.json x", "deny"), ("Get-ChildItem -Recurse", "deny"), ("dir -Recurse", "deny"),
                                     ("gci -r", "deny"), ("ls -Depth 3", "deny"), ("python -m pytest", "deny")):
                self.assertEqual(guard(root, "coder", "PowerShell", command=command), verdict, command)
            self.assertEqual(guard(root, "coder", "Bash", command="ls -r docs"), "allow")

    def test_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            r = lambda *p: str(root.joinpath(*p))  # noqa: E731
            self.assertEqual(guard(root, "coder", "Read", file_path=r("tests", "t.py")), "deny")
            self.assertEqual(guard(root, "coder", "Read", file_path=r("src", "a.py")), "allow")
            self.assertEqual(guard(root, "coder", "Write", file_path=r("src", "a.py")), "allow")
            for protected in ((".tracespec", "specs", "cap", "spec.md"), (".tracespec", "changes", "add", "proposal.md"),
                              (".tracespec", "specs", "cap", "trace.json"), ("docs", "features", "add.md")):
                self.assertEqual(guard(root, "coder", "Write", file_path=r(*protected)), "deny")
                self.assertEqual(guard(root, "coder", "Read", file_path=r(*protected)), "allow")
            self.assertEqual(guard(root, "tester", "Read", file_path=r("src", "a.py")), "deny")
            self.assertEqual(guard(root, "tester", "Write", file_path=r("tests", "t.py")), "allow")
            self.assertEqual(guard(root, "tester", "Write", file_path=r(".tracespec", "changes", "add", "tasks.md")), "deny")
            self.assertEqual(guard(root, "tester", "Write", file_path=r("README.md")), "deny")
            self.assertEqual(guard(root, "tester", "Read", file_path=r("README.md")), "allow")

    def test_search_and_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            put(root, "tests/t.py", "src/a.py", "docs/a.md")
            self.assertEqual(guard(root, "coder", "Grep", pattern="x"), "deny")
            self.assertEqual(guard(root, "coder", "Grep", pattern="x", path=str(root / "src")), "allow")
            self.assertEqual(guard(root, "coder", "Grep", pattern="x", path=str(root / "tests")), "deny")
            self.assertEqual(guard(root, "tester", "Glob", pattern="*.py", path=str(root / "docs")), "allow")
            self.assertEqual(guard(root, "coder", "Bash", command="python -m pytest -q"), "deny")
            self.assertEqual(guard(root, "coder", "Bash", command="npm test"), "deny")
            self.assertEqual(guard(root, "coder", "Bash", command="cat tests/t.py"), "deny")
            self.assertEqual(guard(root, "coder", "Bash", command="grep -r foo ."), "deny")
            self.assertEqual(guard(root, "coder", "Bash", command=f'python "{HERE}/results.py" "{root}"'), "allow")

    def test_a_search_is_refused_only_when_it_would_read_a_hidden_file(self):
        with tempfile.TemporaryDirectory() as tmp:               # the layout --init finds in a Python project: no folder says it all
            root = make_project(tmp, layout={"tests": ["tests/**", "**/test_*.py"], "code": ["**/*.py"]})
            log = ".tracespec/changes/add/review_log.md"
            put(root, "shop/cart.py", "shop/money.py", "lib/a.py", "lib/test_a.py", "tests/helpers.py", "README.md", ".tracespec/specs/cap/spec.md", log)
            for role, verdict, args in (
                    ("coder", "allow", {"path": "shop"}), ("coder", "allow", {"path": "shop/cart.py"}), ("coder", "deny", {"path": "lib"}),
                    ("coder", "allow", {"path": "lib", "glob": "!test_*.py"}), ("coder", "deny", {"path": "lib", "glob": "!test_*.py *.py"}),
                    ("coder", "allow", {"path": "lib/a.py"}), ("coder", "deny", {"path": "lib/test_a.py"}), ("coder", "deny", {}),
                    ("coder", "allow", {"glob": "*.{md,txt}", "path": ".tracespec/specs"}), ("coder", "deny", {"glob": "lib/*.py"}),
                    ("coder", "allow", {"path": "shop", "pattern": "tests"}),                   # a word to look for, not a folder
                    ("tester", "allow", {"path": "tests"}), ("tester", "deny", {"path": "shop"}), ("tester", "deny", {"path": "shop/cart.py"}),
                    ("tester", "allow", {"glob": "README.*"}), ("tester", "allow", {"path": ".tracespec/specs"}),
                    ("tester", "deny", {"path": ".tracespec"}), ("tester", "allow", {"path": ".tracespec", "glob": "!review_log.md"})):
                args = {"pattern": "x", **args, **({"path": str(root / args["path"])} if "path" in args else {})}
                self.assertEqual(guard(root, role, "Grep", **args), verdict, (role, args))
            for role in ("coder", "tester"):
                self.assertEqual(guard(root, role, "Glob", pattern="**/*"), "allow")            # names, not contents
                self.assertEqual(guard(root, role, "Read", file_path=str(root / log)), "deny")  # it quotes the other one's work
                self.assertEqual(guard(root, role, "Bash", command=f"cat {log}"), "deny")

    def test_the_reviewer_reads_everything_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            put(root, "tests/t.py", "src/a.py")
            for tool, args in (("Read", {"file_path": str(root / "tests/t.py")}), ("Grep", {"pattern": "x"}), ("Bash", {"command": "git diff"}),
                               ("Bash", {"command": 'python check.py . --review "src/a.py:3: a > b is wrong"'}), ("PowerShell", {"command": "cat src/a.py"}),
                               ("Bash", {"command": "python check.py . --trace src/a.py"}), ("Bash", {"command": "echo x > /tmp/notes"})):
                self.assertEqual(guard(root, "reviewer", tool, **args), "allow", args)
            for tool, args in (("Edit", {"file_path": str(root / "src/a.py")}), ("Write", {"file_path": str(root / "notes.md")}),
                               ("Bash", {"command": "git checkout -- ."}), ("Bash", {"command": "git stash"}), ("Bash", {"command": "sed -i s/a/b/ src/a.py"}),
                               ("Bash", {"command": "python check.py . --settle IR-1 --as fixed --note x"}), ("PowerShell", {"command": "Set-Content a.md x"}),
                               ("Bash", {"command": "python check.py . --approve change --by Kim --words yes"}), ("Bash", {"command": "python check.py . --go"})):
                self.assertEqual(guard(root, "reviewer", tool, **args), "deny", args)

    def test_colocated_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["**/*.test.ts"], "code": ["src/**"]})
            put(root, "src/a.ts", "src/a.test.ts")
            self.assertEqual(guard(root, "coder", "Grep", pattern="x", path=str(root / "src")), "deny")
            self.assertEqual(guard(root, "coder", "Read", file_path=str(root / "src" / "a.test.ts")), "deny")
            self.assertEqual(guard(root, "coder", "Read", file_path=str(root / "src" / "a.ts")), "allow")
            self.assertEqual(guard(root, "tester", "Write", file_path=str(root / "src" / "a.test.ts")), "allow")
            self.assertEqual(guard(root, "tester", "Write", file_path=str(root / "src" / "a.ts")), "deny")


class ResultsTests(unittest.TestCase):
    def test_results_output_and_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            xml = ('<testsuites><testsuite>'
                   '<testcase classname="t.test_cart" name="test_AC1_ok"/>'
                   '<testcase classname="t.test_cart" name="test_AC2_bad"><failure message="assert 1 == 2\nline2">tb</failure></testcase>'
                   '<testcase classname="t.test_cart" name="test_plain"/>'
                   '</testsuite></testsuites>')
            writer = f"open('.tracespec-junit.xml','w').write({xml!r})"
            root = make_project(tmp, layout={"testCmd": [sys.executable, "-c", writer]})
            run = lambda *a: subprocess.run([sys.executable, str(HERE / "results.py"), str(root), *a],  # noqa: E731
                                            capture_output=True, text=True)
            p = run()
            self.assertEqual(p.returncode, 1)
            self.assertIn("PASS  [AC-1] test_cart::test_AC1_ok", p.stdout)
            self.assertIn("FAIL  [AC-2] test_cart::test_AC2_bad -- assert 1 == 2", p.stdout)
            self.assertNotIn("tb", p.stdout.replace("test_AC2_bad", ""))
            self.assertEqual(run("AC-1").returncode, 0)
            p = run("AC-9")
            self.assertEqual(p.returncode, 1)
            self.assertIn("NO TEST for AC-9", p.stdout)

    def test_cannot_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"testCmd": []})
            p = subprocess.run([sys.executable, str(HERE / "results.py"), str(root)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("CANNOT RUN", p.stdout)


class DetectTests(unittest.TestCase):
    def test_detect_python(self):
        import check
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "pyproject.toml").write_text("[project]\nname='x'\n")
            d = check.detect(Path(tmp))
            self.assertEqual(d["stack"], "python")
            self.assertIn("--junitxml=.tracespec-junit.xml", d["testCmd"])

    def test_detect_non_python_presets(self):
        import check

        junit = ".tracespec-junit.xml"
        cases = [
            ("vitest", "package.json", '{"devDependencies":{"vitest":"*"}}',
             ["npx", "vitest", "run", "--reporter=junit", f"--outputFile={junit}"], junit, {}),
            ("jest", "package.json", '{"devDependencies":{"jest":"*"}}',
             ["npx", "jest", "--reporters=jest-junit"], junit,
             {"JEST_JUNIT_OUTPUT_DIR": ".", "JEST_JUNIT_OUTPUT_NAME": junit}),
            ("go", "go.mod", "module sample",
             ["gotestsum", "--junitfile", junit, "./..."], junit, {}),
            ("maven", "pom.xml", "<project/>",
             ["mvn", "-q", "test"], "target/surefire-reports/TEST-*.xml", {}),
        ]
        for name, marker, contents, command, report, env in cases:
            with self.subTest(preset=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / marker).write_text(contents, encoding="utf-8")
                layout = check.detect(root)
                self.assertEqual(layout["testCmd"], command)
                self.assertEqual(layout["junit"], report)
                self.assertEqual(layout["testEnv"], env)

    def test_detect_gradle_with_and_without_wrapper(self):
        import check

        cases = [
            ("linux", None, "gradle"),
            ("linux", "gradlew", "./gradlew"),
            ("win32", "gradlew.bat", "gradlew.bat"),
        ]
        for platform, wrapper, executable in cases:
            with self.subTest(platform=platform, wrapper=wrapper), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                put(root, "build.gradle.kts")
                if wrapper:
                    put(root, wrapper)
                with mock.patch.object(check.sys, "platform", platform):
                    layout = check.detect(root)
                self.assertEqual(layout["testCmd"], [executable, "test"])
                self.assertEqual(layout["junit"], "build/test-results/test/*.xml")

    def test_dotnet_reports_are_read_where_each_test_project_writes_them(self):
        import check
        with tempfile.TemporaryDirectory() as tmp:
            put(Path(tmp), "Shop.sln", "Shop.Tests/Shop.Tests.csproj")
            layout = check.detect(Path(tmp))
            (Path(tmp) / "Shop.Tests" / ".tracespec-junit.xml").write_text("<testsuite/>")
            self.assertEqual([p.name for p in Path(tmp).glob(layout["junit"])], [".tracespec-junit.xml"])

    def test_dotnet_build_output_is_not_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            put(root, "Shop/Shop.csproj", "Shop/Cart.cs", "Shop/obj/Shop.AssemblyInfo.cs", "Shop/bin/x.cs", "lib/bin/tool.cs")
            self.assertEqual(sorted(common.walk_files(root)), ["Shop/Cart.cs", "Shop/Shop.csproj", "lib/bin/tool.cs"])


class RunnableTests(unittest.TestCase):
    """The program of a test command, as Windows can start it."""

    @unittest.skipUnless(os.name == "nt", "only Windows needs the full path")
    def test_a_cmd_file_starts_from_the_path_and_from_the_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, on_path = Path(tmp) / "project", Path(tmp) / "bin"
            root.mkdir(), on_path.mkdir()
            (on_path / "runner1.cmd").write_text("@echo from the path %1\n")
            (root / "wrapper1.bat").write_text("@echo from the project %1\n")
            with mock.patch.dict(os.environ, {"PATH": f"{on_path}{os.pathsep}{os.environ['PATH']}"}):
                for name, said in (("runner1", "from the path x"), ("wrapper1.bat", "from the project x")):
                    p = subprocess.run(common.runnable([name, "x"], root), cwd=root, capture_output=True, text=True)
                    self.assertEqual(p.stdout.strip(), said)

    def test_other_programs_are_left_alone(self):
        for cmd in (["python", "-m", "pytest"], ["no-such-program-xyz"], [], [sys.executable, "x.py"]):
            self.assertEqual(common.runnable(cmd, Path(".")), cmd)


if __name__ == "__main__":
    unittest.main()
