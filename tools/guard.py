#!/usr/bin/env python3
"""PreToolUse hook for the agents of tracespec. Standard library only.

    python guard.py coder     the coding agent: never sees the tests; may write anywhere except tests and protected paths
    python guard.py tester    the test agent:   never sees the code; writes only the tests
    python guard.py reviewer  the reviewer:     sees everything; changes nothing, except its findings (check.py --review)

The project is the nearest folder above the path in use that holds .tracespec.json (or above the session's
folder). Which paths are tests, code and protected comes from its `layout` (globs, see common.py). A path that
matches both tests and code counts as a test.

Both build agents: no search that would read a hidden file, no recursive listing in a shell, no review log (it quotes tests and
code), and the tests run only through results.py (never the test runner itself, check.py or the configured test command). File names
are no secret, so the Glob tool is free. A shell command that plainly writes a file (a redirection, cp, mv, rm, tee, touch, sed -i,
...) has the same limits as the Write tool, and one that copies, moves or archives a folder may not take a hidden file along.
Reads the hook event (JSON) on stdin and prints a deny decision, or nothing to allow. When it cannot decide (a broken event or
state file), it denies.

This is a guard against mistakes, not against an adversary: a shell command can always be written in a way no
pattern catches. The agents' instructions say the same rules; the guard makes an honest slip fail loudly.
"""
from __future__ import annotations

import glob
import itertools
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import classify, find_project, inside, layout_of, literal_prefix, matches, walk_files  # noqa: E402

ROLES = ("coder", "tester", "reviewer")
REVIEW_LOG = [".tracespec/changes/**/review_log.md"]      # findings quote code and tests
READ_TOOLS = {"Read", "NotebookRead"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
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


# what a reviewer may not do in a shell: git commands and check.py commands that change something
GIT_CHANGES = re.compile(r"\bgit\b[^|;&]*?\s(add|am|apply|checkout|cherry-pick|clean|commit|merge|mv|pull|push|rebase|reset|restore|revert|rm|stash|"
                         r"switch|tag)\b")
# The quoted folder of a `git -C` that begins the command: its name is no subcommand ("my merge tool"). Only there, so that no text before
# it can shift how quotes pair; PowerShell also ends a string at a curly quote. Everything after the name is still checked.
GIT_FOLDER = re.compile(r"""\A([ \t]*git[ \t]+-C[ \t]+)(?:"[^"$`\n\r\u201c\u201d\u201e]*"|'[^'\n\r\u2018\u2019\u201a\u201b]*')(?=[ \t])""")
CHECK_CHANGES = re.compile(r"check\.py\b[^|;&]*\s--(go|new|baseline|approve|amend|archive|settle|skip|task-start|task-done|quick|reconfirm|overview|"
                           r"install-hooks|init|checks|strength|export)\b")


def expanded(word: str, cwd: Path, folders: bool = False) -> list[str]:
    """A shell word, and the files (or also the folders) it stands for when it has wildcards (a folder in between is only listed, not
    read)."""
    if not re.search(r"[*?\[]", word):
        return [word]
    pattern = native(os.path.expanduser(word))
    found = glob.iglob(pattern if Path(pattern).is_absolute() else str(cwd / pattern))
    return [word, *(p for p in itertools.islice(found, 2000) if folders or os.path.isfile(p))]


def search_filter(globs: str):
    """Whether a Grep `glob` lets a file through, as ripgrep reads it: the last pattern that matches decides, and ! leaves out. A pattern
    with a folder in it is relative to a place we do not know, so it counts as matching when it lets in, and not when it leaves out."""
    patterns = []
    for g in re.findall(r"(?:\{[^}]*\}|[^\s,{}])+", globs or ""):
        m = re.fullmatch(r"(.*)\{([^}]*)\}(.*)", g)
        patterns += [m.group(1) + x.strip() + m.group(3) for x in m.group(2).split(",")] if m else [g]

    def lets_in(rel: str) -> bool:
        verdict = all(p.startswith("!") for p in patterns)
        for p in patterns:
            bare = p.lstrip("!")
            hit = not p.startswith("!") if "/" in bare or "[" in bare or "{" in bare else matches(rel.split("/")[-1], [bare])
            verdict = not p.startswith("!") if hit else verdict
        return verdict
    return lets_in


def shell_paths(cmd: str) -> list[str]:
    """The words of a shell command that could be paths (quotes and the value of --opt=value taken off)."""
    out = []
    for word in re.split(r"[\s;|&<>()`]+", cmd):
        word = word.split("=")[-1].strip("'\"")
        if word and not word.startswith("-"):
            out.append(word)
    return out


# ---- what a shell command plainly writes -------------------------------------------------------------------

HEREDOC = re.compile(r"<<-?[ \t]*\\?(['\"]?)([\w.-]+)\1([^\n]*)\n(?:.*?\n)??[ \t]*\2[ \t]*(?=\n|$)", re.S)
TOKEN = re.compile(r"""(?P<space>[^\S\n]+|\\\n)|(?P<comment>\#[^\n]*)
    |(?P<dup>\d*[<>]&(?:\d+|-))|(?P<write>(?:\d+|&)?>>?\|?)|(?P<read><+)|(?P<sep>[;|&()`\n]+)
    |(?P<word>(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s;|&<>()`"'\\])+)|(?P<junk>.)""", re.X | re.S)
BEFORE_COMMAND = {"sudo", "xargs", "command", "env", "time", "nohup", "exec", "then", "do", "else", "if", "while", "!", "{"}
COPIES = {"cp", "install", "ln", "rsync", "copy", "copy-item", "cpi"}
MOVES = {"mv", "move", "move-item", "mi", "ren", "rename-item", "rni"}
CHANGES_ALL = {"tee", "touch", "rm", "rmdir", "unlink", "shred", "remove-item", "ri", "del", "erase"}
CHANGES_ONE = {"set-content", "add-content", "clear-content", "out-file", "new-item", "ni"}      # PowerShell: one path, then a value


BRACES = re.compile(r"""\\.|"(?:\\.|[^"\\])*"|'[^']*'|\$\{[^}]*\}|([{},])""", re.S)      # group 1: a brace or comma that Bash reads
MOST_IN_BRACES = 500      # names, and braces and commas, in one command: the hook has only seconds for its answer


def in_braces(word: str):
    """The words that Bash makes of a word with a list in braces: a{b,c}d is abd and acd. Nothing in quotes, no ${NAME}, no {}."""
    marks = [(m.start(), m[1]) for m in BRACES.finditer(word) if m[1]]
    for i, (start, mark) in enumerate(marks):
        depth, cuts = 0, [start]
        for at, c in marks[i:] if mark == "{" else []:
            depth += {"{": 1, "}": -1}.get(c, 0)
            if c == "," and depth == 1 or depth == 0:
                cuts.append(at)
            if depth == 0:
                break
        if mark == "{" and depth == 0 and len(cuts) > 2:
            for a, b in zip(cuts, cuts[1:]):
                yield from (word[:start] + rest for rest in in_braces(word[a + 1:b] + word[cuts[-1] + 1:]))
            return
    yield word


def lists_resolved(cmd: str) -> str:
    """A Bash command with each list in braces written out, as Bash does before it runs the command; the text of a heredoc stays."""
    names = marks = 0

    def written_out(text: str) -> str:
        nonlocal names, marks
        out = []
        for m in TOKEN.finditer(text):
            words = [m.group()]
            if m.lastgroup == "word" and "{" in m.group():
                marks += sum(1 for b in BRACES.finditer(m.group()) if b[1])
                if marks <= MOST_IN_BRACES:
                    words = list(itertools.islice(in_braces(m.group()), MOST_IN_BRACES + 1))
                    names += len(words) if len(words) > 1 else 0
                if max(names, marks) > MOST_IN_BRACES:
                    raise ValueError("the lists in braces of this command are too long to check; use fewer names in one command")
            out.append(" ".join(words))
        return "".join(out)

    done, at = "", 0
    for m in HEREDOC.finditer(cmd):
        done += written_out(cmd[at:m.end(3)]) + cmd[m.end(3):m.end()]
        at = m.end()
    return done + written_out(cmd[at:])


def command_text(tool: str, data: dict) -> str:
    """The command of a shell call, as the checks read it."""
    cmd = str(data.get("command") or "")
    return lists_resolved(cmd) if tool == "Bash" else cmd      # in PowerShell braces hold a script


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


def command_of(words: list[str]) -> tuple[str, list[str]]:
    """The name of a simple command and the words after it. `git rm` and `git mv` count as rm and mv, another git command as nothing."""
    while words and (words[0] in BEFORE_COMMAND or re.match(r"[A-Za-z_]\w*=", words[0])):
        words = words[1:]
    if not words:
        return "", []
    name = last_part(words[0]).lower().removesuffix(".exe")
    options = words[1:]
    if name == "git":
        while options and options[0].startswith("-"):
            options = options[2:] if options[0] in ("-C", "-c") else options[1:]
        name, options = (options[0], options[1:]) if options and options[0] in ("rm", "mv") else ("", [])
    return name, options


def changed_by(words: list[str], cwd: Path) -> list[str]:
    """The paths one simple command creates, changes or deletes, for the usual file commands."""
    name, options = command_of(words)
    args = [w for w in options if not w.startswith("-")]
    if name in COPIES | MOVES and len(args) > 1:
        *sources, dest = args
        made = [f"{dest}/{last_part(s)}" for s in sources] if os.path.isdir(cwd / native(dest)) else [dest]
        return made + (sources if name in MOVES else [])
    if name in CHANGES_ALL:
        return args
    if name in CHANGES_ONE:
        flagged = [b for a, b in zip(options, options[1:]) if a.lower() in ("-path", "-literalpath", "-filepath")]
        return flagged or args[:1]
    if name == "truncate":
        return [a for a in args if os.path.exists(cwd / native(a))]
    if (name == "sed" and any(re.match(r"-[a-zA-Z]*i|--in-place", o) for o in options)
            or name == "perl" and any(re.match(r"-[a-z]*i", o) for o in options)):
        return edited_in_place(options)
    return []


def simple_commands(cmd: str, cwd: Path):
    """For each simple command: its words, the files its output is redirected to, and the folder it runs in, also after a `cd`."""
    words: list[str] = []
    into: list[str] = []
    outside: list[Path] = []                               # the folders to come back to after ( ... )
    after = ""                                             # the redirection the next word belongs to
    for m in TOKEN.finditer(HEREDOC.sub(r" \3\n", cmd) + "\n"):
        kind = m.lastgroup
        if kind == "word":
            word = re.sub(r"[\"']", "", m.group())
            if after == "write":
                into.append(word)
            elif not after and word:
                words.append(word)
            after = ""
        elif kind in ("write", "read"):
            after = kind
        elif kind == "sep":
            yield words, into, cwd
            if len(words) == 2 and words[0] in ("cd", "pushd", "Set-Location"):
                cwd = cwd / native(os.path.expanduser(words[1]))
            for c in m.group():
                if c == "(":
                    outside.append(cwd)
                elif c == ")" and outside:
                    cwd = outside.pop()
            words, into, after = [], [], ""


def written_paths(cmd: str, cwd: Path) -> list[str]:
    """The paths a shell command plainly writes: redirections, and the usual commands that create, change, move or delete files,
    also after a `cd`. Not what a program writes by itself (python -c, a formatter): no pattern can see that."""
    out: list[str] = []
    for words, into, folder in simple_commands(cmd, cwd):
        for p in into + changed_by(words, folder):         # not a variable, nor a device such as /dev/null
            if p and not p.startswith(("$", "/dev/")) and p.lower() != "nul":
                out.append(str(folder / native(os.path.expanduser(p))))
    return out


# ---- what a shell command takes along ----------------------------------------------------------------------

TARGET_LAST = {"cp", "copy", "copy-item", "cpi", "rsync"} | MOVES
TARGET_SECOND = {"robocopy", "xcopy"}
ARCHIVERS = {"zip", "7z", "7za", "compress-archive"}
NEEDS_RECURSE = {"cp", "copy", "copy-item", "cpi", "zip"}   # without -r these leave out what is in a folder
PS_VALUE = re.compile(r"-(filter|include|exclude|credential|erroraction|ea|warningaction|wa)$", re.I)


def tar_takes(options: list[str], cwd: Path) -> list[tuple[str, Path]]:
    """What a tar command puts into an archive; nothing when it lists or extracts. After -C the names belong to another folder."""
    short = [o for i, o in enumerate(options) if re.match(r"-[^-]", o) or i == 0 and not o.startswith("-")]
    if not (any(set("cru") & set(re.split(r"[fCTX]", o)[0]) for o in short) or {"--create", "--append", "--update"} & set(options)):
        return []
    out, change = [], False
    for o in options:
        m = re.match(r"(?:-C|--directory=)(.+)", o)
        if change or m:
            cwd, change = cwd / native(os.path.expanduser(o if change else m[1])), False
        elif re.match(r"-[^-fTX]*C$|--directory$", o):
            change = True
        elif not o.startswith("-"):
            out.append((o, cwd))
    return out


def taken_by(words: list[str], cwd: Path) -> list[tuple[str, Path]]:
    """The files and folders one simple command copies, moves or archives, each with the folder its name belongs to. Not the target of a
    copy: a new file may go into a folder with hidden files."""
    name, options = command_of(words)
    if name == "tar":
        return tar_takes(options, cwd)
    if name in TARGET_SECOND:                              # their options start with a slash; in Git Bash with two
        return [(a, cwd) for a in options if not re.match(r"-|//?[A-Za-z-]+(:.*)?$", a)][:1]
    if name not in TARGET_LAST | ARCHIVERS or name in NEEDS_RECURSE and not any(re.match(r"-.*[rRa]", o) for o in options):
        return []
    options = [part for o in options for part in (o.split(":", 1) if re.match(r"-[A-Za-z]+:.", o) else [o])]      # -Path:shop
    named, args, target, belongs = [], [], name in ARCHIVERS, ""
    for o in options:
        if belongs:
            named += [o] if belongs == "source" else []
            belongs = ""
        elif re.match(r"-(path|literalpath|lp)$", o, re.I):
            belongs = "source"
        elif name in TARGET_LAST and (re.match(r"-(des|new)[a-z]*$", o, re.I)      # -Destination, -NewName
                                      or name in ("cp", "mv") and re.match(r"-[a-zA-Z]*t$|--target-directory$", o)):
            target, belongs = True, "target"
        elif PS_VALUE.match(o):
            belongs = "option"
        elif name in ("cp", "mv") and re.match(r"-[a-zA-Z]*t.|--target-directory=", o):
            target = True
        elif not o.startswith("-"):
            args.append(o)
    if not target and (named or len(args) > 1):
        args = args[:-1]
    return [(part, cwd) for a in named + args for part in dict.fromkeys([a, *a.split(",")]) if part]      # PowerShell: docs,shop


def taken_along(cmd: str, cwd: Path, powershell: bool) -> list[tuple[str, Path]]:
    """What the usual commands in a shell command copy, move or archive: (name, the folder it belongs to), wildcards resolved."""
    if powershell:                                         # there a backslash only separates folders, and a backtick continues the line
        cmd = re.sub(r"`\r?\n", " ", cmd).replace("\\", "/")
    return [(name, base) for words, _, folder in simple_commands(cmd, cwd) for word, base in taken_by(words, folder)
            for name in expanded(os.path.expanduser(word), base, folders=True)]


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
        return classify(r, self.layout) == self.hidden_kind or matches(r, REVIEW_LOG)

    def hidden_below(self, r: str, lets_in) -> str | None:
        """The first hidden file that a search in folder (or file) r would read."""
        if os.path.isfile(self.project / r):               # also for a name that is too long: Path.is_file raises there
            return r if self.hidden_at(r) else None
        return next((f for f in walk_files(self.project, r) if self.hidden_at(f) and lets_in(f)), None)

    def hidden_in_copy(self, name: str, base: Path) -> str | None:
        """The first hidden file in a file or folder that a shell command takes along."""
        where, r = locate(base, name)
        if where is None and self.project is not None and (base / native(name)).resolve() in self.project.parents:
            where, r = self.project, "."                   # a folder around the project takes all of it along
        if where is None:
            return None
        rules = self if where == self.project else Rules(self.role, where, base)
        return rules.hidden_below(r, lambda _: True)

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


def review(tool: str, data: dict, cwd: Path) -> None:
    """The reviewer reads everything and changes nothing in the project, so that nobody has to ask what it changed."""
    only = "You review; you change nothing. Record a finding with check.py <project> --review \"...\", and say in it what is wrong."
    if tool in WRITE_TOOLS and locate(cwd, str(data.get("file_path") or data.get("notebook_path") or ""))[0] is not None:
        deny(only)
    if tool in SHELL_TOOLS:
        cmd = command_text(tool, data)
        if any(locate(cwd, path)[0] is not None for path in written_paths(cmd, cwd)) or GIT_CHANGES.search(GIT_FOLDER.sub(r"\1.", cmd)) or CHECK_CHANGES.search(cmd):
            deny(only)
    sys.exit(0)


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

    if role == "reviewer":
        review(tool, data, cwd)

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

    if tool == "Grep":
        target, pattern = str(data.get("path") or ""), str(data.get("glob") or "")
        project, r = locate(cwd, target) if target else (find_project(cwd.resolve()), ".")
        if project is not None:
            rules = Rules(role, project, cwd)
            if re.search(r"(^|[\s/\\])\.\.([\s/\\]|$)|^([/~]|[A-Za-z]:)", pattern):
                deny("A search pattern may not climb out of the folder (..) or start at the root or the home folder; "
                     f"give the folder in path= and keep the pattern inside it. {rules.why}")
            found = r if rules.hidden_at(r) else rules.hidden_below(r or ".", search_filter(pattern))
            if found:
                deny(f"This search would read {found}. Give path= a file or a folder without hidden files, or leave them out by name, for example "
                     f'glob="!{found.split("/")[-1]}". {rules.why}')
        sys.exit(0)

    if tool in SHELL_TOOLS:
        cmd = command_text(tool, data)
        project = find_project(cwd.resolve())
        if project is None:                                # a session opened elsewhere: the project is named by an absolute path
            for word in shell_paths(cmd):
                if Path(word).is_absolute() and (project := find_project(Path(word))) is not None:
                    break
        rules = Rules(role, project, cwd)
        for name, base in taken_along(cmd, cwd, tool == "PowerShell"):
            found = rules.hidden_in_copy(name, base)
            if found:
                deny(f"The command would take {found} along. Copy, move or archive the files you may see by name, or a folder without "
                     f"hidden files. {rules.why}")
        own = Path(__file__).resolve().with_name("results.py")     # the project may have a tools/ folder too
        rest = named = cmd.replace(str(own), " ").replace(own.as_posix(), " ")
        for word in shell_paths(named):                    # code and tests can share a folder: a visible file in it may be named
            where, rel = locate(cwd, word)
            if where is not None and os.path.isfile(where / rel) and not rules.hidden_at(rel):
                rest = rest.replace(word, " ")
        for p in rules.prefixes:
            if p and segment_pattern(p).search(rest):
                deny(f"The command names {p}/. {rules.why}")
        for word in shell_paths(named):                    # also catches ../ detours and globs with no folder prefix
            for name in expanded(word, cwd):
                where, rel = locate(cwd, name)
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
        if DIRECT_TEST_RUN.search(cmd) or (test_cmd and (test_cmd in cmd or test_cmd in str(data.get("command")))):
            deny("Run the tests only with: python <tracespec skill folder>/tools/results.py <project folder> "
                 "[AC-n ...] (it reports which tests pass or fail, without showing test or code text).")
        if RECURSIVE.search(cmd) or (tool == "PowerShell" and PS_RECURSIVE.search(cmd)):
            deny("Recursive listing or searching could show the hidden files. The Glob tool lists every file; the Grep tool searches "
                 f"where no hidden file is. {rules.why}")
        sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                                 # noqa: BLE001  a crash (exit 1) would let the call through
        deny(f"The guard could not check this call, so it was stopped (tracespec): {e}. Do not work around it: stop and report "
             "this to the main agent.")
