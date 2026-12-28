"""Tests of what --go hands over before the review: the overview of a small change, and the files and the diff in each brief.
Run: python -m unittest test_brief   (from the tools folder)"""
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_basics  # noqa: E402
import test_flow  # noqa: E402
import test_go  # noqa: E402
import test_kit  # noqa: E402

GOAL = "Shoppers who buy a lot at once pay less for it"
D_1 = "| D-1 | One pure function | the cart has no other place for prices | Q-1 |\n"
FR_3 = "| FR-3 | Orders over 100 get 10% off | Q-1 |\n"
AC_3 = "| AC-3 | FR-3 | total([150]) is 120 | Q-1 |\n"
READ = "Read, all in one message:"
DOCUMENTS = [f".tracespec/changes/add-discount/{name}" for name in ("proposal.md", "design.md", "tasks.md", "specs/checkout/spec.md")] \
    + [".tracespec/specs/checkout/spec.md"]


class BriefCase(test_go.GoCase):
    """Change S with other documents."""

    def edit(self, path, old, new):
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new))

    def documents(self, goal=GOAL, rules=2, decisions=1, areas=("shop/cart.py",), **kw):
        """`rules`: how many rules it adds or changes. FR-1 is changed and FR-3 is added; the others are added too."""
        d = self.start(**kw)
        self.edit(d / "proposal.md", "The goal", goal)
        self.edit(d / "design.md", "| D-1 | Pure function | style | Q-1 |\n",
                  D_1 + "".join(f"| D-{n} | Choice number {n} | it is the plainest one | Q-1 |\n" for n in range(2, decisions + 1)))
        self.edit(d / "design.md", "| shop/cart.py | changed | total |\n", "".join(f"| {path} | changed | total |\n" for path in areas))
        more = range(4, rules + 2)
        self.edit(d / "specs/checkout/spec.md", FR_3, FR_3 + "".join(f"| FR-{n} | An order of {n}000 has the discount | Q-1 |\n" for n in more))
        self.edit(d / "specs/checkout/spec.md", AC_3, AC_3 + "".join(f"| AC-{n} | FR-{n} | total([{n}000]) is {n * 800} | Q-1 |\n" for n in more))
        served = "".join(f", D-{n}" for n in range(2, decisions + 1)) + "".join(f", FR-{n}, AC-{n}" for n in more)
        self.edit(d / "tasks.md", "(serves D-1", "(serves D-1" + served)
        self.tests = test_go.TESTS + "".join(f"\n\ndef test_AC{n}_large():\n    assert total([{n}000]) == {n * 800}\n" for n in more)
        return d

    def review(self, files=None):
        """Approve the documents, write the tests, the code and these files, and go on to the review."""
        self.approve()
        self.env.write("tests/test_cart.py", self.tests)
        self.go()
        for rel, text in {"shop/cart.py": test_go.RIGHT, **(files or {})}.items():
            self.env.write(rel, text)
        out = self.go()
        self.assertIn("NEXT: the independent review", out)
        return out

    def line(self, start, out):
        """What stands after the one line that starts like this."""
        found = [line.strip()[len(start):].strip() for line in out.splitlines() if line.strip().startswith(start)]
        self.assertEqual(len(found), 1, (start, out))
        return found[0]


class OverviewTests(BriefCase):
    def setUp(self):
        super().setUp()
        self.page = self.env.overview_path("add-discount")

    def written(self, **kw):
        """A small change at the review, with the page that the tool wrote."""
        d = self.documents(**kw)
        self.review()
        self.assertIn(GOAL, self.page.read_text(encoding="utf-8"))
        return d

    def amend(self, d):
        """Another text of D-1, recorded, and on to the review again."""
        self.edit(d / "design.md", "One pure function", "One small function")
        self.go("--amend", "--note", "a better name for D-1")

    def test_AC36_the_page_of_a_small_change_is_written(self):
        self.documents()
        out = self.review()
        text = self.page.read_text(encoding="utf-8")
        for part in (GOAL, "One pure function", "the cart has no other place for prices", "shop/cart.py", "approved proposal"):
            self.assertIn(part, text)
        self.assertNotRegex(text, r"\b(FR|AC|D|G|Q)-\d")
        self.assertEqual([code for code in self.env.codes(5) if code.startswith("OVERVIEW")], [])
        self.assertNotIn("write docs/features/", out.split("NEXT: ")[1])

    def test_AC37_three_rules_and_three_decisions_are_still_small(self):
        self.written(rules=3, decisions=3)

    def no_page(self, **kw):
        self.documents(**kw)
        step = self.review().split("NEXT: ")[1]
        self.assertFalse(self.page.exists())
        for text in ("docs/features/add-discount.md", "## Purpose", "## Design", "## Key components", "Component | Path | Responsibility"):
            self.assertIn(text, step)

    def test_AC37_no_page_for_four_rules(self):
        self.no_page(rules=4)

    def test_AC37_no_page_for_four_decisions(self):
        self.no_page(decisions=4)

    def test_AC37_no_page_when_the_goal_says_too_little(self):
        self.no_page(goal="The goal")

    def test_AC38_the_page_follows_the_documents(self):
        d = self.written()
        self.amend(d)
        text = self.page.read_text(encoding="utf-8")
        self.assertIn("One small function", text)
        self.assertNotIn("One pure function", text)

    def test_AC38_an_edited_page_stays_as_it_is(self):
        d = self.written()
        mine = self.page.read_bytes() + b"\nWe asked the shop first.\n"
        self.page.write_bytes(mine)
        self.amend(d)
        self.assertEqual(self.page.read_bytes(), mine)

    def test_AC39_a_page_that_nobody_can_place_stays_as_it_is(self):
        d = self.written()
        before = self.page.read_bytes()
        shutil.rmtree(self.env.root / ".tracespec/cache")
        self.amend(d)
        self.assertEqual(self.page.read_bytes(), before)

    def test_AC40_the_components_are_the_code_files_that_exist(self):
        self.written(areas=("shop/cart.py", "shop/old.py", "tests/test_cart.py"))
        text = self.page.read_text(encoding="utf-8")
        self.assertIn("shop/cart.py", text)
        self.assertNotIn("shop/old.py", text)
        self.assertNotIn("tests/test_cart.py", text)

    def test_AC41_the_skeleton_by_hand(self):
        self.documents(decisions=4)
        self.approve()
        self.assertFalse(self.page.exists())
        self.assertEqual(self.env.run("--overview")[0], 0)
        text = self.page.read_text(encoding="utf-8")
        for heading in ("## Purpose", "## Design", "## Key components"):
            self.assertIn(heading, text)
        self.page.write_bytes(b"# Ours\n")
        self.env.run("--overview")
        self.assertEqual(self.page.read_bytes(), b"# Ours\n")


class FilesTests(BriefCase):
    def test_AC42_the_first_brief_of_the_coder_names_the_code(self):
        self.documents(areas=("shop/cart.py", "shop/new.py", "tests/test_cart.py"),
                       tasks="- [ ] T-1 Skeleton (serves D-1)\n- [ ] T-2 Discount (serves FR-1, FR-3, AC-1, AC-3, FR-2, AC-2, needs T-1)\n")
        out = self.approve()
        self.assertIn("start the agent tracespec-coder", out)
        read = self.line(READ, out)
        for path in ["shop/cart.py", *DOCUMENTS]:
            self.assertIn(path, read)
        self.assertNotIn("shop/new.py", read)
        self.assertNotIn("tests/test_cart.py", read)

        self.env.write("shop/cart.py", test_kit.CART + "\n\ndef later():\n    pass\n")
        self.go()
        self.env.write("tests/test_cart.py", self.tests)
        out = self.go()
        self.assertIn("NEXT: T-2", out)
        read = self.line(READ, out)
        for path in DOCUMENTS:
            self.assertIn(path, read)
        self.assertNotIn("shop/cart.py", read)

    def test_AC43_the_brief_of_the_test_writer_names_the_tests(self):
        self.documents()
        out = self.approve()
        self.assertIn("start the agent tracespec-test-writer", out)
        read = self.line(READ, out)
        self.assertIn("tests/test_cart.py", read)
        self.assertNotIn("shop/cart.py", read)

    def writer_reads(self, operation, row):
        """The line of the test writer's brief, for a change with only this criterion."""
        number = row.split()[1]
        d = self.start(tasks=f"- [ ] T-1 Discount (serves D-1, {number})\n")
        (d / "specs/checkout/spec.md").write_text(f"# Delta: checkout\n## {operation}\n### Criteria\n| ID | Covers | Given / When / Then | Source |\n"
                                                  f"|---|---|---|---|\n{row}\n")
        out = self.approve()
        self.assertIn("start the agent tracespec-test-writer", out)
        return self.line(READ, out)

    def test_AC43_a_criterion_that_is_only_added_names_the_tests_of_the_capability(self):
        self.env.write("tests/test_plain.py", "def test_plain():\n    pass\n")
        read = self.writer_reads("ADDED", "| AC-3 | FR-1 | total([]) is 0 | Q-1 |")
        self.assertIn("tests/test_cart.py", read)
        self.assertNotIn("tests/test_plain.py", read)

    def test_AC43_a_changed_criterion_names_only_the_file_with_its_test(self):
        first, second = test_kit.STRONG.split("\n\n\ndef test_AC2")
        self.env.write("tests/test_cart.py", first + "\n")
        self.env.write("tests/test_other.py", "from shop.cart import total\n\n\ndef test_AC2" + second)
        read = self.writer_reads("MODIFIED", "| AC-1 | FR-1 | total([1,2]) is 3 with no discount | Q-1 |")
        self.assertIn("tests/test_cart.py", read)
        self.assertNotIn("tests/test_other.py", read)

    def coder_reads(self, count):
        """The line of the first brief of the coder, and which of so many code files it names."""
        areas = ["shop/cart.py", *(f"shop/f{n:02}.py" for n in range(1, count))]
        for rel in areas[1:]:
            self.env.write(rel, "A = 1\n")
        self.documents(areas=areas)
        self.approve()
        self.env.write("tests/test_cart.py", self.tests)
        read = self.line(READ, self.go())
        return read, [rel for rel in areas if rel in read]

    def test_AC44_twelve_files_are_all_named(self):
        read, named = self.coder_reads(12)
        self.assertEqual(len(named), 12)
        self.assertNotIn("more", read)

    def test_AC44_of_thirteen_files_one_is_left_out(self):
        read, named = self.coder_reads(13)
        self.assertEqual(len(named), 12)
        self.assertIn("and 1 more", read)


class CallersTests(BriefCase):
    """Who calls the changed code, so that the reviewer need not search for it."""

    LINE = "Callers of the changed code, found by name: "

    def test_the_reviewer_is_told_who_calls_the_changed_code(self):
        self.env.write("shop/checkout.py", "from shop.cart import total\n\n\ndef pay(items):\n    return total(items)\n\n\n"
                                           "def later():\n    # total(1) in a comment is no call\n    return subtotal()\n")
        self.documents()
        callers = self.line(self.LINE, self.review())
        self.assertIn("shop/checkout.py::pay (total)", callers)
        self.assertNotIn("later", callers)
        self.assertNotIn("shop/cart.py::total", callers)              # the changed code itself
        self.assertNotIn("tests/", callers)

    def test_the_word_that_a_call_spells(self):
        import links
        for name, word in (("Cart.total", "total"), ("Cart.__init__", "Cart"), ("total#2", "total"), ("@function total(items) {", "total"),
                           ("@public int total(int a) {", "total"), ("@export const total = (items) => {", "total"),
                           ("@public class Cart {", "Cart"), ("@func (c *Cart) Total(a int) int {", "Total"), ("@func Total() {", "Total"),
                           ("@pub(crate) fn total(a: u32) -> u32 {", "total"), ('@@GetMapping("/x") public String find(', "find"),
                           ("@app.get('/cart', (req, res) => {", ""), ("@fun <T> wrap(item: T) {", "wrap"), ("@async function * pages() {", "pages"), ("@List<T> wrap<T>(T item) {", "wrap"), ("<module>", ""), ("@if (x) {", "")):
            self.assertEqual(links.spoken(name), word, name)

    def test_callers_of_a_method_that_name_its_class_come_first(self):
        import common, current, links
        self.env.write("shop/cart.py", "class Cart:\n    def get(self, key):\n        return key\n")
        self.env.write("shop/aaa.py", "def other(d):\n    return d.get(1)\n")
        self.env.write("shop/zzz.py", "from shop.cart import Cart\n\n\ndef real(c):\n    return Cart().get(1)\n")
        layout, _ = common.layout_of(self.env.root)
        current.sync(self.env.root, layout)
        found = links.callers(self.env.root, layout, {"shop/cart.py::Cart.get"})
        self.assertEqual([f.split(" ")[0] for f in found], ["shop/zzz.py::real", "shop/aaa.py::other"])

    def test_a_star_that_is_not_a_comment(self):
        import common, current, links
        self.env.write("shop/cart.c", "int compute(int a) {\n  return a;\n}\n")
        self.env.write("shop/use.c", "void use(int *p) {\n  *p = compute(2);\n}\n")
        layout = dict(common.layout_of(self.env.root)[0], code=["shop/**"])
        current.sync(self.env.root, layout)
        symbol = [s for s in current.current_symbols(self.env.root) if s.startswith("shop/cart.c::")]
        self.assertEqual(len(links.callers(self.env.root, layout, set(symbol))), 1)

    def test_no_line_when_nothing_calls_it(self):
        self.documents()
        self.assertNotIn(self.LINE, self.review())

    def test_of_many_callers_the_rest_is_counted(self):
        self.env.write("shop/checkout.py", "from shop.cart import total\n" + "".join(
            f"\n\ndef pay{n:02}(items):\n    return total(items)\n" for n in range(1, 16)))
        self.documents()
        callers = self.line(self.LINE, self.review())
        self.assertEqual(callers.count("shop/checkout.py::"), 12)
        self.assertIn("and 3 more", callers)


class WhatChangedTests(BriefCase):
    """The command that shows the reviewer the change, without a look around first."""

    def setUp(self):
        super().setUp()
        self.env.state["layout"]["strength"] = False         # it would ask about files that no test loads
        self.env.save()

    def shown(self, out):
        """What the command prints, after the reviewer's guard has allowed it."""
        command = self.line("What changed: ", out)
        self.assertEqual(test_basics.refusal(self.env.root, "reviewer", "Bash", command=command), "", command)
        p = subprocess.run(command, shell=True, cwd=self.env.root, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, (command, p.stderr))
        return p.stdout

    def test_AC45_the_change_and_the_new_files(self):
        self.env.git_init()
        self.documents(areas=("shop/cart.py", "shop/fees.py"))
        out = self.review({"shop/fees.py": "FEE = 1\n"})
        self.assertIn("+    return result * 0.8 if result > 100 else result", self.shown(out).splitlines())
        self.assertIn("shop/fees.py", self.line("New files, not in it: ", out))
        read = self.line(READ, out)
        self.assertIn("shop/cart.py", read)
        self.assertIn("tests/test_cart.py", read)

    def test_AC45_a_file_that_was_committed_after_the_approval(self):
        self.env.git_init()
        self.documents(areas=("shop/cart.py", "shop/fees.py"))
        self.review({"shop/fees.py": "FEE = 1\n"})
        test_flow.commit(self.env.root, "the change")
        diff = self.shown(self.go()).splitlines()
        self.assertIn("+FEE = 1", diff)
        self.assertIn("+    return result * 0.8 if result > 100 else result", diff)

    def test_AC45_neither_a_merge_nor_build_output_is_part_of_the_change(self):
        root = self.env.root
        self.env.git_init()
        test_flow.git(root, "branch", "-M", "main")
        self.documents(areas=("shop/**",))
        test_flow.git(root, "checkout", "-q", "-b", "work")
        self.approve()
        self.approve = lambda: None                                  # it is there already
        test_flow.commit(root, "the documents")
        test_flow.git(root, "checkout", "-q", "main")
        self.env.write("shop/theirs.py", "B = 1\n")
        test_flow.commit(root, "somebody else's work")
        test_flow.git(root, "checkout", "-q", "work")
        test_flow.git(root, "merge", "-q", "--no-edit", "main")
        out = self.review({"shop/node_modules/lib.py": "C = 1\n"})
        self.assertNotIn("shop/node_modules", out)
        diff = self.shown(out)
        self.assertIn("+++ b/shop/cart.py", diff)
        self.assertNotIn("shop/theirs.py", diff)

    def test_AC45_a_code_file_that_no_task_recorded_is_named(self):
        self.env.git_init()
        self.documents(areas=("shop/**",))
        self.review()
        self.env.write("shop/late.py", "D = 1\n")
        self.assertIn("shop/late.py", self.line(READ, self.go()))

    def test_AC46_file_names_that_the_guard_could_take_for_a_command(self):
        files = ("shop/commit.py", "commit.py", "shop/my commit.py")
        self.env.state["layout"]["code"] = ["shop/**", "commit.py"]
        self.env.save()
        for rel in files:
            self.env.write(rel, "A = 1\n")
        self.env.git_init()
        self.documents(areas=("shop/**", "commit.py"))
        diff = self.shown(self.review({rel: f"A = {n}\n" for n, rel in enumerate(files, 2)})).splitlines()
        for n, rel in enumerate(files, 2):
            self.assertIn(f"+A = {n}", diff, rel)

    def test_AC47_thirteen_files_and_nothing_of_the_records(self):
        files = [f"shop/f{n:02}.py" for n in range(1, 13)]
        for rel in files:
            self.env.write(rel, "A = 1\n")
        self.env.git_init()
        d = self.documents(areas=("shop/**",))
        test_flow.commit(self.env.root, "the documents")             # so that git knows them and shows their edits
        diff = self.shown(self.review({rel: "A = 2\n" for rel in files}))
        self.assertIn("[x] T-1", (d / "tasks.md").read_text())
        for rel in ["shop/cart.py", *files]:
            self.assertIn(f"+++ b/{rel}", diff)
        self.assertNotIn(".tracespec/", diff)

    def test_AC48_no_command_without_git(self):
        self.documents()
        self.assertNotIn("What changed:", self.review())

    def test_AC48_no_command_without_a_first_commit(self):
        self.env.archived_change()
        subprocess.run(["git", "init", "-q", str(self.env.root)], capture_output=True, check=True)
        self.env.archived_change = lambda: None                      # it is there already
        self.documents()
        self.assertNotIn("What changed:", self.review())


if __name__ == "__main__":
    unittest.main()
