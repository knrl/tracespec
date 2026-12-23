# discover: set a project up, once

**Used:** before the first change in a project (`--new` says so and writes nothing), or when `--next` says the layout is not complete. **Writes:** `.tracespec.json`. **Stops for:** the developer's confirmation of the layout.

1. **Read the project** (read only): README, `CLAUDE.md`, manifests, CI file, lint and format settings; the folders two levels deep; where the tests live and what they look like (framework, naming, helpers). `git status --short` and the branch: uncommitted changes are not part of the change; offer a feature branch and create it only after a yes.
2. **Let the tool guess:** `check.py <project root> --init` writes `.tracespec.json` from what the folder looks like (it never overwrites one).
3. **Confirm it with the developer**, in one question set and in plain words:
   - which paths are **tests** and which are **code** (a path that is both counts as a test);
   - the **test command** and the JUnit file it writes (a missing JUnit package is the developer's decision);
   - the project's other checks (linter, type checker, build), as `"checks": [{"name": "lint", "cmd": "ruff check ."}]`;
   - whether the tests touch real systems (a database, a paid service): then set `"strength": false` in the layout, because the strength check runs them many times.

   Correct `layout` with their answers. Its fields are in [../reference.md](../reference.md), "State file".
4. **Suggest `.gitignore` lines** for `.tracespec-junit.xml` and `.tracespec-check.json`; add them only after a yes. `.tracespec/` and `docs/features/` are meant to be committed, by the developer.
5. **Check it:** `check.py <project root> --doctor`. A missing tool or a test command that cannot run is the developer's environment: stop and say what is missing.
   A test file that cannot be loaded is named when the baseline is recorded: repair it, or let the runner go on without it (pytest: `--continue-on-collection-errors` in `testCmd`). Tests that are missing in the baseline look new later.
6. Show a short summary (stack, layout, test command) and go on with [propose.md](propose.md).
