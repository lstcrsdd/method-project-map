"""Run an explicit command locally and trim test-runner progress from its output."""

from __future__ import annotations

import re
import subprocess
import sys


_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_PYTEST = re.compile(r"^=*\s*\d+ (?:failed|passed|errors?|skipped|xfailed|xpassed)\b.*\bin \d+(?:\.\d+)?s")
_PROGRESS = re.compile(r"^[.FsExX]+\s*\[\s*\d+%\]$")
_HINT = "… output truncated. Run the command directly for full output."
_WINDOW = 128 * 1024


def _validate(max_chars: int) -> None:
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError("max_chars must be a positive integer")


def compact_output(text: str, status: int, max_chars: int = 2000) -> str:
    """Keep the exit status, summaries and failure names ahead of bounded diagnostics."""
    _validate(max_chars)
    lines = [s.rstrip() for s in _ANSI.sub("", text).splitlines() if s.strip()]
    summary = []
    failures = []
    details = []
    node = any(re.fullmatch(r"ℹ tests \d+", s) for s in lines)
    pytest = any(_PYTEST.match(s) for s in lines)
    for line in lines:
        if node and re.match(r"^ℹ (?:tests|suites|pass|fail|cancelled|skipped|todo|duration_ms) ", line):
            summary.append(line)
        elif pytest and _PYTEST.match(line):
            summary.append(line)
        elif pytest and line.startswith(("FAILED ", "ERROR ")):
            failures.append(line)
        elif node and line.lstrip().startswith("✖ "):
            failures.append(line.strip())
        elif pytest and _PROGRESS.fullmatch(line):
            continue
        elif node and line.lstrip().startswith(("▶ ", "✔ ")):
            continue
        else:
            details.append(line)
    # Never infer a pass from output text, including summaries of nested suites.
    header = f"exit {status}" if status >= 0 else f"signal {-status}"
    report = "\n".join([header, *summary, *dict.fromkeys(failures), *details]) + "\n"
    if len(report) <= max_chars:
        return report
    marker = "\n" + _HINT + "\n"
    if max_chars < len(marker) + len(header):
        return (header + "\n" + _HINT + "\n")[:max_chars]
    room = max_chars - len(marker)
    # Retain the tail as well for unknown runners and errors near the end.
    tail = min(room // 3, room - len(header))
    return report[:room - tail] + marker + (report[-tail:] if tail else "")


def _capture(stream) -> str:
    """Keep at most two windows of bytes, even for a long line or a verbose suite."""
    first = stream.read(_WINDOW)
    last = bytearray()
    omitted = False
    while True:
        chunk = stream.read(32768)
        if not chunk:
            break
        last.extend(chunk)
        if len(last) > _WINDOW:
            del last[:-_WINDOW]
            omitted = True
    marker = ("\n" + _HINT + "\n").encode() if omitted else b""
    return (first + marker + last).decode("utf-8", errors="replace")


def run_tests(command: list[str], max_chars: int = 2000) -> int:
    """Forward arguments without a shell. Return a shell-compatible exit code."""
    _validate(max_chars)
    if not command:
        raise ValueError("a test command is required")
    try:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as exc:
        print(f"pmap run-tests: {exc}", file=sys.stderr)
        return 127 if isinstance(exc, FileNotFoundError) else 126
    with proc:
        text = _capture(proc.stdout)
        status = proc.wait()
    print(compact_output(text, status, max_chars), end="")
    return status if status >= 0 else 128 - status
