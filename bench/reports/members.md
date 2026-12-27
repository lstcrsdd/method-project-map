# Public type lookup on 12 real fixes

Direct 0.26 used **12.7% less uncached input per verified fix** than ordinary search. The paired 95% interval was 8.2–17.0% less. All 108 solutions passed the selected runtime tests and type checks. Compared with 0.25, the new lookup showed more relevant locations but used **0.8% more input** on average. The interval for that comparison includes parity. The 20% target remains open.

[Tasks and consumer probes](../member_tasks.json) · [108 graded attempts](members.json) · [Frozen protocol](../member-protocol.md) · [Reproduction](../agent-evaluation.md#reproducing-the-public-declaration-comparison) · [Issue #12](https://github.com/lstcrsdd/method-project-map/issues/12)

## Experiment

Three independently prepared pools supplied four fixes each. We froze [the lookup code and scoring rules](https://github.com/lstcrsdd/method-project-map/tree/f84febfce06669904de51f6943b23d591372bf93) before opening the manifests and retained all 12 fixes. None of their commit IDs appeared in the previous benchmark data. The seven repositories include four Python libraries, Nano Stores, Ky and ES Toolkit. These are targeted public type problems described in plain language. No traceback was supplied.

Each workflow had three attempts per task. The prompt warned every agent about public type checks. A fix had to pass the public tests, a separate runtime check and a private consumer compiled with mypy or TypeScript. We included uncached input from failed attempts in the numerator. The denominator counts solutions that passed all three checks.

- **Controls.** We tested each parent and its upstream fix twice on fresh copies. All 12 parents passed the public tests and failed the consumer. Only one parent also failed a runtime test, on Click's generic path type. Every upstream fix passed all three checks. Removing the negative-example suppressions on the fixed sources exposed the intended diagnostics on 5 Python and 34 TypeScript lines.
- **Type scope.** mypy 2.5.0 checked consumers targeting Python 3.12 with silent import checking. TypeScript 5.9.3 checked the consumer and imported declarations without `--skipLibCheck`. These are examples of public contracts. Other consumers and unrelated package internals can still fail.
- **Runtime scope.** Five repositories used selected upstream tests. The Python suites sometimes use the same test module on both revisions. Ky and ES Toolkit used small custom Node.js tests, two public and two private per task. The two ES Toolkit snapshots contained only the relevant production files and supporting test and declaration files. No claim is made about a full repository test run.

## Cost and quality

| Measure | Search | Direct 0.25 | Direct 0.26 |
| --- | ---: | ---: | ---: |
| Verified attempts | 36/36 | 36/36 | 36/36 |
| Passed runtime checks | 36 | 36 | 36 |
| Passed consumer check | 36 | 36 | 36 |
| Rejected only on types | 0 | 0 | 0 |
| Uncached input per verified fix | 22,639 | 19,600 | 19,763 |
| Uncached input per attempt | 22,639 | 19,600 | 19,763 |
| Agent tool calls | 190 | 176 | 177 |
| Calls per verified fix | 5.28 | 4.89 | 4.92 |
| Shell commands | 181 | 246 | 240 |
| Commands per verified fix | 5.03 | 6.83 | 6.67 |
| Input including cache reads | 6,265,539 | 5,489,376 | 5,537,274 |
| Cached input | 5,450,528 | 4,783,782 | 4,825,798 |
| Uncached input | 815,011 | 705,594 | 711,476 |
| Output tokens | 27,252 | 27,144 | 27,267 |
| Elapsed seconds, summed | 1,206.9 | 1,242.3 | 1,264.1 |
| Seconds per attempt | 33.5 | 34.5 | 35.1 |
| Overview characters | 0 | 47,259 | 51,591 |
| Shell output characters | 1,348,826 | 307,910 | 322,093 |
| Standalone test output characters | 53,955 | 6,179 | 6,227 |

Direct 0.26 used less input than search on 11 of the 12 tasks and less than 0.25 on five. Against search this saved 103,535 uncached input tokens across 36 attempts. The output token totals were nearly identical. Fewer agent calls coexisted with 32.6% more shell commands per fix because a tool invocation can contain multiple commands. Neither elapsed time nor the number of shell commands fell against ordinary search.

Ratios below one favor the first workflow. The 95% intervals resample paired whole tasks 10,000 times with seed 7. Each sampled task retains all three repeats in each workflow.

| Ratio per verified fix | Uncached input | Agent calls | Shell commands |
| --- | ---: | ---: | ---: |
| 0.26 / Search | 0.873 (0.830–0.918) | 0.932 (0.865–1.005) | 1.326 (1.170–1.497) |
| 0.26 / 0.25 | 1.008 (0.995–1.021) | 1.006 (0.944–1.075) | 0.976 (0.890–1.062) |
| 0.25 / Search | 0.866 (0.817–0.915) | 0.926 (0.866–0.984) | 1.359 (1.190–1.577) |

Grouping the bootstrap by repository gave a similar ratio against search of 0.873 (0.816–0.925). In exploratory splits, direct 0.26 used 12.9% less input on four Python tasks and 12.6% less on eight JavaScript and TypeScript tasks. The two map versions returned different initial context for nine tasks. On those nine, 0.26 used 0.7% more input than 0.25 (ratio 1.007, interval 0.990–1.023). The trial does not establish additional savings from the new lookup.

### Follow-up reads

| Source lines in shell results | Search | Direct 0.25 | Direct 0.26 |
| --- | ---: | ---: | ---: |
| Matched lines, including repeats | 4,049 | 2,233 | 2,167 |
| Lines repeated in later commands | 320 | 339 | 375 |
| Characters in repeated lines | 18,083 | 18,515 | 19,936 |

The first completed shell command named a file from the upstream change in 27 of 36 attempts with 0.25 and 31 of 36 with 0.26. The earlier location did not prevent repeated reads. The largest count for 0.26 came from Click's path conversion task, with 101 repeated lines across its three attempts.

The [read audit](../read_audit.py) matches unique stripped parent lines of at least 24 characters in completed shell output. A line repeated in a later command counts again. This excludes the initial overview, changed text and ambiguous or short lines. These are lower bounds on repeated reading.

## Where did the first answer point?

| Location measure | Direct 0.25 | Direct 0.26 |
| --- | ---: | ---: |
| Changed files mentioned | 11/21 | 13/21 |
| Changed declaration files mentioned | 3/9 | 5/9 |
| Changed regions visible inside those declaration files | 0/17 | 0/17 |
| Changed regions visible across all files | 7/102 | 10/102 |
| Tasks with a visible changed region | 4/12 | 6/12 |
| Numbered lines returned across tasks | 369 | 403 |

The [full diff replay](members-replay.json) counts a path hint toward file coverage. A region requires numbered code, allowing either adjacent line for a pure insertion. All 772 numbered lines were checked against first-parent sources.

For a separate diagnostic, two independent agents labelled relevant existing declarations from the prompts and upstream diffs without seeing map output or grades. A signature hit requires at least one of its lines in the response. In this sample all hits also showed an edited line in that range.

| [Labelled locations](member-locations.json) | Direct 0.25 | Direct 0.26 |
| --- | ---: | ---: |
| Overloads | 0/25 | 1/25 |
| Properties | 1/5 | 2/5 |
| Re-export lists | 0/1 | 0/1 |
| Other signatures and type declarations | 4/11 | 5/11 |
| All labelled ranges | 5/42 | 8/42 |
| Tasks with a hit | 4/12 | 6/12 |

Only two tasks contributed overloads. The ES Toolkit selector change alone accounts for 23 of the 25 overloads, including 15 arities of `flow`. An agent can produce a valid alternative without changing every upstream location. New declarations that had no parent signature are absent from the [labels](../member_targets.json).

- **Ky.** The new context included the optional callback `RetryOptions.shouldRetry` at line 177. Both versions already showed `ResponsePromise.bytes`.
- **ES Toolkit.** The new context showed one `maxBy` overload. The related overloads of `minBy` and `flow` remained outside the first response.
- **attrs.** The map reached the package stub and showed the `Attribute` class at line 124. Its `alias` property at line 139 was beyond the displayed excerpt.
- **Nano Stores.** Locating an exported type and locating a missing export require different evidence. The map showed related declarations in the implementation packages, but missed the root export list. It also missed the two call signatures inside the `Batched` interface.

### Separate navigation check

On [eight additional queries](public-navigation.json), 0.26 displayed **8/8 complete signatures**, compared with **0/8** for 0.25. We required the exact file and every line of the target signature in numbered code. A pointer to a method implementation alone did not count. All eight current responses explicitly marked the target line.

Two independent agents selected queries without seeing either version's results. In HTTPX they took the first four public property or overload pairs sorted by class and member, all getters. In Remeda they took the first four wildcard re-exports with documented overload examples in module-name order, alternating curried and direct calls. For example, `R.add(5)(10)` selected [the signature accepting one number and returning a function](https://github.com/remeda/remeda/blob/800d4e823054b7ee999bc8b7c061f65b6be5805a/packages/remeda/src/add.ts#L33). These short queries name the intended API. A correct answer can come from matching the name directly or following an export. No agent attempts or token savings are attributed to this check.

## Task breakdown

The first two columns after the task show the [scanner's enclosing definitions and diff regions](members-replay.json). Several type-only changes have no enclosing runtime definition. The next column counts successes out of three. The last three columns are mean uncached input per attempt.

| Project and task | Definitions 0.25 → 0.26 | Hunks 0.25 → 0.26 | Passed search / 0.25 / 0.26 | Search | 0.25 | 0.26 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [click · path-conversion-type](https://github.com/pallets/click/commit/22177f857a34e3c35ba957553853a37f23feb37e) | 3 → 3 / 4 | 4 → 5 / 9 | 3/3/3 | 27,303 | 24,743 | 25,176 |
| [nanostores · root-public-types](https://github.com/nanostores/nanostores/commit/1c5636df6829f9087f8a9a895b48a71cdf440104) | 0 → 0 / 0 | 0 → 0 / 2 | 3/3/3 | 21,330 | 18,926 | 18,872 |
| [ky · response-byte-buffer](https://github.com/sindresorhus/ky/commit/481f6f731b0c311bc2f677604aca3595558b22d1) | 0 → 0 / 0 | 1 → 1 / 1 | 3/3/3 | 19,206 | 18,151 | 18,064 |
| [attrs · resolved-alias](https://github.com/python-attrs/attrs/commit/0537788bacc6110ccabd235616e95ec4f72fa484) | 0 → 0 / 0 | 0 → 0 / 1 | 3/3/3 | 20,213 | 18,387 | 17,579 |
| [nanostores · low-level-notifications](https://github.com/nanostores/nanostores/commit/65e87bc93bf57b1f736b4ae9514fab14074fbcc1) | 0 → 0 / 0 | 0 → 0 / 4 | 3/3/3 | 22,990 | 21,808 | 22,250 |
| [ky · retry-no-decision](https://github.com/sindresorhus/ky/commit/178767e4a0307c2d6bc95adcbde0164391eea7a8) | 0 → 0 / 0 | 0 → 1 / 2 | 3/3/3 | 18,900 | 18,888 | 19,028 |
| [humanize · callable-clamp](https://github.com/python-humanize/humanize/commit/a95004512dde4e8f0269946bb4af754382347441) | 0 → 0 / 1 | 0 → 0 / 5 | 3/3/3 | 23,726 | 17,898 | 18,290 |
| [nanostores · dictionary-path-deletion](https://github.com/nanostores/nanostores/commit/29c4d783917a2bd1ef42abe621b8ff5d96dca9a3) | 0 → 0 / 0 | 0 → 0 / 8 | 3/3/3 | 23,803 | 20,941 | 20,842 |
| [es-toolkit · enum-record-keys](https://github.com/toss/es-toolkit/commit/cf6fd187244808c73a48d1263262aa85d1bb6297) | 0 → 0 / 0 | 1 → 1 / 2 | 3/3/3 | 22,634 | 17,855 | 18,207 |
| [marshmallow · context-default-type](https://github.com/marshmallow-code/marshmallow/commit/01fab376b36b094484752f9825c2fffc2ba9252c) | 2 → 2 / 30 | 1 → 1 / 41 | 3/3/3 | 19,260 | 17,865 | 17,817 |
| [nanostores · batched-task-inference](https://github.com/nanostores/nanostores/commit/05b86c906787f925955e60beb65d2ff84f31c78e) | 0 → 0 / 0 | 0 → 0 / 2 | 3/3/3 | 21,636 | 17,699 | 17,811 |
| [es-toolkit · selector-inference](https://github.com/toss/es-toolkit/commit/1708d31581fb8818be6c9b88914df8605e3e0358) | 0 → 0 / 0 | 0 → 1 / 25 | 3/3/3 | 30,670 | 22,037 | 23,223 |

## Limits and next step

- Codex CLI 0.180.0-alpha.5.1 ran `gpt-6.1-sol` with medium effort, a five-minute limit per session and up to three concurrent triples. Submission order rotated on each repeat. Search used raw test output. Both maps used identical guidance, compact tests and at most 2,800 characters of initial context. The 0.25 comparison controls for those shared features.
- The sample was selected for type problems that could be reproduced offline. Repository families overlap previous trials, and models may have encountered public code during training. Four fixes come from Nano Stores. The measured result applies to this sample.
- All 108 sessions completed without timeouts. Every session emitted the same CLI warning about truncating the skill listing. Two grading passes on clean copies agreed on all outcomes. Token totals matched completed turns. On all 36 current-version prompts the CLI, MCP and generated plugin returned byte-identical initial context. The published rows contain measurements without transcripts, patches or local paths.
- Timings include map preparation. Summed times overlap across concurrent sessions. Token figures cover the coding agents. Separate validation and compilation ran outside the model sessions. No billing data was available.

The next trial should measure whether showing the public export list for a missing symbol, the named field inside a class, and callable interface signatures reduces the need to reopen declaration files. Use fresh fixes and preserve strict type checks.
