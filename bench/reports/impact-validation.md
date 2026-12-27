# Hybrid test selection on 38 new changes

This report records [0.13.0](https://github.com/lstcrsdd/method-project-map/tree/4a6a67905f9b35c698589ffd5b84fce9dc3871ad). See the [0.14.0 follow-up](impact-dispatch.md) for the Click and Jinja cases and the new repository sample.

Version 0.13.0 kept the same 28 of 30 failing files in priority as 0.12.0, with 410 suggestions instead of 471. The two remaining files are in the reserve. File mode remains the default. To run the shortlist first and still see all candidates, use `pmap impact --hybrid --tests-only --include-additional`.

## What changed in Packaging

In [Packaging 1eb66ee0](https://github.com/pypa/packaging/commit/1eb66ee0a5259a2f6ffb23735bf9a6757abc1e7b), a direct test of `process_python_str` in `test_markers.py` suppressed file fallback. On the old source, serializing metadata with a backslash in a dependency marker also failed to raise the expected exception. The earlier shortlist missed `test_metadata.py`.

The [new ranking](../../pmap/hybrid.py) follows specific callers back through the parser's local helpers to `parse_requirement`, then to `Requirement.__init__` in `requirements.py`. A class call in the parent revision of `test_metadata.py` makes this a two-file-crossing path. The file already contained that call in a **different test**. The map could therefore rank the file before seeing its new test. A Python initializer is a hint about construction. The scanner records no extra edge and symbol mode keeps its usual depth.

The new shortlist for this commit grew from one file to seven. We ran all seven against both revisions twice. Four marker cases and one metadata case failed on the parent and passed on the child each time. The five other files showed no such failure.

## Separate validation sample

The [ranking was frozen](https://github.com/lstcrsdd/method-project-map/commit/c62c19536b2843dda0aa9b918b3a1ebdfb615ae4) before comparing predictions to the new outcomes. All predictions used the parent's test code and a production-only patch. The test runner separately used the child's tests with each version of production code. A case counts only if the same test ID failed before and passed after in both repetitions. Paths and IDs are counted per commit.

| Mode at depth two | Suggestions | Failing files reached | Failing IDs in those files | Checked without reproduced failure | Unmeasured suggestions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Files | 745 | 30 / 30 | 432 / 432 | 422 | 293 |
| Symbols | 131 | 10 / 30 | 373 / 432 | 78 | 43 |
| Hybrid 0.12.0 | 471 | 28 / 30 | 428 / 432 | 285 | 158 |
| Hybrid 0.13.0 | 410 | 28 / 30 | 428 / 432 | 283 | 99 |
| Hybrid 0.13.0 with reserve | 745 | 30 / 30 | 432 / 432 | 422 | 293 |

Of the 61 suggestions moved to reserve, 59 were Python support paths, including example applications, typing checks, fixtures and strategies. The other two were measured test files with no reproduced failure. Support paths can still matter. A passing run also cannot rule out failures in another environment. The reduction in suggestions is **13%** compared with 0.12.0 and **45%** compared with file mode.

| Project | Changes | Scored files | Failing files reached | Failing IDs reached | Old suggestions | New suggestions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Packaging | 12 | 56 | 7 / 7 | 370 / 370 | 117 | 112 |
| Click | 12 | 252 | 11 / 12 | 29 / 32 | 117 | 109 |
| Jinja | 10 | 200 | 9 / 10 | 27 / 28 | 145 | 137 |
| Flask | 4 | 84 | 1 / 1 | 2 / 2 | 92 | 52 |

Twenty-five changes produced at least one repeatable failure. [One Packaging change](https://github.com/pypa/packaging/commit/46167dcdb1c8ae42c2dd72d3fdb91564be65a0db) contributed 338 parameter cases. Without that change the shortlist reached 90 of 94 IDs. Prefer the file counts when comparing coverage. These experiments include new behavior as well as bug fixes. They cannot establish how often an older release failed its own test suite.

### Two misses shared by both versions

- [Click 8c95c73b](https://github.com/pallets/click/commit/8c95c73bd5ef89eac638f85f1904a104ba4b1a32) changed `Option.get_default`. Direct tests in `test_options.py` ranked first. Three prompt cases in `test_termui.py` use `@click.option` and execute a command. The map reaches the decorator module but cannot follow that invocation to the changed method.
- [Jinja c074fd5e](https://github.com/pallets/jinja/commit/c074fd5ecb7af70b2f864c9ef545fffd38dc203b) changed `object_type_repr`. The failing case in `test_api.py` triggers formatting through the `Undefined._undefined_message` property. A reference to the class does not identify a call to its property. The direct file link to `utils.py` came from a different symbol.

## Checks on earlier changes

The [earlier paired runs](impact-failures.md) informed development. On the 32 comparisons, the shortlist went from 346 to 290 suggestions and from 32 to 33 of 33 failing files (169 of 169 IDs). It promoted 13 paths and demoted 69. On the nine earlier reserve comparisons it went from 110 to 93 suggestions and kept all six failing files (15 IDs).

For a separate audit of the demotions, we took every demoted `tests/**/test_*.py` path from the 32 comparisons, including files directly under `tests/`. We ran all 43 commit/file pairs in five changes twice per side. These covered Click (22), Jinja (13) and Packaging (8). No repeatable failure followed by a pass appeared. The audit sample includes these 43 pairs plus the seven Packaging paths discussed above. It overlaps the earlier comparisons and is excluded from the validation totals.

On the [283-change co-edit replay](impact-external.md), priority suggestions fell from 4,889 to 4,234. The shortlist kept all 524 previous co-edits and gained three. File mode reached 543 co-edits in 6,471 suggestions. A co-edit only indicates which file changed alongside production code.

## Reproduce the results

The [manifest](../impact-validation.json) pins the commits, paths and counts. We excluded all commits from the earlier 283-change and paired-run samples. For Click and Packaging we took the next 12 eligible changes in the first 240 first-parent comparisons per project. For Jinja and Flask we continued from comparison 241 through 287 and 282 respectively, taking every eligible change. Eligibility required modifications to existing Python files under `src/` and existing `test_*.py` files under `tests/`, with no file additions or deletions in `src/`. Selection did not depend on prediction results.

For static scoring use Git, Python 3.9+ and local clones of Click, Flask, Jinja and Packaging. Follow the [clone setup](impact-external.md#how-to-reproduce) with depth 500 for the three Pallets projects and [the Packaging pin](impact-failures.md#reproduce-the-scoring). From the repository root run the following commands. Neither command executes third-party test code.

```bash
python3 bench/impact_failures.py bench/results/clones --sample validation > validation.json
python3 bench/impact_failures.py bench/results/clones --sample audit > audit.json
```

For the 0.12.0 baseline run the same scorer in a separate checkout with `pmap/` from [591aee9](https://github.com/lstcrsdd/method-project-map/tree/591aee9eb8540eedf7e798d5d6381108bf4ac288). Use `--sample fresh` or `--sample reserve` for the older groups. The [scorer](../impact_failures.py) records unmeasured suggestions separately. A null count marks a file with an error. In [Packaging 4d7875f8](https://github.com/pypa/packaging/commit/4d7875f85e64aa9d56fe69af5eb017e796659fd1) the parent's parser lacked the newly imported `_MAX_MARKER_NESTING`. We excluded that file and retained the other measured files, leaving 592 of 593 pairs.

### Test environments

Use the [paired-run procedure](impact-failures.md#reproduce-the-measurements) and its pinned Python environments on macOS, with a new process for each run. Keep both sides isolated. Only run external tests after reviewing them. Add `--continue-on-collection-errors` to pytest. For validation, run every top-level `tests/test_*.py` file in Click, Flask and Jinja. In Packaging run the modified tests plus the license, marker, metadata and tokenizer files listed in the manifest. For the audit run only the listed files.

- Click used `-o "markers=stress: stress tests" -W error -m "not stress"` and the child's `pyproject.toml`.
- Packaging used the earlier fixed Hypothesis seed of 42.
- Jinja used MarkupSafe 2.0.1 for validation and 2.1.5 for the audit.
- Flask used Werkzeug 2.2.3, importlib-metadata 6.8.0 and zipp 3.17.0 with the earlier Flask environment.

Given paired JUnit reports in folders named by full commit ID, verify the labels with `python3 bench/verify_failures.py REPORTS --manifest bench/impact-validation.json`. Each folder needs `1-before.xml`, `1-after.xml`, `2-before.xml` and `2-after.xml`. Across the 38 comparisons the scored files contained 132,051 IDs passing in every run, 432 repeated failures followed by passes, and 322 stable skips or expected failures. Always run the full project suite for final validation.
