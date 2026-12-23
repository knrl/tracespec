"""The ledger, the audit and reconfirm for the living specs. Standard library only.

Per capability, next to its spec.md (all written only by check.py, all in the protected paths):
  trace.db       the baseline graph (store.py): rows, links, and a hash for every symbol and file, as at the last archive
  history.jsonl  an append-only ledger; each line holds the hash of the line before it, the hash of spec.md and the hash of
                 the baseline, so a hand edit of the spec, the database or the ledger breaks the chain

Tamper-evident, not tamper-proof: any edit outside the process shows up as a finding from `--audit`.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import current
import links
import living
import store
from common import SKIP_DIRS, classify, criterion_result, fingerprint_text, read_document, specs_dir, write_atomic

LEAF = ("symbol", "test", "file")
ROW_KINDS = ("rule", "criterion", "nongoal")


def spec_hash(text: str) -> str:
    return fingerprint_text(text)


def line_hash(line: str) -> str:
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:16]


def cap_path(project: Path, cap: str) -> Path:
    return specs_dir(project) / cap


# ---- history.jsonl -----------------------------------------------------------------------------------------

def ledger_lines(project: Path, cap: str) -> list[str]:
    try:
        text = (cap_path(project, cap) / "history.jsonl").read_text(encoding="utf-8")
    except OSError:
        return []
    return [l for l in text.split("\n") if l.strip()]


def passing_ids(layout: dict, cases: list[dict] | None) -> set[str]:
    """Criteria with a passing test and no failing test. One failing test that names a criterion is enough to uncover it
    (a test listed in layout.knownFailing is ignored)."""
    by_id: dict[str, list[dict]] = defaultdict(list)
    for c in cases or []:
        for i in c["ids"]:
            by_id[i].append(c)
    return {i for i, cs in by_id.items() if criterion_result(cs, layout.get("knownFailing") or ()) == "PASS"}


def index_path(project: Path) -> Path:
    return specs_dir(project) / "index.json"


def read_index(project: Path) -> list[str] | None:
    """The capabilities an archive or reconfirm has ever written, or None for a project from before the index existed.
    It lets the audit notice a capability folder that was deleted."""
    try:
        data = json.loads(index_path(project).read_text(encoding="utf-8"))
        return [c for c in data.get("capabilities", []) if isinstance(c, str)]
    except (OSError, ValueError, AttributeError):
        return None


def note_capability(project: Path, cap: str) -> None:
    known = read_index(project)
    fresh = known is None
    if fresh:                               # first time: everything that already has a ledger
        root = specs_dir(project)
        known = [d.name for d in root.iterdir() if d.is_dir() and (d / "history.jsonl").is_file()] if root.is_dir() else []
    if fresh or cap not in known:
        known = sorted({*known, cap})
        write_atomic(index_path(project), json.dumps({"capabilities": known}, indent=2) + "\n")


def append_ledger(project: Path, cap: str, entry: dict) -> None:
    lines = ledger_lines(project, cap)
    prev = line_hash(lines[-1]) if lines else "genesis"
    line = json.dumps(dict(entry, seq=len(lines) + 1, prev=prev), sort_keys=True)
    p = cap_path(project, cap)
    p.mkdir(parents=True, exist_ok=True)
    with open(p / "history.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
    note_capability(project, cap)


def verify_ledger(project: Path, cap: str, current_spec_hash: str, current_trace_hash: str | None = None) -> list[str]:
    try:
        lines = ledger_lines(project, cap)
    except UnicodeDecodeError:
        return ["the ledger (history.jsonl) is not valid UTF-8 text"]
    if not lines:
        return ["the ledger (history.jsonl) is missing or empty"]
    problems: list[str] = []
    prev = "genesis"
    last: dict = {}
    for n, line in enumerate(lines, 1):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            return [f"ledger line {n} is not valid JSON"]
        if not isinstance(entry, dict):
            return [f"ledger line {n} is not a JSON object"]
        if entry.get("seq") != n:
            problems.append(f"ledger line {n} has seq {entry.get('seq')}")
        if entry.get("prev") != prev:
            problems.append(f"ledger line {n} does not continue the chain: an earlier line was changed or removed")
        prev = line_hash(line)
        last = entry
    if last.get("specHash") != current_spec_hash:
        problems.append("spec.md differs from the hash in the last ledger line")
    if current_trace_hash is not None and last.get("traceHash") != current_trace_hash:
        problems.append("trace.db differs from the hash in the last ledger line: it was changed outside an archive")
    return problems


# ---- git and tasks -----------------------------------------------------------------------------------------

def _porcelain_paths(out: str, project: Path) -> list[str]:
    """Paths from `git status --porcelain -z`, relative to the project (git reports them from the repository root) and
    without the files outside it."""
    try:
        prefix = subprocess.run(["git", "-C", str(project), "rev-parse", "--show-prefix"], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        prefix = ""
    parts, paths, i = out.split("\0"), [], 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        if entry[0] in "RC":                 # a rename or copy lists the old path next
            i += 1
        path = entry[3:]
        if prefix:
            if not path.startswith(prefix):
                continue
            path = path[len(prefix):]
        paths.append(path)
    return paths


def changed_files(project: Path) -> list[str] | None:
    """Files git reports as changed or new, or None when this is not a git repository."""
    try:
        p = subprocess.run(["git", "-C", str(project), "-c", "core.quotepath=false", "status", "--porcelain", "-uall", "-z"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    return _porcelain_paths(p.stdout, project)


def _git(project: Path, *args: str) -> str | None:
    """The output of a git command run in the project, or None when it fails."""
    try:
        p = subprocess.run(["git", "-C", str(project), "-c", "core.quotepath=false", *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 else None


def head_commit(project: Path) -> str | None:
    """The commit the project is at, "" when nothing is committed yet, or None when this is not a git repository."""
    if _git(project, "rev-parse", "--is-inside-work-tree") is None:
        return None
    return (_git(project, "rev-parse", "--verify", "-q", "HEAD") or "").strip()


def changed_lines(project: Path, start: str, rel: str) -> set[int] | None:
    """The numbers of the lines of a file that are new or edited since a commit, and of those next to a deleted one; None when that is
    every line, or git cannot tell."""
    if _git(project, "cat-file", "-e", f"{start}:./{rel}") is None:
        return None
    diff = _git(project, "diff", "--no-ext-diff", "--no-color", "-U0", start, "--", rel)
    if diff is None:
        return None
    out: set[int] = set()
    for first, count in re.findall(r"(?m)^@@ -\S+ \+(\d+)(?:,(\d+))? @@", diff):
        out.update(range(int(first), int(first) + (int(count or 1) or 2)))
    return out


def _default_branch_ref(project: Path) -> str | None:
    """The default branch when another branch is checked out: what it holds was not committed for this change, but arrived by
    a merge or a rebase. The remote one when there is one, since a local one may hold this change's own commits."""
    branch = (_git(project, "symbolic-ref", "-q", "--short", "HEAD") or "").strip()
    remote = (_git(project, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD") or "").strip()
    names = [remote.split("/", 1)[1]] if "/" in remote else ["main", "master"]
    if not branch or branch in names:
        return None
    for ref in [f"refs/remotes/origin/{n}" for n in names] + [f"refs/heads/{n}" for n in names]:
        if _git(project, "rev-parse", "--verify", "-q", ref) is not None:
            return ref
    return None


def committed_files(project: Path, start: str) -> list[str] | None:
    """Files that commits since `start` ("" for the first commit) changed and that still differ from it, relative to the project.
    None when git cannot tell, for example because the commit is not in this clone."""
    exclude = [f"^{r}" for r in (start, _default_branch_ref(project)) if r]
    out = _git(project, "log", "--no-merges", "--relative", "--name-only", "-M", "--format=", "-z", "HEAD", *exclude, "--", ".")
    if out is None:
        return None if start or head_commit(project) else []
    files = {f.strip("\n") for f in out.split("\0")} - {""}
    if not start:
        return sorted(f for f in files if (project / f).exists())
    diff = _git(project, "diff", "--name-only", "--no-renames", "--relative", "-z", start, "--", ".")
    return None if diff is None else sorted(files & set(diff.split("\0")))


def code_of_change(project: Path, layout: dict, feat: dict, recorded: list[str]) -> dict[str, str]:
    """The code and test files of a change -> their hash, "" for one that is gone: those that git reports as changed or new since the start
    commit, also when they were changed already before it began, and those recorded on its tasks. Without git: all code and test files."""
    files = current.current_files(project)
    changed = changed_files(project)
    if changed is None:
        names = {*files, *recorded}
    else:
        names = {*changed, *recorded, *((committed_files(project, feat["startCommit"]) or []) if "startCommit" in feat else [])}
    counts = lambda f: f in files or not (project / f).exists() and not SKIP_DIRS & set(f.split("/"))  # noqa: E731    (no build output)
    return {f: files.get(f, "") for f in names if classify(f, layout) in ("code", "test") and counts(f)}


def since_start(project: Path, start: str | None) -> tuple[list[str], list[str]] | None:
    """(the tracked files that this change made differ from the commit it started from, the new files that git does not know), relative to
    the project. None when that commit is not known or not in this repository."""
    names = lambda commit: _git(project, "diff", "--name-only", "--no-renames", "--relative", "-z", commit, "--", ".")  # noqa: E731
    differ = names(start) if start else None
    if differ is None:
        return None
    changed, committed = set(differ.split("\0")) - {""}, committed_files(project, start)
    if committed is not None:                            # not what a merge or a rebase brought in
        changed &= {*committed, *(names("HEAD") or "").split("\0")}
    new = (_git(project, "ls-files", "--others", "--exclude-standard", "-z") or "").split("\0")
    return sorted(changed), sorted(f for f in new if f and not SKIP_DIRS & set(f.split("/")))


def tick_task(tasks_text: str, tid: str, files: list[str], syms: list[str]) -> str | None:
    """The tasks text with T-n ticked and its files and symbols recorded; None if the task is not found."""
    import tracing
    out, hit = [], False
    for line in tasks_text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^(\s*[-*]\s*)\[( |x|X)\](\s+)(T-\d+)\b(.*)$", line)
        if m and m.group(4) == tid and not hit:
            body = tracing.split_progress(m.group(5))[0]
            line = f"{m.group(1)}[x]{m.group(3)}{tid}{body}"
            if files:
                line += f" files: {', '.join(files)}"
            if syms:
                line += f" symbols: {tracing.SYM_SEP.join(syms)}"
            hit = True
        out.append(line)
    return "\n".join(out) if hit else None


# ---- reading a baseline ------------------------------------------------------------------------------------

def parents_of(base: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for s, d, _k in base["edges"]:
        out[s].append(d)
    return out


def affected(base: dict, node: str) -> tuple[list[str], list[str]]:
    """(rules, criteria) a node serves: climb through the tasks and criteria that point at it."""
    parents = parents_of(base)
    seen, stack = {node}, [node]
    while stack:
        n = stack.pop()
        for p in parents.get(n, []):
            if p not in seen and p in base["nodes"] and base["nodes"][p][0] in ("task", "criterion", "rule", "design"):
                seen.add(p)
                stack.append(p)
    rules = sorted((i for i in seen if base["nodes"].get(i, ("",))[0] == "rule"), key=living.id_key)
    crit = sorted((i for i in seen if base["nodes"].get(i, ("",))[0] == "criterion"), key=living.id_key)
    return rules, crit


def basis_nodes(project: Path) -> dict[str, dict[str, str]]:
    """criterion -> the test and code nodes its result depends on, with their recorded hashes (for marking a run stale when one of them
    changes)."""
    out: dict[str, dict[str, str]] = {}
    root = specs_dir(project)
    names = sorted(d.name for d in root.iterdir() if d.is_dir()) if root.is_dir() else []
    for cap in names:
        base = store.read_baseline(project, cap)
        if not base:
            continue
        children: dict[str, list[str]] = defaultdict(list)
        covers_of: dict[str, list[str]] = defaultdict(list)        # criterion -> the rules it covers (one pass, not one per criterion)
        for s, d, k in base["edges"]:
            children[d].append(s)
            if k == "covers":
                covers_of[s].append(d)
        for ac, (kind, _t, _h) in base["nodes"].items():
            if kind != "criterion":
                continue
            rules = covers_of.get(ac, [])
            nodes, stack = set(), [ac, *rules]
            while stack:
                n = stack.pop()
                for c in children.get(n, []):
                    if c in nodes:
                        continue
                    if base["nodes"].get(c, ("",))[0] in LEAF or base["nodes"].get(c, ("",))[0] == "task":
                        nodes.add(c)
                        stack.append(c)
            out[ac] = {n: base["nodes"][n][2] for n in sorted(nodes) if base["nodes"][n][0] in LEAF}
    return out


# ---- audit -------------------------------------------------------------------------------------------------

def _finding(cap: str, code: str, severity: str, message: str) -> dict:
    return {"capability": cap, "code": code, "severity": severity, "message": message}


def audit(project: Path, layout: dict, cases: list[dict] | None) -> list[dict]:
    """Compare the living specs, their tests and code with the baseline. cases: a fresh test run, or None to skip it."""
    current.sync(project, layout)
    syms, files = current.current_symbols(project), current.current_files(project)
    by_hash = current.by_hash(syms)
    out: list[dict] = []
    root = specs_dir(project)
    names = sorted(d.name for d in root.iterdir() if d.is_dir()) if root.is_dir() else []
    passing = passing_ids(layout, cases)
    all_ac: set[str] = set()
    for cap in sorted(set(read_index(project) or []) - set(names)):
        out.append(_finding(cap, "DRIFT-SPEC", "error", "the capability's folder was deleted (it is listed in specs/index.json): "
                            "restore it from version control"))
    for cap in names:
        spec_file = cap_path(project, cap) / "spec.md"
        base = store.read_baseline(project, cap)
        if not spec_file.is_file():
            out.append(_finding(cap, "DRIFT-SPEC", "error", "spec.md is missing"))
            continue
        text = read_document(spec_file)
        state = living.parse_living(text)
        all_ac |= set(state["criteria"])
        if base is None:
            out.append(_finding(cap, "DRIFT-SPEC", "error", "there is no trace.db: this spec was not written by an archive"))
            continue
        for p in verify_ledger(project, cap, spec_hash(text), base["hash"]):
            out.append(_finding(cap, "DRIFT-SPEC", "error", p))
        rows_now = living.living_row_hashes(state)
        rows_then = {i: h for i, (k, _t, h) in base["nodes"].items() if k in ROW_KINDS}
        if rows_now != rows_then:
            changed = sorted({i for i in rows_now if rows_then.get(i) != rows_now[i]} | (set(rows_then) - set(rows_now)),
                             key=living.id_key)
            out.append(_finding(cap, "DRIFT-SPEC", "error", "spec.md was edited outside a change"
                                + (f" (rows {', '.join(changed)})" if changed else "") + ": revert it, or redo the edit through a change"))
        for i, (kind, _t, h) in sorted(base["nodes"].items()):
            if kind not in LEAF:
                continue
            now = current.hash_now(i, syms, files, h)
            if now == h:
                continue
            code = "DRIFT-TEST" if kind == "test" else "DRIFT-CODE"
            rules, crit = affected(base, i)
            moved = by_hash.get(h or "") if i not in syms and i not in files else None
            what = (f"is gone (the same text is now at {moved[0]}: renamed or moved)" if moved else
                    "was deleted or renamed" if now is None else "changed since the last archive")
            out.append(_finding(cap, code, "error", f"{i} {what}; it serves {', '.join(rules) or 'no rule'}"
                                f" and criteria {', '.join(crit) or 'none'}: if the behaviour changed, propose a change; "
                                "if it did not, `--reconfirm`"))
        if cases is not None:
            for i in sorted(state["criteria"], key=living.id_key):
                if i not in passing:
                    out.append(_finding(cap, "UNCOVERED", "error", f"{i} has no passing test in a fresh run"))
    if cases is not None:
        named = {i for c in cases for i in c["ids"] if i.startswith("AC-")}
        for i in sorted(named - all_ac, key=living.id_key):
            out.append(_finding("-", "UNLINKED-TEST", "warning",
                                f"a test names {i}, which no living spec defines (a change in flight may add it)"))
    return out


# ---- reconfirm ---------------------------------------------------------------------------------------------

def capabilities_for(project: Path, names: list[str]) -> tuple[list[str], list[str]]:
    """Resolve capability names and requirement IDs to capabilities. Returns (capabilities, unknown arguments)."""
    caps = living.load_living(project)
    index = living.all_ids(caps)
    found, unknown = [], []
    for n in names:
        cap = n if n in caps else index.get(n)
        if cap is None:
            unknown.append(n)
        elif cap not in found:
            found.append(cap)
    return found, unknown


def reconfirm(project: Path, layout: dict, cap_names: list[str], note: str, cases: list[dict], adopt=()) -> tuple[bool, list[str]]:
    """Re-verify capabilities whose code or tests changed but whose behaviour did not.
    Allowed only if the spec is untouched and every criterion has a passing test now. A symbol that was renamed or moved is
    followed (same text, new place); one that is gone is unlinked and reported (links.carry). adopt: (new symbol, task) pairs to link."""
    current.sync(project, layout)
    syms, files = current.current_symbols(project), current.current_files(project)
    passing = passing_ids(layout, cases)
    plan = []
    for cap in cap_names:
        spec_file = cap_path(project, cap) / "spec.md"
        base = store.read_baseline(project, cap)
        if base is None or not spec_file.is_file():
            return False, [f"{cap}: no baseline to reconfirm against"]
        text = read_document(spec_file)
        state = living.parse_living(text)
        problems = verify_ledger(project, cap, spec_hash(text), base["hash"])
        rows_then = {i: h for i, (k, _t, h) in base["nodes"].items() if k in ROW_KINDS}
        if problems or rows_then != living.living_row_hashes(state):
            return False, [f"{cap}: the spec drifted ({problems[0] if problems else 'rows changed'}): "
                           "a reconfirm cannot cover a changed rule or criterion; propose a change"]
        missing = [i for i in state["criteria"] if i not in passing]
        if missing:
            return False, [f"{cap}: no passing test for {', '.join(sorted(missing, key=living.id_key))}"]
        plan.append((cap, text, state, base))
    msgs = []
    for cap, text, state, base in plan:
        tn, te = links.test_links(project, layout, set(state["criteria"]), syms, files)
        new = {sid: links.link("symbol", sid, syms, files) for sid, task in adopt if task in base["nodes"] and sid in syms} | tn
        nodes, edges, became = links.carry(base["nodes"], {e for e in base["edges"] if e[2] != "verifies"}, new, syms, files)
        became = {i: to for i, to in became.items() if base["nodes"][i][0] != "test"}      # the tests are looked up anew every time
        refreshed = sum(1 for i, to in became.items() if to == [i])
        followed = [f"{i} -> {', '.join(to)}" for i, to in became.items() if to and to != [i]]
        dropped = [i for i, to in became.items() if not to]
        edges |= te | {(sid, task, "built_by") for sid, task in adopt}
        edges = {e for e in edges if e[0] in nodes and e[1] in nodes}
        linked = {x for e in edges for x in e[:2]}
        nodes = {i: v for i, v in nodes.items() if v[0] not in LEAF or i in linked}
        edges = {e for e in edges if e[0] in nodes and e[1] in nodes}
        meta = dict(base["meta"])
        trace_hash = store.write_baseline(project, cap, nodes, edges, meta)
        append_ledger(project, cap, {"event": "reconfirm", "note": note, "specHash": spec_hash(text), "traceHash": trace_hash,
                                     "refreshed": refreshed, "followed": followed, "unlinked": dropped})
        msg = f"{cap}: reconfirmed ({refreshed} hash(es) refreshed, {len(state['criteria'])} criteria pass)"
        if followed:
            msg += f"; followed: {', '.join(followed)}"
        if dropped:
            msg += f"; UNLINKED (gone): {', '.join(dropped)}"
        msgs.append(msg)
    return True, msgs
