#!/usr/bin/env python3
"""Print one version's section of CHANGELOG.md (the text under '## [x.y.z] - date'), without its line wrapping. Used by the release workflow.

    python scripts/changelog_section.py 0.1.0
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def section(text: str, version: str) -> str | None:
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else None


def unwrapped(text: str) -> str:
    """One line per paragraph and list item: GitHub shows every line break of a release's text, so wrapped lines would look ragged."""
    out: list[str] = []
    fenced = False
    for line in text.splitlines():
        fence = line.lstrip().startswith("```")
        starts = fenced or fence or not line.strip() or re.match(r"\s*([-*+]|\d+\.)\s|#|\||>", line)
        if starts or not out or not out[-1].strip() or re.match(r"#|\s*```", out[-1]):
            out.append(line)
        else:
            out[-1] += " " + line.strip()
        fenced ^= fence
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    body = section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), argv[0])
    if not body:
        print(f"CHANGELOG.md has no section for version {argv[0]}", file=sys.stderr)
        return 1
    print(unwrapped(body))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
