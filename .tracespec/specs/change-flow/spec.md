# Capability: change-flow

Purpose: What the tool asks for on the way from a request to the archive, in which order, and what it hands to each agent.

> Living spec: how this capability behaves now. Written only by `check.py --archive`; never edit it by hand.
> A change proposes edits as a delta; the audit flags any other edit.

## Behavior rules

| ID | Rule | Source |
|---|---|---|
| FR-6 | `--go` runs gate 3 as long as there is an added or changed criterion that a passed gate 3 has not judged in its present wording, also after a second approval and while a task is open. TEST006 and TEST007 are raised only for these criteria. Once gate 3 has passed for the change, a test that passes already is always TEST006 and never TEST007, because the code may be there | Q-4, ASM-4 (leaner-change) |
| FR-7 | An open coding attempt is judged only after code has changed since it began; a change of tests alone is not an attempt. Until then `--go` prints the same brief again | Q-4 (leaner-change) |
| FR-8 | When code of the change, or the text of one of its rules or criteria, differs from what the last review saw, `--go` asks for a review of what changed since, and `--archive` refuses to close. A review that the developer skipped is not asked for | Q-3, ASM-3, ASM-4 (leaner-change) |
| FR-9 | For the small tier, the step after `--new` prints the whole template with the name, the title and the next free numbers filled in, and says what to ask, what to assume, and that each limit gets a criterion. For the standard tier it names the four templates | Q-5 (leaner-change) |
| FR-10 | `--new` with `--context` prints the lines that `--context` prints for the named files: the linked living rules and criteria, and a line for each file that no rule is linked to. At most 40 of these lines together, then how many are left out | Q-5, ASM-1 (leaner-change) |
| FR-11 | `--new` in a folder without `.tracespec.json` writes nothing, and says how to set the project up and that the developer confirms the layout | Q-1 (leaner-change) |
| FR-12 | `SKILL.md` has at most 7,400 bytes. It says that a new request starts with `--new`, that an edit of a document may go in one message with `--go` or `--amend`, and that it never goes together with `--approve` | Q-5 (leaner-change) |
| FR-13 | A small-tier change with more than 3 rules gets a warning that says it could be split and may also stay as it is | Q-1 (leaner-change) |
| FR-14 | When a change adds or changes at most 3 rules and has at most 3 decisions, `--go` writes its overview before the review: the purpose from the goals, the design from the decisions with their reasons, the components from the changed files that exist. The page says where it comes from and that it may be edited | Q-5, ASM-1, ASM-2 (leaner-change) |
| FR-15 | A page that the tool wrote follows the documents and the files as long as nobody has edited it. An edited page is never changed, and a page counts as edited when the tool cannot tell | ASM-2 (leaner-change) |
| FR-16 | When the change is larger, or the page would not pass the overview check, `--go` creates no file, and the step that starts the review names the path, the three headings and the columns of the table. `--overview` by hand creates the skeleton when there is no page | Q-5 (leaner-change) |
| FR-17 | The brief of an agent names the documents and the files to open in one line that starts with `Read, all in one message:`. The documents are those of today as far as they exist, as paths from the project folder: proposal.md, design.md, tasks.md and specs/`<capability>`/spec.md of the change, and the living spec of each touched capability. The files are, for the coder's first task, the code files of 'Affected areas' that exist (a path with a wildcard is not named); for the test writer, the test files with tests of the changed and removed criteria or, when there is none, those of the same capability; for the reviewer, the changed code and the tests of the criteria. At most 12 files, then how many more. It never names a file that the agent must not see | Q-5, ASM-1 (leaner-change) |
| FR-18 | In a git repository the reviewer's brief has one command that shows the change of the tracked files since the commit the change started from, and the list of new files that this command does not show. The reviewer's own guard allows the command, whatever the files are called | Q-5 (leaner-change) |

## Acceptance criteria

| ID | Covers | Given / When / Then | Source |
|---|---|---|---|
| AC-19 | FR-6, FR-7 | Given change S with gate 3 passed, attempt 1 of T-1 open and no code written, when version 1.1 adds AC-4 to T-1, a test for AC-4 that passes already is written, and `--go` runs, then its output has the line `> --gate 3`, TEST006 names AC-4 and no other criterion, and the log has exactly one attempt for T-1, and it is open | Q-4 (leaner-change) |
| AC-20 | FR-6 | Given the change of AC-19, when its code is built and `--go` reaches the review, then the brief says to look first at AC-4 | Q-4 (leaner-change) |
| AC-21 | FR-6 | Given change S with T-1 done, when version 1.1 adds AC-4 to a new task T-2, a test for AC-4 that fails is written, and `--go` runs, then gate 3 runs without TEST006 or TEST007 for AC-1 and AC-3, whose tests pass by now, and the next step is T-2 | Q-4 (leaner-change) |
| AC-22 | FR-6 | Given change S with T-1 done, when version 1.1 gives AC-1 the text `total([1,2]) is 3, without any discount` and no test is changed, then `--go` runs gate 3, reports TEST006 for AC-1 and no TEST007, and does not stop there | Q-4 (leaner-change) |
| AC-23 | FR-6, FR-8 | Given change S at the review, IR-1 recorded and settled as not a problem, and the keys `judged` and `reviewed` taken out of its entry in `.tracespec.json`, when `shop/cart.py` gets a comment and `--go` runs, then it neither runs gate 3 nor asks for a review | ASM-4 (leaner-change) |
| AC-24 | FR-7 | Given change S with attempt 1 of T-1 open, when only a comment in `tests/test_cart.py` changes and `--go` runs, then it prints `attempt 1 of 3` and the log has one open attempt; when `shop/cart.py` changes and `--go` runs, then it runs `--task-done` | Q-4 (leaner-change) |
| AC-25 | FR-8 | Given change S with a finding IR-1, when `shop/cart.py` gets a new function, IR-1 is settled as fixed and `--go` runs, then nothing is archived, and the next step sends the reviewer a brief with the lines `Changed since your review: shop/cart.py` and `Settled as fixed: IR-1` | Q-3 (leaner-change) |
| AC-26 | FR-8 | Given the change of AC-25, when the reviewer records `none` and `--go` runs, then the change is archived; when instead it records a finding, the code changes again and the finding is settled as fixed, then a review is asked for again | ASM-3 (leaner-change) |
| AC-27 | FR-8 | Given the change of AC-25, when `--archive` is called, then it exits 1 and its output has `NOT ARCHIVED` and `shop/cart.py`; when the developer skips the review with `--skip review` first, then it is archived | Q-3 (leaner-change) |
| AC-28 | FR-8 | Given change S with IR-1 settled as not a problem, when no file changes, or only a comment in `tests/test_cart.py`, then `--go` archives without another review | ASM-3 (leaner-change) |
| AC-29 | FR-9 | Given living specs up to FR-2 and AC-2, when `--new add-x --tier small --title "Add x" --go` runs, then the output has `# Proposal: Add x`, `Change: add-x`, `FR-3`, `AC-3` and the headings Request, Questions, Existing code facts, Interfaces the tests call, Affected areas and Tasks, and in it no placeholder in double angle brackets contains `change` or stands right after `FR-` or `AC-` | Q-5 (leaner-change) |
| AC-30 | FR-9 | Given the same command, when its output is read, then it contains `must never happen`, `real example`, `assumption` and `exactly at each limit`; with `--tier standard` it names proposal.md, delta_spec.md, design.md and tasks.md and has no line that starts with `# Proposal` | Q-5 (leaner-change) |
| AC-31 | FR-10 | Given FR-1 linked to `shop/cart.py`, when `--new add-x --tier small --context shop/cart.py docs/new.md --go` runs, then it exits 0 and prints `FR-1 [checkout] Total is the sum of items`, `AC-1 total([1,2]) is 3` and `docs/new.md: no rule is linked to it` | Q-5 (leaner-change) |
| AC-32 | FR-12 | Given `SKILL.md`, when it is read, then it has at most 7,400 bytes, contains `--new <name>` and `--context`, and has a line with `--amend`, `never` and `--approve` | Q-5 (leaner-change) |
| AC-33 | FR-10 | Given files for which `--context` prints exactly 40 lines, when they are given to `--new --context`, then all 40 are printed and nothing is left out; given 41 lines, then the first 40 are printed, followed by `and 1 more` | ASM-1 (leaner-change) |
| AC-34 | FR-11 | Given an empty folder, when `--new add-x --tier small --go` runs in it, then it exits 2, the folder is still empty, and the output contains `--init` and `confirm the layout with the developer` | Q-1 (leaner-change) |
| AC-35 | FR-13 | Given a small-tier change with 4 rules, when gate 2 runs, then TIER001 is a warning, its text contains `split` and not `state file`; given 3 rules, then there is no TIER001 | Q-1 (leaner-change) |
| AC-36 | FR-14 | Given change S with the goal `Shoppers who buy a lot at once pay less for it` and D-1 `One pure function` with the reason `the cart has no other place for prices`, when `--go` reaches the review, then `docs/features/add-discount.md` contains the goal, the decision, its reason and `shop/cart.py`, contains `approved proposal`, contains no FR, AC, D, G or Q number, gate 5 reports no OVERVIEW finding, and the step asks nobody to write the page | ASM-2 (leaner-change) |
| AC-37 | FR-14, FR-16 | Given the change of AC-36 with exactly 3 added or changed rules and 3 decisions, when `--go` reaches the review, then the page exists; given 4 rules, or 4 decisions, or the goal `The goal`, then no page exists, and the step contains `docs/features/add-discount.md`, `## Purpose`, `## Design`, `## Key components` and `Component \| Path \| Responsibility` | ASM-1 (leaner-change) |
| AC-38 | FR-15 | Given the change of AC-36 at the review, when the text of D-1 becomes `One small function`, the edit is recorded with `--amend` and `--go` runs, then the page contains `One small function`; when a developer had added a line to the page before, then the page is byte for byte as they left it | ASM-2 (leaner-change) |
| AC-39 | FR-15 | Given the change of AC-36 at the review and the folder `.tracespec/cache` deleted, when D-1 is amended and `--go` runs, then the page is byte for byte as before | ASM-2 (leaner-change) |
| AC-40 | FR-14 | Given 'Affected areas' with `shop/cart.py`, `shop/old.py` that does not exist and `tests/test_cart.py`, when the page is written, then its table names `shop/cart.py` and neither of the others | ASM-2 (leaner-change) |
| AC-41 | FR-16 | Given a change with 4 decisions and no page, when `--overview` is called, then the skeleton with the three headings exists; when it is called again after an edit, then the page is unchanged | Q-1 (leaner-change) |
| AC-42 | FR-17 | Given change S with 'Affected areas' `shop/cart.py`, `shop/new.py` that does not exist and `tests/test_cart.py`, when the first brief of the coder is printed, then its line `Read, all in one message:` names `shop/cart.py` and the documents, and neither `shop/new.py` nor `tests/test_cart.py`; the brief of a second task names the documents and not `shop/cart.py` | Q-5 (leaner-change) |
| AC-43 | FR-17 | Given change S, when the brief of the test writer is printed, then its line `Read, all in one message:` names `tests/test_cart.py` and not `shop/cart.py` | Q-5 (leaner-change) |
| AC-44 | FR-17 | Given 12 existing code files in 'Affected areas', when the first brief of the coder is printed, then all 12 are named and the line has no `more`; given 13, then 12 are named, followed by `and 1 more` | ASM-1 (leaner-change) |
| AC-45 | FR-17, FR-18 | Given change S in a git repository, with `shop/cart.py` changed and a new file `shop/fees.py` that git does not know, when the brief of the reviewer is printed, then the command after `What changed: ` exits 0 and prints the new line of `shop/cart.py`, the line `New files, not in it:` names `shop/fees.py`, and `Read, all in one message:` names `shop/cart.py` and `tests/test_cart.py` | Q-5 (leaner-change) |
| AC-46 | FR-18 | Given change S in a git repository with the changed code files `shop/commit.py`, `commit.py` and `shop/my commit.py`, when the command after `What changed: ` is given to the guard of the reviewer, then it is allowed, and when it runs, its output has the changed line of each of the three files | Q-5 (leaner-change) |
| AC-47 | FR-18 | Given 13 changed code files in a git repository, when the command after `What changed: ` runs, then it shows all 13 and no file under `.tracespec/`, and the guard of the reviewer allows it | ASM-1 (leaner-change) |
| AC-48 | FR-18 | Given change S without git, or in a repository that had no commit when the change was approved, when the brief of the reviewer is printed, then it has no line `What changed:` | Q-5 (leaner-change) |
| AC-55 | FR-8 | Given change S at the review with `none` recorded, when version 1.1 gives AC-1 the text of AC-22, no code and no test changes and `--go` runs, then nothing is archived, and the brief of the reviewer has the line `Changed since your review: AC-1` | Q-4 (leaner-change) |
| AC-56 | FR-6 | Given a change that only adds FR-3 and AC-3 `total([150]) is 120`, with gate 3 passed, code that gives 20% off above 100, and attempt 1 of T-1 ended because the test of the living criterion AC-2 (`total([200])` is 180), and no other, fails, when version 1.1 changes AC-2 to `total([200]) is 160`, T-1 serves it, its test is changed to 160 and `--go` runs, then gate 3 reports TEST006 for AC-2 and no TEST007, and T-1 is done | Q-4 (leaner-change) |

## Non-goals

| ID | Not part of this capability | Source |
|---|---|---|
| NG-1 | The effort level of the agents, which decides most of their output: it needs a paid comparison first | Q-5 (leaner-change) |
| NG-2 | Doing without the task that writes the interfaces as stubs | Q-1 (leaner-change) |

## Withdrawn

Kept so an ID is never reused.

| ID | Was | Reason | By change |
|---|---|---|---|
