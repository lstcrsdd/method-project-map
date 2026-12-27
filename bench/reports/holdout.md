# Independent trial of direct search with alternative files

**Direct 0.22 used 12.3% less uncached input per verified fix than ordinary search.** Both passed 59/60 attempts. The paired 95% interval supports a reduction of 9.1% to 15.5%, below the 20% target. The new path hints improved file discovery. Their additional token savings over 0.21 remain uncertain.

[180 attempts](holdout.json) · [Path and source coverage](holdout-replay.json) · [Tasks and pinned commits](../holdout_tasks.json) · [Frozen protocol](../holdout-protocol.md) · [Reproduction](../agent-evaluation.md#reproducing-the-independent-comparison) · [Issue #12](https://github.com/lstcrsdd/method-project-map/issues/12)

## What the first answer showed

Direct search first selects up to two excerpts. Version 0.22 can then show up to three other files as `path:line` under `Other candidates`. It can shorten the heading. The total budget stays at 2,800 characters, with at most 180 for alternatives. Explicit references or quoted matches take priority over word matches. For ordinary word matches, candidates need at least half the top score. The search runs locally without a model.

The two map versions returned the same **758 numbered source lines**. Across 11 tasks with extra suggestions, eight of the 25 added paths appeared in the upstream production changes. The other 17 are an attention cost. In nine tasks the entire response was unchanged.

| Initial response, counted once per task | Direct 0.21 | Direct 0.22 |
| --- | ---: | ---: |
| Tasks showing at least one changed file | 11/20 | 19/20 |
| Tasks showing every changed file | 10/20 | 16/20 |
| Changed files visible | 11/24 | 19/24 |
| Tasks showing any changed code | 6/20 | 6/20 |
| Upstream diff hunks overlapping printed code | 10/62 | 10/62 |

A path hit means that a filename appeared. To count a hunk, a numbered line must overlap the parent side of the upstream change. Either adjacent line counts for insertions. The replay checks every repeat and rejects any change to the excerpts. Upstream paths are a proxy. More than one patch can work.

**Location accuracy.** The eight recovered paths pointed 1, 3, 5, 6, 167, 195, 492 and 1,278 lines from the nearest upstream change. This distance check was added after inspecting the prompts. In Nano Stores’ `mixed-path`, a hint pointed six lines from the change in `deep-map/path.js`. For `inert-setter`, the hint for `src/attr/_make.py` was 1,278 lines away. Treat each number as a matching line to inspect.

**Remaining misses.** In `removed-listener`, `atom/index.js` ranked seventh among files at 47% of the leading score. Short listener wrappers outranked the implementation. For `aliased-errors` the right schema file appeared but the excerpt covered another validator. A longer list of files alone would leave this second problem in place. The next experiment should test selecting the right method within a file.

## What it cost to fix a task

Each arm made three independent attempts per task. **Search** used ordinary shell navigation and raw test output. **Direct 0.21** and **Direct 0.22** shared the same agent instructions, tools, optional session reads and compact test output. Only the initial response differed between map versions. Search versus 0.22 measures the entire workflow. Use 0.21 versus 0.22 to assess the added hints.

| Measure | Search | Direct 0.21 | Direct 0.22 |
| --- | ---: | ---: | ---: |
| Verified attempts | 59/60 | 58/60 | 59/60 |
| Uncached input per verified fix | 22,155 | 19,831 | 19,437 |
| Uncached input per attempt | 21,786 | 19,170 | 19,113 |
| Agent tool calls | 335 | 318 | 328 |
| Calls per verified fix | 5.68 | 5.48 | 5.56 |
| Shell commands | 329 | 397 | 417 |
| Commands per verified fix | 5.58 | 6.84 | 7.07 |
| Input including cache reads | 10,705,998 | 9,746,636 | 10,012,497 |
| Cached input | 9,398,863 | 8,596,414 | 8,865,695 |
| Uncached input | 1,307,135 | 1,150,222 | 1,146,802 |
| Output tokens | 54,012 | 40,607 | 44,165 |
| Elapsed seconds, summed | 2,305.4 | 2,149.8 | 2,234.0 |
| Seconds per attempt | 38.4 | 35.8 | 37.2 |
| Overview characters | 0 | 102,750 | 103,728 |
| Shell output characters | 1,192,385 | 458,722 | 434,121 |
| Standalone test output characters | 89,161 | 11,302 | 13,996 |

Uncached input equals total input less cache reads. Per-fix values divide all attempts’ usage, including failures, by the number passing both suites. Time includes map preparation and the agent session. It excludes shared snapshot setup and later grading. Sessions overlap, so the sum differs from wall time. One agent call can run several commands or include an edit. Output character counts measure shell text, which differs from model tokens. The CLI did not expose a monetary bill.

### Paired results

Each cell gives a ratio with its 95% interval. Below 1 favors the first arm. The bootstrap resamples whole tasks, retaining all modes and repeats together, with 10,000 draws and seed 7. The primary comparison is 0.22 versus ordinary search. The target requires a ratio at or below 0.80, an interval below 1 and no observed drop in the pass rate.

| Ratio per verified fix | Uncached input | Agent calls | Shell commands |
| --- | ---: | ---: | ---: |
| 0.22 / Search | 0.877 (0.845–0.909) | 0.979 (0.898–1.060) | 1.267 (1.074–1.459) |
| 0.22 / 0.21 | 0.980 (0.937–1.010) | 1.014 (0.946–1.091) | 1.033 (0.938–1.123) |
| 0.21 / Search | 0.895 (0.849–0.955) | 0.966 (0.881–1.056) | 1.227 (1.020–1.437) |

**Search versus 0.22.** The new workflow used 160,333 fewer uncached input tokens in total. It spent less across the three attempts on each of the 20 tasks. The pass count matched on every task. Agent calls fell 2.1%, with an interval spanning parity. Shell commands rose 26.7%, despite much shorter command output.

**What the hints added.** Direct 0.22 used 2.0% less uncached input per verified fix than 0.21. The interval spans a 6.3% reduction to a 1.0% increase. The difference per attempt was just 57 tokens (0.3%). Of the 20 tasks, eight used less uncached input with 0.22 and 12 used more. In the 19 tasks with equal pass counts the pooled reduction was 0.4%. One extra success occurred on a task with identical map responses.

**Where navigation changed.** In the eight tasks that recovered a changed path, the first completed shell command named an upstream path in 19/24 attempts with 0.22, up from 9/24 with 0.21. The count only captures literal paths in commands. The two versions passed all 24 attempts in this subset. Mean uncached input fell from 19,464 to 19,121. One task, `mixed-path`, saved 8,325 tokens across the three attempts, more than the entire subset’s net saving of 8,226. In `preserve-snapshots` a recovered file came with 693 more tokens per attempt. These are exploratory comparisons.

**Sensitivity.** Dropping the four Nano Stores tasks gave a 0.22 / search ratio of 0.877 (0.837–0.916), with both arms passing 47/48. Resampling all tasks together within each of the eight repositories instead of independently by task gave an interval of 0.830–0.916. Neither check changes the primary conclusion.

## Per-task outcomes

The final three columns give **mean uncached input per attempt**, including failures. Each pass count is out of three, in the order Search / 0.21 / 0.22. The two versions hit exactly the same hunks. Links identify the upstream fixes.

| Project and task | Files 0.21 → 0.22 / changed | Hits / hunks | Passed S/D/A | Search | 0.21 | 0.22 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [click · echo-control-input](https://github.com/pallets/click/commit/ac0e297ec2d7d78455a7d18ce306996e668c4a85) | 1 → 1 / 1 | 0 / 7 | 3/3/3 | 22,241 | 19,678 | 20,067 |
| [attrs · inert-setter](https://github.com/python-attrs/attrs/commit/a572c3a4c558a8b9b48cf989fcd956ab1a279439) | 0 → 1 / 1 | 0 / 1 | 3/3/3 | 21,782 | 20,135 | 19,790 |
| [commander.js · inspector-ipv6](https://github.com/tj/commander.js/commit/6320660fcbced18d458eac165f992440d45a1ae2) | 1 → 1 / 1 | 0 / 7 | 3/3/3 | 24,308 | 18,530 | 18,419 |
| [click · final-progress](https://github.com/pallets/click/commit/150d1071d69c5cdad7de78590013ffe56cf9e3bb) | 0 → 1 / 1 | 0 / 1 | 3/3/3 | 23,219 | 20,492 | 20,626 |
| [structlog · existing-clock](https://github.com/hynek/structlog/commit/c44431c544095e61163598372737c1c76a91790f) | 1 → 1 / 1 | 1 / 1 | 3/3/3 | 18,773 | 17,477 | 17,576 |
| [commander.js · inspector-wait](https://github.com/tj/commander.js/commit/130cf3a9d0dab501f295674166994b41982546a7) | 1 → 1 / 1 | 4 / 4 | 3/3/3 | 22,413 | 17,512 | 17,777 |
| [packaging · mixed-artifact-path](https://github.com/pypa/packaging/commit/fa52d7237a74effdadd4ad2627d4ca413234cac2) | 0 → 1 / 1 | 0 / 1 | 3/3/3 | 20,674 | 19,407 | 18,646 |
| [marshmallow · partial-prefix](https://github.com/marshmallow-code/marshmallow/commit/252090c7c707166cf4fcfcdc73eb4376b7bbc4b7) | 0 → 1 / 1 | 0 / 1 | 3/3/3 | 19,550 | 18,607 | 18,933 |
| [nanostores · mixed-path](https://github.com/nanostores/nanostores/commit/f231533b7047a0e5504336702ceb19688dcc060c) | 0 → 1 / 1 | 0 / 3 | 3/3/3 | 21,311 | 20,752 | 17,977 |
| [packaging · license-ref-spelling](https://github.com/pypa/packaging/commit/2c87a33f665828b7aa0f650b1b50243b3ab95695) | 1 → 1 / 1 | 1 / 1 | 3/3/3 | 19,257 | 17,878 | 18,039 |
| [attrs · frozen-message](https://github.com/python-attrs/attrs/commit/ce89f5d11feb0805da9ed10bb165238cc959f1bb) | 1 → 1 / 1 | 0 / 2 | 2/1/2 | 18,411 | 18,139 | 18,307 |
| [nanostores · removed-listener](https://github.com/nanostores/nanostores/commit/d1e42d6208947c6b68391562b1593894ea3d6e36) | 0 → 0 / 1 | 0 / 5 | 3/3/3 | 22,780 | 20,542 | 19,333 |
| [humanize · single-negative-sign](https://github.com/python-humanize/humanize/commit/c2c410c1521a3b1eb3efef52f3b06c2e42f7b92b) | 1 → 1 / 1 | 1 / 1 | 3/3/3 | 22,382 | 16,948 | 16,923 |
| [structlog · no-exception](https://github.com/hynek/structlog/commit/6f9ed85b7524cc9fc98417384497f996e4eca695) | 0 → 1 / 2 | 0 / 4 | 3/3/3 | 22,140 | 17,415 | 17,650 |
| [nanostores · previous-value](https://github.com/nanostores/nanostores/commit/3937ac78e86556ee291e9b80c176bf38ae26abc7) | 1 → 1 / 1 | 2 / 2 | 3/3/3 | 26,080 | 23,149 | 24,182 |
| [humanize · empty-enumeration](https://github.com/python-humanize/humanize/commit/0a06a3d4a12113cd5f3d0df0cfbb3e27d92499eb) | 1 → 1 / 1 | 1 / 1 | 3/3/3 | 22,016 | 16,545 | 16,588 |
| [marshmallow · aliased-errors](https://github.com/marshmallow-code/marshmallow/commit/9f751e1cef943e2ca1a77f93d3483b4a171d4303) | 1 → 1 / 3 | 0 / 7 | 3/3/3 | 23,437 | 19,854 | 21,115 |
| [nanostores · preserve-snapshots](https://github.com/nanostores/nanostores/commit/5eb6f051cbfed367043fd2ebd07b9265f5009f26) | 0 → 1 / 2 | 0 / 6 | 3/3/3 | 24,100 | 20,722 | 21,415 |
| [packaging · iterable-constraints](https://github.com/pypa/packaging/commit/9afc187996400b417b7109b1b3452d7fdcfe7696) | 1 → 1 / 1 | 0 / 6 | 3/3/3 | 21,117 | 21,444 | 20,973 |
| [marshmallow · empty-sentinel](https://github.com/marshmallow-code/marshmallow/commit/2b84b56e9a80d07b65d74811673e8e5cf46cd0f1) | 0 → 1 / 1 | 0 / 1 | 3/3/3 | 19,720 | 18,181 | 17,932 |

**Failures.** All four failed attempts were on `frozen-message` in attrs. The first attempt failed in every arm. Direct 0.21 also failed on repeat two. The public suite passed, but two hidden assertions still observed an empty exception message. A change to the class-level `args` tuple alone left the instance message empty. Both map versions had already located the right file. Success on one more repeat cannot establish improved correctness.

## Scope and limits

- The [search code and protocol](https://github.com/lstcrsdd/method-project-map/tree/951805873f5cc40b060f5ac5b938f844f783a275) were frozen before opening the candidate manifests. Three separate selectors used upstream history and test controls without running the map on candidates. The study has six named tasks, six symptoms and eight boundary cases. During screening Nano Stores `77de3cd` broke existing tests and was excluded. No submitted task was replaced after seeing map output.
- All 20 fix commits are distinct from earlier agent and impact samples. This is a purposive sample of runnable bugs. Projects and functions can recur, including two Commander.js inspector tasks and a previously studied Humanize function. These tasks can be correlated within a project. Prior model exposure to public code is unknown. The intervals quantify task variation on this sample.
- The patches target 14 Python and six JavaScript tasks. Four JavaScript tasks use TypeScript regression tests. No task requires changing production code in two languages. Generalization to larger repositories, other models, fresh projects or a real cross-language implementation remains open.
- In two control runs per revision, all public suites passed, the held-out modules reproduced 52 failures on the parents, and all passed with upstream production code. Each attempt saw only the parent and its original tests. Grading copied only production files into fresh trees and ran the public suite and one held-out upstream module separately. Success measures those checks. For example, on `preserve-snapshots` the public subset omitted two deep-map modules with changed expectations. The hidden index tests covered identity, while the separate path test module was outside the grade.
- Nano Stores declares fake-timers ^11.2.2. The primary environment used 15.5.0. With this pin the public Node reporter counted some worker modules as one check. Held-out tests ran one module per process with test isolation disabled to recover individual failure IDs. As a separate check, we repeated the controls and regraded all 36 patches with 11.2.2. Public test counts increased and the failure counts and hidden results agreed for every attempt.
- Codex CLI 0.180.0-alpha.5.1 ran `gpt-6.1-sol` with medium effort and a five-minute limit per session. The runner rotated submission order within triples with up to three concurrent triples. Each snapshot had a fresh local Git history. Web search, memory reads and subagents were disabled. The host had a global map preference and a skill inventory warning. All 180 attempts finished within the limit and ran the check command. No ordinary-search attempt invoked the map. Two independent grading passes agreed on every attempt. Only sanitized counts and task identifiers are published from the session logs.
