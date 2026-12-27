# Should hybrid impact become the default?

This report records version 0.11.0. Use its [pinned code](https://github.com/lstcrsdd/method-project-map/tree/864f098539ca0ecd370e035c08a39925789a3e8b) to reproduce the original counts. For 0.12.0 see the [paired test runs and updated replay](impact-failures.md).

**Keep file mode as the default.** On 123 held-out changes the hybrid priority list suggested 1,820 files instead of 2,933, a 38% reduction. It put 16 of the file mode’s 211 co-edited tests into reserve across nine changes. The two tiers together preserved every file candidate in all 283 changes.

Use `pmap impact --hybrid --tests-only` for a starting point. Add `--include-additional` to print the rest in the same run. A shorter list can help order a run. It cannot certify which tests are safe to skip.

## Decision rule

Before looking at the results, we required at least 60 qualifying changes across at least four external projects, at least 20% fewer suggestions in aggregate, and **zero** co-edited paths found by file mode and dropped from the shortlist. The comparison pairs paths within each change. Gains elsewhere cannot offset a loss. The first two conditions passed. The third failed.

## Held-out results

The links point to the exact starting revisions. Each hit is a path modified by the same commit, counted once per change. Both modes use depth two.

| Repository | Changes | Test edits | File suggestions | Hybrid suggestions | File hits | Hybrid hits | Moved to reserve |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [pallets/click](https://github.com/pallets/click/tree/fb0a8e1a6283e5267478120a6cc0a01909fff3b0) | 20 | 45 | 605 | 307 | 40 | 39 | 1 |
| [pallets/flask](https://github.com/pallets/flask/tree/49943b5a94413a530761350f04e896f76e8d620e) | 20 | 36 | 658 | 444 | 35 | 32 | 3 |
| [python-attrs/attrs](https://github.com/python-attrs/attrs/tree/bc28ba9b990378ae74de9243aba5adcad562f9f7) | 9 | 11 | 225 | 86 | 11 | 11 | 0 |
| [encode/httpx](https://github.com/encode/httpx/tree/e347fb5e93b91f7cf63a575f595f33db8d90fe20) | 20 | 36 | 505 | 267 | 36 | 36 | 0 |
| [psf/requests](https://github.com/psf/requests/tree/411597aec6a58dd07c89e27edfd3c092fc5a9cb8) | 1 | 1 | 4 | 4 | 1 | 1 | 0 |
| [pallets/jinja](https://github.com/pallets/jinja/tree/b09c8735acaa4c2672efd24a254c417c161c0ded) | 20 | 35 | 398 | 259 | 34 | 31 | 3 |
| [sindresorhus/ky](https://github.com/sindresorhus/ky/tree/1feef4d0774c3704a5bf1e36f3c9f4e10367b72a) | 20 | 57 | 535 | 450 | 53 | 44 | 9 |
| [expressjs/express](https://github.com/expressjs/express/tree/43fca52d28a422c8be48fd489cbd4f2d6152bab6) | 13 | 130 | 3 | 3 | 1 | 1 | 0 |
| **Total** | **123** | **351** | **2,933** | **1,820** | **211** | **195** | **16** |

Symbol mode alone returned 419 suggestions with 69 hits. Version 0.10.0's hybrid mode found 187 hits in 1,712 suggestions on these same commits. The updated ranking recovered eight co-edits for 108 more suggestions. Both versions’ file mode found 211. Ky accounts for nine of the 16 remaining losses.

The low absolute hit rate on Express matters. Tests often import a package root that forwards to a library which imports the changed module. Three steps exceed the default depth. In a separate depth-three run on the **development** sample for Express, hits rose from 34 to 79 of 88, while suggestions rose from 76 to 1,283. Both modes returned the same paths. This supports a depth hint when the list is empty. The scanner follows literal root `require` calls using a subset of [Node’s directory resolution rules](https://nodejs.org/api/modules.html#all-together) and records direct `module.exports = require(...)` dependencies.

## Development sample

We first took the 20 most recent eligible changes per repository to inspect where the shortlist lost co-edited files. Version 0.10.0 returned 2,399 suggestions with 280 hits, compared with 3,469 and 301 for file mode. We then added a separate search for the nearest chains of calls or inheritance, promotion by matching names within the linked candidates, and the CommonJS fixes. The updated scanner changed the file baseline, too.

| 0.11.0, depth two | Changes | Test edits | File suggestions | Hybrid suggestions | File hits | Hybrid hits | Moved to reserve |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 160 | 410 | 3,538 | 2,563 | 332 | 317 | 15 |
| Held out | 123 | 351 | 2,933 | 1,820 | 211 | 195 | 16 |
| Combined | 283 | 761 | 6,471 | 4,383 | 543 | 512 | 31 |

## How to reproduce

Use Python 3.9+ with Git and the JS and TS grammars installed. The recorded run used Python 3.14. The [manifest](../impact-projects.json) pins revisions, source directories, test directories and extensions. Run from the Method Project Map checkout. The following setup downloads public Git objects into a fresh directory without checking out or running the target projects.

```bash
python3 -m pip install '.[langs]'
python3 - <<'PYTHON'
import json
import subprocess
from pathlib import Path

for repo, config in json.loads(Path("bench/impact-projects.json").read_text()).items():
    dest = Path("bench/results/clones") / repo.split("/")[1]
    subprocess.run(["git", "init", "-q", str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "fetch", "--no-tags", "--depth=250",
                    f"https://github.com/{repo}.git", config["rev"]], check=True)
PYTHON

python3 bench/impact_external.py bench/results/clones --jobs 4 > development.json
python3 bench/impact_external.py bench/results/clones --jobs 4 --offset 20 > held-out.json
python3 bench/impact_external.py bench/results/clones --jobs 4 --count 40 > combined.json
python3 bench/impact_external.py bench/results/clones --project expressjs/express --depth 3 > express.json
```

The [runner](../impact_external.py) inspects up to 240 first-parent changes per project. It requires a modified existing production file and an existing test path modified in the same change. The first 20 eligible changes per repository form the development sample. The next 20, or all remaining eligible changes if fewer, form the holdout. The holdout is disjoint by commit, but uses the same repositories and older history. No random split is involved.

For each pair the scanner reads regular blobs from the parent, replacing only the selected production files with their new versions. Test files, manifests and other files stay at their parent contents. Both sides of the production patch select changed declarations. Test edits enter only when scoring the output. The working tree and index of each clone are irrelevant. The runner checks for missing or duplicate candidates across tiers and reports scan gaps. No selected production path was unmapped and no scan error or missing grammar was recorded.

Only modified paths count. This excludes additions, deletions and pure moves. Python targets use the `test_*.py` convention under the configured test root. JS and TS targets use the configured test directory and extension, so helpers can count too. Candidate counts include every path suggested by the CLI’s test conventions. Neither the file layout nor a co-edit proves runtime relevance. Untouched tests may fail, and test edits may be unrelated to the production edit. No code or test from the external repositories was executed.
