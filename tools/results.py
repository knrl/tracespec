#!/usr/bin/env python3
"""Run a tracespec project's tests and report only what the build agents may see.

    python results.py <project>            all tests
    python results.py <project> AC-12 FR-3 only tests whose name carries one of these IDs (a runner that can select tests runs only those,
                                           unless the last complete run was short: then everything runs, and it counts as a complete run)

The command is layout.testCmd in .tracespec.json; it must write JUnit XML to layout.junit (a file or a glob).
For each test of the IDs, and for at most 10 others that fail: its name, the spec IDs in the name (AC-3, AC_3 and AC3 all count),
pass / fail / error / skip, and the first line of the reason (cut to 200 characters). The rest is only counted, also a failing test of
layout.knownFailing. Never the test code, never a traceback, never the code under test, and the command's own output is thrown away.
Exit codes: 0 all selected tests pass, 1 some fail (or a requested ID has no test), 2 the tests could not be run.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ID_RE, INTERNAL, STATE, TEST_ID_RE, classify, find_project, is_known_failing, layout_of, matches,  # noqa: E402
                    runnable, test_ids, walk_files)

TIMEOUT = 900
CARRY_ON = "--continue-on-collection-errors"      # pytest: a test file that cannot be loaded does not stop the others
KEEP = 3600                 # seconds: how long a complete run counts while no file changes
SHORT = 20                  # seconds: a suite that took less runs completely, also when only some criteria are asked for
OTHERS = 10                 # how many failing tests of other criteria are named


def first_line(text: str | None) -> str:
    text = (text or "").strip()
    line = text.splitlines()[0].strip() if text else ""
    return line if len(line) <= 200 else line[:197] + "..."


def parse_junit(files: list[Path]) -> list[dict]:
    """One dict per test. `full` is its whole name, `short` has only the last part of the class name, and `name` is the one to
    show: the short one, unless two tests of the run share it."""
    cases = []
    for f in files:
        root = ET.parse(f).getroot()
        for tc in root.iter("testcase"):
            name = tc.get("name") or ""
            classname = tc.get("classname") or ""
            full = f"{classname}::{name}" if classname else name
            label = f"{classname.split('.')[-1]}::{name}" if classname else name
            status, reason = "pass", ""
            for child in tc:
                if child.tag == "failure":
                    status, reason = "fail", first_line(child.get("message") or child.text)
                elif child.tag == "error":
                    status, reason = "error", first_line(child.get("message") or child.text)
                elif child.tag == "skipped":
                    status, reason = "skip", first_line(child.get("message"))
            cases.append({"name": label, "short": label, "full": full, "ids": test_ids(label), "status": status, "reason": reason})
    fulls: dict[str, set[str]] = {}
    for c in cases:
        fulls.setdefault(c["short"], set()).add(c["full"])
    for c in cases:
        if len(fulls[c["short"]]) > 1:        # pkg_a.test_x::test_ok and pkg_b.test_x::test_ok are two tests
            c["name"] = c["full"]
    return cases


class Cases(list):
    """The tests of a run. `code` is the exit code of the test command."""
    code = 0


COMMENT = re.compile(r"\s*(?://|/\*|\*|#)")


def only(project: Path, layout: dict, ids: list[str]) -> list[str]:
    """Arguments that make the test command run only the tests that name one of the IDs (and a few more, such as AC-120 for AC-12).
    Empty when the runner is not known or could miss one of them: then everything runs. The IDs are looked for in the way the test files
    and the names of the last complete run spell them: AC12, AC_12, AC-12, AC012."""
    cmd = {Path(p).name.lower() for p in layout["testCmd"]}
    ids = [i for i in ids if ID_RE.fullmatch(i)]
    if not ids or {"-k", "-t", "-run", "--filter"} & set(layout["testCmd"]):
        return []
    if {"vitest", "jest"} & cmd:                         # one ID: npx is a .cmd file on Windows, and a | would start a second command there
        return ["-t", "{}[-_]?0*{}".format(*ids[0].split("-"))] if len(ids) == 1 else []
    spelled, in_a_name = set(), True
    for rel in walk_files(project):
        if classify(rel, layout) == "test":
            try:
                text = (project / rel).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                return []
            for m in TEST_ID_RE.finditer(text):
                if f"{m[1]}-{int(m[2])}" in ids:
                    spelled.add(m[0])
                    line = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
                    in_a_name = in_a_name and bool(COMMENT.match(line) or re.match(r"\w*\s*\(", text[m.end():m.end() + 200]))
    shown = {m[0] for name in names_seen(project) for m in TEST_ID_RE.finditer(name) if f"{m[1]}-{int(m[2])}" in ids}
    in_a_name = in_a_name and shown <= spelled           # a name that is put together: not the name of a function
    names = sorted(spelled | shown)
    if not names or len(names) > 50:
        return []
    if {"pytest", "pytest.exe", "py.test"} & cmd:        # it also looks at classes and at the names of parameters
        return ["-k", " or ".join(names)]
    if not in_a_name:                                    # the others select by the name of a function: not a subtest, not a title
        return []
    if "gotestsum" in cmd:
        return ["-run", "|".join(names)]
    if "dotnet" in cmd:
        return ["--filter", "|".join(f"FullyQualifiedName~{n}" for n in names)]
    if {"mvn", "mvnw", "mvnw.cmd"} & cmd:
        return ["-Dtest=*#" + "+".join(f"*{n}*" for n in names), "-Dsurefire.failIfNoSpecifiedTests=false"]
    return []


def run_tests(project: Path, layout: dict, verbose: bool = False, extra: list[str] | None = None) -> tuple[list[dict], str | None]:
    """Run the suite, or with extra arguments a part of it; (cases, None) or ([], why it could not be run). verbose adds the last lines
    of the command's error output to that reason: for the coordinator only, since it can contain test or code text."""
    cmd = layout["testCmd"]
    if not cmd:
        return [], "layout.testCmd is empty in .tracespec.json: discovery (propose) must set the test command"
    pattern = str(project / layout["junit"])
    before = {} if extra else _files(project, layout)
    for old in glob.glob(pattern, recursive=True):
        try:
            os.remove(old)
        except OSError:
            pass
    env = dict(os.environ, **{k: str(v) for k, v in layout["testEnv"].items()})
    began = time.monotonic()
    try:
        ran = subprocess.run(runnable(cmd, project) + (extra or []), cwd=project, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                             errors="replace", timeout=TIMEOUT)
    except FileNotFoundError:
        return [], f"the test command '{cmd[0]}' was not found"
    except subprocess.TimeoutExpired:
        return [], f"the test command ran longer than {TIMEOUT} seconds"
    took = time.monotonic() - began
    files = [Path(p) for p in glob.glob(pattern, recursive=True)]
    if not files:
        tail = " | ".join((ran.stderr or "").strip().splitlines()[-5:]) if verbose else ""
        why = f" Its last error output: {tail}" if tail else " Run it yourself in the project folder to see why."
        return [], (f"the test command wrote no JUnit file at {layout['junit']}: it may have failed before running any "
                    f"test. Command: {' '.join(cmd)}." + why)
    try:
        cases = Cases(parse_junit(files))
        cases.code = ran.returncode
    except ET.ParseError as e:
        return [], f"the JUnit file could not be read: {e}"
    finally:
        for f in files:                      # the report holds test source and tracebacks: no agent may read it afterwards
            try:
                f.unlink()
            except OSError:
                pass
    if not extra:
        _keep(project, layout, before, cases, took)
    return cases, None


def not_loaded(case: dict) -> bool:
    """Whether this entry stands for a test file that could not be loaded, not for a test that failed."""
    return case["status"] == "error" and case["reason"] == "collection failure"      # pytest's words


def incomplete(cases: list[dict]) -> str:
    """Why a run may not show every test of the project, or ''."""
    lost = [c["full"].strip(":") for c in cases if not_loaded(c)]
    if lost:
        return f"{len(lost)} test file(s) could not be loaded: {', '.join(lost[:5])}" + (" ..." if len(lost) > 5 else "")
    if cases and getattr(cases, "code", 0) and all(c["status"] in ("pass", "skip") for c in cases):
        return f"the test command ended with exit code {cases.code}, but no test failed"
    return ""


# ---- the last complete run ---------------------------------------------------------------------------------

# what a test runner takes from the environment: a run under other values is another run
SETTINGS = ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONPATH", "VIRTUAL_ENV", "NODE_ENV", "NODE_OPTIONS", "GOFLAGS", "MAVEN_ARGS", "MAVEN_OPTS",
            "JAVA_TOOL_OPTIONS", "GRADLE_OPTS", "CI")


def _files(project: Path, layout: dict) -> dict[str, str]:
    """The files a test could see, also those that git ignores, with their time and size. Not TraceSpec's own, and not what lies in the folders
    that walk_files leaves out: installed packages and build output."""
    import sandbox
    own = [STATE, ".tracespec-check.json", layout["junit"], f"{INTERNAL}/**", f"{layout['overviewDir']}/*.md"]
    out = {}
    for rel in {*walk_files(project), *sandbox.project_files(project)}:
        if not matches(rel, own):
            try:
                st = (project / rel).stat()
            except OSError:
                continue
            out[rel] = f"{st.st_mtime_ns}|{st.st_size}"
    return out


def _stamp(layout: dict, files: dict[str, str]) -> str:
    """Another one as soon as a file, the test command or its settings change. Empty when there is nothing to go by."""
    if not any(classify(rel, layout) in ("code", "test") for rel in files):
        return ""
    rows = [layout["testCmd"], layout["testEnv"], layout["junit"], [os.environ.get(n) for n in SETTINGS],
            sorted(files.items())]
    return hashlib.sha1(json.dumps(rows).encode("utf-8")).hexdigest()


def _output(project: Path, layout: dict, before: dict[str, str]) -> dict[str, str]:
    """What a run wrote itself, as it is now: the files that changed since it began, that git ignores, and that are neither code nor tests (a
    log, .coverage). Somebody who edits such a file while the tests run cannot be told from the run."""
    import sandbox
    now = _files(project, layout)
    new = [rel for rel in now if now[rel] != before.get(rel) and classify(rel, layout) not in ("code", "test")]
    if not new or not any(classify(rel, layout) in ("code", "test") for rel in sandbox.project_files(project)):
        return {}                        # a repository around the project that ignores all of it says nothing about one file
    try:
        p = subprocess.run(["git", "-C", str(project), "check-ignore", "-z", "--stdin"], input="\0".join(new).encode("utf-8"),
                           capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    ignored = p.stdout.decode("utf-8", "replace").split("\0") if p.returncode == 0 else []
    return {rel: now[rel] for rel in new if rel in ignored}


def _keep(project: Path, layout: dict, before: dict[str, str], cases: list[dict], took: float) -> None:
    """Remember a complete run, with the files as they were when it began, its command and how many seconds it took."""
    import current
    try:
        current.note(project, "lastrun", json.dumps({"stamp": _stamp(layout, {**before, **_output(project, layout, before)}), "at": time.time(),
                                                     "code": getattr(cases, "code", 0), "cases": cases, "took": took, "cmd": layout["testCmd"]}))
    except Exception:                    # without the cache the tests simply run again
        pass


def last_run(project: Path, layout: dict) -> tuple[list[dict], str] | None:
    """(cases, time of day) of the last complete run, whoever started it, when it is recent and no file has changed since it began."""
    import current
    try:
        kept = json.loads(current.noted(project, "lastrun") or "{}")
    except Exception:
        return None
    if not kept.get("stamp") or not 0 <= time.time() - kept["at"] <= KEEP or kept["stamp"] != _stamp(layout, _files(project, layout)):
        return None
    cases = Cases(kept["cases"])
    cases.code = kept["code"]
    return cases, time.strftime("%H:%M", time.localtime(kept["at"]))


def names_seen(project: Path) -> list[str]:
    """The names of the tests of the last complete run, however old: also those that a runner puts together."""
    import current
    try:
        return [c["short"] for c in json.loads(current.noted(project, "lastrun") or "{}").get("cases", [])]
    except Exception:
        return []


def is_short(project: Path, layout: dict) -> bool:
    """Whether the last complete run, however old, had this test command and took so little time that a part of it saves nothing."""
    import current
    try:
        kept = json.loads(current.noted(project, "lastrun") or "{}")
        return kept.get("cmd") == layout["testCmd"] and kept["took"] < SHORT
    except Exception:                    # no note, or one without the time
        return False


def line_of(c: dict) -> str:
    line = f"{c['status'].upper():5} [{', '.join(c['ids']) or '-'}] {c['name']}"
    return line + (f" -- {c['reason']}" if c["reason"] and c["status"] != "pass" else "")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    project = find_project(sys.argv[1])
    if project is None:
        print(f"{sys.argv[1]}: no .tracespec.json found in this folder or above it")
        return 2
    layout, _ = layout_of(project)
    wanted = [a for a in sys.argv[2:]]
    some, cases, err = [] if is_short(project, layout) else only(project, layout, wanted), [], None
    if some:
        cases, err = run_tests(project, layout, extra=some)
        if err or not all(any(w in c["ids"] for c in cases) for w in wanted):      # nothing selected: it may have a name the runner cannot match
            some = []
    if not some:
        cases, err = run_tests(project, layout)
    if err:
        print("CANNOT RUN: " + err)
        return 2
    asked, others = [], []
    for c in cases:
        (asked if any(w in c["ids"] for w in wanted) else others).append(c)
    selected = asked if wanted else cases
    for c in asked:
        print(line_of(c))
    missing = [w for w in wanted if not any(w in c["ids"] for c in cases)]
    for w in missing:
        print(f"NO TEST for {w}")
    failing = [c for c in others if c["status"] in ("fail", "error") and not is_known_failing(c, layout["knownFailing"])]
    if failing and wanted:
        print("Other tests that fail:")
    for c in failing[:OTHERS]:
        print(line_of(c))
    if len(failing) > OTHERS:
        print(f"and {len(failing) - OTHERS} more")
    n = {s: sum(1 for c in selected if c["status"] == s) for s in ("pass", "fail", "error", "skip")}
    print(f"{n['pass']} passed, {n['fail']} failed, {n['error']} error, {n['skip']} skipped"
          + (" (the other tests were not run)" if some else f" ({len(cases)} tests in all)" if wanted else ""))
    if some:
        print("Only a part of the tests ran: run this once without criteria, as your last step.")
    return 0 if not (n["fail"] or n["error"] or missing) and selected else 1


if __name__ == "__main__":
    sys.exit(main())
