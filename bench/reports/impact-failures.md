# Which tests actually failed?

This report records [0.12.0](https://github.com/lstcrsdd/method-project-map/tree/591aee9eb8540eedf7e798d5d6381108bf4ac288). The [0.13.0 follow-up](impact-validation.md) covers the Packaging fix, the tests moved into reserve and 38 new comparisons.

**File mode remains the default.** On 32 new comparisons the 0.12.0 hybrid shortlist found 32 of 33 files with reproduced failures. File mode found all 33. Use `pmap impact --hybrid --tests-only --include-additional` to print the priority list first and the reserve immediately after it.

Each experiment holds the tests fixed and changes only the production sources between two historical revisions. A failure counts when the same test ID failed on the parent and passed on the child **twice**. The map never saw the new tests, failure labels or execution logs when predicting. We scored test files, with separate counts for individual test IDs including parameter variants.

## Fresh comparisons

After inspecting the 16 earlier misses we froze the ranking changes before scoring this separate set. These are different commits from the earlier 283-change replay. The 33 comparisons used the next 12 eligible Click changes, the remaining nine Jinja changes and the first 12 eligible Packaging changes. In Packaging [`efc0071b`](https://github.com/pypa/packaging/commit/efc0071b27d206d1b41f5a490ddaa60ea1c4001f) the old implementation lacked a newly imported class. Both files failed during collection. We excluded that pair, leaving 32 comparisons, 44 tested files and 26 changes with at least one reproducible failure.

| Selection | Suggested paths | Failing files reached | Failing test IDs in those files |
| --- | ---: | ---: | ---: |
| Files at depth two | 577 | 33 / 33 | 169 / 169 |
| Symbols at depth two | 67 | 16 / 33 | 100 / 169 |
| Hybrid 0.11.0 | 245 | 30 / 33 | 162 / 169 |
| Hybrid 0.12.0 | 346 | 32 / 33 | 168 / 169 |
| 0.12.0 priority plus reserve | 577 | 33 / 33 | 169 / 169 |

The new shortlist is 40% smaller than the file list and 101 suggestions longer than the old shortlist. It recovered three parameter cases in Click [`0cd28d65`](https://github.com/pallets/click/commit/0cd28d6548f92e46396e0ffdd19ec5ea75b4b5e4) and three Jinja cases in [`1eca37ba`](https://github.com/pallets/jinja/commit/1eca37ba6d55c57f837a2126a5e240fd596f2e6d). The call paths involved multiple files. A nearer test had previously suppressed the longer path.

The remaining miss is Packaging [`1eb66ee0`](https://github.com/pypa/packaging/commit/1eb66ee0a5259a2f6ffb23735bf9a6757abc1e7b). The changed parser function `process_python_str` already had a test witness in `test_markers.py`. That prevented the file fallback from expanding through `requirements.py` to `test_metadata.py`. A test of metadata writing with a backslash in a marker value failed on the parent and passed on the child. We kept this miss in the evaluation and left the ranking frozen.

| Project | Scored changes | Failing files | 0.11.0 hits | 0.12.0 hits | File suggestions | 0.12.0 suggestions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Click | 12 | 13 | 12 | 13 | 292 | 143 |
| Jinja | 9 | 7 | 6 | 7 | 176 | 138 |
| Packaging | 11 | 13 | 12 | 12 | 109 | 65 |

## The 16 earlier reserve entries

These are 16 commit/path pairs across nine changes, including repeated paths in Ky. We used this group for diagnosis and development. We ran the complete named Python files and a selection of relevant Ky tests. A zero means that the selected checks showed no repeatable failure followed by a pass. It says nothing about unexecuted tests.

| Change | Previously demoted paths | Reproduced failures | What happened and what changed |
| --- | --- | ---: | --- |
| Click [`9c4dfdae`](https://github.com/pallets/click/commit/9c4dfdaebe0e6b2aabc566eb81f6f10eb5cd6ea1) | `tests/test_commands.py` | 4 | Another test reached the changed help-option method. The old map had no direct caller in this file. Matching the owner `Command` to `commands` promotes the test for reproducible option ordering. |
| Flask [`57e926c7`](https://github.com/pallets/flask/commit/57e926c7916ef5fd7d4abac965273ea185e497d2) | `tests/test_config.py`, `tests/test_instance_config.py` | 0 | A shorter call path masked tests constructing Flask through `app.py` and its inheritance link to `scaffold.py`. Both now have priority. One test was skipped. |
| Flask [`fa0ceb62`](https://github.com/pallets/flask/commit/fa0ceb62f26579c3c7d9e18926af3e6f3e6e425c) | `tests/test_basic.py` | 0 | The file path goes through an import in `app.py` to `testing.py`. Closer users exist. It stays in reserve. |
| Jinja [`cdbda09e`](https://github.com/pallets/jinja/commit/cdbda09e4493b4f53c0bd3a9188786b463bef9fe) | `tests/test_utils.py` | 0 | The cache tests reach the changed environment through an import in `utils.py`. No direct call to the changed render methods was found. It stays in reserve. |
| Jinja [`4abb2a07`](https://github.com/pallets/jinja/commit/4abb2a0739195c697751f734d084d76272d12359) | `tests/test_regression.py` | 2 | Tests using the public environment reach the lexer via a second file-level call. They now have priority. The parent incorrectly normalized two Unicode whitespace characters. |
| Jinja [`06c7c6fe`](https://github.com/pallets/jinja/commit/06c7c6fee10b33162446dc87dd1d8cadb1d006d0) | `tests/test_async.py` | 1 | Template use reaches the runtime via the environment. The new fallback retains this path. Iterating an undefined value asynchronously raised a TypeError on the parent. |
| Ky [`0a9cbb1a`](https://github.com/sindresorhus/ky/commit/0a9cbb1a3f09f67f69cc4b45057fb38988881f49) | `test/hooks.ts` | 5 | The path to hook merging through the package entry spans six symbol steps. The word `hooks` in `mergeHooks` promotes this linked file. Invalid hook inputs and defaults behaved differently. |
| Ky [`23ca5643`](https://github.com/sindresorhus/ky/commit/23ca56439a82408169788dadac52717d5c6324b9) | `test/response-size.ts`, `test/retry.ts` | 2 + 1 | Both symbol paths take four steps. Contiguous words in `limitResponseSize` and `calculateRetryTimingDelay` promote both files. The failures concern a consumed stream and a past reset timestamp. |
| Ky [`83c711cb`](https://github.com/sindresorhus/ky/commit/83c711cb7f051beb4533a601d54f28eeb0ad1eb3) | `test/fetch.ts`, `test/formdata-searchparams.ts`, `test/hooks.ts`, `test/network-error.ts`, `test/response-size.ts`, `test/stream.ts` | 0 | Six callers share the entry module and a five-step symbol path. `streamRequest` promotes `stream.ts`. The other five stay in reserve. All 14 selected checks passed on both versions. |

Nine of the 16 paths moved into priority, including all six files with the 15 reproduced failures. Across the nine changes, priority grew from 49 to 110 suggestions, compared with 252 in file mode. The full [earlier replay](impact-external.md) of 283 changes moved from 512 to 524 co-edits in priority, with 4,889 suggestions instead of 4,383. File mode still found 543 co-edits in 6,471 suggestions. Those co-edit counts measure path overlap only.

## Ranking rules

For an uncovered declaration or module-level change, follow all file paths made of resolved calls or inheritance up to the requested depth. The old fallback stopped at the nearest test layer. Paths with imports retain their existing narrower fallback. A file-level path may pass through different functions within an intermediate module.

For tests already linked by the graph, compare the test filename with consecutive words in changed identifiers and source stems. Split on separators and camel-case boundaries. The new phrase hints use one to three words and at least four characters, plus exact class owner names and a simple plural ending in `s`. Existing exact matches still work. These hints never create a dependency or turn an inferred call into a resolved one.

## Reproduce the scoring

The [manifest](../impact-failures.json) stores each revision, checked paths and confirmed failure counts. Null marks a collection error. Use the clones from the [external setup](impact-external.md#how-to-reproduce) plus Packaging. The static replay only needs Click, Jinja and Packaging for the fresh group. For the reserve group add Flask and Ky, with TypeScript grammars installed.

```bash
git init -q bench/results/clones/packaging
git -C bench/results/clones/packaging fetch --no-tags --depth=250 https://github.com/pypa/packaging.git 219904a1428b96bf7031d11738dc45b42c241b2b
python3 bench/impact_failures.py bench/results/clones > fresh.json
python3 bench/impact_failures.py bench/results/clones --sample reserve > reserve.json
```

The [scorer](../impact_failures.py) overlays only modified Python or TypeScript production paths on the first parent. It uses both sides of the production diff and the parent’s tests. Test edits cannot reveal their own paths to the ranking. The comparison against 0.11.0 used the same inputs and depth.

## Reproduce the measurements

For each manifest entry, create two isolated temporary directories. Copy the commit’s regular files under `tests/` or `test/` to both, together with the root `package.json` and `tsconfig.json` where present. For the fresh Click sample include the commit’s `pyproject.toml` in both directories. Copy `src/` or `source/` from the first parent to the first directory, and from the commit to the second. Run the same paths twice per side, starting each run in a new process. No test source is modified. Only execute reviewed code in isolated environments.

- Python runs used `PYTHONPATH=src`, `PYTHONHASHSEED=0`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `python -m pytest -q -c /dev/null --rootdir=. -p no:cacheprovider --junitxml=report.xml` with the listed files on macOS.
- Click and Packaging used Python 3.14 and pytest 9.0.2. Fresh Click runs used `-W error -m "not stress"`. Packaging used `-p _hypothesis_pytestplugin --hypothesis-seed=42`, hypothesis 6.179.0, pretend 1.0.9 and tomli-w 1.2.0.
- Flask and Jinja used Python 3.9, pytest 7.4.4 and MarkupSafe 2.1.5. Jinja used pytest-asyncio 0.21.2 with `-p pytest_asyncio.plugin --asyncio-mode=auto`. Flask used Werkzeug 2.3.8, Jinja2 3.1.6, Click 8.1.8, itsdangerous 2.2.0, blinker 1.9.0 and asgiref 3.8.1.
- Ky used Node 24.24.0, AVA 6.4.1, tsx 4.21.0, Express 5.2.1 and the repository’s TypeScript configuration. We used `ava --tap --no-cache --concurrency=2` and the manifest’s file paths. Where tests needed an HTTP server we limited listeners and connections to loopback. The following selection patterns were passed individually with `--match`.

- [`0a9cbb1a`](https://github.com/sindresorhus/ky/commit/0a9cbb1a3f09f67f69cc4b45057fb38988881f49) used `*hook list*`, `a single-function hook*`, `*that is not an object*`, `*selects the default*`.
- [`23ca5643`](https://github.com/sindresorhus/ky/commit/23ca56439a82408169788dadac52717d5c6324b9) used `an afterResponse hook that returns a consumed response*`, `a past * epoch retries immediately`.
- [`83c711cb`](https://github.com/sindresorhus/ky/commit/83c711cb7f051beb4533a601d54f28eeb0ad1eb3) used `custom fetch can return the request body*`, `beforeRequest can return a response that shares*`, `replacing a Request input body*`, `totalTimeout bounds a never-ending beforeRetry*`, `beforeRequest can return a Request with a streaming body*`, `NetworkError refers to the failed outgoing request`, `passes through a browser-style empty body*`, `completed download progress uses actual bytes*`, `completed upload progress uses the actual size*`.

Run `python3 bench/verify_failures.py REPORTS` to [check the labels](../verify_failures.py). Under each full commit ID, supply `1-before.xml`, `1-after.xml`, `2-before.xml`, `2-after.xml` for pytest or use the same names ending in `.tap` for AVA. Reports must retain the test IDs and outcomes. Failure traces and machine details are unnecessary.

These experiments test behavior introduced or corrected by real commits, including new features and updated expectations. They do not prove that the old releases failed their own suites. We ran selected files, not entire external suites. Unchecked files may also fail. Parameter cases from one commit are correlated. Keep the full test suite for final validation.
