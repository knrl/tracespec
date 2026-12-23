# Capability: test-runs

Purpose: How the agents run the tests of a project, how often the whole suite runs, and what they get to see of it.

> Living spec: how this capability behaves now. Written only by `check.py --archive`; never edit it by hand.
> A change proposes edits as a delta; the audit flags any other edit.

## Behavior rules

| ID | Rule | Source |
|---|---|---|
| FR-19 | Called with criteria, `results.py` runs the complete suite when the last complete run with the same test command took less than 20 seconds, and that run counts as a complete one. Otherwise it runs a part, as before | Q-5, ASM-1 (leaner-change) |
| FR-20 | `results.py` prints each test of the criteria it was called with, and of all other tests only those that fail: at most 10 by name, then their number. A test in `layout.knownFailing` is counted and not named. After a run of a part, the last line says that a run without criteria is still needed | Q-5, ASM-1 (leaner-change) |

## Acceptance criteria

| ID | Covers | Given / When / Then | Source |
|---|---|---|---|
| AC-49 | FR-19 | Given runner P and a last complete run that took 19.9 seconds, when `results.py` runs with AC-1, then the runner is started once and without `-k`, and `results.last_run` returns that run | ASM-1 (leaner-change) |
| AC-50 | FR-19, FR-20 | Given runner P and a last complete run that took exactly 20 seconds, when `results.py` runs with AC-1, then the runner is started once with `-k AC1`, and the last line of the output contains `without` and `last step`; after a complete run the output has no such line | ASM-1 (leaner-change) |
| AC-51 | FR-19 | Given runner P and a last complete run of 1 second, when the test command in `.tracespec.json` has changed since, or the note has no key `took`, or there is no note, then `results.py` with AC-1 starts the runner with `-k AC1` | Q-5 (leaner-change) |
| AC-52 | FR-20 | Given two tests that pass and `test_AC2_bad` that fails, when `results.py` runs without criteria, then it prints the FAIL line of `test_AC2_bad`, no line that starts with PASS, and `2 passed, 1 failed, 0 error, 0 skipped`, and exits 1 | Q-5 (leaner-change) |
| AC-53 | FR-20 | Given a failing test `test_old` that stands in `layout.knownFailing`, when `results.py` runs without criteria, then the output does not contain `test_old`, and the totals count 1 failed | Q-5 (leaner-change) |
| AC-54 | FR-20 | Given a short suite where the test of AC-1 passes and 10 other tests fail, when `results.py` runs with AC-1, then it prints `PASS  [AC-1]` and all 10 names, and exits 0; given 11 other failing tests, then it prints 10 names and `and 1 more` | ASM-1 (leaner-change) |

## Non-goals

| ID | Not part of this capability | Source |
|---|---|---|

## Withdrawn

Kept so an ID is never reused.

| ID | Was | Reason | By change |
|---|---|---|---|
