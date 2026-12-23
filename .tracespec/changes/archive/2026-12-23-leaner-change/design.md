# Design: Close three holes, and a lighter change

> For the test writer, who cannot read the code, and for the coder. Everything a test needs is here.
> Stay inside the project's existing structure and style.

## Existing code facts

- Tests: `unittest`, files `tools/test_*.py`, run by pytest. They make a temporary project, clean up after themselves and never touch the real `~/.claude`.
  Standard library only, Python 3.10, ASCII output.
- `tools/test_kit.py`: `RealEnv(tmp)` is a project with real code (`shop/cart.py`), real tests (`tests/test_cart.py`) and a runner that writes JUnit XML.
  `env.write(rel, text)`, `env.read(rel)`, `env.replace(rel, old, new)`, `env.git_init()` (repository with a first commit), `env.built_change()`,
  `env.archived_change()` (living spec `checkout` with FR-1, FR-2, AC-1, AC-2, linked to `shop/cart.py::total`).
- `tools/test_flow.py`: `Env` and its `run(*args)` -> (exit code, output) of `check.py`; `env.reload()`, `env.state`, `env.save()` for `.tracespec.json`;
  `env.feat(name)` is the entry of a change in it; `env.codes(gate)` -> {finding code: severity}; `env.write_overview(name, text=None)`;
  `PROPOSAL`, `DESIGN`, `DELTA_2`, `SMALL`; `commit(folder, message)`. The goal in `PROPOSAL` is `The goal`, too short for an overview.
- `tools/test_go.py`: `GoCase` with `self.env`, `self.go(*args, rc=0)` (adds `--go`), `self.ran(out)` (the commands that `--go` ran), `self.start(tasks=...)`,
  `self.approve()`, `self.built()`; `TESTS` (the right tests), `HALF` and `RIGHT` (code). `RIGHT` passes `TESTS`.
- `tools/test_speed.py`: `Case` counts the runs of the test command: `self.runs()`, `self.pytest()` switches to runner P, `self.results(*ids)` runs `results.py`,
  and `self.env.read(COUNTER)` has one line of arguments per run.
- `tools/test_basics.py`: `guard(root, role, tool, **tool_input)` -> "deny" or "allow", `make_project(tmp, layout=...)`, `put(root, *names)`. The hook prints
  the reason as `permissionDecisionReason` in JSON.
- `tools/records.py`: `attempts(log, "T-1")` -> rows [task and attempt, before, idea, result, date]; the result of an open one is `open`. The log is
  `.tracespec/changes/<change>/build_loop.md`.
- `current.note(project, key, value)` and `current.noted(project, key)` keep notes in the local cache `.tracespec/cache/current.db`. The note `lastrun` is
  a JSON object; `results.last_run(project, layout)` returns `(cases, time)` or None.
- `--go` asks to settle a break that no test notices (ST-n) before it asks for a review. Only functions recorded on a task are broken, so a new function that no
  task recorded gives no ST row. A code file that changed before `--task-done` and that no test loads gives one too: write such files after `self.built()`, or set
  `layout.strength` to false. The test project has only `shop/**` as code: AC-46 adds `commit.py` to `layout.code`.
- A repository without a commit (AC-48): `env.archived_change()`, then a bare `git init`, then `env.archived_change = lambda: None` and `self.start()`. With
  `git init` at another moment gate 4 stops with CHG001, because only files that were uncommitted at `--new` are left out.
- A changed file outside 'Affected areas' is the error CHG001 at gate 4. Every decision D-n must be named by a task (TASK002).
- A new version: change `Version:` in proposal.md, edit the delta, then `--approve change` again.

### Existing tests that state the old behaviour

The test writer changes these in the same round, and puts the number of the criterion into the name, so that the tool knows which task they wait for. No other
existing test changes.

| Test | What changes | Number in the name |
|---|---|---|
| test_go `test_a_whole_change_in_seven_commands` | after the build `--go` runs `--task-done`, `--gate`, `--strength`, and no `--overview` | AC37 |
| test_go `test_the_checks_of_the_project` | the last run is `--gate`, `--checks`, `--strength`, and no `--overview` | AC37 |
| test_go `test_findings_and_who_may_settle_them` | the code changed after the review: when IR-3 is settled, a review of the change is asked for; after `--review none` the change is archived with the same report | AC26 |
| test_next `test_a_whole_change` | there is no step "start the developer overview"; the review comes first, and `--overview` by hand still makes the skeleton | AC37 |
| test_basics, the test of `results.py` with `test_AC1_ok` and `test_AC2_bad` | without criteria no PASS line; with AC-1 the line `PASS  [AC-1] test_cart::test_AC1_ok` | AC52 |

## Design decisions

| ID | Decision | Why | Source |
|---|---|---|---|
| D-1 | guard.py: the folders that cp, mv, rsync, tar (creating or adding only), zip, 7z, robocopy, xcopy, Copy-Item, Move-Item, Rename-Item and Compress-Archive (with their aliases, also `ren`) take along are searched with the existing `hidden_below`, also after a `cd`, for a name with wildcards, for a list in braces (`{shop,docs}`, in every command that the guard reads in Bash) and for a folder around the project. The target does not count: for cp, mv, rsync, Copy-Item, Move-Item and Rename-Item the value of `-t` (cp, mv; also as `-rt`) or `-Destination`, or without it the last argument; for robocopy and xcopy the second argument. For tar, zip, 7z and Compress-Archive every argument counts, since an archive is not a folder | A copy is what makes a hidden file readable; copying a new file into a mixed folder is daily work | Q-2 |
| D-2 | The `tools:` line of the test writer and the coder goes into the reviewer's file as it is. The guard and the hook of the reviewer stay as they are | Agents with the same tools can read the same cached start; in the last change the reviewer's first call read nothing from the cache | Q-5 |
| D-3 | When gate 3 passes, the entry of the change in `.tracespec.json` gets `judged`: the number of each added or changed criterion and the hash of its row. `passedBefore` loses the criteria that were judged again and gets the new ones of TEST006. The tool knows from `judged` that a gate 3 has passed. No `judged`, and gate 3 passed or a task that serves a criterion is done: everything counts as judged. A finished task without a criterion (the stubs) does not count | The state file is committed, the cache is not; a second computer must decide the same | Q-4, ASM-4 |
| D-4 | `--task-start` also notes a hash of the code files without the tests; an open attempt goes to `--task-done` when it differs. A note of 0.3.0 without it: the tree hash decides, as before | The tree hash changes with every test | Q-4 |
| D-5 | `--review` writes `reviewed` into the entry of the change: path and hash of its code and test files, and the hash of each rule and criterion row of the delta. The files are the code and test files that git reports as changed or new since the start commit, also those that were changed already when the change began, and those recorded on its tasks; without git, all code and test files. A code file or a row that is new, gone or different since then asks for the next review, after gate 4, checks, strength and all findings; test files are listed with it, but do not ask for it alone, and the numbers of the rows stand after the files. No `reviewed`: as in 0.3.0. `--archive` uses the same function | The tool knows the files at the moment the review is recorded, and nobody has to say it. An edit while the reviewer reads is not noticed | Q-3, ASM-3, ASM-4 |
| D-6 | The next review goes to the same reviewer: "send the tracespec-reviewer that reviewed before (start a new one only when it is gone)" with the same brief and the two lines of AC-25; `Settled as fixed: ` names every finding of the reviewer (IR-n) settled as fixed, and the line is left out when there is none | It knows the documents and the code already | ASM-3 |
| D-7 | The template that `--new` prints is templates/small_proposal.md with the four placeholders replaced. No second copy of its text; the rules for the questions are three lines in the step. The step keeps its title, the text `from <folder>/templates/: ` before the file names and the line `next free IDs: ...`, for both tiers; the template comes after them | One source | Q-5 |
| D-8 | overview.py makes the page as text, checks it with the existing overview check, and only then writes it. ID and Source columns are left out. A component is a code file that exists, from the files recorded on the tasks and from 'Affected areas'; its responsibility is the text of the column What. `--go` calls `--overview` for it, before the review | A page that would fail the check is worse than a request to write it | ASM-2 |
| D-9 | The hash of the page the tool wrote is a note in the local cache. Another hash, or no note: the page is edited | When in doubt the words of a person win | ASM-2 |
| D-10 | The command is `git -C "<project>" diff <start commit> -- ./<file> ...`. Every run of characters outside `A-Z a-z 0-9 _ . / -` in a file name becomes `*`. For more than 12 files the paths are `. ":(exclude).tracespec*"`. No command when the start commit is not known or not in the repository | The guard refuses words such as `commit` after a space; `./` and `*` avoid them without loosening the guard | Q-5 |
| D-11 | The note `lastrun` also keeps `took` (seconds, a number) and `cmd` (`layout.testCmd`). Other failing tests stand under the line `Other tests that fail:`. The hint after a run of a part is a line of its own below the totals, and the line with the totals keeps its present words | The limit is measured, not configured | ASM-1 |
| D-12 | The agent files, SKILL.md, the workflows, reference.md, docs/ and CHANGELOG.md say the new behaviour in the same change. workflows/update.md also says that the coordinator sends the test writer when a new version gives a criterion that has a test another result, because the tool cannot tell another result from another wording. The examples are generated again only by `scripts/make_example.py` | AGENTS.md asks for it | Q-1 |

## Interfaces the tests call

Test naming rule: every test name contains the number of the criterion it checks, for example `test_AC14_a_folder_with_a_hidden_test`. A test may name several.

| Name and location | Signature | Behaviour on error |
|---|---|---|
| tools/check.py | the command line, by `env.run(...)` or `self.go(...)`; options as in the criteria, no new option | exit 1 for findings, 2 when it cannot run |
| tools/guard.py | `guard.py <role>` with the hook event as JSON on stdin | prints a decision with `"deny"`, or nothing |
| tools/results.py | `results.py <project> [AC-n ...]` | 0 all selected pass, 1 some fail or a criterion has no test, 2 cannot run |
| tools/results.py `last_run` | `(project: Path, layout: dict) -> tuple[list, str] or None` | None when a file changed |
| tools/current.py `note`, `noted` | `(project, "lastrun", text)`, `(project, "lastrun")`; keys `took` and `cmd` as in D-11 | `noted` returns None without a note |
| `.tracespec.json`, `changes.<change>` | keys `judged` (dict) and `reviewed` (dict), as in D-3 and D-5 | |

Exact lines in the output: `Read, all in one message: `, `What changed: `, `New files, not in it: `, `Changed since your review: `, `Settled as fixed: `, `Other tests that fail:`.
Lists in them are separated by `, `.

When the page has to be written, the review step contains `while it works, write docs/features/<change>.md`, and the step after the review is still
`write the developer overview docs/features/<change>.md`, as today. When the tool wrote the page, the text after `NEXT: ` does not contain
`write docs/features/`. Every title of a step and every line that no rule changes stays word for word: existing tests look for them.

## Affected areas

| Path | New or changed | What |
|---|---|---|
| tools/guard.py | changed | refuses copies of folders with hidden files |
| tools/results.py | changed | one complete run for a short suite, less output |
| tools/steps.py | changed | gate 3 for later criteria, the next review, the briefs |
| tools/check.py | changed | `--new`, `--review`, `--archive`, `--overview`, TIER001 |
| tools/tracing.py | changed | which criteria TEST006 and TEST007 look at |
| tools/overview.py | changed | writes the page of a small change |
| tools/ledger.py | changed | new files and the start commit, from git |
| tools/strength.py | changed | the hash of the code without the tests |
| tools/context.py | changed | the lines for `--new --context` |
| tools/links.py | changed | the test files of criteria |
| templates/*.md | changed | what the briefs and the tool do now |
| templates/agents/*.md | changed | one tool list; when a second test run is needed; the next review |
| workflows/*.md | changed | the same |
| SKILL.md | changed | the first command |
| process.md | changed | the same |
| reference.md | changed | finding codes and keys of the state file |
| docs/*.md | changed | commands, concepts, how it works |
| README.md | changed | only where it describes a changed step |
| CHANGELOG.md | changed | Unreleased |
| scripts/make_example.py | changed | only when an example no longer builds |
| examples/** | changed | generated again |

## Risks

| ID | Risk | What limits it |
|---|---|---|
| R-1 | The guard refuses a copy that is harmless | AC-16; the reason names the file, and single files can be copied |
| R-2 | A review follows a review without end | It is asked for only when code, a rule or a criterion changed after the last one, and says which (D-5) |
| R-3 | A change in progress stops after the update | AC-23 |
| R-4 | `--go` gets slower by the git calls of D-5 and D-10 | They run only from the review on |
