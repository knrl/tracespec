# propose: clarify, write every document, get one approval

**Command:** `/tracespec propose <request>` (a bare `/tracespec <request>` means this). **Writes:** `.tracespec/changes/<change>/`. **Stops for:** the answers, and the one approval.

Goal: turn the request into a change folder whose documents are complete and checked, so that two agents who never see each other's work produce tests and code that fit.

## 1. Start
1. No `.tracespec.json` yet: [discover.md](discover.md) first.
2. **Drift?** If `--next` showed it, tell the developer in plain words which capability, rules and criteria it names, and ask whether this request is about it. If it is, the proposal starts from it.
3. **Name and tier.** Propose a short kebab-case name (`add-discount`) and the tier (SKILL.md, "Tiers"). Then `check.py <project root> --new <name> --tier small|standard --title "<title>"`. It records the tests that exist before the change. Tests that already fail go into `layout.knownFailing` only after the developer agrees.

## 2. Clarify
Turn the request into questions with answers, so nothing in the documents is a guess. Questions cost the developer attention: ask only what the code and the request do not answer.

1. **Find the capabilities** the request touches. Read their living specs and run `check.py --context <file>...` on the files you expect to change: it lists the rules and tests already linked to them. Read the code around the request and its callers. A new capability needs a kebab-case name and a one-sentence purpose.
2. **Make a private list of gaps:** who or what triggers it and the inputs (formats, limits, validation); the result and its side effects; edge cases and errors; what must **not** change in existing behaviour and who calls the code; data (schema, migration); rights and security; limits of speed or size; the interface (names, API shape, wording); configuration, flags, release; what is out of scope.
3. **Sort every gap** before it becomes a question:

   | Kind | When | What you do |
   |---|---|---|
   | **Answered by the repo or the living specs** | The code, the tests, the docs or a living spec show it | Do not ask. Record it as a Q row, "answered by the repo", with the path |
   | **Question for the developer** | It changes what the change does, or touches data loss, money, security or compatibility; or only they know it | Ask it |
   | **Usual choice** | The project's conventions give a clear default and nothing is at risk | Write it as an assumption (ASM-n, status `open`) with the repo fact. The developer confirms it at the approval |
   | **Design detail** | How to build it, not what it does | Do not ask. It becomes a decision (D-n) in design.md |

   When you are unsure whether a gap is the developer's, it is the developer's.
4. **Always ask these two** in plain text. "What must never happen?" Record the words, then do the **never-happen walk**: every way it could still happen under the answers so far; each way no answer closes becomes a question, not a default. And: "Give me one or two real examples: this input, this result." These become criteria.
5. **Record each answer at once**, word for word, in a Q row of `proposal.md` (from [../templates/proposal.md](../templates/proposal.md) or [../templates/small_proposal.md](../templates/small_proposal.md)). Follow up only when an answer contradicts an earlier one or opens a new risk.
6. **Stop asking** when you could write a criterion for every rule you expect.

## 3. Write the change folder, in one pass
Small tier: only `proposal.md`, from the small template. Standard tier:
- `proposal.md`: request, goal, capabilities touched, questions, never-happen walk, assumptions.
- `specs/<capability>/spec.md` per capability: the delta ([../templates/delta_spec.md](../templates/delta_spec.md)). ADDED rows are new. A MODIFIED row repeats the living row with its **full new text** and the same ID. A REMOVED row gives reason and migration; delete or modify the criteria that covered the rule in the same change. Write a pipe inside a cell as `\|`. Every rule needs a criterion once merged. Write criteria a test can decide, with real values, **and one at each limit**: for "over 100", what happens at exactly 100. A rule that matters for "what must never happen" gets criteria that try to break it.
- `design.md` ([../templates/design.md](../templates/design.md)): existing code facts (enough for someone who cannot read the code to write fitting tests), decisions D-n, interfaces the tests call (exact names and signatures, plus the test naming rule), affected areas (every path to change or add, kept small), risks.
- `tasks.md` ([../templates/tasks.md](../templates/tasks.md)): checkbox lines, T-1 the skeleton, every ADDED or MODIFIED criterion and every D named by a task, `needs T-n` where one task calls what another builds.

## 4. Check, show, approve
1. **`--next` lists what is still wrong**; fix every error in the source document. Nothing goes to the developer with errors in it. Then read the documents once as the test writer would, who has only these files and the living specs: could you write a test for every criterion without asking anything? Could you build every interface without guessing?
2. **Show the summary and ask the one question** (SKILL.md, "The approval"). `check.py --show <change> --diff` prints the rows. Say what changes in existing behaviour.
3. **A remark** is recorded word for word in `review_log.md` (a Review notes row) and applied; then ask again.
4. **On yes**, record it with `--approve change` and go on with `--next` in the same turn.
