# Review log

## Approvals

| Document | Version | Approver's words (exact) | Name | Date | Gate | Fingerprint |
|---|---|---|---|---|---|---|
| Proposal | 0.1 | Yes | knrl | 2026-12-23 | approve | 36f7d1d8a2235330 |
| Archive | 0.1 | archived: every criterion passes, no review finding open, no file outside the affected areas | automatic | 2026-12-23 | archive | 721024775e9f2a0a |

## Amendments

| Date | Proposal version | Note | Fingerprint before | Fingerprint after |
|---|---|---|---|---|
| 2026-12-23 | 0.1 | D-6 says which findings the line 'Settled as fixed' names; the test writer asked | 36f7d1d8a2235330 | 858103f8cd5eb439 |
| 2026-12-23 | 0.1 | D-1: renaming a folder is moving it (FR-4), so Rename-Item and ren count too; the coder asked | 858103f8cd5eb439 | 73a4d73ba5324a78 |
| 2026-12-23 | 0.1 | Review: braces in the guard (IR-4), who changes the test of a criterion with another result (IR-3), task T-5 | 73a4d73ba5324a78 | e594a896ab6852f0 |

## Independent review

| ID | Finding | Outcome | Why |
|---|---|---|---|
| IR-1 | tools/ledger.py:440 code_of_change: no test covers its branch for a real repository, because AC-25 to AC-28 all run in a project without one; with the names reduced to {*recorded}, so that a new unrecorded code file written after the review is missed, test_go, test_brief and test_next all still pass. | fixed | tests added |
| IR-2 | tools/steps.py:74 and 237 (ASM-4, D-3, D-4): AC-23 only covers a 0.3.0 change whose tasks are all done, so with the gate3 note dropped from unjudged, or the tree-hash fallback for an attempt without a code note dropped from _task, test_go and test_next still pass; it would show on a 0.3.0 change that is updated while its first task with criteria is open. | fixed | tests added |
| IR-3 | tools/steps.py:203-217 (FR-6): when a second approval gives an ADDED criterion that already has a test another result, nobody is asked to change that test, and gate 3 counts the criterion as judged in its new wording because the outdated test fails; seen with change S after gate 3, no code written, AC-3 changed from 120 to 130 in version 1.1: the next step is the coder, who can only fail against the old test, and no document says who updates it. | fixed | T-5 |
| IR-4 | tools/guard.py:100 and 303 (FR-4): the guard does not resolve a brace list, so in project G the coder's Bash command cp -r {shop,docs} /tmp/out is allowed and takes shop/test_cart.py along, while cp -r shop docs /tmp/out is refused. | fixed | T-5 |
| IR-5 | tools/steps.py:113 (FR-18): the reviewer's guard refuses the printed diff command when the project folder itself has a word from GIT_CHANGES after a space, for example a folder named 'pdf merge', because only the file names are made safe and the path after -C is not. | not a problem | FR-18 and D-10 cover file names; the refusal is loud and nothing is hidden |

## Skipped checks

| Date | What was skipped | Why (the developer's words) |
|---|---|---|
