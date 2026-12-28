# How it compares, and what it does not do

## How it compares

The spec-driven space is busy and every tool makes different trade-offs. These are the stated focuses, from each project's own
documentation; check them for what they offer today.

| Tool | Stated focus |
|---|---|
| [Spec Kit](https://github.com/github/spec-kit) | An open-source toolkit and CLI for spec-driven development across many coding agents |
| [OpenSpec](https://github.com/Fission-AI/OpenSpec) | Lightweight, per-change spec workflow with living specs and deltas, through slash commands |
| [Kiro](https://kiro.dev) | An agentic IDE with spec-driven development built in |
| [BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | A team of specialised agents following an agile method |
| [Tessl](https://tessl.io) | Treating the spec as the long-lived source of truth |

TraceSpec shares the per-change, spec-first workflow, and borrows its living-spec and delta model from OpenSpec. Its own focus is
what comes after the spec: **independent test and code agents, coverage decided by a checker from real test runs, a queryable
trace down to functions, and an audit for drift after shipping.**

## Limits

- The checker proves each criterion has a passing test and that the chain is intact. It cannot prove the criteria are the right ones.
- A weak test with the right name passes the gates. `--strength` finds many of them by breaking the code on purpose, with small
  breaks only, and outside Python only in operators and values. For Rust, Ruby, PHP and Swift the independent review is the only guard. In an npm workspace the tests can import the
  original package and not the broken copy; the check then says that the tests pass even when the file cannot be loaded.
- Whether a sentence is clear cannot be computed. The tool finds a list of vague English words and limits without a criterion, no more.
- In the quick lane one agent writes the test and the fix. The tool proves that the test failed before and passes now, not that it asks
  for the right thing. When all tests pass but are too weak to notice a slip in the code you edited, the tool warns and does not refuse.
- It is not cheap. Several agents and documents per change use several times the tokens and time of asking Claude Code directly. For a small,
  clearly described task that may not give you a better result; the [benchmark](../bench/README.md) has no published results yet.
- No call graph: a change in a function does not flag the functions that call it ([why](roadmap.md#decided-against)).
- A comment edited inside a function changes that function's hash.
- Tamper-evident, not tamper-proof: anyone with write access can rewrite spec, baseline and ledger together.
- Symbols are exact for Python, good with universal-ctags, approximate otherwise. The other test commands have been tried by hand, not in CI.
- Tests are not run automatically (they are slow). A recorded result is marked stale when something it depended on changes.
- Tested on Python 3.10, 3.12, 3.13 and 3.14, on Linux and Windows. macOS is covered only by a weekly run on GitHub.
