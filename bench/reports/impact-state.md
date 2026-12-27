# Shared state and deferred calls in JavaScript and TypeScript

Version 0.17.0 put all 45 files with repeated failures into the priority list on 35 new historical changes. It suggested 110 fewer files overall than 0.16.0. Nano Stores accounts for the reduction. Valibot needed a slightly longer list.

## Why the two earlier Valibot failures followed another test

In [Valibot 5308066](https://github.com/fabian-hiller/valibot/commit/530806645d1216e537baadf85b1986263e95d276), a test sets a global language and a message, then checks the error from `assert(string(), 123)`. On the parent implementation the expectation fails before the two cleanup calls. Other files can then see the German configuration and custom message. Each control ran just the three suites twice per configuration with identical tests on both sides. A Vitest sequencer sorted the paths in ascending or descending order.

| Order and file isolation | Failing suites with parent code | With fixed code |
| --- | --- | --- |
| Assertion first, shared worker | assert, globalConfig, globalMessage | None |
| Assertion last, shared worker | assert | None |
| Assertion first, isolated files | assert | None |

Priority went from 2 files to 6, reaching 3 failures instead of 1. The other three files in the new list (`schemaMessage`, `specificMessage` and `_standardSchema`) passed. The experiment is a recheck from the [previous 30 TypeScript changes](impact-ts.md) and is excluded from all new totals below.

The ranking never saw the new test's setup or cleanup. It could see existing calls to `assert` and `string` on the same line. The changed assertion calls `getGlobalConfig`. The string factory reaches that same accessor through `_standardSchema`. Its deferred validation method calls `_addIssue`, which reads message storage. This bounded path suggests looking at tests that both call the matching accessor and modify its storage. The observed failure order comes from the controlled runs. Static analysis alone cannot establish that order.

## New changes

Counts are per revision, with each test file counted at most once in a list. A case is reached if its file is selected. Of 3,950 measured file and revision pairs, 45 contained 74 repeatable failures across 33 changes. Two changes had no measured failures.

| Mode at depth 2 | Suggested | Failing files reached | Cases reached | Measured without a failure | Unmeasured suggestions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Files | 462 | 43/45 | 72/74 | 376 | 43 |
| Symbols | 118 | 34/45 | 62/74 | 75 | 9 |
| Hybrid 0.16.0 | 423 | 43/45 | 72/74 | 349 | 31 |
| Hybrid 0.17.0 | 313 | 45/45 | 74/74 | 237 | 31 |
| Hybrid 0.17.0 with additional tests | 541 | 45/45 | 74/74 | 453 | 43 |

| Group | Changes | Priority 0.16 → 0.17 | Cases reached 0.16 → 0.17 |
| --- | ---: | ---: | ---: |
| Valibot | 13 | 184 → 190 | 26 → 28 of 28 |
| Nano Stores | 22 | 239 → 123 | 46 → 46 of 46 |

- In [Valibot d65438c](https://github.com/fabian-hiller/valibot/commit/d65438c9054ed8f9b303d1f58166c85ca908a2ea), a changed helper clones a cached dataset. The tests call factories, and methods on the returned objects call the helper later. Adding `cache.test.ts` and `cacheAsync.test.ts` raised coverage from three to five cases. In [40fae94](https://github.com/fabian-hiller/valibot/commit/40fae9405d79ca477fdaade624600a567940dcbf), this same rule promoted four passing case-conversion suites.
- Nano Stores uses `index.test.ts` in many directories. Using the directory for name matching removes many unrelated matches. On its own this also demoted the failing clean-stores test in [4a75960](https://github.com/nanostores/nanostores/commit/4a75960e739cc588fb446b6b6a7ab76e1ddbe7f3). A handler registered on a computed store and invoked by `cleanStores` uses the same exported Symbol. This restores the test to priority, with four suggestions instead of eleven.
- In [Nano Stores bb82cd5](https://github.com/nanostores/nanostores/commit/bb82cd5af01e49343d1941b1f680f8f1a0d8b122), `cleanTasks` writes the task counter read by `allTasks`. The computed suite observing it passed. A shared variable identifies a possible interaction even when the particular change is harmless.

The JSON field `effect_evidence` describes each winning `state_hint` or `callback_hint`. The module path distinguishes bindings with identical names. A read requires the same getter and a separate write in the suggested file. A write can affect other readers. Deferred methods and Symbol dispatch remain inferred. Different receivers may share a key. Aliases of mutable objects, dynamic keys and arbitrary event or asynchronous chains can still escape the analysis. Run the broader suite before merging.

## Design and limits

The [manifest](../impact-state.json) pins first-parent changes with modified production files and existing runtime tests edited upstream. The sample targets state, cleanup, callbacks and ordinary library changes, including features. It is not a random estimate of typical CI performance. The first 25 new changes informed development. Another ten (six Nano Stores and four Valibot) were measured after the initial ranking and before the final refinements. On these ten, priority went from 168 to 151, reaching 21/21 cases in both versions. These checks informed development, so the final code still needs evaluation on independent data.

For prediction, start with the parent tree and overlay only the modified production sources from the child. For measurement, keep the same child tests and switch those sources between parent and child. Count a file and full test title only when it fails before and passes after in both pairs. These are local reproductions of upstream changes. No artificial faults were injected. A passing suggestion may still be useful, and counting files does not measure time saved.

- Node 24.24.0 on macOS. Valibot used Vitest 3.2.6 and jsdom 27.2.0 with globals enabled, one worker thread, caching and file isolation off. Run the runtime `library/src/**/*.test.ts` files. Type tests and other packages are outside the measurement.
- Nano Stores used Node's test runner with fake-timers 15.5.0. Run each `*/*.test.ts` and `*/*.test.js` in its own process with `node --test-reporter=spec <file>`. Check parsed titles and statuses against total, pass and fail counts. For [54ec147](https://github.com/nanostores/nanostores/commit/54ec147179f75b6634e0492130216e5316cfd6c0), two suites failed to collect because the parent lacked the new batch export. Both have null labels and are unmeasured. Suggestions outside the runtime suite are also unmeasured.

Replaying the **previous 89 changes** with their existing labels reduced priority from 1,649 to 1,639. The 30 TypeScript changes went from 217 to 219 of 219 cases, including the recheck above. The [earlier 59 JS and TS changes](impact-js.md) stayed at 243 of 249. The remaining six failures are in an Immer file added with its fix and absent from the parent. Across both prior and new samples, no previously reached failing file left priority.

## Replay

Install the optional JS and TS grammars and place Git clones named `valibot` and `nanostores` under a common directory with the listed commits and their first parents. The replay reads Git objects and scores the pinned labels without running upstream code.

```sh
for sample in state-check state-valibot state-nano state-final
do
  python3 bench/impact_failures.py /path/to/clones --sample "$sample" > "$sample.json"
done
```

Keep `state-check` separate. Combine the nine `state-valibot`, sixteen `state-nano` and ten `state-final` rows for the new total. For 0.16.0 use these same benchmark scripts with the pmap package from [48cbba3](https://github.com/lstcrsdd/method-project-map/tree/48cbba32942f583762d1811423415ee67fc9587f). To check the normalized runner reports separately, extract the accompanying report archive, then run the following from the project root.

```sh
reports=/path/to/extracted
python3 bench/verify_failures.py "$reports" --manifest bench/impact-state.json
for variant in first last isolated
do
  python3 bench/verify_failures.py "$reports/$variant" --manifest "$reports/$variant/manifest.json"
done
```
