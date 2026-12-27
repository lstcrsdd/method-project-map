"""Measure the text of the JS/TS priority lists, separately from agent usage.

Run after the two pinned replays in reports/context-cost.md. Only the standalone
measurement command needs tiktoken. The scanner and tests do not import it.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

SAMPLES = ("state-valibot", "state-nano", "state-final")


def read_replay(directory: Path, manifest: list[dict]) -> dict:
    """Reject partial, duplicated or differently labelled replays."""
    expected = {c["commit"]: c for c in manifest if c["sample"] in SAMPLES}
    rows = {}
    for sample in SAMPLES:
        report = json.loads((directory / (sample + ".json")).read_text(encoding="utf-8"))
        if report["excluded"]:
            raise ValueError(f"{sample} excluded changes")
        for row in report["rows"]:
            revision = row["commit"]
            case = expected.get(revision)
            if revision in rows or not case or row["sample"] != sample or case["sample"] != sample:
                raise ValueError(f"Unexpected or duplicate revision {revision}")
            measured = {p: n for p, n in case["tests"].items() if n is not None}
            if row["project"] != case["project"] or row["tests"] != measured:
                raise ValueError(f"Different project or test labels at {revision}")
            if len(set(row["hybrid"])) != len(row["hybrid"]):
                raise ValueError(f"Duplicate path at {revision}")
            rows[revision] = row
    if rows.keys() != expected.keys():
        raise ValueError(f"Missing revisions in {directory}")
    return rows


def compare(before: Path, after: Path, manifest: list[dict], count) -> list[dict]:
    baseline = read_replay(before, manifest)
    current = read_replay(after, manifest)
    result = []
    for revision, old in baseline.items():
        new = current[revision]
        if old["parent"] != new["parent"] or old["inputs"] != new["inputs"]:
            raise ValueError(f"Different production inputs at {revision}")
        tests = old["tests"]
        record = dict(project=old["project"], commit=revision, cases=sum(tests.values()))
        for side, row in (("before", old), ("after", new)):
            paths = row["hybrid"]
            # One stdout payload per review. Include the final LF, omit stderr.
            record[f"paths_{side}"] = len(paths)
            record[f"tokens_{side}"] = count("".join(path + "\n" for path in paths))
            record[f"reached_{side}"] = sum(tests.get(p, 0) for p in paths)
        result.append(record)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        import tiktoken
    except ImportError:
        parser.error("Install tiktoken in the benchmark environment. See bench/reports/context-cost.md")
    encoding = tiktoken.get_encoding("o200k_base")
    cases = json.loads(Path(__file__).with_name("impact-state.json").read_text(encoding="utf-8"))
    rows = compare(args.before, args.after, cases, lambda text: len(encoding.encode_ordinary(text)))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
