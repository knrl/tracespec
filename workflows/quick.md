# quick: a refactor or a bug fix, without a proposal

**Command:** `/tracespec quick <request>`. **Writes:** code, a test for a bug fix, and the refreshed trace. **Stops for:** nothing, unless it turns out to be a change.

For an edit that changes nothing the specs promise. There are no documents and no approval; the tool looks at what you did and accepts or refuses it. It needs git, because it compares your edit with the last commit.

**What you give up:** you write the test and the fix yourself, so nobody independent checks your reading of the criterion. The tool only proves that the test failed before and passes now. That is enough for a small edit and not for new behaviour.

## Do
1. **See what the code promises:** `check.py <project root> --context <file | file::symbol | file:line>...`. It prints the rules, criteria and tests linked to it.
2. **Is it quick?**
   - A **refactor**: the behaviour stays the same for every caller, also at the limits no test looks at.
   - A **bug fix**: a criterion already says what should happen, and the code does something else.
   - Anything else is a proposal, also a bug that no criterion mentions: then the spec has a gap, and the developer decides what is right ([propose.md](propose.md)).
3. **Bug fix: write the test first**, as a **new** test whose name carries the number of the broken criterion (`test_AC12_exactly_at_the_limit`). See it fail with `python <skill folder>/tools/results.py <project root> AC-12`. Leave the existing tests of the criteria alone: they are the promise.
4. **Make the edit**, as small as it can be.
5. **`check.py <project root> --quick --note "<what was wrong, or why the behaviour is the same>"`**, before anything is committed. The edit is everything since the last commit, also an earlier quick edit. It runs all tests, runs the new ones on the committed code too, and refreshes the trace.
6. **`CAREFUL`** means that the tests did not notice deliberate breaks in the code you edited, so they cannot prove that nothing else changed. Compare the places it lists with the committed code, line by line. If one of them differs and it is not the bug, undo it or propose.
7. **Report** in two or three lines: what was wrong, what you changed, the tool's verdict, any `CAREFUL`, and the notes it printed ("new code that no rule covers" is worth a sentence). The commit is the developer's.

## When it refuses

| It says | What to do |
|---|---|
| no new test fails on the committed code | The test does not show the bug. Write one that does |
| the new tests cannot even load on the committed code | The fix needs a new interface: propose |
| names no criterion | Name the criterion that was broken. If none says it: propose |
| is the test of AC-n | You changed a promise. Undo that edit and add a test, or propose |
| had already changed before this edit | Older drift. Settle it first ([audit.md](audit.md)) |
| an archive or a reconfirm is not committed yet | Ask the developer to commit it, then run the command again |
| is being built in this folder | A change is in progress. Finish it, or work in a git worktree |

Never bend a test or a name to get past a refusal.
