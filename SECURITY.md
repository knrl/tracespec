# Security Policy

## Reporting a vulnerability

Report privately through [GitHub Security Advisories](https://github.com/knrl/tracespec/security/advisories/new). Please do not open a
public issue for a suspected vulnerability.

Include what you can: the affected version (`check.py --version`), reproduction steps, and the impact you believe it has. We aim to
acknowledge a report within a week and to ship a fix or a decision within 30 days. Valid reports are credited in the advisory unless
you would rather stay anonymous.

## Supported versions

Fixes land in the latest release. Older versions are not patched; update to pick up a fix (`python install.py` again).

## Threat model

TraceSpec is a set of local tools and agent instructions. It has no server, no network listener and no daemon, and it makes no
network requests. It runs with your own user permissions, inside the repository you point it at, and it has no dependencies beyond
Python's standard library.

What it does that is worth knowing about:

- **It runs your project's test command.** `check.py` runs the command stored in `.tracespec.json` (`layout.testCmd`) to produce test
  results. Treat `.tracespec.json` like a `Makefile` or a `package.json` script: **do not run TraceSpec in a repository you do not
  trust**, because its state file decides what command runs.
- **`--strength` and `--quick` run that command on other code than yours:** on code that is broken on purpose, and on the last commit. They
  do it in a temporary copy, but the tests still reach whatever they reach (a database, a service). Set `"strength": false` in the
  layout when that is a problem; without it the agent runs `--strength` once per change.
- **It reads and parses your source files** to find symbols (Python's `ast`, or `ctags` if you installed it).
- **It can install git hooks** (`--install-hooks`), only when you ask. They run `check.py --sync` and never block.
  The optional Claude Code hook (`context.py`) puts text from your living specs into Claude's context, so a spec is as trusted as a
  `CLAUDE.md`.
- **The agent hooks are a guard, not a sandbox.** `guard.py` stops the test agent and the coder agent from reading each other's files
  and from writing protected paths, with the file tools or with the usual shell commands (redirections, `cp`, `mv`, `rm`, `sed -i`).
  When it cannot decide, it refuses, and from Claude Code 2.1.295 on a guard that cannot start stops the call too. It needs Claude Code
  2.1.139 or newer; `check.py --doctor` checks the version. It is built to catch honest mistakes. A shell command can be written in a way no pattern catches,
  and it is not a security boundary against a hostile agent.
- **The audit is tamper-evident, not tamper-proof.** The ledger and the trace baseline make edits outside the process visible.
  Anyone with write access to the repository can rewrite all of them together. Protect `.tracespec/` with code owners, branch
  protection and a CI run of `check.py --audit`.

That shapes what is and is not a vulnerability here:

| In scope | Out of scope |
| --- | --- |
| A spec, template, state file or source file that makes TraceSpec run code other than the configured test command | Running `layout.testCmd` as configured in a repository you chose to run it in |
| A path in a spec, task line or state file that makes a tool write outside the project | Reading or writing a path you passed to a command yourself |
| The guard failing to block a plain, documented case (for example a direct read of a hidden path, or a redirection into a protected one) | A shell command crafted to evade the guard's patterns (a documented limit) |
| A crafted `trace.db` that makes `check.py` execute code or corrupt files | Rewriting `trace.db`, the ledger and the spec together to hide drift (a documented limit) |
| Leaking file contents or credentials into logs, reports or generated files | Denial of service against your own machine with your own input |

If you think something sits on the boundary, report it and we will work it out together.

## What is published

The repository contains the skill (`SKILL.md`, `workflows/`, `templates/`), the tools, tests, documentation and the installer. Nothing
is published to a package registry. Releases are tagged commits on GitHub.
