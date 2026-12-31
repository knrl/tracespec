#!/usr/bin/env python3
"""Install TraceSpec for Claude Code.

    python install.py                       skill -> ~/.claude/skills/tracespec, agents -> ~/.claude/agents
    python install.py --claude-dir DIR      use DIR instead of ~/.claude
    python install.py --skills-dir S --agents-dir A

The skill is copied (SKILL.md, process.md, reference.md, VERSION and the workflows, templates and tools folders are replaced, so an update
leaves no stale files). If this repository is already cloned to <skills dir>/tracespec, nothing is copied and only the agents are
written. The agent files in templates/agents contain a {skill_dir} placeholder for the hook; it is replaced by the real path. A `model:` or
`effort:` line that you added to the head of an installed agent stays.
Standard library only. Restart Claude Code afterwards: skills and agents are read when a session starts.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ITEMS = ["SKILL.md", "process.md", "reference.md", "VERSION", "workflows", "templates", "tools"]
YOURS = re.compile(r"^(?:model|effort):.*$", re.M)       # what a user may add to the head of an agent file; tools/doctor.py knows it too


def keep_yours(old: str, new: str) -> tuple[str, list[str]]:
    """The new agent file with the lines of the user from the head of the old one."""
    lines = YOURS.findall(old.split("\n---\n")[0]) if "\n---\n" in old else []
    head, rest = new.split("\n---\n", 1)
    return "\n".join([head, *lines]) + "\n---\n" + rest, lines


def install(skills_dir: Path, agents_dir: Path) -> list[str]:
    target = skills_dir / "tracespec"
    done: list[str] = []
    if target.resolve() == HERE:
        done.append(f"skill: already in place at {target}")
    else:
        target.mkdir(parents=True, exist_ok=True)
        for name in ITEMS:
            src, dst = HERE / name, target / name
            if dst.is_dir():
                shutil.rmtree(dst)
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copy2(src, dst)
        done.append(f"skill: copied to {target}")
    agents_dir.mkdir(parents=True, exist_ok=True)
    for tpl in sorted((HERE / "templates" / "agents").glob("*.md")):
        # the hook runs with the Python that installed it: a bare "python" is missing on many Linux and macOS systems,
        # and a hook that cannot start would silently switch the isolation of tests and code off
        text = (tpl.read_text(encoding="utf-8").replace("{skill_dir}", target.resolve().as_posix())
                .replace("{python}", Path(sys.executable).as_posix()))
        dest = agents_dir / tpl.name
        old = dest.read_text(encoding="utf-8") if dest.is_file() else ""
        text, yours = keep_yours(old, text)
        with open(dest, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        done.append(f"agent: {dest}" + (" (updated; any other local edits to it were replaced)" if old not in ("", text) else "")
                    + (f" (kept your {', '.join(yours)})" if yours else ""))
    return done


def main() -> int:
    ap = argparse.ArgumentParser(description="Install TraceSpec for Claude Code.")
    ap.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude")
    ap.add_argument("--skills-dir", type=Path)
    ap.add_argument("--agents-dir", type=Path)
    args = ap.parse_args()
    skills = args.skills_dir or args.claude_dir / "skills"
    agents = args.agents_dir or args.claude_dir / "agents"
    for line in install(skills, agents):
        print(line)
    print("\nRestart Claude Code, then try: /tracespec explore <what you want to change>")
    print(f"To check the setup in a project: python {(skills / 'tracespec' / 'tools' / 'check.py').as_posix()} <project> --doctor")
    return 0


if __name__ == "__main__":
    sys.exit(main())
