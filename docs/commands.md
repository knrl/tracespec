# Commands

## Slash commands (in Claude Code)

| Command | What it does |
|---|---|
| `/tracespec <request>` | Same as `propose`. With no argument it continues the active change. |
| `/tracespec quick <request>` | A refactor, or a bug fix with a test that fails first. No documents, no approval; the tool accepts or refuses the edit. |
| `/tracespec explore <topic>` | Read-only thinking partner. Writes nothing unless you ask. |
| `/tracespec propose <request>` | Discover the project (first time), ask questions, write the change folder, stop for your approval. |
| `/tracespec apply [change]` | Tests that fail first, then code, task by task. Resumable. |
| `/tracespec update [change]` | Revise the documents: an amendment, or a new version approved again. |
| `/tracespec verify [change]` | Test strength, the project's own checks, independent review, the overview. |
| `/tracespec archive [change]` | Merge the delta into the living specs, write the baseline and ledger, move to the archive. |
| `/tracespec audit` | Find drift in specs, code and tests; resolve it on purpose. |
| `/tracespec trace <target>` | Ask how something relates to the rest of the graph. |
| `/tracespec list`, `show <change>`, `view` | Changes with progress, a delta view, a one-screen dashboard. |

## The command-line tool

`check.py` lives in the skill's `tools/` folder (`~/.claude/skills/tracespec/tools/check.py` once installed). The agent runs it for
you; run it yourself when you want a quick answer. `<project>` is the project root.

```
python check.py <project> [options]
```

### What to do next

| Command | Purpose |
|---|---|
| `--go [--change NAME]` | Do every next step that needs no judgement: baseline, gates, task bookkeeping, checks, test strength, archive. It stops at the first step for an agent, for the coordinator or for you, and prints it with a ready brief or question. It also goes on after another command: `--approve change ... --go`. Exit 1 when a step did not pass. |
| `--next [--change NAME]` | Where the change stands and the one next step. It decides from the files, runs no test and changes nothing, so it is safe to run at any time, also by you. |

### Setup and health

| Command | Purpose |
|---|---|
| `<folder> --init` | Create `.tracespec.json` from what the folder looks like: stack, test and code paths, test command. Never overwrites, and refuses inside an existing project. If the root stack is unknown, lists recognised direct subfolders and suggests initialising one separately or configuring a custom unified test command. |
| `[<project>] --doctor [--no-run]` | Is this machine and project ready? Checks Python 3.10+, git (optional), the version of Claude Code, the three agents (and whether their files are those of this version) and their guard hook (it asks the real hook to read a hidden file and expects a refusal), that the test command exists and, unless `--no-run`, that it runs once and writes a JUnit report. Prints `ok`, `warn` or `FAIL` per check with the fix; exit 1 when anything fails. |

### Checks

| Command | Purpose |
|---|---|
| *(no option)* | Structural checks of the active change |
| `--gate N` | Checks for a phase: 1 questions, 2 proposal, 3 tests written, 4 build, 5 close. Gates 3, 4 and 5 run the tests, or take the last complete run of the past hour when no file has changed since. `--archive` and `--audit` always run them. |
| `--run` | Run the tests as part of a check that would not run them on its own, or again although the last run still counts |
| `--change NAME` | A change other than the active one |
| `--matrix` | Run the tests and print the change's traceability matrix |
| `--audit [--no-run] [--ci]` | Compare the working tree with the baseline. `--no-run` does the hash checks only. Exit 1 on any error. |
| `--strength [TARGET] [--limit N]` | Would the tests notice wrong code? Breaks the lines that the active change wrote or edited (with a target: all code of that rule, criterion, file, symbol or capability) one small thing at a time, in a temporary copy, and runs the linked tests. Every break that no test noticed is a warning. Python, and in JavaScript, TypeScript, Java, C#, Kotlin, Go, C and C++ operators and values only; at most 60 breaks (`--limit`) and about two minutes. Exit 2 with `NOT MEASURED` and the reason when it could not tell. |

### Commands that write

The tool does the bookkeeping; the build agents cannot write these.

| Command | Purpose |
|---|---|
| `--new NAME [--tier small\|standard] [--title "..."] [--context FILE...]` | Start a change: its entry in `.tracespec.json`, its folder, and the baseline. With `--context` it also prints the rules and criteria linked to the files you expect to change (at most 40 lines). With `--go` it goes on to the documents: for the small tier it prints the template with the name, the title and the next free numbers filled in. Without a `.tracespec.json` it writes nothing and says how to set the project up. |
| `--baseline` | Run the suite and record the existing tests and uncommitted files (`--new` does it too). It warns when the list may be incomplete, and records nothing when a file that cannot be loaded stopped the whole run |
| `--approve change --by NAME --words "..."` | Record the developer's approval of the proposal, and the commit the scope check starts from. Refuses on any error. |
| `--approve build --by NAME --words "..."` | Record a build approval (needed only with [`approveBuild`](customization.md)) |
| `--amend --note "..."` | Record an edit of an approved proposal, design or task list that changed no delta row |
| `--task-start T-n [--note "..."] [--by NAME]` | Log a coding attempt in `build_loop.md` and note every symbol. A second or third attempt needs `--note`: what it does differently. A fourth needs `--by`: the developer who allowed it. |
| `--task-done T-n` | Tick the task, only when its criteria pass and no other test broke, and record the symbols it touched. Otherwise the attempt is logged as failed, with the reason. |
| `--checks` | Run the project's own [`checks`](customization.md) (lint, types, build) in the project folder. |
| `--review "..." ["..."]`, `--review none` | Record the findings of the independent review, one row each (IR-1, IR-2, ...). The reviewer runs it itself. It also notes the code, the rules and the criteria as they are now: what changes afterwards is reviewed again. |
| `--settle ID... --as fixed\|not-a-problem --note "..."` | Write what became of findings (IR-n) and of breaks that no test noticed (ST-n). `fixed` is refused when neither the code nor the tests changed. |
| `--settle ID... --as follow-up --by NAME --words "..."` | Put a finding off. That is the developer's decision, so it takes their name and words. |
| `--skip strength\|review\|checks --by NAME --words "..."` | Go on without a check, because the developer said so. The log and the closing report name it. |
| `--overview` | Write `docs/features/<change>.md` for an approved change with at most 3 rules and 3 decisions, from its proposal, or bring that page up to date. For any other change, create the skeleton. A page that somebody wrote or edited is never changed. |
| `--archive` | Close the change: refuses on any error, an open finding, a missing review, or code, a rule or a criterion that changed after the last review, then merges, locks and prints a report. |
| `--quick --note "..."` | Accept your uncommitted edit without a proposal and refresh the baseline: a refactor (all tests pass), or a bug fix (a new test fails on the last commit and passes now). Needs git. It refuses an edited test of a criterion, a new test that never failed or names no criterion, older drift, and an edit in the middle of a change. In Python it also says when the tests could not have noticed a slip in the code you edited. |
| `--reconfirm <capability or ID>... --note "..."` | Refresh the baseline when code or tests changed but the behaviour did not, also for edits that are committed. Every criterion must pass. |
| `--install-hooks` | Git hooks (post-commit, post-merge, post-checkout) that run `--sync` and never block. Also prints two optional [Claude Code hooks](customization.md#hooks). |

### Reading

| Command | Purpose |
|---|---|
| `--trace TARGET` | Walk the graph (below). `--impact` is an alias. |
| `--context TARGET...` | Before an edit: the rules, criteria and tests that a file, symbol or line has to keep |
| `--list`, `--view`, `--show CHANGE [--diff]` | Status views |
| `--next-id FR\|NFR\|AC\|NG` | The next free ID |
| `--export FILE [--living]` | Write a matrix as Markdown, on request |
| `--sync [--quiet]` | Refresh the live layer (it runs at the start of every command anyway) |
| `--fingerprint FILE`, `--fingerprint code`, `--detect`, `--version`, `--help` | Helpers (`--help` and `--version` work anywhere) |

The project folder always comes first. An unknown option, a missing value or a number out of range stops the command with exit 2
and a message; it never runs a different check by accident.

### `--trace`

A target is a rule or criterion ID (`FR-12`, `AC-31`), a test name or part of it, a task (`T-2`, or `add-discount/T-2`), a file,
`file::symbol`, `file:line`, an external reference (`JIRA-482`), or a capability.

| Option | Meaning |
|---|---|
| `--up` | Toward the ticket: why it exists |
| `--down` | Toward the code and tests: what was built for it |
| `--story` | The whole of the rule the target belongs to (the default for a test, task, symbol or file) |
| `--depth N`, `--limit N` | How far to walk (default 8) and how many lines to print (default 120) |
| `--json`, `--mermaid` | Machine-readable output, or a layered, colour-coded diagram (request, rules, criteria, tests, tasks, code; green, amber and red by state) to paste into a document. See [How it works](how-it-works.md#traceability-at-a-glance). |

Each node shows its state in angle brackets: code and tests are `ok`, `CHANGED since the last archive` or `MISSING` (with "same text now
at ..." when it moved); a criterion shows its last run and whether it is `fresh` or `stale`; a change not yet archived is marked
`in flight`.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | No errors |
| 1 | Findings with errors, or a refusal |
| 2 | The command could not run (bad arguments, no project, tests cannot run) |

### Finding codes

Warnings never fail a gate. Errors do.

| Code | Meaning |
|---|---|
| STATE001, STATE002 | Invalid `layout` in `.tracespec.json`; no active change |
| SPEC000 | `proposal.md` is missing |
| SPEC001, SPEC004, SPEC014 | After the merge, a rule has no criterion, a criterion covers no rule, or it covers a rule that is not there |
| SPEC002, SPEC003 | An ID is named but defined nowhere, or defined twice |
| SPEC005 | A rule or design decision names no source (a Q, ASM, OPEN or G) |
| SPEC006 | `proposal.md` lacks its Version and Status header lines |
| SPEC007, SPEC008, SPEC009, SPEC013 | A question is still open, or an assumption added after the approval; a required section is missing; TBD or a placeholder remains; "Affected areas" lists no path |
| SPEC010 | An approved delta row changed: new version, approve again |
| SPEC011 | The proposal says Approved but no approval is recorded |
| SPEC012 | The approved proposal, design or task list was edited but no delta row changed: record an amendment (a warning, an error at gate 5) |
| CLR001 | No question was recorded |
| DELTA001, DELTA002 | ADDED id already exists; MODIFIED or REMOVED id does not |
| DELTA005, DELTA011 | An ID clashes with another active change, or is used in two capabilities |
| DELTA006, DELTA008, DELTA009, DELTA012 | A row is outside a `Capability:` heading; a row has too few or too many columns (write a pipe inside a cell as `\|`); a new capability has no Purpose; the change has no delta rows |
| DELTA010 | A living row this change modifies or removes changed after approval (another change was archived) |
| SPEC016 | A rule or criterion uses a word that two readers can take in two ways: "quickly", "properly", "as needed" (warning; English only, and not for text in quotes or backticks) |
| SPEC017 | A rule names a limit, such as "over 100", and none of its criteria uses exactly that value (warning) |
| TIER001 | A small change touches more than three rules: it could be split, and it may also stay as it is (warning) |
| GATE001 | The proposal is not approved yet |
| TASK000, TASK001, TASK002, TASK003, TASK004 | No task list; a criterion or decision is in no task; a task serves something undefined; a task is not done |
| TEST001 | A criterion has no test in the run |
| TEST002 | A new test names a criterion that is undefined, or any test one that the change removes |
| TEST003, TEST004 | Tests cannot run or fail; a criterion has no passing test |
| TEST005 | A new test names no criterion |
| TEST006, TEST007 | A new test already passes, so the reviewer looks at it first (warning); a modified criterion's tests still pass (error). For a criterion that a later approval adds or changes it is always TEST006, because the code may be there |
| TEST008 | No baseline of existing tests is recorded (warning) |
| TEST009 | Tests from before the change name criteria that no spec defines, for example of another list: they do not count (warning, one line for all of them) |
| CHG001, CHG002 | A changed file, uncommitted or committed since the approval, lies outside "Affected areas"; the scope check was skipped because there is no git repository, or it could not see the commits (a warning) |
| LINK001 | A rule or criterion has no code recorded on its tasks (warning) |
| STRENGTH001 | `--strength` changed the code and no linked test noticed: a missing test, a case the spec does not mention, or a change nobody could see (warning). In a change it becomes a finding ST-n that has to be settled before the archive |
| STRENGTH002 | Nobody ran `--strength` for the code and tests as they are now (warning) |
| REF001, REF002 | An external reference is missing or does not match `refPattern` (only when configured) |
| OVERVIEW001 ... OVERVIEW007 | The developer overview is missing, lacks a section (purpose, design, key components), is a placeholder or empty, names a component that does not exist, or is too long (a warning above 60 lines) |
| DRIFT-SPEC, DRIFT-CODE, DRIFT-TEST | The audit: a spec, a linked symbol, or a linked test differs from the baseline |
| UNCOVERED | The audit: a criterion has no passing test in a fresh run |
| UNLINKED-TEST | The audit: a test names a criterion no living spec defines (a warning) |
