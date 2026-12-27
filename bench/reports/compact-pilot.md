# Do shorter source reads and test summaries reduce token usage?

**Across six new fixes, the compact workflow used 12.7% less uncached input per verified fix than ordinary search and 7.8% less than adaptive context alone.** All three modes passed 18/18 attempts. Compact made more shell calls, produced more output tokens and took 2.2 seconds longer per attempt than adaptive. The [20% target](https://github.com/lstcrsdd/method-project-map/issues/12) remains open.

[54 primary attempts](compact-pilot.json) · [Task prompts and commits](../compact_tasks.json) · [Protocol and commands](../agent-evaluation.md#reproducing-the-compact-workflow-pilot) · [Offline scorer](../compact_metrics.py)

## What we compared

All tasks used fresh snapshots. Search had ordinary file reads and shell tools. Adaptive added the task-aware overview from [the previous trial](adaptive-pilot.md) and optional map queries. Compact used the **same overview**, suggested narrow source ranges with a shared task ID, advised reviewing diffs, and ran the same test command through `pmap run-tests`. It offered a direct route to full diagnostics. We measured the whole workflow. This design cannot assign the total savings to any one component.

| Metric | Search | Adaptive | Compact |
| --- | ---: | ---: | ---: |
| Verified fixes | 18/18 | 18/18 | 18/18 |
| **Uncached input per verified fix** | **21,679** | **20,519** | **18,919** |
| Total input including cache reads | 3,162,673 | 2,915,822 | 2,846,770 |
| Cached input | 2,772,445 | 2,546,479 | 2,506,224 |
| Uncached input | 390,228 | 369,343 | 340,546 |
| Output tokens | 11,046 | 10,922 | 11,570 |
| Shell commands | 92 | 98 | 117 |
| Explicit map queries | 0 | 11 | 43 |
| Source calls | 0 | 3 | 43 |
| All shell output, characters | 356,601 | 272,160 | 131,606 |
| Standalone test commands | 18 | 19 | 18 |
| Standalone test output, characters | 74,679 | 75,096 | 3,813 |
| Matched production lines | 1,445 | 1,208 | 874 |
| Repeated lines | 193 | 97 | 153 |
| Matched production characters | 70,459 | 57,973 | 41,800 |
| Repeated characters | 9,195 | 4,448 | 7,023 |
| Lines skipped by session | 0 | 0 | 10 |
| Mean seconds per attempt including setup | 29.25 | 27.98 | 30.20 |
| Mean setup seconds | 0.00 | 0.32 | 0.32 |

| Uncached input per fix | Ratio | Change | Paired 95% ratio interval |
| --- | ---: | ---: | ---: |
| Compact / search | 0.873 | −12.7% | 0.827–0.921 |
| Compact / adaptive | 0.922 | −7.8% | 0.880–0.964 |
| Adaptive / search | 0.946 | −5.4% | 0.908–0.990 |

Compact used less uncached input in all 18 matched attempts against search and in 17 of 18 against adaptive. All 54 attempted fixes ran the requested checks. There were no timeouts, retries or dropped attempts. Both independent grading passes agreed. We checked each row against its completed-turn usage, and found no map calls in the search arm.

## Results by fix

Each task ran three times per mode. Token columns show uncached input per verified fix. Percentage changes compare compact to each alternative. New failures count tests reproduced in the held-out module on the original code.

| Upstream fix | New failures | Search | Adaptive | Compact | vs search | vs adaptive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Packaging, free-threaded ABI tags](https://github.com/pypa/packaging/commit/cf2cdf099375f7e208168cd2d8880699aeef0583) | 2 | 23,456 | 24,175 | 21,179 | −9.7% | −12.4% |
| [Commander.js, option provenance](https://github.com/tj/commander.js/commit/1536d5bb9da38d1d94926aedfa31c8ece1f7dce5) | 1 | 23,496 | 21,896 | 18,393 | −21.7% | −16.0% |
| [Click, environment variable help](https://github.com/pallets/click/commit/c53d3732b98c764932e146c007146ad402acb229) | 9 | 22,295 | 20,480 | 19,685 | −11.7% | −3.9% |
| [attrs, nested validation contexts](https://github.com/python-attrs/attrs/commit/af9c510912ce604a94896cc35c27368d5baf6ae6) | 1 | 19,916 | 17,385 | 16,609 | −16.6% | −4.5% |
| [Nano Stores, literal keys](https://github.com/nanostores/nanostores/commit/9042607b5565869bfe77b45d4cf693ba389043a4) | 2 | 21,601 | 19,980 | 18,779 | −13.1% | −6.0% |
| [Humanize, rounding at a unit boundary](https://github.com/python-humanize/humanize/commit/e46732ed235019682b7bfc6c44443e247b332e95) | 5 | 19,312 | 19,198 | 18,870 | −2.3% | −1.7% |

Commander.js produced around 18,900 characters for one passing check. The compact summary used about 110. Removing that task as a sensitivity check leaves a 10.7% reduction against search and 6.0% against adaptive. Humanize had little room for savings. The primary comparison includes all six.

## Why shorter output did not eliminate duplicate reads

In the [earlier pilot](adaptive-pilot.md), a retrospective audit found 206 repeated production lines out of 2,414 matches for adaptive context. Those tasks were used for development only. This trial uses different fixes. We count a line once per completed command and count it again as repeated when a later command emits it. We require an exact unique match of at least 24 characters in the parent after removing indentation and common tool prefixes. These are command output measurements. They miss short and modified lines, can include snippets in diagnostics and do not reveal what the model read after truncation.

- **Test output** shrank by 94.9% versus adaptive. Total shell output shrank by 51.6%. The count includes all standalone check invocations, including a second invocation in the adaptive arm. No agent requested the full fallback.
- **Source output** shrank by 27.9% in matched characters versus adaptive. But repeated text rose from 4,448 to 7,023 characters, still below the 9,195 with ordinary search. Sessions filtered just one overlap of ten lines in 43 source calls. A session remembers output of `pmap source` only. A location search that prints matching lines, a source read and a diff can still show the same text three times.
- **Time and output tokens** increased by 7.9% and 5.9% versus adaptive. Extra tool calls have a cost. A team that values elapsed time most should keep this trade-off in mind.

## Follow-up with shorter searches and diffs

After seeing repeated text in the first two rounds, we tried a [separate set of 18 sessions](compact-followup.json) on the same tasks. The new instructions suggest `rg -n -o` for locations and `git diff -U0` for review, with broader context when needed. The test wrapper and task overviews stayed the same.

| Workflow | Passed | Uncached input per fix | Repeated lines | Repeated characters | Seconds per attempt |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 18/18 | 21,679 | 193 | 9,195 | 29.25 |
| Adaptive | 18/18 | 20,519 | 97 | 4,448 | 27.98 |
| Compact | 18/18 | 18,919 | 153 | 7,023 | 30.20 |
| Focused | 18/18 | 18,792 | 19 | 792 | 33.38 |

The focused prompt reduced measured repeated lines from 153 to 19, and repeated characters by 88.7% relative to compact. It used less uncached input in 11 of 18 comparisons. But the extra input reduction was just **0.7%**, with a 95% ratio interval of 0.968–1.022. Output tokens rose from 11,570 to 12,356 and time rose by 10.5%. No source call marked an overlapping range in the follow-up. Short searches and diffs avoid printing surrounding source in the first place.

The 18 later attempts all passed both grading runs. They used 338,249 uncached tokens out of 3,077,980 total input tokens, including 2,739,731 cache reads. Shell output totaled 118,518 characters across 115 commands, with 47 source calls and 3,814 characters from 18 test commands. We ran these sessions in later batches on the same six tasks without simultaneous controls. The 13.3% difference against search is exploratory. These 18 rows do not enter the primary estimate.

**Decision.** Keep both controls optional. For a known location, read the relevant range directly. For noisy suites, compact the test output before presenting it to the agent. Use location-only search and zero-context diffs when the surrounding code is already available. Expand when needed. The gain from further shrinking duplicate text alone is uncertain.

## Mechanical checks on real code

The [replay](../compact_replay.py) deliberately creates an overlap on each parent file, using the first changed hunk after the fact. A narrow read followed by a wider one returned 9,959 characters with a session versus 13,059 without one. All 102 overlapping lines were omitted once. The combined views retained every source line. After replacing the file with the upstream version, the session returned the same full range as a fresh read.

On the first parent controls, successful public output fell from 24,883 to 1,259 characters. Failing held-out output fell from 17,025 to 8,708. All 20 recorded failure names appeared at the default 2,000-character budget. Other failures or smaller limits can lose details. Use `--log NEW_FILE` for full diagnostics. Character savings here are independent of measured agent usage.

## Scope and limitations

- We used six public upstream changes across six repositories. The parent passed the selected public suites and reproduced the same 20 failures twice. The upstream changes passed twice. Agents saw only the original tests. We copied production changes into clean snapshots and graded with unfiltered test output. Passing these suites does not establish full project correctness.
- The [runner](../pilot_agent.py) used Codex CLI 0.180.0-alpha.5.1, `gpt-6.1-sol`, medium effort, a five-minute limit and an isolated workspace for each attempt. Web search, memory reads and subagents were disabled. The environment included a global map preference and a skill-list size warning across modes. The test runtime and dependency versions are listed in the [protocol](../agent-evaluation.md). Each snapshot had a local Git commit with no upstream history.
- We pinned [the tested CLI](https://github.com/lstcrsdd/method-project-map/tree/143b7f53faeba85b27965f1883ad6153f53910d5). The release also includes stricter argument checks, optional raw logging and improved failure priority at tight limits. These additions received separate tests. The session measurements used the default test-output limit and no log file.
- The primary run rotated submission order within concurrent triples. Elapsed time includes map preparation and the agent's checks, excluding fixture copies and independent grading. Host contention and provider caching were uncontrolled. Total input includes cache reads. We subtract those reads and divide by successful fixes, counting all attempts. We did not observe monetary cost.
- Paired bootstrap intervals use 10,000 draws with seed 7, resampling whole tasks with all three repeats together. Six tasks provide limited evidence. These are development results. The planned independent evaluation on at least 20 additional tasks remains open.
