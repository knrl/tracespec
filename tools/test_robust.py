"""Tests of how the tools behave when their input is wrong: bad state files, bad arguments, damaged caches and ledgers.
Run: python -m unittest test_robust   (from the tools folder)"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import common  # noqa: E402
import current  # noqa: E402
import guard as guard_module  # noqa: E402
import ledger  # noqa: E402
import results  # noqa: E402
import store  # noqa: E402
from test_flow import DELTA_1, TASKS_OPEN, Env  # noqa: E402

CHECK = HERE / "check.py"


def check(root: Path | str, *args: str):
    p = subprocess.run([sys.executable, str(CHECK), str(root), *args], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def project(tmp: str, state: str | None = None) -> Path:
    root = Path(tmp)
    (root / common.STATE).write_text(state if state is not None else json.dumps({"process": "tracespec", "changes": {}}))
    return root


class StateFileTests(unittest.TestCase):
    def test_a_corrupt_state_file_is_an_error_and_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, '{"process": "tracespec", "chan')
            for args in (("--list",), ("--gate", "2"), ("--baseline",)):
                rc, out = check(root, *args)
                self.assertEqual(rc, 2, out)
                self.assertIn("not valid JSON", out)
            self.assertEqual((root / common.STATE).read_text(), '{"process": "tracespec", "chan')

    def test_a_state_file_that_is_not_an_object_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = check(project(tmp, "[]"), "--list")
            self.assertEqual(rc, 2, out)
            self.assertIn("JSON object", out)
            self.assertNotIn("Traceback", out)

    def test_a_valid_state_file_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = check(project(tmp), "--list")
            self.assertEqual(rc, 0, out)
            self.assertIn("No changes", out)

    def test_atomic_write_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "x.json"
            common.write_atomic(target, '{"a": 1}\n')
            common.write_atomic(target, '{"a": 2}\n')
            self.assertEqual(json.loads(target.read_text()), {"a": 2})
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["x.json"])


class ArgumentTests(unittest.TestCase):
    def test_help_prints_the_usage_without_a_project(self):
        for flag in ("--help", "-h"):
            rc, out = check(".", flag)
            self.assertEqual(rc, 0, out)
            self.assertIn("Mechanical checks", out)

    def test_version_works_anywhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = check(project(tmp), "--version")
            self.assertEqual(rc, 0)
            self.assertEqual(out.strip(), (HERE.parent / "VERSION").read_text().strip())

    def test_an_unknown_flag_is_refused_not_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = check(project(tmp), "--audt")
            self.assertEqual(rc, 2, out)
            self.assertIn("unknown option --audt", out)

    def test_a_bad_number_is_a_message_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            for args in (("--gate", "abc"), ("--gate",), ("--gate", "9"), ("--gate", "--run"), ("--trace", "x", "--depth", "x")):
                rc, out = check(root, *args)
                self.assertEqual(rc, 2, (args, out))
                self.assertNotIn("Traceback", out)
                self.assertIn("needs a whole number", out)

    def test_the_project_folder_must_come_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = subprocess.run([sys.executable, str(CHECK), "--gate", "4", tmp], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("project folder comes first", p.stdout)

    def test_every_flag_the_tool_reads_is_known(self):
        import re
        source = (HERE / "check.py").read_text(encoding="utf-8")
        used = set(re.findall(r'(?:"|\()(--[a-z][a-z-]+)"', source)) - {"--junitfile", "--logger"}
        import check as check_module
        self.assertEqual(sorted(used - check_module.KNOWN_FLAGS), [])


class DamagedFileTests(unittest.TestCase):
    def test_a_damaged_cache_is_rebuilt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = store.cache_path(root)
            path.parent.mkdir(parents=True)
            path.write_text("this is not a database")
            with store.cache(root) as conn:
                conn.execute("SELECT count(*) FROM filecache").fetchone()
            self.assertGreater(path.stat().st_size, 0)

    def test_a_ledger_that_is_not_what_it_should_be_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cap = ledger.cap_path(root, "checkout")
            cap.mkdir(parents=True)
            for content in (b"5\n", b"\xff\xfe\n", b"[1]\n"):
                (cap / "history.jsonl").write_bytes(content)
                problems = ledger.verify_ledger(root, "checkout", "x")
                self.assertEqual(len(problems), 1, content)


class CoverageTests(unittest.TestCase):
    def test_one_failing_test_uncovers_a_criterion_that_another_test_passes(self):
        cases = [{"name": "a::test_AC1_ok", "status": "pass", "ids": ["AC-1"]},
                 {"name": "a::test_AC1_bad", "status": "fail", "ids": ["AC-1"]},
                 {"name": "a::test_AC2", "status": "pass", "ids": ["AC-2"]}]
        self.assertEqual(ledger.passing_ids({}, cases), {"AC-2"})

    def test_a_known_failing_test_does_not_uncover(self):
        cases = [{"name": "a::test_AC1_ok", "status": "pass", "ids": ["AC-1"]},
                 {"name": "a::test_AC1_old", "status": "fail", "ids": ["AC-1"]}]
        self.assertEqual(ledger.passing_ids({"knownFailing": ["a::test_AC1_old"]}, cases), {"AC-1"})


    def test_every_command_judges_a_known_failing_test_the_same_way(self):
        cases = [("test_AC1_a", "pass"), ("test_AC1_old", "fail"), ("test_AC2_b", "pass")]
        for known in (["test_cart::test_AC1_old"], ["t.test_cart::test_AC1_old"], []):       # the short name, the full name, not listed
            with self.subTest(known), tempfile.TemporaryDirectory() as tmp:
                env = Env(tmp, cases)
                env.state["layout"]["knownFailing"] = known
                env.save()
                env.add_change("add-cart", DELTA_1, TASKS_OPEN)
                self.assertEqual(env.approve()[0], 0)
                env.run("--task-start", "T-2")
                done = env.run("--task-done", "T-2")[0]
                codes = env.codes(4)
                self.assertEqual(done, 0 if known else 1)
                self.assertEqual("TEST004" in codes, not known)
                self.assertEqual("TEST003" in codes, not known)
                self.assertEqual(current.run_state(env.root)["AC-1"]["status"], "PASS" if known else "FAIL")

    def test_a_criterion_with_only_a_known_failing_test_is_not_covered(self):
        cases = [{"name": "a::test_AC1_old", "status": "fail", "ids": ["AC-1"]}]
        self.assertEqual(common.criterion_result(cases, ["a::test_AC1_old"]), "FAIL")


class TestNameTests(unittest.TestCase):
    XML = ('<testsuite><testcase classname="pkg_a.test_x" name="test_ok"/>{}<testcase classname="pkg_a.test_y" name="test_ok"/>'
           '</testsuite>')
    SECOND = '<testcase classname="pkg_b.test_x" name="test_ok"/>'

    def names(self, xml):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "j.xml"
            f.write_text(xml)
            return [c["name"] for c in results.parse_junit([f])]

    def test_a_name_is_short_unless_two_tests_share_it(self):
        self.assertEqual(self.names(self.XML.format("")), ["test_x::test_ok", "test_y::test_ok"])
        self.assertEqual(self.names(self.XML.format(self.SECOND)),
                         ["pkg_a.test_x::test_ok", "pkg_b.test_x::test_ok", "test_y::test_ok"])

    def test_a_new_test_cannot_hide_behind_an_old_one_with_the_same_short_name(self):
        write = lambda xml: [sys.executable, "-c", f"open('.tracespec-junit.xml','w').write({xml!r})"]  # noqa: E731
        for old_format in (False, True):
            with self.subTest(old_format=old_format), tempfile.TemporaryDirectory() as tmp:
                env = Env(tmp)
                env.add_change("add-cart", DELTA_1, TASKS_OPEN)
                self.assertEqual(env.approve()[0], 0)
                env.reload()
                env.state["layout"]["testCmd"] = write(self.XML.format(""))
                env.save()
                self.assertEqual(env.run("--baseline")[0], 0)
                if old_format:                                         # recorded by an older version: short names only
                    f = env.root / ".tracespec/changes/add-cart/baseline.json"
                    f.write_text(json.dumps({"tests": ["test_x::test_ok", "test_y::test_ok"], "dirty": []}))
                self.assertNotIn("TEST005", env.codes(3))
                env.reload()
                env.state["layout"]["testCmd"] = write(self.XML.format(self.SECOND))
                env.save()
                out = env.run("--gate", "3")[1]
                if not old_format:                                     # an old baseline cannot tell them apart; it must not blame the old test
                    self.assertIn("TEST005 error [agent] new test 'pkg_b.test_x::test_ok'", out)
                self.assertNotIn("new test 'pkg_a", out)


class TestRunnerTests(unittest.TestCase):
    def test_the_error_output_of_a_broken_test_command_is_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            layout = common.layout_of(None)[0]
            layout["testCmd"] = [sys.executable, "-c", "import sys; sys.stderr.write('A' + 'BC')"]
            cases, err = results.run_tests(Path(tmp), layout, verbose=True)
            self.assertEqual(cases, [])
            self.assertIn("ABC", err)
            _, quiet = results.run_tests(Path(tmp), layout)           # the build agents never get it: it can hold test text
            self.assertNotIn("ABC", quiet)

    def test_the_junit_report_is_removed_after_it_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            layout = common.layout_of(None)[0]
            xml = ('<testsuite><testcase classname="t" name="test_AC1_x"><failure message="m">E assert secret</failure>'
                   '</testcase></testsuite>')
            layout["testCmd"] = [sys.executable, "-c", f"open({layout['junit']!r}, 'w').write({xml!r})"]
            cases, err = results.run_tests(Path(tmp), layout)
            self.assertIsNone(err)
            self.assertEqual(len(cases), 1)
            self.assertFalse((Path(tmp) / layout["junit"]).exists())


class GuardTests(unittest.TestCase):
    def test_shell_detours_and_unprefixed_layouts_are_caught(self):
        from test_basics import guard, make_project
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            for cmd in ("cat TESTS/test_cart.py", "cat <tests/test_cart.py", "cat tests|head", "cat src/../tests/t.py"):
                self.assertEqual(guard(root, "coder", "Bash", command=cmd), "deny", cmd)
            self.assertEqual(guard(root, "coder", "Bash", command="cat src/a.py"), "allow")
        with tempfile.TemporaryDirectory() as tmp:                 # no folder prefix in the layout: the name check sees nothing
            root = make_project(tmp, layout={"tests": ["**/test_*.py"], "code": ["src/**"]})
            self.assertEqual(guard(root, "coder", "Bash", command="cat shop/test_cart.py"), "deny")
            self.assertEqual(guard(root, "coder", "Bash", command="cat shop/cart.py"), "allow")

    def test_git_commands_that_print_contents_are_refused(self):
        from test_basics import guard, make_project
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            for cmd in ("git diff", "git grep AC1", "git log -p -1", "git show HEAD", "git stash", "git checkout -- ."):
                self.assertEqual(guard(root, "coder", "Bash", command=cmd), "deny", cmd)
                self.assertEqual(guard(root, "tester", "Bash", command=cmd), "deny", cmd)
            for cmd in ("git status -s", "git log --oneline -3", "git add src/a.py"):
                self.assertEqual(guard(root, "coder", "Bash", command=cmd), "allow", cmd)

    def test_search_patterns_cannot_climb_out(self):
        from test_basics import guard, make_project
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            self.assertEqual(guard(root, "coder", "Glob", pattern="../tests/*.py", path=str(root / "docs")), "deny")
            self.assertEqual(guard(root, "coder", "Glob", pattern="/etc/*", path=str(root / "docs")), "deny")
            self.assertEqual(guard(root, "coder", "Grep", pattern="a..b", path=str(root / "docs")), "allow")   # text, not a path

    def test_a_malformed_event_is_refused_not_waved_through(self):
        for stdin in ("not json", '{"tool_name": "Bash", "tool_input": ["x"]}', "[1]"):
            p = subprocess.run([sys.executable, str(HERE / "guard.py"), "coder"], input=stdin, capture_output=True, text=True)
            self.assertIn('"deny"', p.stdout, stdin)


    def test_a_state_file_the_guard_cannot_read_stops_every_call(self):
        from test_basics import guard, make_project
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(tmp, layout={"tests": ["tests/**"], "code": ["src/**"]})
            self.assertEqual(guard(root, "coder", "Read", file_path=str(root / "src" / "a.py")), "allow")
            (root / common.STATE).write_text('{"layout": <<<<<<< HEAD')
            for role in ("coder", "tester"):
                self.assertEqual(guard(root, role, "Read", file_path=str(root / "tests" / "t.py")), "deny")
                self.assertEqual(guard(root, role, "Grep", pattern="x", path=str(root / "src")), "deny")
                self.assertEqual(guard(root, role, "Bash", command="cat notes.txt"), "deny")

    def test_shell_commands_that_write_have_the_limits_of_the_write_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for folder in ("tests", "src", "docs/features", ".tracespec/specs/cap"):
                (root / folder).mkdir(parents=True)
            for name in ("tests/t.py", "src/a.py", "README.md", ".tracespec/specs/cap/spec.md"):
                (root / name).write_text("x\n")
            (root / common.STATE).write_text(json.dumps({"layout": {"tests": ["tests/**"], "code": ["src/**"]}}))
            spec = ".tracespec/specs/cap/spec.md"
            refused = {
                "coder": ["echo x > .tracespec.json", "echo x >>.tracespec.json", "ls &> docs/features/a.md", "ls | tee docs/features/a.md",
                          f"sed -i s/x/y/ {spec}", f"sed -i -e s/x/y/ {spec}", f"perl -pi -e s/x/y/ {spec}", "cp README.md docs/features/",
                          f"mv {spec} src/x.md", "rm -rf .tracespec", "rm -rf docs", f"git rm {spec}", "true && A=1 rm .tracespec.json",
                          "cat > .tracespec.json <<'EOF'\n{}\nEOF", 'echo x > "docs/features/a b.md"',
                          "cd docs && echo x > features/a.md", f'cd "{root.as_posix()}" && echo x > .tracespec.json'],
                "tester": ["echo x > README.md", "touch notes.txt", "rm README.md", "sed -i s/x/y/ README.md", "echo x > .tracespec.json"]}
            allowed = {
                "coder": [f"cat {spec}", f"cat {spec} 2>/dev/null", f"cat {spec} > /dev/null 2>&1", f"cp {spec} src/copy.md",
                          f"sed -n 1,5p {spec}", "echo 'x > .tracespec.json'", "echo x > src/b.py && rm src/b.py", "rm -rf build",
                          "cat > src/c.py <<EOF\nif a > .tracespec: pass\nEOF"],
                "tester": ["cat > tests/n.py <<'EOF'\nassert 3 > 2\nEOF", "sed -i 's/a/b/' tests/t.py", "sed -i '' s/a/b/ tests/t.py",
                           "mkdir -p tests/unit && touch tests/unit/t.py", "cat README.md 2>$null", 'python -c "print(3 > 2)"']}
            layout = common.layout_of(root)[0]
            for expected, commands in ((True, refused), (False, allowed)):
                for role, cmds in commands.items():
                    rules = guard_module.Rules(role, root, root)
                    for cmd in cmds:
                        paths = [guard_module.locate(root, p) for p in guard_module.written_paths(cmd, root)]
                        reasons = [rules.shell_write_denied(rel) for where, rel in paths if where is not None]
                        self.assertEqual(any(reasons), expected, f"{role}: {cmd} -> {paths} {layout['protected']}")
            from test_basics import guard                               # and the hook itself uses it
            self.assertEqual(guard(root, "coder", "Bash", command=refused["coder"][0]), "deny")
            self.assertEqual(guard(root, "coder", "Bash", command=allowed["coder"][0]), "allow")


class DocumentTests(unittest.TestCase):
    def test_a_document_that_is_not_utf8_is_named_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Env(tmp)
            d = env.add_change("add-cart", DELTA_1, TASKS_OPEN)
            good = (d / "proposal.md").read_text()
            (d / "proposal.md").write_bytes(good.replace("The goal", "caf\u00e9").encode("latin-1"))
            rc, out = env.run("--gate", "2")
            self.assertEqual(rc, 2)
            self.assertIn("proposal.md is not valid UTF-8", out)
            (d / "proposal.md").write_bytes(good.replace("The goal", "caf\u00e9").encode("utf-8"))
            self.assertEqual(env.run("--gate", "2")[0], 0)

    def test_a_living_spec_that_is_not_utf8_is_named_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Env(tmp)
            self.assertEqual(env.finish_change_1()[0], 0)
            env.spec_path().write_bytes(b"\xff\xfe# Capability")
            rc, out = env.run("--audit", "--no-run")
            self.assertEqual(rc, 2)
            self.assertIn("spec.md is not valid UTF-8", out)


class StoreTests(unittest.TestCase):
    def test_a_baseline_under_a_path_with_special_characters_is_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "c#proj 100%"
            root.mkdir()
            store.write_baseline(root, "cap", {"FR-1": ("rule", "x", "h")}, set(), {"changes": []})
            self.assertIn("FR-1", store.read_baseline(root, "cap")["nodes"])

    def test_a_locked_cache_is_not_deleted(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with store.cache(root):
                pass
            path = store.cache_path(root)
            holder = sqlite3.connect(path)
            holder.execute("BEGIN EXCLUSIVE")
            store.CACHE_TIMEOUT = 0.2
            try:
                with self.assertRaises(sqlite3.OperationalError):
                    with store.cache(root):
                        pass
                self.assertTrue(path.exists())
            finally:
                store.CACHE_TIMEOUT = 30
                holder.close()


class GitPathTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_changed_files_are_relative_to_the_project_and_skip_outside_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "-C", tmp, "init", "-q"], check=True, capture_output=True)
            (repo / "sub" / "shop").mkdir(parents=True)
            (repo / "other").mkdir()
            (repo / "sub" / "shop" / "new.py").write_text("x = 1\n")
            (repo / "sub" / "shop" / "café.py").write_text("y = 1\n")
            (repo / "other" / "f.txt").write_text("z\n")
            self.assertEqual(sorted(ledger.changed_files(repo / "sub")), ["shop/café.py", "shop/new.py"])

    def test_code_in_a_folder_named_bin_below_the_root_is_seen(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bin").mkdir()
            (root / "bin" / "build.py").write_text("x = 1\n")
            (root / "src" / "bin").mkdir(parents=True)
            (root / "src" / "bin" / "main.py").write_text("x = 1\n")
            self.assertEqual(sorted(common.walk_files(root)), ["src/bin/main.py"])


if __name__ == "__main__":
    unittest.main()
