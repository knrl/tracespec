# Roadmap

What we work on, what waits for someone to need it, and what we decided against. No dates and no promises: open an issue to argue for
something, above all if you need it.

## Now

1. **Lighter: fewer tokens and less waiting, with the same control and traceability.** Two trial runs of two tasks each in
   [`bench/`](../bench/README.md) solved nearly all tasks both ways, and a TraceSpec session cost four to seven times as much. In two larger
   changes of this repository we measured where the tokens of the six agents went ([`bench/usage.py`](../bench/README.md#where-did-it-go)): 57% of what
   they wrote to the cache had been in their context before, a quarter of their cost. The cache of an agent lives five minutes, and an agent that
   gets its next task after a longer pause pays for everything it has read so far, up to 350 thousand tokens. In order:
   - After such a pause a new agent takes over. It needs only the documents and the code of its task; by our numbers that costs a fifth less in all.
   - The reviewer reads the changed functions from the diff (`git diff -W`) and opens a file when it needs more, instead of reading every
     changed file and the diff. The brief says which tests have just run, so that nobody runs them again.
   - The brief names a long file with the lines that belong to the changed rules, instead of all of it. With care: a study of such retrieval
     found gains in some settings and [costs up to 28% higher](https://arxiv.org/abs/2609.30725) in others.
   - To be discussed: the test writer and the coder at the same time. It would save time and might cost attempts.
2. **Languages other than Python.** The test commands for vitest, jest, .NET, Maven and Go have been run on small real projects, by hand; Gradle has
   not; CI runs Python and one vitest project. `--strength` changes only operators and values outside Python, and does not break Rust, Ruby, PHP or Swift.
3. **TraceSpec on TraceSpec.** This repository's own changes go through the process. It is the only test of what a benchmark of single tasks
   cannot show: whether living specs and drift checks still help after the tenth change.

## When someone needs it

- **A GitHub Action** for `--audit`. The [steps for your pipeline](team-workflow.md#ci) work today; an action would make them one line.
- **Other agent hosts.** The agents and the guard use Claude Code features. The tools themselves do not.
- **More export formats** for the matrix. There is Markdown (`--export`), JSON and Mermaid (`--trace`).

## Decided against

- **Telemetry or network access** in the tools.
- **Dependencies.** The tools stay standard-library only, so no parser library such as tree-sitter either.
- **Letting a model decide coverage.** Checks derive their verdicts from files, git and a real test run.
- **Committing, pushing or deploying for you.**
- **Warnings that follow the call graph.** `--audit` runs the whole test suite, so a caller that breaks fails a test. A warning for each caller of
  each changed function would mostly be noise.
- **Executable criteria** such as Gherkin steps. They tie the process to a test framework. Tests that have to fail first, `--strength` and the
  independent review look for weak tests instead.
- **Watching lockfiles.** Every update of a dependency would flag every rule. Run the tests instead: `--audit` does.
