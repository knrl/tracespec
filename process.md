# TraceSpec

**Traceable spec-driven development**: an automated requirements traceability matrix (RTM) combined with acceptance-test-driven development (ATDD), run by agents. Specs first, tests before code, a different agent for each, and a tool that proves the chain from ticket to function and flags drift afterwards.

## The process

One request, one **change**, against **living specs**. The change is explored, proposed, applied, verified and archived. Archiving merges its deltas into the living specs, which are then locked and audited.

```
                  living specs  .tracespec/specs/<capability>/spec.md  (+ trace.db, history.jsonl)
                      ▲   │ read                                           ▲ merge, lock, ledger
                      │   ▼                                                │
explore ─► propose ─► you approve ─► apply ─► verify ─► archive ───────────┘
 (talk)    questions    once         skeleton   strength   close, move to
           proposal     (the one     tests ✗    review     .tracespec/changes/archive/
           deltas       stop)        code ✓
           design
           tasks
                                       audit ◄── runs at the start of propose and apply; CI can run it too
```

## How much stopping
Only the proposal is approved by the developer. Every other gate is a tool check: it passes and the work goes on, or it refuses with a finding. Archive closes automatically when clean. A small change (about 3 rules or fewer) is one document with exactly one stop. A refactor or a bug fix goes through the quick lane without any: the tool compares the edit with the last commit and accepts it only when no promise of the specs changed ([workflows/quick.md](workflows/quick.md)).

## Who knows the order
The tool. `check.py --go` reads the files, runs every step that needs no judgement, and stops at the first one that does, with a brief for the agent or the question for the developer. So the coordinator does not have to remember the process, spends no turns on bookkeeping, and a new session goes on where the last one stopped.

## Who writes the records
The tool, too. It logs each coding attempt before it starts (which criteria failed before, what the attempt tries, how it ended), each finding of the reviewer and each break that no test noticed with its outcome, each approval, amendment and skipped check. An outcome needs a reason; "fixed" needs a change in the code or the tests; putting something off, a fourth attempt and skipping a check need the developer's name and words. A log kept by hand is written differently every time, and forgotten when it matters.

## Two kinds of files
- **For the agents: `.tracespec/`.** Living specs, changes, locks, ledgers and matrices. They are what the agents and the tool work from. Nobody has to review them; the developer's review is the short summary in the chat at the approval.
- **For people: `docs/features/<change>.md`.** One short overview per change: purpose, design (how it fits, the shape, the data flow, the key decision) and key components. For a small change the tool puts it together from the approved proposal and keeps it up to date until somebody edits it; for a larger one the coordinator writes it from the code that was built. `check.py` refuses to close the change if it is missing, empty, a placeholder, or names a component path that does not exist. Rules, criteria, tests and code locations are one `--trace` away.

## Why this order
- **Clarify before the documents:** they must hold nothing that is a guess. Each gap is answered, taken from the repo or the living specs, or written down as an assumption the developer confirms.
- **Documents before tests:** they say what "right" is. They are what both build agents read. So the tool points out words that two readers can take in two ways, and limits without a criterion at exactly that value, before the approval.
- **Tests before code, by a different agent:** a test written by the one who writes the code checks that author's reading of the spec. Two agents, each blind to the other's work, can only agree through the documents. A test seen failing for the right reason shows it can fail.
- **Then test the tests:** a passing test proves something only if it can fail. For Python and languages with braces, `--strength` breaks the code on purpose and shows what no test noticed.
- **A review by a third:** the builders do not judge their own work, and the reviewer writes its findings down itself, so nobody in between can leave one out. It can read everything and change nothing. Code, a rule or a criterion that changes after the review goes to it again, or the last edits of a change would be the ones nobody looked at.
- **Deltas against living specs:** a change states only what differs, so a modified rule is visible as a modification, and a removed rule is withdrawn, never silently lost.
- **A trace store and an audit:** later edits to code, tests or specs outside a change become visible findings that name the rules and criteria to revisit, down to the symbol.

## Documents

Everything under `.tracespec/` is for the agents. Only the last row is for people.

| File | Written by | Holds |
|---|---|---|
| `.tracespec/specs/<capability>/spec.md` | archive | The living spec: rules, criteria, non-goals, withdrawn |
| `.tracespec/specs/<capability>/trace.db`, `history.jsonl` | archive, reconfirm | The baseline graph (binary: links and hashes down to code symbols) and the hash-chained ledger |
| `.tracespec/cache/current.db` | every `check.py` command | The live layer (local, not committed): current hashes and symbols, last results, task snapshots |
| `.tracespec/changes/<change>/proposal.md` | coordinator | Request, goal, questions with answers word for word, never-happen walk, assumptions |
| `.tracespec/changes/<change>/specs/<capability>/spec.md` | coordinator | The delta: ADDED, MODIFIED, REMOVED rows |
| `.tracespec/changes/<change>/design.md` | coordinator | Existing code facts, decisions (D), interfaces the tests call, affected areas, risks |
| `.tracespec/changes/<change>/tasks.md` | coordinator, `--task-done` | Checkbox tasks with what each serves and the files it changed |
| `.tracespec/changes/<change>/build_loop.md`, `review_log.md` | `check.py` | Coding attempts; approvals, amendments, findings with their outcome, skipped checks. The build agents cannot read the review log: it quotes tests and code |
| **`docs/features/<change>.md`** | `check.py` for a small change, else the coordinator | **The developer overview: the one file for people** |

## IDs
Q (question), G (goal), NG (non-goal), FR / NFR (rule), AC (acceptance criterion), D (design decision), R (risk), ASM (assumption), OPEN (open question), T (task), IR (finding of the independent review), ST (a break in the code that no test noticed). FR, NFR, AC and NG are **project-wide counters** (`check.py --next-id`); the others are per change. Numbers are never reused.

## The chain the tool follows
Q → FR/NFR → AC → test (the AC number is in the test's name) → pass. AC and FR → task → code symbols (a symbol with a hash of its text, not a file); a ticket, if the team uses one, sits above the goal. D → task. A break anywhere is an error from `check.py`, and the matrix shows it. After archive the same chain is hashed into the lock, and the audit compares it with the project.

## Roles
- **Developer:** answers, approves the proposal (and the build only when asked), reads the diff, commits.
- **Coordinator (the main agent):** runs the process, writes the documents, runs the checks, dispatches the agents.
- **tracespec-test-writer:** tests only; sees the documents, the living specs and the tests, not the code.
- **tracespec-coder:** code only; sees the documents, the living specs and the code, not the tests.
- **tracespec-reviewer:** a fresh agent in verify; sees everything, changes nothing, records its findings.
- **check.py:** decides coverage and scope, does the bookkeeping, the merge, the trace store and the audit, takes or names the next step, and answers `--trace`.
