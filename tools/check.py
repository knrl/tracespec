#!/usr/bin/env python3
"""Mechanical checks and commands for a tracespec project. Standard library only.
The coordinator runs it; the build agents do not.

Everything agent-oriented lives in .tracespec/ (a change is .tracespec/changes/<name>/; living specs are
.tracespec/specs/<capability>/). The one file for people is docs/features/<change>.md.

Set up and health:
    check.py <folder> --init                   create .tracespec.json from what the folder looks like (stack, tests, test command)
    check.py [<project>] --doctor [--no-run]   is this machine and project ready? Python, git, agents and their guard hook,
                                               the test command (run once unless --no-run)

What to do:
    check.py <project> --go                    do every next step that needs no judgement, and stop at the first one that does (start
                                               here). After any command that writes, --go goes on in the same call
    check.py <project> --next                  only say where the active change stands, and the one next step
    check.py <project> --new <name> [--tier small|standard] [--title "..."] [--context <file>...]    start a change: its entry in the
                                               state file, and the baseline of the tests that exist before it. --context also prints
                                               the rules that the files you expect to change have to keep

    check.py <project> --quick --note "..."    accept an uncommitted refactor, or a bug fix whose new test fails on the committed
                                               code, without a proposal; refuses everything else

Checks:
    check.py <project>                         structural checks of the active change
    check.py <project> --gate <n>              n = 1 questions, 2 proposal, 3 tests written, 4 build, 5 close
                                               (gates 3, 4, 5 run the tests)
    check.py <project> --change <name>         another change than the active one
    check.py <project> --matrix                run the tests and print the change's traceability matrix
    check.py <project> --audit [--no-run] [--ci]   compare the living specs, tests and code with the lock (drift)
    check.py <project> --strength [<target>] [--limit N]   would the tests notice wrong code? Breaks the change's code (or the
                                               target's) one thing at a time in a copy, and runs its tests (Python, and languages with braces)

Commands that write (the tool does the bookkeeping; the agents cannot):
    check.py <project> --baseline              run the suite, record existing tests and uncommitted files (--new does it)
    check.py <project> --approve change --by NAME --words "..."    record the developer's approval of the proposal
    check.py <project> --approve build  --by NAME --words "..."    record a build approval (only when asked)
    check.py <project> --amend --note "..."    record an edit of an approved proposal that changed no delta row
    check.py <project> --task-start T-n [--note "..."] [--by NAME]    log a coding attempt and note every symbol. --note: what a second
                                               attempt does differently. --by: who allowed more than three
    check.py <project> --task-done T-n         tick the task if its criteria pass and nothing else broke, and record what it changed
    check.py <project> --checks                run the project's own checks (`checks` in .tracespec.json: lint, types, build)
    check.py <project> --review "..." ["..."] | --review none    record the findings of the independent review
    check.py <project> --settle ID... --as fixed|not-a-problem --note "..." | --as follow-up --by NAME --words "..."
    check.py <project> --skip strength|review|checks --by NAME --words "..."    the developer decides to go on without a check
    check.py <project> --archive               close: merge the deltas into the living specs, lock, move to archive/, print a report
    check.py <project> --reconfirm <capability|ID>... --note "..."   refresh the lock after a refactor (tests must pass)
    check.py <project> --overview              the developer overview (docs/features/<change>.md): the page of a small approved change, from
                                               its proposal, or the skeleton of another one. An edited page is never changed

Reading (the trace store is binary; this is how you ask it):
    check.py <project> --trace <target> [--up|--down|--story] [--depth N] [--limit N] [--json|--mermaid]
        target: a rule or criterion ID, a test name, a task (T-2), a file, file::symbol, file:line, a ticket, a capability
    check.py <project> --context <target>...   before an edit: the rules, criteria and tests that hold this code to its word
    check.py <project> --impact <target>       the same as --trace
    check.py <project> --list | --view | --show <change> [--diff] | --next-id FR|NFR|AC|NG
    check.py <project> --export FILE [--living]   write a matrix as Markdown, on request (a snapshot of the live graph)
    check.py <project> --sync [--quiet]        refresh the live layer (runs at the start of every command anyway)
    check.py <project> --install-hooks         git hooks that run --sync after commit, merge and checkout
    check.py --fingerprint <file> | check.py <project> --fingerprint code | check.py --detect <project>

Coverage is judged from the tests that really ran: a requirement is covered when an acceptance criterion names it and a
test whose name carries that AC number ran, and from gate 4 on it passes. A new test (not in the baseline) with no AC
number in its name is an error. Findings print one per line: CODE severity [owner] message. Exit 0 = no errors,
1 = errors, 2 = cannot check.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clarity  # noqa: E402
import context  # noqa: E402
import current  # noqa: E402
import graph  # noqa: E402
import ledger  # noqa: E402
import links  # noqa: E402
import living  # noqa: E402
import overview  # noqa: E402
import quick  # noqa: E402
import records  # noqa: E402
import results  # noqa: E402
import steps  # noqa: E402
import store  # noqa: E402
import strength  # noqa: E402
import summary  # noqa: E402
import tracing  # noqa: E402
from common import (ID_RE, STATE, DocumentError, StateError, active_change, archive_dir, change_dir, changes_dir,  # noqa: E402
                    classify, find_project, fingerprint_code, fingerprint_text, is_known_failing, layout_of, load_state, matches,
                    overview_path, read_document, runnable, specs_dir, split_cells, table_row, test_ids,
                    write_atomic)

REQUIRED_HEADINGS = ["goal", "existing code facts", "interfaces the tests call", "affected areas"]
OPEN_ASSUMPTION = re.compile(r"(?mi)^(\|\s*ASM-\d+\s*\|.*\|\s*)open(\s*\|.*)$")      # its status cell
SOURCE_IDS = re.compile(r"\b(Q|ASM|OPEN|G)-\d+\b")


# ---- small helpers -----------------------------------------------------------------------------------------

def read(path: Path) -> str | None:
    """The text of a document, or None when it is not there (a document that is not UTF-8 stops the command with a message)."""
    try:
        return read_document(path)
    except OSError:
        return None


def run_tests(project: Path, layout: dict, good=None):
    """Run the suite and record the result per criterion with the hashes it depends on (so it can be marked stale). good: take the last
    complete run instead, when no file has changed since and good(its cases) says that nothing has to be tried again."""
    kept = results.last_run(project, layout) if good else None
    if kept and good(kept[0]):
        cases, err = kept[0], None
        print(f"(no file has changed since the test run of {kept[1]}: its results count)")
    else:
        cases, err = results.run_tests(project, layout, verbose=True)
    if not err:
        current.sync(project, layout)
        current.record_run(project, cases, ledger.basis_nodes(project), layout["knownFailing"])
    return cases, err


def table_rows(text: str) -> list[list[str]]:
    return [split_cells(line) for line in text.splitlines() if line.lstrip().startswith("|")]


def defined_ids(text: str) -> dict[str, list[list[str]]]:
    """ID -> the table rows that define it (an ID is defined as the first cell of a table row)."""
    out: dict[str, list[list[str]]] = {}
    for cells in table_rows(text):
        first = cells[0].strip("*` ")
        if ID_RE.fullmatch(first):
            out.setdefault(first, []).append(cells)
    return out


def ids_in(text: str) -> set[str]:
    return {f"{m.group(1)}-{m.group(2)}" for m in ID_RE.finditer(text)}


class Findings:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, code: str, severity: str, message: str, owner: str = "agent") -> None:
        self.items.append({"code": code, "severity": severity, "owner": owner, "message": message})

    @property
    def errors(self) -> int:
        return sum(1 for f in self.items if f["severity"] == "error")


ALIKE = 5       # so many findings with the same code are printed; the others are counted


def print_findings(f: Findings, all_in: str = ".tracespec-check.json") -> None:
    """The findings, without a flood of the same one. all_in: the file that holds all of them; '' when there is none, then all are printed."""
    seen: dict[tuple[str, str], int] = {}
    for item in f.items:
        kind = item["code"], item["severity"]
        seen[kind] = seen.get(kind, 0) + 1
        if seen[kind] <= ALIKE or not all_in:
            print(f"{item['code']} {item['severity']} [{item['owner']}] {item['message']}")
    for (code, severity), n in seen.items():
        if n > ALIKE and all_in:
            print(f"{code} {severity}: {n - ALIKE} more like these (all of them: {all_in})")


def show(project: Path, f: Findings, stats: dict, gate: int) -> None:
    """Print the findings of a check, and write all of them to .tracespec-check.json."""
    print_findings(f)
    report = {"gate": gate, "errors": f.errors, "stats": stats, "findings": f.items}
    try:
        (project / ".tracespec-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    except OSError:
        pass


def today() -> str:
    import datetime
    return datetime.date.today().isoformat()


def save_state(project: Path, state: dict) -> None:
    write_atomic(project / STATE, json.dumps(state, indent=2))


def opt(args: list[str], name: str) -> str | None:
    """The value after a flag, or None when it is missing (a following flag is not a value)."""
    if name not in args or args.index(name) + 1 >= len(args):
        return None
    value = args[args.index(name) + 1]
    return None if value.startswith("--") else value


def int_opt(args: list[str], name: str, default: int, low: int = 0, high: int = 10**6) -> int:
    """An integer option; raises UsageError with a plain message when the value is missing or out of range."""
    if name not in args:
        return default
    raw = opt(args, name)
    try:
        value = int(raw) if raw is not None else None
    except ValueError:
        value = None
    if value is None or not low <= value <= high:
        raise UsageError(f"{name} needs a whole number from {low} to {high}")
    return value


class UsageError(Exception):
    pass


KNOWN_FLAGS = frozenset("""--amend --approve --archive --as --audit --baseline --by --change --checks --ci --context --depth --detect --diff
--doctor --down --export --fingerprint --gate --go --help --impact --init --install-hooks --ir-open --json --limit --list --living --matrix
--mermaid --new --next --next-id --no-run --note --overview --quick --quiet --reconfirm --review --run --settle --show --skip --story
--strength --sync --task-done --task-start --tier --title --trace --up --version --view --words""".split())


def rest_after(args: list[str], name: str) -> list[str]:
    """Positional values after a flag, up to the next flag."""
    if name not in args:
        return []
    out = []
    for a in args[args.index(name) + 1:]:
        if a.startswith("--"):
            break
        out.append(a)
    return out


def set_status_line(path: Path, status: str) -> None:
    lines = (read(path) or "").split("\n")
    for n, line in enumerate(lines[:12]):
        if re.match(r"^\s*(\*\*)?Status(\*\*)?\s*:", line):
            lines[n] = f"Status: {status}"
            break
    path.write_text("\n".join(lines), encoding="utf-8")


def doc_version(text: str) -> str:
    m = re.search(r"^\s*Version\s*:\s*(\S+)", "\n".join(text.splitlines()[:12]), re.M)
    return m.group(1) if m else "?"


def affected_areas(text: str) -> list[tuple[str, str]]:
    """The 'Affected areas' table: (path, new or changed)."""
    return [(path, kind) for path, kind, _what in tracing.areas(text)]


def affected_paths(text: str) -> list[str]:
    return [path for path, _what in affected_areas(text)]


def design_rows_text(text: str) -> str:
    """The D-n rows of a text as one table, so the delta tables are not mistaken for design."""
    rows = {i: r for i, r in tracing.named_rows(text).items() if i.startswith("D-")}
    out = ["| ID | Decision | Why | Source |", "|---|---|---|---|"]
    for i, r in rows.items():
        out.append(table_row(r.values()))
    return "\n".join(out) + "\n"


# ---- loading a change --------------------------------------------------------------------------------------

def load_change(project: Path, name: str) -> dict:
    """The documents of .tracespec/changes/<name>/ and the delta rows in them (in proposal.md and in specs/<cap>/spec.md)."""
    d = change_dir(project, name)
    proposal, design, tasks = read(d / "proposal.md"), read(d / "design.md"), read(d / "tasks.md")
    rows, purposes = [], {}
    texts = [tracing.normalize_tasks(t) for t in (proposal, design) if t]
    if proposal:
        r, p = living.parse_deltas(proposal, None)
        rows += r
        purposes.update(p)
    sdir = d / "specs"
    if sdir.is_dir():
        for sd in sorted(x for x in sdir.iterdir() if x.is_dir()):
            t = read(sd / "spec.md")
            if t:
                texts.append(t)
                r, p = living.parse_deltas(t, sd.name.lower())
                rows += r
                purposes.update(p)
    return {"dir": d, "proposal": proposal, "design": design, "tasks": tasks, "rows": rows, "purposes": purposes,
            "text": "\n\n".join(texts), "tasks_text": tasks if tasks is not None else proposal}


def other_added_ids(project: Path, skip: str) -> dict[str, str]:
    """IDs that other active changes ADD -> the change name."""
    out: dict[str, str] = {}
    root = changes_dir(project)
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        if d.is_dir() and d.name not in ("archive", skip):
            for r in load_change(project, d.name)["rows"]:
                if r["op"] == "ADDED":
                    out[r["id"]] = d.name
    return out


# ---- the checks of a change --------------------------------------------------------------------------------

def check_text(ch: dict, known: set[str], gate: int, f: Findings, layout: dict | None = None) -> None:
    text, proposal = ch["text"], ch["proposal"] or ""
    defs = defined_ids(text)
    for i, rows in defs.items():
        if len(rows) > 1:
            f.add("SPEC003", "error", f"{i} is defined {len(rows)} times in the change's documents")
    header = "\n".join(proposal.splitlines()[:12])
    if not re.search(r"^\s*Version\s*:\s*\S+", header, re.M) or not re.search(r"^\s*Status\s*:\s*\S+", header, re.M):
        f.add("SPEC006", "error", "proposal.md needs 'Version:' and 'Status:' lines in its header")
    for ref in sorted(ids_in(text)):
        if ref not in known and ref not in defs:
            f.add("SPEC002", "error", f"{ref} is named in the change but defined nowhere (change or living specs)")
    for r in ch["rows"]:
        if r["op"] in ("ADDED", "MODIFIED") and r["id"].startswith(("FR-", "NFR-")):
            if not SOURCE_IDS.search(" ".join(r["cells"][1:])):
                f.add("SPEC005", "error", f"{r['id']} names no source (a Q, ASM, OPEN or G)")
    for i, rows in defs.items():
        if i.startswith("D-") and not SOURCE_IDS.search(" ".join(rows[0][1:])):
            f.add("SPEC005", "error", f"{i} names no source (a Q, ASM, OPEN or G)")
    if gate >= 1 and not any(i.startswith("Q-") for i in defined_ids(proposal)):
        f.add("CLR001", "error", "proposal.md has no recorded question (Q-n rows)")
    if gate >= 2:
        lowered = [l.lower() for l in text.splitlines() if l.lstrip().startswith("#")]
        for h in REQUIRED_HEADINGS:
            if not any(h in l for l in lowered):
                f.add("SPEC008", "error", f"the change has no section '{h}'")
        for i, rows in defs.items():                     # an assumption is confirmed with the approval, which shows it; a question is not
            if i.startswith("OPEN-" if gate == 2 else ("ASM-", "OPEN-")) and any(c.strip().lower() == "open" for c in rows[0][1:]):
                f.add("SPEC007", "error", f"{i} is still open: confirm it, answer it or withdraw it", "developer")
        if re.search(r"\bTBD\b|\bTODO\b|<<", text):
            f.add("SPEC009", "error", "the change still has TBD, TODO or <<placeholder>> text")
        if not affected_paths(text):
            f.add("SPEC013", "error", "'Affected areas' lists no path")
        if not ch["rows"]:
            f.add("DELTA012", "error", "the change has no delta rows (ADDED, MODIFIED or REMOVED under a capability)")
        layout = layout or {}
        pattern = layout.get("refPattern") or ""
        for i, row in tracing.named_rows(proposal).items():
            if not i.startswith("G-"):
                continue
            refs = links.refs_of(tracing.cell(row, "ref"))
            if layout.get("refRequired") and not refs:
                f.add("REF001", "error", f"{i} has no external reference (refRequired is on): add a ticket or issue in its Ref column")
            for r in refs:
                if pattern and not re.fullmatch(pattern, r):
                    f.add("REF002", "error", f"{i}: reference '{r}' does not match refPattern {pattern}")


def check_deltas(project: Path, ch: dict, name: str, caps: dict[str, dict], f: Findings):
    """Merge the delta into the living specs in memory and check the result. Returns (caps_after, ops, touched by cap)."""
    idx = living.all_ids(caps)
    others = other_added_ids(project, name)
    by_cap: dict[str, list[dict]] = {}
    for r in ch["rows"]:
        if not r["cap"]:
            f.add("DELTA006", "error", f"{r['op']} row {r['id']} is outside a 'Capability: <name>' heading")
            continue
        by_cap.setdefault(r["cap"], []).append(r)
    seen: dict[str, str] = {}
    for cap, rows in by_cap.items():
        for r in rows:
            if r["id"] in seen and seen[r["id"]] != cap:
                f.add("DELTA011", "error", f"{r['id']} is used in two capabilities ({seen[r['id']]}, {cap}); IDs are project-wide")
            seen[r["id"]] = cap
            if r["op"] == "ADDED" and idx.get(r["id"]) not in (None, cap):
                f.add("DELTA001", "error", f"{r['id']} is ADDED, but another capability ({idx[r['id']]}) already uses it")
            if r["op"] == "ADDED" and r["id"] in others:
                f.add("DELTA005", "error", f"{r['id']} is also ADDED by the active change '{others[r['id']]}': take another ID")
    caps_after: dict[str, dict] = {}
    ops: dict[str, str] = {}
    touched: dict[str, set[str]] = {}
    for cap, rows in by_cap.items():
        new, problems, cap_ops = living.merge(caps.get(cap), rows, name, ch["purposes"].get(cap))
        for code, msg in problems:
            f.add(code, "error", f"[{cap}] {msg}")
        if not problems:
            for code, msg in living.validate_state(new):
                f.add(code, "error", f"[{cap}] {msg}")
            caps_after[cap] = new
        else:
            caps_after[cap] = caps.get(cap) or living.empty_cap()
        ops.update(cap_ops)
        touched[cap] = {i for i, o in cap_ops.items() if o in ("ADDED", "MODIFIED")}
    return caps_after, ops, touched


def baseline_file(project: Path, name: str) -> Path:
    return change_dir(project, name) / "baseline.json"


def read_baseline(project: Path, name: str, feat: dict, cases: list[dict] | None = None) -> tuple[list[str] | None, list[str]]:
    """The full names of the tests that existed before the change and the files that were already dirty. They live in the change
    folder (removed at archive), not in the state file; projects from before 0.1.1 kept them in the state file. An older
    baseline holds short names: they are translated to the full names of the tests in `cases`."""
    try:
        d = json.loads(baseline_file(project, name).read_text(encoding="utf-8"))
        tests, dirty, full = d.get("tests"), d.get("dirty") or [], d.get("names") == "full"
    except (OSError, ValueError):
        tests, dirty, full = feat.get("baselineTests"), feat.get("baselineDirty") or [], False
    if tests is not None and not full:
        short = set(tests)
        tests = [c["full"] for c in cases or [] if c["short"] in short]
    return tests, dirty


def tasks_fingerprint(ch: dict) -> str:
    """Hash of the task lines in tasks.md. (A small change keeps its tasks in proposal.md, which has a fingerprint already.)"""
    return fingerprint_text(tracing.task_lines(ch["tasks"]))


def out_of_scope(project: Path, layout: dict, name: str, feat: dict, text: str) -> tuple[list[str] | None, bool]:
    """(files, commits seen): the files this change touched, uncommitted or committed since its approval, that are neither tests,
    protected, build folders nor in 'Affected areas'. files is None without git; commits seen is False when only the
    uncommitted ones could be checked."""
    from common import SKIP_DIRS
    files = ledger.changed_files(project)
    if files is None:
        return None, False
    committed = ledger.committed_files(project, feat["startCommit"]) if "startCommit" in feat else None
    files = files + [c for c in committed or [] if c not in files]
    allowed = affected_paths(text)
    for folder in feat.get("archivedSince") or []:       # another change was closed in this working tree: its files are its own
        for doc in ("proposal.md", "design.md"):
            allowed += affected_paths(read(project / folder / doc) or "")
    skip = set(read_baseline(project, name, feat)[1])
    bad = []
    for rel in files:
        if rel in skip or rel == ".gitignore" or rel == STATE or rel.startswith(".tracespec/") or classify(rel, layout) in ("protected", "test"):
            continue
        if any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
            continue
        if not any(matches(rel, [a]) for a in allowed):
            bad.append(rel)
    return bad, committed is not None


# ---- the evaluation ----------------------------------------------------------------------------------------

def evaluate(project: Path, layout: dict, problems: list[str], change: str | None, gate: int, run: bool,
             matrix: bool = False, redo_approval: bool = False, fresh: bool = False):
    """All checks for one gate. Returns (findings, stats, context). context is None without a change to read. fresh: run the tests also
    when the last run still counts."""
    f = Findings()
    for p in problems:
        f.add("STATE001", "error", p, "developer")
    state = load_state(project)
    name, feat = active_change(state, change)
    if not name or not feat:
        f.add("STATE002", "error", "no active change in .tracespec.json: name one with --change NAME, or start one with "
              "/tracespec propose", "developer")
        return f, {}, None
    ch = load_change(project, name)
    stats: dict = {"change": name, "tier": "small" if feat.get("tier") == "small" else "standard"}
    ctx = {"state": state, "name": name, "feat": feat, "ch": ch, "fdir": ch["dir"]}
    if ch["proposal"] is None:
        if gate >= 1:
            f.add("SPEC000", "error", f".tracespec/changes/{name}/proposal.md does not exist")
        return f, stats, ctx

    caps = living.load_living(project)
    known = set(living.all_ids(caps)) | set(tracing.parse_tasks(ch["tasks_text"]))
    check_text(ch, known, gate, f, layout)
    caps_after, ops, touched = check_deltas(project, ch, name, caps, f)
    ctx.update(caps=caps, caps_after=caps_after, ops=ops, touched=touched)
    if gate == 2:                                    # later the sentences are approved
        clarity.check(ch["rows"], {i: c for st in caps_after.values() for i, c in st["criteria"].items()}, f.add)
    fr = sum(1 for r in ch["rows"] if r["op"] != "REMOVED" and r["id"].startswith(("FR-", "NFR-")))
    stats["rules"] = fr
    if feat.get("tier") == "small" and fr > 3:
        f.add("TIER001", "warning", f"the change touches {fr} rules, and the small tier is meant for about 3: it could be split "
              "into two changes, and it may also stay as it is", "developer")

    approved = dict(feat.get("spec") or {})
    if redo_approval:
        approved["status"] = "draft"
    fp = fingerprint_text(ch["text"])
    if approved.get("status") == "approved":
        edited = approved.get("fingerprint") != fp
        tasks_edited = approved.get("tasks") not in (None, tasks_fingerprint(ch))      # None: approved by an older version
        if edited or tasks_edited:
            now, then = living.behavior_hashes(ch["rows"]), approved.get("rows")
            if edited and (then is None or now != then):
                changed = sorted(set(now) ^ set(then or {}) | {k for k in now if k in (then or {}) and now[k] != then[k]})
                f.add("SPEC010", "error", "a delta row changed after approval"
                      + (f" ({', '.join(changed)})" if changed else "") + ": make it a new draft version (next version, "
                      "status Draft) and approve it again", "developer")
            else:
                f.add("SPEC012", "error" if gate >= 5 else "warning", ("the approved proposal was edited" if edited else
                      "the task list was edited after the approval") + ", but no delta row "
                      "changed: record it with `check.py <project> --amend --note \"...\"`")
        if gate >= 2:
            base = approved.get("baseRows") or {}
            for cap, rows in {c: [r for r in ch["rows"] if r["cap"] == c] for c in touched}.items():
                now_rows = living.living_row_hashes(caps.get(cap) or living.empty_cap())
                for r in rows:
                    if r["op"] in ("MODIFIED", "REMOVED") and base.get(r["id"]) not in (None, now_rows.get(r["id"])):
                        f.add("DELTA010", "error", f"{r['id']} changed in the living spec after this change was approved "
                              "(another change was archived): re-read it, update the delta, approve again", "developer")
    elif gate >= 3:
        f.add("GATE001", "error", "the proposal is not approved yet: tests and code wait for the approval", "developer")
    if re.search(r"^\s*Status\s*:\s*approved", "\n".join(ch["proposal"].splitlines()[:12]), re.I | re.M) \
            and approved.get("status") != "approved" and not redo_approval:
        f.add("SPEC011", "error", "the proposal says Approved but no approval is recorded in the state file", "developer")

    cases = None
    run_info = "not run"
    if gate >= 3 or run or matrix:
        fails = lambda cases: any(c["status"] in ("fail", "error") and not is_known_failing(c, layout["knownFailing"]) for c in cases)  # noqa: E731
        cases, err = run_tests(project, layout, None if fresh or run and gate < 4 else lambda cases: gate == 3 or not fails(cases))
        if err:
            f.add("TEST003", "error", "the tests could not be run: " + err, "developer")
            cases = None
        else:
            for c in cases:
                if c["status"] in ("fail", "error") and not is_known_failing(c, layout["knownFailing"]) and gate >= 4:
                    f.add("TEST003", "error", f"test fails: {c['name']} -- {c['reason']}")
            run_info = f"{len(cases)} run, {sum(1 for c in cases if c['status'] in ('fail', 'error'))} failing"
    ctx["cases"] = cases
    if gate >= 3 or matrix:
        baseline = read_baseline(project, name, feat, cases)[0]
        effective = tracing.effective_spec(caps_after, design_rows_text(ch["text"]))
        other_ac = {i for cap, st in caps.items() if cap not in caps_after for i in st["criteria"]}
        model = tracing.build(effective, ch["tasks_text"], cases, baseline, ops, other_ac, layout["knownFailing"])
        ctx["unjudged"] = steps.unjudged(project, name, feat, ch)
        stats.update(tracing.check(model, gate, bool(tracing.parse_tasks(ch["tasks_text"])), baseline is not None, f.add,
                                   ctx["unjudged"], "judged" in feat))
        stats["tests"] = len(cases) if cases is not None else None
        ctx["run_info"] = run_info
        ctx["model"] = model
    if gate >= 4:
        bad, commits_seen = out_of_scope(project, layout, name, feat, ch["text"])
        if bad:
            f.add("CHG001", "error", "changed files outside the change's 'Affected areas': " + ", ".join(bad[:8]) +
                  (" ..." if len(bad) > 8 else "") + ". Revert them, or add them to design.md (an amendment if no delta row "
                  "changes)", "developer")
        if bad is None:
            stats["scope"] = "not checked (no git)"
            f.add("CHG002", "warning", "the scope check (changed files against 'Affected areas') was skipped: this is not a "
                  "git repository", "developer")
        elif not commits_seen and approved.get("status") == "approved":
            f.add("CHG002", "warning", "the scope check saw only uncommitted files: the commit this change started from is not "
                  "recorded (an older TraceSpec approved it) or not in this clone. Compare the committed files with 'Affected "
                  "areas' yourself", "developer")
        task_rows = tracing.parse_tasks(ch["tasks_text"])
        for i, o in sorted(ops.items()):
            if o in ("ADDED", "MODIFIED") and i.startswith(("FR-", "NFR-", "AC-")):
                if not [x for d in task_rows.values() if i in d["serves"] for x in d["files"]]:
                    f.add("LINK001", "warning", f"{i} has no code recorded on its tasks: the audit cannot see code drift for "
                          "it (run --task-start before each task, --task-done after)")
    if gate >= 5:
        overview.check_overview(project, layout, name, f.add)
        built = [s for t in tracing.parse_tasks(ch["tasks_text"]).values() for s in t["symbols"]]
        if layout["strength"] and strength.measurable(built) and current.noted(project, f"{name}:strength") != strength.tree_hash(project):
            f.add("STRENGTH002", "warning", "nobody checked whether the tests notice wrong code (or the code or tests changed since): "
                  "run `check.py <project> --strength`")
    ctx["approved"] = approved
    return f, stats, ctx


# ---- detection ---------------------------------------------------------------------------------------------

def detect(project: Path) -> dict:
    has = lambda *names: any((project / n).exists() for n in names)  # noqa: E731
    junit = ".tracespec-junit.xml"
    if has("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "pytest.ini"):
        runner = ["uv", "run", "pytest"] if has("uv.lock") else ["python", "-m", "pytest"]
        return {"stack": "python", "tests": ["tests/**", "**/test_*.py", "**/*_test.py"], "code": ["**/*.py"],
                "testCmd": runner + ["-q", results.CARRY_ON, f"--junitxml={junit}"], "testEnv": {}, "junit": junit}
    if has("package.json"):
        pkg = read(project / "package.json") or ""
        tests = ["**/*.test.*", "**/*.spec.*", "test/**", "tests/**", "__tests__/**"]
        code = ["src/**", "lib/**", "app/**"]
        if "vitest" in pkg:
            return {"stack": "node (vitest)", "tests": tests, "code": code, "testEnv": {}, "junit": junit,
                    "testCmd": ["npx", "vitest", "run", "--reporter=junit", f"--outputFile={junit}"]}
        return {"stack": "node (jest; needs the jest-junit package)", "tests": tests, "code": code, "junit": junit,
                "testCmd": ["npx", "jest", "--reporters=jest-junit"],
                "testEnv": {"JEST_JUNIT_OUTPUT_DIR": ".", "JEST_JUNIT_OUTPUT_NAME": junit}}
    if has("go.mod"):
        return {"stack": "go (needs gotestsum)", "tests": ["**/*_test.go"], "code": ["**/*.go"], "testEnv": {},
                "testCmd": ["gotestsum", "--junitfile", junit, "./..."], "junit": junit}
    if has("pom.xml"):
        return {"stack": "java (maven)", "tests": ["src/test/**"], "code": ["src/main/**"], "testEnv": {},
                "testCmd": ["mvn", "-q", "test"], "junit": "target/surefire-reports/TEST-*.xml"}
    if has("build.gradle", "build.gradle.kts"):
        wrapper = ["gradlew.bat"] if sys.platform == "win32" else ["./gradlew"]
        return {"stack": "java/kotlin (gradle)", "tests": ["src/test/**"], "code": ["src/main/**"], "testEnv": {},
                "testCmd": (wrapper if has("gradlew", "gradlew.bat") else ["gradle"]) + ["test"],
                "junit": "build/test-results/test/*.xml"}
    if any(project.glob("*.sln")) or any(project.glob("**/*.csproj")):
        return {"stack": "dotnet (needs the JunitXml.TestLogger package)", "tests": ["**/*Tests/**", "**/*.Tests/**"],
                "code": ["**/*.cs"], "testEnv": {}, "junit": f"**/{junit}",      # each test project writes its own, in its folder
                "testCmd": ["dotnet", "test", "--logger", f"junit;LogFilePath={junit}"]}
    return {"stack": "unknown", "tests": [], "code": [], "testCmd": [], "testEnv": {}, "junit": junit}


# ---- commands that write -----------------------------------------------------------------------------------

def cmd_approve(project, layout, problems, kind, args) -> int:
    by, words, change = opt(args, "--by"), opt(args, "--words"), opt(args, "--change")
    if not by or not words:
        print("--approve needs --by \"name\" and --words \"the approver's exact words\"")
        return 2
    gate = 2 if kind == "change" else 5
    f, stats, ctx = evaluate(project, layout, problems, change, gate, run=gate >= 4, redo_approval=(kind == "change"), fresh="--run" in args)
    show(project, f, stats, gate)
    if f.errors or ctx is None or ctx["ch"]["proposal"] is None:
        print(f"NOT APPROVED: {f.errors} error(s) to fix first")
        return 1
    state, name, feat, ch = ctx["state"], ctx["name"], ctx["feat"], ctx["ch"]
    if kind == "change" and OPEN_ASSUMPTION.search(ch["proposal"]):
        write_atomic(ch["dir"] / "proposal.md", OPEN_ASSUMPTION.sub(r"\1confirmed\2", ch["proposal"]))
        ch = load_change(project, name)
    fp, version = fingerprint_text(ch["text"]), doc_version(ch["proposal"])
    log = ch["dir"] / "review_log.md"
    if kind == "change":
        base = {}
        for r in ch["rows"]:
            if r["op"] in ("MODIFIED", "REMOVED") and r["cap"]:
                base[r["id"]] = living.living_row_hashes(ctx["caps"].get(r["cap"]) or living.empty_cap()).get(r["id"])
        if not any(g.get("step") == "approve" for g in feat.get("gates") or []):
            start = ledger.head_commit(project)          # nothing is built before the first approval: the scope check starts here
            if start is not None:
                feat["startCommit"] = start
        feat["spec"] = {"version": version, "status": "approved", "approvedBy": [by], "approvedOn": today(),
                        "fingerprint": fp, "tasks": tasks_fingerprint(ch), "rows": living.behavior_hashes(ch["rows"]),
                        "baseRows": base}
        feat.setdefault("gates", []).append({"step": "approve", "version": version, "approvedBy": [by], "words": words,
                                             "date": today(), "note": ""})
        feat["phase"] = "apply"
        set_status_line(ch["dir"] / "proposal.md", "Approved")
        records.add(log, records.APPROVALS, ["Proposal", version, words, by, today(), "approve", fp])
        print(f"APPROVED proposal v{version} by {by}. Next: apply.")
    else:
        code = fingerprint_code(project, layout)
        feat.setdefault("gates", []).append({"step": "build", "version": version, "approvedBy": [by], "words": words,
                                             "date": today(), "note": "code " + code})
        feat["codeFingerprint"] = code
        records.add(log, records.APPROVALS, ["Build", version, words, by, today(), "build", code])
        print(f"BUILD APPROVED by {by} (code {code}). Archive it next: check.py <project> --archive")
    save_state(project, state)
    return 0


def cmd_amend(project, layout, problems, args) -> int:
    """Record an edit of an approved proposal that changed no delta row."""
    note, change = opt(args, "--note"), opt(args, "--change")
    if not note:
        print("--amend needs --note \"what changed and why\"")
        return 2
    state = load_state(project)
    name, feat = active_change(state, change)
    ch = load_change(project, name) if name else None
    approved = (feat or {}).get("spec") or {}
    if not ch or ch["proposal"] is None or approved.get("status") != "approved":
        print("there is no approved proposal to amend")
        return 2
    now, then = living.behavior_hashes(ch["rows"]), approved.get("rows")
    if then is None or now != then:
        print("NOT AN AMENDMENT: a delta row changed. Make a new draft version and approve it again")
        return 1
    old, new = approved.get("fingerprint"), fingerprint_text(ch["text"])
    old_tasks, new_tasks = approved.get("tasks"), tasks_fingerprint(ch)
    if new == old and old_tasks in (None, new_tasks):
        print("nothing to amend: the proposal and its tasks are as approved")
        return 0
    approved["fingerprint"], approved["tasks"] = new, new_tasks
    if new == old:                                       # only the task list changed
        old, new = f"tasks {old_tasks}", f"tasks {new_tasks}"
    feat.setdefault("amendments", []).append({"date": today(), "note": note, "from": old, "to": new})
    records.add(ch["dir"] / "review_log.md", records.AMENDMENTS, [today(), doc_version(ch["proposal"]), note, old, new])
    save_state(project, state)
    print(f"amendment recorded (proposal v{doc_version(ch['proposal'])} stays approved)")
    return 0


def cmd_new(project, layout, args) -> int:
    """Start a change: its entry in the state file, and the baseline of the tests that exist before it."""
    name, tier = opt(args, "--new"), opt(args, "--tier") or "standard"
    if not name or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or name == "archive" or tier not in ("small", "standard"):
        print("--new <name-in-kebab-case> [--tier small|standard] [--title \"...\"]")
        return 2
    if not layout["testCmd"]:                            # without a baseline the change would be half started
        print("\n".join(layout_step(layout_of(project)[1]).lines()))
        return 2
    state = load_state(project)
    changes = state.setdefault("changes", {})
    if name in changes or change_dir(project, name).exists():
        print(f"there is already a change '{name}'" + (" (archived)" if (changes.get(name) or {}).get("phase") == "archived" else "") +
              ": take another name")
        return 2
    others = [n for n, c in changes.items() if c.get("phase") != "archived"]
    changes[name] = {"title": opt(args, "--title") or name.replace("-", " ").capitalize(), "tier": tier, "phase": "propose",
                     "spec": {"status": "draft"}, "gates": []}
    state["activeChange"] = name
    change_dir(project, name).mkdir(parents=True, exist_ok=True)
    save_state(project, state)
    print(f"change {name} started ({tier})")
    if others:
        print(f"still unfinished: {', '.join(others)} (--change NAME works on another one)")
    targets = rest_after(args, "--context")
    if targets:                                          # what the files must keep doing: the questions and the documents build on it
        lines = context.lines(graph.build(project, inflight_graphs(project, layout)), graph.Now(project), targets)[0]
        print("\n".join(lines[:context.START] + ([f"and {len(lines) - context.START} more"] if len(lines) > context.START else [])))
    return record_baseline(project, layout, state, name)


def record_baseline(project: Path, layout: dict, state: dict, change: str | None) -> int:
    """Run the suite before the change and record the names of the existing tests."""
    name, feat = active_change(state, change)
    if not name or not feat:
        print("no active change in .tracespec.json: name one with --change NAME, or start one with /tracespec propose")
        return 2
    cases, err = results.run_tests(project, layout, verbose=True)
    if err:
        print("CANNOT RUN: " + err)
        return 2
    lost = results.incomplete(cases)
    hint = ("" if results.CARRY_ON in layout["testCmd"] or "loaded" not in lost else
            f" Add {results.CARRY_ON} to layout.testCmd, so that one such file does not stop the others.")
    if hint and all(c["reason"] == "collection failure" for c in cases):
        print(f"NOT RECORDED: {lost}, and no other test ran. Every test would look new later.{hint}")
        return 2
    dirty = ledger.changed_files(project) or []
    for old in ("baselineTests", "baselineDirty"):        # moved out of the state file
        feat.pop(old, None)
    d = baseline_file(project, name)
    d.parent.mkdir(parents=True, exist_ok=True)
    mentions = sorted(links.test_files_for(project, layout).keys() - {i for c in cases for i in c["ids"]})
    d.write_text(json.dumps({"tests": sorted({c["full"] for c in cases}), "names": "full", "dirty": dirty, "mentions": mentions}), encoding="utf-8")
    save_state(project, state)
    bad = [c for c in cases if c["status"] in ("fail", "error")]
    print(f"baseline recorded: {len(cases)} tests, {len(bad)} failing, {len(dirty)} uncommitted file(s)")
    if lost:
        print(f"WARNING: the list of tests may be incomplete: {lost}. A test that is missing in it looks new later.{hint}")
    for c in bad:
        print(f"FAIL {c['full']} -- {c['reason']}")
    if any(results.not_loaded(c) for c in bad):
        print("Repair each file that could not be loaded, or set up its environment: its tests stay unseen until then.")
    if any(not results.not_loaded(c) for c in bad):
        print("Ask the developer whether to put the names of the failing tests into layout.knownFailing.")
    return 0


def cmd_task_start(project, layout, args) -> int:
    """Start a coding attempt: log it, and note the hash of every code symbol, so --task-done can tell which ones the task touched."""
    tid, idea, by = opt(args, "--task-start"), opt(args, "--note") or "", opt(args, "--by")
    name, feat = active_change(load_state(project), opt(args, "--change"))
    if not name or not feat or not tid:
        print('--task-start T-n [--note "what this attempt does differently"] (with an active change)')
        return 2
    ch = load_change(project, name)
    tasks = tracing.parse_tasks(ch["tasks_text"])
    if tid not in tasks:
        print(f"{tid} is not in the task list")
        return 2
    log = ch["dir"] / "build_loop.md"
    tries = records.attempts(log, tid)
    if not tries or not records.is_open(tries[-1]):
        if tries and not idea:
            print(f'attempt {len(tries)} of {tid} failed ({tries[-1][3]}): say what the next one does differently, with --note "..."')
            return 2
        if len(tries) >= records.MAX_ATTEMPTS and not by:
            print(f"{tid} had {len(tries)} coding attempts: only the developer can allow another one (--by NAME)")
            return 1
        idea += f" (allowed by {by})" if by else ""
        runs, before = current.run_state(project), []
        gone = {r["id"] for r in ch["rows"] if r["op"] == "REMOVED"}
        for ac in [i for i in tasks[tid]["serves"] if i.startswith("AC-") and i not in gone]:
            r = runs.get(ac)
            before.append(f"{ac} " + ("not run" if r is None or r["stale"] else r["status"].lower()))
        n = records.start_attempt(log, tid, ", ".join(before) or "none", idea, today())
    else:
        n = len(tries)
    key = f"{name}/{tid}"
    if not current.has_snapshot(project, key):               # a second attempt adds to what the first one changed
        current.take_snapshot(project, layout, key)
    current.note(project, f"{name}:{tid}:tree", strength.tree_hash(project))
    current.note(project, f"{name}:{tid}:code", strength.code_hash(project, layout))
    print(f"{tid} started (attempt {n})")
    return 0


def cmd_task_done(project, layout, args) -> int:
    """Tick a task, but only when every criterion it serves has a passing test and nothing else broke, and record the symbols it touched."""
    tid = opt(args, "--task-done")
    state = load_state(project)
    name, feat = active_change(state, opt(args, "--change"))
    if not name or not tid:
        print("--task-done T-n (with an active change)")
        return 2
    ch = load_change(project, name)
    tasks = tracing.parse_tasks(ch["tasks_text"])
    if tid not in tasks:
        print(f"{tid} is not in the task list")
        return 2
    log = ch["dir"] / "build_loop.md"
    removed = {r["id"] for r in ch["rows"] if r["op"] == "REMOVED"}      # a removed criterion has no test any more
    acs = [i for i in tasks[tid]["serves"] if i.startswith("AC-") and i not in removed]
    if acs:
        later = {i for t, d in tasks.items() if t != tid and not d["done"] for i in d["serves"]}      # still expected to fail

        def judge(cases: list[dict]) -> tuple[list[str], list[dict], list[dict]]:
            """(criteria without a passing test, the failing tests, those of them that this task broke)"""
            passing = ledger.passing_ids(layout, cases)
            failing = [c for c in cases if c["status"] in ("fail", "error") and not is_known_failing(c, layout["knownFailing"])]
            return [a for a in acs if a not in passing], failing, [c for c in failing if not set(c["ids"]) & (later | set(acs))]

        def fine(cases: list[dict]) -> bool:
            missing, _failing, broken = judge(cases)
            return not missing and not broken

        cases, err = run_tests(project, layout, None if "--run" in args else fine)
        if err:
            print("CANNOT RUN: " + err)
            return 2
        missing, failing, broken = judge(cases)
        if missing or broken:
            why = "; ".join([f"no passing test for {', '.join(missing)}"] * bool(missing) + [f"{len(broken)} other test(s) fail"] * bool(broken))
            print(f"NOT DONE: {why}")
            for c in [c for c in failing if set(c["ids"]) & set(missing)] + broken:
                print(f"  FAIL {c['name']} -- {c['reason']}")
            if broken:
                print("  (a test that failed before the change belongs in layout.knownFailing, when the developer agrees)")
            records.end_attempt(log, tid, why)
            current.note(project, f"{name}:{tid}:tree", strength.tree_hash(project))
            return 1
    key = f"{name}/{tid}"
    touched = current.touched_since(project, layout, key)
    if touched is None:
        print(f"warning: no --task-start for {tid}, so the symbols it touched cannot be recorded (the audit will not see code drift for it)")
        touched = []
    files = sorted({s["path"] for s in touched})
    syms = [s["id"] for s in touched]
    target = ch["dir"] / "tasks.md" if ch["tasks"] is not None else ch["dir"] / "proposal.md"
    new = ledger.tick_task(read(target) or "", tid, files, syms)
    if new is None:
        print(f"{tid} has no checkbox line in {target.name}")
        return 2
    target.write_text(new, encoding="utf-8")
    current.drop_snapshot(project, key)
    records.end_attempt(log, tid, "done")
    print(f"{tid} done" + (f"; {len(syms)} symbol(s) in {len(files)} file(s)" if syms else "; no code symbol recorded"))
    return 0


# ---- findings, skipped checks and the project's own checks -------------------------------------------------

def cmd_review(project, layout, args) -> int:
    """The independent reviewer records what it found, word for word; `--review none` says that it looked and found nothing."""
    texts = [t for t in rest_after(args, "--review") if t.strip()]
    state = load_state(project)
    name, feat = active_change(state, opt(args, "--change"))
    if not texts or not name or not feat or feat.get("phase") == "archived":
        print('--review "<finding>" ["<finding>" ...] | --review none (with an active change)')
        return 2
    log = change_dir(project, name) / "review_log.md"
    none = [t.strip().lower().rstrip(".") for t in texts] in (["none"], ["no findings"])
    ids = records.add_findings(log, "IR", ["no findings"] if none else texts, *(["not a problem", "nothing found"] if none else []))
    for i in [] if none else ids:                    # for --settle: which files the finding is about
        current.note(project, f"{name}:{i}", strength.tree_hash(project))
    feat["reviewed"] = steps.reviewed_now(project, layout, feat, load_change(project, name))      # what changes from here on is reviewed again
    save_state(project, state)
    print("review recorded: no findings" if none else f"recorded: {', '.join(ids)}")
    return 0


OUTCOMES = {"fixed": "fixed", "not-a-problem": "not a problem", "follow-up": "follow-up"}


def cmd_settle(project, layout, args) -> int:
    """Write what became of findings. Only the developer can put one off; 'fixed' needs a change of the code or the tests."""
    ids, how, note, by, words = rest_after(args, "--settle"), opt(args, "--as"), opt(args, "--note"), opt(args, "--by"), opt(args, "--words")
    name, feat = active_change(load_state(project), opt(args, "--change"))
    if not ids or how not in OUTCOMES or not name or not feat:
        print('--settle IR-1 [ST-2 ...] --as fixed --note "T-n" | --as not-a-problem --note "why" | --as follow-up --by NAME --words "..."')
        return 2
    if how == "follow-up" and not (by and words) or how != "follow-up" and not note:
        print("--as follow-up needs --by and --words: the developer decides what is done later" if how == "follow-up" else f"--as {how} needs --note")
        return 2
    if how == "fixed":
        same = [i for i in ids if current.noted(project, f"{name}:{i}") == strength.tree_hash(project)]
        if same:
            print(f"NOT SETTLED: neither the code nor the tests changed since {', '.join(same)} was recorded, so it cannot be fixed")
            return 1
    missing = records.settle(change_dir(project, name) / "review_log.md", ids, OUTCOMES[how], f"{by}: {words}" if how == "follow-up" else note)
    if missing:
        print(f"not in the review log: {', '.join(missing)}")
        return 2
    print(f"settled as {OUTCOMES[how]}: {', '.join(ids)}")
    return 0


def cmd_skip(project, layout, args) -> int:
    """Go on without a check, because the developer said so. The log and the closing report name it."""
    what, by, words = opt(args, "--skip"), opt(args, "--by"), opt(args, "--words")
    state = load_state(project)
    name, feat = active_change(state, opt(args, "--change"))
    if what not in steps.SKIPPABLE or not by or not words or not name or not feat:
        print(f'--skip {" | ".join(steps.SKIPPABLE)} --by NAME --words "the developer\'s exact words" (the approval, the tests and their coverage '
              "cannot be skipped)")
        return 2
    feat.setdefault("skipped", {})[what] = f"{by}: {words}"
    save_state(project, state)
    records.add(change_dir(project, name) / "review_log.md", records.SKIPPED, [today(), what, f"{by}: {words}"])
    print(f"{what} is skipped for {name}; the closing report says so")
    return 0


def cmd_checks(project, layout, args) -> int:
    """Run the project's own checks (`checks` in .tracespec.json: lint, types, build) in the project folder."""
    state = load_state(project)
    checks = [c for c in state.get("checks") or [] if isinstance(c, dict) and c.get("cmd")]
    if not checks:
        print("no checks are configured (`checks` in .tracespec.json)")
        return 0
    failed = 0
    for c in checks:
        cmd = c["cmd"]
        try:
            p = subprocess.run(cmd if isinstance(cmd, str) else runnable(cmd, project), cwd=project, shell=isinstance(cmd, str), capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=900)
            rc, out = p.returncode, (p.stdout + p.stderr).strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            rc, out = 1, str(e)
        print(f"{'ok  ' if rc == 0 else 'FAIL'} {c.get('name') or cmd}")
        if rc:
            failed += 1
            print("\n".join("  " + line for line in out.splitlines()[-20:]))
    name, _feat = active_change(state, opt(args, "--change"))
    current.sync(project, layout)                    # a formatter may have changed files
    if name and not failed:
        current.note(project, f"{name}:checks", strength.tree_hash(project))
    return 1 if failed else 0


def build_approved(project: Path, layout: dict, state: dict, feat: dict) -> bool:
    """With `"approveBuild": true` in the state file, a change closes only after somebody approved exactly this code."""
    return state.get("approveBuild") is not True or feat.get("codeFingerprint") == fingerprint_code(project, layout)


def change_files(project: Path, layout: dict, name: str, feat: dict) -> list[str]:
    """The files this change created or changed, committed or not, as git sees them (without TraceSpec's own)."""
    files = ledger.changed_files(project) or []
    files += (ledger.committed_files(project, feat["startCommit"]) or []) if "startCommit" in feat else []
    skip = set(read_baseline(project, name, feat)[1])
    return sorted({f for f in files if f not in skip and f != ".gitignore" and classify(f, layout) != "protected" and "__pycache__" not in f})


def cmd_archive(project, layout, problems, args) -> int:
    """Close a change: merge its deltas into the living specs, lock them, and move the folder to the archive."""
    ir = opt(args, "--ir-open")                      # from before the tool kept the review log: a count given by hand
    if "--ir-open" in args and not (ir or "").isdigit():
        print("--ir-open N: the number of independent-review findings that are still open (leave it out: the review log says it)")
        return 2
    f, stats, ctx = evaluate(project, layout, problems, opt(args, "--change"), 5, run=True, fresh=True)      # nothing is locked on an older run
    show(project, f, stats, 5)
    if f.errors or ctx is None or ctx["ch"]["proposal"] is None:
        print(f"NOT ARCHIVED: {f.errors} error(s) to fix first")
        return 1
    log = read(ctx["ch"]["dir"] / "review_log.md")
    unsettled, reviews = records.open_reviews(log)
    if unsettled or int(ir or 0) > 0:
        print(f"NOT ARCHIVED: {len(unsettled) or ir} review finding(s) still open{': ' + ', '.join(unsettled) if unsettled else ''}. "
              "Settle them (--settle), then archive again")
        return 1
    if ir is None and not reviews and "review" not in (ctx["feat"].get("skipped") or {}):
        print("NOT ARCHIVED: no independent review is recorded (--review records it; check.py <project> --next)")
        return 1
    since = steps.changed_since_review(project, layout, ctx["feat"], ctx["ch"])
    if since:
        print(f"NOT ARCHIVED: changed since the last review: {', '.join(since)}. Let the reviewer look at it (check.py <project> --next)")
        return 1
    if not build_approved(project, layout, ctx["state"], ctx["feat"]):
        print("NOT ARCHIVED: approveBuild is on in .tracespec.json, and nobody approved this build (--approve build)")
        return 1
    state, name, feat, ch = ctx["state"], ctx["name"], ctx["feat"], ctx["ch"]
    caps, caps_after, touched, cases = ctx["caps"], ctx["caps_after"], ctx["touched"], ctx["cases"] or []
    drift = []
    for cap in caps_after:
        if cap not in caps:
            continue
        text = read(specs_dir(project) / cap / "spec.md") or ""
        base = store.read_baseline(project, cap)
        if base is None:
            drift.append(f"{cap}: no baseline: this spec was not written by an archive")
            continue
        probs = ledger.verify_ledger(project, cap, ledger.spec_hash(text), base["hash"])
        if probs:
            drift.append(f"{cap}: {probs[0]}")
    if drift:
        print("NOT ARCHIVED: a living spec drifted. Revert it or redo the edit through a change:\n  " + "\n  ".join(drift))
        return 1

    syms, files = current.current_symbols(project), current.current_files(project)
    change_nodes, change_edges, cap_of = links.change_graph(project, layout, name, ch, caps_after, syms, files)
    rows_by_cap: dict[str, list[str]] = {}
    for r in ch["rows"]:
        rows_by_cap.setdefault(r["cap"], []).append(f"{r['op']}:{r['id']}")
    written, notes = [], []
    for cap, state_after in caps_after.items():
        text = living.render_living(cap, state_after)
        old = store.read_baseline(project, cap)
        cn, ce = links.closure(change_nodes, change_edges, cap_of, cap)
        removed = {r["id"] for r in ch["rows"] if r["cap"] == cap and r["op"] == "REMOVED"}
        bn, be, gone = links.assemble_baseline(project, layout, cap, state_after, cn, ce, old, touched.get(cap, set()), removed, syms, files)
        notes += [f"{cap}: UNLINKED (gone): {', '.join(gone)}"] if gone else []
        d = specs_dir(project) / cap
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "spec.md", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        meta = {"capability": cap, "specHash": ledger.spec_hash(text),
                "changes": sorted(set((old or {"meta": {}})["meta"].get("changes", [])) | {name})}
        trace_hash = store.write_baseline(project, cap, bn, be, meta)
        ledger.append_ledger(project, cap, {"event": "archive", "change": name, "date": today(),
                                            "rows": sorted(rows_by_cap.get(cap, [])), "specHash": ledger.spec_hash(text),
                                            "traceHash": trace_hash})
        written.append(cap)
    for cap in sorted(set(caps) - set(caps_after)):      # other capabilities: refresh their baseline if their tests pass
        base = store.read_baseline(project, cap)
        if base and any(current.hash_now(i, syms, files, h) != h for i, (k, _t, h) in base["nodes"].items() if k in ledger.LEAF):
            ok, msgs = ledger.reconfirm(project, layout, [cap], f"automatic: archive of {name}", cases)
            notes += msgs if ok else [f"{cap}: left as drifted: {msgs[0]}"]
    current.record_run(project, cases, ledger.basis_nodes(project), layout["knownFailing"])

    dest, n = archive_dir(project) / f"{today()}-{name}", 1
    while dest.exists():                                 # the same name was archived today already: never move into its folder
        n += 1
        dest = archive_dir(project) / f"{today()}-{name}-{n}"
    words = "archived: every criterion passes, no review finding open, no file outside the affected areas"
    feat.setdefault("gates", []).append({"step": "archive", "version": doc_version(ch["proposal"]), "approvedBy": ["automatic"],
                                         "words": words, "date": today(), "note": ""})
    records.add(ch["dir"] / "review_log.md", records.APPROVALS,
                ["Archive", doc_version(ch["proposal"]), words, "automatic", today(), "archive", fingerprint_code(project, layout)])
    archive_dir(project).mkdir(parents=True, exist_ok=True)
    report = summary.closing(project, layout, name, feat, ch, ctx["model"], change_files(project, layout, name, feat))
    baseline_file(project, name).unlink(missing_ok=True)
    shutil.move(str(ch["dir"]), str(dest))
    # An archived change keeps a small stub: the approval record is in its review_log.md and the ledger, the rest is not read again.
    approved = feat.get("spec") or {}
    stub = {"title": feat.get("title"), "tier": feat.get("tier", "standard"), "phase": "archived",
            "archivedAs": dest.relative_to(project).as_posix(),
            "approvedBy": approved.get("approvedBy"), "approvedOn": approved.get("approvedOn")}
    feat.clear()
    feat.update({k: v for k, v in stub.items() if v is not None})
    current.drop_notes(project, name)
    if state.get("activeChange") == name:
        state["activeChange"] = None
    for other in state["changes"].values():
        if other.get("phase") != "archived" and "startCommit" in other:
            other.setdefault("archivedSince", []).append(feat["archivedAs"])
    save_state(project, state)
    print(f"ARCHIVED {name}: living specs updated for {', '.join(written)}; moved to {feat['archivedAs']}")
    for n in notes:
        print("  " + n)
    print("REPORT, for the developer in their language:")
    print("\n".join("  " + line for line in report))
    return 0


def cmd_overview(project, layout, problems, args) -> int:
    """Write the developer overview of a small approved change, or bring it up to date while nobody has edited it. For another change: create
    the skeleton if there is no page. A page that somebody wrote or edited is never rewritten."""
    name, feat = active_change(load_state(project), opt(args, "--change"))
    if not name or not feat:
        print("no active change: name one with --change NAME, or start one with /tracespec propose")
        return 2
    if (feat.get("spec") or {}).get("status") == "approved":
        text = overview.page(project, layout, feat.get("title") or name, load_change(project, name))
        if text and overview.outdated(project, layout, name, text):
            overview.write(project, layout, name, text)
            print(f"wrote {overview_path(project, layout, name).relative_to(project).as_posix()} from the approved proposal; it may be edited")
            return 0
    path, created = overview.create(project, layout, name, feat.get("title") or name)
    rel = path.relative_to(project).as_posix()
    print(f"created {rel}: now write its three sections (purpose, design, key components), briefly" if created
          else f"{rel} already exists: the tool never rewrites it")
    return 0


def cmd_audit(project, layout, problems, args) -> int:
    cases = None
    if "--no-run" not in args:
        cases, err = run_tests(project, layout)
        if err:
            print("CANNOT RUN: " + err + " (the audit needs a test run; use --no-run for the hash checks only)")
            return 2
    found = ledger.audit(project, layout, cases)
    errors = sum(1 for x in found if x["severity"] == "error")
    by_cap: dict[str, list[dict]] = {}
    for x in found:
        by_cap.setdefault(x["capability"], []).append(x)
    for cap in sorted(by_cap):
        print(f"[{cap}]")
        for x in by_cap[cap]:
            print(f"  {x['code']} {x['severity']} {x['message']}")
    caps = living.load_living(project)
    print(f"audit: {len(caps)} capabilit{'y' if len(caps) == 1 else 'ies'}, {errors} error(s), "
          f"{len(found) - errors} warning(s)" + (" (tests not run)" if cases is None else ""))
    return 1 if errors else 0


def cmd_strength(project, layout, args) -> int:
    """Break the code on purpose, in a copy, and report every break that no linked test notices."""
    target, limit = opt(args, "--strength"), int_opt(args, "--limit", strength.MAX_BREAKS, 1, 10000)
    if not layout["strength"]:
        print("NOT MEASURED: layout.strength is false in .tracespec.json")
        return 2
    name, feat = active_change(load_state(project), opt(args, "--change"))
    g = graph.build(project, inflight_graphs(project, layout))
    if target:
        ids = graph.resolve(g, graph.Now(project), target)
    elif feat and feat.get("phase") != "archived":
        ids = [i for i, n in g.nodes.items() if n["kind"] == "task" and i.startswith(f"{name}/")]
    else:
        print("--strength needs a target (a rule, a criterion, a file, a symbol, a capability) or an active change")
        return 2
    symbols = strength.symbols_below(g, ids)
    if not symbols:
        print(f"NOT MEASURED: no code is linked to {target or name}"
              + ("" if target else " (--task-start before a task and --task-done after it record the code)"))
        return 2
    start = (feat or {}).get("startCommit") if not target else None      # only what this change edited: the rest was there before
    edited = {p: ledger.changed_lines(project, start, p) for p in {s.split("::")[0] for s in symbols}} if start else {}
    r = strength.measure(project, layout, g, symbols, limit, edited=edited)
    f = Findings()
    for text in r["findings"]:
        f.add("STRENGTH001", "warning", text)
    print_findings(f, "")
    if r["skipped"]:
        print(f"this language is not broken yet, so not measured: {', '.join(r['skipped'])}")
    if r.get("problem"):
        print("NOT MEASURED: " + r["problem"])
        return 2
    if not target:
        current.note(project, f"{name}:strength", strength.tree_hash(project))
        state = load_state(project)
        state["changes"][name]["strength"] = {"noticed": r["noticed"], "tried": r["tried"]}
        save_state(project, state)
        open_ = records.record_breaks(change_dir(project, name) / "review_log.md", r["findings"], set(r["untried"]), strength.key)
        if open_:
            print(f"in the review log, to settle: {', '.join(open_)}")
    if r.get("nothing"):
        print("strength: there is nothing in this code to break")
        return 0
    print(f"strength: the tests noticed {r['noticed']} of {r['tried']} deliberate breaks in {r['seconds']} s"
          + (f" ({r['possible']} possible; --limit N tries more)" if r["possible"] > r["tried"] + r["invalid"] else "")
          + (f"; {r['invalid']} more did not build, so they are not counted" if r["invalid"] else ""))
    return 0


def cmd_quick(project, layout, args) -> int:
    """Accept a refactor or a bug fix without a proposal, when the files show that it is one."""
    note = opt(args, "--note")
    if not note:
        print("--quick --note \"what was wrong, or why the behaviour did not change\"")
        return 2
    building = [n for n, c in (load_state(project).get("changes") or {}).items() if c.get("phase") == "apply"]
    if building:
        print(f"NOT QUICK: {', '.join(building)} is being built in this folder, and its files cannot be told from yours. Finish it, or use "
              "a git worktree")
        return 1
    cases, err = run_tests(project, layout)
    if err:
        print("CANNOT RUN: " + err)
        return 2
    r = quick.check(project, layout, cases)
    msgs: list[str] = []
    if not r["refused"] and r["caps"]:
        ok, msgs = ledger.reconfirm(project, layout, r["caps"], f"quick, {r['kind']}: {note}", cases, r["adopt"])
        if not ok:
            r["refused"] += msgs
    if r["refused"]:
        print("\n".join(f"NOT QUICK: {why}" for why in r["refused"]))
        return 1
    print(f"QUICK OK ({r['kind']}): {sum(1 for c in cases if c['status'] == 'pass')} tests pass")
    for line in [*r["notes"], *(msgs or ["nothing to record: no rule is linked to these files, or it is recorded already"])]:
        print("  " + line)
    symbols = sorted({*r["edited"], *(s for s, _task in r["adopt"])})
    if r["kind"] in ("refactor", "bug fix") and layout["strength"] and strength.measurable(symbols):     # would the tests notice a slip?
        m = strength.measure(project, layout, graph.build(project), symbols, limit=20, budget=30)
        if m.get("problem"):
            print(f"  not measured whether the tests would notice a slip: {m['problem']}")
        elif m["findings"]:
            what = "the behaviour is the same" if r["kind"] == "refactor" else "nothing but the bug changed"
            print(f"  CAREFUL: the tests noticed only {m['noticed']} of {m['tried']} deliberate breaks in the code you edited, so they cannot "
                  f"prove that {what}. Look at these places yourself:")
            print("\n".join(f"    {text}" for text in m["findings"][:6]))
    return 0


def cmd_reconfirm(project, layout, args) -> int:
    names, note = rest_after(args, "--reconfirm"), opt(args, "--note")
    if not names or not note:
        print("--reconfirm <capability or ID>... --note \"why the behaviour did not change\"")
        return 2
    caps, unknown = ledger.capabilities_for(project, names)
    if unknown:
        print("unknown capability or ID: " + ", ".join(unknown))
        return 2
    cases, err = run_tests(project, layout)
    if err:
        print("CANNOT RUN: " + err)
        return 2
    ok, msgs = ledger.reconfirm(project, layout, caps, note, cases)
    for m in msgs:
        print(m)
    return 0 if ok else 1


# ---- commands that read ------------------------------------------------------------------------------------

def bar(done: int, total: int, width: int = 10) -> str:
    n = round(width * done / total) if total else 0
    return "[" + "#" * n + "-" * (width - n) + "]"


def cmd_list(project) -> int:
    state = load_state(project)
    rows = []
    for name, feat in (state.get("changes") or {}).items():
        ch = load_change(project, name) if feat.get("phase") != "archived" else None
        t = tracing.parse_tasks(ch["tasks_text"]) if ch else {}
        prog = (f"{sum(1 for x in t.values() if x['done'])}/{len(t)} tasks" if t
                else "finished" if feat.get("phase") == "archived" else "no tasks")
        approved = ("approved" if feat.get("phase") == "archived" or (feat.get("spec") or {}).get("status") == "approved"
                    else "draft")
        rows.append((name, feat.get("phase") or "propose", approved, prog, feat.get("tier", "standard")))
    if not rows:
        print("No changes.")
    for r in rows:
        print(f"{r[0]:<28} {r[1]:<9} {r[2]:<9} {r[3]:<14} {r[4]}")
    return 0


def layout_step(problems: list[str]) -> steps.Step:
    return steps.Step("the layout in .tracespec.json is not complete", [*problems, "find out how this project runs its tests, and "
                      "confirm it with the developer"], "workflows/discover.md")


def where(project: Path, layout: dict, problems: list[str], change: str | None) -> tuple[list[str], steps.Step]:
    """Where the change stands (lines to print) and the one next step. Runs no test, and decides from the files only."""
    state = load_state(project)
    name, feat = active_change(state, change)
    unfinished = [n for n, c in (state.get("changes") or {}).items() if c.get("phase") != "archived"]
    drift: dict[str, int] = {}
    for x in ledger.audit(project, layout, None):
        if x["severity"] == "error":
            drift[x["capability"]] = drift.get(x["capability"], 0) + 1
    drifted = ["DRIFT: " + ", ".join(f"{c} ({n})" for c, n in sorted(drift.items())) +
               ". Code, tests or a spec changed outside a change: run --audit and tell the developer (workflows/audit.md)"] if drift else []
    if not name or not feat or feat.get("phase") == "archived":
        out = [f"there is no change '{name}'"] if name and not feat else []
        out.append("no active change" + (f"; unfinished: {', '.join(unfinished)} (go on with one: --change NAME)" if unfinished else ""))
        if problems or not layout["testCmd"]:
            step = layout_step(problems)
        else:
            step = steps.Step("start a change for the request", [
                "a small edit that changes no behaviour, or a bug fix: workflows/quick.md",
                'anything else: check.py <project> --new <name> --tier small|standard --title "<title>" --go'], "workflows/propose.md")
        return out + drifted, step
    f, stats, ctx = evaluate(project, layout, problems, name, 2, run=False)
    ch, approved = ctx["ch"], (feat.get("spec") or {}).get("status") == "approved"
    tasks = tracing.parse_tasks(ch["tasks_text"])
    done = sum(1 for t in tasks.values() if t["done"])
    out = [f"{name} | {feat.get('tier', 'standard')} | " + ("no proposal yet" if ch["proposal"] is None else
           f"proposal v{doc_version(ch['proposal'])} {'approved' if approved else 'draft'}") + f" | tasks {done}/{len(tasks)}"]
    others = [n for n in unfinished if n != name]
    if others:
        out.append(f"also unfinished: {', '.join(others)}")
    if not approved:                            # after that, the change itself is what differs from the last archive
        out += drifted
    errors = [x for x in f.items if x["severity"] == "error"]
    has_baseline = read_baseline(project, name, feat)[0] is not None or baseline_file(project, name).is_file()
    if ch["proposal"] is None:
        return out, _to_propose(project, layout, name, feat, has_baseline)
    if errors:
        shown = [f"{x['code']} [{x['owner']}] {x['message']}" for x in errors[:12]]
        more = [f"... and {len(errors) - 12} more (--gate 2 lists all)"] if len(errors) > 12 else []
        return out, steps.Step("fix what the check found in the documents ([developer]: ask them)", [*shown, *more, "check.py <project> --go"],
                               "workflows/update.md" if approved else "workflows/propose.md")
    if not approved:
        return out, _to_approve(name, feat, ctx, [x["message"] for x in f.items if x["severity"] == "warning"])
    if any(x["code"] == "SPEC012" for x in f.items):
        return out, steps.Step("the approved documents were edited, but no rule or criterion changed", [
            'check.py <project> --amend --note "what changed and why" --go'], "workflows/update.md")
    gaps = Findings()
    overview.check_overview(project, layout, name, gaps.add)
    return out, steps.after_approval(steps.Situation(
        project, layout, name, feat, ch, ctx["ops"], has_baseline, state.get("checks") or [],
        [x["message"] for x in gaps.items if x["severity"] == "error"], build_approved(project, layout, state, feat)))


def _to_propose(project: Path, layout: dict, name: str, feat: dict, has_baseline: bool) -> steps.Step:
    if not has_baseline and layout["testCmd"]:
        return steps.Step("record the tests that exist before the change", auto=["--baseline"], read="workflows/discover.md", stuck=[
            "the test command in .tracespec.json does not work: correct it with the developer"])
    templates = Path(__file__).resolve().parent.parent / "templates"
    caps, small, free, page = living.load_living(project), feat.get("tier") == "small", next_ids(project), ""
    if small:
        page = read(templates / "small_proposal.md") or ""
        for old, new in (("<<change title>>", feat.get("title") or name), ("<<change-name>>", name),
                         ("AC-<<n>>", f"AC-{free['AC']}"), ("FR-<<n>>", f"FR-{free['FR']}")):
            page = page.replace(old, new)
    names = ["small_proposal.md"] if small else ["proposal.md", "delta_spec.md", "design.md", "tasks.md"]
    return steps.Step("clarify the request with the developer, then write the documents", [
        "read the code around the request, and ask what neither it nor the request answers (2 or 3 questions per turn)",
        "always ask what must never happen, and for one or two real examples (this input, this result); each answer is a Q row, word for word",
        "a usual choice that the project itself shows, with nothing at risk, is not a question but an assumption (ASM-n, open): the approval confirms it",
        "every rule gets a criterion with real values and an exact result, and one exactly at each limit (\"over 100\": what happens at 100?)",
        f"write .tracespec/changes/{name}/" + ("proposal.md, one document," if small else " (proposal.md, specs/<capability>/spec.md, design.md, tasks.md)")
        + f" from {templates.as_posix()}/: {', '.join(names)}", "check.py <project> --go",
        *steps.brief(["living specs: " + (", ".join(f"{c} ({len(st['rules'])} rules)" for c, st in caps.items()) or "none yet")
                      + (" in .tracespec/specs/<capability>/spec.md" if caps else ""),
                      "next free IDs: " + ", ".join(f"{k}-{n}" for k, n in free.items())])], "workflows/propose.md",
                      page=f"The template, with the name, the title and the numbers filled in:\n\n{page}" if page else "")


def _to_approve(name: str, feat: dict, ctx: dict, unclear: list[str]) -> steps.Step:
    ch, version = ctx["ch"], doc_version(ctx["ch"]["proposal"])
    screen = summary.proposal(feat.get("title") or name, version, ch, ctx["caps"], affected_areas(ch["text"]), unclear)
    return steps.Step("ask the developer for the approval", [
        *(["make the sentences under 'Not clear yet' exact, or leave one as it is and let the developer see it"] if unclear else []),
        "show them this, in their language:", *steps.brief(screen), f'ask the one question: "Approve the proposal v{version}?"',
        'check.py <project> --approve change --by "<name>" --words "<their exact words>" --go'], "workflows/propose.md, step 4")


def cmd_next(project, layout, problems, args) -> int:
    """Print where the change stands and the one next step. Changes nothing."""
    out, step = where(project, layout, problems, opt(args, "--change"))
    print("\n".join(out + step.lines()))
    return 0


def cmd_go(project, layout, problems, args) -> int:
    """Do every step that needs no judgement, one after the other, and stop at the first one that does."""
    change = opt(args, "--change")
    which, ran = ["--change", change] if change else [], []
    while True:
        out, step = where(project, layout, problems, change)
        if step.auto is None:
            print("\n".join(out + step.lines()))
            return 0
        if step.auto in ran:                         # it ran, and the same step is still the next one: nobody can go on by themselves
            print("\n".join(out + [f"STOPPED: {step.title}: check.py <project> {' '.join(step.auto)} did not pass (its output is above)"]
                            + [f"  - {s}" for s in step.stuck] + ([f"  how: {step.read}"] if step.read else [])))
            return 1
        ran.append(step.auto)
        print(f"> {' '.join(step.auto)}")
        if dispatch(project, layout, problems, step.auto + which) == 0 and step.auto[0] == "--archive":
            return 0                                 # the change is closed; the next one is another request


def cmd_show(project, args) -> int:
    state = load_state(project)
    name, feat = active_change(state, opt(args, "--show"))
    if not feat:
        print(f"{name}: no such change")
        return 2
    if feat.get("phase") == "archived":
        print(f"{name} is archived: {feat.get('archivedAs')}")
        return 0
    ch = load_change(project, name)
    caps = living.load_living(project)
    print(f"{name}  ({feat.get('phase', 'propose')}, {feat.get('tier', 'standard')}, "
          f"proposal v{doc_version(ch['proposal'] or '')})")
    by_cap: dict[str, list[dict]] = {}
    for r in ch["rows"]:
        by_cap.setdefault(r["cap"] or "(no capability)", []).append(r)
    for cap, rows in by_cap.items():
        print(f"  {cap}")
        for r in rows:
            c = r["cells"]
            text = c[2] if r["id"].startswith("AC-") and len(c) > 2 else (c[1] if len(c) > 1 else "")
            print(f"    {r['op']:<8} {r['id']:<7} {text}")
            if "--diff" in args and r["op"] == "MODIFIED":
                tbl = living.table_of(r["id"])
                old = (caps.get(cap) or living.empty_cap())[tbl].get(r["id"]) if tbl else None
                if old:
                    print(f"      - {old[2] if tbl == 'criteria' else old[1]}")
                    print(f"      + {text}")
    return 0


def cmd_view(project, layout) -> int:
    state = load_state(project)
    print(f"tracespec: {project.name}")
    print("\nActive changes")
    shown = False
    for name, feat in (state.get("changes") or {}).items():
        if feat.get("phase") == "archived":
            continue
        shown = True
        ch = load_change(project, name)
        t = tracing.parse_tasks(ch["tasks_text"])
        done = sum(1 for x in t.values() if x["done"])
        approved = "approved" if (feat.get("spec") or {}).get("status") == "approved" else "draft"
        print(f"  {name:<26} {feat.get('phase', 'propose'):<8} {approved:<9} {bar(done, len(t))} {done}/{len(t)} tasks")
    if not shown:
        print("  none")
    print("\nCapabilities")
    caps = living.load_living(project)
    found = ledger.audit(project, layout, None)
    for cap, st in caps.items():
        errs = [x for x in found if x["capability"] == cap and x["severity"] == "error"]
        status = "ok" if not errs else f"DRIFT ({len(errs)})"
        print(f"  {cap:<26} {len(st['rules'])} rules, {len(st['criteria'])} criteria, "
              f"{len(st['withdrawn'])} withdrawn   {status}")
    if not caps:
        print("  none yet (the first archive creates one)")
    runs = current.run_state(project)
    stale = sorted(a for a, r in runs.items() if r["stale"])
    print(f"\nTest results: {len(runs)} criteria recorded, {len(stale)} stale"
          + (f" ({', '.join(stale[:8])})" if stale else ""))
    print("(hash checks only; run --audit for the full audit with tests)")
    return 0


def cmd_init(folder: Path) -> int:
    """Create .tracespec.json from detect(): the layout a developer would otherwise have to write by hand."""
    if not folder.is_dir():
        print(f"{folder}: not a folder")
        return 2
    existing = find_project(folder)
    if existing is not None:
        print(f"{existing / STATE} already exists" + ("" if existing == folder else f" (this folder is inside that project)")
              + ": nothing changed. `check.py <project> --doctor` checks it")
        return 2
    found = detect(folder)
    layout = {k: found[k] for k in ("tests", "code", "testCmd", "testEnv", "junit")}
    state = {"process": "tracespec", "processVersion": "2.0", "activeChange": None, "changes": {}, "layout": layout}
    write_atomic(folder / STATE, json.dumps(state, indent=2))
    print(f"created {STATE}: {found['stack']}" + ("" if found["stack"] == "unknown" else " project"))
    print(f"  tests:    {', '.join(layout['tests']) or '(none found)'}")
    print(f"  code:     {', '.join(layout['code']) or '(none found)'}")
    print(f"  test cmd: {' '.join(layout['testCmd']) or '(none found)'}")
    if found["stack"] == "unknown":
        recognised = []

        for child in sorted(folder.iterdir(), key=lambda path: path.name.lower()):
            if child.is_dir():
                child_found = detect(child)
                if child_found["stack"] != "unknown":
                    recognised.append((child.name, child_found["stack"]))

        if recognised:
            print("Recognised subfolders:")
            for name, stack in recognised:
                print(f"  {name}: {stack}")

            print(
                "Choose one: delete this .tracespec.json and run `check.py <subfolder> --init` in the part you want to work on, "
                "or keep it and write one test command for the whole repository into its layout (see docs/customization.md)."
            )
        else:
            print("The stack was not recognised: edit layout in .tracespec.json (tests, code, testCmd, junit; see docs/customization.md).")
    elif "needs" in found["stack"]:
        print(f"Note: {found['stack']}.")
    print("Next: `check.py <folder> --doctor` to check the setup, then /tracespec propose <your request> in Claude Code.")
    return 0


def next_ids(project: Path) -> dict[str, int]:
    """The next free number of every project-wide ID: over the living specs, all changes in progress and the names of the tests. An old
    test may carry a number of another list, and must not count for a new criterion."""
    layout, _ = layout_of(project)
    used = set(living.all_ids(living.load_living(project)))
    used |= {i for name in results.names_seen(project) for i in test_ids(name)}
    used |= {i for s in current.current_symbols(project).values() if classify(s["path"], layout) == "test" for i in test_ids(s["name"])}
    root = changes_dir(project)
    if root.is_dir():
        for d in root.iterdir():
            if d.is_dir() and d.name != "archive":
                used |= {r["id"] for r in load_change(project, d.name)["rows"]}
    return {k: max([int(i.split("-")[1]) for i in used if i.startswith(k + "-")], default=0) + 1 for k in ("FR", "NFR", "AC", "NG")}


def cmd_next_id(project, args) -> int:
    prefix = opt(args, "--next-id")
    if prefix not in ("FR", "NFR", "AC", "NG"):
        print("--next-id FR | NFR | AC | NG")
        return 2
    print(f"{prefix}-{next_ids(project)[prefix]}")
    return 0


# ---- the live layer and the query -------------------------------------------------------------------------

def inflight_graphs(project: Path, layout: dict) -> list[tuple]:
    """The graph of every change that is not archived yet: [(name, nodes, edges, cap_of, ops)]."""
    state = load_state(project)
    caps = living.load_living(project)
    syms, files = current.current_symbols(project), current.current_files(project)
    out = []
    for name, feat in (state.get("changes") or {}).items():
        if feat.get("phase") == "archived":
            continue
        ch = load_change(project, name)
        if ch["proposal"] is None:
            continue
        caps_after, ops, _touched = check_deltas(project, ch, name, caps, Findings())
        nodes, edges, cap_of = links.change_graph(project, layout, name, ch, caps_after, syms, files)
        out.append((name, nodes, edges, cap_of, ops))
    return out


def cmd_sync(project, layout, args) -> int:
    stats = current.sync(project, layout)
    if "--quiet" not in args:
        print(f"synced: {stats['files']} file(s), {stats['rehashed']} rehashed, {stats['reparsed']} re-resolved, {stats['gone']} gone")
    return 0


def cmd_trace(project, layout, args) -> int:
    flag = "--trace" if "--trace" in args else "--impact"
    target = opt(args, flag)
    if not target or target.startswith("--"):
        print(f"{flag} <target>: a rule or criterion ID, a test name, a task (T-2), a file, file::symbol, file:line, a ticket, a capability")
        return 2
    depth = int_opt(args, "--depth", 8, 1, 50)
    limit = int_opt(args, "--limit", 120, 1, 10000)
    g = graph.build(project, inflight_graphs(project, layout))
    now = graph.Now(project)
    ids = graph.resolve(g, now, target)
    if not ids:
        print(f"nothing found for '{target}' (try a rule or criterion ID, a test name, a task like T-2, a file, file::symbol, "
              "file:line, a ticket or a capability)")
        return 1
    mode = "up" if "--up" in args else "down" if "--down" in args else "story" if "--story" in args else "both"
    lines, shown = graph.render(g, now, ids[:12], mode, depth, limit)
    if "--json" in args:
        print(json.dumps(graph.to_json(g, now, shown, ids[:12]), indent=2))
    elif "--mermaid" in args:
        print(graph.to_mermaid(g, now, shown))
    else:
        print("\n".join(lines))
        if len(ids) > 12:
            print(f"({len(ids)} matches; showing 12. Be more specific.)")
    return 0


def cmd_context(project, layout, args) -> int:
    targets = rest_after(args, "--context")
    if not targets:
        print("--context <file | file::symbol | file:line | ID>...")
        return 2
    lines, found = context.lines(graph.build(project, inflight_graphs(project, layout)), graph.Now(project), targets)
    print("\n".join(lines))
    return 0 if found else 1


def cmd_export(project, layout, problems, args) -> int:
    out = opt(args, "--export")
    if not out or out.startswith("--"):
        print("--export FILE [--living]")
        return 2
    if "--living" in args:
        text = graph.living_matrix(graph.build(project, []), graph.Now(project), living.load_living(project))
    else:
        f, stats, ctx = evaluate(project, layout, problems, opt(args, "--change"), 3, run=True, matrix=True)
        if ctx is None or not ctx.get("model"):
            print_findings(f)
            return 2
        text = tracing.matrix(ctx["model"], ctx["feat"].get("title") or ctx["name"],
                              (ctx.get("approved") or {}).get("version") or "draft", ctx.get("run_info", ""))
    Path(out).write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return 0


def cmd_install_hooks(project) -> int:
    """Git hooks that keep the live layer current after a commit, merge or checkout. They never block."""
    hooks = project / ".git" / "hooks"
    if not (project / ".git").is_dir():
        print("not a git repository (or a worktree): nothing installed")
        return 2
    hooks.mkdir(exist_ok=True)
    # the Python that runs this command: a bare "python" is missing on many systems, and the hook would fail without a word
    python, tools = Path(sys.executable).as_posix(), Path(__file__).resolve().parent.as_posix()
    sync_args = [f"{tools}/check.py", project.as_posix(), "--sync", "--quiet"]
    sync = f'"{python}" "{sync_args[0]}" "{sync_args[1]}" --sync --quiet'
    block = ("# tracespec:begin\n"
             f"{sync} >/dev/null 2>&1 || true\n"
             "# tracespec:end\n")
    for name in ("post-commit", "post-merge", "post-checkout"):
        p = hooks / name
        text = p.read_text(encoding="utf-8") if p.is_file() else "#!/bin/sh\n"
        if "# tracespec:begin" in text:
            text = re.sub(r"# tracespec:begin.*?# tracespec:end\n", lambda m: block, text, flags=re.S)
        else:
            text = text.rstrip("\n") + "\n" + block
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        try:
            os.chmod(p, 0o755)
        except OSError:
            pass
    print("installed git hooks: post-commit, post-merge, post-checkout (each runs --sync, never blocks)")
    print("optional, for Claude Code: add this to .claude/settings.local.json (the paths are of this computer). The first hook tells Claude, in")
    print("every session, which rules cover the code it reads or edits; the second refreshes the live layer after every edit:")
    print(json.dumps({"hooks": {
        "PreToolUse": [{"matcher": "Read|Edit|Write|MultiEdit", "hooks": [
            {"type": "command", "command": python, "args": [f"{tools}/context.py"], "timeout": 10}]}],      # args: no shell reads it
        "PostToolUse": [{"matcher": "Edit|Write|MultiEdit", "hooks": [{"type": "command", "command": python, "args": sync_args}]}]}},
        indent=2))
    return 0


# ---- main --------------------------------------------------------------------------------------------------

def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    if not argv:
        print(__doc__)
        return 2
    if any(a in ("-h", "--help") for a in argv):
        print(__doc__)
        return 0
    if any(a in ("--version", "-V") for a in argv):
        print(read(Path(__file__).resolve().parent.parent / "VERSION") or "unknown", end="")
        return 0
    unknown = [a for a in argv if a.startswith("--") and a not in KNOWN_FLAGS]
    if unknown:
        print(f"unknown option {unknown[0]} (check.py --help lists them)")
        return 2
    if argv[0].startswith("--") and argv[0] not in ("--fingerprint", "--detect", "--doctor"):
        print(f"the project folder comes first: check.py <project> {argv[0]} ...")
        return 2
    try:
        return run(argv)
    except (StateError, DocumentError, UsageError) as e:
        print(e)
        return 2


def run(argv: list[str]) -> int:
    if argv[0] == "--fingerprint" and len(argv) == 2:
        text = read(Path(argv[1]))
        if text is None:
            print(f"cannot read {argv[1]}")
            return 2
        print(fingerprint_text(text))
        return 0
    if argv[0] == "--detect" and len(argv) == 2:
        print(json.dumps(detect(Path(argv[1]).resolve()), indent=2))
        return 0

    if "--init" in argv:
        return cmd_init(Path(argv[0]).resolve())
    if "--doctor" in argv:
        import doctor
        start = Path.cwd() if argv[0] == "--doctor" else Path(argv[0])
        code, text = doctor.report(doctor.doctor(find_project(start), run="--no-run" not in argv))
        print(text)
        return code

    project = find_project(argv[0])
    if project is None:
        print(f"{argv[0]}: no {STATE} in this folder or above it (check.py <folder> --init sets one up)")
        if "--next" in argv or "--new" in argv:
            print("\n".join(steps.Step("set the project up", ["check.py <folder> --init", "confirm the layout with the developer"],
                                       "workflows/discover.md").lines()))
        return 2
    args = argv[1:]
    layout, problems = layout_of(project)
    if "--fingerprint" in args and args[args.index("--fingerprint") + 1:] == ["code"]:
        print(fingerprint_code(project, layout))
        return 0
    try:
        current.sync(project, layout)          # the live layer follows the working tree on every command
    except Exception:                                # a broken cache must never stop a command
        pass
    if "--go" not in args:
        return dispatch(project, layout, problems, args)
    args.remove("--go")                              # after a command: do that first, then go on
    change = opt(args, "--change")
    if [a for a in args if a.startswith("--") and a != "--change"]:
        rc = dispatch(project, layout, problems, args)
        if rc:
            return rc
        change = change or opt(args, "--new")
    return cmd_go(project, layout, problems, ["--change", change] if change else [])


def dispatch(project: Path, layout: dict, problems: list[str], args: list[str]) -> int:
    """Run one command on a project."""
    change = opt(args, "--change")
    if "--next" in args:
        return cmd_next(project, layout, problems, args)
    if "--new" in args:
        return cmd_new(project, layout, args)
    if "--baseline" in args:
        return record_baseline(project, layout, load_state(project), change)
    if "--approve" in args:
        kind = {"spec": "change"}.get(opt(args, "--approve"), opt(args, "--approve"))
        if kind not in ("change", "build"):
            print("--approve change | build")
            return 2
        return cmd_approve(project, layout, problems, kind, args)
    for flag, fn in (("--archive", cmd_archive), ("--amend", cmd_amend)):
        if flag in args:
            return fn(project, layout, problems, args)
    if "--overview" in args:
        return cmd_overview(project, layout, problems, args)
    if "--audit" in args:
        return cmd_audit(project, layout, problems, args)
    if "--strength" in args:
        return cmd_strength(project, layout, args)
    for flag, fn in (("--quick", cmd_quick), ("--review", cmd_review), ("--settle", cmd_settle), ("--skip", cmd_skip), ("--checks", cmd_checks)):
        if flag in args:
            return fn(project, layout, args)
    if "--reconfirm" in args:
        return cmd_reconfirm(project, layout, args)
    if "--task-start" in args:
        return cmd_task_start(project, layout, args)
    if "--task-done" in args:
        return cmd_task_done(project, layout, args)
    if "--list" in args:
        return cmd_list(project)
    if "--show" in args:
        return cmd_show(project, args)
    if "--view" in args:
        return cmd_view(project, layout)
    if "--trace" in args or "--impact" in args:
        return cmd_trace(project, layout, args)
    if "--context" in args:
        return cmd_context(project, layout, args)
    if "--export" in args:
        return cmd_export(project, layout, problems, args)
    if "--sync" in args:
        return cmd_sync(project, layout, args)
    if "--install-hooks" in args:
        return cmd_install_hooks(project)
    if "--next-id" in args:
        return cmd_next_id(project, args)

    gate = int_opt(args, "--gate", 0, 0, 5)
    f, stats, ctx = evaluate(project, layout, problems, change, gate, run="--run" in args or gate >= 4,
                             matrix="--matrix" in args, fresh="--run" in args)
    rc = finish(project, f, stats, gate)
    if gate >= 3 and rc == 0:                   # for --next: this gate passed for these files
        current.note(project, f"{ctx['name']}:gate{min(gate, 4)}", steps.evidence(project, ctx["ch"]))
        if gate == 3:                           # the reviewer looks at these first
            feat, judged = ctx["feat"], steps.criteria_hashes(ctx["ch"])
            early = {i for i in feat.get("passedBefore") or [] if i in judged and i not in ctx["unjudged"]}
            early |= {x["message"].split(":")[0] for x in f.items if x["code"] == "TEST006"}
            feat["passedBefore"], feat["judged"] = sorted(early, key=living.id_key), judged
            save_state(project, ctx["state"])
    if "--matrix" in args and ctx and ctx.get("model"):
        print(tracing.matrix(ctx["model"], ctx["feat"].get("title") or ctx["name"],
                             (ctx.get("approved") or {}).get("version") or "draft", ctx.get("run_info", "")))
    return rc


def finish(project: Path, f: Findings, stats: dict, gate: int) -> int:
    show(project, f, stats, gate)
    print(f"{f.errors} error(s)" + (f"; {json.dumps(stats)}" if stats else ""))
    return 1 if f.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
