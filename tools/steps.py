"""Where a change stands, and the one next step: the logic behind `check.py --go` and `--next`. Standard library only.

The process is decided here, from the files, and not remembered by the coordinator: a new session, or one whose context was compacted,
asks and goes on. `after_approval` looks at the approved documents, the task ticks, the symbols, the last checks and the logs, and
returns the first thing that is missing. A step that needs no judgement carries the command that does it (`auto`), and `--go` runs it;
every other step is for an agent, the coordinator or the developer, and says exactly what to hand over.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import current
import ledger
import links
import living
import overview
import records
import store
import strength
import tracing
from common import classify, fingerprint_text, overview_path, specs_dir
from records import MAX_ATTEMPTS

SKIPPABLE = ("strength", "review", "checks")
MAX_FILES = 12              # so many files a brief names


class Step:
    """One next step: what to do, the commands or actions in order, and the part of a workflow that explains it.
    auto: the command that does the whole step, when it needs no judgement. stuck: what to do when that command fails. page: a document to
    copy, printed at the end as it is."""

    def __init__(self, title: str, do: list[str] | None = None, read: str = "", auto: list[str] | None = None, stuck: list[str] | None = None,
                 page: str = "") -> None:
        self.title, self.do, self.read, self.auto, self.stuck, self.page = title, do or [], read, auto, stuck or [], page

    def lines(self) -> list[str]:
        do = self.do or ["check.py <project> --go (it runs " + " ".join(self.auto or []) + ", and goes on)"]
        out = [f"NEXT: {self.title}"]
        n = 0
        for d in do:
            if d.startswith("    "):          # a brief to hand over as it is, or a text to show
                out.append("   " + d)
            else:
                n += 1
                out.append(f"  {n}. {d}")
        return out + ([f"  how: {self.read}"] if self.read else []) + self.page.splitlines()


def brief(lines: list[str]) -> list[str]:
    return ["    " + l for l in lines]


# ---- what is known -----------------------------------------------------------------------------------------

def evidence(project: Path, ch: dict) -> str:
    """Identifies the code, the tests and the documents a passed gate belongs to."""
    return strength.tree_hash(project) + "/" + fingerprint_text(ch["text"] + tracing.task_lines(ch["tasks"]))


def criteria_hashes(ch: dict) -> dict[str, str]:
    """The added and changed criteria -> the hash of their row."""
    return {r["id"]: living.row_hash(r["cells"]) for r in ch["rows"] if r["op"] != "REMOVED" and r["id"].startswith("AC-")}


def unjudged(project: Path, name: str, feat: dict, ch: dict) -> list[str]:
    """The added and changed criteria that no passed gate 3 has judged in their present wording. A change that 0.3.0 took through gate 3 has
    no record of them: there all count as judged."""
    judged = feat.get("judged")
    if judged is None:
        built = any(t["done"] and any(i.startswith("AC-") for i in t["serves"]) for t in tracing.parse_tasks(ch["tasks_text"]).values())
        if built or current.noted(project, f"{name}:gate3") is not None:
            return []
    return [i for i, h in criteria_hashes(ch).items() if (judged or {}).get(i) != h]


def reviewed_now(project: Path, layout: dict, feat: dict, ch: dict) -> dict[str, dict[str, str]]:
    """What a review sees: the code and test files of the change, and its rules and criteria, each with its hash."""
    recorded = [f for t in tracing.parse_tasks(ch["tasks_text"]).values() for f in t["files"]]
    return {"files": ledger.code_of_change(project, layout, feat, recorded),
            "rows": {r["id"]: living.row_hash(r["cells"]) for r in ch["rows"] if not r["id"].startswith("NG-")}}


def changed_since_review(project: Path, layout: dict, feat: dict, ch: dict) -> list[str]:
    """The files, then the rules and criteria, that differ from what the last review saw. Nothing when only tests differ, when the developer
    skipped the review, or when the last review is one of 0.3.0, which did not record what it saw."""
    was = feat.get("reviewed")
    if was is None or "review" in (feat.get("skipped") or {}):
        return []
    now, on_disk = reviewed_now(project, layout, feat, ch), current.current_files(project)
    # a file that git does not report any more, for example after a merge, is still compared
    files = sorted({f for f, h in was["files"].items() if on_disk.get(f, "") != h} | (now["files"].keys() - was["files"].keys()))
    rows = sorted((i for i in was["rows"].keys() | now["rows"].keys() if was["rows"].get(i) != now["rows"].get(i)), key=living.id_key)
    return files + rows if rows or any(classify(f, layout) == "code" for f in files) else []


def what_changed(project: Path, layout: dict, feat: dict, ch: dict) -> list[str]:
    """For the reviewer: one git command that shows the change, and the new files it does not show. Nothing without a commit to start from."""
    found = ledger.since_start(project, feat.get("startCommit"))
    if found is None:
        return []
    try:
        dirty = set(json.loads((ch["dir"] / "baseline.json").read_text(encoding="utf-8")).get("dirty") or [])
    except (OSError, ValueError):
        dirty = set()
    changed = [f for f in found[0] if classify(f, layout) != "protected"]
    # a file next to the project's own that lay there before the change says nothing about it
    new = [f for f in found[1] if classify(f, layout) in ("code", "test") or classify(f, layout) == "other" and f not in dirty]
    # the reviewer's guard takes a word such as `commit` after a space for a command
    paths = " ".join("./" + re.sub(r"[^A-Za-z0-9_./-]+", "*", f) for f in changed) if 0 < len(changed) <= MAX_FILES else '. ":(exclude).tracespec*"'
    return [f'What changed: git -C "{project.as_posix()}" diff {feat["startCommit"]} -- {paths}'] + [f"New files, not in it: {', '.join(new)}"] * bool(new)


def documents(project: Path, ch: dict) -> str:
    """The documents an agent has to read, by name: those of the change, and the living specs of its capabilities."""
    names = [ch["dir"] / n for n in ("proposal.md", "design.md", "tasks.md") if (ch["dir"] / n).is_file()]
    names += sorted((ch["dir"] / "specs").glob("*/spec.md"))
    caps = sorted({r["cap"] for r in ch["rows"] if r["cap"]})
    names += [p for p in (specs_dir(project) / c / "spec.md" for c in caps) if p.is_file()]
    return ", ".join(p.relative_to(project).as_posix() for p in names)


def test_work(project: Path, layout: dict, ops: dict[str, str], tasks: dict[str, dict], mentions: set[str]) -> tuple[list[str], list[str], list[str]]:
    """What is left for the test writer: criteria without a test, modified ones whose tests are as they were at the last archive, and
    removed ones that a test still names. mentions: numbers that stood in the text of a test file before the change (sample data, a comment)
    without a test of that name; for them only the name of a test counts."""
    syms, files = current.current_symbols(project), current.current_files(project)
    acs = {i for i in ops if i.startswith("AC-")}
    _nodes, edges = links.test_links(project, layout, acs, syms, files)
    tests: dict[str, list[str]] = {}
    for t, ac, _k in edges:
        if "::" in t or ops[ac] != "ADDED" or ac not in mentions:
            tests.setdefault(ac, []).append(t)
    old: dict[str, str] = {}
    for cap in living.load_living(project):
        base = store.read_baseline(project, cap)
        old.update({i: h for i, (kind, _t, h) in (base or {"nodes": {}})["nodes"].items() if kind == "test"})
    unedited = current.unchanged(old, syms) | {f for f, h in files.items() if old.get(f) == h}
    as_it_was = lambda test: test in unedited or test.split("::")[0] in unedited  # noqa: E731    (the archive may know only its file)
    built = {i for t in tasks.values() if t["done"] for i in t["serves"]}
    missing = [a for a in acs if ops[a] != "REMOVED" and not tests.get(a)]
    same = [a for a in acs if ops[a] == "MODIFIED" and a not in built and tests.get(a) and all(as_it_was(t) for t in tests[a])]
    left = [a for a in acs if ops[a] == "REMOVED" and any("::" in t for t in tests.get(a, []))]
    return tuple(sorted(x, key=living.id_key) for x in (missing, same, left))


# ---- the steps after the approval --------------------------------------------------------------------------

class Situation:
    """Everything the decision needs about one approved change."""

    def __init__(self, project: Path, layout: dict, name: str, feat: dict, ch: dict, ops: dict[str, str], has_baseline: bool,
                 checks: list, overview_gaps: list[str], build_approved: bool) -> None:
        self.project, self.layout, self.name, self.feat, self.ch, self.ops = project, layout, name, feat, ch, ops
        self.has_baseline, self.checks, self.overview_gaps, self.build_approved = has_baseline, checks, overview_gaps, build_approved
        self.skipped = feat.get("skipped") or {}
        try:
            self.mentions = set(json.loads((ch["dir"] / "baseline.json").read_text(encoding="utf-8")).get("mentions") or [])
        except (OSError, ValueError):
            self.mentions = set()

    def noted(self, key: str) -> str | None:
        return current.noted(self.project, f"{self.name}:{key}")

    def hand_over(self, *lines: str, files: list[str] | None = None) -> list[str]:
        """The brief for an agent. files: what it opens besides the documents, never one that it must not see."""
        files = files or []
        more = [f"and {len(files) - MAX_FILES} more"] if len(files) > MAX_FILES else []
        return brief([f"Project: {self.project.as_posix()}", f"Change: {self.name}", *lines,
                      f"Read, all in one message: {', '.join([documents(self.project, self.ch), *files[:MAX_FILES], *more])}"])

    def code_files(self) -> list[str]:
        """The code files that 'Affected areas' names and that exist."""
        paths = dict.fromkeys(path for path, _kind, _what in tracing.areas(self.ch["text"]))
        return [p for p in paths if classify(p, self.layout) == "code" and (self.project / p).is_file()]

    def test_files(self) -> list[str]:
        """The test files with tests of the changed and removed criteria, or else those with tests of the same capabilities."""
        changed = {i for i, op in self.ops.items() if i.startswith("AC-") and op != "ADDED"}
        caps, mine = living.load_living(self.project), {r["cap"] for r in self.ch["rows"]}
        return links.files_with_tests(self.project, self.layout, changed) or links.files_with_tests(
            self.project, self.layout, {i for c, st in caps.items() if c in mine for i in st["criteria"]})

    def reviewed_files(self) -> list[str]:
        """The changed code, and the tests of the criteria."""
        recorded = {f for t in tracing.parse_tasks(self.ch["tasks_text"]).values() for f in t["files"]}
        if ledger.head_commit(self.project) is not None:                      # without git only the tasks know what changed
            recorded |= ledger.code_of_change(self.project, self.layout, self.feat, []).keys()
        code = sorted(f for f in recorded if classify(f, self.layout) == "code" and (self.project / f).is_file())
        return code + links.files_with_tests(self.project, self.layout, set(criteria_hashes(self.ch)))


def after_approval(s: Situation) -> Step:
    tasks = tracing.parse_tasks(s.ch["tasks_text"])
    if not tasks:
        return Step("the change has no task list", ["write the tasks", 'check.py <project> --amend --note "added the task list" --go'], "workflows/update.md")
    serves_ac = lambda t: any(i.startswith("AC-") for i in tasks[t]["serves"])  # noqa: E731
    first = next((n for n, t in enumerate(tasks) if serves_ac(t)), len(tasks))
    before_tests = [t for t in list(tasks)[:first] if not tasks[t]["done"]]
    started = any(tasks[t]["done"] for t in tasks if serves_ac(t))
    missing, same, left = test_work(s.project, s.layout, s.ops, tasks, s.mentions)
    if not s.has_baseline and not started and missing:
        return Step("record the tests that exist before the change", auto=["--baseline"])
    if before_tests and not started:
        return _task(s, before_tests[0], tasks[before_tests[0]])
    if missing or same or left:
        work = [f"write new tests for {', '.join(missing)}"] * bool(missing) \
            + [f"change the tests of {', '.join(same)} to the new behaviour"] * bool(same) + [f"delete the tests of {', '.join(left)}"] * bool(left)
        return Step("the tests: " + "; ".join(work), [
            "start the agent tracespec-test-writer with exactly this, and nothing about the code:", *s.hand_over("Your work: " + "; ".join(work), files=s.test_files()),
            "check.py <project> --go"], "workflows/apply.md, Tests")
    # also after a second approval, and while a task is open; once for a change that adds and changes no criterion
    if unjudged(s.project, s.name, s.feat, s.ch) or not started and "judged" not in s.feat and s.noted("gate3") is None:
        return Step("check the tests before any code is written", auto=["--gate", "3"], read="workflows/apply.md, Tests", stuck=[
            "a finding about a test goes back to tracespec-test-writer, as it is printed; one about a document: workflows/update.md"])
    todo = [t for t in tasks if not tasks[t]["done"]]
    if todo:
        ready = [t for t in todo if all(tasks.get(n, {"done": False})["done"] for n in tasks[t]["needs"])]
        if not ready:
            return Step(f"{', '.join(todo)} wait for tasks that do not exist or wait for each other", [
                "correct the 'needs' in the task list", 'check.py <project> --amend --note "..." --go'], "workflows/update.md")
        return _task(s, ready[0], tasks[ready[0]])
    return _verify(s, tasks)


def _task(s: Situation, tid: str, task: dict) -> Step:
    """Build one task: at most MAX_ATTEMPTS coding attempts, each logged before it starts and judged by the tests afterwards."""
    tries, tree = records.attempts(s.ch["dir"] / "build_loop.md", tid), strength.tree_hash(s.project)
    title, seen = f"{tid}: {task['text'][:90]}", s.noted(f"{tid}:tree")
    done = Step(f"{title}: is it done?", auto=["--task-done", tid])
    if tries and records.is_open(tries[-1]):
        if seen is None or not current.has_snapshot(s.project, f"{s.name}/{tid}"):       # the cache is gone, or another computer
            return Step(title, auto=["--task-start", tid])
        code = s.noted(f"{tid}:code")                                                   # none: 0.3.0 started the attempt
        if strength.code_hash(s.project, s.layout) != code if code is not None else seen != tree:
            return done
        n, before = len(tries), tries[-1][1]
        idea = [f"This attempt: {tries[-1][2]}"] if tries[-1][2] else []
        later = any(t != tid and records.attempts(s.ch["dir"] / "build_loop.md", t) for t in tracing.parse_tasks(s.ch["tasks_text"]))
        return Step(f"{title}: attempt {n} of {max(n, MAX_ATTEMPTS)}", [
            ("send the tracespec-coder that built the task before (it knows the documents and the code already; start a new one only when it is "
             "gone)" if later or n > 1 else "start the agent tracespec-coder with") + " exactly this, and nothing about how a test checks something:",
            *s.hand_over(f"Task: {tid} {task['text']}", f"Criteria before this attempt: {before}", *idea, files=[] if later else s.code_files()),
            "check.py <project> --go",
            f"(only when nothing is left to build in {tid}: check.py <project> --task-done {tid} --go)"], "workflows/apply.md, Code")
    if tries and seen is not None and seen != tree:                                     # for example, a wrong test was corrected
        return done
    if len(tries) >= MAX_ATTEMPTS:
        return Step(f"{tid} is not done after {len(tries)} coding attempts: {tries[-1][3]}", [
            "tell the developer which criteria still fail and what was tried (build_loop.md), and ask how to go on",
            f'one more attempt, when they allow it: check.py <project> --task-start {tid} --by "<name>" --note "<what it does differently>" --go'],
            "workflows/apply.md, When something is wrong")
    if tries:
        return Step(f"{tid}: attempt {len(tries)} of {MAX_ATTEMPTS} did not finish it: {tries[-1][3]}", [
            "find what is missing or wrong, from the criterion and the reason of the failure, not from the test's code",
            f'check.py <project> --task-start {tid} --note "<what the next attempt does differently>" --go',
            "a test that contradicts its criterion, or a gap in the documents, is not a coding attempt"], "workflows/apply.md, When something is wrong")
    return Step(title, auto=["--task-start", tid])


def _verify(s: Situation, tasks: dict[str, dict]) -> Step:
    """Every task is done: the checks, the strength of the tests, the review, the overview, and the close."""
    if s.noted("gate4") != evidence(s.project, s.ch):
        return Step("every task is done: check the whole build", auto=["--gate", "4"], read="workflows/verify.md", stuck=[
            "a failing test or criterion: a new task for it in the task list (`--amend`), built like the others",
            "a file outside 'Affected areas': revert it, or add the path to the documents (`--amend`)"])
    if s.checks and "checks" not in s.skipped and s.noted("checks") != strength.tree_hash(s.project):
        return Step("the project's own checks", auto=["--checks"], read="workflows/verify.md", stuck=[
            "send tracespec-coder the failing check and its output (for a test file: tracespec-test-writer)"])
    built = [x for t in tasks.values() for x in t["symbols"]]
    if s.layout["strength"] and "strength" not in s.skipped and strength.measurable(built) \
            and s.noted("strength") != strength.tree_hash(s.project):
        return Step("would the tests notice wrong code?", auto=["--strength"], read="workflows/verify.md, Test strength", stuck=[
            "fix the reason it could not be measured",
            'or, when the developer agrees to go on without it: check.py <project> --skip strength --by "<name>" --words "<their words>" --go'])
    found = records.findings(check_log(s.ch))
    unsettled = [f for f in found if f["open"]]
    if unsettled and not any(f["id"].startswith("IR-") for f in unsettled):
        return _settle(unsettled, "no test notices when this code breaks", "workflows/verify.md, Test strength")
    rel = overview_path(s.project, s.layout, s.name).relative_to(s.project).as_posix()
    page = overview.page(s.project, s.layout, s.feat.get("title") or s.name, s.ch)
    if page and overview.outdated(s.project, s.layout, s.name, page):
        return Step("the developer overview, from the approved proposal", auto=["--overview"])
    if not page and overview.untouched(s.project, s.layout, s.name):         # it cannot follow the documents any more
        s.overview_gaps = [f"the tool wrote {rel} for a smaller version of the change: write it anew"]
    if not any(f["id"].startswith("IR-") for f in found) and "review" not in s.skipped:
        return _review(s, tasks, rel, "the independent review", "start the agent tracespec-reviewer")
    if unsettled:
        return _settle(unsettled, "found by the independent review", "workflows/verify.md, Review")
    since = changed_since_review(s.project, s.layout, s.feat, s.ch)
    if since:
        fixed = [f["id"] for f in found if f["id"].startswith("IR-") and f["outcome"].lower().startswith("fixed")]
        return _review(s, tasks, rel, "the independent review of what changed since the last one",
                       "send the tracespec-reviewer that reviewed before (start a new one only when it is gone)",
                       [f"Changed since your review: {', '.join(since)}"] + [f"Settled as fixed: {', '.join(fixed)}"] * bool(fixed))
    if s.overview_gaps:
        return Step(f"write the developer overview {rel}", ["its three sections, from the code that was built", *s.overview_gaps[:4], "check.py <project> --go"],
                    "workflows/verify.md, Overview")
    if not s.build_approved:
        return Step("ask the developer to approve the build (approveBuild is on)", [
            f"say in a few lines what was built, point to {rel}, and ask one question: approve the build?",
            'check.py <project> --approve build --by "<name>" --words "<their exact words>" --go'], "workflows/archive.md")
    return Step("everything is in place: close the change", auto=["--archive"], read="workflows/archive.md")


def _review(s: Situation, tasks: dict[str, dict], rel: str, title: str, who: str, news: list[str] | None = None) -> Step:
    """The first review, or the next one. rel: the developer overview; news: what is different since the last review."""
    early = s.feat.get("passedBefore") or []
    files = sorted({f for t in tasks.values() for f in t["files"]})
    calls = links.callers(s.project, s.layout, {x for t in tasks.values() for x in t["symbols"]})
    calls = calls[:MAX_FILES] + ([f"and {len(calls) - MAX_FILES} more"] if len(calls) > MAX_FILES else [])
    return Step(title, [
        f"{who} with exactly this, not your own summary (it records its findings itself):",
        *s.hand_over(f"Code of the change: {', '.join(files) or 'see git status'}",
                     *([f"Callers of the changed code, found by name: {', '.join(calls)}"] if calls else []),
                     *([f"Look at these first, their tests passed before the code was written: {', '.join(early)}"] if early else []), *(news or []),
                     *what_changed(s.project, s.layout, s.feat, s.ch), files=s.reviewed_files()),
        *([f"while it works, write {rel}: its three sections, from the code that was built (## Purpose, ## Design, and ## Key components with the "
           "columns Component | Path | Responsibility)"] if s.overview_gaps else []),
        "check.py <project> --go"], "workflows/verify.md, Review and Overview")


def _settle(found: list[dict], what: str, read: str) -> Step:
    first = found[0]["id"]
    shown = brief([f"{f['id']} {f['text']}" + (f" ({f['outcome']})" if f["outcome"] else "") for f in found])
    if first.startswith("ST-"):
        ways = ["a criterion says what should happen, and no test checks it: start tracespec-test-writer with the criterion and the input, for "
                'example "AC-3 at exactly 100" (never the code or the break), then --go: the row settles itself once the tests notice it']
    else:
        ways = ["a defect: tracespec-test-writer writes a test that fails first, then a task for it in the task list and `--amend --note \"...\" "
                f'--go`; when it is built: check.py <project> --settle {first} --as fixed --note "T-n" --go']
    return Step(f"settle {', '.join(f['id'] for f in found)}: {what}", [
        *shown, *ways, f'nothing to do: check.py <project> --settle {first} --as not-a-problem --note "<why>" --go',
        "the documents do not say what should happen: the developer decides (workflows/update.md), or does it later: "
        f'--settle {first} --as follow-up --by "<name>" --words "<their words>" --go'], read)


def check_log(ch: dict) -> str:
    try:
        return (ch["dir"] / "review_log.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
