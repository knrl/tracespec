# verify: test strength, review, overview

**Command:** `/tracespec verify [change]`. **Writes:** findings and their outcome (the tool), the developer overview (the tool for a small change, else you). **Stops for:** a finding that the documents do not answer.

When the last task is done, `--go` runs gate 4 (every criterion passes, nothing else fails, no file outside "Affected areas" changed), the project's own `checks`, and the strength check. Then it asks for what needs judgement. Never go on with a failing check.

## Test strength
The tool breaks the lines that the change wrote or edited on purpose, one small thing at a time in a copy, and runs the linked tests (Python and languages with braces). Each break that no test noticed is a row ST-n to settle:
- **A missing test:** a criterion says what should happen there. Ask `tracespec-test-writer` for it by the criterion and the input ("AC-3 at exactly 100"), never by the code or the break. The row settles itself when the tests notice it.
- **A gap in the documents:** no criterion says what should happen there. The developer decides ([update.md](update.md)).
- **It changes nothing anyone could see:** `--settle ST-n --as not-a-problem --note "<why>"`.

`NOT MEASURED` is not a pass: remove the reason, or ask the developer whether to go on without it (`--skip strength`).

## Review
Start `tracespec-reviewer` with the printed brief and nothing else: no summary, no reasons. It reads the documents, the code and the tests with fresh eyes and records its findings itself. If that agent is not available, give a new general-purpose agent the text of [../templates/agents/tracespec-reviewer.md](../templates/agents/tracespec-reviewer.md) with the brief. Then `--go` lists what is open. For each finding:
- **A defect:** a test that fails first, then a task for it in the task list, `--amend --note "..." --go`, and the coder builds it like the others. Then `--settle IR-n --as fixed --note "T-n"`; the tool refuses "fixed" when neither code nor tests changed.
- **Not a problem:** say why.
- **The documents do not say:** the developer decides. What they put off is `--as follow-up`, with their words.

**The next review.** When code, a rule or a criterion changed after the last review, `--go` asks for another one, once every finding is settled, and `--archive` refuses until then. Send the printed brief to the same reviewer: it names what changed and what was settled as fixed. An edit of only a test, a document or a configuration file does not ask for one. The developer can skip it (`--skip review`).

## Overview
`docs/features/<change>.md` is the one document of this process for people. For a change with at most 3 rules and 3 decisions the tool writes it from the approved proposal before the review, and keeps it up to date until somebody edits it. Read it, and edit it where it says too little. When the step asks for the page instead, write it while the reviewer works, **from the code that was built**, in plain words, about 30 lines in all:
- **Purpose:** who needs it and what changes for them. Two or three sentences, no IDs.
- **Design:** the important part. How it fits the existing code, the shape of the solution, how data flows (a small mermaid diagram when there are more than two steps), the key decision and the alternative that was rejected.
- **Key components:** component, path in backticks, responsibility in one line. The tool checks that every path exists.

Do not list rules, tests or tasks: `--trace` answers those.
