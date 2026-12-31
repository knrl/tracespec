# Benchmark: does TraceSpec help?

The same ten small tasks, solved by Claude Code with TraceSpec and without it, and judged by tests that neither of them ever sees.

**No results are published yet.** Until there are, treat the benefit of TraceSpec as a claim, not as a fact.

```bash
python bench/run.py --check                              # are the tasks sound? No Claude, no cost
python bench/run.py --tasks coupons,stock-leak           # what would run, and the cost limit; starts nothing
python bench/run.py --tasks coupons,stock-leak --yes     # run it: this spends tokens on your account
python bench/run.py --report bench/results/<folder>      # print the results again
```

A run needs the `claude` program (or `--claude PATH`), `pytest` for the `python` on your PATH, and this version of TraceSpec installed
(`python install.py`).

## What happens in a session

1. A fresh copy of [the shop project](project/README.md) in a temporary folder, with one commit.
2. `claude -p` with the task: a short request and the developer's notes. Both arms get the same text. The notes hold every rule the hidden
   tests check, or the README of the project does.
   - **plain**: Claude Code without skills.
   - **tracespec**: the same text behind `/tracespec`, in a project that is set up (`--init`), with the approval given in advance.
3. The hidden tests and the project's original tests run on what the session left behind. The change is kept as a patch in
   `bench/results/`, with the cost, tokens and time that Claude Code reports, and the tool calls that the permissions refused.

Each hidden test is either **asked for** (it fails on the untouched project) or **kept** (it passes there and must go on passing). A task is
solved when all of them pass. `--check` verifies that this holds for every task and that the reference solution passes; CI runs it.

## Where did it go?

```bash
python bench/usage.py <session id>        # any Claude Code session on this computer, with its agents
```

For the session and each of its agents it prints the effort level, the requests, the size of the context, the tokens (new to the cache, written
again, read, output), the share of the cost, the minutes at work, and the files it opened again. `--help` explains the columns. It reads the
transcripts under `~/.claude/projects` and prints numbers and file names, never text; nothing leaves the computer.

"Written again" is the column to look at. The cache of an agent lives five minutes. After a longer pause, call or test run, its whole context is
paid for once more.

A benchmark run stores the same numbers for each session (`agents` in its `.json`) and adds their means to the report. Its sessions stay among your
transcripts, like every other session.

## The tasks

| Task | Kind | What makes it easy to get wrong |
|---|---|---|
| `bulk-discount` | feature | the limit itself, rounding per line, what else uses the value |
| `coupons` | feature | a cart that changes after the coupon, refusals that must change nothing |
| `partial-cancel` | feature | pricing the rest, the last unit, five kinds of refusal |
| `order-search` | feature | both ends of the period, order on the same day, page limits |
| `low-stock` | feature | once per fall, refused orders, a callback that fails |
| `free-shipping` | changed behaviour | an exception inside the exception |
| `csv-names` | bug | quoting, and names that run as formulas |
| `tax-rounding` | bug | the cause, not only the reported amount |
| `stock-leak` | bug | the order of the products |
| `shipping-module` | refactor | callers from outside, one definition, the README |

## What it does not measure

- **Clarifying.** The notes answer everything in advance, for both arms. Asking the right questions is a large part of what TraceSpec does,
  and it gets no credit for it here.
- **Later changes.** Every session starts from the same project. Whether living specs and drift checks pay off after the tenth change is not
  tested.
- **Large projects.** The shop has about 200 lines.
- **Your setup.** Both arms use your own Claude Code settings, `CLAUDE.md`, hooks and MCP servers. For a clean comparison point
  `CLAUDE_CONFIG_DIR` at an empty folder, sign in there once, and run `python install.py --claude-dir <that folder>`.

One run per task is an impression, not a result: the same prompt gives different answers. Use `--runs 3` or more, and read the patches of the
tasks where the arms differ. The sessions edit a temporary folder and may run `python` there; they are not sandboxed.
