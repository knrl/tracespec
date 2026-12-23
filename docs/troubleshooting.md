# Troubleshooting

Start with `check.py <project> --doctor`: it checks Python, git, the agents and their guard hook, and your test command, and
says how to fix what it finds. On this page `check.py` stands for `python ~/.claude/skills/tracespec/tools/check.py` (where `install.py` puts it).

## Setup

**`/tracespec` or the agents are not found.** Skills and agents load when a Claude Code session starts. Run `python install.py`, then
start a new session. Check that `~/.claude/skills/tracespec/SKILL.md` and `~/.claude/agents/tracespec-coder.md` exist.

**`CANNOT RUN: layout.testCmd is empty`.** Discovery could not detect your stack. Set `layout.testCmd` and `layout.junit` in
`.tracespec.json` ([Customization](customization.md)).

**`CANNOT RUN: the test command wrote no JUnit file`.** The command failed before running any test, or does not write JUnit XML where
`layout.junit` says. Run `testCmd` yourself to see why. Node with jest needs `jest-junit`; Go needs `gotestsum`; .NET needs the JUnit
logger package.

**`NOT RECORDED: ... could not be loaded, and no other test ran`.** pytest stops at a test file that it cannot import. Repair the file, or add
`--continue-on-collection-errors` to `layout.testCmd`. A baseline without the other tests would make each of them look new later.

**`no .tracespec.json found`.** Run the command inside the project, or pass the project path. The first `/tracespec propose` creates it.

**A build agent's search is refused.** The search would read a file that is hidden from it, and the message names the file. The agent can
search a folder without such files, or leave them out by name (`glob="!*.test.ts"`). This is by design.

**`The command would take ... along`.** A build agent wanted to copy, move or archive a folder that holds a file hidden from it. The copy could
be read. It can take the files it may see by name, or a folder without hidden files.

**`--go` prints `STOPPED`.** A step it can do itself did not pass, and doing it again would change nothing. The reason is in the lines above
it, what to do is below it.

## Checks that refuse

| You see | What it means | What to do |
|---|---|---|
| `TEST001` | A criterion has no test in the run | The test name must carry the criterion number (`test_AC31_...`); a comment or a skipped test does not count |
| `TEST005` | A new test names no criterion | Add the number to its name, or delete the test |
| `TEST007` | A modified criterion's tests still pass | Update a test to the new behaviour so it fails before the code changes |
| `TEST002` naming a removed criterion | A test still exists for a criterion this change removes | Delete that test |
| `TASK004` | A task is not ticked | Run `--task-start`/`--task-done`, or finish the task |
| `SPEC010` | An approved delta row was changed | Make a new version and approve again |
| `DELTA008` naming too many columns | A pipe inside a cell was read as a column border | Write it as `\|` |
| `SPEC012` | The approved proposal, design or task list was edited, no delta row changed | `check.py --amend --note "what and why"` |
| `DELTA010` | Another change was archived and touched a row you modify or remove | Read the new living row, rebase your delta on it, approve again |
| `CHG001` | A file changed since the approval, committed or not, is outside "Affected areas" | Revert it, or add the path to `design.md` (an amendment if no rule changes). If you work on the default branch itself, commits you pulled count too: use a branch per change |
| `CHG002` naming the commits | An older version approved the change, or its first commit is not in this clone | Compare the committed files with "Affected areas" yourself |
| `OVERVIEW00x` | The developer overview is missing or incomplete | `check.py --overview` writes the page of a small change, or the skeleton of a larger one: then write its sections. Every path in the components table must exist |
| `NOT ARCHIVED: changed since the last review` | Code, a rule or a criterion changed after the review; the message names it | `check.py --go` prints the brief for the next review. The developer can also skip it: `--skip review` |
| `results.py` counts a failed test but names none | The test is in `layout.knownFailing` | Nothing, or repair the test and take it off the list |

Every finding prints its code and a message that says what to fix. `--approve` and `--archive` refuse on any error and write nothing.

## Drift and the audit

**`DRIFT-CODE` / `DRIFT-TEST` after a refactor.** The linked symbol or test changed. If behaviour did not change, use
`check.py . --quick --note "..."` before you commit, or afterwards `check.py . --reconfirm <capability> --note "..."`; it works only when every criterion of the capability passes. If behaviour changed,
propose a change.

**`DRIFT-CODE ... was deleted or renamed`.** The symbol is gone. If the same text now lives elsewhere, the message says where, and
`--reconfirm` follows it. Otherwise the link is dropped and reported.

**`DRIFT-SPEC` and you did not edit the spec.** A pull or merge may have changed `spec.md`, `trace.db` or `history.jsonl` without the
others (a conflict resolved the wrong way). Restore all three from the same commit.

**A result shows `stale`.** A symbol it depended on changed since the last run. `check.py . --audit` runs the tests again.

**The audit is noisy after I changed a shared helper.** Links are to symbols and calls between functions are not traced, so a callee's
change does not flag its callers. If you see unrelated findings, check that the changed symbol really is linked: `check.py . --trace file::symbol`.

## Other

**`... is not valid UTF-8`.** The named document was saved in another encoding. Save it as UTF-8 and run the command again.

**Every tool call of a build agent is refused with "The guard could not check this call".** The guard cannot read `.tracespec.json`, for
example because of a merge conflict in it, so it lets nothing through. Repair the file; `check.py . --doctor` confirms it.

**Every tool call of a build agent is blocked on Windows, or its hook "cannot start".** Agents installed by an older version of TraceSpec need
Git Bash for their guard hook, and Claude Code did not find one. Run `python install.py` again and restart Claude Code. If you do have Git for
Windows, check the environment variable `CLAUDE_CODE_GIT_BASH_PATH`: it has to name a `bash.exe` that exists.

**Strange characters in the output on Windows.** The tool switches its output to UTF-8. If your terminal still shows garbage, run
`chcp 65001` or use Windows Terminal.

**The live layer seems wrong.** It is only a cache: delete `.tracespec/cache/` and run any command; it rebuilds.

**A conflict in `trace.db`.** See [Team workflow](team-workflow.md#merge-conflicts-in-tracedb).

**Something else.** Open an issue with the form: include `check.py --version`, your OS and Python version, your test runner, and the
full output of the failing command.
