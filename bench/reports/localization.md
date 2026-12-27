# Finding a method and the lines that need to change

**Direct 0.23 exposed the changed code on 5/12 tasks, up from 4/12.** Across 108 Codex attempts it used **11.6% less uncached input per runtime-verified change than ordinary search** (paired 95% interval, 8.3–14.6% less). This falls short of the 20% goal. Relative to 0.22, usage rose 0.8%, with an interval spanning parity. No additional token saving is established.

[Tasks and upstream commits](../localization_tasks.json) · [108 graded attempts](localization.json) · [Coverage by location](localization-replay.json) · [Frozen protocol](../localization-protocol.md) · [Reproduction](../agent-evaluation.md#reproducing-the-method-and-line-comparison) · [Issue #12](https://github.com/lstcrsdd/method-project-map/issues/12)

## Did the agent see the right code?

For each of 12 new tasks we compared the actual first response in two versions of `pmap context . --task TEXT --direct`. All three repeats matched within each version. The search used the public request and the parent source. Only after staging did the evaluator open the upstream diff.

| Initial answer | Direct 0.22 | Direct 0.23 |
| --- | ---: | ---: |
| Changed files mentioned, including hints | 10/12 | 10/12 |
| Changed declarations with some code shown | 5/15 | 6/15 |
| Changed regions with some code shown | 7/24 | 8/24 |
| Tasks showing at least one changed region | 4/12 | 5/12 |
| Tasks showing every changed region | 3/12 | 4/12 |
| Numbered lines returned | 461 | 484 |

The gain came from **one task**, `replace-metadata` in attrs. The previous answer showed `evolve`. The new answer also showed `_ClassBuilder.add_replace` and line 1111 in `src/attr/_make.py`, the single line altered upstream. No earlier hunk hit was lost. This is a small improvement on the observed tasks.

The remaining misses point to different problems. On `unlimited-locals` the excerpt reached the constructor but missed the two conditions at lines 385 and 388. On `marker-substrings` the prompt named an exception and the map returned its definition, missing the code that raises it. On `boolean-milliseconds` the map offered the named class and its base in the same file while the fix lived in a helper in another module. The next comparison should test following the evidence from an exception or public API to a specific implementation while guarding against unrelated helpers.

### How coverage was counted

A file counts when a path appears. Each diff hunk is matched to the smallest parent method, function or class enclosing its full span, deduplicating by file and range. Module-level or cross-boundary changes can still count as hunks. Only printed, numbered source lines contribute to declaration or hunk coverage. For an insertion, either neighboring line counts as a hunk hit and both must fit to identify the enclosing declaration. A header such as `match L42` is a navigation cue. Upstream changes provide a reference, and other valid solutions can touch different code.

### What changed in 0.23

The ranker considers class and module names alongside the matched code. It can promote a helper called by two distinct, short, strongly matching wrappers through resolved calls. A symptom naming a subclass can also surface a resolved base in the same file. Two strong matches can share the 2,800-character budget. File hints retain a separate ranking. For named arguments, the search favors branches that use them. None of the 12 prompts used an explicit `argument=value` pattern, so this trial cannot measure that feature’s token effect.

On the [20 earlier tasks used for development](localization-development.json), the new response showed a changed region in 11/20 tasks, up from 6/20 in [0.22](holdout-replay.json). Hunk hits rose from 10/62 to 22/62, with a changed file still visible in 19/20 tasks. The larger gain on development tasks is a reason to report the new sample separately.

## Cost of a verified change

Search used ordinary shell navigation and raw test output. Both map arms received direct excerpts, the same navigation instructions, optional session reads and compact test output. Only the initial answer varied between map versions. Search versus 0.23 measures the whole workflow. Comparing 0.23 with 0.22 isolates the search changes.

| Measure | Search | Direct 0.22 | Direct 0.23 |
| --- | ---: | ---: | ---: |
| Passed runtime checks | 36/36 | 36/36 | 36/36 |
| Uncached input per verified fix | 22,073 | 19,363 | 19,515 |
| Uncached input per attempt | 22,073 | 19,363 | 19,515 |
| Agent tool calls | 186 | 210 | 194 |
| Calls per verified fix | 5.17 | 5.83 | 5.39 |
| Shell commands | 179 | 295 | 284 |
| Commands per verified fix | 4.97 | 8.19 | 7.89 |
| Input including cache reads | 5,995,526 | 6,328,355 | 5,959,408 |
| Cached input | 5,200,904 | 5,631,286 | 5,256,877 |
| Uncached input | 794,622 | 697,069 | 702,531 |
| Output tokens | 30,380 | 24,900 | 25,109 |
| Elapsed seconds, summed | 1,231.7 | 1,227.2 | 1,225.0 |
| Seconds per attempt | 34.2 | 34.1 | 34.0 |
| Overview characters | 0 | 60,432 | 63,807 |
| Shell output characters | 708,498 | 302,027 | 317,326 |
| Standalone test output characters | 95,942 | 15,739 | 14,822 |

Uncached input equals total input less cache reads. Usage includes all attempts. A verified change must pass both the agreed public suite and a held-out upstream module on fresh copies. Only production edits carry over. The elapsed time includes preparing the map and running the agent, excluding shared snapshot preparation and independent grading. Sessions overlap. One agent tool invocation can contain multiple commands or edits. Shell output characters and model tokens measure different quantities. No monetary cost was available.

### Paired comparisons

Each cell gives a ratio per verified change with its 95% interval. A value below 1 favors the first arm. The paired bootstrap draws whole tasks 10,000 times with seed 7, keeping all modes and repeats together. The primary goal is a 0.23 / Search ratio at or below 0.80 for uncached input, an interval below 1 and no observed drop in pass rate.

| Ratio per verified fix | Uncached input | Agent calls | Shell commands |
| --- | ---: | ---: | ---: |
| 0.23 / Search | 0.884 (0.854–0.917) | 1.043 (0.950–1.136) | 1.587 (1.332–1.904) |
| 0.23 / 0.22 | 1.008 (0.994–1.025) | 0.924 (0.844–1.000) | 0.963 (0.907–1.020) |
| 0.22 / Search | 0.877 (0.841–0.915) | 1.129 (1.039–1.227) | 1.648 (1.419–1.963) |

**What changed in practice.** Compared with ordinary search, 0.23 used 92,091 fewer uncached input tokens across 36 attempts. It spent less on each task in aggregate. It also used 4.3% more agent calls and 58.7% more shell commands. Most of the input including cache reads was cached. The 11.6% figure applies specifically to the uncached portion.

Compared with 0.22, 0.23 used 152 more uncached input tokens per runtime-verified change. The interval ranges from 0.6% less to 2.5% more. Agent calls fell from 210 to 194, but their interval reaches parity. On the only newly covered task, `replace-metadata`, 0.22 and 0.23 used almost the same input. Five tasks had byte-identical initial map responses, including `clone-fallback`, which accounted for 4,209 of the 5,462 additional uncached tokens. Variation between agent attempts matters even with identical inputs.

**Sensitivity.** Dropping the related `clone-fallback` task yields ratios of 0.886 versus search and 1.002 versus 0.22. Dropping all four Nano Stores tasks gives 0.908 and 0.998. Resampling the six repositories as units gives a 0.23 / Search interval of 0.857–0.929. These secondary checks leave the primary conclusion unchanged.

### A type mismatch the runtime checks missed

The primary grade covers the agreed runtime checks. **A separate TypeScript probe failed on all nine `initial-value` attempts.** All three arms updated `atom/index.d.ts` in addition to the JavaScript implementation. This declaration was outside the runtime grader’s production filter. Upstream allows `ReadableAtom<Value>.init` to be `undefined`. All nine attempts declared it as `Value` alone. The prompt requested runtime behavior and did not specify the exact type contract.

The following consumer compiled against the upstream fix and produced TS2322 at line 4 on every agent patch. We used TypeScript 5.9.3 with `tsc --noEmit --strict --target ES2022 --module NodeNext --skipLibCheck check.ts` on separate copies of the declarations, after grading.

```ts
import type { ReadableAtom } from './atom/index.js'
declare const store: ReadableAtom<string>
const initial: string | undefined = store.init
const absent: typeof store.init = undefined
```

Adding this post-hoc check leaves **33/36 passing attempts per arm**. Keeping the usage of all attempts raises the input per success to 24,079 for search, 21,123 for 0.22 and 21,289 for 0.23. The relative ratios are unchanged. The published rows retain the original grades. Future trials should include consumer type checks before launch for public API changes.

### Per-task results

Pass counts are out of three in the order Search / 0.22 / 0.23. The last three columns show mean uncached input per attempt. Each task links to its upstream change.

| Project and task | Definitions 0.22 → 0.23 | Hunks 0.22 → 0.23 | Passed S/A/L | Search | 0.22 | 0.23 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [click · nested-suggestions](https://github.com/pallets/click/commit/b7cf06970e40a3144eb963ff34ed7c38934afb40) | 0 → 0 / 1 | 0 → 0 / 4 | 3/3/3 | 23,816 | 20,287 | 20,179 |
| [attrs · replace-metadata](https://github.com/python-attrs/attrs/commit/f53fc5440d7f86aac4328aec7a563eb48634177f) | 0 → 1 / 1 | 0 → 1 / 1 | 3/3/3 | 20,150 | 18,840 | 18,839 |
| [nanostores · missing-prior-state](https://github.com/nanostores/nanostores/commit/7db5c5d2014e76be2434896412d3cd73452918ab) | 1 → 1 / 1 | 1 → 1 / 1 | 3/3/3 | 22,971 | 18,881 | 18,552 |
| [packaging · inherited-headers](https://github.com/pypa/packaging/commit/b1c439b0f1fb1a8c541a5f0770946983c5d38b8c) | 0 → 0 / 2 | 0 → 0 / 2 | 3/3/3 | 21,453 | 19,826 | 19,660 |
| [marshmallow · appended-records](https://github.com/marshmallow-code/marshmallow/commit/94234acd1a98e5fd8b21ba3e8f78ac87a4996949) | 0 → 0 / 1 | 0 → 0 / 2 | 3/3/3 | 19,455 | 18,907 | 19,091 |
| [nanostores · subscriber-order](https://github.com/nanostores/nanostores/commit/c6765a1be4525c3fa1f3840785caf272152232bc) | 1 → 1 / 1 | 2 → 2 / 2 | 3/3/3 | 26,127 | 20,206 | 21,389 |
| [click · zero-palette](https://github.com/pallets/click/commit/8a4ce842564ae94ab050062db8525196ad476c19) | 1 → 1 / 2 | 3 → 3 / 5 | 3/3/3 | 20,781 | 19,300 | 19,475 |
| [structlog · unlimited-locals](https://github.com/hynek/structlog/commit/6f822dc6caba09bf9b0f712c8cd8eed552dd9e48) | 1 → 1 / 1 | 0 → 0 / 2 | 3/3/3 | 20,905 | 20,323 | 19,970 |
| [nanostores · initial-value](https://github.com/nanostores/nanostores/commit/cef9b7a76bb404254106dfbb6646119f2eeff9a6) | 0 → 0 / 1 | 0 → 0 / 1 | 3/3/3 | 22,773 | 20,125 | 20,023 |
| [packaging · marker-substrings](https://github.com/pypa/packaging/commit/bddb69038b25b974bdf27d06d500dc05b1f8f97e) | 0 → 0 / 2 | 0 → 0 / 2 | 3/3/3 | 22,686 | 18,568 | 18,577 |
| [marshmallow · boolean-milliseconds](https://github.com/marshmallow-code/marshmallow/commit/72ac4a04208ff24df0a9694d9b03b78b1c5a2e6a) | 0 → 0 / 1 | 0 → 0 / 1 | 3/3/3 | 20,136 | 18,013 | 17,940 |
| [nanostores · clone-fallback](https://github.com/nanostores/nanostores/commit/7c5d7647a349e3df427e8da20a8f62e0b0b5552a) | 1 → 1 / 1 | 1 → 1 / 1 | 3/3/3 | 23,619 | 19,080 | 20,483 |

## Scope and checks

- The [search and trial plan](https://github.com/lstcrsdd/method-project-map/tree/1ee56b53970e8992f5be8256bcdca4bb6acd54f0) were pinned before the developer opened the three independently prepared manifests. All 12 commits are new to the agent and impact samples. Selection required reproducible upstream checks. This is a small, deliberately selected sample, with recurring repositories and functions. Prior training exposure is unknown.
- Eight tasks target Python in Click, attrs, Packaging, marshmallow and structlog. Four target JavaScript in Nano Stores with TypeScript tests. These check runtime behavior. The study includes API changes such as adding the initial store value and ordering subscriber notifications. The `clone-fallback` task revisits a deep-map issue from the earlier study, with deeper nesting and a different fallback contract.
- All parent public checks passed. The child modules reproduced 68 failures on parent code per control round and passed with upstream production changes. We ran both controls twice. The suites overlap and some individual modules dominate the counts. Only the selected child module is held out. For example, `initial-value` uses the child map test and `boolean-milliseconds` uses the child helper test. Neither covers all modified upstream tests.
- Nano Stores used fake-timers 11.2.2 throughout. Two tasks declared a 15.x range. Repeating controls and grading all 18 affected patches with 15.5.0 preserved the hidden results and public failure counts. Some public modules were then reported as one check.
- Codex CLI 0.180.0-alpha.5.1 ran `gpt-6.1-sol` with medium effort and a five-minute limit. Three fresh sessions per arm and task ran in rotated triples. Up to three triples ran concurrently. Web search, memory reads and subagents were disabled. Agent workspaces had a single parent snapshot without upstream history. The host had a global map preference and a skill inventory warning. All 108 sessions completed and ran the check command. No ordinary-search session invoked the map. Two independent grading passes agreed on every attempt. Only sanitized telemetry and public task metadata are included.
- After freezing the trial, a separate synthetic TypeScript test exposed a case where an exact method and adjacent argument matched the signature more strongly than the guard. The release includes a fix. We regenerated all 12 answers with the final CLI, MCP and plugin and verified byte equality with all 36 staged 0.23 contexts. The earlier 20-task replay also retained the same coverage and character counts.
