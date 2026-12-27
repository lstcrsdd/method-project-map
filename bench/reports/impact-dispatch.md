# Hybrid ranking on four new repositories

**Git reviews now default to hybrid ranking.** On 48 new comparisons the shortlist reached all 37 files with reproduced failures in 333 suggestions. File mode needed 561. The 41% reduction is relative to file mode. The predictions of 0.13.0 and 0.14.0 were identical on these projects. This sample checks the overall ranking, while the evidence for the new `usage_hint` comes from Click and Jinja.

Use `pmap impact --tests-only` for priority tests and `pmap impact --tests-only --include-additional` to see the reserve as well. If a script expects the previous file list, use `pmap impact --files --tests-only`. Explicit file paths keep their file-based behavior. Use `hybrid: false` in MCP or `review(..., hybrid=False)` in Python. With Git changes, JSON now separates `test_candidates` and `additional_tests`.

## Independent results

We [froze the ranking](https://github.com/lstcrsdd/method-project-map/commit/9b11cbaba7d2b6c8a13bf7b89ec5da715bd178d4) before comparing the predictions with test outcomes. Each repository contributed 12 changes. Across the four projects 36 changes produced at least one repeated failure. The shortlist included every observed failing file for each of those 36 changes.

| Project | Scored files | Failing files reached | Failing cases reached | Hybrid suggestions | File suggestions |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Marshmallow](https://github.com/marshmallow-code/marshmallow/commit/020756edf239727e62c210e7f8d470c5e4efa51f) | 144 | 10 / 10 | 33 / 33 | 103 | 180 |
| [structlog](https://github.com/hynek/structlog/commit/0eef50d9dc1bead60be9dba02dc0caa6788c2d9f) | 191 | 6 / 6 | 60 / 60 | 132 | 201 |
| [platformdirs](https://github.com/tox-dev/platformdirs/commit/67b79290b3134c3e8f31a92f0847938c0289f127) | 96 | 11 / 11 | 56 / 56 | 54 | 108 |
| [Humanize](https://github.com/python-humanize/humanize/commit/318888db38ac12e5aaf3144546a11b8ebe60555d) | 60 | 10 / 10 | 48 / 48 | 44 | 72 |
| Total | 491 | 37 / 37 | 197 / 197 | 333 | 561 |

The linked examples cover invalid timestamp input, logger methods, a missing temporary directory and formatting long time intervals. The tool recommends files. Individual test IDs within them include parameter variants. All counts are per revision.

| Mode at depth two | Suggestions | Failing files | Failing IDs | Changes with every failing file | Checked without reproduced failure | Unmeasured suggestions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Files | 561 | 37 | 197 | 36 / 36 | 398 | 126 |
| Symbols | 91 | 24 | 123 | 23 / 36 | 52 | 15 |
| Hybrid, both versions | 333 | 37 | 197 | 36 / 36 | 253 | 43 |
| Priority plus reserve | 561 | 37 | 197 | 36 / 36 | 398 | 126 |

The 228 fewer suggestions included 145 checked files without a reproduced failure and 83 unmeasured paths. A passing run cannot establish that a test is unnecessary. The four reports for each comparison yielded 68,508 stable passes, 993 stable skips or expected failures and 197 repeated failures followed by passes. One of 492 file comparisons was excluded. In [structlog ba1a1785](https://github.com/hynek/structlog/commit/ba1a17857a9634ec790370aa09effabbcab3e067), a test module could not load against the parent because it referenced the new `CallsiteParameter.QUAL_MODULE`. Other measured files from that change remain in the totals.

These results apply to the selected Python projects and environments. A broader [283-change replay](impact-external.md) across eight repositories reached 527 co-edited tests in 4,237 suggestions, compared with 527 in 4,234 for the previous shortlist. File mode reached 543 in 6,471. Co-edits measure overlap with test edits only. Some relevant tests can still land in the reserve. Keep the full suite for final validation.

## Why the two tests stayed in reserve

A class call alone does not tell us which method a test will exercise. [Hybrid ranking](../../pmap/hybrid.py) now checks whether a method of that class directly calls a changed declaration. To receive a `usage_hint`, an existing candidate must also satisfy both conditions below.

1. A Python test function or method calls the class or a matching factory. For a factory, the name must match the class after splitting identifiers, and the signature must contain a parameter annotated with `type[Class]` or `Type[Class]`. The class must be in the same file or imported directly from its module.
2. The test class matches `Test<Class>`, or the test name and the calling method share at least two distinct words of four or more characters, excluding `test`.

The test call, factory import and call to the changed declaration must fit the file-crossing depth. Evidence comes from resolved runtime links. The possibility that an instance uses a particular method is a ranking hint only. The graph and `--symbols` results stay unchanged.

- [Click 8c95c73b](https://github.com/pallets/click/commit/8c95c73bd5ef89eac638f85f1904a104ba4b1a32) changed `Option.get_default`. Three cases in `test_termui.py` exercise a boolean flag through a decorator and a command invocation. The parent test already called `click.option`, whose `cls` parameter accepts `type[Option]`. The test name `test_flag_value_prompt` shares “prompt” and “value” with `Option.prompt_for_value`, which calls the changed method.
- [Jinja c074fd5e](https://github.com/pallets/jinja/commit/c074fd5ecb7af70b2f864c9ef545fffd38dc203b) changed `object_type_repr`. The failing case reached it through the `Undefined._undefined_message` property. Other tests in `TestUndefined` already constructed `Undefined` in the parent revision. This made it possible to promote `test_api.py` before seeing the new test.

We repeated both comparisons and the one other promotion in the [38-change development set](impact-validation.md). [Click 5850ef97](https://github.com/pallets/click/commit/5850ef97230f84c74d0234ab0f30f23b398a6eee) added a recommendation for `test_termui.py` without a reproduced failure there. The three promotions raised the shortlist from 410 to 413 paths. It now covers 30 of 30 failing files, 432 of 432 IDs and all failing files in 25 of 25 affected changes, up from 23 complete changes. The [older 32 comparisons](impact-failures.md) stayed at 290 suggestions and 169 of 169 IDs. These samples informed development and are excluded from the new comparison.

## Reproduce the external comparison

The [manifest](../impact-dispatch.json) contains the file labels and exact commits. For each repository we considered the first 240 first-parent comparisons from the pinned revision and kept the first 12 that modified an existing `src/**/*.py` and an existing `tests/**/test_*.py`, including top-level files. We skipped changes that added or deleted files in `src/`. Eligibility does not depend on map coverage or test outcomes.

Run the following from the project root using Git and Python 3.9+. Only the static map is evaluated. This step does not run code from other projects.

```bash
python3 - <<'PYTHON'
import subprocess
from pathlib import Path

heads = {
    "marshmallow-code/marshmallow": "3af05df9846b2727047b40b90df4c7e4e0b01095",
    "hynek/structlog": "3403c4e52671e1945ba2cd354f5b69589c17ef38",
    "tox-dev/platformdirs": "17cc55352f7b0392be5ef000e87e70afb51692fb",
    "python-humanize/humanize": "5455ef847853c62582bcb03092e85b042ab45ad8",
}
for project, head in heads.items():
    repo = Path("bench/results/clones") / project.split("/")[1]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "fetch", "--no-tags", "--depth=300",
                    f"https://github.com/{project}.git", head], check=True)
PYTHON
python3 bench/impact_failures.py bench/results/clones --sample external > external.json
```

For the baseline use the same scorer with `pmap/` from [0.13.0](https://github.com/lstcrsdd/method-project-map/tree/4a6a67905f9b35c698589ffd5b84fce9dc3871ad) in a separate checkout. Use `--sample recheck` with the [Click and Jinja clones](impact-validation.md#reproduce-the-results) for the three promotions. The new `all_failing_files_reached` counter counts a change only when at least one measured file failed and all such files were selected. This avoids giving extra credit for hundreds of parameter cases in one file.

## How we collected the labels

We ran reviewed upstream tests in temporary directories, using the child tests with the parent and child source trees, twice per side. Each run used a new process and an isolated home and temporary directory. Prediction used only modified Python sources and the parent's tests. A file counts as reached if its path was selected. A case counts as a reproduced failure only if the same ID failed before and passed after both times. New expectations and bug fixes both qualify. Skips and collection errors cannot count as passing evidence.

For the external group we used macOS, Python 3.14.8 and pytest 9.0.2 with `PYTHONPATH=src`, `PYTHONHASHSEED=0`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `python -m pytest -q -c /dev/null --rootdir=. -p no:cacheprovider --continue-on-collection-errors --junitxml=report.xml` with the paths from the manifest.

- Marshmallow used simplejson 4.3.0. Two parameter IDs contained the current time. We repeated all runs with time-machine 3.6.0 fixed to 2026-03-20 12:00 UTC only during pytest collection. Test execution used the real clock. Mypy fixtures were excluded.
- structlog used pytest-asyncio 1.5.0 in auto mode and time-machine 3.6.0, loaded explicitly. We supplied distribution metadata from the child's project configuration and a fixed version of 0.0.0 on both sides. The optional Twisted file was excluded.
- platformdirs used appdirs 1.4.4 and pytest-mock 3.17.0, loaded with `-p pytest_mock.plugin`. We excluded the plugin and test-isolation suites and supplied the same generated version module (0.0.0) on both sides.
- Humanize used freezegun 1.5.5, a fixed generated version of 0.0.0 and GNU gettext. We compiled the child's translation catalogs with `msgfmt` for both sides, included the child's translation update script where required and excluded benchmarks.
- For the three development rechecks we used the [earlier test environments](impact-validation.md#test-environments) with just the promoted file for each commit.

To verify the recorded labels from extracted JUnit reports use `python3 bench/verify_failures.py REPORTS --manifest bench/impact-dispatch.json`. Supply four files per full commit ID as described in the [report format](impact-validation.md#test-environments). The [verifier](../verify_failures.py) rejects mismatched test identities and incomplete comparisons.
