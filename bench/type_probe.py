"""Run one private consumer against a clean copy of graded production files."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def validate_case(case):
    probe = case.get("type_probe")
    if not isinstance(probe, str) or not probe.strip() or type(case.get("type_fails")) is not bool:
        raise ValueError("Expected a non-empty type_probe and boolean type_fails")
    failures = case["expected"]["parent_failures"]
    if type(failures) is not int or failures < 0 or not (failures or case["type_fails"]):
        raise ValueError("Expected at least one failing parent check")


def _tool(key, directory=False):
    path = Path(os.environ.get(key, ""))
    if not path.is_absolute() or not (path.is_dir() if directory else path.is_file()):
        raise ValueError(f"{key} must point to an existing absolute path")
    return str(path)


def check_types(root, case):
    """Normalize compiler diagnostics to one pass/fail, rejecting setup errors."""
    validate_case(case)
    python = case["hidden"].endswith(".py")
    filename = "probe.py" if python else "probe.ts"
    with tempfile.TemporaryDirectory() as home:
        env = dict(PATH=os.environ["PATH"], HOME=home, TMPDIR=home, NO_COLOR="1",
                   PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONHASHSEED="0")
        if python:
            env.update(MYPYPATH="src", PYTHONPATH=_tool("PMAP_TRIAL_MYPY", directory=True))
            cmd = [sys.executable, "-m", "mypy", "--config-file=/dev/null", "--python-version", "3.12",
                   "--follow-imports=silent", "--ignore-missing-imports", "--no-incremental",
                   "--cache-dir=/dev/null", "--no-pretty", "--show-error-codes", filename]
        else:
            module, resolver = ("ESNext", "Bundler") if case.get("bundler") else ("NodeNext", "NodeNext")
            options = [] if case.get("check_declarations") else ["--skipLibCheck"]
            if case.get("bundler"):
                options.append("--allowImportingTsExtensions")
            if case.get("exact_optional"):
                options.append("--exactOptionalPropertyTypes")
            cmd = ["node", _tool("PMAP_TRIAL_TSC"), "--noEmit", "--strict", *options,
                   "--target", "ES2022", "--module", module, "--moduleResolution", resolver,
                   "--pretty", "false", filename]
        with (root / filename).open("x", encoding="utf-8") as probe:
            probe.write(case["type_probe"])
        result = subprocess.run(cmd, cwd=root, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=90)
    log = result.stdout
    if python:
        passed = "Success: no issues found in 1 source file" in log
        failed = (result.returncode == 1 and re.search(r"^probe\.py:\d+(:\d+)?: error: ", log, re.M)
                  and re.search(r"^Found \d+ errors? in \d+ files? \(checked 1 source file\)", log, re.M))
    else:
        passed = not log.strip()
        location = r"^.+\.[cm]?tsx?" if case.get("check_declarations") else r"^probe\.ts"
        failed = result.returncode in (1, 2) and re.search(location + r"\(\d+,\d+\): error TS\d+:", log, re.M)
    if result.returncode == 0 and passed:
        return 0, log
    if failed:
        return 1, log
    raise ValueError(f"Incomplete type check (exit {result.returncode}): {log[:400]}")
