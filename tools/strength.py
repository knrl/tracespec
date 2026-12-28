"""`check.py --strength`: would the tests notice if the code were wrong? Standard library only. Python and languages with braces.

Coverage says that every criterion has a passing test. It cannot say that the test proves anything. This check breaks the code of a
change on purpose, one small thing at a time (> becomes >=, a raise disappears, 10000 becomes 10001), in a copy of the project, and
runs the tests of the criteria that code serves. A break no test notices is a finding: a weak test, or a case the spec is silent about.

It is a warning, not an error. Some breaks change nothing a user could see, and only a person can tell.
"""
from __future__ import annotations

import ast
import copy
import functools
import re
import time
from pathlib import Path

import brace_breaks
import current
import sandbox
from common import classify

MAX_BREAKS = 60
BUDGET = 120                # seconds for all breaks together
SWAPS = {ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn,
         ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div,
         ast.Div: ast.Mult, ast.FloorDiv: ast.Div, ast.And: ast.Or, ast.Or: ast.And}
CONVERSIONS = {"float", "int", "str", "round", "abs", "sorted", "list", "set", "tuple", "bool"}
QUIET = {"log", "logger", "logging", "print", "warnings", "_log", "_logger"}      # a lost log line is not lost behaviour
SKIP_FIELDS = {"decorator_list", "annotation", "returns", "type_params", "format_spec"}
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


# ---- breaking the code -------------------------------------------------------------------------------------

def _root_name(node: ast.AST) -> str:
    while isinstance(node, (ast.Attribute, ast.Call)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else ""


def _changed(node: ast.AST, **fields) -> ast.AST:
    new = copy.copy(node)
    for k, v in fields.items():
        setattr(new, k, v)
    return new


def alternatives(node: ast.AST) -> list[tuple[int, ast.AST]]:
    """The broken versions of one node: (rank, replacement). A low rank is tried first when there is not time for all."""
    out: list[tuple[int, ast.AST]] = []
    if isinstance(node, ast.Compare):
        for n, op in enumerate(node.ops):
            if type(op) in SWAPS:
                out.append((0, _changed(node, ops=[*node.ops[:n], SWAPS[type(op)](), *node.ops[n + 1:]])))
    elif isinstance(node, ast.BoolOp):
        out.append((1, _changed(node, op=SWAPS[type(node.op)]())))
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        out.append((1, node.operand))
    elif isinstance(node, ast.Raise):
        out.append((1, ast.Pass()))
    elif isinstance(node, (ast.BinOp, ast.AugAssign)) and type(node.op) in SWAPS:
        out.append((2, _changed(node, op=SWAPS[type(node.op)]())))
    elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
        out.append((2, ast.Constant(not node.value)))
    elif isinstance(node, ast.Constant) and isinstance(node.value, int):
        out.append((2, ast.Constant(node.value + 1)))
    elif isinstance(node, ast.Constant) and isinstance(node.value, float):
        out.append((2, ast.Constant(round(node.value * 0.9, 6) or 1.0)))
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in CONVERSIONS and len(node.args) == 1 \
            and not node.keywords and not isinstance(node.args[0], ast.Starred):
        out.append((3, node.args[0]))
    elif isinstance(node, ast.Expr) and isinstance(node.value, (ast.Call, ast.Await)):
        call = node.value.value if isinstance(node.value, ast.Await) else node.value
        if _root_name(call) not in QUIET:
            out.append((3, ast.Pass()))
    elif isinstance(node, ast.Return) and node.value is not None:
        empty = isinstance(node.value, ast.Constant) and not node.value.value or \
            isinstance(node.value, (ast.List, ast.Tuple, ast.Dict)) and not ast.unparse(node.value).strip("[](){}")
        if not empty:
            out.append((4, _changed(node, value=ast.Constant(None))))
    return out


def _places(node: ast.AST, nested: bool):
    """(parent, field, index or None, child) for every node below `node`; definitions inside it only when nested."""
    if isinstance(node, ast.If) and "__name__" in ast.unparse(node.test):       # if __name__ == "__main__": no test runs it
        return
    for field, value in ast.iter_fields(node):
        if field in SKIP_FIELDS:
            continue
        for index, child in enumerate(value) if isinstance(value, list) else [(None, value)]:
            if not isinstance(child, ast.AST) or isinstance(child, DEFINITIONS) and not nested:
                continue
            if isinstance(child, ast.Expr) and isinstance(child.value, ast.Call) and _root_name(child.value) in QUIET:
                continue
            yield node, field, index, child
            yield from _places(child, nested)


def _definition(tree: ast.Module, name: str) -> ast.AST | None:
    """The function or class with a qualified name, also inside a top-level if or try."""
    body = tree.body
    found: ast.AST | None = None
    for part in name.split("#")[0].split("."):
        found, stack = None, list(body)
        while stack:
            n = stack.pop(0)
            if isinstance(n, DEFINITIONS):
                if n.name == part:
                    found = n                        # the last definition wins, as when Python runs the file
            else:
                stack += [c for c in ast.iter_child_nodes(n) if isinstance(c, ast.stmt) or isinstance(c, ast.ExceptHandler)]
        if found is None:
            return None
        body = found.body
    return found


def breaks(text: str, names: list[str]) -> list[dict]:
    """The deliberate breaks of the named symbols of one Python file: {symbol, line, before, after, rank, code}. `code` is a
    function that returns the text of the whole file with that one break in it."""
    tree = ast.parse(text.lstrip(chr(0xFEFF)))
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[dict] = []
    for name in names:
        top = tree if name == "<module>" else _definition(tree, name)
        if top is None:
            continue
        # a class counts only for what is directly in it: its new and changed methods are symbols of their own
        for parent, field, index, child in _places(top, nested=isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef))):
            for rank, new in alternatives(child):
                out.append({"symbol": name, "line": child.lineno, "end": child.end_lineno or child.lineno, "rank": rank, "source": lines[child.lineno - 1].strip(),
                            "code": functools.partial(_code_with, tree, parent, field, index, new),
                            "before": ast.unparse(child).split("\n")[0], "after": ast.unparse(new).split("\n")[0]})
    return out


def _code_with(tree: ast.Module, parent: ast.AST, field: str, index: int | None, new: ast.AST) -> str:
    slot = getattr(parent, field)
    if index is None:
        setattr(parent, field, new)
        code = ast.unparse(tree)
        setattr(parent, field, slot)
    else:
        old, slot[index] = slot[index], new
        code = ast.unparse(tree)
        slot[index] = old
    return code


def in_turn(found: list[dict], limit: int) -> list[dict]:
    """At most `limit` breaks, the most telling first, and every symbol gets its turn."""
    queues: dict[tuple, list[dict]] = {}
    for b in sorted(found, key=lambda b: b["rank"]):
        queues.setdefault((b["path"], b["symbol"]), []).append(b)
    out: list[dict] = []
    while queues and len(out) < limit:
        for key in list(queues):
            out.append(queues[key].pop(0))
            if not queues[key]:
                del queues[key]
    return out[:limit]


# ---- what to break, and which tests should notice ----------------------------------------------------------

def symbols_below(g, ids: list[str]) -> list[str]:
    """The code symbols that were built for the given nodes (a symbol stands for itself)."""
    seen, stack = set(ids), list(ids)
    while stack:
        for _kind, c in g.children.get(stack.pop(), []):
            if c not in seen:
                seen.add(c)
                stack.append(c)
    return sorted(i for i in seen if g.nodes.get(i, {}).get("kind") == "symbol")


def criteria_of(g, symbol: str) -> list[str]:
    """The criteria the symbol's tasks serve, also through a rule that a task names."""
    out: set[str] = set()
    for _k, task in g.parents.get(symbol, []):
        for _k2, up in g.parents.get(task, []):
            kind = g.nodes.get(up, {}).get("kind")
            if kind == "criterion":
                out.add(up)
            elif kind == "rule":
                out |= {c for k, c in g.children.get(up, []) if k == "covers"}
    return _by_number(out)


def tests_of(g, criteria: list[str]) -> list[str] | None:
    """Names of the tests of the criteria; None when one of them is only known by its file."""
    names: set[str] = set()
    for ac in criteria:
        for kind, t in g.children.get(ac, []):
            if kind == "verifies":
                if "::" not in t:
                    return None
                names.add(g.nodes[t]["text"].split(".")[-1])
    return sorted(names)


def _by_number(ids) -> list[str]:
    return sorted(set(ids), key=lambda i: int(i.split("-")[1]))


def _only(layout: dict, names: list[str] | None) -> list[str]:
    """Arguments that make pytest run only the named tests and stop at the first failure. Other runners run everything."""
    if not any(Path(p).name.lower() in ("pytest", "pytest.exe", "py.test") for p in layout["testCmd"]):
        return []
    return ["-x", "-k", " or ".join(names)] if names and len(names) <= 200 else ["-x"]


# ---- the check ---------------------------------------------------------------------------------------------

def breakable(path: str) -> bool:
    return path.endswith((".py", *brace_breaks.SUFFIXES))


def measure(project: Path, layout: dict, g, symbols: list[str], limit: int = MAX_BREAKS, budget: float = BUDGET,
            edited: dict[str, set[int] | None] | None = None) -> dict:
    """Break the symbols one thing at a time and run the tests of their criteria. Returns {problem} when nothing could be measured,
    or {findings, noticed, tried, possible, seconds, invalid}. `skipped` lists files that cannot be broken (another language, or Python that
    does not parse). `invalid` counts the breaks of other languages than Python that did not build, or lost tests of the report. edited: path -> the lines
    to break; a file that is not in it, or has None, counts as a whole."""
    skipped = {s.split("::")[0] for s in symbols if not breakable(s.split("::")[0])}
    serves: dict[tuple[str, str], list[str]] = {}
    for s in symbols:
        path, _, name = s.partition("::")
        if breakable(path) and name and (project / path).is_file():
            serves[path, name] = criteria_of(g, s)
    serves = {k: v for k, v in serves.items() if v}
    clean, possible, older = {}, [], []
    index = current.current_symbols(project)
    for path in sorted({p for p, _n in serves}):
        text = (project / path).read_text(encoding="utf-8", errors="replace")
        names = [n for p, n in serves if p == path]
        try:
            if path.endswith(".py"):
                found = breaks(text, names)
                clean[path] = ast.unparse(ast.parse(text.lstrip(chr(0xFEFF))))
            else:
                where = [(n, index[f"{path}::{n}"]["start"], index[f"{path}::{n}"]["end"]) for n in names if f"{path}::{n}" in index]
                found = brace_breaks.breaks(text, Path(path).suffix, where)
                clean[path] = text
        except (SyntaxError, ValueError):
            skipped.add(path)
            continue
        lines = (edited or {}).get(path)
        for b in found:
            (possible if lines is None or lines & set(range(b["line"], b["end"] + 1)) else older).append(dict(b, path=path))
    out = {"skipped": sorted(skipped), "possible": len(possible), "noticed": 0, "tried": 0, "seconds": 0, "findings": [], "untried": [],
           "invalid": 0}
    if not possible:
        return dict(out, nothing=True, untried=[key(describe(b, [])) for b in older])
    findings = out["findings"]
    criteria = _by_number(c for cs in serves.values() for c in cs)
    with sandbox.copy_of(project) as folder:
        for path, code in clean.items():
            (folder / path).write_text(code, encoding="utf-8")
        start = time.monotonic()
        cases, why = sandbox.run_tests(project, folder, layout, [a for a in _only(layout, tests_of(g, criteria)) if a != "-x"])
        timeout = max(10.0, 5 + 4 * (time.monotonic() - start))
        if cases is None:
            return dict(out, problem=f"the tests do not run in a copy of the project: {why}")
        def passing(cases: list[dict]) -> set[str]:            # two tests can have one name: it passes only when both do
            return {c["full"] for c in cases} - {c["full"] for c in cases if c["status"] != "pass"}

        passed = passing(cases)
        before = {c["full"]: set(c["ids"]) for c in cases if c["full"] in passed}
        proven = {i for ids in before.values() for i in ids}       # a criterion without a passing test is what the gates are for
        serves = {k: [c for c in cs if c in proven] for k, cs in serves.items()}
        if not any(serves.values()):
            return dict(out, problem=f"no test of {', '.join(criteria)} passes in a copy of the project (a file that git ignores may "
                                     "be missing there)")

        def noticed(cs: list[str], path: str) -> bool | None:
            """True or False, or None when the break did not build: then it says nothing about the tests."""
            wanted = {n for n, ids in before.items() if ids & set(cs)}
            cases, why = sandbox.run_tests(project, folder, layout, _only(layout, tests_of(g, cs)), timeout)
            if not path.endswith(".py") and (why != "timeout" if cases is None else not wanted <= {c["full"] for c in cases}):
                return None              # a compiler error: no report, or tests that are gone from it (a hang is still a noticed break)
            return cases is None or not wanted <= passing(cases)     # None: a crash or a hang

        unseen, seen = set(), set()
        for path, code in clean.items():                           # first: do the tests run this file at all?
            cs = _by_number(c for (p, _n), x in serves.items() if p == path for c in x)
            if not cs or not path.endswith(".py") and not any(b["path"] == path for b in possible):
                continue             # a file of types only has nothing to run
            (folder / path).write_text("raise RuntimeError('broken on purpose')\n" if path.endswith(".py") else "broken on purpose {{{\n",
                                       encoding="utf-8")
            if noticed(cs, path) is False:
                unseen.add(path)
                findings.append(f"{path}: the tests of {', '.join(cs)} pass even when this file cannot be loaded, so they do not run it "
                                "(or they run an installed copy)")
            (folder / path).write_text(code, encoding="utf-8")
        queue = in_turn([b for b in possible if b["path"] not in unseen and serves[b["path"], b["symbol"]]], limit)
        out["untried"] = [describe(b, []) for b in possible if b not in queue]
        for n, b in enumerate(queue):
            if n and time.monotonic() - start > budget:
                out["untried"] += [describe(x, []) for x in queue[n:]]
                break
            cs = serves[b["path"], b["symbol"]]
            (folder / b["path"]).write_text(b["code"](), encoding="utf-8")
            caught = noticed(cs, b["path"])
            if caught is None:
                out["invalid"] += 1
                out["untried"].append(describe(b, []))
            elif caught:
                out["tried"] += 1
                out["noticed"] += 1
                seen.add(key(describe(b, [])))
            else:
                out["tried"] += 1
                findings.append(describe(b, cs))
            (folder / b["path"]).write_text(clean[b["path"]], encoding="utf-8")
        out["seconds"] = round(time.monotonic() - start)
        out["untried"] = [key(t) for t in out["untried"]]
        # an older line that reads the same says nothing about an edited one that was tried
        out["untried"] += [k for k in (key(describe(b, [])) for b in older) if k not in seen]
    return out


def describe(b: dict, criteria: list[str]) -> str:
    return (f"{b['path']}:{b['line']}: no test of {', '.join(criteria)} notices when `{b['before']}` becomes `{b['after']}`"
            + (f" in `{b['source']}`" if b["source"] != b["before"] else ""))


def key(finding: str) -> str:
    """A finding without its line number and criteria: the same break after an edit somewhere else in the file."""
    return re.sub(r"(:\d+)?: (no test|the tests) of [^`]*? (notices when|pass even when) ", ": ", finding)


def tree_hash(project: Path) -> str:
    """Identifies the code and the tests a result belongs to."""
    return current.hash_now(current.WHOLE_TREE, {}, current.current_files(project)) or ""


def code_hash(project: Path, layout: dict) -> str:
    """Identifies the code without the tests: only a change of it is a coding attempt."""
    files = {p: h for p, h in current.current_files(project).items() if classify(p, layout) == "code"}
    return current.hash_now(current.WHOLE_TREE, {}, files) or ""


def measurable(symbols) -> bool:
    return any(breakable(s.partition("::")[0]) for s in symbols)
