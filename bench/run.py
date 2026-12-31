#!/usr/bin/env python3
"""Does TraceSpec help? The same small tasks, solved by Claude Code with and without it, judged by tests that neither of them sees.

    python bench/run.py --check                            are the tasks themselves sound? Needs no Claude and costs nothing.
    python bench/run.py [options]                          print what a run would do, and its cost limit
    python bench/run.py [options] --yes                    do it. THIS SPENDS TOKENS on your account.
    python bench/run.py --report bench/results/<folder>    print the results again

    --tasks a,b      only these tasks (default: all)        --arms plain,tracespec
    --runs N         sessions per task and arm (1)          --jobs N       sessions at the same time (2)
    --max-usd X      limit per session (5)                  --max-minutes N   limit per session (40)
    --model NAME     the model for every session            --claude PATH  the claude program

See bench/README.md for what is measured, and what is not. Standard library only.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import usage  # noqa: E402

REPO = HERE.parent
BASE = HERE / "project"
ARMS = ("plain", "tracespec")
JUNK = shutil.ignore_patterns("__pycache__", ".pytest_cache")
RULES = """
This is an automated run, so I cannot answer questions. The notes are my answers. If something is still open, choose what fits the notes and the
README. Change the project in the current folder. Do not commit.
"""
APPROVAL = """
I approve the proposal in advance, as long as it follows the notes. My name is Bench, and my words are: "Approved, follow the notes."
"""
ALLOWED = ["Read", "Edit", "Write", "Glob", "Grep", "Agent", "Skill",
           *(f"{shell}({cmd} *)" for shell in ("Bash", "PowerShell") for cmd in ("python", "git status", "git diff", "ls", "cat", "mkdir"))]


def tasks(names: str | None) -> list[str]:
    known = sorted(p.name for p in (HERE / "tasks").iterdir() if (p / "task.md").is_file())
    wanted = [n.strip() for n in names.split(",")] if names else known
    unknown = [n for n in wanted if n not in known]
    if unknown:
        raise SystemExit(f"unknown task: {', '.join(unknown)} (there are: {', '.join(known)})")
    return wanted


# ---- judging a folder --------------------------------------------------------------------------------------

def judge(task: str, folder: Path) -> dict[str, bool]:
    """The hidden tests of a task and the project's original tests, run on a copy of the folder."""
    with tempfile.TemporaryDirectory(prefix="bench-", ignore_cleanup_errors=True) as tmp:
        copy = Path(tmp) / "p"
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("__pycache__", ".git", ".claude"))
        shutil.rmtree(copy / "tests", ignore_errors=True)
        shutil.copytree(BASE / "tests", copy / "tests", ignore=JUNK)           # the original ones, whatever became of them
        (copy / "bench_hidden").mkdir()
        (copy / "bench_hidden/__init__.py").touch()
        shutil.copyfile(HERE / "fixture.py", copy / "bench_hidden/fixture.py")
        shutil.copyfile(HERE / "tasks" / task / "hidden.py", copy / "bench_hidden/hidden.py")
        modules = ["bench_hidden.hidden"] + [f"tests.{p.stem}" for p in sorted((BASE / "tests").glob("test_*.py"))]
        try:
            p = subprocess.run([sys.executable, "-B", str(HERE / "evaluate.py"), str(copy), *modules], cwd=copy, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120)
            return json.loads(p.stdout.strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, ValueError, IndexError):
            return {"the judge could not run": False}


def score(verdicts: dict[str, bool]) -> dict:
    """What was asked for, and what had to stay as it was."""
    new = [ok for name, ok in verdicts.items() if ".New." in name]
    kept = [ok for name, ok in verdicts.items() if ".New." not in name]
    return {"new": sum(new), "newOf": len(new), "kept": sum(kept), "keptOf": len(kept), "solved": bool(new) and all(new) and all(kept),
            "failed": sorted(n for n, ok in verdicts.items() if not ok)}


# ---- checking the tasks ------------------------------------------------------------------------------------

def check_task(task: str) -> list[str]:
    """A sound task: on the untouched project every New test fails and every Kept test passes; on the solution all pass."""
    problems = []
    before = judge(task, BASE)
    problems += [f"{n} passes on the untouched project" for n, ok in before.items() if ".New." in n and ok]
    problems += [f"{n} fails on the untouched project" for n, ok in before.items() if ".New." not in n and not ok and "hidden.load" not in n]
    if not any(".New." in n for n in before):
        problems.append("the hidden tests do not load on the untouched project")
    with tempfile.TemporaryDirectory(prefix="bench-", ignore_cleanup_errors=True) as tmp:
        solved = Path(tmp) / "p"
        shutil.copytree(BASE, solved, ignore=JUNK)
        shutil.copytree(HERE / "tasks" / task / "solution", solved, dirs_exist_ok=True, ignore=JUNK)
        problems += [f"{n} fails on the reference solution" for n, ok in judge(task, solved).items() if not ok]
    return problems


def check(names: list[str]) -> int:
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        found = dict(zip(names, pool.map(check_task, names)))
    for task, problems in found.items():
        print(f"{'ok  ' if not problems else 'FAIL'} {task}")
        for p in problems:
            print(f"     {p}")
    return 1 if any(found.values()) else 0


# ---- one session -------------------------------------------------------------------------------------------

def prompt(task: str, arm: str) -> str:
    text = (HERE / "tasks" / task / "task.md").read_text(encoding="utf-8").strip()
    return f"/tracespec {text}\n{RULES}{APPROVAL}" if arm == "tracespec" else f"{text}\n{RULES}"


def prepare(folder: Path, arm: str) -> None:
    """A fresh project under git. The TraceSpec one is set up already: that happens once per project, not once per change."""
    shutil.copytree(BASE, folder, ignore=JUNK)
    if arm == "tracespec":
        subprocess.run([sys.executable, str(REPO / "tools/check.py"), str(folder), "--init"], capture_output=True, check=True)
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["-c", "user.name=bench", "-c", "user.email=bench@example.com", "-c",
                                                             "commit.gpgsign=false", "commit", "-q", "-m", "start"]):
        subprocess.run(["git", "-C", str(folder), *cmd], capture_output=True, check=True)


def skill_folder() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "skills" / "tracespec"


def agent_python() -> str:
    """The Python that the installed agents call by its full path (install.py wrote it into them)."""
    try:
        agent = (skill_folder().parent.parent / "agents/tracespec-coder.md").read_text(encoding="utf-8")
        return re.search(r'command: "([^"]+)"', agent).group(1)
    except (OSError, AttributeError):
        return Path(sys.executable).as_posix()


def allowed(arm: str) -> list[str]:
    """The tools a session may use without asking. TraceSpec's agents call their Python by its full path, PowerShell with & in front."""
    if arm != "tracespec":
        return [t for t in ALLOWED if t != "Skill"]
    return [*ALLOWED, f'Bash("{agent_python()}" *)', f'PowerShell(& "{agent_python()}" *)']


def command(claude: list[str], text: str, arm: str, args) -> list[str]:
    cmd = [*claude, "-p", text, "--output-format", "json", "--permission-mode", "acceptEdits", "--max-budget-usd", str(args.max_usd)]
    cmd += ["--model", args.model] if args.model else []
    # without skills, plain Claude cannot reach for TraceSpec (or for anything else that is installed here)
    cmd += ["--add-dir", str(skill_folder())] if arm == "tracespec" else ["--disable-slash-commands"]
    return cmd + ["--allowedTools", *allowed(arm)]


USED = {"inputtokens": "input", "outputtokens": "output", "cachereadinputtokens": "cacheRead", "cachecreationinputtokens": "cacheWrite"}


def tokens(answer: dict) -> dict[str, int]:
    """Input, output and cache tokens of all models of a session, subagents included."""
    out = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}
    used = answer.get("modelUsage") or answer.get("model_usage") or {}
    for part in list(used.values()) if isinstance(used, dict) and used else [answer.get("usage") or {}]:
        for key, n in part.items() if isinstance(part, dict) else []:
            kind = USED.get(key.lower().replace("_", ""))       # by exact name: maxOutputTokens is a limit of the model, not a use
            if kind and isinstance(n, int):
                out[kind] += n
    return out


def refused(answer: dict) -> list[str]:
    """The tool calls that the permissions of the session refused: many of them mean that the setup got in the way, not the model."""
    out = []
    for x in answer.get("permission_denials") or []:
        asked = x.get("tool_input") or {}
        out.append(f"{x.get('tool_name')}: {str(asked.get('command') or asked.get('file_path') or asked)[:200]}")
    return out


def session(claude: list[str], task: str, arm: str, n: int, args, out: Path) -> dict:
    row: dict = {"task": task, "arm": arm, "run": n}
    with tempfile.TemporaryDirectory(prefix="bench-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp).resolve() / "shop-project"
        prepare(folder, arm)
        start = time.monotonic()
        try:
            p = subprocess.run(command(claude, prompt(task, arm), arm, args), cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=args.max_minutes * 60)
            try:
                answer = json.loads(p.stdout)
            except ValueError:
                answer = {}
            answer = answer[-1] if isinstance(answer, list) and answer else answer
            row["problem"] = "" if answer and not answer.get("is_error") and answer.get("subtype", "success") == "success" else \
                str(answer.get("subtype") or answer.get("result") or p.stderr.strip()[-300:] or f"exit {p.returncode}")
            row.update(usd=answer.get("total_cost_usd"), turns=answer.get("num_turns"), tokens=tokens(answer), refused=refused(answer),
                       said=str(answer.get("result") or "")[-1500:], session=answer.get("session_id"), agents=usage.session(answer.get("session_id")))
        except subprocess.TimeoutExpired:
            row["problem"] = f"stopped after {args.max_minutes} minutes"
        row["minutes"] = round((time.monotonic() - start) / 60, 2)
        row.update(score(judge(task, folder)))
        subprocess.run(["git", "-C", str(folder), "add", "-A"], capture_output=True)
        diff = subprocess.run(["git", "-C", str(folder), "diff", "--cached", "HEAD"], capture_output=True).stdout
    stem = f"{task}-{arm}-{n}"
    (out / f"{stem}.patch").write_bytes(diff)
    (out / f"{stem}.json").write_text(json.dumps(row, indent=2), encoding="utf-8")
    return row


# ---- the report --------------------------------------------------------------------------------------------

def mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def show(v: float | None, form: str = ".2f") -> str:
    return "-" if v is None else format(v, form)


def by_agent(rows: list[dict]) -> list[str]:
    """What each kind of agent used, as the mean of the sessions whose transcripts were found."""
    out = []
    for arm in ARMS:
        rs = [r["agents"] for r in rows if r["arm"] == arm and r.get("agents")]
        kinds = {name: usage.together([a for r in rs for a in r if a["agent"] == name], name) for name in dict.fromkeys(a["agent"] for r in rs for a in r)}
        whole = sum(k["cost"] for k in kinds.values()) or 1
        for name, k in kinds.items():
            mean_of = lambda key: k[key] / len(rs)  # noqa: E731,B023
            out.append(f"| {arm} | {name} | {mean_of('calls'):.0f} | " + " | ".join(f"{mean_of(x) / 1000:.0f}" for x in ("new", "again", "read", "output"))
                       + f" | {100 * k['cost'] / whole:.0f}% | {mean_of('model') + mean_of('tools'):.1f} |")
    head = ["", "Where it went, as the mean of a session, in thousand tokens (`bench/usage.py --help` explains the columns):", "",
            "| Arm | Agent | Calls | New | Again | Read | Output | Cost | Minutes at work |", "|---|---|---|---|---|---|---|---|---|"]
    return head + out if out else []


def report(rows: list[dict]) -> str:
    arms = [a for a in ARMS if any(r["arm"] == a for r in rows)]
    out = ["| Task | Arm | Solved | Asked for | Kept | USD | Output tokens | Minutes |", "|---|---|---|---|---|---|---|---|"]
    for task in sorted({r["task"] for r in rows}):
        for arm in arms:
            rs = [r for r in rows if (r["task"], r["arm"]) == (task, arm)]
            if rs:
                out.append(f"| {task} | {arm} | {sum(r['solved'] for r in rs)}/{len(rs)} | {sum(r['new'] for r in rs)}/{sum(r['newOf'] for r in rs)} | "
                           f"{sum(r['kept'] for r in rs)}/{sum(r['keptOf'] for r in rs)} | {show(mean(r.get('usd') for r in rs))} | "
                           f"{show(mean((r.get('tokens') or {}).get('output') for r in rs), '.0f')} | {show(mean(r['minutes'] for r in rs), '.1f')} |")
    out += ["", "| Arm | Sessions | Solved | Asked for | Kept | USD per session | Minutes per session |", "|---|---|---|---|---|---|---|"]
    for arm in arms:
        rs = [r for r in rows if r["arm"] == arm]
        out.append(f"| {arm} | {len(rs)} | {sum(r['solved'] for r in rs)} | {100 * sum(r['new'] for r in rs) / max(1, sum(r['newOf'] for r in rs)):.0f}% | "
                   f"{100 * sum(r['kept'] for r in rs) / max(1, sum(r['keptOf'] for r in rs)):.0f}% | {show(mean(r.get('usd') for r in rs))} | "
                   f"{show(mean(r['minutes'] for r in rs), '.1f')} |")
    out += by_agent(rows)
    failed = [f"- {r['task']}, {r['arm']}, run {r['run']}: {', '.join(n.split('hidden.')[-1] for n in r['failed'])}" for r in rows if r["failed"]]
    trouble = [f"- {r['task']}, {r['arm']}, run {r['run']}: {r['problem']}" for r in rows if r.get("problem")]
    out += ["", "Tests that failed:", *failed] if failed else []
    out += ["", "Sessions that did not end normally (they are judged by what they left behind):", *trouble] if trouble else []
    denied = [f"- {r['task']}, {r['arm']}, run {r['run']}: {len(r['refused'])}, such as `{r['refused'][0]}`" for r in rows if r.get("refused")]
    out += ["", "Tool calls that the permissions of the benchmark refused:", *denied] if denied else []
    n = min((sum(1 for r in rows if r["arm"] == a) for a in arms), default=0)
    out += ["", f"{n} session(s) per arm. " + ("That is too few to tell a real difference from chance." if n < 30 else
            "Look at the tasks where the arms differ before you trust the averages.")]
    return "\n".join(out)


def load(folder: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


# ---- main --------------------------------------------------------------------------------------------------

def installed_differs() -> str:
    """Why the installed skill is not the one in this repository, or "". The benchmark would measure the wrong version."""
    there = skill_folder()
    if not (there / "SKILL.md").is_file():
        return f"TraceSpec is not installed in {there}"
    files = [REPO / f for f in ("SKILL.md", "reference.md", "process.md")]
    files += [p for d in ("workflows", "tools", "templates") for p in (REPO / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    old = [p for p in files if not (there / p.relative_to(REPO)).is_file() or not filecmp.cmp(p, there / p.relative_to(REPO), shallow=False)]
    return f"the installed TraceSpec is another version than this repository ({len(old)} file(s) differ)" if old else ""


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--report", type=Path)
    ap.add_argument("--tasks")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--max-usd", type=float, default=5)
    ap.add_argument("--max-minutes", type=float, default=40)
    ap.add_argument("--model")
    ap.add_argument("--claude")
    args = ap.parse_args(argv)
    if args.report:
        print(report(load(args.report)))
        return 0
    names = tasks(args.tasks)
    if args.check:
        return check(names)
    arms = [a.strip() for a in args.arms.split(",")]
    if not set(arms) <= set(ARMS) or args.runs < 1 or args.jobs < 1:
        ap.error(f"--arms is one or both of {', '.join(ARMS)}; --runs and --jobs are at least 1")
    plan = [(t, a, n) for n in range(1, args.runs + 1) for t in names for a in arms]
    claude = args.claude or shutil.which("claude")
    print(f"{len(plan)} sessions: {len(names)} task(s) x {len(arms)} arm(s) x {args.runs} run(s), model: {args.model or 'your default'}")
    print(f"limit: {args.max_usd:g} USD per session, so at most {args.max_usd * len(plan):g} USD in all (as Claude Code estimates it)")
    problems = [] if claude else ["the claude program is not on the PATH: give it with --claude"]
    if subprocess.run(["python", "-m", "pytest", "--version"], capture_output=True).returncode:
        problems.append("`python -m pytest` does not work, and the project's tests run with it")
    if "tracespec" in arms and installed_differs():
        problems.append(installed_differs() + ": run `python install.py` first")
    if problems:
        print("\n".join(f"NOT READY: {p}" for p in problems))
        return 2
    if not args.yes:
        print("Nothing was started. Add --yes to run it: it spends tokens on your account.")
        return 0
    out = HERE / "results" / re.sub(r"\D", "", datetime.datetime.now().isoformat(timespec="seconds"))
    out.mkdir(parents=True)
    rows = []
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for job in concurrent.futures.as_completed([pool.submit(session, [claude], t, a, n, args, out) for t, a, n in plan]):
            r = job.result()
            rows.append(r)
            print(f"[{len(rows)}/{len(plan)}] {r['task']} {r['arm']} {r['run']}: {'solved' if r['solved'] else 'NOT solved'}, "
                  f"{show(r.get('usd'))} USD, {r['minutes']:.1f} min" + (f" ({r['problem']})" if r["problem"] else ""), flush=True)
    text = report(sorted(rows, key=lambda r: (r["task"], r["arm"], r["run"])))
    (out / "report.md").write_text(text + "\n", encoding="utf-8")
    print("\n" + text + f"\n\nresults, and what every session changed: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
