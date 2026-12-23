"""`check.py --next`: where a change stands, and the one next step. Standard library only.

The process is decided here, from the files, and not remembered by the coordinator: a new session, or one whose context was compacted,
asks and goes on. `after_approval` looks at the approved documents, the task ticks, the symbols, the last checks and the review log, and
returns the first thing that is missing.
"""
from __future__ import annotations

import re
from pathlib import Path

import current
import links
import living
import store
import strength
import tracing
from common import fingerprint_text, overview_path, split_cells

MAX_ATTEMPTS = 3
CLOSED = ("fixed", "not a problem", "follow-up", "accepted")      # outcomes that settle a review finding


class Step:
    """One next step: what to do, the commands or actions in order, and the part of a workflow that explains it."""

    def __init__(self, title: str, do: list[str], read: str = "") -> None:
        self.title, self.do, self.read = title, do, read

    def lines(self) -> list[str]:
        out = [f"NEXT: {self.title}"] + [f"  {n}. {d}" for n, d in enumerate(self.do, 1)]
        return out + ([f"  how: {self.read}"] if self.read else [])


# ---- what is known -----------------------------------------------------------------------------------------

def evidence(project: Path, ch: dict) -> str:
    """Identifies the code, the tests and the documents a passed gate belongs to."""
    return strength.tree_hash(project) + "/" + fingerprint_text(ch["text"] + tracing.task_lines(ch["tasks"]))


def log_rows(text: str | None, heading: str) -> list[list[str]]:
    """The filled rows of the first table under a heading of the review log or the build log."""
    out, on = [], not heading
    for line in (text or "").splitlines():
        if line.startswith("#"):
            on = heading.lower() in line.lower() if heading else True
        elif on and line.lstrip().startswith("|"):
            cells = split_cells(line)
            if re.match(r"(IR|T)-\d+", cells[0].strip("*` ")) and "<<" not in line:
                out.append(cells)
    return out


def open_reviews(text: str | None) -> tuple[list[str], int]:
    """(the findings of the independent review that nobody settled, how many there are in all)."""
    rows = log_rows(text, "Independent review")
    is_open = lambda r: not (r[2] if len(r) > 2 else "").strip("*` ").lower().startswith(CLOSED)  # noqa: E731
    return [r[0].strip("*` ") for r in rows if is_open(r)], len(rows)


def test_work(project: Path, layout: dict, ops: dict[str, str], tasks: dict[str, dict]) -> tuple[list[str], list[str], list[str]]:
    """What is left for the test writer: criteria without a test, modified ones whose tests are as they were at the last archive, and
    removed ones that a test still names."""
    syms, files = current.current_symbols(project), current.current_files(project)
    acs = {i for i in ops if i.startswith("AC-")}
    nodes, edges = links.test_links(project, layout, acs, syms, files)
    tests: dict[str, list[str]] = {}
    for t, ac, _k in edges:
        tests.setdefault(ac, []).append(t)
    old: dict[str, str] = {}
    for cap in living.load_living(project):
        base = store.read_baseline(project, cap)
        old.update({i: h for i, (kind, _t, h) in (base or {"nodes": {}})["nodes"].items() if kind == "test"})
    built = {i for t in tasks.values() if t["done"] for i in t["serves"]}
    missing = [a for a in acs if ops[a] != "REMOVED" and not tests.get(a)]
    same = [a for a in acs if ops[a] == "MODIFIED" and a not in built and tests.get(a) and all(old.get(t) == nodes[t][2] for t in tests[a])]
    left = [a for a in acs if ops[a] == "REMOVED" and any("::" in t for t in tests.get(a, []))]
    return tuple(sorted(x, key=living.id_key) for x in (missing, same, left))


# ---- the steps after the approval --------------------------------------------------------------------------

def after_approval(project: Path, layout: dict, name: str, ch: dict, ops: dict[str, str], has_baseline: bool, checks: list, overview_gaps: list[str]) -> Step:
    tasks = tracing.parse_tasks(ch["tasks_text"])
    if not tasks:
        return Step("the change has no task list", ["write the tasks", 'check.py <project> --amend --note "added the task list"'], "workflows/update.md")
    serves_ac = lambda t: any(i.startswith("AC-") for i in tasks[t]["serves"])  # noqa: E731
    first = next((n for n, t in enumerate(tasks) if serves_ac(t)), len(tasks))
    before_tests = [t for t in list(tasks)[:first] if not tasks[t]["done"]]
    started = any(tasks[t]["done"] for t in tasks if serves_ac(t))
    missing, same, left = test_work(project, layout, ops, tasks)
    if not has_baseline and not started and missing:
        return Step("record the tests that exist before the change", ["check.py <project> --baseline"], "workflows/apply.md, Start")
    if before_tests and not started:
        t = before_tests[0]
        return Step(f"{t}, before any test: {tasks[t]['text'][:90]}", [
            f"check.py <project> --task-start {t}", f"start the agent tracespec-coder with: the project's absolute path, change {name}, task {t}",
            f"check.py <project> --task-done {t}"], "workflows/apply.md, part A")
    if missing or same or left:
        work = [f"new tests for {', '.join(missing)}"] * bool(missing) + [f"change the tests of {', '.join(same)} to the new behaviour"] * bool(same) \
            + [f"delete the tests of {', '.join(left)}"] * bool(left)
        return Step("the tests: " + "; ".join(work), [
            f"start the agent tracespec-test-writer with: the project's absolute path, change {name}, and exactly that list (IDs only, no code)",
            "check.py <project> --gate 3"], "workflows/apply.md, part A")
    if not started and current.noted(project, f"{name}:gate3") is None:
        return Step("check the tests before any code is written", ["check.py <project> --gate 3"], "workflows/apply.md, part A")
    todo = [t for t in tasks if not tasks[t]["done"]]
    if todo:
        ready = [t for t in todo if all(tasks.get(n, {"done": False})["done"] for n in tasks[t]["needs"])]
        if not ready:
            return Step(f"{', '.join(todo)} wait for tasks that do not exist or wait for each other", [
                "correct the 'needs' in the task list", 'check.py <project> --amend --note "..."'], "workflows/update.md")
        return _code(project, name, ch, ready[0], tasks[ready[0]])
    now = evidence(project, ch)
    if current.noted(project, f"{name}:gate4") != now:
        extra = [f"{c.get('name')}: {c.get('cmd')}" for c in checks if isinstance(c, dict)]
        return Step("every task is done: check the whole build", ["check.py <project> --gate 4", *extra], "workflows/verify.md, step 1")
    built = [s for t in tasks.values() for s in t["symbols"]]
    if layout["strength"] and strength.measurable(built) and current.noted(project, f"{name}:strength") != strength.tree_hash(project):
        return Step("would the tests notice wrong code?", ["check.py <project> --strength", "settle every break that no test noticed"],
                    "workflows/verify.md, step 2")
    log = check_log(ch)
    unsettled, reviews = open_reviews(log)
    if not reviews:
        return Step("the independent review", [
            "compare the code with the documents yourself", "start a fresh agent as the reviewer",
            "write its findings to review_log.md under 'Independent review' (when it found nothing: one row, IR-1, 'no findings', 'not a problem')"],
            "workflows/verify.md, steps 3 and 4")
    if unsettled:
        return Step(f"settle {', '.join(unsettled)} from the independent review", [
            "a defect: a new task (test first, then code) and `--amend`; a question the documents do not answer: ask the developer",
            "write the outcome in review_log.md: fixed, not a problem, or follow-up (with the developer's words)"], "workflows/verify.md, step 4")
    if overview_gaps:
        return Step(f"the developer overview {overview_path(project, layout, name).relative_to(project).as_posix()}", [
            "check.py <project> --overview", "write its three sections from the code that was built", *overview_gaps[:4]], "workflows/verify.md, step 5")
    return Step("everything is in place: close the change", ["check.py <project> --archive --ir-open 0", "report to the developer"], "workflows/archive.md")


def check_log(ch: dict) -> str:
    try:
        return (ch["dir"] / "review_log.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _code(project: Path, name: str, ch: dict, tid: str, task: dict) -> Step:
    try:
        log = (ch["dir"] / "build_loop.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        log = ""
    used = sum(1 for r in log_rows(log, "") if re.match(rf"\W*{tid}\b", r[0]))
    if used >= MAX_ATTEMPTS:
        return Step(f"{tid} is not done after {used} coding attempts", [
            "tell the developer which criteria still fail and what was tried, and ask how to go on"], "workflows/build-loop.md, How it ends")
    open_ = current.has_snapshot(project, f"{name}/{tid}")
    return Step(f"{tid}{' (started already)' if open_ else ''}: {task['text'][:90]}", ([] if open_ else [f"check.py <project> --task-start {tid}"]) + [
        f"coding attempt {used + 1} of {MAX_ATTEMPTS} with the agent tracespec-coder (log it in build_loop.md first)",
        f"check.py <project> --task-done {tid}"], "workflows/build-loop.md")
