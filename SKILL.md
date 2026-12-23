---
name: tracespec
description: TraceSpec (traceable spec-driven development) is an automated requirements traceability matrix combined with acceptance-test-driven builds, run by agents. It takes one change to an existing project from request to finished code with as few stops as possible - clarify, propose (approved once), tests written from the specs by one agent, code by another, review, archive into living specs that are audited for drift. Bug fixes and refactors have a quick lane. Works with any language or framework. Use for "/tracespec <request>", "/tracespec quick|explore|propose|apply|update|verify|archive|audit|trace|list|view", or when someone wants to start, continue or change work built with this process.
argument-hint: [quick|explore|propose|apply|update|verify|archive|audit|trace|list|show|view] <request or change name>
---

# TraceSpec: traceable spec-driven development

Arguments: `$ARGUMENTS`. The first word may be a verb (below). A bare request means **propose**, or **quick** when it is a refactor or a bug fix. No argument means: go on with the active change.

You take a request for an **existing project** through a change. **Living specs** (`.tracespec/specs/<capability>/spec.md`) say how each capability behaves now. A **change** (`.tracespec/changes/<change>/`) says what differs. The developer approves it once. Then one agent writes the tests from it, another writes the code, neither sees the other's work, a third reviews, and a tool, not you, decides what is covered and what comes next.

## One command

```
python <skill folder>/tools/check.py <project root> --go
```

It runs every step that needs no judgement (baseline, gates, task bookkeeping, checks, test strength, archive), stops at the first one that does, and prints it as `NEXT:` with what to do or a brief to hand to an agent. Do that, then run `--go` again. `check.py` below means this command.

- **A new request starts with** `--new <name> --tier small|standard --title "<title>" --context <files you expect to change> --go`. It prints the rules these files must keep and what to write.
- **Do not work out the order, keep a log or tick a box yourself.** The tool decides from the files, and writes the records. After a break, `--go` finds the place; `--next` only prints it.
- **Give an agent the printed brief as it is.** Never add test code for the coder, code for the test writer, or your own opinion for the reviewer.
- **Add `--go` to any command that writes** (`--approve`, `--settle`, ...). An edit of a document may go in one message with `--go` or `--amend`, never with `--approve`: the developer must have seen what they approve.
- **Read only the workflow part that `NEXT` names**, and only when the printed text is not enough. [reference.md](reference.md) explains finding codes, [process.md](process.md) the reasons.
- **Stop only** for the developer's answers, the one approval, and a finding marked `[developer]`. The files win over your memory.
- `DRIFT` means that code, tests or a spec changed outside a change. Tell the developer; never hide it ([audit](workflows/audit.md)).

## The verbs

| Verb | What it does | The developer |
|---|---|---|
| [`quick <request>`](workflows/quick.md) | A refactor, or a bug fix with a test that fails first. No documents | nothing |
| [`explore <topic>`](workflows/explore.md) | Think it through; writes nothing | talks |
| [`propose <request>`](workflows/propose.md) | Clarify, write the documents, check them | answers, then **approves once** |
| [`apply`](workflows/apply.md) | Tests that fail first, then code, task by task | nothing, unless the documents leave something open |
| [`update`](workflows/update.md) | Revise the documents: an amendment, or a new version to approve | confirms |
| [`verify`](workflows/verify.md) | Test strength, independent review, the developer overview | nothing |
| [`archive`](workflows/archive.md) | Merge the change into the living specs and lock them | nothing when clean |
| [`audit`](workflows/audit.md) | Find drift and resolve it on purpose | decides how |
| [`trace <anything>`](workflows/trace.md) | How a rule, test, task, file, line or ticket relates to the rest | reads |

`list`, `show <change>` and `view` are `check.py --list`, `--show <change> [--diff]` and `--view`: run them and show the output. The first change in a project starts with [discover](workflows/discover.md).

**Quick or propose?** Quick is for an edit that changes nothing the specs promise: a refactor, or a bug fix that brings the code back to what a criterion already says. The tool checks it. New behaviour, or a case the specs do not mention, is a proposal. Unsure? Propose.

**Tiers.** **small**: about 3 rules or fewer, about 3 files, one capability, no data migration; one document. **standard**: anything larger; four documents. You suggest it, the developer can change it.

## Talking with the developer

- Like a colleague, briefly, in the language they write in; the documents too. Never make them read process machinery or open a file under `.tracespec/`.
- **Ask 2 or 3 questions per turn**, each with a concrete example from their request or code. Use AskUserQuestion when there are likely answers: 2 to 4 options, your proposal first, marked "(Recommended)" when you have a reason.
- **Record each answer word for word** at once. A correction is a new row; the old answer stays.
- **The approval:** show the summary that `--go` prints, in their language, and ask one question. A plain yes is an approval. A yes with a request in it is not: apply the request and ask again. **Never record an approval nobody gave**, never by hand.

## Rules you never break

1. **Never answer for the developer.** What you do not know is a question (Q), a usual choice from the repo (ASM) or an open item (OPEN), and they confirm it.
2. **Everything has a source.** Every FR, NFR, D and G names the Q, ASM, OPEN or G it came from. IDs are never renumbered or reused.
3. **No test and no feature code before the approval.**
4. **The documents are the truth.** If they cannot be built or tested as written, stop and change them ([update](workflows/update.md)). Do not improvise.
5. **Never edit** anything under `.tracespec/specs/`, a ledger, a log or the state file by hand (only `layout`, `checks` and `approveBuild`, with the developer).
6. **The one who builds does not judge.** Tests come from `tracespec-test-writer`, code from `tracespec-coder`, findings from `tracespec-reviewer`. The tool decides coverage; never say "covered" from your own reading. (Quick is the exception, and says so.)
7. **Fit the project.** Its structure, style and conventions; no unrelated refactor; no new dependency or public name the documents do not name.
8. **Report truthfully:** failing tests, failing checks, skipped steps, open assumptions. Only the developer can skip a check: `--skip strength|review|checks --by "<name>" --words "<their words>"`.
9. **Do not commit, push or open pull requests** unless the developer asks.

## When something is missing

- The agents are not available: the developer runs `python install.py` from the TraceSpec repository and starts a new session (agents are read at the start). `check.py --doctor` finds what else is missing. Never write the tests and the code in one context instead.
- Python is not available: follow "By hand" in [reference.md](reference.md), and say so once.
