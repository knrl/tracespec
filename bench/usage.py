#!/usr/bin/env python3
"""Where did the tokens and the time of a Claude Code session go?

    python bench/usage.py <session id>...        the session and its agents. The id is the name of its transcript, without .jsonl
    python bench/usage.py <file or folder>...    a transcript, or every transcript in a folder

It reads the transcripts that Claude Code keeps under ~/.claude/projects on this computer, and prints counts, sizes, times and names of files,
never their text. Nothing leaves the computer. Standard library only.

    effort    the level it ran at. An agent takes over the level of the session, unless its file has a line such as `effort: medium`
    calls     requests to the model
    context   thousand tokens in the first and in the largest request
    new       thousand tokens written to the cache for the first time
    again     thousand tokens that the context held already and that were written once more, because the cache had expired. The cache of an
              agent lives 5 minutes, so this is what a pause costs, or a call or a test run that takes longer
    read      thousand tokens read from the cache
    output    thousand tokens the model wrote, thinking included
    cost      share of the whole, weighted as on the price list: input 1, cache write 1.25 (for an hour 2), cache read 0.1 (less for some
              models), output 5
    model, tools, paused    minutes in which the model wrote, tools ran, and the agent waited for its next message
"""
from __future__ import annotations

import datetime
import json
import os
import re
import sys
from pathlib import Path

HAND_BACK = "SubagentHandback"      # the tool call that ends the turn of an agent


def transcripts(what: str) -> list[Path]:
    path = Path(what)
    if path.is_file():
        return [path]
    if path.is_dir():
        return sorted(path.glob("*.jsonl"))
    if not re.fullmatch(r"[\w-]+", what):
        return []
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return [f for main in sorted(home.glob(f"projects/*/{what}.jsonl")) for f in (main, *sorted((main.parent / what / "subagents").glob("agent-*.jsonl")))]


def _name(path: Path) -> str:
    try:
        return str(json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))["agentType"])
    except (OSError, ValueError, KeyError, TypeError):
        return path.stem if path.parent.name == "subagents" else "main"


def _count(usage: dict, *keys: str) -> int:
    for k in keys:
        usage = usage.get(k) if isinstance(usage, dict) else None
    return usage if isinstance(usage, int) else 0


def _size(content) -> int:
    return len(content) if isinstance(content, str) else sum(len(x.get("text") or "") for x in content or [] if isinstance(x, dict))


def _calls(path: Path) -> tuple[list[dict], dict[str, tuple[datetime.datetime, int]]]:
    """The requests in their order, and tool call -> (when its result came, how large it was). One request can fill several lines."""
    calls: dict[str, dict] = {}
    results: dict[str, tuple[datetime.datetime, int]] = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                row = json.loads(line)
                if row["type"] not in ("assistant", "user"):               # some lines hold a copy of the messages before them
                    continue
                message, at = row["message"], datetime.datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                parts = [x for x in message["content"] if isinstance(x, dict)]
            except (ValueError, KeyError, TypeError, AttributeError):      # half a line, or a message that is only text
                continue
            if row["type"] == "assistant" and message.get("id") and _count(message.get("usage") or {}, "output_tokens"):
                call = calls.setdefault(message["id"], {"end": at, "usage": {}, "tools": {}, "effort": row.get("effort")})
                call["end"] = max(call["end"], at)
                if _count(message["usage"], "output_tokens") >= _count(call["usage"], "output_tokens"):
                    call["usage"] = message["usage"]
                call["tools"].update({x.get("id"): x for x in parts if x.get("type") == "tool_use"})
            for x in parts:
                if x.get("type") == "tool_result":
                    results[x.get("tool_use_id")] = (at, _size(x.get("content")))
    return list(calls.values()), results


COUNTS = ("calls", "new", "again", "read", "output", "thinking", "cost", "model", "tools", "paused", "loaded", "reopened")


def measure(path: Path) -> dict | None:
    """What one transcript used, or None when it holds no request."""
    calls, results = _calls(path)
    if not calls:
        return None
    efforts = dict.fromkeys(c["effort"] for c in calls if isinstance(c["effort"], str))
    out = {"agent": _name(path), "effort": "/".join(efforts), "began": calls[0]["end"].isoformat(), "first": 0, "largest": 0,
           **dict.fromkeys(COUNTS, 0), "calls": len(calls), "files": []}
    before, ended, over = 0, None, False
    opened: dict[str, list[int]] = {}
    for call in calls:
        u = call["usage"]
        plain, written, read = (_count(u, k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        hour, context, output = _count(u, "cache_creation", "ephemeral_1h_input_tokens"), plain + written + read, _count(u, "output_tokens")
        lost = before - read
        again = min(lost, written) if context > 0.8 * before and lost > 0.05 * before else 0         # a much smaller context was compacted
        out["first"] = out["first"] or context
        out["largest"] = max(out["largest"], context)
        out["new"] += plain + written - again
        out["again"] += again
        out["read"] += read
        out["output"] += output
        out["thinking"] += _count(u, "output_tokens_details", "thinking_tokens")
        out["cost"] += plain + 1.25 * (written - hour) + 2 * hour + 0.1 * read + 5 * output
        if ended:
            out["paused" if over else "model"] += (call["end"] - ended).total_seconds() / 60
        came = [results[i][0] for i in call["tools"] if i in results]
        ended = max([call["end"], *came])
        out["tools"] += (ended - call["end"]).total_seconds() / 60
        before, over = context, not call["tools"] or any(t.get("name") == HAND_BACK for t in call["tools"].values())
        for i, t in call["tools"].items():
            file = (t.get("input") or {}).get("file_path") if t.get("name") == "Read" else None
            if file and i in results:
                size, file = results[i][1], str(file).replace("\\", "/")
                out["loaded"] += size
                out["reopened"] += size if file in opened else 0
                opened.setdefault(file, []).append(size)
    out["files"] = [[f.split("/")[-1], len(s), sum(s)] for f, s in sorted(opened.items(), key=lambda x: -sum(x[1]))[:3]]
    return out


def session(number: str | None) -> list[dict]:
    """The session with this id and each of its agents; nothing when there is no transcript of it."""
    return [r for r in map(measure, transcripts(number) if number else []) if r]


def together(rows: list[dict], name: str) -> dict:
    return {"agent": name, "effort": "", **{k: max(r[k] for r in rows) for k in ("first", "largest")}, **{k: sum(r[k] for r in rows) for k in COUNTS}}


def report(rows: list[dict]) -> str:
    rows = sorted(rows, key=lambda r: r["began"])
    whole = together(rows, "all")
    out = [f"{'agent':<24}{'effort':<8}{'calls':>5}{'context':>10}{'new':>7}{'again':>7}{'read':>8}{'output':>8}{'cost':>6}"
           f"{'model':>8}{'tools':>7}{'paused':>8}"]
    for r in [*rows, whole]:
        k = {x: f"{r[x] / 1000:.0f}" for x in ("first", "largest", "new", "again", "read", "output")}
        out.append(f"{r['agent'][:23]:<24}{r['effort'][:7]:<8}{r['calls']:>5}{k['first'] + '-' + k['largest']:>10}{k['new']:>7}{k['again']:>7}"
                   f"{k['read']:>8}{k['output']:>8}{100 * r['cost'] / (whole['cost'] or 1):>5.0f}%{r['model']:>8.1f}{r['tools']:>7.1f}{r['paused']:>8.1f}")
    out.append(f"\nthinking: {100 * whole['thinking'] / (whole['output'] or 1):.0f}% of the output; "
               f"written again: {100 * whole['again'] / (whole['new'] + whole['again'] or 1):.0f}% of what was written to the cache")
    for r in rows:
        if r["loaded"]:
            out.append(f"{r['agent']} opened {r['loaded'] / 1000:.0f} KB, {r['reopened'] / 1000:.0f} KB of it from files that it had opened before: "
                       + ", ".join(f"{name} {n}x {size / 1000:.0f} KB" for name, n, size in r["files"]))
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    files = [f for what in argv for f in transcripts(what)]
    rows = [r for r in map(measure, files) if r]
    if not rows:
        print("no transcript with a request found: give the id of a session, a .jsonl file or a folder with some")
        return 2
    print(report(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
