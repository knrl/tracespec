# propose: clarify, write the documents, get one approval

**Command:** `/tracespec propose <request>` (a bare `/tracespec <request>` means this). **Writes:** `.tracespec/changes/<change>/`. **Stops for:** the answers, and the one approval.

Goal: documents without a guess in them, so that two agents who never see each other's work produce tests and code that fit.

## 1. Start
1. No `.tracespec.json` yet: [discover.md](discover.md) first. If the tool reports `DRIFT`, tell the developer in plain words what it names, and ask whether this request is about it.
2. Pick a short kebab-case name (`add-discount`) and the tier (SKILL.md, "Tiers"): `check.py <project> --new <name> --tier small|standard --title "<title>" --context <files you expect to change> --go`. It records the tests that exist before the change, and prints the rules and criteria linked to those files, the living specs and the next free IDs. For the small tier it prints the template too, with the name, the title and the numbers filled in; for the standard tier it names the four templates. Tests that already fail go into `layout.knownFailing` only after the developer agrees.

## 2. Clarify
Questions cost the developer attention: ask only what the code and the request do not answer.

1. **Read** the living specs the request touches, the code around it and its callers. `check.py <project> --context <file>...` does for more files what `--new --context` did for the first ones.
2. **List the gaps** for yourself: who triggers it, inputs and limits; the result and its side effects; edge cases and errors; what must **not** change; data and migration; rights; speed or size; names and wording; configuration; what is out of scope.
3. **Sort each gap:**

   | Kind | When | What you do |
   |---|---|---|
   | **Answered by the repo** | The code, the tests, the docs or a living spec show it | Do not ask. A Q row, "answered by the repo", with the path |
   | **Question** | It changes what the change does, or touches data loss, money, security or compatibility; or only they know it | Ask |
   | **Usual choice** | The project's conventions give a clear default and nothing is at risk | An assumption (ASM-n, status `open`) with the repo fact; they confirm it with the approval |
   | **Design detail** | How to build it, not what it does | Do not ask. A decision (D-n) |

   When you are unsure whether a gap is the developer's, it is.
4. **Always ask these two.** "What must never happen?" Then walk through every way it could still happen under the answers so far; each way that no answer closes is a question, not a default. And: "Give me one or two real examples: this input, this result." These become criteria.
5. **Record each answer at once**, word for word, in a Q row. Follow up only when it contradicts an earlier one or opens a new risk. **Stop asking** when you could write a criterion for every rule.

## 3. Write the documents, in one pass
Small tier: only `proposal.md`, from the printed template ([small_proposal.md](../templates/small_proposal.md)); with more than 3 rules it could be split (TIER001), and may also stay as it is. Standard tier: [proposal.md](../templates/proposal.md), [specs/<capability>/spec.md](../templates/delta_spec.md) per capability, [design.md](../templates/design.md), [tasks.md](../templates/tasks.md). The templates say what goes where. What decides whether two agents understand the same thing:

- **A rule says one thing.** No "quickly", "properly", "as needed" (SPEC016): a number, a name or an example instead.
- **A criterion can be decided by a test:** real values and an exact result, **and one at each limit**. For "over 100": what happens at exactly 100 (SPEC017)?
- What must never happen gets criteria that try to make it happen.
- A MODIFIED row repeats the living row with its **full new text** and the same ID. A REMOVED row says why; the criteria of that rule go or change with it.
- **Existing code facts** are enough for someone who cannot read the code to write fitting tests; **interfaces** have exact names and signatures; **affected areas** list every path, and are kept small.
- **Tasks:** few. A stub task first only when the tests call something that does not exist yet.

## 4. Check, show, approve
1. `--go` lists what is still wrong. Fix it in the document; the edit and `--go` may go in one message. Then read the documents once as the test writer will, who has nothing else: could you write a test for every criterion without asking?
2. When nothing is wrong, `--go` prints the summary. **Show it in the developer's language** and ask the one question. Say what changes in existing behaviour. What it lists under "Not clear yet" you make exact, or point out.
3. **A remark** is a new Q row with their words, applied in the rows it changes; then ask again.
4. **On yes:** `--approve change --by "<name>" --words "<their exact words>" --go`, never in one message with an edit of a document.
