#!/usr/bin/env python3
"""Run the tests in tools/ side by side, a few in each process.

    python scripts/run_tests.py                 all of them
    python scripts/run_tests.py brief AC45      only those with one of these words in their name (file, class or test)
    python scripts/run_tests.py --jobs 4        so many processes at once (default: one for each processor, at most 8)

These are the tests that `python -m unittest discover -s . -p "test_*.py"` runs in tools/. Most of their time goes into starting processes, so
side by side they take a fraction of it. The script counts: a test that was found and did not run is a failure, so a crash cannot pass for
a success. Standard library only.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
SIZE = 3                    # tests in one process: few, so that no long part is left over at the end


def find(folder: Path) -> tuple[list[list[str]], list[str]]:
    """The tests as unittest finds them, by class (module.Class.test), and the files that cannot be loaded with the reason."""
    loader = unittest.TestLoader()
    stack, classes = [loader.discover(str(folder), "test_*.py", str(folder))], {}
    while stack:
        x = stack.pop()
        if isinstance(x, unittest.TestSuite):
            stack.extend(x)
        elif not type(x).__module__.startswith("unittest."):            # those stand for a file that cannot be loaded
            classes.setdefault((type(x).__module__, type(x).__qualname__), []).append(x.id())
    return [sorted(classes[c]) for c in sorted(classes)], loader.errors


def number(pattern: str, text: str) -> int:
    found = re.search(pattern, text, re.M)
    return int(found[1]) if found else 0


def run(folder: Path, part: list[str]) -> tuple[int, int, str]:
    """(failed, skipped, what to show) of some tests in a process of their own."""
    p = subprocess.run([sys.executable, "-m", "unittest", *part], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ran, skipped = number(r"^Ran (\d+) test", p.stderr), number(r"skipped=(\d+)", p.stderr)
    failed = len(set(re.findall(r"^(?:FAIL|ERROR): (\S+ \(\S+?\))", p.stderr, re.M)))
    if p.returncode and skipped < len(part):
        return max(failed, 1), skipped, p.stdout + p.stderr
    if len(part) not in (ran, ran + skipped):                           # some Python versions do not count a skipped test as run
        return len(part) - ran, skipped, f"{p.stdout}{p.stderr}\nONLY {ran} OF {len(part)} TESTS RAN: {', '.join(part)}\n"
    return 0, skipped, ""


def main(argv: list[str], folder: Path = TOOLS) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", nargs="*")
    ap.add_argument("--jobs", type=int, default=min(os.cpu_count() or 4, 8))
    args = ap.parse_args(argv)
    start = time.monotonic()
    classes, broken = find(folder)
    for text in broken:
        print(text)
    if args.words:
        classes = [[t for t in c if any(w.lower() in t.lower() for w in args.words)] for c in classes]
    parts = [c[n:n + SIZE] for c in classes for n in range(0, len(c), SIZE)]
    if not parts and not broken:
        print("no test has that in its name" if args.words else f"no tests in {folder}")
        return 2
    failed, skipped = len(broken), 0
    with concurrent.futures.ThreadPoolExecutor(max(args.jobs, 1)) as pool:
        for done in concurrent.futures.as_completed([pool.submit(run, folder, p) for p in parts]):
            bad, left_out, text = done.result()
            failed, skipped = failed + bad, skipped + left_out
            if text:
                print(text, flush=True)
    print(f"{sum(map(len, parts))} tests, {failed} failed, {skipped} skipped, in {time.monotonic() - start:.0f} s ({args.jobs} at once)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
