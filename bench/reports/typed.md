# Do traceback frames and type declarations reduce the cost of a verified fix?

Direct 0.25 showed all six supplied failure lines immediately, up from three with 0.24. **It did not establish additional token savings.** On this sample it used 10.9% less uncached input per verified fix than ordinary search and 1.2% more than 0.24. Both paired intervals include parity. Neither comparison meets the [20% target](https://github.com/lstcrsdd/method-project-map/issues/12).

[Tasks and consumer probes](../typed_tasks.json) · [108 graded attempts](typed.json) · [Locations](typed-replay.json) · [Frozen protocol](../typed-protocol.md) · [Reproduction](../agent-evaluation.md#reproducing-the-traceback-and-type-comparison) · [Issue #12](https://github.com/lstcrsdd/method-project-map/issues/12)

## What counted as a fix?

Before launching agents we required three checks for each attempt. The public tests, held-out upstream runtime tests and one separate consumer compiled with mypy or TypeScript all had to pass. Each ran in a clean snapshot with only the agent’s production changes. An unsuccessful attempt contributes its full token use. The primary metric divides the sum of input tokens minus cache reads across **all** attempts by the number of successes.

We used 12 previously unused commits from six repositories. Eight tasks used Python and four used JavaScript packages with TypeScript declarations. Six included cropped production frames from the parent failure. Six described type defects without a stack. On both control runs, the original code passed the public tests, failed 13 held-out runtime tests across six tasks and failed 11 of the 12 consumer checks. For the multipart parser the consumer guarded a type that was already correct. Every upstream fix passed all three checks twice. Failure counts within a suite can be dependent. In particular, the second listener test also fails when the first assertion interrupts notification.

## Cost and quality

| Measure | Search | Direct 0.24 | Direct 0.25 |
| --- | ---: | ---: | ---: |
| Verified attempts | 31/36 | 32/36 | 32/36 |
| Passed runtime checks | 36 | 36 | 36 |
| Passed consumer check | 31 | 32 | 32 |
| Rejected only on types | 5 | 4 | 4 |
| Uncached input per verified fix | 27,257 | 23,982 | 24,278 |
| Uncached input per attempt | 23,472 | 21,318 | 21,580 |
| Agent tool calls | 196 | 203 | 194 |
| Calls per verified fix | 6.32 | 6.34 | 6.06 |
| Shell commands | 188 | 308 | 309 |
| Commands per verified fix | 6.06 | 9.62 | 9.66 |
| Input including cache reads | 6,501,069 | 6,480,844 | 6,311,831 |
| Cached input | 5,656,093 | 5,713,414 | 5,534,933 |
| Uncached input | 844,976 | 767,430 | 776,898 |
| Output tokens | 40,550 | 37,651 | 39,044 |
| Elapsed seconds, summed | 1,487.4 | 1,533.2 | 1,536.8 |
| Seconds per attempt | 41.3 | 42.6 | 42.7 |
| Overview characters | 0 | 49,404 | 64,245 |
| Shell output characters | 826,683 | 489,027 | 497,390 |
| Standalone test output characters | 79,055 | 7,821 | 7,830 |

Runtime tests alone would have accepted all 108 attempts. Requiring a type check rejected 13 of them and changed the observed reduction against search from 8.1% to 10.9%. Direct 0.25 had lower total uncached input on 10 of 12 tasks against search and 4 of 12 against 0.24.

The first completed shell command named a file from the upstream change in 10, 24 and 31 attempts respectively. A command can mention multiple paths. Agent calls can also contain several commands. The small difference in calls hides a large increase in shell commands, from 188 to 309. Both map workflows included compact test output, which accounts for some of the difference from ordinary search. The comparison with 0.24 keeps that behavior fixed.

Ratios below one favor the first workflow. The 95% intervals use 10,000 paired bootstrap draws of whole tasks, retaining all repeats, with seed 7.

| Ratio per verified fix | Uncached input | Agent calls | Shell commands |
| --- | ---: | ---: | ---: |
| 0.25 / Search | 0.891 (0.728–1.036) | 0.959 (0.775–1.135) | 1.592 (1.259–1.952) |
| 0.25 / 0.24 | 1.012 (0.927–1.106) | 0.956 (0.830–1.094) | 1.003 (0.856–1.163) |
| 0.24 / Search | 0.880 (0.779–0.957) | 1.003 (0.887–1.111) | 1.587 (1.437–1.723) |

Grouping the bootstrap by repository instead of task gave a ratio of 0.891 (0.746–1.059) against search. Splitting the original task sample by the available evidence gave different results.

| Exploratory subset | Passed search / 0.24 / 0.25 | 0.25 / search | 0.25 / 0.24 |
| --- | ---: | ---: | ---: |
| Six tasks with tracebacks | 15 / 15 / 14 of 18 | 1.055 (0.959–1.239) | 1.092 (1.015–1.265) |
| Six type-only tasks | 16 / 17 / 18 of 18 | 0.760 (0.544–0.926) | 0.949 (0.846–1.006) |

The apparent 24.0% saving against search on type-only tasks comes from just six tasks, three from one JavaScript repository. For the traceback group, one additional failed type check in Packaging outweighed the smaller input per attempt. These groups differ in language, repositories and task difficulty. This split cannot isolate the effect of adding a stack to a prompt.

### What changed when we checked types?

- **Nano Stores, listener arguments.** All nine patches passed both runtime tests but left the changed key in a map listener possibly `undefined`. The held-out consumer required the literal key `'count'` there. Immediate subscriptions have different requirements. This accounts for nine of the 13 rejections.
- **Nano Stores, store values.** Search repeats 1 and 3 and 0.24 repeat 1 allowed a direct write to the value property. TypeScript reported an unused `@ts-expect-error`. All three 0.25 attempts preserved the read-only contract.
- **Packaging, multipart description.** In repeat 1 with 0.25, the parser returned a type containing `list[Any]` where the consumer expected `list[str]`. This broke a contract the parent already satisfied.

### Additional checks after the primary comparison

We ran all 36 TypeScript solutions again without `--skipLibCheck`, including imported declarations. The four upstream fixes passed. Three more patches failed on `union-map-keys` with TS2344 at `deep-map/path.d.ts:94:51`. These were search repeat 1 and 0.25 repeats 1 and 2. To recalculate this comparison from the published attempts, mark just those three type checks and outcomes as failed and rerun the same paired analysis.

| Including declaration checks | Search | 0.24 | 0.25 |
| --- | ---: | ---: | ---: |
| Verified | 30/36 | 32/36 | 30/36 |
| Uncached input per verified fix | 28,166 | 23,982 | 25,897 |

Under that stricter rule 0.25 used 8.1% less input per fix than search (ratio 0.919, 95% interval 0.744–1.078) and 8.0% more than 0.24 (1.080, 0.951–1.281). For future trials we should check the declarations themselves whenever the upstream controls permit it.

We also checked whether the 18 attrs solutions accepted invalid calls. For each validator patch, mypy rejected an integer in place of each of the iterable, key, value and mapping validators and inside a validator sequence for each parameter. For each converter patch it rejected an integer where the input must be a string. All 81 expected diagnostics appeared on the intended lines. Neither follow-up changes the prespecified results above.

## What the initial context actually showed

| Measure | Direct 0.24 | Direct 0.25 |
| --- | ---: | ---: |
| Innermost supplied project line visible | 3/6 | 6/6 |
| Changed .pyi or .d.ts files mentioned | 0/10 | 6/10 |
| Changed regions visible inside those files | 0/27 | 2/27 |
| All changed files mentioned, including hints | 11/26 | 17/26 |
| Changed declarations with some numbered code shown | 9/37 | 9/37 |
| Changed regions with some numbered code shown | 19/103 | 22/103 |
| Tasks showing at least one changed region | 5/12 | 7/12 |
| Numbered source lines across tasks | 372 | 494 |

The stack check compared the innermost project line already supplied in the prompt against the numbered code returned by the tool. A visible line means the agent can inspect its context immediately. It does not show that the tool independently diagnosed the root cause. The two versions were given identical stacks. All numbered lines were checked against first-parent sources.

All 11 frame labels matched a supplied path and line. Five traces included a second local frame and the tool showed it in all five cases. Of the eight companion file excerpts, six pointed to a changed file. The two others showed `src/attr/exceptions.pyi` and `task/index.d.ts`. A ninth type excerpt came from an imported Python definition in Click. An unchanged file may still provide useful context.

- **Click and Packaging.** The new response included both the failing expression and the calling code for the path-like editor argument and multipart parser. For the latter it showed both assertions that the upstream patch replaced, one for text input and one for bytes.
- **attrs.** For the validator task the stack correctly highlighted the exception and the map named the companion stub. Focusing on the innermost two frames displaced five changed runtime regions that 0.24 showed. For the converter task the relevant declaration lives in a package initializer. A simple same-stem lookup missed it.
- **Nano Stores.** On the async computation task the map showed the declaration of `task`, but the upstream fix belongs in `computed/index.d.ts`. On the listener task two declaration files remained out of view. Finding a companion file rarely pinpointed the exact overload to change.

The replay compares all three prompts within each version before scoring their common response against the production diff. Declarations count the smallest enclosing mapped function, method or class. Stub and module-level changes still contribute to file and region totals. A location hint can count toward file coverage. Only numbered source can hit a frame, declaration or changed region. For an insertion, an adjacent line counts toward region coverage.

## Task breakdown

The first two result columns count definitions and regions visible in the first response. The next column counts fully verified fixes out of three in each workflow. The final three columns use average uncached input per **attempt**, so even tasks with no verified fix are visible.

| Project and task | Definitions 0.24 → 0.25 | Hunks 0.24 → 0.25 | Passed search / 0.24 / 0.25 | Search | 0.24 | 0.25 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [click · editor-path-object](https://github.com/pallets/click/commit/e1fd5946ab26aaf372009eaff1acf947140b40fb) | 0 → 2 / 3 | 0 → 4 / 7 | 3/3/3 | 21,340 | 19,984 | 20,484 |
| [attrs · validator-sequences](https://github.com/python-attrs/attrs/commit/5bab46deb916520b153892d73400978ccb08ef96) | 1 → 0 / 2 | 5 → 0 / 12 | 3/3/3 | 22,888 | 21,688 | 21,866 |
| [nanostores · union-map-keys](https://github.com/nanostores/nanostores/commit/9e781da896dd381254a737558e69f9e818fa3fd5) | 0 → 0 / 0 | 0 → 0 / 3 | 3/3/3 | 26,622 | 21,130 | 20,837 |
| [packaging · multipart-description](https://github.com/pypa/packaging/commit/1b00eeffc6bec070c10e7e6ecf03c03f9789eed2) | 0 → 1 / 1 | 0 → 2 / 2 | 3/3/2 | 21,328 | 20,886 | 20,879 |
| [attrs · callable-converter](https://github.com/python-attrs/attrs/commit/5079a77d5e4a6ba394611f54aee3be649ef41837) | 0 → 0 / 0 | 0 → 0 / 1 | 3/3/3 | 20,472 | 19,261 | 19,640 |
| [nanostores · async-computed-types](https://github.com/nanostores/nanostores/commit/44855bd25b12f998da145521290a6cde5c7f9063) | 0 → 0 / 0 | 0 → 0 / 1 | 3/3/3 | 25,432 | 19,405 | 19,328 |
| [packaging · missing-marker-variable](https://github.com/pypa/packaging/commit/b19df947aa03658c776e44c3005b9c860d5b5c8d) | 2 → 1 / 2 | 4 → 3 / 4 | 3/3/3 | 20,284 | 18,130 | 18,882 |
| [marshmallow · structured-messages](https://github.com/marshmallow-code/marshmallow/commit/3bc191ab3c8cac8356839bcde0918cb6aed4d3a1) | 0 → 0 / 5 | 0 → 0 / 7 | 3/3/3 | 22,774 | 20,632 | 20,419 |
| [nanostores · store-value-types](https://github.com/nanostores/nanostores/commit/a0f2729a29ed61afcb101d707a4aa50ec85abb87) | 0 → 0 / 0 | 0 → 2 / 5 | 1/2/3 | 26,122 | 20,214 | 20,926 |
| [click · typed-choice-object](https://github.com/pallets/click/commit/4ece17a107d7b2e8bc3bd14356c2b53038fe41cf) | 3 → 2 / 15 | 3 → 1 / 26 | 3/3/3 | 24,507 | 25,108 | 26,026 |
| [structlog · bound-subclass](https://github.com/hynek/structlog/commit/03b514304ee4299f7532a5db45eeee6fa5d0c5f7) | 1 → 1 / 4 | 1 → 1 / 5 | 3/3/3 | 20,440 | 20,111 | 20,191 |
| [nanostores · previous-listener-argument](https://github.com/nanostores/nanostores/commit/470e36291e80b85140d2810b61e77998f4676b45) | 2 → 2 / 5 | 6 → 9 / 30 | 0/0/0 | 29,450 | 29,262 | 29,488 |

## Limits and reproducibility

- The [implementation, guidance and scoring rule](https://github.com/lstcrsdd/method-project-map/tree/d6dec6f847215e56f8cee279fad7719f01494f46) were frozen before opening the three independently prepared manifests. All twelve selected tasks were retained. This targeted sample combines stack handling and public typing problems. Repository history and model training data can overlap. All TypeScript cases came from Nano Stores. The sample cannot establish typical savings across all coding work.
- Codex CLI 0.180.0-alpha.5.1 ran `gpt-6.1-sol` with medium effort, a five-minute limit per session and up to three concurrent triples. Submission order rotated for three repeats per task. Search used shell navigation and raw test output. Both maps used identical instructions, compact test output and a 2,800-character budget. Every workflow got the same reminder about public types. Consumer snippets and grading results were withheld from the agents.
- mypy 2.5.0 targeted Python 3.12 with silent import checking. TypeScript 5.9.3 used strict NodeNext checking with `--skipLibCheck`. These probes cover selected consumer behavior. They cannot guarantee that all internal types or other API uses are correct. Usage measures coding sessions, excluding independent test and compiler runs. Summed elapsed times include map setup and overlap between sessions. No billing data was available.
- All 108 sessions completed without timeouts. Each emitted the same CLI warning about truncating the skill listing. Two clean grading passes agreed on every outcome. The recorded usage matched the completed turns. On the 36 current-version prompts the CLI, MCP and generated plugin returned identical initial context. Only the aggregate measurements and per-attempt counts are published alongside the task fixtures.

The next experiment should follow public re-exports into package-level stubs and select the specific overload or property used by the consumer. When a stack ends inside a generic validator, keep a short reference to the outer API that supplied the value. Measure both changes against fresh tasks.
