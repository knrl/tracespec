# Close three holes, and a lighter change

> Developer overview: read this to understand the feature without opening the agent files in `.tracespec/`.

## Purpose

A change with TraceSpec should cost fewer turns and tokens, without losing a check. Release 0.3.0 also broke three of its own promises: a build agent
could copy a folder and read the hidden files in the copy, code written after the review was never reviewed, and a criterion added by a second approval
was never checked before its code was written. This change closes the three and takes out work that repeated itself.

## Design

**Nothing is remembered by an agent.** `steps.py` still decides the next step from the files alone. Two new records in the entry of the change in
`.tracespec.json` make the closed holes visible to it: `judged` holds the criteria whose tests were checked, with a hash of their text, and `reviewed`
holds what the last review saw, files as well as rules. What differs from these records is judged or reviewed again.

```mermaid
flowchart LR
  A[approval] --> T[tests] --> J{criterion not judged<br/>in this wording?}
  J -- yes --> G[gate 3] --> C[code]
  J -- no --> C --> R[review] --> S{code or rule changed<br/>since the review?}
  S -- yes --> R
  S -- no --> X[archive]
```

The records are in the state file and not in the local cache, because a second computer has to decide the same. A change that 0.3.0 started has no
records and goes on as before.

**The guard** looks at what a copy, move or archive command would take along and searches those folders with the function that already protects
searches. It still reads commands, not programs: a script that copies files by itself is not seen.

**Less to read and write.** `--new` prints the filled-in template and the rules of the files that will change. Briefs name the files to open, so that an
agent opens them in one turn. The reviewer gets a git command that its own guard accepts whatever the files are called: unusual characters become
wildcards, so the guard did not have to be loosened. The tool writes the overview of a small change and follows the documents until somebody edits the
page; without proof that a page is its own, it leaves it alone. A test suite that takes less than 20 seconds runs once and completely.

Rejected: letting the developer replace the reviewer, and merging the agents. Both save more and give up a guarantee.

## Key components

| Component | Path | Responsibility |
|---|---|---|
| Steps | `tools/steps.py` | What comes next, what is not judged or reviewed yet, and the briefs |
| Commands | `tools/check.py` | Writes the two records, prints the start of a change, refuses to archive what was not reviewed |
| Guard | `tools/guard.py` | Refuses commands that take hidden files along |
| Overview | `tools/overview.py` | Writes the page of a small change and knows whether it was edited |
| Test runs | `tools/results.py` | One complete run for a short suite, and short output |
| Git questions | `tools/ledger.py` | Files and commits of a change |
