# apply: tests first, then code, task by task

**Command:** `/tracespec apply [change]`. **Writes:** tests (test writer), code (coder), ticks and logs (the tool). **Stops for:** nothing, unless the documents leave something open.

`check.py <project> --go` names every hand-over, in order: the tasks that no criterion depends on (usually T-1, the interfaces as stubs), the tests, then the code. You start the agent it names with the brief it prints, wait, and run `--go` again. A fresh session is a good place to start.

**Why two agents:** the test writer sees the documents and the existing tests, the coder the documents and the code. A passing test then means that the code does what the documents say, not what one author expected. Hooks enforce it. Both run the tests only through `results.py`, which shows names, IDs and one line of reason. Their last complete run counts for the tool too, as long as no file has changed since; `--gate N --run` asks for a new one. A suite that took less than 20 seconds always runs completely.

## Tests
- The brief lists the criteria to write, change and delete tests for. When the test writer is back, `--go` runs gate 3: every criterion has a test in the run, a changed criterion has a test that fails now, no new test is without a criterion.
- Read the reasons in the test writer's report: a test must fail because behaviour or an interface is missing. A typo, a failing import in the test or a crash in its setup goes back to the test writer.
- A new criterion whose test passes already (TEST006) does not stop you. The reviewer is told to look at it first.
- A criterion that a later approval adds or changes goes through gate 3 too, also while a task is open. Only such criteria are judged again, and one whose test passes already is TEST006, because the code may be there.
- Tell the developer in one or two lines how many tests there are and that they fail as they should. Do not wait.

## Code
- One task at a time, all by **the same coder**: send it the next brief instead of starting another one, which would read the documents and the code from the beginning. The tool logs the attempt before the coder starts, runs the tests when it is back, ticks the task only when its criteria pass and nothing else broke, and records the functions it touched: they become the links from rule to code. An open attempt is judged only when code has changed: until then `--go` prints the same brief again, also after an edit of the tests.
- **At most three attempts per task, over all sessions.** For the second and third you say in one line what it does differently (`--task-start T-n --note "..." --go`), from the criterion and the reason of the failure. Do not repeat an unchanged attempt. Only the developer can allow a fourth.

## When something is wrong
- **The coder says a test contradicts the criterion**, or the test writer finds the documents silent. Neither changes the other's work. Read the criterion both cite. If the test does not match it, the test writer corrects the test, given the criterion, not the code; if the code does not match it, the coder corrects the code. Then `--go`: a corrected test costs no attempt.
- **The documents do not say, or cannot be built as written: stop.** Ask the developer when it touches behaviour they care about, change the documents ([update.md](update.md)), and collect small gaps into one change.
- **Attempts used up, or the same failure again with nothing new:** tell the developer which criteria fail and what was tried.
- **A tool or a dependency is missing:** say what is missing. More attempts cannot fix it.
- **A new wish** is not built now, unless the change cannot ship without it; then it changes the documents. Otherwise name it in your report.
