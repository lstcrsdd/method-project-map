"""Post-hoc text size check on the six parent trees. Does not launch agents."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

if __package__:
    from .real_fixes import TASKS, prepare, upstream_paths
else:
    from real_fixes import TASKS, prepare, upstream_paths


def listed_files(overview):
    """Read the directory and module headings of the pinned pmap 0.17 text."""
    prefix = Path()
    for line in overview.splitlines():
        if line.startswith("## "):
            prefix = Path(line.split()[1])
        elif line.startswith("- "):
            yield (prefix / line.split()[1]).as_posix()


def measure(case, clones, pmap, count):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "project"
        prepare(clones, case, folder)

        def ask(*args):
            return subprocess.check_output([pmap, *args], cwd=folder, text=True)

        texts = {n: ask("context", ".", "--max-chars", str(n)) for n in (8000, 2000, 1000)}
        if case["group"] == "named":
            name = case["prompt"].split()[0].split(".")[-1]
            lookup = ask("find", name)
    # Consult the upstream change only after all of the queries have run.
    changed = upstream_paths(clones, case)
    if not changed:
        raise ValueError(f"No source change in {fix}")
    result = {"task": case["task"]}
    for n, text in texts.items():
        result[str(n)] = dict(tokens=count(text), visible=changed.issubset(listed_files(text)))
    if case["group"] == "named":
        result["find"] = dict(tokens=count(lookup), visible=all(p in lookup for p in changed))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("pmap", type=Path)
    args = parser.parse_args()
    try:
        import tiktoken
    except ImportError:
        parser.error("Install tiktoken in the benchmark environment to count overview text.")
    enc = tiktoken.get_encoding("o200k_base")
    rows = [measure(c, args.clones, args.pmap.absolute(), lambda s: len(enc.encode_ordinary(s)))
            for c in TASKS]
    print(json.dumps(rows, indent=2))
