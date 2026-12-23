"""`check.py --quick`: the short way for an edit that needs no proposal. Standard library only. Needs git.

Two kinds of edit qualify, and the files decide which one it is:
  refactor   no test was added. Every test still passes. How much that proves depends on the tests, so they are tried on broken code
             too (`strength.py`), and what they miss is printed.
  bug fix    a test was added that fails on the committed code and passes now. It is run on both; nobody's word is taken for it. What
             the tests would miss is printed here too: the new test says nothing about the rest of the function.
Everything else is a change of what the specs promise and goes through a proposal. In particular the tests of an existing criterion may
not be edited here: they are the promise. When the edit qualifies, the trace of the capabilities it touched is refreshed, with a ledger
line, so the audit stays clean.

The edit is everything since the last commit. An earlier quick edit that is not committed yet is judged again, together with the new one,
against the baseline as it was committed; otherwise two small edits could add up to something that neither of them showed.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import current
import ledger
import living
import sandbox
import store
import symbols
from common import bytes_hash, classify, is_known_failing


def _git(project: Path, *args: str) -> bytes | None:
    try:
        p = subprocess.run(["git", "-C", str(project), *args], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 else None


def edited(project: Path, layout: dict) -> dict[str, bool] | None:
    """Every file that differs from the last commit -> whether it is a test. Without TraceSpec's own files. None without a commit."""
    diff = _git(project, "diff", "--name-only", "--no-renames", "--relative", "-z", "HEAD", "--", ".")
    new = _git(project, "ls-files", "-o", "--exclude-standard", "-z")
    if diff is None or new is None:
        return None
    files = sorted(set((diff + new).decode("utf-8", "replace").split("\0")) - {""})
    return {f: classify(f, layout) == "test" for f in files if classify(f, layout) != "protected"}


def committed(project: Path, rel: str) -> bytes | None:
    return _git(project, "show", f"HEAD:./{rel}")


def symbols_of(project: Path, rel: str, data: bytes | None) -> dict[str, str]:
    """symbol id -> hash of a version of a file, as the live layer would have it."""
    if data is None or b"\0" in data:
        return {}
    text = data.decode("utf-8", "replace")
    if not rel.endswith(".py") and symbols.ctags_available():     # ctags reads the file from the disk: give it the old one there
        with sandbox.scratch(rel, data) as folder:
            return {s["id"]: s["hash"] for s in symbols.resolve(folder, rel, text)["symbols"]}
    return {s["id"]: s["hash"] for s in symbols.resolve(project, rel, text)["symbols"]}


def only_added(project: Path, rel: str) -> bool:
    """No committed line of the file was changed or removed."""
    out = (_git(project, "diff", "--numstat", "HEAD", "--", rel) or b"").decode("utf-8", "replace").split("\t")
    return len(out) > 1 and out[1] == "0"


def _baseline(project: Path, cap: str) -> dict | None:
    """The baseline of a capability to judge the edit by: the committed one. None when something else than a quick edit was recorded since
    the last commit: then the files do not show which part is this edit."""
    folder = ledger.cap_path(project, cap).relative_to(project).as_posix()
    then = [x for x in (committed(project, f"{folder}/history.jsonl") or b"").decode("utf-8", "replace").splitlines() if x.strip()]
    now = ledger.ledger_lines(project, cap)
    if now[:len(then)] != then:
        return None
    since = [json.loads(x) for x in now[len(then):]]
    if any(x.get("event") != "reconfirm" or not str(x.get("note")).startswith("quick, ") for x in since):
        return None
    if not since:
        return store.read_baseline(project, cap)
    data = committed(project, f"{folder}/trace.db")
    if data is None:
        return None
    with sandbox.scratch(f"{folder}/trace.db", data) as old:
        return store.read_baseline(old, cap)


def check(project: Path, layout: dict, cases: list[dict]) -> dict:
    """{kind, refused: [why], notes: [...], caps: [capabilities to refresh], adopt: {(new symbol, task)}, edited: [linked code symbols]}.
    cases: a run of all tests."""
    out: dict = {"kind": "", "refused": [], "notes": [], "caps": [], "adopt": set(), "edited": []}
    no = out["refused"].append
    files = edited(project, layout)
    if files is None:
        no("the quick lane compares your edit with the last commit, and there is no git commit here")
        return out
    for x in ledger.audit(project, layout, None):
        if x["code"] == "DRIFT-SPEC":
            no(f"{x['capability']}: {x['message']}")
    if out["refused"]:
        return out
    caps = living.load_living(project)
    bases = {cap: _baseline(project, cap) for cap in caps}
    for cap in [c for c, base in bases.items() if base is None]:
        no(f"{cap}: an archive or a reconfirm is not committed yet: commit it first, so that this edit can be told from it")
    if out["refused"]:
        return out
    latest = {cap: store.read_baseline(project, cap) for cap in caps}
    if not files and all(latest[cap]["hash"] == bases[cap]["hash"] for cap in caps):
        no("nothing differs from the last commit")
        return out
    source = [f for f, is_test in files.items() if not is_test]
    failing = [c["name"] for c in cases if c["status"] in ("fail", "error") and not is_known_failing(c, layout["knownFailing"])]
    if failing:
        no(f"{len(failing)} test(s) fail: {', '.join(failing[:5])}")

    syms, hashes = current.current_symbols(project), current.current_files(project)
    old: dict[str, str] = {}
    for f in files:
        data = committed(project, f)
        old.update(symbols_of(project, f, data))
        if data is not None:
            old[f] = bytes_hash(data)
    index = {ac: cap for cap, st in caps.items() for ac in st["criteria"]}
    touched_caps: set[str] = set()
    served: set[str] = set()                     # the criteria the edited code serves
    fresh = [s for s in syms.values() if s["path"] in files and not files[s["path"]] and s["id"] not in old
             and classify(s["path"], layout) == "code" and s["kind"] not in ("module", "file")]
    linked = {i for base in latest.values() for i in base["nodes"]}
    for cap, base in bases.items():
        for i, (kind, _t, h) in latest[cap]["nodes"].items():
            now = current.hash_now(i, syms, hashes)
            if kind in ledger.LEAF and now != h:
                touched_caps.add(cap)
            if kind in ledger.LEAF and kind != "test" and i in syms and i not in base["nodes"] and now not in old.values():
                out["edited"].append(i)              # an earlier quick edit moved it here or split it off
        for i, (kind, _t, h) in sorted(base["nodes"].items()):
            if kind not in ledger.LEAF or current.hash_now(i, syms, hashes) == h:
                continue
            path = i.split("::")[0]
            if path not in files or old.get(i) != h:
                no(f"{i} had already changed before this edit: settle that first (`--audit`)")
                continue
            _rules, criteria = ledger.affected(base, i)
            if kind == "test":
                if "::" in i or not only_added(project, path):
                    no(f"{i} is the test of {', '.join(criteria)}: changing it changes what the spec promises, so propose a change "
                       "(for a bug fix, leave it and add a test)")
                continue
            served.update(criteria)
            if i in syms:
                out["edited"].append(i)
            tasks = {d for s, d, k in base["edges"] if s == i and k == "built_by"}
            out["adopt"] |= {(s["id"], t) for s in fresh if s["path"] == path for t in tasks}     # split off from linked code

    added: list[dict] = []
    if any(files.values()):
        with sandbox.copy_of(project) as folder:
            def restore(paths) -> None:
                for f in paths:
                    data = committed(project, f)
                    if data is None:
                        (folder / f).unlink(missing_ok=True)
                    else:
                        (folder / f).parent.mkdir(parents=True, exist_ok=True)
                        (folder / f).write_bytes(data)

            restore(source)                                      # the new tests on the old code
            on_old, why = sandbox.run_tests(project, folder, layout)
            restore([f for f, is_test in files.items() if is_test])      # the old tests, to know which ones are new
            before, why_before = sandbox.run_tests(project, folder, layout)
        if on_old is None or before is None:
            no(f"the tests do not run in a copy of the project: {why or why_before}")
            return out
        known = {c["full"] for c in before}
        added = [c for c in cases if c["full"] not in known]
        then = {c["full"]: c["status"] for c in on_old}
        if added and source:
            red = [c["name"] for c in added if then.get(c["full"]) in ("fail", "error")]
            if red:
                out["notes"].append(f"fails on the committed code and passes now: {', '.join(red)}")
            elif all(c["full"] not in then for c in added):
                no("the new tests cannot even load on the committed code: they need something new, so propose a change")
            else:
                no("no new test fails on the committed code, so nothing shows that this fixes a bug")
            passed = [c["name"] for c in added if then.get(c["full"]) == "pass"]
            if passed:
                out["notes"].append(f"passes on the committed code too: {', '.join(passed)}")
    for c in added:
        acs = [i for i in c["ids"] if i.startswith("AC-")]
        unknown = [i for i in acs if i not in index]
        touched_caps |= {index[i] for i in acs if i in index}
        if unknown:
            no(f"{c['name']} names {', '.join(unknown)}, which no living spec defines")
        elif not acs and served:
            no(f"{c['name']} names no criterion, but the code it is about serves {', '.join(sorted(served, key=living.id_key))}: put the "
               "number of the criterion that was broken in its name. If none of them says it, the spec is silent: propose a change")
    out["kind"] = "undone" if not files else "new tests" if not source else "bug fix" if added else "refactor"
    moved = {h for i, h in old.items() if i not in syms}
    unlinked = [s["id"] for s in fresh if s["id"] not in linked | {a for a, _t in out["adopt"]} and s["hash"] not in moved]
    if unlinked:
        out["notes"].append(f"new code that no rule covers: {', '.join(unlinked[:8])}" + (" ..." if len(unlinked) > 8 else ""))
    out["caps"] = sorted(touched_caps)
    return out
