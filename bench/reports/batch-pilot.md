# Do batched reads and test review reduce agent calls?

**Batch ran 40 fewer shell commands than compact but used five more agent calls and 5.2% more uncached input per verified fix.** Both workflows passed 15 of 18 attempts. Search passed 16. The [issue #12](https://github.com/lstcrsdd/method-project-map/issues/12) target remains open. Keep the shortcuts optional.

[54 primary attempts](batch-pilot.json) · [18 exploratory attempts](batch-followup.json) · [Task prompts and commits](../batch_tasks.json) · [Protocol and commands](../agent-evaluation.md#reproducing-the-tool-call-pilot) · [Offline scorer](../batch_metrics.py)

## What counted

We asked Codex to fix six further real regressions, three times per workflow, on the same parent snapshots. **Search** used ordinary file reads, searches and raw test output. **Compact** repeated the [previous workflow](compact-pilot.md) with a task-aware overview, optional session reads and compact tests. **Batch** offered short matching definitions in the first response, suggested one bundle for several source locations and combined the same tests with a whitespace check and short Git diff.

One agent tool call can launch several shell commands, apply a patch or wait for work. We counted completed tool invocations and shell commands separately. The test wrapper runs Git internally, so a lower command count need not imply less work. The initial overview is included in input and preparation time. All failures and retries count toward usage.

| Metric | Search | Compact | Batch |
| --- | ---: | ---: | ---: |
| Verified fixes | 16/18 | 15/18 | 15/18 |
| Uncached input per verified fix | 25,073 | 23,094 | 24,298 |
| Uncached input per attempt | 22,287 | 19,245 | 20,248 |
| Agent tool calls | 95 | 95 | 100 |
| Calls per verified fix | 5.94 | 6.33 | 6.67 |
| Shell commands | 93 | 120 | 80 |
| Commands per verified fix | 5.81 | 8.00 | 5.33 |
| Total input including cache reads | 3,111,144 | 2,908,585 | 3,131,414 |
| Cached input | 2,709,981 | 2,562,178 | 2,766,950 |
| Uncached input | 401,163 | 346,407 | 364,464 |
| Output tokens | 12,373 | 11,547 | 11,533 |
| Source calls | 0 | 40 | 0 |
| Bundle calls | 0 | 0 | 33 |
| Checks with Git review | 0 | 0 | 21 |
| Shell output, characters | 385,495 | 167,624 | 218,978 |
| Standalone checks including any diff, characters | 44,939 | 4,861 | 18,263 |
| Mean seconds per attempt including setup | 31.13 | 30.65 | 33.09 |
| Mean setup seconds | 0.00 | 0.30 | 0.29 |

The following percentages compare totals per verified fix. Parentheses give paired 95% intervals for the ratio. A ratio of 1 means parity.

| Per verified fix | Uncached input | Tool calls | Shell commands |
| --- | ---: | ---: | ---: |
| Batch / search | −3.1% (0.850–1.272) | +12.3% (0.946–1.493) | −8.2% (0.768–1.245) |
| Batch / compact | +5.2% (1.014–1.100) | +5.3% (0.889–1.232) | −33.3% (0.500–0.874) |

Batch spent 9.1% less uncached input per **attempt** than search. Once failed attempts were charged to successful fixes, that difference shrank to 3.1% and the interval included parity. Compact spent 7.9% less per verified fix than search (ratio interval 0.792–1.203), also inconclusive. The primary comparison lost one verified fix and provides no evidence for a default change.

## Where the calls went

- All 18 batch attempts used a bundle and reviewed the test result with Git. Across 33 bundle invocations, ten command outputs showed truncation. Three requests in Commander.js included an unmapped `package.json` and discarded otherwise valid reads in the frozen primary CLI. Six commands tried a missing `python` executable. These costs remain in the totals.
- The initial response included source for Humanize and Nano Stores. In Humanize, batch used 60,935 uncached tokens against 52,133 for compact. More code up front did not guarantee fewer follow-up calls. In Nano Stores, batch reduced calls from 20 to 15 and shell commands from 26 to 9, with 4.2% more uncached input than compact.
- Every primary patch passed the selected public tests. **All eight hidden failures came from Click.** The unsuccessful patches treated two names on the same option as harmless aliases. Opposite forms of a boolean flag can share the option object. The held-out `secondary` case required a normalization collision to raise an error. Only search on repeat 1 distinguished the two forms. This small sample cannot establish that navigation caused the difference.

## Per-task outcomes

Each cell gives **verified attempts / 3 · total agent calls · total uncached input**, including unsuccessful attempts. The grouped column is the later exploratory run. Each row represents one independent task for resampling.

| Upstream fix | Parent failures | Search | Compact | Batch | Grouped |
| --- | ---: | ---: | ---: | ---: | ---: |
| [attrs, weak proxies](https://github.com/python-attrs/attrs/commit/35eb9d15f8ed9523426c4179016e82fb40b29ea0) | 1 | 3/3 · 15 · 64,364 | 3/3 · 17 · 60,807 | 3/3 · 16 · 59,854 | 3/3 · 20 · 64,071 |
| [Commander.js, Unicode option names](https://github.com/tj/commander.js/commit/a9f06ddfe1a97c932579370a1b4e727f7fa511a7) | 1 | 3/3 · 15 · 71,597 | 3/3 · 13 · 52,790 | 3/3 · 14 · 56,269 | 3/3 · 11 · 57,824 |
| [Click, case-insensitive collisions](https://github.com/pallets/click/commit/7e2545f4d99bf0233020e6e1c04d2f4e2f46b259) | 3 | 1/3 · 18 · 66,150 | 0/3 · 18 · 61,831 | 0/3 · 21 · 65,509 | 2/3 · 28 · 76,018 |
| [Humanize, rounding at a scale boundary](https://github.com/python-humanize/humanize/commit/ca892b368a535a79cc5e2181d052245b94fd6652) | 1 | 3/3 · 16 · 71,721 | 3/3 · 13 · 52,133 | 3/3 · 14 · 60,935 | 3/3 · 20 · 69,039 |
| [Nano Stores, failed effect setup](https://github.com/nanostores/nanostores/commit/79a749d8d1c3f4f60458fb5b8fb9a2444d28302a) | 2 | 3/3 · 15 · 62,918 | 3/3 · 20 · 57,883 | 3/3 · 15 · 60,326 | 3/3 · 12 · 63,924 |
| [structlog, restored loggers](https://github.com/hynek/structlog/commit/c6e7cad18ffe91febf2b97dac03a465134b1a5d1) | 18 | 3/3 · 16 · 64,413 | 3/3 · 14 · 60,963 | 3/3 · 20 · 61,571 | 3/3 · 25 · 71,019 |

## Exploratory follow-up

After inspecting initial attempts, we ran another 18 sessions with explicit guidance to group independent searches and reads in one tool call, use focused ranges, check every requirement and probe edge cases if necessary. The prompt mentions `python3` and Node. The [follow-up CLI](https://github.com/lstcrsdd/method-project-map/tree/aff33f9f3d2868f05d5d2429df6c0d68626d47c0) shares the source budget across sections and warns about unmapped references alongside valid results. These changes were tested together. No task prompt or grading criterion changed.

| Metric | Search | Compact | Grouped |
| --- | ---: | ---: | ---: |
| Verified fixes | 16/18 | 15/18 | 17/18 |
| Uncached input per verified fix | 25,073 | 23,094 | 23,641 |
| Uncached input per attempt | 22,287 | 19,245 | 22,328 |
| Agent tool calls | 95 | 95 | 116 |
| Calls per verified fix | 5.94 | 6.33 | 6.82 |
| Shell commands | 93 | 120 | 124 |
| Commands per verified fix | 5.81 | 8.00 | 7.29 |
| Total input including cache reads | 3,111,144 | 2,908,585 | 3,764,859 |
| Cached input | 2,709,981 | 2,562,178 | 3,362,964 |
| Uncached input | 401,163 | 346,407 | 401,895 |
| Output tokens | 12,373 | 11,547 | 25,554 |
| Source calls | 0 | 40 | 0 |
| Bundle calls | 0 | 0 | 33 |
| Checks with Git review | 0 | 0 | 20 |
| Shell output, characters | 385,495 | 167,624 | 286,050 |
| Standalone checks including any diff, characters | 44,939 | 4,861 | 17,612 |
| Mean seconds per attempt including setup | 31.13 | 30.65 | 50.38 |
| Mean setup seconds | 0.00 | 0.30 | 0.31 |

| Per verified fix | Uncached input | Tool calls | Shell commands |
| --- | ---: | ---: | ---: |
| Grouped / search | −5.7% (0.831–1.031) | +14.9% (0.924–1.353) | +25.5% (1.132–1.357) |
| Grouped / compact | +2.4% (0.702–1.203) | +7.7% (0.743–1.440) | −8.8% (0.613–1.263) |

The follow-up passed **17/18**, including Click repeats 1 and 2. Repeat 3 checked a negative spelling against a separate option but missed the collision between opposite forms of the same flag. More checks do not guarantee that the exact requirement is covered.

Grouped used 116 calls and 124 shell commands. Uncached input per verified fix was 5.7% less than search and 2.4% more than compact. Both token intervals include parity. Some additional probes used the system Python 3.9 first. We reproduced import failures on Click and structlog with that interpreter and successful imports with the suite's Python 3.14. All such retries remain in the measurements. The shipped skill advises using the suite's runtime for local probes.

**Practical choice.** Bundle small ranges when their locations are already known. Use the combined review when you would otherwise request both the tests and the diff. Keep compact mode for a single known location or a noisy suite. Treat checks for untested requirements as part of the task even when they take another call.

Output tokens more than doubled relative to compact (25,554 versus 11,547), and mean elapsed time grew from 30.65 to 50.38 seconds. The 5.7% point estimate for uncached input versus search does not establish a lower overall cost.

We reused the primary search and compact controls for the exploratory comparisons. The sessions ran later, in groups of three different tasks. The order and provider cache conditions could differ from the primary trial. These observations cannot isolate the effect of the guidance or independently validate it.

## Mechanical checks on real code

The [replay](../batch_replay.py) deliberately requested two overlapping ranges around the first changed hunk in each upstream project. Six combined reads returned all requested lines once in 7,361 characters versus 9,972 for twelve separate reads. A second check paired each parent failure log with its upstream production diff. The default 2,000-character review showed all 26 failure names. Three reports clipped other text. These checks measure response contents separately from Codex token usage.

## Limits and reproduction

- The six parent snapshots passed their selected public suites and reproduced the same 26 held-out failures twice. The upstream fixes passed both suites twice. Agents saw only the old tests. The evaluator applied only existing production files to clean snapshots and ran both suites with raw output. The suites overlap and cover a subset of each project.
- We used Codex CLI 0.180.0-alpha.5.1, `gpt-6.1-sol`, medium effort and a five-minute limit per session. Every workspace had a single local Git commit with no upstream history. Web search, memory reads and subagents were disabled. The environment included a global map preference and a skill inventory warning. The control explicitly required ordinary search. No control used the map.
- The [primary CLI](https://github.com/lstcrsdd/method-project-map/tree/6910e779bb534485610182e8492372996faf11cc) was frozen before launch. The shipped code also handles empty modules and physical line numbers across form feeds. These cases were checked separately. See the [protocol](../agent-evaluation.md#reproducing-the-tool-call-pilot) for versions, staging, audit fields and how to recompute the comparisons.
- Primary triples rotated submission order. Elapsed time includes preparation of the overview and the agent's own checks. Fixture copies, common Git initialization and independent grading were excluded. Host load, provider caching and prior model exposure to public code are uncontrolled. The CLI did not report monetary cost.
- We subtracted cached input from total input. All per-fix ratios use total usage divided by verified fixes. Intervals resample whole tasks with all repeats together, using 10,000 paired draws and seed 7. Six tasks give limited precision. The independent evaluation on at least 20 additional tasks remains open.
