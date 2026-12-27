"""Prepare and independently check the six real-fix pilot tasks.

Run in an isolated environment with trusted upstream clones. The evaluator
executes upstream tests and generated patches, with no Codex credentials needed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

if __package__:
    from .type_probe import check_types, validate_case
else:
    from type_probe import check_types, validate_case

TASKS = json.loads(Path(__file__).with_name("real_tasks.json").read_text(encoding="utf-8"))
COMPACT_TASKS = json.loads(Path(__file__).with_name("compact_tasks.json").read_text(encoding="utf-8"))
BATCH_TASKS = json.loads(Path(__file__).with_name("batch_tasks.json").read_text(encoding="utf-8"))
DIRECT_TASKS = json.loads(Path(__file__).with_name("direct_tasks.json").read_text(encoding="utf-8"))


def trial_tasks(compact=False, batch=False, direct=False):
    if direct:
        return DIRECT_TASKS
    return BATCH_TASKS if batch else COMPACT_TASKS if compact else TASKS


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def production(case, path):
    return (not path.startswith(("test/", "tests/", "node_modules/")) and not path.endswith((".test.js", ".test.ts"))
            and any(path.startswith(s + "/") or PurePosixPath("/" + path).match("/" + s) for s in case["source"]))


def upstream_paths(clones, case):
    """For retrospective diagnostics only. Never put this in the agent prompt."""
    repo = clones / case["project"].split("/")[-1]
    fix = case["fix"]
    paths = git(repo, "diff", "--name-only", fix + "^1", fix).decode().splitlines()
    return {path for path in paths if production(case, path)}


def prepare(clones, case, dest, *, fixed=False, hidden=False):
    """Export regular files only. Hold out the child test module until evaluation."""
    repo = clones / case["project"].split("/")[-1]
    fix = case["fix"]
    parent = fix + "^1"
    python = case["hidden"].endswith(".py")
    dest.mkdir(parents=True, exist_ok=False)
    paths = {}
    for entry in git(repo, "ls-tree", "-rz", parent).split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        p = os.fsdecode(name)
        if (meta.split()[0] not in (b"100644", b"100755") or ".." in Path(p).parts
                or Path(p).is_absolute() or "\n" in p):
            continue
        src = production(case, p)
        if not (src or p.startswith("tests/") or p.endswith(".test.ts") or p == "package.json"
                or p.endswith(".d.ts") or (p == "pyproject.toml" and repo.name == "click")):
            continue
        revision = fix if (src and fixed) or (p == case["hidden"] and hidden) else parent
        paths[p] = f"{revision}:{p}"
    if "smoke" in case:
        # Some projects require their own test runner. For these cases the
        # manifest contains two small, separate node:test programs instead.
        if case["public"] != ["tests/public.test.mjs"] or case["hidden"] != "tests/hidden.test.mjs":
            raise ValueError("Unexpected smoke test paths")
        for label in ("public", "hidden"):
            path = f"tests/{label}.test.mjs"
            if path in paths:
                raise ValueError(f"Smoke test would overwrite {path}")
        label = "hidden" if hidden else "public"
        (dest / "tests").mkdir()
        (dest / f"tests/{label}.test.mjs").write_text(case["smoke"][label], encoding="utf-8")
    elif case["hidden"] not in paths:
        raise ValueError("Held-out file must also exist in the parent revision")
    # Keep one process per snapshot instead of starting git for every file.
    requests = b"".join(os.fsencode(spec) + b"\n" for spec in paths.values())
    data = subprocess.check_output(["git", "-C", str(repo), "cat-file", "--batch"], input=requests)
    offset = 0
    for p in paths:
        end = data.index(b"\n", offset)
        header = data[offset:end].split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"Expected a file at {paths[p]}")
        offset = end + 1 + int(header[2])
        target = dest / p
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data[end + 1:offset])
        offset += 1
    if repo.name == "humanize":
        (dest / "src/humanize/_version.py").write_text('__version__ = "0.0.0"\n', encoding="utf-8")
    if case.get("node_modules") == "fake-timers":
        modules = Path(os.environ["PMAP_TRIAL_NODE_MODULES"])
        for package, version in (("@sinonjs/fake-timers", case.get("timer_version", "15.5.0")),
                                 ("@sinonjs/commons", "3.0.1"),
                                 ("type-detect", "4.0.8")):
            src = modules / package
            if json.loads((src / "package.json").read_text())["version"] != version:
                raise ValueError(f"Expected {package}@{version}")
            shutil.copytree(src, dest / "node_modules" / package)
    tests = [case["hidden"]] if hidden else case["public"]
    if python:
        command = ('PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 '
                   'PYTHONHASHSEED=0 ' + shlex.quote(sys.executable) +
                   ' -m pytest -q --tb=short -c /dev/null --rootdir=. -p no:cacheprovider ' +
                   shlex.join(tests))
    else:
        # With mocked nextTick, isolated Node workers may report only the
        # module name. Preserve individual failure IDs in the single-file check.
        isolation = "--test-isolation=none " if hidden and case.get("node_modules") == "fake-timers" else ""
        command = "node --test " + isolation + "--test-reporter=spec " + shlex.join(tests)
    (dest / "check").write_text("#!/bin/sh\nset -e\n" + command + "\n", encoding="utf-8")
    (dest / "check").chmod(0o755)


def check(root):
    with tempfile.TemporaryDirectory() as home:
        env = dict(PATH=os.environ["PATH"], HOME=home, TMPDIR=home, LC_ALL="en_US.UTF-8",
                   NO_COLOR="1", PYTHONNOUSERSITE="1")
        result = subprocess.run(["./check"], cwd=root, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=90)
    return result.returncode, result.stdout


def test_counts(status, log):
    """Reject empty, timed-out or uncollected suites instead of counting them as passing."""
    if status not in (0, 1):
        raise ValueError(f"Unexpected test runner exit {status}")
    if "ℹ tests " in log:
        counts = {k: int(v) for k, v in re.findall(r"^ℹ (\w+) (\d+)$", log, re.M)}
        passed, failed = counts["pass"], counts["fail"]
        if counts["tests"] != passed + failed:
            raise ValueError("Missing or incomplete Node test results")
    else:
        summary = log.strip().splitlines()[-1:] or [""]
        counts = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|errors?)\b", summary[0])}
        if counts.get("errors") or counts.get("error"):
            raise ValueError("Test execution error")
        passed, failed = counts.get("passed", 0), counts.get("failed", 0)
    if passed + failed == 0 or bool(status) != bool(failed):
        raise ValueError("Missing or inconsistent test results")
    return dict(passed=passed, failed=failed)


def failure_ids(log):
    """Match the named failures from both repeats, dropping timing and tracebacks."""
    if "ℹ tests " in log:
        log = log.partition("✖ failing tests:")[2]
        return sorted(re.findall(r"^✖ (.+) \([0-9.]+ms\)$", log, re.M))
    return sorted(line.split(" - ", 1)[0] for line in log.splitlines() if line.startswith("FAILED "))


def evaluate(clones, case, attempt=None, *, fixed=False):
    """Apply production files only to fresh parent copies with immutable test inputs."""
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        suites = ("public", "hidden", "types") if "type_probe" in case else ("public", "hidden")
        for label in suites:
            root = Path(tmp) / label
            prepare(clones, case, root, fixed=fixed, hidden=label != "public")
            if attempt is not None:
                for path in root.rglob("*"):
                    rel = path.relative_to(root)
                    if path.is_file() and production(case, rel.as_posix()):
                        other = attempt / rel
                        if (not other.is_file() or other.is_symlink()
                                or attempt.resolve() not in other.resolve().parents):
                            raise ValueError(f"Outside source {rel}")
                        shutil.copyfile(other, path)
            result[label] = check_types(root, case) if label == "types" else check(root)
    return result


def controls(clones, output, cases):
    """Require the same failure set twice and reject incomplete public or held-out suites."""
    output.mkdir(parents=True, exist_ok=True)
    for case in cases:
        failures = None
        if "type_probe" in case:
            validate_case(case)
        elif not case["expected"]["parent_failures"]:
            raise ValueError("A parent regression is required")
        for side in ("parent", "fixed"):
            for trial in (1, 2):
                checks = evaluate(clones, case, fixed=side == "fixed")
                if "type_probe" in case and set(checks) != {"public", "hidden", "types"}:
                    raise ValueError("Incomplete typed controls")
                for suite, (status, log) in checks.items():
                    name = f"{case['task']}-{side}-{trial}-{suite}"
                    (output / (name + ".log")).write_text(log, encoding="utf-8")
                    if suite == "types":
                        if status != int(side == "parent" and case["type_fails"]):
                            raise SystemExit(f"Unexpected result for {name}. Inspect the log.")
                        print(name, status, flush=True)
                        continue
                    counts = test_counts(status, log)
                    total = counts["passed"] + counts["failed"]
                    if total != case["expected"][suite]:
                        raise SystemExit(f"Test count changed in {name}")
                    if status:
                        ids = failure_ids(log)
                        if (len(ids) != counts["failed"] or len(ids) != case["expected"]["parent_failures"]
                                or (failures is not None and failures != ids)):
                            raise SystemExit(f"Inconsistent test failures in {name}")
                        failures = ids
                    print(name, status, counts, flush=True)
                    if status != int(side == "parent" and suite == "hidden" and case["expected"]["parent_failures"] > 0):
                        raise SystemExit(f"Unexpected result for {name}. Inspect the log.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("output", type=Path)
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--compact", action="store_true", help="Use the compact workflow pilot tasks")
    trial.add_argument("--batch", action="store_true", help="Use the batched workflow pilot tasks")
    trial.add_argument("--direct", action="store_true", help="Use the direct source context pilot tasks")
    args = parser.parse_args()
    cases = trial_tasks(args.compact, args.batch, args.direct)
    controls(args.clones, args.output, cases)
