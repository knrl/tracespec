#!/usr/bin/env python3
"""Run the vitest preset on a tiny real project: --init, --doctor and results.py, as a new user would. For CI: it installs vitest
with npm, so it needs Node and network access. Exit 1 and the output when something does not work.

    python scripts/check_preset.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VITEST = "3.2.4"

FILES = {
    "package.json": json.dumps({"name": "shop", "private": True, "type": "module", "devDependencies": {"vitest": VITEST}}),
    "src/cart.js": "export const total = (items) => items.reduce((sum, price) => sum + price, 0);\n",
    "tests/cart.test.js": "import { expect, test } from 'vitest';\nimport { total } from '../src/cart.js';\n\n"
                          "test('test_AC1_the_total_is_the_sum', () => expect(total([1, 2])).toBe(3));\n",
}


def run(title: str, cmd: list[str], cwd: Path, env: dict, expect: str = "") -> None:
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    out = p.stdout + p.stderr
    print(f"== {title}\n{out.strip()}")
    if p.returncode != 0 or expect not in out:
        sys.exit(f"FAILED: {title}: exit code {p.returncode}" + (f", expected '{expect}' in the output" if expect else ""))


def main() -> int:
    npm = shutil.which("npm")
    if not npm:
        sys.exit("FAILED: npm is not installed")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        home, project = Path(tmp) / "home", Path(tmp) / "shop"
        for rel, text in FILES.items():
            (project / rel).parent.mkdir(parents=True, exist_ok=True)
            (project / rel).write_text(text, encoding="utf-8", newline="\n")
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))     # --doctor looks for the agents there, not in yours
        check = [sys.executable, str(ROOT / "tools" / "check.py"), str(project)]
        run("install TraceSpec", [sys.executable, str(ROOT / "install.py"), "--claude-dir", str(home / ".claude")], project, env)
        run("npm install", [npm, "install", "--no-audit", "--no-fund"], project, env)
        run("init", [*check, "--init"], project, env, "node (vitest)")
        run("doctor", [*check, "--doctor"], project, env, "1 tests, all passing")
        run("the test of AC-1", [sys.executable, str(ROOT / "tools" / "results.py"), str(project), "AC-1"], project, env,
            "1 passed, 0 failed")
    print("the vitest preset works")
    return 0


if __name__ == "__main__":
    sys.exit(main())
