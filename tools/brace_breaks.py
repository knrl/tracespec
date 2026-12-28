"""Deliberate breaks for languages with braces, for `check.py --strength`. Standard library only.

Python is broken through its syntax tree (strength.py). Here there is none: strings and comments are blanked out, and only operators
and values that can be told apart safely are changed, one at a time. A break that does not build is not counted (strength.py sees that
tests are missing from the report), so a wrong guess here costs a run and never looks like a caught break.
"""
from __future__ import annotations

import re

SUFFIXES = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".java", ".cs", ".kt", ".go", ".c", ".cc", ".cpp", ".h", ".hpp")

SCRIPT = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")       # where /.../ can be a regular expression
LONGEST = 500                                                 # a longer line is generated or minified code
STRINGS = (r"""//[^\n]*|/\*.*?(?:\*/|\Z)|(?:\$@|@\$|@)"(?:""|[^"])*"|R"(?P<mark>[^\s()\\"]{0,16})\(.*?\)(?P=mark)"|\"\"\".*?\"\"\"|"""
           r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|""")
PLAIN = re.compile(STRINGS + r"`(?:\\.|[^`\\])*`", re.S)
RAW = re.compile(STRINGS + r"`[^`]*`", re.S)                   # Go: a backslash means nothing between backticks
# a slash after one of these starts a regular expression, not a division
WITH_REGEX = re.compile(r"""(?P<regex>(?:(?<=[(,=:\[!&|?{};])|(?<=[(,=:\[!&|?{};] )|(?<==>)|(?<==> )|(?<=return )|^[ \t]*)"""
                        r"""/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/)|""" + PLAIN.pattern, re.S | re.M)
# TypeScript that is gone before a test runs: a type alias and an interface
TYPES = re.compile(r"^[ \t]*(?:export[ \t]+)?(?:declare[ \t]+)?(?:type[ \t]+\w+[^\n=;{]*=(?:[^\n;{]|\{[^{}]*\}|\n[ \t]*(?=[|&]))*"
                   r"|interface[ \t]+[^{;]*\{(?:[^{}]|\{[^{}]*\})*\})", re.M)
PREPROCESSOR = re.compile(r"^[ \t]*#[^\n]*", re.M)

# (rank, what, replacement or a function of the match). A low rank is tried first when there is not time for all.
RULES = [(rank, re.compile(pattern), new) for rank, pattern, new in (
    (0, r"(?<=\s)<(?=\s)", "<="), (0, r"(?<=\s)<=(?=\s)", "<"), (0, r"(?<=\s)>(?=\s)", ">="), (0, r"(?<=\s)>=(?=\s)", ">"),
    (0, r"===", "!=="), (0, r"!==", "==="), (0, r"(?<![=!<>])==(?!=)", "!="), (0, r"!=(?!=)", "=="),
    (1, r"&&", "||"), (1, r"\|\|", "&&"), (1, r"(?<=[(\s&|])!(?=[\w(])", ""), (1, r"\bthrow\b[^;{}\n]*;", ";"),
    (2, r"(?<=\s)\+(?=\s)", "-"), (2, r"(?<=\s)-(?=\s)", "+"),
    (2, r"(?<!function )(?<!yield )(?<!import )(?<!export )(?<=\s)\*(?=\s)", "/"), (2, r"(?<=\s)/(?=\s)", "*"),
    (2, r"(?<=\s)\+=(?=\s)", "-="), (2, r"(?<=\s)-=(?=\s)", "+="),
    (2, r"\btrue\b", "false"), (2, r"\bfalse\b", "true"),
    (2, r"(?<![\w.$])(?:0|[1-9]\d*)(?![\w.])", lambda m: str(int(m.group()) + 1)),
    (2, r"(?<![\w.$])\d+\.\d+(?![\w.])", lambda m: str(round(float(m.group()) * 0.9, 6) or 1.0)),
)]


def code_only(text: str, suffix: str) -> str:
    """The text with strings, comments and preprocessor lines turned into spaces; every place stays where it was."""
    blank = lambda m: re.sub(r"[^\n]", " ", m.group())  # noqa: E731
    out = (WITH_REGEX if suffix in SCRIPT else RAW if suffix == ".go" else PLAIN).sub(blank, text)
    if suffix in (".ts", ".tsx"):
        out = TYPES.sub(blank, out)
    return PREPROCESSOR.sub(blank, out) if suffix in (".c", ".cc", ".cpp", ".h", ".hpp", ".cs") else out


def breaks(text: str, suffix: str, symbols: list[tuple[str, int, int]]) -> list[dict]:
    """The deliberate breaks of the named symbols (name, first line, last line) of one file, as strength.breaks gives them."""
    lines, bare = text.split("\n"), code_only(text, suffix).split("\n")
    owner: dict[int, str] = {}
    for name, start, end in sorted(symbols, key=lambda s: s[1] - s[2]):        # the smallest symbol around a line owns it
        owner.update(dict.fromkeys(range(start, end + 1), name))

    def with_line(n: int, new: str):
        return lambda: "\n".join([*lines[:n - 1], new, *lines[n:]])

    out = []
    for n in sorted(owner):
        if n > len(lines):
            break
        if len(lines[n - 1]) > LONGEST:
            continue
        for rank, what, new in RULES:
            for m in what.finditer(bare[n - 1]):
                line = lines[n - 1]
                broken = line[:m.start()] + (new(m) if callable(new) else new) + line[m.end():]
                out.append({"symbol": owner[n], "line": n, "end": n, "rank": rank, "source": line.strip(), "before": line.strip(),
                            "after": broken.strip(), "code": with_line(n, broken)})
    return out
