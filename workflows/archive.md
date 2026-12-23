# archive: close the change, update the living specs

**Command:** `/tracespec archive [change]`. **Writes:** the living specs, their trace baseline and ledger; moves the change folder. **Stops for:** nothing when clean.

Archive is the only way a living spec is written. `--go` runs it when everything is in place; `check.py <project> --archive` does it by hand.

## What it does
- It runs the tests and every check again, and refuses on any error, an open finding, a missing review, code, a rule or a criterion that changed after the last review, or a living spec somebody edited by hand.
- It merges the change into the living specs (added rows appended, changed rows replaced, removed rows moved to "Withdrawn"; IDs never reused), writes the new **baseline** (`trace.db`: the links from ticket to function, with a hash of each) and a **ledger** line (`history.jsonl`).
- It refreshes the baseline of other capabilities whose code this change touched, only if all their criteria pass.
- It moves the folder to `.tracespec/changes/archive/<date>-<change>/` and prints a `REPORT`.

## Then
Pass the report on to the developer, in their language and in a few lines: what changed per capability, the tests, the findings and what was put off or skipped, the overview as the one thing worth reading, and what is left for them (read the diff, commit, open the pull request). Add nothing the report does not say. No question.

## When it refuses
Fix what it says. A decision (a gap in the documents, a file outside the affected areas that should stay, an open finding) goes to the developer.

With `"approveBuild": true` in `.tracespec.json`, a change closes only after the developer approved the build: show what was built, ask one question, and record it with `--approve build --by "<name>" --words "<their exact words>" --go`. A later edit of the code needs a new approval.
