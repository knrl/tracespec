# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html). While the version is below 1.0.0, minor versions may change the
format of what TraceSpec writes into a project; the notes say so when they do.

## [Unreleased]

### Added

- `--doctor` warns when an installed agent file differs from the one of this version.
- **`--strength` also breaks JavaScript, TypeScript, Java, C#, Kotlin, Go, C and C++:** operators and values, never strings or comments.
  A break that does not build is not counted. For such a change `--go` now runs it, which takes up to about two minutes; `"strength": false`
  in the layout turns it off.
- The reviewer's brief names who calls the changed code, found by name, so the reviewer does not have to search for it.
- **The model and the effort level of each agent are yours to choose.** An update keeps a `model:` or `effort:` line that you add to the head of an
  installed agent, and `--doctor` shows it. Without one an agent works at the level of your session.
- **Where did the tokens go?** `bench/usage.py <session id>` shows it for a session and each of its agents, from the transcripts on your computer.
- **A second example project,** [`examples/library`](examples/library): a small change with one document, a bug fix and a refactor.
- A short recording at the top of the README, and links to TraceSpec's own specs in [Examples](docs/examples.md).
- **`--new ... --context <file>...`** also prints the rules and criteria that the files you expect to change have to keep.

### Changed

- When `check.py <folder> --init` cannot recognise the root, it lists recognised direct subfolders and suggests initialising one separately or configuring a custom unified test command. It does not combine their layouts.

- **The tool writes the overview of a small change** (at most 3 rules and 3 decisions) from the approved proposal, before the review. It may be
  edited; until then it follows the documents. For a larger change the agent writes the page while the reviewer works, and no skeleton is created first.
- **Fewer turns to the first draft.** For a small change `--new ... --go` prints the template with the name, the title and the next free numbers
  filled in, and what to ask. In a folder without `.tracespec.json` it says how to set the project up.
- **The brief of an agent names what to open,** so that it can read all of it at once, and the reviewer's brief has the git command that shows the change.
- **Shorter test runs and output.** A suite that takes less than 20 seconds always runs completely, so no second run is needed. `results.py` names
  the tests of the criteria it was asked for, and at most 10 others that fail.
- A small change with more than 3 rules may stay in the small tier; `TIER001` says that it could be split.
- The three agents have the same list of tools. The guard still refuses every edit of the reviewer.

### Fixed

- **A test file that cannot be loaded is no longer reported like a failing test.** `--doctor` names it as a problem, and the baseline says to
  repair it or set up its environment instead of suggesting `layout.knownFailing`.
- **A build agent could copy a folder with hidden files and read the copy.** The guard refuses to copy, move or archive such a folder.
- **Code written after the review was never reviewed.** When code, a rule or a criterion changes after a review, `--go` asks the same reviewer to
  look at it, and `--archive` refuses until then. The developer can skip it.
- **A criterion added by a second approval was not checked before its code was written.** It goes through gate 3 now, and an edit of the tests
  alone no longer counts as a coding attempt.
- On Linux with an older Python (seen with 3.10), the guard refused every command with a word of more than 255 characters, such as JSON
  without spaces.
- `--new` in a project without a test command no longer creates a half-started change: it writes nothing and says to complete the layout.
- The reviewer's guard no longer refuses its `git -C "<folder>"` command when the folder's name has a word such as `merge`.
- A change that 0.3.0 started goes on as before: no gate and no review is asked for a second time.

## [0.3.0] - 2026-12-23

One command now does everything that needs no judgement, and the tool keeps the records. The same small change takes the agent 7 commands
instead of 21, the text it loads for one is a third shorter, and the whole test suite runs far less often. C#, Java, TypeScript, C++ and Kotlin get
one entry per method, as Python has it.

**To update:** `git pull`, run `python install.py` again (it adds a third agent) and restart Claude Code. A change that is in progress can go on.

### Added

- **`check.py --go`** runs every next step that needs no judgement (baseline, gates, task bookkeeping, checks, test strength, archive) and stops
  at the first one that does, with a ready brief for the agent or the question for the developer. It also goes on after another command:
  `--approve change ... --go`. `--next` still only looks.
- **The tool writes the records.** `--task-start` logs each coding attempt before it starts and `--task-done` its result; a second attempt has to
  say what it does differently, and only the developer can allow a fourth. `--review` records findings and `--settle` their outcome: "fixed" is
  refused when neither the code nor the tests changed, and putting a finding off takes the developer's name and words. `--skip` records a
  check that the developer decided to go on without. A break that no test noticed is a finding too, and the archive waits for its outcome.
- **An agent for the review, `tracespec-reviewer`.** It can read everything and change nothing, and it records its findings itself, so nobody
  in between can leave one out. It looks first at criteria whose tests passed before the code was written.
- **Unclear sentences are named before the approval:** words that two readers can take in two ways (`SPEC016`, English only), and a limit such as
  "over 100" without a criterion at exactly 100 (`SPEC017`). Both are warnings.
- The summary for the approval and the closing report are put together by the tool from the files. The report suggests a line for the commit
  message that ties the commit to the change and its rules.
- `--checks` runs the project's own `checks` (lint, types, build); `--go` does it when the last task is done. Before, the agent ran them.
- `"approveBuild": true` in `.tracespec.json` keeps a finished change open until somebody approved exactly the code that was built.

### Changed

- `--archive` counts the open findings itself and refuses when no review is recorded. `--ir-open N` is not needed any more and still works.
- `--task-done` also refuses when the task broke a test that is not about a later task, and prints why each test fails.
- **The guard refuses less and hides one file more.** The build agents may list file names everywhere and search wherever the search would not read
  a hidden file; before, a layout such as `**/*.py` switched searching off. Wildcards in a shell command are looked up. The review log is
  hidden from both, because it quotes tests and code.
- A project-wide `DRIFT` is no longer shown for the files a change in progress has edited itself.
- `workflows/build-loop.md` and `templates/review_log.md` are gone; the tool does what they described.
- **Fewer and shorter test runs.** The last complete run counts for the next check when no file has changed since, whoever started it (`--run` asks for
  a new one; the archive and an audit always run the tests). While an agent works on a criterion, only the tests of that criterion run (pytest,
  vitest, jest, gotestsum, `dotnet test`, Maven).
- **One coder builds all tasks of a change** instead of a new one for each, which had to read the documents and the code again.
- **`--strength` breaks only the lines that the change wrote or edited,** no longer everything in a function it touched.
- **Tests that name the criteria of another list** and were there before the change no longer stop it (`TEST009`, one line for all of them), and
  a new criterion gets a number that no test has in its name.
- **A baseline that misses tests is noticed:** a test file that cannot be loaded is named, and nothing is recorded when it stopped the whole run. The
  Python preset goes on without such a file.
- A finding that comes many times is printed five times and then counted.
- **The approval confirms the open assumptions it shows.** Before, each had to be set to confirmed in the document first. An open question still
  blocks the approval.

### Fixed

- **An edit of one method no longer flags the whole class.** A class stands for its own text, without its methods and nested types, which have
  entries of their own.
- **C#, Java, TypeScript and others without universal-ctags:** a class was one block. Now each method has an entry of its own, and so has each
  test in a `describe` block.
- **Links of 0.2.0 keep their code.** The update alone reports no drift: a link to a class stays valid until the class or one of its members is
  edited. Then the next archive or reconfirm replaces it by links to every class and method it stood for. `--archive` now also follows
  code that was moved, and prints the links it drops.
- A test class or `describe` block with the number of a criterion in its name covers the tests inside it, except those with a number of their own.
- **Node on Windows:** the test commands for vitest and jest could not start there, because `npx` is a `.cmd` file; the same goes for `mvn` and
  `gradlew.bat`.
- **Node in the quick lane:** its copy of the project had no `node_modules`, so no test could run in it.
- **Go:** `TestAC31_RejectsEmptyCart` was not recognised as a test for AC-31, so no criterion could pass. `testAC31...` works now too.
- **.NET:** the reports are read from the folder of each test project, where the logger writes them, and `bin` and `obj` next to a `.csproj` do not
  count as code.
- A criterion number that stood in a test file before the change, as sample data or in a comment, no longer counts as its test when the work for the
  test writer is worked out.
- Tests and code in one folder (`tools/a.py` next to `tools/test_a.py`): `--doctor` said that the agents were not kept apart although they were, and
  a build agent could not name its own files in a shell command. In a project with a `tools` folder it could not run the tests either.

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

[Unreleased]: https://github.com/knrl/tracespec/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/knrl/tracespec/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/knrl/tracespec/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/knrl/tracespec/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/knrl/tracespec/releases/tag/v0.1.0
