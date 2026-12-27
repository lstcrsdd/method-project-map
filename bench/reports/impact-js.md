# JavaScript and TypeScript test selection

On 59 historical changes, hybrid 0.15.0 recommended **1,555 files**, down from 1,863 in 0.14.0. It reached 70 of 71 files with repeated failures, up from 65. All 70 failing files present in the parent revision were selected. The one absent file accounts for six of the 249 cases. No failing file previously selected moved to the reserve or disappeared.

Count one path per commit. A hit means that the selected file contains a reproduced failing case. A checked file with no reproduced failure can still be useful. Unmeasured paths have no reliable label and are counted separately.

| Mode at depth 2 | Suggested | Failing files / 71 | Failing cases / 249 | All failing files reached / 47 changes | Checked without failure | Unmeasured |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Files | 2,681 | 68 | 221 | 44 | 2,445 | 168 |
| Symbols | 571 | 42 | 140 | 31 | 508 | 21 |
| Hybrid 0.14.0 | 1,863 | 65 | 217 | 42 | 1,649 | 149 |
| Hybrid 0.15.0 | 1,555 | 70 | 243 | 46 | 1,339 | 146 |
| Priority plus reserve | 2,752 | 70 | 243 | 46 | 2,497 | 185 |

Overall suggestions fell by 16.5% and checked suggestions without a failure by 18.8%. The gains vary by project. On JS changes the shortlist shrank from 838 to 525, reaching all 78 cases. On TS changes it grew from 1,025 to 1,030 and reached 165 cases instead of 143. The additional tests in Immer offset most of the savings in Remeda.

| Production project | Changes | Measured files | Priority before → after | Cases reached before → after / observed |
| --- | ---: | ---: | ---: | ---: |
| [D3 Array](https://github.com/d3/d3-array) | 16 | 1,010 | 349 → 129 | 34 → 38 / 38 |
| [Commander](https://github.com/tj/commander.js) | 5 | 491 | 476 → 381 | 24 → 24 / 24 |
| [D3 Scale](https://github.com/d3/d3-scale) | 6 | 110 | 13 → 15 | 16 → 16 / 16 |
| [Remeda](https://github.com/remeda/remeda) | 16 | 2,824 | 631 → 565 | 61 → 61 / 61 |
| [Immer](https://github.com/immerjs/immer) | 16 | 411 | 394 → 465 | 82 → 104 / 110 |

## What changed

- In [Commander](https://github.com/tj/commander.js/commit/1536d5bb9da38d1d94926aedfa31c8ece1f7dce5), a callback creates a command and calls a method on it. Keeping the type of that local constant at the call site cut 96 suggestions to one. The receiver is kept local to the callback. A separate [indirect call](https://github.com/tj/commander.js/commit/46c6f6b12829496c1bab71ab11fe00f140d4b3ff) exposed a regression in the first attempt. A direct method test hid two failures in helpGroup.test.js. The same file called that method on an untyped parameter. The ranking now keeps file-level coverage in that situation without adding a guessed edge.
- A partial parse of rollup.config.js used to promote every candidate for some D3 Array changes. Hybrid keeps warnings, checks the dependency closure, and retains partially parsed tests individually when possible. Missing grammars or errors on changed files and their known runtime dependencies keep the wider fallback.
- In [D3 Array](https://github.com/d3/d3-array/commit/7c1123ea7bacae19cc9fe22bf451d055eb489ddb), a comparator can be passed as a default parameter. At depth two or higher, an exact test name matching a direct consumer can promote a linked test. This also covers names ending in -test.js. Across two revisions this recovered four failures in three files.
- In [Immer](https://github.com/immerjs/immer/commit/342a7ef24913dcb3398c1a10404cf86a982e69e3), a public API reaches internal modules through an export-star file. For edits with module-level lines, hybrid can follow one additional resolved star re-export of the edited file at depth two or higher. These extra candidates carry the reason `reexport_hint`. The two revisions with recovered patch.js tests accounted for 22 failures. This rule adds 71 priority suggestions across Immer. Depth one stays direct.
- In [Immer 5553bea](https://github.com/immerjs/immer/commit/5553bea030fc9aca0777cd211403c7afc6fb62c9), the upstream change added deep-nesting.js. The blind replay counts all six failures as misses. The parent snapshot contains no such path, so the reserve cannot include it either. A separate replay of the actual diff with test edits visible ranked it first as `edited`.

## Sampling and limitations

The [manifest](../impact-js.json) pins all 59 commit IDs and file labels. We walked first-parent histories looking for changes to existing production code and existing tests. The sample includes feature work, maintenance and 12 changes without a confirmed failure. It is a selected historical sample. Only the last batch was held back through the main ranking changes.

| Replay group | Changes | Priority 0.14 → 0.15 | Failing cases reached 0.14 → 0.15 / total |
| --- | ---: | ---: | ---: |
| js-dev | 18 | 828 → 604 | 83 → 90 / 90 |
| js-holdout | 18 | 601 → 454 | 57 → 57 / 57 |
| js-check | 13 | 335 → 379 | 40 → 59 / 59 |
| js-final | 10 | 99 → 118 | 37 → 37 / 43 |

The first 36 revisions alternated between development and evaluation within each repository. The first evaluation informed the Commander safeguard. The next 13 informed the comparator and mixed-edit rules. The last ten used six D3 Scale changes and four more Immer changes. At ranking commit `6e1c610` and after final adjustments to leaf-test warnings and module-level scope, the last ten gave the same totals. On this last sample, checked suggestions without failures **rose from 67 to 81**, with no new hits. The aggregate reduction includes the development samples and should not be extrapolated to other projects.

For each revision, run the child tests with the modified production files from the first parent, then with the child code. Repeat the pair. Keep the tests identical on both sides. Score by relative file and full test identity. Only repeated fail → pass outcomes qualify. Equal groups of duplicate passing titles do not contribute failures. Reject incomplete, inconsistent or ambiguous failure observations. The independent static prediction overlays production edits on the parent tree, keeping parent tests and withholding outcome labels until after selection.

Node 24.24.0 on macOS ran these suites locally. Vitest 3.2.6 used Node globals, one worker and no result cache. Commander used node:test. Dependencies were installed separately from the source trees. The measurements describe local reproductions under fixed dependencies.

- D3 Array and D3 Scale used `test/**/*-test.js`, with the package name mapped to src/index.js. D3 Scale used America/Los_Angeles. Older global it tests also ran under Vitest.
- Commander used `tests/*.test.js` except executableSubcommand files and suites directly importing child_process. The executable fixture retained its executable bit.
- Remeda used `packages/remeda/src/**/*.test.ts` with the package mapped to its source index. Type, property and bundle size checks were outside this run. Immer used top-level JavaScript suites under `__tests__` against TypeScript sources with suite isolation.
- Of 4,853 file observations, 4,846 were scored. Two D3 Array suites timed out on the parent in 2e7ffcc. Remeda's purry.test.ts failed to collect on the parent in 28444f4. Four D3 Scale utcTime-test.js runs failed on both sides of their respective changes. These seven records are null in the manifest.

## Replay

Install the optional JS and TS grammars. Place local Git clones with the pinned revisions and their first parents under a common directory named by the argument below. Its children are d3-array, commander.js, remeda, immer and d3-scale. The static replay never imports the external projects or runs their tests.

```sh
for sample in js-dev js-holdout js-check js-final
do
  python3 bench/impact_failures.py /path/to/clones --sample "$sample" > "$sample.json"
done
```

For the baseline use the same benchmark scripts with the pmap package from `7fbc442`. Compare paths for each commit so a gain cannot cancel a loss. The `absent_before` field identifies missed files missing from the parent tree. When the normalized paired reports are available, verify the labels offline with the following command.

```sh
python3 bench/verify_failures.py /path/to/extracted/reports --manifest bench/impact-js.json
```

Each commit directory contains 1-before.json, 1-after.json, 2-before.json and 2-after.json. Each report retains the Vitest-style testResults array with repository-relative name and assertionResults containing fullName and status. Empty assertion lists record missing observations. Run the full suite before merging. Use `pmap impact --tests-only --include-additional` to see the reserve after the priority list.
