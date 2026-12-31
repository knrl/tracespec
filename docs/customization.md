# Customization

## The layout in `.tracespec.json`

Discovery writes this file; you can edit it. It tells the tools which paths are tests, which are code, and how to run the tests.

```json
{
  "layout": {
    "tests": ["tests/**"],
    "code": ["src/**"],
    "protected": [".tracespec.json", ".tracespec-check.json", ".tracespec-junit.xml", ".tracespec/**", "docs/features/**"],
    "testCmd": ["python", "-m", "pytest", "-q", "--continue-on-collection-errors", "--junitxml=.tracespec-junit.xml"],
    "testEnv": {},
    "junit": ".tracespec-junit.xml",
    "knownFailing": [],
    "overviewDir": "docs/features",
    "refPattern": "",
    "refRequired": false
  },
  "checks": [ { "name": "lint", "cmd": "ruff check ." } ],
  "approveBuild": false
}
```

| Key | Meaning |
|---|---|
| `tests` | Globs of test files. Hidden from the coder; the only place the test writer may write. |
| `code` | Globs of code. Hidden from the test writer. A path in both lists counts as a test. |
| `protected` | Neither build agent may write here. Both may read, except the review log of a change, which quotes tests and code. |
| `testCmd` | The command (an argument list) that runs the whole suite and writes JUnit XML. For the tests of single criteria the tool adds the runner's own option (below). |
| `testEnv` | Extra environment variables for `testCmd`. |
| `junit` | The JUnit file or glob that `testCmd` writes, relative to the project. |
| `knownFailing` | Exact names of tests that already failed, as `--baseline` prints them (the short name that findings show also works, unless two tests share it). Never blamed on a change, and never counted as a passing test. |
| `strength` | `false` switches the strength check off. Do that when your tests touch a real database or service, because it runs them many times against code that is broken on purpose. Default `true`. |
| `overviewDir` | Where the one-file-per-change developer overview goes. |
| `refPattern`, `refRequired` | Optional rules for external references (below). |
| `checks` | Other commands (lint, types, build). The tool runs them in the project folder when the last task is done; exit 0 passes. A text goes through the shell, a list starts the program directly. |
| `approveBuild` | `true` keeps a finished change open until somebody approved exactly the code that was built. Default `false`: you approve the proposal, and the checks decide about the build. |

Globs use `*` inside a folder and `**` across folders; a plain folder name means everything below it.

## Stack presets

`check.py --detect <project>` guesses the layout and a test command from your project files. Discovery shows you the guess.

| Stack | Test command it suggests | JUnit output |
|---|---|---|
| Python | `python -m pytest -q --continue-on-collection-errors --junitxml=...` (or `uv run pytest` when `uv.lock` exists) | built in |
| Node, vitest | `npx vitest run --reporter=junit --outputFile=...` | built in |
| Node, jest | `npx jest --reporters=jest-junit` with `JEST_JUNIT_OUTPUT_*` set | needs the `jest-junit` package |
| Go | `gotestsum --junitfile ... ./...` | needs `gotestsum` |
| Maven | `mvn -q test` | `target/surefire-reports/TEST-*.xml` |
| Gradle | `./gradlew test` | `build/test-results/test/*.xml` |
| .NET | `dotnet test --logger "junit;LogFilePath=..."` | needs the JUnit test logger package |

**CI runs only the Python preset.** Vitest, jest and .NET on Windows and Maven and Go on Linux have been tried by hand on small projects; Gradle has not
been run. If one is wrong for you, set `testCmd` and `junit` yourself and please open an issue.

**Only some of the tests.** While an agent works on a criterion, it runs only the tests with that number in their name. The tool adds `-k` for
pytest, `-t` for vitest and jest (one criterion at a time), `-run` for gotestsum, `--filter` for `dotnet test` and `-Dtest` for Maven. With any other
command, or when nothing is found that way, the whole suite runs. A task is only done after a complete run.

A test is tied to its criterion by the criterion number in its name, in whatever style your runner reports names: `test_AC31_...`,
`it("AC31 rejects an empty cart")`, `func TestAC31_RejectsEmptyCart`, `[Fact] void AC31_...`.

## Symbols

A code link points at a symbol and a hash of its text. Resolvers, best first:

1. **Python: `ast`.** Exact: functions, classes and methods (`Class.method`), plus `<module>` for the top-level statements outside any
   function (imports and constants; blank lines are ignored).
2. **Other languages: universal-ctags**, if `ctags` on your path reports "Universal Ctags". Used when it gives an end line for every
   tag; otherwise the file falls back to regions. The parser is covered by a test; the live call is not exercised in CI.
3. **Anything else: regions.** Indentation blocks named by their first line, such as `@export class Cart {`. A type also gets a symbol for each
   member (`Cart.total`), and a `describe` block one for each test in it, named by its first line. Fields and one-line properties belong to the
   type. Approximate, and as good as the file's indentation, but much tighter than a whole file.

A class, or another type, stands for its own text without its methods and nested types: those are symbols of their own, so editing one method
flags neither the class nor the other methods. A link that version 0.2.0 recorded to a whole class stays valid until the class or one of its
members is edited. Then the next archive or reconfirm replaces it by a link to the class and one to each member.

When the name of a test class or a `describe` block holds the number of a criterion, everything inside is a test of that criterion too, except
what has a number in its own name.

A comment inside a function is part of that function's text. Calls between functions are not traced ([why](roadmap.md#decided-against)).
If your project keeps test files next to code files (`foo.ts` and `foo.test.ts`), the build agents leave the hidden ones out of a search by
name (`glob="!*.test.ts"`). A search that would read a hidden file is refused; listing file names is always allowed.

## Model and effort of the agents

The three agents use the model of your session and its effort level: when you work at `xhigh`, they do too. To choose another one for an agent,
add a line to the head of its file, for example `~/.claude/agents/tracespec-coder.md`, above the second `---`:

```yaml
effort: medium
model: sonnet
```

With another model the level of your session does not apply, so set both. An update with `python install.py` keeps these two lines, and `--doctor`
shows them; any other edit is replaced. For all subagents at once, also those of other tools, Claude Code has the environment variables
`CLAUDE_CODE_SUBAGENT_EFFORT` and `CLAUDE_CODE_SUBAGENT_MODEL`.

The gates judge the result in the same way whatever you choose. What we have measured is only how much thinking there is to save: about half of what
the agents wrote in two changes of this repository. Whether a lower level then needs more coding attempts is not measured.

## External references

Tie the chain to a ticket or issue; leave it out if your team does not use a tracker.

- A `Ref: JIRA-482` line in the proposal header covers every rule that change adds or modifies.
- Or fill the **Ref** column on a goal row; rules that cite that goal inherit it.
- References are any text (a ticket key, `GH#45`, a URL), separated by commas.
- `layout.refPattern` is a regular expression each reference must match, for example `[A-Z]+-\d+`. `layout.refRequired: true` makes a
  goal without a reference an error. Both default to off.

Then `trace JIRA-482` lists everything built for the ticket, down to tests and code.

## Hooks

`check.py` syncs the live layer at the start of every command. To keep it current between commands:

```bash
python ~/.claude/skills/tracespec/tools/check.py . --install-hooks
```

installs git hooks (post-commit, post-merge, post-checkout) that run `--sync` with the Python you ran this command with and never block.
It also prints two optional Claude Code hooks for `.claude/settings.local.json`. TraceSpec does not edit your Claude settings.

- **Context** (`PreToolUse`, `tools/context.py`). When Claude reads a file that living specs cover, it is told in one line per symbol which
  rules hold; when it edits a covered symbol, it gets the criteria and their tests. This works in **every** session in the project, also when
  nobody typed `/tracespec`. Each symbol is mentioned once per conversation. The hook only adds text: it never blocks or approves a
  call, and stays silent on any problem. The build agents do not get it, because they work from the documents.
- **Refresh** (`PostToolUse`): runs `--sync` after every edit.

The snippet holds the paths of your computer, so keep it out of the shared `.claude/settings.json`.

## Templates and workflows

The documents the agents write come from `templates/`, and their behaviour from `workflows/`, `SKILL.md` and the order of steps in `tools/steps.py`. To change them, edit your
clone and run `python install.py`; an update from upstream overwrites an installed copy.

The checker reads the **shape** of the templates, so keep these intact: the headings *Goal*, *Existing code facts*, *Interfaces the
tests call* and *Affected areas*; the `ADDED`, `MODIFIED` and `REMOVED` headings in a delta (its capability is the folder it sits in); the column order of
the rule, criterion and non-goal tables (write a pipe inside a cell as `\|`); and the checkbox format of tasks. Run the tests after any template change.

## Using the checks in CI

See [Team workflow](team-workflow.md#ci).
