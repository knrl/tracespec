# Reference

For the coordinator, on demand: what a finding code means, the state file, the trace store, and what to do by hand when the tool cannot run. `check.py --help` lists the commands.

## What the tool decides

Nothing here is judged by a model. The verdicts come from the tables in the documents, the task list, git, real test runs (JUnit XML) and the trace store. Exit 0: no errors. 1: errors. 2: it could not check. **A gate cannot pass with errors.** Findings for `agent`: fix them in the source document. Findings for `developer`: tell them in plain words. Warnings never block; say what you did about them.

Gates: 1 questions, 2 proposal, 3 tests written, 4 build, 5 close. Gates 3, 4 and 5 run the tests, or take the last complete run of the past hour when no file and no setting of the runner has changed since. `--archive` and `--audit` always run them; `--run` makes any other command do it, for example after an update of installed packages, which are not looked at.

| Check | Rule | Gate |
|---|---|---|
| SPEC001 / SPEC004 / SPEC014 | After the merge, every rule has a criterion and every criterion covers a rule of its capability | 2 |
| SPEC005 | Every FR, NFR and D names its source (Q, ASM, OPEN, G) | 2 |
| SPEC007 / SPEC008 / SPEC009 / SPEC013 | No open question (OPEN); an open assumption (ASM) is confirmed with the approval, and an error after it; the required sections exist; no TBD or placeholder; "Affected areas" lists a path | 2 |
| DELTA001 / 002 / 005 / 011 | ADDED must be new and unique project-wide; MODIFIED and REMOVED must exist; no clash with another active change | 2 |
| DELTA008 / 009 / 012 | Rows have their columns, no more and no fewer (a pipe inside a cell is written `\|`); a new capability has a Purpose; the change has delta rows | 2 |
| SPEC010 | An approved delta row changed: new draft version, approve again | any |
| SPEC012 | The approved proposal, design or task list was edited but no delta row changed: `--amend` (warning; an error at gate 5) | any |
| DELTA010 | A living row this change modifies or removes changed after approval: rebase and approve again | 2 |
| SPEC016 (warning) | A rule or criterion of the change uses a word that two readers can take in two ways ("quickly", "properly", "as needed"; English only, text in quotes or backticks is exempt) | 2 |
| SPEC017 (warning) | A rule names a limit ("over 100", "10 or more") and no criterion of it uses exactly that value | 2 |
| TIER001 (warning) | A small-tier change touches more than 3 rules: it could be split, and it may also stay as it is | 2 |
| REF001 / REF002 | Only when `layout.refRequired` or `layout.refPattern` is set: every goal has an external reference, and each matches the pattern | 2 |
| TASK001 / 002 / 003 | Every ADDED or MODIFIED criterion and every D is in a task; a task serves nothing undefined | 3 |
| TEST001 | Every criterion has a test **in the run** whose name carries its AC number. A mention in a comment, or a skipped test, does not count | 3 |
| TEST002 | No new test names a criterion that is undefined, and no test one that this change removes | 3 |
| TEST009 (warning) | Tests from before the change name criteria that no spec defines, for example of another list. They count for nothing, and nothing is to do | 3 |
| TEST005 | A **new** test (not in the baseline) must name an AC. Existing tests are exempt | 3 |
| TEST006 (warning) / TEST007 | A new test that already passes: the reviewer looks at it first. **A MODIFIED criterion whose tests still pass is an error**. Raised only for criteria that no passed gate 3 has judged in their present wording; once gate 3 has passed for the change it is always TEST006, because the code may be there | 3 |
| TEST003 / TEST004 / TASK004 | Nothing fails (except `knownFailing`); every criterion passes; every task is ticked | 4 |
| CHG001 | No changed file outside "Affected areas", uncommitted or committed since the approval (tests, `docs/`, `.tracespec/`, build folders and files already dirty at the baseline are exempt; so are commits that came from the default branch). CHG002 (warning): there is no git, or the commits cannot be seen | 4 |
| LINK001 (warning) | An ADDED or MODIFIED rule or criterion has no code recorded on its tasks (use `--task-start` and `--task-done`) | 4 |
| OVERVIEW001-007 | The developer overview exists, has purpose, design and key components with real content and no placeholders, and every path in its component table exists (a warning above 60 lines) | 5 |
| STRENGTH002 (warning) | Nobody ran `--strength` for the code and tests as they are now | 5 |
| STRENGTH001 (warning) | A deliberate break in the code that no linked test noticed. For a change it becomes a row ST-n in the review log, and the archive waits until it is settled | `--strength` |
| DRIFT-SPEC / DRIFT-CODE / DRIFT-TEST / UNCOVERED | The living specs, the linked code symbols and tests, against the baseline | `--audit` |

`results.py <project> [AC-n ...]` is how the agents run the tests. With criteria it runs only their tests, where the runner can select them; when the last complete run with the same test command took less than 20 seconds, it runs everything, and that counts as a complete run. It names each test of the criteria, and of the others at most 10 that fail. A test in `knownFailing` is counted, not named: a run without criteria can end with "1 failed" and exit 1 without naming a test.

There are no matrix files. `check.py --matrix` prints the change's matrix, `--export FILE [--living]` writes Markdown on request.

## Test strength

`check.py --strength` breaks the lines that the change wrote or edited, and those next to a deleted one (with a target: all code of a rule, file or symbol; without git: all code of the change) one small thing at a time and runs the linked tests: `>` becomes `>=`, `10000` becomes `10001`, a `raise` or a call disappears, a `return` gives nothing. It works in a temporary copy, never in the working tree. Python is broken through its syntax tree. In JavaScript, TypeScript, Java, C#, Kotlin, Go, C and C++ only operators and values are changed (`>` to `>=`, `&&` to `||`, `100` to `101`, `true` to `false`, a `throw` disappears), never text in strings or comments; a break that does not build is not counted and the result says how many there were. It stops after 60 breaks or two minutes and says how many there were; `--limit N` sets the number. `NOT MEASURED` is never a pass: it says why. With `"strength": false` in the layout it never runs; use that when the tests touch real systems.

## State file: `.tracespec.json`

The tools keep it. You edit only `layout`, `checks` and `approveBuild`, together with the developer.

```json
{
  "process": "tracespec", "processVersion": "2.0",
  "activeChange": "add-discount",
  "layout": {
    "tests": ["tests/**"], "code": ["src/**"],
    "protected": [".tracespec.json", ".tracespec-check.json", ".tracespec-junit.xml", ".tracespec/**", "docs/features/**"],
    "overviewDir": "docs/features",
    "refPattern": "", "refRequired": false, "strength": true,
    "testCmd": ["python", "-m", "pytest", "-q", "--continue-on-collection-errors", "--junitxml=.tracespec-junit.xml"],
    "testEnv": {}, "junit": ".tracespec-junit.xml", "knownFailing": []
  },
  "checks": [ { "name": "lint", "cmd": "ruff check ." } ],
  "approveBuild": false,
  "changes": {
    "add-discount": { "title": "Add discount", "tier": "standard", "phase": "propose", "spec": { "status": "draft" }, "gates": [] }
  }
}
```

- **`layout`**: globs use `*` (inside a folder) and `**` (across folders); a plain folder name means everything below it. `tests` is hidden from the coder and the only place the test writer writes; `code` is hidden from the test writer; a path in both counts as a test; neither agent writes `protected`. `testCmd` runs the whole suite and writes JUnit XML to `junit` (a file or a glob). `knownFailing` holds the exact names of tests that failed before, as `--baseline` prints them; they are ignored everywhere, and never count as a passing test.
- **`checks`**: commands the tool runs in the project folder after the last task (`--checks`; exit 0 passes): a string goes through the shell, a list starts the program directly. **`approveBuild`**: `true` keeps a change open until somebody approved exactly the code that was built (`--approve build`).
- **`changes`**: `--new` adds an entry. `phase` is `propose`, `apply` (after the approval) or `archived`. `--approve change` fills `spec`: version, who and when, `fingerprint`, `tasks` (a hash of the task lines in tasks.md), `rows` (hashes of the delta rows) and `baseRows` (hashes of the living rows it modifies or removes). `startCommit` is the commit of the first approval, where the scope check starts; `archivedSince` lists changes archived since. `judged` holds each added or changed criterion that a passed gate 3 has judged, with the hash of its row; `passedBefore` the ones whose tests passed already then. `reviewed` holds what the last review saw: the hash of each code and test file of the change, and of each rule and criterion row; when code or a row differs, the next review is due. A change that 0.3.0 started has no `judged` and no `reviewed` until its next gate 3 or review, and nothing is asked for a second time. An archived change shrinks to a stub; its approval record stays in the archived `review_log.md` and in the ledger.
- The names of the tests that existed before a change are in `.tracespec/changes/<change>/baseline.json`, which is removed at archive.
- Which gates passed, and for which files, is in the local cache. When it is lost, `--go` runs the check again. The hash of an overview that the tool wrote is there too: without it, the page counts as edited and is never changed.

## Living specs, the trace store and the ledger

- **`.tracespec/specs/<capability>/spec.md`**: purpose, rules (FR, NFR), criteria (AC), non-goals (NG), withdrawn.
- **`trace.db`** (binary, one per capability, committed): the **baseline**, a graph with a hash for every row, symbol and file as at the last archive or reconfirm: external reference → goal or question → rule → criterion → test, and rule or criterion → task → code symbol. Read it with `--trace` or `--context`.
- **`history.jsonl`**: the ledger. Each line holds the hash of the line before it, of `spec.md` and of `trace.db`, so a hand edit breaks the chain. It is tamper-evident, not tamper-proof.
- **`.tracespec/cache/current.db`** (local, never committed): the **live layer**: current hashes and symbols, the last test results, task snapshots, passed gates. Every command refreshes it first; only files that changed are read again. A recorded test result is **stale** as soon as something it depended on changes.
- The build agents can read all of it, except the review log, and write none of it. `.tracespec/` is committed, so that the audit works in CI.

**Code links are symbols, not files:** a function, method or class with a hash of its own text, so an edit elsewhere in the file flags nothing. Python is exact (`ast`), other languages use `universal-ctags` when it is installed, and indentation regions otherwise. `--task-start` notes every symbol, `--task-done` records the ones that are new or changed. A moved or renamed symbol is recognised by its text. Not tracked: the call graph; a comment counts as part of its symbol.

## External references (optional)

`Ref: JIRA-482` in the proposal header covers every rule the change adds or modifies; a **Ref** column on a goal or question row covers the rules that cite it. A reference is any text, several separated by commas. `--trace JIRA-482` then lists everything built for the ticket. `layout.refPattern` and `layout.refRequired` make them checked.

## By hand

When Python is not available, check this yourself: every ID a document names exists; every rule has a criterion after the merge; every criterion has a test whose name carries its ID; every ADDED or MODIFIED criterion and every D is in a task; no task or test changes behaviour the documents do not describe; no ASM or OPEN is open.
