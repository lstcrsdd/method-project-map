# Does an initial project map save tokens on real fixes?

**The agent found the relevant path earlier. Savings on uncached input were inconclusive.** Across 36 Codex sessions, each mode produced 18 verified fixes. Uncached input per fix fell by 0.8%. The paired 95% interval ranges from 4.1% less to 2.2% more. This pilot did not meet [issue #12](https://github.com/lstcrsdd/method-project-map/issues/12)'s 20% target.

[Attempt-level data](real-pilot.json) · [Task prompts and commits](../real_tasks.json) · [Protocol and reproduction](../agent-evaluation.md)

## Results

| Metric | Normal search | With overview | Change |
| --- | ---: | ---: | ---: |
| Verified fixes | 18/18 | 18/18 | Equal |
| **Uncached input per verified fix** | **24,570** | **24,370** | **−0.8%** |
| Total input, including cache reads | 3,194,404 | 2,876,963 | −9.9% |
| Cached input | 2,752,137 | 2,438,299 | −11.4% |
| Uncached input | 442,267 | 438,664 | −0.8% |
| Output tokens | 15,267 | 12,318 | −19.3% |
| Completed shell commands | 90 | 83 | −7.8% |
| Command output, characters | 652,183 | 505,864 | −22.4% |
| Mean elapsed seconds per attempt | 34.16 | 29.59 | −13.4% |

In all 18 mapped runs the **first** command named a production file that upstream changed. In all 18 controls it was the **second** command. No run invoked a further map command. The only delivered map content was the injected overview. Generating it took 6.32 seconds in total, included above. Most of the input reduction was cached text. Time and output differences are descriptive, with no claim about billing.

The primary ratio was 0.992, with a 95% interval of 0.959–1.022. The [calculation](../pilot_metrics.py) divides each mode's total uncached input, including failed attempts, by its total verified fixes. It resamples six tasks with replacement 10,000 times, preserving all three matched pairs within each task. There were no timeouts or excluded runs. Six tasks provide very limited evidence about other projects.

## Where the difference came from

Each row averages three attempts per arm. Negative values mean fewer uncached tokens with the overview.

| Task | Prompt type | Normal search | With overview | Change |
| --- | --- | ---: | ---: | ---: |
| Humanize, format large integers | Named function | 20,588 | 21,266 | +3.3% |
| Packaging, diagnose self-inclusion | Named function | 22,117 | 22,298 | +0.8% |
| Click, split configured option values | Symptom | 23,642 | 23,420 | −0.9% |
| Packaging, accept spaces in requirements | Symptom | 32,042 | 29,740 | −7.2% |
| Nano Stores, refresh computed stores | Module boundary | 23,626 | 24,457 | +3.5% |
| Commander.js, preserve help groups | Module boundary | 25,408 | 25,040 | −1.4% |

The overview used less uncached input in **7 of 18 pairs**. The strongest result was for the Packaging parser. Two baseline attempts initially failed a public test and revised the patch. The mapped runs avoided those particular failures. The third pair went the other way on tokens. Removing this one task reverses the overall difference to **1.0% more** uncached input with the map. This sensitivity check is exploratory.

For explicitly named functions, the overview added 2.0% across both tasks. For symptoms the measured difference was −4.5%, for module boundaries +0.9%. Each category contains only two problems. A useful next test is to start with a direct lookup for a known name, otherwise show a short overview and expand only on request.

## What ran

Each of the six [pinned upstream fixes](../real_tasks.json) had three matched pairs. Both modes saw the same source subset from the first parent, old tests, symptom description and public check script. Agents could edit existing production files. They could not see the upstream patch or the new regression cases in their working tree. Each attempt started in a fresh directory without Git history.

The baseline used ordinary search and file reads. The other mode received the real output of `pmap context . --max-chars 8000` from version 0.17.0 in the initial prompt. It also had a local `./pmap` launcher. Both modes used Codex CLI with the same model, medium reasoning effort, workspace-write sandbox and five-minute limit. Web search, memory reads and subagents were disabled. This measures the injected CLI overview workflow. It does not evaluate the MCP server, hooks or skill independently.

Before the trial the parent passed each public selection. With the upstream test module substituted, 15 cases failed on the parent and passed on the upstream fix. Both pairs of control runs agreed on the failing test names. For each agent patch we copied only production files into clean evaluation trees, then independently reran the old public selection and the held-out module. An attempt needed both to pass. The hidden module includes pre-existing cases, so the two suite sizes overlap.

| Upstream change | Public cases | Held-out module cases | Parent failures |
| --- | ---: | ---: | ---: |
| [Humanize, large integers](https://github.com/python-humanize/humanize/commit/984526c02448110a8392dde3f5e26096dfd7c729) | 240 | 234 | 2 |
| [Click, configured values](https://github.com/pallets/click/commit/c8da1fcc2cb4523c1fb5bef7f0ca82394dde1efd) | 684 | 39 | 2 |
| [Nano Stores, cleanup](https://github.com/nanostores/nanostores/commit/4a75960e739cc588fb446b6b6a7ab76e1ddbe7f3) | 20 | 7 | 1 |
| [Packaging, self-inclusion](https://github.com/pypa/packaging/commit/8efde605cc2666f4ab75e028b578b395ba288401) | 5,451 | 50 | 4 |
| [Commander.js, grouped help](https://github.com/tj/commander.js/commit/46c6f6b12829496c1bab71ab11fe00f140d4b3ff) | 78 | 29 | 2 |
| [Packaging, spaced specifiers](https://github.com/pypa/packaging/commit/5a7d3386d2777180a381eb947f21293124ce8df5) | 7,925 | 5,412 | 4 |

### Limits and deviations

- The six bugs were selected for stable local reproduction from earlier impact studies. Each upstream production fix touched just one file in the evaluated subset. Two involved module boundaries. This pilot does not establish performance on large refactors, language bridges or independent unseen projects.
- The two arms ran concurrently on one host. Submission order alternated. Provider caching and host contention were uncontrolled. Time includes map setup and the agent's own checks, excluding fixture copies and independent grading.
- The Codex environment had a global preference for Project Map even with user configuration disabled. We explicitly instructed the control to use ordinary search. We checked the recorded commands for contamination. The CLI reported a skill-list size warning in both modes. Common context overhead may dilute differences.
- CLI events lacked per-command timestamps. We report the first command explicitly naming a production path changed upstream, computed retrospectively. A search result might show the same path earlier. This is a navigation proxy.
- Some attempts issued Git commands in history-free snapshots, producing help text. Ad hoc probes also encountered a different system Python or missing optional Node dependencies. All agreed public and hidden suites ran in the pinned environment. These costs remain in the totals. Initialize a local repository with just the parent snapshot for the next trial. Also keep successful test output short in both arms.
- Uncached input equals reported input minus cached input. Output, cache reads and elapsed time are reported separately. No price or invoice was observed. A passing patch satisfies the selected checks and may still fail other upstream tests.

## Can the starting text be smaller?

This separate [local text audit](../pilot_text.py) used the same six parent trees. For each query we counted the response with `o200k_base`, then checked whether it listed the path actually changed upstream. No agent ran with these alternative prompts.

| Initial information across six tasks | Estimated tokens | Target paths listed |
| --- | ---: | ---: |
| Overview capped at 8,000 characters, as run | 12,007 | 6/6 |
| Overview capped at 2,000 | 3,289 | 5/6 |
| Overview capped at 1,000 | 1,625 | 2/6 |
| Exact-name lookup for two named tasks, 2,000-character overview otherwise | 2,394 | 6/6 |

For the two prompts that supplied an identifier, `pmap find intcomma` returned an estimated 153 tokens and `pmap find resolve_dependency_groups` returned 55. The 2,000-character overview alone omitted the dependency-group file. A single smaller limit can therefore remove useful evidence.

The mixed strategy is a **post-hoc candidate** for another paired trial. Its 80% reduction applies only to initial text. File visibility does not establish that an agent will choose the right edit, avoid further reads or use fewer tokens overall.
