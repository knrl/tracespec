"""Words and numbers that two people could read in two ways: checks of the rules and criteria of a change. Standard library only.

Two agents who never talk to each other build from these sentences. A vague word ("quickly", "properly") lets each of them choose what it
means, and a limit without a criterion at exactly that value is where the one tests `>` and the other writes `>=`. Both are warnings: the
developer sees them with the proposal and can say that a sentence is clear enough.
"""
from __future__ import annotations

import re

import living
import tracing

# English only: in other languages the check finds nothing, and says nothing. Words that are often exact ("normal price") are left out.
VAGUE = re.compile(r"\b(" + "|".join((
    r"appropriate(?:ly)?", r"adequate(?:ly)?", r"proper(?:ly)?", r"correctly", r"reasonabl[ey]", r"sufficient(?:ly)?", r"suitabl[ey]",
    r"fast", r"quick(?:ly)?", r"slowly", r"efficient(?:ly)?", r"user[- ]friendly", r"intuitive(?:ly)?", r"seamless(?:ly)?", r"robust(?:ly)?",
    r"graceful(?:ly)?", r"flexibl[ey]", r"as (?:needed|required|appropriate|expected|usual|necessary)", r"(?:if|when|where) (?:possible|needed|necessary|"
    r"appropriate|applicable)", r"and so on", r"and/or", r"etc")) + r")\b", re.I)
# Some words in VAGUE (e.g. German "fast" = "almost") are common exact words in another language.
# Only flag them when the sentence also contains a common English function word.
ENGLISH_HINT = re.compile(r"\b(?:the|a|an|is|are|was|were|be|been|to|of|and|or|in|on|for|with|that|this|it|as|at|by|from|not|must|should|will|can|when|if)\b", re.I)
AMBIGUOUS_LANG = frozenset({"fast"})
QUOTED = re.compile(r"`[^`]*`|\"[^\"]*\"|“[^”]*”")
NUMBER = r"(\d+(?:[,\u00a0\u202f]\d{3})*(?:\.\d+)?)"      # 5,000 or 100.00
UNIT = r"(?:\s*[^\W\d]+){0,3}?"        # "10 units or more"
LIMIT = re.compile(
    rf"(?:\b(?:over|above|below|under|at least|at most|up to|no more than|not more than|more than|less than|fewer than|exceeds?|exceeding|"
    rf"from|until|max(?:imum)?(?: of)?|min(?:imum)?(?: of)?)|[<>≤≥]=?)\s*[^\w\s]?\s*{NUMBER}"
    rf"|{NUMBER}{UNIT}\s+(?:or|and)\s+(?:more|less|fewer|above|over|below|under|older|younger|later|earlier)\b", re.I)


def _value(text: str) -> float:
    return float(re.sub(r"[^\d.]", "", text))


def numbers(text: str) -> set[float]:
    return {_value(n) for n in re.findall(NUMBER, tracing.ID_RE.sub(" ", text))}


def limits(rule: str) -> list[str]:
    """The numbers a rule uses as a limit, as they are written."""
    out: list[str] = []
    for m in LIMIT.finditer(rule):
        n = m.group(1) or m.group(2)
        if n not in out:
            out.append(n)
    return out


def check(rows: list[dict], criteria: dict[str, list[str]], add) -> None:
    """rows: the delta rows of the change. criteria: every criterion of the touched capabilities after the merge (its table cells)."""
    for r in rows:
        if r["op"] not in ("ADDED", "MODIFIED") or len(r["cells"]) < 2:
            continue
        is_rule = not r["id"].startswith("AC-")
        text = r["cells"][1] if is_rule else r["cells"][2] if len(r["cells"]) > 2 else ""
        unquoted = QUOTED.sub(" ", text)
        has_english = bool(ENGLISH_HINT.search(unquoted))
        words = list(dict.fromkeys(
            w for m in VAGUE.finditer(unquoted)
            if (w := m.group(0).lower()) not in AMBIGUOUS_LANG or has_english
        ))
        if words:
            add("SPEC016", "warning", f"{r['id']} says '{', '.join(words)}': two readers can take that in two ways. Say what can be measured, a "
                "value or an example")
        if is_rule and living.table_of(r["id"]):
            named = set()
            for c in criteria.values():
                if r["id"] in tracing.ids_of(c[1] if len(c) > 1 else ""):
                    named |= numbers(" ".join(c[2:3]))
            open_ = [n for n in limits(text) if _value(n) not in named]
            if open_:
                add("SPEC017", "warning", f"{r['id']} has the limit {', '.join(open_)}, and no criterion of it uses exactly that value: add one that says "
                    "what happens there")
