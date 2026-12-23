# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html). While the version is below 1.0.0, minor versions may change the
format of what TraceSpec writes into a project; the notes say so when they do.

## [Unreleased]

## [0.2.0] - 2026-12-23

TraceSpec now tells the agent the next step, tests the tests, and has a short way for bug fixes and refactors. The guard that keeps the tests and
the code apart also works on Windows without Git Bash.

**To update:** `git pull`, run `python install.py` again and restart Claude Code. If you use the optional hooks, run `check.py --install-hooks`
again too. TraceSpec now needs Claude Code 2.1.139 or newer. Projects from 0.1 keep working.

### Added

- **`check.py --strength`: would the tests notice wrong code?** It breaks the code of a change on purpose, one small thing at a time, in a
  temporary copy, and runs the linked tests. A break that no test notices is a warning (`STRENGTH001`), and gate 5 warns when nobody
  measured the current code (`STRENGTH002`). Python only. `"strength": false` in the layout switches it off, for suites that touch real
  systems.
- **`check.py --next`** prints where a change stands and the one next step, from the files. The agent follows it instead of remembering the
  process, so a new session goes on where the last one stopped.
- **`check.py --new <name>`** starts a change: its entry in `.tracespec.json` and the baseline of existing tests.
- **The quick lane: `/tracespec quick`, `check.py --quick`.** A refactor or a bug fix needs no proposal any more. The tool runs the new test on
  the committed code too and accepts the fix only when it failed there. It refuses everything that changes what the specs promise, and it
  warns when the tests are too weak to notice a slip in the code you edited (Python).
- **`check.py --context`** prints the rules, criteria and tests that a file, symbol or line has to keep. An optional Claude Code hook
  (`--install-hooks` prints it) shows them in every session while Claude reads or edits covered code.
- **`bench/`**: a benchmark that compares Claude Code with and without TraceSpec on small tasks with hidden tests. No results are published yet.

### Changed

- **`SKILL.md` is a third of its size** (8 KB instead of 26 KB). Finding codes, the state file and the trace store moved to `reference.md`, and
  setting up a project moved to `workflows/discover.md`; both are read only when needed. `returnTo` in the state file is gone: `--next`
  finds the open step.
- `DELTA010` (a living row changed after the approval) is reported from gate 2 on, not only from gate 3.
- **`--trace ... --mermaid` draws layers.** The diagram now runs left to right in columns (request, rules, criteria, tests, tasks,
  code) and is coloured by state: green when a check passes or code and tests match the baseline, amber when something changed or a
  result is stale, red for a gap (a rule with no criterion, a criterion with no test) or a missing, removed or failing item.
  Two real examples are in `docs/how-it-works.md`.
- **The approval covers the task list in `tasks.md`.** Adding, removing or rewording a task after the approval gives `SPEC012` until it is
  recorded with `--amend`. Ticks, recorded files and notes are progress and do not count. Changes approved by an older version are
  not affected.
- **Tests that share a short name are told apart.** `pkg_a.test_x::test_ok` and `pkg_b.test_x::test_ok` were one test to the checker, so a new
  test without a criterion could pass as an existing one. The baseline now records full names, and findings show the full name when
  the short one is ambiguous. `knownFailing` accepts both, but an ambiguous short name no longer excuses a test: use the full name.
- `--install-hooks` writes the Python that ran it into the git hooks, not a bare `python` that many systems do not have. Run it again to
  update hooks that are already installed.

### Fixed

- **The scope check (`CHG001`) also sees commits.** It looked at uncommitted files only, so committing a file outside "Affected areas" hid
  it. The first approval now records the commit it started from. Commits that a merge or rebase brought in from the default branch, and
  the files of another change archived meanwhile, are left out. When the commits cannot be seen, `CHG002` says so.
- **A pipe in a table cell no longer corrupts a rule or criterion.** `\|` is read and written as a pipe, up to the living spec. A bare pipe, which
  used to cut the row short without a word, is refused (`DELTA008`).
- `knownFailing` means the same everywhere. `--task-done` and `--audit` ignored a listed test, but gate 4 still failed its criterion
  (`TEST004`) and `--trace` showed it as failing.
- A document that is not UTF-8 is named in a message (exit 2) instead of a traceback.
- A task that starts before there is any code records the symbols it creates. It used to say that `--task-start` was missing.
- Archiving a second change with the same name on the same day gets its own folder, not one inside the first.

### Security

- **The guard hook of the build agents starts without a shell.** On Windows without Git Bash, PowerShell could not read the command. Claude Code
  before 2.1.310 then let every call through, so the tests and the code were not kept apart; later versions block every call. A guard that cannot
  start now also stops the call (from Claude Code 2.1.295 on). TraceSpec needs Claude Code 2.1.139 or newer, `--doctor` checks it, and the agents
  may use PowerShell under the same limits. **Run `python install.py` again** to update the agents, and `--install-hooks` for the optional hooks.
- The guard hook refuses the call when it cannot read `.tracespec.json` (for example, during a merge conflict). It used to crash, which let
  the call through.
- The guard hook applies the limits of the Write tool to shell commands that plainly write a file: redirections, `cp`, `mv`, `rm`, `tee`,
  `touch`, `sed -i` and the like. Before, `echo x > .tracespec.json` went through. What a program writes by itself is still not seen.

## [0.1.1] - 2026-11-25

### Changed

- **The developer overview is much shorter.** `docs/features/<change>.md` now has three sections, Purpose, Design (how it fits, the
  shape, the data flow, the key decision) and Key components, about 30 lines in all. The generated "Facts" block (behavior at a
  glance, where to look, how it is verified) is gone, and so is `OVERVIEW006`: rules, criteria, tests and code locations are one
  `--trace` away. `--overview` now only creates the skeleton and never rewrites a file; archive no longer touches it. The length
  warning (`OVERVIEW002`) is 60 non-blank lines instead of 120. An overview written in the old format still passes
  (an "Architecture" heading is accepted for "Design", and an old facts block is left alone).

### Added

- **`check.py <folder> --init`** writes `.tracespec.json` from what the folder looks like, so a developer can set up a project
  without the agent. It never overwrites.
- **`check.py [<project>] --doctor [--no-run]`** checks that the machine and project are ready: Python version, git, both agents and
  their guard hook (it asks the real hook to read a hidden file and expects a refusal), the test command, and one real test run.
  Every failure comes with its fix; the exit code is 1 when anything fails.

### Fixed

- A test result for a criterion that no baseline links to code yet (a change in flight) now goes stale when any code or test file
  changes. It used to show `PASS (fresh)` forever.
- The audit notices a deleted capability folder (archives now keep `specs/index.json`; a project that has not archived since this
  version gets the index on its next archive).
- Binary files in the code paths get no symbols (they used to yield symbols named with control characters).
- `TASK000` can fire: a change with no `T-n` tasks at all is reported once, instead of one `TASK001` per criterion.
- `--list` shows archived changes as finished, not "no tasks".

- A corrupt or truncated `.tracespec.json` is now an error (exit 2) that leaves the file alone. It used to read as "no changes", and
  the next write could have erased it. The state file is written atomically.
- One failing test that names a criterion now uncovers it in `--audit`, `--reconfirm` and `--task-done`, even when another test that
  names it passes.
- Unknown options, missing values, bad numbers and a project folder that is not first stop with a message and exit 2 instead of
  silently running a different check or crashing. `--help` and `--version` work anywhere.
- A damaged `current.db` cache is rebuilt instead of crashing every command (a locked one is left alone). A baseline under a path with
  `#` or `%` can be read. A damaged ledger or a non-object state file is reported, not raised.
- The scope check (CHG001) works in a project that is a subfolder of a git repository and with non-ASCII file names, and its
  absence without git is now a warning (CHG002). Folders named `bin`, `obj`, `target`, `dist` or `venv` below the project root are no
  longer skipped.
- The overview check no longer flags `TODO` or `<<` inside code, and no longer crashes on a file that is not UTF-8. A UTF-8 byte order
  mark no longer degrades a Python file to region symbols. An empty `--trace` query matches nothing.
- Reading the baselines for many criteria is linear, not quadratic.

### Security

- The guard hook fails closed on a malformed event, matches folder names case-insensitively, checks every path in a shell command
  (including `..` detours and layouts whose globs have no folder prefix), refuses git commands that print file contents, and refuses
  search patterns that climb out of the folder.
- The JUnit report is deleted after it is read, because it holds test source and tracebacks. `results.py` never shows the test
  command's error output to the build agents; `check.py` shows it to the coordinator.
- The agents' hook runs with the Python that installed it, not a bare `python` that many systems do not have. The installer says when it
  replaces an agent file.

### Changed

- **A smaller `.tracespec.json`.** The list of pre-existing test names moved from the state file to
  `.tracespec/changes/<change>/baseline.json` (removed at archive), and an archived change now keeps only a small stub in the state
  file instead of its rule hashes, gates and baselines. Projects with the old format keep working; the next `--baseline` and the next
  archive shrink the file.

## [0.1.0] - 2026-11-25

First public release.

### Added

- **The process.** Verbs `explore`, `propose`, `apply`, `update`, `verify`, `archive`, `audit` and `trace`, driven from Claude Code with
  `/tracespec`. One developer approval (the proposal); every other gate is a tool check.
- **Living specs and deltas.** Per-capability specs that change only by archiving a change, which states what it adds, modifies and
  removes. Project-wide, never-reused IDs for rules (FR, NFR), criteria (AC) and non-goals (NG).
- **Independent agents.** `tracespec-test-writer` and `tracespec-coder`, kept apart by a hook: the test writer never sees code and the
  coder never sees tests. Tests are written to fail first; a modified criterion whose test still passes is rejected.
- **A deterministic coverage checker** driven by a real test run (JUnit XML): every criterion needs a test carrying its number, every
  new test needs a criterion, every task is ticked only when its criteria pass.
- **A trace store.** A binary SQLite baseline per capability (ticket, goal or question, rule, criterion, test, task, code symbol) with a
  hash-chained ledger, and a local live layer that follows the working tree and marks test results stale.
- **Symbol-level code links.** Python through `ast`, other languages through universal-ctags when installed, otherwise indentation
  regions.
- **An audit** that reports drift in specs, tests and code, and `reconfirm` for refactors that do not change behaviour.
- **`trace`**: ask how a rule, criterion, test, task, file, symbol, `file:line`, ticket or capability relates to the rest, with
  `--up`, `--down`, `--story`, `--json` and `--mermaid`.
- **Optional external references** (`Ref:` in a proposal, a Ref column on goals), with `layout.refPattern` and `layout.refRequired`.
- **A developer overview** per change in `docs/features/`, checked for completeness, with a generated facts block.
- **Tiers.** A small change is one document and one approval.
- **Git hooks** (`--install-hooks`) and an `install.py` installer.
- **Documentation**, an example project (`examples/shop`), and 90 unit tests.

### Tested

Python 3.10, 3.12 and 3.13 on Linux (git-dependent tests skipped), Python 3.14 on Linux and Windows. macOS and other Python versions
are covered by CI only.

### Known limits

- No call graph: a change in a function does not flag the functions that call it.
- A weak test with the right name passes the checker; the independent review is the only guard.
- Tamper-evident, not tamper-proof.

[Unreleased]: https://github.com/knrl/tracespec/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/knrl/tracespec/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/knrl/tracespec/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/knrl/tracespec/releases/tag/v0.1.0
