# Can the first map response include the code needed for a fix?

**Yes, in part.** On six new tasks the original direct mode passed 18/18 attempts, matching ordinary search. It used **16.3% less uncached input per verified fix** and **14.9% fewer agent calls**. The revised ranking shipped in 0.21 was tested in a separate follow-up. Neither sample is an independent validation of the [20% target](https://github.com/lstcrsdd/method-project-map/issues/12).

[Primary attempts](direct-pilot.json) · [Follow-up attempts](direct-followup.json) · [Task prompts and commits](../direct_tasks.json) · [Reproduction steps](../agent-evaluation.md#reproducing-the-direct-context-trial) · [Offline scorer](../batch_metrics.py)

## What changed

**Search** used ordinary reads, searches and raw test output. **Compact** added a 2,000-character task overview, optional session reads and compact test output. **Direct** replaced that overview with a first response of up to 2,800 characters. It looked for a named declaration or ranked candidate implementations using the symptom, then showed numbered source around matching lines. No model was used to generate map responses.

The compact and direct arms used the same instructions, available commands and checks. Their comparison isolates the change to the initial response, including the different character budget. The comparison with search measures the entire workflow. It also includes test output compression.

| Metric | Search | Compact | Direct |
| --- | ---: | ---: | ---: |
| Verified fixes | 18/18 | 17/18 | 18/18 |
| Uncached input per verified fix | 21,450 | 19,701 | 17,944 |
| Uncached input per attempt | 21,450 | 18,607 | 17,944 |
| Agent tool calls | 94 | 92 | 80 |
| Calls per verified fix | 5.22 | 5.41 | 4.44 |
| Shell commands | 94 | 111 | 87 |
| Commands per verified fix | 5.22 | 6.53 | 4.83 |
| Total input including cache reads | 3,005,700 | 2,780,620 | 2,438,319 |
| Cached input | 2,619,596 | 2,445,699 | 2,115,334 |
| Uncached input | 386,104 | 334,921 | 322,985 |
| Output tokens | 14,640 | 10,059 | 9,566 |
| Source calls | 0 | 37 | 25 |
| Initial map responses, characters | 0 | 24,450 | 38,361 |
| Shell output, characters | 480,348 | 117,417 | 78,252 |
| Standalone checks including any diff, characters | 66,806 | 3,811 | 3,807 |
| Mean seconds per attempt including setup | 32.83 | 28.28 | 27.00 |
| Mean setup seconds | 0.00 | 0.39 | 0.41 |

The percentages below compare usage per verified fix. Parentheses give paired 95% intervals for the ratio, where 1 means parity. Each denominator uses all verified attempts in the corresponding arm. Each numerator includes unsuccessful attempts.

| Per verified fix | Uncached input | Tool calls | Shell commands |
| --- | ---: | ---: | ---: |
| Direct / search | −16.3% (0.778–0.895) | −14.9% (0.809–0.892) | −7.4% (0.745–1.163) |
| Direct / compact | −8.9% (0.775–0.988) | −17.9% (0.682–0.934) | −26.0% (0.577–0.935) |

Direct took 80 tool calls against 92 for compact, **13.0% fewer across the same number of attempts**. The larger 17.9% reduction per verified fix also reflects one failed compact attempt. The corresponding token reductions were 3.6% per attempt and 8.9% per verified fix. The interval for shell commands versus search included parity.

The direct overviews added 13,911 characters compared with compact. Follow-up source requests fell from 37 to 25, and total shell output fell by 39,165 characters. These counts describe the interaction. The token figures above come from Codex usage events.

## Results by task

Each cell gives **verified attempts / 3 · total agent calls · total uncached input**. Ranked is the later run. The same six issues were used in all arms.

| Upstream fix | Parent failures | Search | Compact | Direct | Ranked |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Click, partial positional pairs](https://github.com/pallets/click/commit/74f019190968ade4214d5ecff0c6053367d964b4) | 6 | 3/3 · 17 · 74,068 | 2/3 · 18 · 66,281 | 3/3 · 14 · 58,952 | 3/3 · 13 · 61,751 |
| [Nano Stores, repeated task completion](https://github.com/nanostores/nanostores/commit/6761cd349b050d10df0d5b6b857806943a38bca7) | 1 | 3/3 · 14 · 57,682 | 3/3 · 13 · 51,397 | 3/3 · 11 · 51,083 | 3/3 · 12 · 50,952 |
| [Packaging, tablet platform tags](https://github.com/pypa/packaging/commit/17517100c95af0ffb8ad304c1cca77258c35c29b) | 1 | 3/3 · 16 · 56,044 | 3/3 · 16 · 52,642 | 3/3 · 14 · 51,701 | 3/3 · 12 · 49,286 |
| [Humanize, whole fractions](https://github.com/python-humanize/humanize/commit/08cf2c3026cfd7c553e397e1d91ea069eb2a4978) | 5 | 3/3 · 14 · 71,574 | 3/3 · 14 · 52,652 | 3/3 · 11 · 51,577 | 3/3 · 11 · 51,418 |
| [Commander.js, negative exponents](https://github.com/tj/commander.js/commit/a6bcd2ec188dd684c11076ea74747b46eb32f44c) | 20 | 3/3 · 15 · 63,989 | 3/3 · 15 · 52,628 | 3/3 · 14 · 52,190 | 3/3 · 12 · 51,444 |
| [attrs, deferred annotations](https://github.com/python-attrs/attrs/commit/97f8d175656bc03c373a1c9038048a4d312c307c) | 3 | 3/3 · 18 · 62,747 | 3/3 · 16 · 59,321 | 3/3 · 16 · 57,482 | 3/3 · 12 · 55,716 |

All 54 primary patches passed the public selection. Only compact on Click repeat 1 missed the hidden regression. Two cases supplied a partial pair after a variadic argument, followed by an optional argument. The patch accepted the input instead of reporting the missing value. Direct passed all three Click attempts. This single difference cannot establish a general quality advantage.

## Did the agent see the right lines?

A declaration heading can span hundreds of lines. The [replay](../direct_replay.py) compares only the **numbered lines actually printed** to the old side of the upstream change. For insertions it accepts either adjacent old line. The agent never saw the upstream changes or new tests. The compact response named the right file for all six tasks, without including source.

| Task | Changed regions | Direct hits | Ranked hits | Direct lines | Ranked lines |
|---|---:|---:|---:|---:|---:|
| Click | 4 | 3 | 3 | 49 | 49 |
| Nano Stores | 2 | 2 | 2 | 22 | 22 |
| Packaging | 1 | 1 | 1 | 60 | 19 |
| Humanize | 1 | 1 | 1 | 67 | 67 |
| Commander.js | 1 | 0 | 1 | 28 | 65 |
| attrs | 1 | 0 | 1 | 59 | 15 |

The first ranking found the right file for five tasks. In Commander.js it showed an unrelated option handler. In attrs it selected a different module dealing with annotations. After inspecting those misses, we gave more weight to adjacent terms and local bindings, kept mixed-case names intact and reduced the influence of long documentation blocks. We also assigned each line to the smallest mapped declaration and included module-level bindings.

The [revised ranking](https://github.com/lstcrsdd/method-project-map/tree/3016d6274af0ed61002ada03952d275000336abe) exposed at least one changed region on **6/6 tasks**, up from **4/6**. It touched 9/10 hunks in 237 numbered lines versus 7/10 in 285 lines. Both excerpts for Click started just below the first insertion point. A hit does not establish that the agent used the code, and a correct alternative patch need not touch the same lines. See the [per-hunk counts](direct-replay.json).

### Cross-check on earlier tasks

A separate [offline replay of 18 older tasks](direct-history.json) used the same clean parent and prompt per task. The shipped direct mode showed a changed region in 9/18 tasks versus 5/18 with the older `--with-source` option. It retained the seven previously visible hunks and added five, for 12/34. However, the right file appeared in 14 responses versus 17. The missing paths affected Commander.js grouped help, Click environment-variable help and Nano Stores literal keys. Both modes missed the structlog file. Total response length rose from 26,319 to 28,639 characters. No agent ran in this cross-check.

## Exploratory run of the shipped ranking

We repeated all 18 attempts with revised ranking, keeping the direct prompt instructions, character budget, fixtures and tests unchanged. The search and compact columns are the earlier controls. These later sessions ran three different tasks concurrently. The comparison is exploratory because the ranking was revised after inspecting the tasks.

| Metric | Search | Compact | Ranked |
| --- | ---: | ---: | ---: |
| Verified fixes | 18/18 | 17/18 | 18/18 |
| Uncached input per verified fix | 21,450 | 19,701 | 17,809 |
| Uncached input per attempt | 21,450 | 18,607 | 17,809 |
| Agent tool calls | 94 | 92 | 72 |
| Calls per verified fix | 5.22 | 5.41 | 4.00 |
| Shell commands | 94 | 111 | 87 |
| Commands per verified fix | 5.22 | 6.53 | 4.83 |
| Total input including cache reads | 3,005,700 | 2,780,620 | 2,225,689 |
| Cached input | 2,619,596 | 2,445,699 | 1,905,122 |
| Uncached input | 386,104 | 334,921 | 320,567 |
| Output tokens | 14,640 | 10,059 | 10,680 |
| Source calls | 0 | 37 | 23 |
| Initial map responses, characters | 0 | 24,450 | 30,726 |
| Shell output, characters | 480,348 | 117,417 | 73,492 |
| Standalone checks including any diff, characters | 66,806 | 3,811 | 3,807 |
| Mean seconds per attempt including setup | 32.83 | 28.28 | 26.40 |
| Mean setup seconds | 0.00 | 0.39 | 0.48 |

| Per verified fix | Uncached input | Tool calls | Shell commands |
| --- | ---: | ---: | ---: |
| Ranked / search | −17.0% (0.779–0.874) | −23.4% (0.717–0.813) | −7.4% (0.730–1.110) |
| Ranked / compact | −9.6% (0.785–0.977) | −26.1% (0.621–0.835) | −26.0% (0.607–0.915) |

The revised ranking passed **18/18**. It used 72 agent calls, 87 shell commands and 17,809 uncached input tokens per verified fix. This was 17.0% less uncached input per verified fix than ordinary search and 9.6% less than compact. Output increased from 9,566 tokens in the original direct arm to 10,680 in the follow-up. The original and revised rankings were tested at different times, so the improvement in visible code cannot be assigned a specific token saving.

## Practical use

Use `pmap context . --task '…' --direct` when you have distinctive symptoms, identifiers or quoted error text. Check the numbered lines before making another request. If the excerpt seems unrelated, drop `--direct` to see alternative paths or search for a literal. For a known exact symbol, `pmap source` remains the shortest route. Direct mode stays opt-in.

## Verification and limitations

- We ran two controls per revision. All six parent snapshots passed the public selection. Their held-out suites reproduced the same 36 failures twice. All upstream fixes passed twice. We copied only production files from each attempt into fresh snapshots, checked raw public and held-out results, and verified the grades twice. These are selected suites that partly overlap.
- The [primary CLI](https://github.com/lstcrsdd/method-project-map/tree/2de8516ef2c24f084e030228cb3db0742dae37f8) was frozen before launch. The runner used Codex CLI 0.180.0-alpha.5.1, `gpt-6.1-sol`, medium effort, a five-minute limit per session and fresh Git snapshots without upstream history. No search control used the map. Web search, memory reads and subagents were disabled. The environment included a global map preference and a skill inventory warning. Each arm received the same reminder about matching the test interpreter for local probes.
- One tool invocation can contain several shell commands, a wait or an edit. We counted completed tool and command events separately. The overview contributes to input and preparation time. Only follow-up calls by the agent contribute to tool counts. Elapsed time excludes the common snapshot and independent grading. Host load, concurrent background work and provider caching were uncontrolled. No monetary cost was reported.
- Uncached input equals total input less cache reads. We used 10,000 paired bootstrap draws with seed 7 and resampled whole tasks with all repeats. Six tasks provide limited evidence. These projects have appeared in earlier trials, with different fixes. Prior model exposure to public code is unknown. A separate set of at least 20 additional tasks remains open.
