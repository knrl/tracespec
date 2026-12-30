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


def refusal(root: Path, role: str, tool: str, **tool_input) -> str:
    """The reason that the agent reads, or "" when the call is allowed."""
    ev = {"cwd": str(root), "tool_name": tool, "tool_input": tool_input}
    p = subprocess.run([sys.executable, str(HERE / "guard.py"), role], input=json.dumps(ev), capture_output=True, text=True)
    return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if '"deny"' in p.stdout else ""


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


class CopyTests(unittest.TestCase):
    """A copy, a move or an archive of a folder takes the hidden files in it along."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_project(self.tmp.name, layout={"tests": ["**/test_*.py"], "code": ["shop/**"]})
        put(self.root, "shop/cart.py", "shop/test_cart.py", "docs/a.md", "new.py", "a.tar")

    def test_AC14_a_copied_or_archived_folder_with_a_hidden_file(self):
        for role, hidden, commands in (
                ("coder", "shop/test_cart.py", (
                    "cp -r shop /tmp/out", "cp -a shop /tmp/out", "cp -rt /tmp/out shop", "cp -r . /tmp/out", "cp -r sh* /tmp/out",
                    "cd shop && cp -r . /tmp/out", "rsync -a shop /tmp/out", "tar cf - shop", "tar -czf /tmp/x.tgz shop", "zip -r /tmp/x.zip shop",
                    "mv shop /tmp/out")),
                ("tester", "shop/cart.py", ("cp -r . /tmp/out", "cp -r sh* /tmp/out"))):
            for command in commands:
                with self.subTest(command, role=role):
                    self.assertIn(hidden, refusal(self.root, role, "Bash", command=command))

    def test_AC15_the_same_in_powershell(self):
        for command in ("Copy-Item shop C:/out -Recurse", "Copy-Item -Recurse -Destination C:/out -Path shop",
                        "Compress-Archive -Path shop -DestinationPath C:/x.zip", "Move-Item shop C:/out", "robocopy shop C:/out /E", "xcopy shop C:/out /S"):
            with self.subTest(command):
                self.assertIn("shop/test_cart.py", refusal(self.root, "coder", "PowerShell", command=command))

    def test_AC16_a_copy_without_a_hidden_file_is_allowed(self):
        for command in ("cp shop/cart.py /tmp/x", "cp -r docs /tmp/out", "cp new.py shop/", "cp -t shop new.py", "tar xf a.tar -C shop"):
            with self.subTest(command):
                self.assertEqual(refusal(self.root, "coder", "Bash", command=command), "")

    def verdicts(self, tool, *cases, root=None):
        """Each case: the command of the coder, and whether it is refused with the name of the hidden file."""
        wrong = []
        for command, refused in cases:
            reason = refusal(root or self.root, "coder", tool, command=command)
            if ("shop/test_cart.py" not in reason) if refused else reason:
                wrong.append((command, reason))
        self.assertEqual(wrong, [])

    def test_AC14_a_list_in_braces(self):
        self.verdicts("Bash", ("cp -r {shop,docs} /tmp/out", True), ("tar cf - {docs,shop}", True), ("cat shop/{cart,test_cart}.py", True),
                      ("cp -r {docs,new.py} /tmp/out", False))

    def test_AC16_the_text_of_a_heredoc_is_no_list_in_braces(self):
        rows = ",".join('{"id":%d,"name":"n%d"}' % (i, i) for i in range(40))
        cases = [(f"cat > data.json <<{mark}\n[{rows}]\nEOF", False) for mark in ("\\EOF", "'EOF'", '"EOF"', "EOF", "-\\EOF")]
        self.verdicts("Bash", *cases, ("cat <<\\EOF\ntext\nEOF\ncp -r shop /tmp/out", True))

    def test_AC16_a_word_that_is_too_long_for_a_file_name(self):
        name = "a" * 300                                         # Linux raises an error where it looks for such a file
        self.verdicts("Bash", (f"echo {name}", False), (f"touch {name}", False), (f"cp new.py {name}", False), (f"cp {name} docs", False),
                      (f"git rm {name}", False), (f"echo {name}; cp -r shop /tmp/out", True))

    def test_AC14_braces_that_take_too_long_to_check_are_refused(self):
        def names(n):
            return "{" + ",".join(f"f{i}" for i in range(n)) + "}"

        for command in (f"touch {names(1900)}", f"touch {names(300)} {names(300)}", "touch " + "{" * 5000, "touch " + " ".join(["{" * 300] * 3)):
            self.assertIn("in braces", refusal(self.root, "coder", "Bash", command=command), command[:40])
        many = " ".join(f"f{i}" for i in range(600))
        quoted = "echo '" + "{a,b}" * 600 + "'"
        self.verdicts("Bash", (f"touch {names(100)}", False), (f"touch {many}", False), (quoted, False))

    def test_AC14_the_folder_around_the_project(self):
        inner = self.root / "around" / "project"
        inner.mkdir(parents=True)
        make_project(str(inner), layout={"tests": ["**/test_*.py"], "code": ["shop/**"]})
        put(inner, "shop/cart.py", "shop/test_cart.py")
        self.verdicts("Bash", ("cp -r .. /tmp/out", True), root=inner)          # inside another project
        self.verdicts("Bash", ("cp -r .. /tmp/out", True))                      # around it is no project

    def test_AC14_AC16_a_cd_in_brackets_ends_with_them(self):
        self.verdicts("Bash", ("(cd docs && ls); cp -r shop /tmp/out", True), ("(cd shop && ls); cp -r docs /tmp/out", False))

    def test_AC15_backslashes_and_another_name(self):
        self.verdicts("PowerShell", ("Copy-Item .\\shop C:\\out -Recurse", True), ("Rename-Item shop lib", True), ("ren shop lib", True),
                      ("Rename-Item -NewName lib shop", True), ("Copy-Item `\n  shop C:/out -Recurse", True))

    def test_AC17_the_three_agents_have_the_same_tools(self):
        lines = {}
        for name in ("test-writer", "coder", "reviewer"):
            text = (HERE.parent / "templates" / "agents" / f"tracespec-{name}.md").read_text(encoding="utf-8")
            [lines[name]] = [line for line in text.splitlines() if line.startswith("tools:")]
        self.assertEqual(lines["reviewer"], lines["coder"])
        self.assertEqual(lines["test-writer"], lines["coder"])
        names = lines["coder"].removeprefix("tools:").replace(",", " ").split()
        self.assertEqual(sorted(names), ["Bash", "Edit", "Glob", "Grep", "PowerShell", "Read", "Write"])

    def test_AC18_the_reviewer_runs_git_in_a_folder_with_a_command_word_in_its_name(self):
        for folder in ('"/home/me/my merge tool"', "'C:/work/add on/tag 2'", '"/x/pull request"'):
            for tool in ("Bash", "PowerShell"):
                with self.subTest(folder, tool=tool):
                    self.assertEqual(refusal(self.root, "reviewer", tool, command=f"git -C {folder} diff HEAD -- ./new.py"), "")
                    for write in ("commit -m x", "add .", "checkout -- new.py", "stash"):
                        self.assertNotEqual(refusal(self.root, "reviewer", tool, command=f"git -C {folder} {write}"), "", write)
        # the text `git -C ` inside another string or a comment must not hide what follows it
        quote = '"'
        cases = [("Bash", 'bash -c "git commit -m x"'), ("Bash", 'git -c user.name="a b" commit -m x'),
                 ("Bash", 'grep -rn "git -C " . && git commit -am "wip"'),
                 ("Bash", "grep -rn 'git -C ' . ; git checkout -- new.py ; echo 'x'"),
                 ("Bash", f"echo 'git -C {quote}'; git commit -m x; echo '{quote}'"),
                 ("Bash", f"git log --grep='git -C {quote}' -1; git stash; echo {quote}"),
                 ("Bash", f"# check git -C {quote}\ngit reset --hard\n# {quote}"),
                 ("Bash", f"cat <<EOF\ngit -C {quote}\nEOF\ngit commit -m x\necho {quote}"),
                 ("PowerShell", f"Select-String 'git -C {quote}' tools/guard.py; git commit -am {quote}x{quote}"),
                 ("PowerShell", 'git -C "C:\\x\\" status; git commit -m "a"'),
                 # quotes that a shell pairs differently: curly quotes and an escape in PowerShell, $'...' and a heredoc in Bash
                 ("PowerShell", f"git -C {quote}a\u201d; git commit -m x; echo \u201cb{quote}"),
                 ("PowerShell", "git -C 'a\u2019; git commit -m x; echo \u2018b'"),
                 ("PowerShell", f"echo {quote}`{quote} git -C {quote}; git commit -m x; echo {quote}`{quote}{quote}"),
                 ("PowerShell", f"<#\ngit -C {quote} #> git commit -m x; echo {quote}{quote}"),
                 ("Bash", f"echo $'\\' git -C '; git commit -m x; echo ''"),
                 ("Bash", f"cat <<EOF\n{quote}\nEOF\necho {quote} git -C {quote}; git commit -m x; echo {quote}{quote}")]
        cases.append(("PowerShell", f"git -C\n{quote}git commit -m x{quote} | iex"))          # a new line ends the command
        for tool, command in cases:
            with self.subTest(command):
                self.assertNotEqual(refusal(self.root, "reviewer", tool, command=command), "", command)

    def test_AC18_the_reviewer_still_changes_no_file(self):
        cart = str(self.root / "shop/cart.py")
        for tool, args in (("Edit", {"file_path": cart, "old_string": "x", "new_string": "y"}), ("Write", {"file_path": cart, "content": "y"}),
                           ("MultiEdit", {"file_path": cart, "edits": [{"old_string": "x", "new_string": "y"}]}),
                           ("NotebookEdit", {"notebook_path": cart, "new_source": "y"}), ("Bash", {"command": "echo x > shop/cart.py"})):
            self.assertEqual(guard(self.root, "reviewer", tool, **args), "deny", tool)
        for name in ("shop/cart.py", "shop/test_cart.py"):
            self.assertEqual(guard(self.root, "reviewer", "Read", file_path=str(self.root / name)), "allow", name)


class ResultsTests(unittest.TestCase):
    def test_AC52_results_output_and_exit(self):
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
            self.assertNotRegex(p.stdout, r"(?m)^\s*PASS")
            self.assertIn("FAIL  [AC-2] test_cart::test_AC2_bad -- assert 1 == 2", p.stdout)
            self.assertIn("2 passed, 1 failed, 0 error, 0 skipped", p.stdout)
            self.assertNotIn("tb", p.stdout.replace("test_AC2_bad", ""))
            p = run("AC-1")
            self.assertEqual(p.returncode, 0)
            self.assertIn("PASS  [AC-1] test_cart::test_AC1_ok", p.stdout)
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
    def test_init_lists_recognised_direct_subfolders_when_root_is_unknown(self):
        import check

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            backend = root / "backend"
            backend.mkdir()
            (backend / "pyproject.toml").write_text(
                "[project]\nname='backend'\n", encoding="utf-8"
            )

            frontend = root / "frontend"
            frontend.mkdir()
            (frontend / "package.json").write_text(
                '{"devDependencies":{"vitest":"*"}}', encoding="utf-8"
            )

            with mock.patch("builtins.print") as printed:
                result = check.cmd_init(root)

            output = "\n".join(call.args[0] for call in printed.call_args_list)

            self.assertEqual(result, 0)
            self.assertIn("backend: python", output)
            self.assertIn("frontend: node (vitest)", output)
            self.assertIn("delete this .tracespec.json and run `check.py <subfolder> --init`", output)
            self.assertIn("one test command for the whole repository", output)

            state = json.loads(
                (root / common.STATE).read_text(encoding="utf-8")
            )
            self.assertEqual(state["layout"]["tests"], [])
            self.assertEqual(state["layout"]["code"], [])
            self.assertEqual(state["layout"]["testCmd"], [])
            # the advice works as printed: while the root file exists, --init in a subfolder is refused
            (root / common.STATE).unlink()
            with mock.patch("builtins.print"):
                self.assertEqual(check.cmd_init(backend), 0)

    def test_init_keeps_unknown_guidance_when_no_subfolders_are_recognised(self):
        import check

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            (docs / "README.md").write_text("Documentation", encoding="utf-8")

            with mock.patch("builtins.print") as printed:
                result = check.cmd_init(root)

            output = "\n".join(call.args[0] for call in printed.call_args_list)

            self.assertEqual(result, 0)
            self.assertIn("The stack was not recognised", output)
            self.assertNotIn("Recognised subfolders:", output)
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
