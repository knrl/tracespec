"""The checks behind `check.py --doctor`: is this machine, and this project, ready to use TraceSpec?

Each check returns a (level, message) pair: "ok", "warn" (works, but look at it) or "FAIL" (it will not work). Nothing here changes
a project (the local cache folder may be created); the one test run is optional (`--no-run`). Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import results  # noqa: E402
import store  # noqa: E402

AGENTS = ("tracespec-coder", "tracespec-test-writer", "tracespec-reviewer")
MIN_PYTHON = (3, 10)
MIN_CLAUDE = (2, 1, 139)           # runs a hook that has `args`; an older one ignores them, and the guard would be off without a word
BLOCKING_CLAUDE = (2, 1, 295)      # knows `onFailure: block`: a guard that cannot start stops the call
Check = tuple[str, str]


def default_agents_dir() -> Path:
    return Path.home() / ".claude" / "agents"


def machine_checks() -> list[Check]:
    out: list[Check] = []
    v = sys.version_info
    out.append(("ok" if v >= MIN_PYTHON else "FAIL", f"Python {v.major}.{v.minor}.{v.micro}" +
                ("" if v >= MIN_PYTHON else f": TraceSpec needs {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer")))
    out.append(("ok", "git found") if shutil.which("git") else
               ("warn", "git not found: the scope check (CHG001) and the git hooks are off. Everything else works"))
    out.append(("ok", "universal-ctags found (symbols for languages other than Python)") if shutil.which("ctags") else
               ("ok", "universal-ctags not installed (optional: other languages use indentation regions)"))
    return out


def claude_version() -> tuple[int, ...] | None:
    """The version of Claude Code: of the session this runs in, or else of the `claude` on the PATH."""
    program = os.environ.get("CLAUDE_CODE_EXECPATH") or shutil.which("claude")
    try:
        p = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=30) if program else None
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", p.stdout) if p else None
    return tuple(map(int, m.groups())) if m else None


def claude_check() -> Check:
    v, form = claude_version(), "{}.{}.{}".format
    if v is None:
        return "warn", (f"the version of Claude Code could not be read here: it has to be {form(*MIN_CLAUDE)} or newer, or the guard hook "
                        "of the agents does not run")
    if v < MIN_CLAUDE:
        return "FAIL", (f"Claude Code {form(*v)} cannot run the guard hook of the agents, and would let every call through: update it to "
                        f"{form(*MIN_CLAUDE)} or newer")
    if v < BLOCKING_CLAUDE:
        return "warn", (f"Claude Code {form(*v)} lets a call through when the guard hook cannot start: {form(*BLOCKING_CLAUDE)} or newer "
                        "stops it")
    return "ok", f"Claude Code {form(*v)}"


def hook_command(agent_text: str) -> tuple[list[str], bool] | None:
    """The guard hook of an agent file: (program and arguments, whether a shell has to take the command apart)."""
    m = re.search(r'^\s*command:\s*"(.*)"\s*$', agent_text, re.M)
    args = re.search(r"^\s*args:\s*(\[.*\])\s*$", agent_text, re.M)
    if not m:
        return None
    try:
        if args:
            return [m.group(1), *map(str, json.loads(args.group(1)))], False
        return shlex.split(m.group(1).replace('\\"', '"')), True
    except ValueError:
        return None


def yours(installed: str) -> list[str]:
    """The lines that a user may add to the head of an agent file; install.py keeps them."""
    return re.findall(r"^(?:model|effort):.*$", installed.split("\n---\n")[0], re.M)


def is_this_version(name: str, installed: str) -> bool:
    """Whether an agent file is its template with the two places filled in that the installer fills in, and at most the user's own lines."""
    template = Path(__file__).resolve().parent.parent / "templates" / "agents" / f"{name}.md"
    if not template.is_file():
        return True                                          # nothing to compare with
    pattern = re.escape(template.read_text(encoding="utf-8"))
    for place in ("{python}", "{skill_dir}"):
        pattern = pattern.replace(re.escape(place), r"[^\n]*?")
    head, end, rest = installed.partition("\n---\n")
    return re.fullmatch(pattern, re.sub(r"\n(?:model|effort):[^\n]*", "", head) + end + rest) is not None


def agent_checks(agents_dir: Path, project: Path | None, layout: dict | None) -> list[Check]:
    out: list[Check] = []
    for name in AGENTS:
        path = agents_dir / f"{name}.md"
        if not path.is_file():
            out.append(("FAIL", f"agent {name} is not installed in {agents_dir}: run `python install.py` from the TraceSpec "
                                "repository, then restart Claude Code"))
            continue
        cmd, in_shell = hook_command(path.read_text(encoding="utf-8", errors="replace")) or ([], False)
        if not cmd or len(cmd) < 3 or "guard.py" not in cmd[1]:
            out.append(("FAIL", f"agent {name} has no guard hook: without it the agents can see each other's work. "
                                "Run `python install.py` again"))
            continue
        if in_shell:                                         # from before `args`: PowerShell cannot read it
            out.append(("FAIL" if os.name == "nt" else "warn", f"agent {name} is from an older version: on Windows without Git Bash its "
                        "guard hook cannot start. Run `python install.py` again, then restart Claude Code"))
            continue
        python, guard, role = cmd[0], Path(cmd[1]), cmd[2]
        if not (Path(python).is_file() or shutil.which(python)):
            out.append(("FAIL", f"agent {name}: the hook's Python ({python}) does not exist, so the guard cannot run and nothing is "
                                "isolated. Run `python install.py` again with the Python you use"))
            continue
        if not guard.is_file():
            out.append(("FAIL", f"agent {name}: the hook script {guard} does not exist. Run `python install.py` again"))
            continue
        verdict, text = smoke_test(python, guard, role, project, layout), path.read_text(encoding="utf-8", errors="replace")
        if not verdict and not is_this_version(name, text):
            verdict = ("warn", f"agent {name} differs from the one of this version (another version, or edited by hand): for this "
                               "version run `python install.py` from the TraceSpec repository, then restart Claude Code")
        own = f" (your own: {', '.join(yours(text))})" if yours(text) else ""
        out.append(verdict if verdict else ("ok", f"agent {name} installed, its guard hook starts{own}"))
    return out


def hidden_example(layout: dict, kind: str) -> str | None:
    """A path that the layout counts as a test (or as code), made up from its first pattern that allows one."""
    for pattern in layout["tests" if kind == "test" else "code"]:
        path = common.norm_glob(pattern).replace("**/", "").replace("**", "probe.txt").replace("*", "probe").replace("?", "x")
        if common.classify(path, layout) == kind:
            return path
    return None


def smoke_test(python: str, guard: Path, role: str, project: Path | None, layout: dict | None) -> Check | None:
    """Ask the real hook to read a file that must be hidden from this role. None when the project gives nothing to test with."""
    if project is None or layout is None:
        return None
    if role == "reviewer":
        path, tool = "probe.txt", "Write"                    # it may read everything and write nothing
    else:
        path, tool = hidden_example(layout, "test" if role == "coder" else "code"), "Read"
    if path is None:
        return None
    event = {"cwd": str(project), "tool_name": tool, "tool_input": {"file_path": str(project / path)}}
    try:
        p = subprocess.run([python, str(guard), role], input=json.dumps(event), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        return ("FAIL", f"the {role} guard hook could not run: {e}")
    if '"deny"' not in p.stdout:
        return ("FAIL", f"the {role} guard hook let a {tool.lower()} of {path} through (exit {p.returncode}): the isolation does not work. "
                        f"{p.stderr.strip()[-200:]}")
    return None


def project_checks(project: Path, run: bool) -> list[Check]:
    out: list[Check] = []
    try:
        common.load_state(project)
    except common.StateError as e:
        return [("FAIL", str(e))]
    layout, problems = common.layout_of(project)
    out.append(("ok", f"project: {project}"))
    out += [("warn", p) for p in problems]
    if not layout["tests"] or not layout["code"]:
        out.append(("warn", "layout.tests or layout.code is empty: the agents cannot be kept apart. Fill them in .tracespec.json"))
    cmd = layout["testCmd"]
    if not cmd:
        out.append(("FAIL", "layout.testCmd is empty: set the command that runs your tests and writes JUnit XML"))
        return out
    if not (shutil.which(cmd[0]) or (project / cmd[0]).is_file()):
        out.append(("FAIL", f"the test command's program '{cmd[0]}' was not found on PATH"))
        return out
    try:
        with store.cache(project):
            pass
        out.append(("ok", "the local cache (.tracespec/cache) is writable"))
    except Exception as e:                                   # noqa: BLE001
        out.append(("FAIL", f"the local cache cannot be used: {e}"))
    if not run:
        out.append(("ok", f"test command: {' '.join(cmd)} (not run: --no-run)"))
        return out
    cases, err = results.run_tests(project, layout, verbose=True)
    if err:
        out.append(("FAIL", f"the test command does not work: {err}"))
        return out
    lost = [c["full"].strip(":") for c in cases if results.not_loaded(c)]
    if lost:
        out.append(("FAIL", f"{len(lost)} test file(s) could not be loaded, so their tests stay unseen: {', '.join(lost)}. "
                            "Repair each file or set up its environment"))
    cases = [c for c in cases if not results.not_loaded(c)]
    bad = [c for c in cases if c["status"] in ("fail", "error")]
    if not cases:
        if lost:
            return out
        out.append(("warn", "the test command ran but found no tests"))
    elif bad:
        out.append(("warn", f"the test command works: {len(cases)} tests, {len(bad)} failing now. Failing tests are recorded by "
                            "--baseline and do not block a change, but fix them when you can"))
    else:
        out.append(("ok", f"the test command works: {len(cases)} tests, all passing, JUnit report read"))
    return out


def doctor(project: Path | None, agents_dir: Path | None = None, run: bool = True) -> list[Check]:
    try:
        layout = common.layout_of(project)[0] if project is not None else None
    except common.StateError:
        layout = None                                        # project_checks reports it
    checks = machine_checks()
    if project is None:
        checks.append(("warn", "no .tracespec.json here or above: run `check.py <folder> --init` to set up a project"))
    else:
        checks += project_checks(project, run)
    checks.append(claude_check())
    checks += agent_checks(agents_dir or default_agents_dir(), project, layout)
    return checks


def report(checks: list[Check]) -> tuple[int, str]:
    lines = [f"[{level:<4}] {msg}" for level, msg in checks]
    fails = sum(1 for level, _ in checks if level == "FAIL")
    warns = sum(1 for level, _ in checks if level == "warn")
    lines.append(f"doctor: {fails} problem(s), {warns} warning(s)" + ("" if fails else ". Ready."))
    return (1 if fails else 0), "\n".join(lines)
