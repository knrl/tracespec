#!/usr/bin/env python3
"""PreToolUse hook for the two build agents of tracespec. Standard library only.

    python guard.py coder     the coding agent: never sees the tests; may write anywhere except tests and protected paths
    python guard.py tester    the test agent:   never sees the code; writes only the tests

The project is the nearest folder above the path in use that holds .tracespec.json (or above the session's
folder). Which paths are tests, code and protected comes from its `layout` (globs, see common.py). A path that
matches both tests and code counts as a test.

Both agents: no search that could cover the hidden paths, no recursive listing, and the tests run only through
results.py (never the test runner itself, check.py or the configured test command). A shell command that plainly writes a file
(a redirection, cp, mv, rm, tee, touch, sed -i, ...) has the same limits as the Write tool.
Reads the hook event (JSON) on stdin and prints a deny decision, or nothing to allow. When it cannot decide (a broken event or
state file), it denies.

This is a guard against mistakes, not against an adversary: a shell command can always be written in a way no
pattern catches. The agents' instructions say the same rules; the guard makes an honest slip fail loudly.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import classify, find_project, inside, layout_of, literal_prefix  # noqa: E402

ROLES = ("coder", "tester")
READ_TOOLS = {"Read", "NotebookRead"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SEARCH_TOOLS = {"Grep", "Glob"}
SHELL_TOOLS = {"Bash", "PowerShell"}
# running tests directly would show test or code text in tracebacks; results.py shows one line per test
DIRECT_TEST_RUN = re.compile(
    r"\b(pytest|py\.test|unittest|nose2?|tox|jest|vitest|mocha|rspec|phpunit|gotestsum)\b"
    r"|\b(npm|yarn|pnpm|bun)\s+(run\s+)?test\b|\bgo\s+test\b|\bdotnet\s+test\b|\bcargo\s+test\b"
    r"|\bmvn\b|\bgradlew?\b|check\.py")
RECURSIVE = re.compile(
    r"\b(grep|egrep|fgrep)\b[^|;&]*\s-\w*[rR]|\brg\b|\bfind\b|\btree\b|\bls\b[^|;&]*-\w*R"
    r"|Get-ChildItem[^|;&]*-Recurse|\bdir\b[^|;&]*/s|\bgci\b[^|;&]*-r")
# PowerShell's own names for it, in any case and shortened: -Recurse, -r, -Depth (`ls -r` in Bash only turns the order round)
PS_RECURSIVE = re.compile(r"\b(ls|dir|gci|get-childitem)\b[^|;&]*\s-(r|re|rec\w*|depth)\b", re.I)


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def native(p: str) -> str:
    """Git Bash on Windows writes C:/x as /c/x."""
    return re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", p) if os.name == "nt" else p


def locate(cwd: Path, p: str) -> tuple[Path | None, str | None]:
    """The project a path belongs to and the path relative to it (forward slashes, '.' for the project itself)."""
    if not p:
        return None, None
    path = Path(native(p))
    if not path.is_absolute():
        path = cwd / path
    path = path.resolve()
    project = find_project(path) or find_project(cwd.resolve())
    if project is None:
        return None, None
    try:
        return project, path.relative_to(project).as_posix() or "."
    except ValueError:
        return None, None


def segment_pattern(folder: str) -> re.Pattern:
    """Matches the folder's last name as a whole path segment ('tests', not 'run_tests.py')."""
    name = re.escape(folder.split("/")[-1])
    return re.compile(r"(^|[\s\\/'\"=:(,*<>|;&`{\[@])" + name + r"([\s\\/'\"),*<>|;&`}\]]|$)", re.IGNORECASE)


# git subcommands that print file contents (a diff of an uncommitted test, a grep through the tests) or restore files
GIT_SHOWS_CONTENT = re.compile(
    r"\bgit\b[^|;&]*?\s(diff|difftool|show|grep|stash|blame|cat-file|archive|restore|checkout)\b"
    r"|\bgit\b[^|;&]*?\slog\b[^|;&]*(\s-\w*[pu]\b|--(patch|stat|name|raw|summary|cc))")


def shell_paths(cmd: str) -> list[str]:
    """The words of a shell command that could be paths (quotes and the value of --opt=value taken off)."""
    out = []
    for word in re.split(r"[\s;|&<>()`]+", cmd):
        word = word.split("=")[-1].strip("'\"")
        if word and not word.startswith("-"):
            out.append(word)
    return out


# ---- what a shell command plainly writes -------------------------------------------------------------------

HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([\w.-]+)\1([^\n]*)\n(?:.*?\n)??[ \t]*\2[ \t]*(?=\n|$)", re.S)
TOKEN = re.compile(r"""(?P<space>[^\S\n]+|\\\n)|(?P<comment>\#[^\n]*)
    |(?P<dup>\d*[<>]&(?:\d+|-))|(?P<write>(?:\d+|&)?>>?\|?)|(?P<read><+)|(?P<sep>[;|&()`\n]+)
    |(?P<word>(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s;|&<>()`"'\\])+)|(?P<junk>.)""", re.X | re.S)
BEFORE_COMMAND = {"sudo", "xargs", "command", "env", "time", "nohup", "exec", "then", "do", "else", "if", "while", "!", "{"}
COPIES = {"cp", "install", "ln", "rsync", "copy", "copy-item", "cpi"}
MOVES = {"mv", "move", "move-item", "mi", "ren", "rename-item", "rni"}
CHANGES_ALL = {"tee", "touch", "rm", "rmdir", "unlink", "shred", "remove-item", "ri", "del", "erase"}
CHANGES_ONE = {"set-content", "add-content", "clear-content", "out-file", "new-item", "ni"}      # PowerShell: one path, then a value


def last_part(p: str) -> str:
    return re.split(r"[\\/]", p.rstrip("\\/"))[-1]


def edited_in_place(args: list[str]) -> list[str]:
    """The files of a `sed -i` or `perl -pi` command: what is left after the options and the script."""
    files, script, skip = [], False, False
    for a in args:
        if skip:
            skip = False
        elif a.startswith("-"):
            script = script or bool(re.match(r"-[a-zA-Z]*[ef]$|--(expression|file)", a))
            skip = bool(re.match(r"-[a-zA-Z]*[ef]$|--(expression|file)$", a))
        else:
            files.append(a)
    return files if script else files[1:]


def changed_by(words: list[str], cwd: Path) -> list[str]:
    """The paths one simple command creates, changes or deletes, for the usual file commands."""
    while words and (words[0] in BEFORE_COMMAND or re.match(r"[A-Za-z_]\w*=", words[0])):
        words = words[1:]
    if not words:
        return []
    name = last_part(words[0]).lower().removesuffix(".exe")
    options = words[1:]
    if name == "git":
        while options and options[0].startswith("-"):
            options = options[2:] if options[0] in ("-C", "-c") else options[1:]
        name, options = (options[0], options[1:]) if options and options[0] in ("rm", "mv") else ("", [])
    args = [w for w in options if not w.startswith("-")]
    if name in COPIES | MOVES and len(args) > 1:
        *sources, dest = args
        made = [f"{dest}/{last_part(s)}" for s in sources] if (cwd / native(dest)).is_dir() else [dest]
        return made + (sources if name in MOVES else [])
    if name in CHANGES_ALL:
        return args
    if name in CHANGES_ONE:
        flagged = [b for a, b in zip(options, options[1:]) if a.lower() in ("-path", "-literalpath", "-filepath")]
        return flagged or args[:1]
    if name == "truncate":
        return [a for a in args if (cwd / native(a)).exists()]
    if (name == "sed" and any(re.match(r"-[a-zA-Z]*i|--in-place", o) for o in options)
            or name == "perl" and any(re.match(r"-[a-z]*i", o) for o in options)):
        return edited_in_place(options)
    return []


def written_paths(cmd: str, cwd: Path) -> list[str]:
    """The paths a shell command plainly writes: redirections, and the usual commands that create, change, move or delete files,
    also after a `cd`. Not what a program writes by itself (python -c, a formatter): no pattern can see that."""
    out: list[str] = []

    def add(paths: list[str]) -> None:
        for p in paths:                                    # not a variable, nor a device such as /dev/null
            if p and not p.startswith(("$", "/dev/")) and p.lower() != "nul":
                out.append(str(cwd / native(os.path.expanduser(p))))

    words: list[str] = []
    after = ""                                             # the redirection the next word belongs to
    for m in TOKEN.finditer(HEREDOC.sub(r" \3\n", cmd) + "\n"):
        kind = m.lastgroup
        if kind == "word":
            word = re.sub(r"[\"']", "", m.group())
            if after == "write":
                add([word])
            elif not after and word:
                words.append(word)
            after = ""
        elif kind in ("write", "read"):
            after = kind
        elif kind == "sep":
            add(changed_by(words, cwd))
            if len(words) == 2 and words[0] in ("cd", "pushd", "Set-Location"):
                cwd = cwd / native(os.path.expanduser(words[1]))
            words, after = [], ""
    return out


class Rules:
    """What one role may see and change in one project."""

    def __init__(self, role: str, project: Path | None, cwd: Path):
        self.role = role
        self.project = project
        self.layout, _ = layout_of(project or cwd)
        lay = self.layout
        self.hidden_globs = lay["tests"] if role == "coder" else lay["code"]
        self.hidden_kind = "test" if role == "coder" else "code"
        self.prefixes = [literal_prefix(g) for g in self.hidden_globs]
        shown = ", ".join(self.hidden_globs)
        if role == "coder":
            self.why = (f"The coding agent never sees the tests (tracespec): {shown} are hidden. "
                        "Build from the spec; see which examples fail with results.py.")
        else:
            self.why = (f"The test agent never sees the code (tracespec): {shown} are hidden. "
                        "Write the tests from the spec: its 'Existing code facts' and 'Interfaces the tests call'.")

    def hidden_at(self, r: str | None) -> bool:
        return classify(r, self.layout) == self.hidden_kind

    def covers_hidden(self, r: str) -> bool:
        """A search in folder r could reach hidden files."""
        return any(p == "" or r == "." or inside(p, r) for p in self.prefixes)

    def write_denied(self, r: str) -> str | None:
        kind = classify(r, self.layout)
        if self.role == "tester":
            if kind != "test":
                return (f"You may only change test files ({', '.join(self.layout['tests'])}), not {r}. The code, the "
                        "spec and the settings change through the coding agent, the main agent and the people who approve them.")
            return None
        if kind == "protected":
            return (f"{r} is protected: you may not change {', '.join(self.layout['protected'])}. The spec, the state file "
                    "and the project documents change through the main agent and the people who approve them.")
        return None

    def shell_write_denied(self, r: str) -> str | None:
        """write_denied for a path in a shell command, which can also be a folder with protected files in it."""
        below = [p for p in map(literal_prefix, self.layout["protected"]) if p and inside(p, r)]
        return self.write_denied(r) or (f"{r} holds protected files ({', '.join(below)}): you may not change it as a whole."
                                        if below else None)


def main() -> None:
    role = sys.argv[1] if len(sys.argv) > 1 else ""
    if role not in ROLES:
        deny(f"guard.py needs a role: {', '.join(ROLES)}")
    try:
        event = json.load(sys.stdin)
        cwd = Path(event.get("cwd") or os.getcwd())
        tool = str(event.get("tool_name", ""))
        data = event.get("tool_input") or {}
        if not isinstance(data, dict):
            raise ValueError("tool_input is not an object")
    except (ValueError, AttributeError, OSError):          # a hook that cannot read its event must not let the call through
        deny("The guard could not read the tool call (tracespec), so it was stopped. Try again; if it keeps happening, "
             "tell the developer.")

    if tool in READ_TOOLS | WRITE_TOOLS:
        project, r = locate(cwd, str(data.get("file_path") or data.get("notebook_path") or ""))
        if project is None:
            sys.exit(0)
        rules = Rules(role, project, cwd)
        if rules.hidden_at(r):
            deny(f"{r} is hidden from you. {rules.why}")
        if tool in WRITE_TOOLS:
            reason = rules.write_denied(r)
            if reason:
                deny(reason)
        sys.exit(0)

    if tool in SEARCH_TOOLS:
        target = str(data.get("path") or "")
        if target:
            project, r = locate(cwd, target)
        else:
            project, r = find_project(cwd.resolve()), "."
        if project is not None:
            rules = Rules(role, project, cwd)
            if rules.hidden_at(r) or rules.covers_hidden(r or "."):
                if "" in rules.prefixes:
                    deny("Searching is off: the hidden files sit next to other files, so no search can leave them out. "
                         f"Read the files you need by name. {rules.why}")
                deny(f"Searching {r} would cover the hidden files. Give path= a folder that contains none of them, "
                     f"for example docs/ or the folder you write in. {rules.why}")
            pattern = str(data.get("pattern") or "") + " " + str(data.get("glob") or "")
            path_glob = str(data.get("pattern") or "") if tool == "Glob" else str(data.get("glob") or "")   # Grep's pattern is text
            if re.search(r"(^|[\s/\\])\.\.([\s/\\]|$)|^([/~]|[A-Za-z]:)", path_glob):
                deny("A search pattern may not climb out of the folder (..) or start at the root or the home folder; "
                     f"give the folder in path= and keep the pattern inside it. {rules.why}")
            for p in rules.prefixes:
                if p and segment_pattern(p).search(pattern):
                    deny(f"The search pattern names {p}/. {rules.why}")
        sys.exit(0)

    if tool in SHELL_TOOLS:
        cmd = str(data.get("command") or "")
        project = find_project(cwd.resolve())
        if project is None:                                # a session opened elsewhere: the project is named by an absolute path
            for word in shell_paths(cmd):
                if Path(word).is_absolute() and (project := find_project(Path(word))) is not None:
                    break
        rules = Rules(role, project, cwd)
        for p in rules.prefixes:
            if p and segment_pattern(p).search(cmd):
                deny(f"The command names {p}/. {rules.why}")
        for word in shell_paths(cmd):                      # also catches ../ detours and globs with no folder prefix
            where, rel = locate(cwd, word)
            if where is not None and rules.hidden_at(rel):
                deny(f"The command reads {rel}. {rules.why}")
        for path in written_paths(cmd, cwd):               # the same limits as for the Write tool
            where, rel = locate(cwd, path)
            reason = rules.shell_write_denied(rel) if where is not None else None
            if reason:
                deny(reason)
        if GIT_SHOWS_CONTENT.search(cmd):
            deny("git commands that print file contents (diff, show, grep, log -p, stash, blame, restore, checkout) could show "
                 f"the hidden files. Use git status, or read the files you may see by name. {rules.why}")
        test_cmd = " ".join(rules.layout["testCmd"])
        if DIRECT_TEST_RUN.search(cmd) or (test_cmd and test_cmd in cmd):
            deny("Run the tests only with: python <tracespec skill folder>/tools/results.py <project folder> "
                 "[AC-n ...] (it reports which tests pass or fail, without showing test or code text).")
        if RECURSIVE.search(cmd) or (tool == "PowerShell" and PS_RECURSIVE.search(cmd)):
            deny("Recursive listing or searching could show the hidden files. Use the Grep or Glob tool with a path, "
                 f"or name the folder you need. {rules.why}")
        sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                                 # noqa: BLE001  a crash (exit 1) would let the call through
        deny(f"The guard could not check this call, so it was stopped (tracespec): {e}. Do not work around it: stop and report "
             "this to the main agent.")
