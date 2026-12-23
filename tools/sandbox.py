"""A throwaway copy of the project to run its tests in. Standard library only.

`--strength` runs the tests against code that is broken on purpose, and `--quick` runs them against the code from before a fix. Neither
may touch the working tree, so both work in a copy in the system's temporary folder, which is deleted afterwards.
"""
from __future__ import annotations

import contextlib
import glob
import os
import shutil
import signal
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import results
from common import INTERNAL, walk_files


def project_files(project: Path) -> list[str]:
    """What belongs to the project: tracked and new files, without the ignored ones (without git: all but build and tool folders)."""
    try:
        p = subprocess.run(["git", "-C", str(project), "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True, timeout=60)
        listed = p.stdout.decode("utf-8", "replace").split("\0") if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        listed = None
    if listed is None:
        listed = list(walk_files(project))
    return sorted({f for f in listed if f and not f.startswith(f"{INTERNAL}/cache/") and (project / f).is_file()})


@contextlib.contextmanager
def copy_of(project: Path):
    """The path of a copy of the project's files."""
    with tempfile.TemporaryDirectory(prefix="tracespec-", ignore_cleanup_errors=True) as tmp:
        dest = Path(tmp).resolve() / project.name
        dest.mkdir()
        for rel in project_files(project):
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project / rel, dest / rel)
        yield dest


@contextlib.contextmanager
def scratch(rel: str, data: bytes):
    """A temporary folder that holds one file, at the given relative path."""
    with tempfile.TemporaryDirectory(prefix="tracespec-", ignore_cleanup_errors=True) as tmp:
        (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
        (Path(tmp) / rel).write_bytes(data)
        yield Path(tmp)


def _environment(project: Path, copy: Path, layout: dict) -> dict[str, str]:
    env = dict(os.environ, **{k: str(v) for k, v in layout["testEnv"].items()})
    roots = [str(copy)] + ([str(copy / "src")] if (copy / "src").is_dir() else [])
    # the copy comes first, so an editable install of the project does not win over it
    env["PYTHONPATH"] = os.pathsep.join(roots + [env["PYTHONPATH"].replace(str(project), str(copy))] if env.get("PYTHONPATH") else roots)
    env["PYTHONDONTWRITEBYTECODE"] = "1"         # two versions of a file in one second with one size: Python would reuse the old bytecode
    if (project / ".venv").is_dir():             # uv: use the project's environment as it is, and never sync it from the copy
        env.update(UV_PROJECT_ENVIRONMENT=str(project / ".venv"), UV_NO_SYNC="1")
    return env


def _command(project: Path, copy: Path, layout: dict, extra: list[str]) -> list[str]:
    cmd = [part.replace(str(project), str(copy)) for part in layout["testCmd"]]
    program = layout["testCmd"][0]
    if not (copy / program).is_file() and (project / program).is_file():     # a program inside the project that is not copied (.venv/bin/python)
        cmd[0] = str(project / program)
    return cmd + extra


def _stop(p: subprocess.Popen) -> None:
    """Stop a test run and everything it started (a runner such as `uv run` has the tests in a child process)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):
        p.wait(timeout=10)


def run_tests(project: Path, copy: Path, layout: dict, extra: list[str] | None = None,
              timeout: float = results.TIMEOUT) -> tuple[list[dict] | None, str]:
    """Run the test command in the copy: (cases, "") or (None, why there is no result)."""
    pattern = str(copy / layout["junit"])
    for old in glob.glob(pattern, recursive=True):
        os.remove(old)
    try:
        p = subprocess.Popen(_command(project, copy, layout, extra or []), cwd=copy, env=_environment(project, copy, layout),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=os.name != "nt")
    except OSError as e:
        return None, f"the test command could not start ({e})"
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _stop(p)
        return None, "timeout"
    files = [Path(f) for f in glob.glob(pattern, recursive=True)]
    if not files:
        return None, "no test report was written"
    try:
        return results.parse_junit(files), ""
    except ET.ParseError:
        return None, "the test report could not be read"
