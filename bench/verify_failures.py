"""Verify the frozen impact labels from two paired runs of pytest, AVA, Vitest or node:test.

Only reads local reports. No checkout, dependency installation or code execution.
"""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path


def junit(report: Path, paths: list[str]) -> dict:
    """Read pytest's JUnit XML, preserving class names and parameter IDs."""
    result = {}
    modules = {p[:-3].replace("/", "."): p for p in paths}
    for case in ET.parse(report).iter("testcase"):
        cls = case.get("classname", "")
        name = case.attrib["name"]
        identity = cls or name  # pytest collection errors have an empty classname
        candidates = [p for mod, p in modules.items() if identity == mod or identity.startswith(mod + ".")]
        if len(candidates) != 1:
            raise ValueError(f"{report}: cannot assign {identity} to a test file")
        key = (candidates[0], cls, name)
        if key in result:
            raise ValueError(f"{report}: duplicate test {key}")
        result[key] = next((tag for tag in ("error", "skipped", "failure")
                            if case.find(tag) is not None), "pass")
    return result


def tap(report: Path, paths: list[str]) -> dict:
    """Read AVA 6 --tap output from Ky. Reject incomplete or ambiguous runs."""
    text = report.read_text(encoding="utf-8")
    result = {}
    for status, title in re.findall(r"^(not ok|ok) [0-9]+ - (.+)$", text, re.MULTILINE):
        path = paths[0]
        if len(paths) > 1:
            stem, sep, title = title.partition(" › ")
            path = f"test/{stem}.ts"
            if not sep or path not in paths:
                raise ValueError(f"{report}: unknown suite {stem}")
        key = (path, "", title)
        if key in result or re.search(r"#\s*(SKIP|TODO)\b", title, re.IGNORECASE):
            raise ValueError(f"{report}: duplicate or unsupported result {key}")
        result[key] = "pass" if status == "ok" else "failure"
    for label, count in (("tests", len(result)), ("fail", list(result.values()).count("failure"))):
        if not re.search(rf"^# {label} {count}$", text, re.MULTILINE):
            raise ValueError(f"{report}: inconsistent TAP {label} count")
    return result


def js_report(report: Path, paths: list[str]) -> dict:
    """Read Vitest-shaped JSON with repository-relative file names."""
    suites = {}
    for suite in json.loads(report.read_text(encoding="utf-8"))["testResults"]:
        path = suite["name"]
        if path in suites:
            raise ValueError(f"{report}: duplicate suite {path}")
        cases = defaultdict(Counter)
        for case in suite["assertionResults"]:
            name, status = case["fullName"], case["status"]
            if not name or status not in {"passed", "failed", "skipped", "pending", "todo"}:
                raise ValueError(f"{report}: unsupported assertion in {path}")
            cases[name][status] += 1
        suites[path] = cases
    if set(suites) != set(paths):
        raise ValueError(f"{report}: test files differ from manifest")
    return suites


def js_count(runs: list[dict]) -> int | None:
    """Require matching identities, repeatable outcomes and a passing fixed version."""
    if not runs[0] or runs[0] != runs[2] or runs[1] != runs[3]:
        return None
    before, after = runs[:2]
    if before.keys() != after.keys():
        return None
    tested = failures = 0
    for name, old in before.items():
        new = after[name]
        # Some parameterized tests reuse a title. Equal groups of passes
        # are harmless, but never guess which instance failed.
        if old == {"failed": 1} and new == {"passed": 1}:
            failures += 1
        elif old != new or new["failed"]:
            return None
        tested += new["passed"]
    return failures if tested else None


def confirmed(directory: Path, paths: list[str]) -> dict:
    """A positive label requires the same failing ID to pass after both times."""
    if (directory / "1-before.json").is_file():
        reports = [js_report(directory / f"{n}-{side}.json", paths)
                   for n in (1, 2) for side in ("before", "after")]
        return {p: js_count([r[p] for r in reports]) for p in paths}
    reader, suffix = (tap, "tap") if paths[0].endswith(".ts") else (junit, "xml")
    runs = [reader(directory / f"{n}-{side}.{suffix}", paths)
            for n in (1, 2) for side in ("before", "after")]
    labels = {}
    for path in paths:
        sets = [{k for k in run if k[0] == path} for run in runs]
        if any(not ids for ids in sets):
            raise ValueError(f"{directory}: missing results for {path}")
        if any(run[key] == "error" for run, ids in zip(runs, sets) for key in ids):
            labels[path] = None
            continue
        if not all(ids == sets[0] for ids in sets):
            raise ValueError(f"{directory}: test identities differ for {path}")
        labels[path] = sum([run[key] for run in runs] == ["failure", "pass", "failure", "pass"]
                           for key in sets[0])
    return labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Reports grouped by full commit ID")
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("impact-failures.json"),
                        help="Expected outcomes, e.g. bench/impact-validation.json")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    for entry in manifest:
        folder = args.directory / entry["commit"]
        observed = confirmed(folder, list(entry["tests"]))
        if observed != entry["tests"]:
            raise SystemExit(f"{folder}: expected {entry['tests']}, got {observed}")
    print(f"Verified {len(manifest)} paired experiments")
