---
name: tracespec
description: TraceSpec (traceable spec-driven development) is an automated requirements traceability matrix combined with acceptance-test-driven builds, run by agents. It takes one change to an existing project from request to finished code with as few stops as possible - clarify, propose (approved once), tests written from the specs by one agent, code by another, review, archive into living specs that are audited for drift. Bug fixes and refactors have a quick lane. Works with any language or framework. Use for "/tracespec <request>", "/tracespec quick|explore|propose|apply|update|verify|archive|audit|trace|list|view", or when someone wants to start, continue or change work built with this process.
argument-hint: [quick|explore|propose|apply|update|verify|archive|audit|trace|list|show|view] <request or change name>
---

# TraceSpec: traceable spec-driven development

Arguments: `$ARGUMENTS`. The first word may be a verb (below). A bare request means **propose**, or **quick** when it is a refactor or a bug fix. No argument means: go on with the active change.

You take a request for an **existing project** through a change. **Living specs** (`.tracespec/specs/<capability>/spec.md`) say how each capability behaves now. A **change** (`.tracespec/changes/<change>/`) says what differs, as a delta. The developer approves the delta once. Then one agent writes the tests from it, another writes the code, neither sees the other's work, and a tool, not you, decides whether every rule is covered by a passing test. At the end the delta is merged into the living specs.

## Start here, and come back after every step

```
python <skill folder>/tools/check.py <project root> --next
```

It reads the files and prints where the change stands and the **one next step**, with the commands and the part of a workflow that explains it. Do that step, then run `--next` again. Do not work out the order yourself and do not rely on what you remember: after a break or in a new session the answer is still right. `check.py` below always means this command; it needs only Python. `check.py --help` lists everything it can do.

- **Read only the workflow part that `--next` names.** [reference.md](reference.md) explains finding codes, the state file and the trace store; open it when you need one of them. [process.md](process.md) explains why the process is as it is; you do not need it to work.
- **Go on by yourself** from step to step. Stop only for the developer's answers, the one approval, and a finding marked `[developer]`.
- **The files win** over your memory and over the state file.
- `DRIFT` in the output means that code, tests or a spec changed outside a change. Tell the developer; never hide it ([workflows/audit.md](workflows/audit.md)).
- When you start, say in one line where it stands: "add-discount · 3 questions left".

## The verbs

| Verb | Workflow | What it does | The developer |
|---|---|---|---|
| `quick <request>` | [quick.md](workflows/quick.md) | A refactor, or a bug fix with a test that fails first. No documents | nothing |
| `explore <topic>` | [explore.md](workflows/explore.md) | Think it through; writes nothing | talks |
| `propose <request>` | [propose.md](workflows/propose.md) | Clarify, write the documents, check them | answers, then **approves once** |
| `apply` | [apply.md](workflows/apply.md) | Skeleton, tests (they fail first), code task by task | nothing, unless a spec gap needs a decision |
| `update` | [update.md](workflows/update.md) | Revise the documents: an amendment, or a new version to approve | confirms |
| `verify` | [verify.md](workflows/verify.md) | Test strength, independent review, the developer overview | nothing |
| `archive` | [archive.md](workflows/archive.md) | Merge the delta into the living specs and lock them | nothing when clean |
| `audit` | [audit.md](workflows/audit.md) | Find drift and resolve it on purpose | decides how |
| `trace <anything>` | [trace.md](workflows/trace.md) | How a rule, criterion, test, task, file, line or ticket relates to the rest | reads |

`list`, `show <change>` and `view` are `check.py --list`, `--show <change> [--diff]` and `--view`: run them and show the output.

The first change in a project starts with [workflows/discover.md](workflows/discover.md).

**Quick or propose?** Quick is for an edit that changes nothing the specs promise: a refactor, or a bug fix that brings the code back to what a criterion already says. The tool checks it. New behaviour, or a case the specs do not mention, is a proposal. When you are unsure, propose.

**Tiers.** You suggest the tier, the developer can change it. **small**: about 3 rules or fewer, about 3 files, one capability, no data migration; one document, `proposal.md`. **standard**: anything larger; `proposal.md`, a delta per capability, `design.md`, `tasks.md`. The agents and the checks are the same.

## Talking with the developer

- Talk like a colleague, briefly, in the language they write in; the documents too. Short sentences, one word for one thing. Never make them read process machinery.
- **Ask 2 or 3 questions per turn**, each with a concrete example from their own request or code. Use AskUserQuestion when there are likely answers: 2 to 4 options, your proposal first, marked "(Recommended)" when you have a reason. What only they can say in their own words is plain text without options.
- **Record each answer word for word**, as soon as it is given (a chosen option too, marked "chosen from options"). A correction is a new row; the old answer stays.
- They never have to open a file under `.tracespec/`. Your summary in the chat is their review, and `docs/features/<change>.md` is the one document written for them.

## The approval

There is one. Show one screen, in their terms: the goal; per capability what is added, changed and removed; each rule with its criterion in one line; every assumption they accept; the affected files. Ask one question: "Approve the proposal v{x}?" A plain yes is an approval. A yes with a request in it is not: apply the request and ask again. Record it with `check.py --approve change --by "<name>" --words "<their exact words>"`; the tool refuses while there are errors. **Never record an approval nobody gave**, never by hand, never for somebody who was role-played or quoted.

After the approval, an edit that changes no rule or criterion is an amendment (`--amend --note "..."`). A changed rule or criterion is a new version and a new approval ([update.md](workflows/update.md)).

## Rules you never break

1. **Never answer for the developer.** What you do not know is a question (Q), a usual choice from the repo (ASM) or an open item (OPEN), and they confirm it.
2. **Everything has a source.** Every FR, NFR, D and G names the Q, ASM, OPEN or G it came from. No source: do not write it.
3. **IDs are project-wide, never reused, never renumbered.** The next one comes from `check.py --next-id FR|NFR|AC|NG`.
4. **No test and no feature code before the approval.** Reading and the baseline run are fine.
5. **The documents are the truth.** If they cannot be built or tested as written, stop and change them. Do not improvise.
6. **Only archive writes the living specs.** Never edit anything under `.tracespec/specs/`, a ledger or the trace store.
7. **The one who builds does not judge.** Tests come from `tracespec-test-writer`, code from `tracespec-coder`. Never pass test code to the coder or code to the test writer. A fresh reviewer checks the result. (Quick is the exception, and says so.)
8. **The tool decides coverage, never you.** Do not write or say "covered" from your own reading.
9. **Fit the project.** Its structure, style and conventions; no unrelated refactor; no new dependency or public name the documents do not name.
10. **Report truthfully:** failing tests, failing checks, skipped steps, open assumptions.
11. **Skipping a check:** say what it protects. If the developer insists, write one line in the review log (date, what, why).
12. **Do not commit, push or open pull requests** unless the developer asks.

## When something is missing

- The agents `tracespec-test-writer` and `tracespec-coder` are not available: the developer runs `python install.py` from the TraceSpec repository and starts a new session (agents are read at the start). `check.py --doctor` finds what else is missing.
- Python is not available: follow "By hand" in [reference.md](reference.md), and say so once.
