# Indirect TypeScript dependencies

On 30 new historical changes, hybrid 0.16.0 moved **235 of 488 recommendations to the reserve** (48.2%). Both versions put the same 47 of 49 failing files first, covering 217 of 219 reproduced failures. All 235 demoted files ran in the paired experiment. None showed a repeated failure fixed by the change. The two misses came from state leaking between Valibot tests.

A recommendation counts once per file and revision. Across 3,918 measured files, priority suggestions without a reproduced failure fell from 427 to 192 (55.0%). A passing test may still be useful. Unmeasured files are counted separately.

| Mode at depth 2 | Suggested | Failing files / 49 | Failing cases / 219 | Changes fully covered / 28 with failures | Checked without failure | Unmeasured |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Files | 380 | 46 | 213 | 26 | 315 | 19 |
| Symbols | 66 | 30 | 168 | 16 | 35 | 1 |
| Hybrid 0.15.0 | 488 | 47 | 217 | 27 | 427 | 14 |
| Hybrid 0.16.0 | 253 | 47 | 217 | 27 | 192 | 14 |
| Priority plus reserve | 555 | 47 | 217 | 27 | 489 | 19 |

| Project | Changes | Measured files | Priority before → after | Cases reached by both / observed |
| --- | ---: | ---: | ---: | ---: |
| [Immer](https://github.com/immerjs/immer) | 8 | 187 | 179 → 70 | 91 / 91 |
| [Remeda](https://github.com/remeda/remeda) | 6 | 1,054 | 42 → 42 | 83 / 83 |
| [es-toolkit](https://github.com/toss/es-toolkit) | 8 | 420 | 57 → 57 | 31 / 31 |
| [Valibot](https://github.com/fabian-hiller/valibot) | 8 | 2,257 | 210 → 84 | 12 / 14 |

## Which dependencies matter?

- In [Immer d002831](https://github.com/immerjs/immer/commit/d002831b5fba192879522dc76f5db0cb1a613494), a generic interface with consecutive call signatures triggered a partial parse. A shared re-export spread the warning across the suite. A guarded parser retry preserves source offsets and only accepts a clean parse with separators at interface call signatures. This edit now selects just base.js, which has all four failures. In [02e87e7](https://github.com/immerjs/immer/commit/02e87e7b96d0e12ba223203cc66e8fad4049c482) the wider re-export hint still picks up patch.js and its four failures outside file mode.
- In the earlier [Immer eb909b1](https://github.com/immerjs/immer/commit/eb909b1453fd8318f443e0082eebddf0362983f4), narrowing after the parse fix alone would have lost curry.js. The test calls a named export of a module that constructs the class and binds a method of the same name. The new `usage_hint` keeps this test in priority. It does not assert receiver identity or add a resolved call.
- In [Valibot f98f77b](https://github.com/fabian-hiller/valibot/commit/f98f77b165dbedb4273d3b0c744cd61ecb157f43) a change in creditCard reached users of unrelated actions like transform through two index files. Of 42 suggestions, 34 moved to the reserve. Interface extension now stays on the map as a type-only link. For extra paths through two star re-exports, every relevant named import must have an unambiguous resolved call to a matching declaration outside the changed module's dependency chain. Even a longer dependency can block demotion. Ordinary imports of the change, incomplete routes and missing binding metadata retain the wider selection. Stronger evidence on either side wins.

## Two misses from shared state

In [Valibot 5308066](https://github.com/fabian-hiller/valibot/commit/530806645d1216e537baadf85b1986263e95d276), the new assertion sets a global language and message. On parent code the assertion fails before it can delete them. The initial-state checks in globalConfig.test.ts and globalMessage.test.ts then fail as well. After the fix all three pass. The project [runs with isolation disabled](https://github.com/fabian-hiller/valibot/blob/530806645d1216e537baadf85b1986263e95d276/library/vitest.config.ts).

Both hybrid versions prioritize assert.test.ts. Neither lists the other two, even in reserve. Repeating the three suites twice with file isolation left only assert.test.ts failing on the parent. The main table retains all three failures. A static dependency graph cannot reliably model execution order and leaked process state. Keep a full suite run in CI.

## Measurement

The [manifest](../impact-ts.json) lists 30 first-parent comparisons disjoint from the [previous 59](impact-js.md). Selection required edits to existing production TypeScript and existing runtime tests. It includes two changes with no repeated failure. The first 14 changes in Immer and Remeda informed development (`ts-check`, 221 → 112 suggestions, 174/174 cases). We inspected baseline dependency patterns in es-toolkit and Valibot before freezing the first ranking at `818ad02`. Their 16 outcomes were scored afterwards (`ts-other`, 267 → 141 suggestions, 43/45 cases). A subsequent guard for ordinary imports alongside re-exports at `195e48d` left all 30 selections unchanged.

For predictions, start from the parent snapshot and overlay only modified production files. Use the same inputs for both versions. Child test edits are withheld. For runtime labels, use identical child tests with the modified production files first from the parent and then from the child. Repeat the pair. Require the same file and full test title to fail then pass twice. Reject incomplete runs, ambiguous failures and unstable suites. Compare hits per revision and path so that gains cannot hide losses.

Node 24.24.0 and Vitest 3.2.6 ran locally on macOS with globals, one worker and the cache disabled. These measurements cover selected runtime suites. They do not measure type checking or reproduce upstream CI exactly.

- Immer ran all top-level JS and TS suites under `__tests__` with file isolation. Remeda ran `packages/remeda/src/**/*.test.ts` with its package mapped to its source index.
- es-toolkit ran `src/**/*.spec.ts` outside the server directory, restricted to paths suggested by the baseline file or hybrid modes (including reserve) and siblings of edited tests. This sampling may miss failures outside those sets. The package and compat aliases point to their source indexes. Two runs needed file isolation for shared array fixtures or a browser suite, with happy-dom 20.9.0 available for the latter.
- Valibot ran every `library/src/**/*.test.ts` with jsdom 27.2.0 and shared state. This expanded an initial targeted run and exposed the two misses. Tests in other packages and type checks were outside the run.
- Across the previous 59 JS and TS comparisons, reusing the original labels, priority fell from 1,555 to 1,396. Both versions reached 70/71 files and 243/249 cases. The missed file was added in the child revision. No previously reached failing file dropped out in either sample.

## Replay

Install the optional language grammars. Under a common directory place local Git clones named immer, remeda, es-toolkit and valibot with the listed commits and first parents. The replay reads Git objects without running external code or modifying checkouts.

```sh
python3 bench/impact_failures.py /path/to/clones --sample ts-check > ts-check.json
python3 bench/impact_failures.py /path/to/clones --sample ts-other > ts-other.json
```

For the baseline, use these same benchmark scripts with the pmap package from [0c0606a](https://github.com/lstcrsdd/method-project-map/tree/0c0606ae3a70609a4bf5981bbdf6ef952c008193). Compare each row's `hybrid` and `additional_tests` lists against its labels. To verify the normalized report archive separately, run the following from the repository.

```sh
python3 bench/verify_failures.py /path/to/reports --manifest bench/impact-ts.json
python3 bench/verify_failures.py /path/to/reports/isolated --manifest /path/to/reports/isolated/isolated.json
```

Each commit directory contains 1-before.json, 1-after.json, 2-before.json and 2-after.json. The normalized Vitest reports retain relative file names, full test titles and statuses. The isolated diagnostic is separate from the main score.
