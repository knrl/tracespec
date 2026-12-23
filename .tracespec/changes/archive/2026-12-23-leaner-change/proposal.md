# Proposal: Close three holes, and a lighter change

Version: 0.1
Status: Approved
Change: leaner-change

## Request

> optimize for Light weight, Less ambiguity, More traceability, More control, Less friction. light weight but successfull. less token but good traceability and verifyability.

The analysis that followed found three holes in 0.3.0, each one reproduced, and five savings that weaken no guarantee. The developer asked for a
proposal with both.

## Goal

| ID | Goal | Source |
|---|---|---|
| G-1 | A change costs fewer tokens and fewer turns, and every promise about tests, code and review also holds in the three places where 0.3.0 broke it | Q-1 |

## Capabilities touched

| Capability | New or existing | Why |
|---|---|---|
| isolation | new | What the agents can see and change |
| change-flow | new | What `--go` asks for, in which order, and with which brief |
| test-runs | new | How `results.py` runs the tests and what it shows |

## Questions

| ID | Question | Answer (word for word) | Kind |
|---|---|---|---|
| Q-1 | Do you want me to write that proposal, with the three fixes and the five savings, for your approval? | go ahead | asked |
| Q-2 | Can the coder get at a test file today? | answered by the repo: with tests next to the code, tools/guard.py refuses `cat shop/test_inner.py` and allows `cp -r shop /tmp/out` and `tar cf - shop`; the copy can be read | repo |
| Q-3 | Is code that is written after the review reviewed? | answered by the repo: tools/steps.py only asks whether an IR row exists. A function added while IR-1 was fixed reached the archive unseen | repo |
| Q-4 | Is a criterion that a second approval adds checked before its code is written? | answered by the repo: gate 3 runs once per change. A new test for AC-4 that passed at once was not reported, and `--go` counted a failed coding attempt although no coder had run | repo |
| Q-5 | Where does the cost of a change go? | answered by two local trials (bench/results, not committed): of the price, 35 to 41% is reading the context again on every turn, 35 to 39% writing it, 24 to 26% output; of the tokens, over 90% is reading. A saved turn saves the most | repo |

What must never happen (their words): "less token but good traceability and verifyability", so no saving may cost a link, a check or a review.

### The never-happen walk

| Way it could still happen | Closed by | Open as |
|---|---|---|
| The reviewer gets the same tool list as the builders and changes something | AC-18 | |
| A brief names a file that the agent must not see | AC-42, AC-43 | |
| One run instead of two hides another failing test | AC-54 | |
| The page that the tool writes replaces the words of a developer | AC-38, AC-39 | |
| An approval is sent together with an edit that nobody saw | AC-32, only as an instruction: the tool cannot see it | ASM-6 |
| The review after a fix is left out by calling `--archive` directly | AC-27 | |
| A criterion gets another text after the review, and nobody compares the code with it | AC-55 | |

### Corrections

| ID | Corrects | New answer (word for word) |
|---|---|---|

## Assumptions

| ID | Item | Status | Source |
|---|---|---|---|
| ASM-1 | The limits: the tool writes the overview up to 3 rules and 3 decisions, a brief names at most 12 files, `--new` shows at most 40 lines of living rules, a test suite is short below 20 seconds, and at most 10 other failing tests are named | confirmed | Q-5 |
| ASM-2 | For a small change the overview comes from the approved proposal. It is plainer than one written by hand, and it can be edited | confirmed | Q-1 |
| ASM-3 | Code, a rule or a criterion that changes after a review is reviewed again, by the same reviewer and only what changed, until a review is not followed by such a change. Code means the files of `layout.code`: a later edit of only a test, a document or a configuration file does not ask for another review | confirmed | Q-3 |
| ASM-4 | A change that was started with 0.3.0 goes on as it would have: no gate and no review is asked for a second time because of the update | confirmed | Q-1 |
| ASM-5 | The guard stays a guard against mistakes: it reads the usual copy and archive commands, not what a program does by itself (`python -c "shutil.copytree(...)"`) | confirmed | Q-2 |
| ASM-6 | The tool approves the documents as they are at that moment, as in 0.3.0. That they are the ones that were shown is a rule for the coordinator | confirmed | Q-1 |
