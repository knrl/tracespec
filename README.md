<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
    <img alt="TraceSpec" src="docs/assets/logo-light.svg" width="440">
  </picture>
</p>

<p align="center"><b>Spec-driven development for Claude Code, with a trace from every requirement to its tests and its code.</b></p>

<p align="center">
  <a href="https://github.com/knrl/tracespec/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/knrl/tracespec/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/knrl/tracespec/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/knrl/tracespec"></a>
  <a href="docs/getting-started.md"><img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-3.10%2B-blue.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &middot;
  <a href="docs/README.md">Documentation</a> &middot;
  <a href="docs/examples.md">Examples</a> &middot;
  <a href="docs/comparison-and-limits.md">Limits</a> &middot;
  <a href="CHANGELOG.md">Changelog</a>
</p>

You describe a change. TraceSpec turns it into numbered rules and acceptance criteria, asks for your approval once, and has the tests and the
code written by separate agents. A checker, not a model, decides whether the work is complete.

- **Tests and code that cannot copy each other.** Two agents work from the same criteria, and a hook keeps each from seeing the other's files.
- **Coverage you can check.** Every criterion needs a passing test and every new test needs a criterion, judged from files and a real test run.
- **Tests that are tested.** For Python, it breaks the new code on purpose and shows which breaks no test noticed.
- **An answer to "why does this line exist?"** Ask about any line, test or ticket, and see the rule and the question behind it.
- **Drift that shows.** An audit names the rules to look at again when code, tests or specs change outside the process.

It works on existing projects in any language whose test runner can write JUnit XML. Python needs nothing extra; see
[which languages work how well](docs/faq.md).

## Quick start

You need [Claude Code](https://claude.com/claude-code) 2.1.139 or newer and Python 3.10 or newer. There are no other dependencies.

```bash
git clone https://github.com/knrl/tracespec.git
cd tracespec
python install.py
```

Restart Claude Code, open the project you want to change, and describe the change:

```
/tracespec add a 10% discount at checkout for orders over 100
```

Answer its questions, read the summary and approve it. You get the code, the tests, and a one-page overview in `docs/features/`.
[Getting started](docs/getting-started.md) shows every step.

If something does not work, this names the problem and the fix:

```bash
python ~/.claude/skills/tracespec/tools/check.py . --doctor
```

## How it works

```mermaid
flowchart LR
  A["Your request"] --> B["Rules and criteria"]
  B --> C{"You approve"}
  C --> D["Agent A writes tests<br/>they must fail"]
  D --> E["Agent B writes code<br/>they must pass"]
  E --> F["Checks and<br/>independent review"]
  F --> G["Living specs<br/>and trace"]
  G -.->|"audit finds drift"| A
```

A session looks like this (illustrative; [Examples](docs/examples.md) has real output):

```
You: /tracespec explore
AI:  What would you like to explore?
You: A discount at checkout. I'm not sure where it belongs.
AI:  Totals are computed in shop/cart.py and nothing else touches them,
     so the discount fits there. Want to scope it?
You: Yes.

You: /tracespec propose add-discount
AI:  Two questions. From what order total does the discount apply?
You: Over 10000 cents, 10% off.
AI:  Created .tracespec/changes/add-discount/
     OK proposal.md       why, goals, assumptions, decisions
     OK specs/checkout    1 rule added, 1 modified, 1 removed, with criteria
     OK design.md         technical approach
     OK tasks.md          checklist, each task tied to a criterion
     Gates 1-2: passed. Summary for you to approve: ...
You: Approved.

You: /tracespec apply
AI:  T-1  tests written by agent A: AC-1, AC-3 fail, as required
     T-1  code written by agent B:  2 passed
     Gate 4: every criterion has a passing test. Task T-1 done.

You: /tracespec archive
AI:  Gate 5 passed. Archived to .tracespec/changes/archive/2026-11-25-add-discount/
     Living spec updated. Overview for you: docs/features/add-discount.md
```

A bug fix or a refactor does not need all of that: `/tracespec quick` accepts it without a proposal, and a fix only when its new test fails on
the old code. [How it works](docs/how-it-works.md) has the full flow with its gates.

## Ask the trace

```
/tracespec trace shop/cart.py:6
```

```
^ ref  ref SHOP-31
^ from  question add-discount/Q-1  From what order total does the discount apply? -- Over 10000 cents...
rule FR-1 [checkout]  The total of a cart is the sum of its item prices as a float, before any...
  covers  criterion AC-1 [checkout]  Given item prices 100 and 250, when the cart is totalled, then the total...
    serves  task add-discount/T-1  The float total and the discount
      ==> built by  code shop/cart.py::total  function   <ok>
    verifies  test tests/test_cart.py::test_AC1_total_is_a_float_before_any_discount   <ok>
```

That is real output from [`examples/shop`](examples/shop), shortened. You can ask about a rule, a test, a file, a function, a line or a
ticket, and get it [as a diagram](docs/how-it-works.md#traceability-at-a-glance) too.

## Commands

| You type | What happens |
|---|---|
| `/tracespec <request>` | Starts a change: questions, then a proposal for your one approval |
| `/tracespec quick <request>` | A refactor or a bug fix, without documents or approval |
| `/tracespec explore <topic>` | Thinks it through with you first. Writes nothing |
| `/tracespec apply` | Builds the approved change: tests first, then code. Can be resumed |
| `/tracespec update` | Revises the documents when the plan changes |
| `/tracespec verify` | Tries the tests on broken code, then an independent review and the overview |
| `/tracespec archive` | Merges the change into the living specs |
| `/tracespec audit` | Finds code, tests or specs that have drifted since |
| `/tracespec trace <anything>` | Shows how a rule, test, file, function or ticket connects to the rest |
| `/tracespec list`, `show <change>`, `view` | Shows what is in progress |

Most of the time you type only the first one; the agent moves through the others itself. [Commands](docs/commands.md) has every option.

## Is it for you?

It fits code that you will keep and have to explain later: business rules, regulated work, a system that several people and agents change.

It is too much for a prototype or a one-line change. Several agents and documents per change use several times the tokens and time of asking
Claude Code directly, and on a small, clearly described task that may not give you a better result. Whether it does on larger work has not been
measured yet; [`bench/`](bench/README.md) is there to find out. [Comparison and limits](docs/comparison-and-limits.md) lists what it cannot do.

**Status: early (0.x).** It works end to end, and CI tests it on Linux, macOS and Windows. The files it writes into your project may still
change before 1.0; the [changelog](CHANGELOG.md) says when they do.

## Documentation

| | |
|---|---|
| **Start** | [Getting started](docs/getting-started.md) &middot; [Concepts](docs/concepts.md) &middot; [How it works](docs/how-it-works.md) &middot; [Examples](docs/examples.md) |
| **Use** | [Commands](docs/commands.md) &middot; [Best practices](docs/best-practices.md) &middot; [Customization](docs/customization.md) &middot; [Team workflow](docs/team-workflow.md) |
| **Look up** | [Troubleshooting](docs/troubleshooting.md) &middot; [FAQ](docs/faq.md) &middot; [Glossary](docs/glossary.md) |
| **Project** | [Comparison and limits](docs/comparison-and-limits.md) &middot; [Roadmap](docs/roadmap.md) &middot; [Changelog](CHANGELOG.md) &middot; [Security](SECURITY.md) |

To update, run `git pull` and `python install.py` again, then restart Claude Code.

## Contributing

Issues and pull requests are welcome. Small fixes can go straight to a pull request; anything bigger starts as an
[issue](https://github.com/knrl/tracespec/issues/new/choose). [CONTRIBUTING.md](CONTRIBUTING.md) has the design rules and how to run the tests,
and [AGENTS.md](AGENTS.md) is for coding agents. Please follow the [Code of Conduct](CODE_OF_CONDUCT.md), and report vulnerabilities
[privately](SECURITY.md).

## Acknowledgements

The per-change workflow, living specs and deltas are inspired by [OpenSpec](https://github.com/Fission-AI/OpenSpec) (MIT).

## License

[MIT](LICENSE)
