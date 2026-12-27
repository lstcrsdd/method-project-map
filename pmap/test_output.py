"""Run an explicit command locally and trim test-runner progress from its output."""

from __future__ import annotations

import os
import re
import subprocess
import sys


_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_PYTEST = re.compile(r"^=*\s*\d+ (?:failed|passed|errors?|skipped|xfailed|xpassed)\b.*\bin \d+(?:\.\d+)?s")
_PROGRESS = re.compile(r"^[.FsExX]+\s*\[\s*\d+%\]$")
_HINT = "… output truncated. Run the command directly for full output."
_LOG_HINT = "… output truncated. See the requested log."
_WINDOW = 128 * 1024


def _validate(max_chars: int) -> None:
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError("max_chars must be a positive integer")


def compact_output(text: str, status: int, max_chars: int = 2000, *, logged: bool = False) -> str:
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
    priority = "\n".join([header, *summary, *dict.fromkeys(failures)])
    report = "\n".join([priority, *details]) + "\n"
    if len(report) <= max_chars:
        return report
    marker = "\n" + (_LOG_HINT if logged else _HINT) + "\n"
    if max_chars < len(marker) + len(header):
        return (header + marker)[:max_chars]
    room = max_chars - len(marker)
    # Don't sacrifice failure IDs for a traceback tail. Fall back to the
    # pytest node IDs alone if the accompanying explanations are too long.
    if pytest and len(priority) > room and failures:
        names = [s.partition(" - ")[0] for s in failures]
        priority = "\n".join([header, *summary, *dict.fromkeys(names)])
        report = "\n".join([priority, *details, *failures]) + "\n"
    tail = min(room // 3, max(0, room - len(priority)))
    return report[:room - tail] + marker + (report[-tail:] if tail else "")


def _capture(stream, *, logged=False) -> str:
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
    marker = ("\n" + (_LOG_HINT if logged else _HINT) + "\n").encode() if omitted else b""
    return (first + marker + last).decode("utf-8", errors="replace")


def run_tests(command: list[str], max_chars: int = 2000, *, log: str | None = None) -> int:
    """Forward arguments without a shell. Return a shell-compatible exit code."""
    _validate(max_chars)
    if not command:
        raise ValueError("a test command is required")
    output = None
    if log is not None:
        try:
            output = open(log, "x+b", opener=lambda path, flags: os.open(path, flags, 0o600))
        except OSError as exc:
            print(f"pmap run-tests: cannot create log: {exc}", file=sys.stderr)
            return 2
    try:
        try:
            proc = subprocess.Popen(command, stdout=output or subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as exc:
            print(f"pmap run-tests: {exc}", file=sys.stderr)
            return 127 if isinstance(exc, FileNotFoundError) else 126
        with proc:
            if output is not None:
                status = proc.wait()
                output.seek(0)
                text = _capture(output, logged=True)
            else:
                text = _capture(proc.stdout)
                status = proc.wait()
    finally:
        if output is not None:
            output.close()
    print(compact_output(text, status, max_chars, logged=log is not None), end="")
    return status if status >= 0 else 128 - status
