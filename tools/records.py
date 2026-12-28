"""The two logs of a change, written by the tool: coding attempts (build_loop.md) and decisions and findings (review_log.md).
Standard library only.

A log that an agent keeps by hand costs a turn per row, and rows get lost or say the same thing in different words. So the tool writes
the rows from what it sees, and takes from the agents and the developer only the words that are theirs.
"""
from __future__ import annotations

import re
from pathlib import Path

from common import read_document, split_cells, table_row

# the tables of review_log.md: the heading a table stands under -> its header row
APPROVALS = "Approvals"
AMENDMENTS = "Amendments"
FINDINGS = "Independent review"
SKIPPED = "Skipped checks"
TABLES = {
    APPROVALS: "| Document | Version | Approver's words (exact) | Name | Date | Gate | Fingerprint |",
    AMENDMENTS: "| Date | Proposal version | Note | Fingerprint before | Fingerprint after |",
    FINDINGS: "| ID | Finding | Outcome | Why |",
    SKIPPED: "| Date | What was skipped | Why (the developer's words) |",
}
ATTEMPTS = "| Task and attempt | Before | What it tries | Result | Started |"
MAX_ATTEMPTS = 3
CLOSED = ("fixed", "not a problem", "follow-up", "accepted")      # outcomes that settle a finding
SEPARATOR = re.compile(r"\s*\|[\s:|-]+\|\s*")


def _read(path: Path) -> str:
    try:
        return read_document(path)
    except OSError:
        return ""


def _write(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(lines).rstrip("\n") + "\n").encode("utf-8"))


def new_log() -> str:
    out = ["# Review log", ""]
    for heading, header in TABLES.items():
        out += [f"## {heading}", "", header, "|" + "---|" * header.count(" | ") + "---|", ""]
    return "\n".join(out)


def _table(lines: list[str], heading: str) -> tuple[int, int] | None:
    """(first line, line after the last) of the first table under a heading; heading "" is the start of the file."""
    n = 0
    if heading:
        n = next((k for k, l in enumerate(lines) if l.startswith("##") and heading.lower() in l.lower()), -1) + 1
        if n == 0:
            return None
    while n < len(lines) and not lines[n].lstrip().startswith("|"):
        if heading and lines[n].startswith("#"):
            return None
        n += 1
    end = n
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    return (n, end) if end > n else None


def add(log: Path, heading: str, cells) -> None:
    """Add a row to one table of the review log. A missing log or table is created."""
    lines = (_read(log) or new_log()).splitlines()
    if _table(lines, heading) is None:
        header = TABLES[heading]
        lines += ["", f"## {heading}", "", header, "|" + "---|" * header.count(" | ") + "---|"]
    lines.insert(_table(lines, heading)[1], table_row(cells))
    _write(log, lines)


def rows(text: str | None, heading: str, ids: str = r"(IR|ST|T)-\d+") -> list[list[str]]:
    """The filled rows of the table under a heading whose first cell starts with an ID (a template row with <<...>> is not one)."""
    lines = (text or "").splitlines()
    at = _table(lines, heading)
    out = []
    for line in lines[at[0]:at[1]] if at else []:
        cells = split_cells(line)
        if re.match(ids, cells[0].strip("*` ")) and not any(re.fullmatch(r"<<.*>>", c.strip("*` ")) for c in cells):
            out.append(cells)
    return out


# ---- findings: what the reviewer and the strength check found, and what became of it -----------------------

def findings(text: str | None) -> list[dict]:
    out = []
    for r in rows(text, FINDINGS, r"(IR|ST)-\d+"):
        r = r + [""] * (4 - len(r))
        outcome = r[2].strip("*` ")
        out.append({"id": r[0].strip("*` "), "text": r[1], "outcome": outcome, "why": r[3], "open": not outcome.lower().startswith(CLOSED)})
    return out


def open_reviews(text: str | None) -> tuple[list[str], int]:
    """(the findings nobody settled, the number of rows an independent review wrote)."""
    found = findings(text)
    return [f["id"] for f in found if f["open"]], sum(1 for f in found if f["id"].startswith("IR-"))


def add_findings(log: Path, prefix: str, texts: list[str], outcome: str = "", why: str = "") -> list[str]:
    """New rows IR-n (the reviewer) or ST-n (the strength check). Returns their IDs."""
    last = max([int(f["id"].split("-")[1]) for f in findings(_read(log)) if f["id"].startswith(prefix)], default=0)
    ids = [f"{prefix}-{n}" for n in range(last + 1, last + 1 + len(texts))]
    for i, text in zip(ids, texts):
        add(log, FINDINGS, [i, text, outcome, why])
    return ids


def settle(log: Path, wanted: list[str], outcome: str, why: str) -> list[str]:
    """Write the outcome of findings. Returns the IDs that are not in the log (then nothing is written)."""
    lines = _read(log).splitlines()
    at = _table(lines, FINDINGS)
    place = {split_cells(lines[n])[0].strip("*` "): n for n in range(*at)} if at else {}
    missing = [i for i in wanted if i not in place]
    if not missing:
        for i in wanted:
            lines[place[i]] = table_row([i, split_cells(lines[place[i]])[1], outcome, why])
        _write(log, lines)
    return missing


def record_breaks(log: Path, found: list[str], untried: set[str], key) -> list[str]:
    """Bring the ST rows up to date after a strength check: a row for every new break that no test noticed, and an outcome for the open
    ones that the tests notice now. A break that was not tried this time stays as it is. `key` names a break without its line number.
    Returns the IDs that are open."""
    old = [f for f in findings(_read(log)) if f["id"].startswith("ST-")]
    now = [key(t) for t in found]
    gone = [f["id"] for f in old if f["open"] and key(f["text"]) not in now and key(f["text"]) not in untried]
    if gone:
        settle(log, gone, "fixed", "a later check: the tests notice it, or the code is gone")
    known = [key(f["text"]) for f in old]
    new = []
    for text, k in zip(found, now):
        if k in known:
            known.remove(k)
        else:
            new.append(text)
    if new:
        add_findings(log, "ST", new)
    return [f["id"] for f in findings(_read(log)) if f["open"] and f["id"].startswith("ST-")]


# ---- coding attempts ---------------------------------------------------------------------------------------

def attempts(log: Path, task: str) -> list[list[str]]:
    return [r + [""] * (5 - len(r)) for r in rows(_read(log), "", r"T-\d+") if re.match(rf"\W*{task}\b", r[0])]


def is_open(attempt: list[str]) -> bool:
    return attempt[3].strip("*` ").lower() in ("", "open")


def start_attempt(log: Path, task: str, before: str, idea: str, date: str) -> int:
    """Log an attempt before the coder starts, so that an interrupted one counts too. Returns its number."""
    n = len(attempts(log, task)) + 1
    lines = _read(log).splitlines() or ["# Coding attempts", "", "Written by `check.py` (--task-start and --task-done).", "", ATTEMPTS, "|---|---|---|---|---|"]
    at = _table(lines, "")
    if at is None:
        lines += ["", ATTEMPTS, "|---|---|---|---|---|"]
        at = _table(lines, "")
    lines.insert(at[1], table_row([f"{task}, attempt {n}", before, idea, "open", date]))
    _write(log, lines)
    return n


def end_attempt(log: Path, task: str, result: str) -> None:
    """Write the result of the task's open attempt; nothing when there is none."""
    lines = _read(log).splitlines()
    at = _table(lines, "")
    for n in reversed(range(*at) if at else []):
        cells = split_cells(lines[n]) + [""] * 5
        if re.match(rf"\W*{task}\b", cells[0]):
            if is_open(cells):
                lines[n] = table_row([*cells[:3], result, cells[4]])
                _write(log, lines)
            return
