#!/usr/bin/env python3
"""The rules behind the code, at the moment somebody works on it. Standard library only.

    check.py <project> --context <file | file::symbol | file:line | ID>...    prints them
    python context.py                                                         the same as a Claude Code hook (PreToolUse, JSON on stdin)

The hook is optional and works in every session, also in one that never heard of TraceSpec. When Claude reads a file that living specs
cover, it adds one line per symbol with its rules; when Claude edits a covered symbol, it adds the criteria and their tests. Each symbol
once per conversation. It never blocks anything, and on any problem it stays silent.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import current  # noqa: E402
import graph  # noqa: E402
import living  # noqa: E402
import store  # noqa: E402
import symbols  # noqa: E402
from common import find_project, specs_dir  # noqa: E402

BRIEF, FULL = 10, 14           # lines at most: for a file that is read, for a symbol that is edited
START = 40                     # lines at most when a change starts (`--new --context`)


def _cut(text: str, n: int = 150) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n - 3] + "..."


def rules_of(g: graph.Graph, node: str) -> dict[str, list[str]]:
    """rule -> its criteria, for what a symbol, file or test serves (or for a rule or criterion itself). Only the criteria its own
    tasks name, when they name any."""
    seen, stack = {node}, [node]
    while stack:
        for kind, p in g.parents.get(stack.pop(), []):
            if p not in seen and kind in ("built_by", "serves", "verifies", "covers"):
                seen.add(p)
                stack.append(p)
    kind = lambda i: g.nodes.get(i, {}).get("kind")  # noqa: E731
    criteria = {i for i in seen if kind(i) == "criterion"}
    out: dict[str, list[str]] = {}
    for r in sorted((i for i in seen if kind(i) == "rule"), key=living.id_key):
        below = {c for k, c in g.children.get(r, []) if k == "covers"}
        out[r] = sorted(below & criteria or below, key=living.id_key)
    return out


def _tests(g: graph.Graph, ac: str) -> list[str]:
    return sorted(t.split("::")[-1] for k, t in g.children.get(ac, []) if k == "verifies")


def full(g: graph.Graph, nodes: list[str]) -> list[str]:
    """What the nodes promise: their rules, the criteria and the tests that hold them to it. Nodes with the same rules share one block."""
    blocks: dict[str, list[str]] = {}
    for node in nodes:
        lines = []
        for r, acs in rules_of(g, node).items():
            lines.append(f"  {r} [{g.nodes[r]['cap']}] {_cut(g.nodes[r]['text'])}")
            for ac in acs:
                tests = _tests(g, ac)
                lines.append(f"    {ac} {_cut(g.nodes[ac]['text'])}" + (f"  (test: {', '.join(tests[:3])})" if tests else ""))
        if lines:
            blocks.setdefault("\n".join(lines), []).append(node)
    return [line for text, who in blocks.items() for line in [", ".join(who), *text.split("\n")]]


def lines(g: graph.Graph, now: graph.Now, targets: list[str]) -> tuple[list[str], bool]:
    """What `--context` prints for its targets, one line for each that no rule is linked to, and whether a rule is linked to any."""
    out, found = [], False
    for target in targets:
        linked = full(g, [i for i in graph.resolve(g, now, target) if i in g.nodes])
        found = found or bool(linked)
        out += linked or [f"{target}: no rule is linked to it"]
    return out, found


def brief(g: graph.Graph, node: str) -> str:
    rules = [f"{r} {_cut(g.nodes[r]['text'], 80)}" for r in rules_of(g, node)]
    return f"  {node.split('::')[-1].replace('<module>', 'module level')}: " + "; ".join(rules[:3]) + (f"; and {len(rules) - 3} more" if len(rules) > 3 else "")


# ---- the hook ----------------------------------------------------------------------------------------------

def _spans(tool: str, given: dict, text: str) -> list[tuple[int, int]]:
    """The lines a tool call is about."""
    if tool == "Read":
        first = int(given.get("offset") or 1)
        return [(first, first + int(given["limit"]) - 1 if given.get("limit") else 10**9)]
    if tool == "Write":
        return [(1, 10**9)]
    out = []
    for old in [e.get("old_string") or "" for e in given.get("edits") or [given]]:
        old = old.replace("\r\n", "\n")
        at = text.find(old) if old else -1
        while at >= 0:
            start = text.count("\n", 0, at) + 1
            out.append((start, start + old.rstrip("\n").count("\n")))
            at = text.find(old, at + 1) if given.get("replace_all") else -1
    return out


def _first_time(project: Path, who: str, nodes: list[str]) -> list[str]:
    """The nodes this conversation has not been told about yet (and note that it has now)."""
    key = f"told:{who}"
    told = set(json.loads(current.noted(project, key) or "[]"))
    new = [n for n in nodes if n not in told]
    if new:
        current.note(project, key, json.dumps(sorted(told | set(new))))
        with store.cache(project) as c:              # old conversations: keep the last 50
            c.execute("DELETE FROM note WHERE key LIKE 'told:%' AND rowid NOT IN "
                      "(SELECT rowid FROM note WHERE key LIKE 'told:%' ORDER BY rowid DESC LIMIT 50)")
    return new


def for_call(call: dict) -> str:
    """The text to add to Claude's context for one tool call, or ""."""
    tool, given = call.get("tool_name") or "", call.get("tool_input") or {}
    if tool not in ("Read", "Edit", "MultiEdit", "Write") or str(call.get("agent_type") or "").startswith("tracespec-"):
        return ""                                    # the build agents work from the documents already
    path = Path(call.get("cwd") or ".", given.get("file_path") or "").resolve()
    project = find_project(path.parent)
    if project is None or not path.is_file() or not specs_dir(project).is_dir():
        return ""
    rel = path.relative_to(project).as_posix()
    g = graph.build(project)
    linked = {i for i, n in g.nodes.items() if n["kind"] in ("symbol", "test", "file") and i.split("::")[0] == rel}
    if not linked:
        return ""
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    spans = _spans(tool, given, text)
    mode = "read" if tool == "Read" else "edit"
    found = symbols.resolve(project, rel, text)
    entries = [*found["symbols"], *found.get("old", [])]                 # and those of 0.2.0, which its links still name
    inside = [s for s in entries if any(s["start"] <= e and b <= s["end"] for b, e in spans)]
    if tool in ("Edit", "MultiEdit"):                # the module symbol spans the whole file: it counts only when nothing smaller does
        inside = [s for s in inside if s["kind"] != "module"] or inside
    hit = list(dict.fromkeys(s["id"] for s in inside if s["id"] in linked)) + ([rel] if rel in linked and spans else [])
    hit = [i for i in hit if rules_of(g, i)]
    who = f"{call.get('session_id')}:{call.get('agent_id') or ''}:{mode}"
    hit = _first_time(project, who, hit)
    if not hit:
        return ""
    if mode == "read":
        lines = [brief(g, i) for i in hit]
        more = [f"  and {len(lines) - BRIEF} more"] if len(lines) > BRIEF else []
        return "\n".join([f"TraceSpec: living specs cover this code in {rel}:", *lines[:BRIEF], *more])
    lines = full(g, hit)
    more = [f"  ... {len(lines) - FULL} more line(s): check.py --context {rel}"] if len(lines) > FULL else []
    return "\n".join(["TraceSpec: the code of this edit is covered by living specs. Keep these true, or propose a change "
                      "(/tracespec); after a refactor or a bug fix, /tracespec quick records it.", *lines[:FULL], *more])


def main() -> int:
    try:
        text = for_call(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
        if text:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}))
    except Exception:                                # advice only: a problem here must never get in the way of the work
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
