# Does task context save tokens on real fixes?

**Adaptive context used 4.2% less uncached input per verified fix than the usual 8,000-character overview.** The estimated reduction against ordinary search was 6.0%, with a paired 95% interval ranging from 12.4% less to 0.9% more. All three modes passed 18/18 attempts. The [20% target](https://github.com/lstcrsdd/method-project-map/issues/12) remains open.

[54 sanitized attempts](adaptive-pilot.json) · [Prompts and commits](../real_tasks.json) · [Reproduction](../agent-evaluation.md#reproducing-the-three-mode-pilot) · [Scorer](../adaptive_metrics.py)

## What changed

We ran each task three times per mode. Search used ordinary shell tools. Overview received `pmap context . --max-chars 8000`. Adaptive received `pmap context . --task "$prompt" --max-chars 2000`. Both map modes could follow up with the same commands, search and file reads. The 8,000-character budget matches the first pilot and MCP overview. The bare CLI still defaults to 4,000.

| Metric | Search | Overview | Adaptive |
| --- | ---: | ---: | ---: |
| Verified fixes | 18/18 | 18/18 | 18/18 |
| **Uncached input per verified fix** | **24,764** | **24,298** | **23,284** |
| Total input including cache reads | 3,148,377 | 2,924,091 | 2,733,562 |
| Cached input | 2,702,630 | 2,486,732 | 2,314,457 |
| Uncached input | 445,747 | 437,359 | 419,105 |
| Output tokens | 15,042 | 11,507 | 11,831 |
| Shell commands | 91 | 89 | 84 |
| Additional Project Map calls | 0 | 0 | 5 |
| Command output, characters | 645,250 | 523,719 | 564,124 |
| Mean seconds per attempt including setup | 34.75 | 30.08 | 31.22 |
| Mean setup seconds per attempt | 0.00 | 0.36 | 0.38 |
| Median seconds to first explicit target path | 8.95 | 6.29 | 6.75 |
| First command named the target path | 0/18 | 18/18 | 11/18 |

| Uncached input per verified fix | Ratio | Change | Paired 95% interval for ratio |
| --- | ---: | ---: | ---: |
| Adaptive / search | 0.940 | −6.0% | 0.876–1.009 |
| Adaptive / overview | 0.958 | −4.2% | 0.927–0.989 |
| Overview / search | 0.981 | −1.9% | 0.909–1.046 |

All 54 sessions ran the supplied checks. All outcomes were verified twice outside the session. No attempts were excluded, timed out or retried. Adaptive used less uncached input in 12 of 18 matched comparisons with search and 13 of 18 with the overview. The overview was faster on average and named the upstream file in the first command more often. Adaptive sessions made four follow-up `show` calls and one `source` call, all on the named tasks.

## Where the savings came from

Each row shows uncached input per verified fix. The last two columns compare adaptive with each alternative. Values are rounded after aggregation. The first two tasks named functions, the next two described symptoms and the last two involved module boundaries.

| Task | Search | Overview | Adaptive | vs search | vs overview |
| --- | ---: | ---: | ---: | ---: | ---: |
| Humanize, format large integers | 20,483 | 22,023 | 20,546 | +0.3% | −6.7% |
| Packaging, diagnose self-inclusion | 21,951 | 22,973 | 20,982 | −4.4% | −8.7% |
| Click, split configured options | 22,777 | 23,028 | 22,789 | +0.1% | −1.0% |
| Packaging, parse spaced specifiers | 34,403 | 28,843 | 28,457 | −17.3% | −1.3% |
| Nano Stores, refresh derived state | 23,083 | 23,835 | 24,082 | +4.3% | +1.0% |
| Commander.js, preserve help groups | 25,886 | 25,085 | 22,846 | −11.7% | −8.9% |
| Named | 21,217 | 22,498 | 20,764 | −2.1% | −7.7% |
| Symptom | 28,590 | 25,936 | 25,623 | −10.4% | −1.2% |
| Boundary | 24,484 | 24,460 | 23,464 | −4.2% | −4.1% |
| All fallback | 26,537 | 25,198 | 24,543 | −7.5% | −2.6% |

**Two tasks drove the comparison with search.** The largest reductions were for whitespace in Packaging requirements and help groups in Commander.js. Nano Stores used 4.3% more. As a sensitivity check, omitting only the whitespace task reduces the 6.0% gap to 2.6%. Omitting both largest wins leaves adaptive 0.1% above search. All six tasks count in the primary result.

The two named tasks benefited most from switching away from the large overview as a group. Their 7.7% reduction against the overview narrowed to 2.1% against search. For the other four tasks the adaptive arm received the same text as a plain 2,000-character overview. This trial cannot separate the effects of routing, budget and subsequent navigation.

**Decision.** Keep task context opt-in. Use it when the task is known before orientation and the caller wants a short starting point. Keep ordinary search available for exact identifiers. Reuse an existing overview. Before changing defaults, test independent tasks with larger edits and compare a constant small budget alongside adaptive routing. Track follow-up reads and the raw volume of test output.

## What went into the first prompt

We reran the [text audit](../pilot_text.py) with the actual formatter on the six parent trees. The following counts are estimates with `o200k_base`, once per task. The 2,000-character overview column is a text-only comparison. There was no fourth set of agent runs.

| Estimated initial tokens | 8,000 overview | 2,000 overview | Adaptive |
| --- | ---: | ---: | ---: |
| Humanize, format large integers | 2,398 | 554 | 70 |
| Packaging, diagnose self-inclusion | 1,989 | 549 | 53 |
| Click, split configured options | 2,226 | 533 | 533 |
| Packaging, parse spaced specifiers | 1,992 | 549 | 549 |
| Nano Stores, refresh derived state | 1,209 | 601 | 601 |
| Commander.js, preserve help groups | 2,193 | 503 | 503 |
| Total | 12,007 | 3,289 | 2,309 |
| Targets visible | 6/6 | 5/6 | 6/6 |

Adaptive context cut initial map text by **80.8%** against the 8,000-character budget. Both included all six upstream paths. A flat 2,000-character limit hid the dependency group module. Using the identifier brought it back. The two shorter named responses included locations, node IDs and incoming references. The `humanize.intcomma` result was marked `[name only]` because the qualified name on the map was different. The other four prompts received ordinary 2,000-character overviews.

Only the public prompt and parent map determined the response. The formatter saw no expected filenames, fix commit, hidden tests or task class. We checked target visibility against the upstream diff after generating the responses. Shortening one message affects just part of a turn. System instructions, source reads, subsequent commands, checks and the model's output still contribute to usage.

## How we checked

- Six historical fixes across five public repositories, three repeats per mode, all fresh sessions. We reused the [first pilot](real-pilot.md) tasks for development. Each upstream change touched one production file in the evaluated subset. The sample contains two tasks per prompt type. It cannot establish performance on unseen projects or larger edits.
- We repeated the controls on clean trees. The old public suites passed, the held-out modules reproduced 15 failures twice on the parents, and all checks passed twice after the upstream changes. Each agent saw only the parent and its original tests. Grading transferred production edits into fresh trees for the public and held-out suites separately. The held-out modules include earlier tests. Passing these checks leaves other behaviour untested.
- We staged with [this pinned map](https://github.com/lstcrsdd/method-project-map/tree/fc0f99ccea2418aa08458115ed1dc0f7499a5347). The final formatter reproduced all 54 prompts byte for byte. The 36 ordinary and overview prompts also matched the earlier pilot. We did not pool usage from different trials.
- Codex CLI ran `gpt-6.1-sol` at medium effort, with a five-minute limit, isolated workspaces, web search, memory reads and subagents disabled. Each matched triple ran concurrently. Submission order rotated through all three positions. Provider caching and host load were uncontrolled. The environment included a general preference for the map and a skill-list size warning. We explicitly required ordinary search in controls and checked command logs for map use.
- Elapsed time includes context generation and the agent's own checks. Fixture copies and independent grading are excluded. Time to a target is measured at the first observed start of a completed shell command explicitly naming the upstream path. Search output or an earlier symbol lookup can already expose the path. Command character counts are raw event output and can include Git help in the history-free snapshots. The model may see truncated text.
- The main comparison divides **all input minus cached input** by successful fixes in each mode. We resampled the six whole tasks 10,000 times with seed 7, preserving all repeats and all three arms. Intervals for secondary contrasts are exploratory. Token counts are CLI telemetry. We have no invoice or per-request pricing. The trial measures injected CLI context. MCP and plugin compatibility were tested separately.
