# Does Project Map help an agent finish a real fix?

This protocol was set before the [first real-fix pilot](reports/real-pilot.md) for [issue #12](https://github.com/lstcrsdd/method-project-map/issues/12). The [earlier measurements](reports/context-cost.md) cover lookup size and historical test recommendations. The [independent comparison](reports/holdout.md) covers 20 further tasks in eight repositories.

## A verified fix

A developer should be able to describe a symptom, find the relevant code, follow a dependency, and check a change. Success means the agent's patch passes both a hidden regression test and the pinned project's agreed regression suite. An equivalent patch counts even if it differs from upstream.

Start with six public fixes across at least three repositories. Include two tasks with an exact name, two described by symptoms and two involving a boundary such as a package export or a language bridge. Use the pilot to debug the trial and develop the workflow. Reserve at least 20 other tasks from five or more repositories for a final check. Keep those prompts, labels and fixes out of development.

## Before opening an agent session

1. Record each upstream parent, fix, runtime, lockfile, test commands, resource limits and a symptom-only prompt. Confirm the parent passes the existing suite. Run the hidden regression twice against each revision and require a repeatable failure followed by a pass.
2. Export a clean parent tree without Git history, fix references, solutions or new tests. If the task requires a Git diff, initialize a local repository with just that snapshot. Keep the evaluator outside the agent workspace. Run in isolation without network access or credentials.
3. Freeze the model, reasoning effort, time limit and tool permissions. Give both arms the same editor, shell, search tools and test commands. Use independent sessions and clean copies. Rotate which mode runs first. Record deviations and avoid sharing mutable caches between workspaces.

## Compare matched attempts

Run each pilot task three times per arm. The baseline uses normal search and file reads. The other arm adds the documented Project Map workflow. Include the scan, any injected overview, skill instructions and hook output in the measured run. Record whether the agent actually used the map. Keep non-use in the assigned arm.

For an exact name, allow direct search. For a symptom, try a short list of entry points, evidence and line ranges that can expand on request. After an edit, check callers, cross-language consumers and the first relevant tests. A user should be able to inspect why each item was selected and see where coverage is uncertain.

Before a larger trial, test a clean install, first lookup, edit, refresh and removal through the CLI and plugin. Check the same fixture through MCP and the skill, including a missing grammar. Measure each delivery method separately if the instructions or available tools differ.

## What to publish

For each attempt record a task ID, mode, repeat, tool versions, completion status, hidden and existing test outcomes, tool calls, time to the first relevant file, total elapsed time, total input, cache reads, uncached input, output and any provider-reported cost. Use null for unavailable values. Publish the task manifest after the evaluation, aggregate counts and sanitized results. Keep raw transcripts, machine paths and credentials private.

For each arm, divide **all uncached input tokens spent** by **the number of verified fixes**. Include failures, timeouts and retries in the numerator. Each independent trial can earn at most one success. With zero successes or incomplete usage, mark the comparison inconclusive. Record harness failures separately and rerun matched pairs under the same settings.

The target is a reduction of at least 20% without a lower observed pass rate. Report paired 95% intervals by resampling whole tasks with both arms and all repeats together. Publish results by repository and task type, including every regression. If the interval for the usage ratio includes 1, report the uncertainty. Check elapsed time, output, actual cost where available and lost failing tests separately. A smaller prompt alone does not establish a cheaper fix.

## Reproducing the first pilot

The [six-task manifest](real_tasks.json) gives the prompts, public regression files, expected counts and upstream commits. Each workspace contains a subset of the first parent with the source tree, old tests and files needed to run them. The agent sees a `check` script. The held-out evaluator runs the old public selection separately, then replaces one test module with its upstream counterpart in another fresh tree. That module also contains existing tests. Do not add its entire test count to the public count. Nano Stores and Commander.js use Node's built-in runner and a dependency-free subset of their suites. The Humanize source export needs a generated version placeholder.

### Inspect results without an agent account

From the repository root, recompute the primary metric and paired interval with the Python standard library alone.

```sh
python3 bench/pilot_metrics.py bench/reports/real-pilot.json
```

A row records one attempt. `tools` counts completed shell commands, including combined commands as one. `map_calls` counts explicit pmap navigation commands after the overview. `first_path_command` is the index of the first shell command that explicitly mentions a path changed by the upstream fix. This diagnostic is computed after the agent finishes. `command_chars` counts raw command output characters in CLI events. `check_only_chars` covers standalone `./check` invocations. `git_help_pages` counts Git diff usage banners. These describe what tools returned. The model may see truncated text. `order` is submission order within a concurrent pair. `seconds` includes `setup_seconds` and the Codex process through its final answer. The common workspace copy and independent grading are excluded.

### Repeat the runs

Use disposable, isolated environments for upstream code and agent patches. Keep private data and credentials out of the workspaces and run verification without network access. The scripts use clean snapshots, a reduced test environment and Codex workspace-write mode. The Python evaluator itself is not a security sandbox. Only use trusted fixtures and inspect proposed patches before executing them. Keep all raw logs private. Publish only reviewed, sanitized rows.

The pilot used macOS, Python 3.14.8, pytest 9.0.2 with plugin autoload disabled, Node 24.24.0, ripgrep 16.0.0, Codex CLI 0.180.0-alpha.5.1 and `gpt-6.1-sol` with medium effort. The map ran from [the pinned source](https://github.com/lstcrsdd/method-project-map/tree/f8c542f113a95870273f8404d8b3296d4ec938ff) with tree-sitter 0.26.0, tree-sitter-typescript 0.23.2 and tree-sitter-javascript 0.25.0. Use a separate install with the optional language grammars. The tokenizer for the optional text audit was tiktoken 0.14.0 with `o200k_base`.

Set `clones` to a directory with Git clones named `humanize`, `click`, `nanostores`, `packaging` and `commander.js` containing the manifest commits and first parents. Set `pmap` to the absolute path of the pinned launcher. Use the same test interpreter for preparation and grading. Keep the temporary workspace directories available until grading is complete.

```sh
set -e
clones=/path/to/clones
pmap=/absolute/path/to/pmap
out=$(mktemp -d)
python3 bench/real_fixes.py "$clones" "$out/controls"
python3 bench/pilot_agent.py stage "$out/run" --clones "$clones" --pmap "$pmap"
```

The following **launches 36 model sessions** using the signed-in Codex CLI. Review the staging results first. For a smaller smoke run, `--start 0 --stop 1` selects just the first pair. Continue with `--start 1` on the same staged set. Existing event files are never overwritten by the launcher.

```sh
python3 bench/pilot_agent.py launch "$out/run"
python3 bench/grade_pilot.py "$clones" "$out/run" > "$out/attempts.json"
python3 bench/pilot_metrics.py "$out/attempts.json"
```

To reproduce only the post-hoc text comparison, use the same test environment with tiktoken installed and run `python3 bench/pilot_text.py "$clones" "$pmap"`. It uses local Git objects and launches no agent. Only the six trial prompts and the initial source trees inform the queries. The script looks at the upstream diff after generating the text to check which filenames were visible.

## Reproducing the three-mode pilot

The [adaptive trial](reports/adaptive-pilot.md) reuses the manifest and test environment. All three arms ran again. To score the [published rows](reports/adaptive-pilot.json) offline, run the following command.

```sh
python3 bench/adaptive_metrics.py bench/reports/adaptive-pilot.json
```

For fresh runs, set the paths and run the controls as above in a new output directory. Set `pmap` to an isolated install of [the experimental source](https://github.com/lstcrsdd/method-project-map/tree/fc0f99ccea2418aa08458115ed1dc0f7499a5347) with the same grammars. The ordinary and 8,000-character prompts match the first pilot. The adaptive arm receives `context . --task "$prompt" --max-chars 2000`. It sees the same map instructions and optional follow-up commands as the 8,000-character arm. Routing uses only the prompt and the parent map.

```sh
python3 bench/pilot_agent.py stage "$out/run" --clones "$clones" --pmap "$pmap" --adaptive
# Optional initial text audit (requires tiktoken, launches no model)
python3 bench/pilot_text.py "$clones" "$pmap" --adaptive
```

The next block **launches 54 model sessions** in 18 concurrent groups of three. Each mode occupies each submission position once per task. The range flags now select triples. Keep `--adaptive` for all three phases.

```sh
python3 bench/pilot_agent.py launch "$out/run" --adaptive
python3 bench/grade_pilot.py "$clones" "$out/run" --adaptive > "$out/attempts.json"
python3 bench/adaptive_metrics.py "$out/attempts.json"
```

`first_path_seconds` adds setup time to the earliest observed start event of a completed shell command explicitly mentioning an upstream production path. Paths are matched only at grading time. A missing event yields null. Command output, symbol IDs and earlier editor operations can reveal the target without a path in the shell command. The metric measures explicit mentions only. Raw commands, timestamps by command ID, local paths and session events stay private.

The scorer requires complete triples, reports lost and gained successes in each comparison and applies the original decision rule to adaptive versus ordinary search. Each contrast resamples the same task clusters and keeps all repeats. The other contrasts are descriptive. A separate set of tasks is needed for independent validation.

## Reproducing the compact workflow pilot

This [trial](reports/compact-pilot.md) uses [six different upstream changes](compact_tasks.json) across six projects. The primary comparison is compact versus ordinary search. The third arm uses the 0.18 adaptive workflow. All three have an identical local Git snapshot of their starting workspace, including their own launchers, with no upstream history. Each gets the same public tests and a request to run `./check` as a standalone command. The two map arms get the same task-aware overview. The compact arm also gets range and session guidance, plus `./check` wraps its original command with `pmap run-tests`. It can still run the full command with `./.check-full`. Grading always uses raw output in fresh copies.

To score the [primary rows](reports/compact-pilot.json) and optionally the [exploratory follow-up](reports/compact-followup.json) without agents or upstream clones, use the standard library from the repository root.

```sh
python3 bench/compact_metrics.py bench/reports/compact-pilot.json
python3 bench/compact_metrics.py bench/reports/compact-pilot.json --followup bench/reports/compact-followup.json
```

The same runtime and isolation notes as above apply. Add a clone named `attrs` from python-attrs/attrs. Use the current harness with an isolated `pmap` CLI pinned to [the evaluated revision](https://github.com/lstcrsdd/method-project-map/tree/143b7f53faeba85b27965f1883ad6153f53910d5). Use the same optional language grammars for the local replay. Set `clones` and `pmap` as before and use a new output directory.

```sh
set -e
out=$(mktemp -d)
python3 bench/real_fixes.py "$clones" "$out/controls" --compact
python3 -m bench.compact_replay "$clones" "$out/controls"
python3 bench/pilot_agent.py stage "$out/run" --clones "$clones" --pmap "$pmap" --compact
```

After reviewing staging, the next block **launches 54 Codex sessions**. The three modes rotate submission order within each task. Use `--start 0 --stop 1` on stage and launch for a single triple. The grader requires the completed set.

```sh
python3 bench/pilot_agent.py launch "$out/run" --compact
python3 bench/grade_pilot.py "$clones" "$out/run" --compact > "$out/attempts.json"
python3 bench/compact_metrics.py "$out/attempts.json"
```

We chose the following prompt variation after inspecting the first two repeats. It recommends location-only searches and reviewing a diff without unchanged context, with expansion when needed. The compact test command is identical. The following **launches 18 further sessions**, three concurrent tasks per batch. These later sessions share the original tasks, with no independent holdout or concurrent controls. Treat the results as exploratory. The scorer keeps the primary verdict unchanged.

```sh
python3 bench/compact_followup.py stage "$out/focused" --clones "$clones" --pmap "$pmap"
python3 bench/compact_followup.py launch "$out/focused"
python3 bench/compact_followup.py grade "$out/focused" --clones "$clones" > "$out/focused.json"
python3 bench/compact_metrics.py "$out/attempts.json" --followup "$out/focused.json"
```

### Reading the diagnostics

- `source_lines` counts exact matches to unique production lines from the parent, once per completed command per line. The [audit](read_audit.py) strips whitespace and common search or line-number prefixes and requires at least 24 characters and one letter or digit. `repeated_lines` counts later occurrences in distinct commands. `source_chars` and `repeated_chars` use the stripped lengths. Short, ambiguous, reformatted and modified lines are missed. Test diagnostics and diffs can repeat source. A match cannot establish what the model attended to.
- `source_calls` counts explicit pmap source invocations. `omitted_lines` counts the line ranges actually marked as already shown. `check_only_chars` and `check_only_calls` cover standalone `./check` and `./.check-full` commands. Additional ad hoc probes still count toward total usage.
- The [offline replay](compact_replay.py) uses the upstream first changed file and first hunk only **after** task selection. It follows a narrow read with a wider one and checks that the union contains every line once and editing restores full output. The log check uses the first parent controls and counts visible failure IDs. These engineering checks are independent of agent token usage.

## Reproducing the tool-call pilot

The [report](reports/batch-pilot.md) covers [six further upstream fixes](batch_tasks.json). Search and compact use the previous trial's instructions. Batch adds optional definitions to the initial task context, suggests reading several ranges at once, and includes a tracked diff and whitespace check in the test wrapper. The underlying public suites, local snapshot policy and independent grading are the same in all arms. The primary comparison is batch versus search. Compare against compact to isolate the effect of the new workflow as a whole.

Recompute both sets of results offline with the standard library. Omit the second file to score only the primary trial.

```sh
python3 bench/batch_metrics.py bench/reports/batch-pilot.json --followup bench/reports/batch-followup.json
```

For fresh attempts use the runtime and isolation steps above and the current harness. Set `clones` to a directory with `attrs`, `commander.js`, `click`, `humanize`, `nanostores` and `structlog`. The latter is from hynek/structlog. Set `pmap` to an absolute path for the [primary CLI](https://github.com/lstcrsdd/method-project-map/tree/6910e779bb534485610182e8492372996faf11cc) and `grouped_pmap` for the [follow-up CLI](https://github.com/lstcrsdd/method-project-map/tree/aff33f9f3d2868f05d5d2429df6c0d68626d47c0). Both need the JS and TS grammars.

```sh
set -e
out=$(mktemp -d)
python3 bench/real_fixes.py "$clones" "$out/controls" --batch
python3 -m bench.batch_replay "$clones" "$out/controls"
python3 bench/pilot_agent.py stage "$out/run" --batch --clones "$clones" --pmap "$pmap"
```

After reviewing staging, the next block **launches 54 Codex sessions**. As above, stage and launch support `--start 0 --stop 1` for a single triple.

```sh
python3 bench/pilot_agent.py launch "$out/run" --batch
python3 bench/grade_pilot.py "$clones" "$out/run" --batch > "$out/attempts.json"
python3 bench/batch_metrics.py "$out/attempts.json"
```

The optional follow-up **launches 18 more sessions**. The grouped instructions explicitly encourage submitting independent searches and reads together, checking each requirement and probing edge cases. The CLI also shares the character budget more fairly across ranges and can return valid sections alongside unmapped names. This is a later run of the same tasks with three concurrent tasks per batch. The scorer reuses the primary search and compact controls for exploratory comparisons and leaves the primary verdict unchanged.

```sh
python3 bench/compact_followup.py stage "$out/grouped" --batch --clones "$clones" --pmap "$grouped_pmap"
python3 bench/compact_followup.py launch "$out/grouped" --batch
python3 bench/compact_followup.py grade "$out/grouped" --batch --clones "$clones" > "$out/grouped.json"
python3 bench/batch_metrics.py "$out/attempts.json" --followup "$out/grouped.json"
```

### Counting agent calls

- `agent_calls` counts completed Codex `tool_call` items. A single call can contain several shell commands, a file edit or a wait. `tools` retains its earlier meaning of completed `command_execution` items, including unsuccessful commands. A shell pipeline is one command. `file_changes` counts completed `file_change` items. These counts overlap. A CLI build without tool-call events cannot serve as a substitute.
- `bundle_calls` counts explicit bundle invocations in shell command text. `review_calls` counts standalone checks that returned the combined status header. The two Git subprocesses inside a review are invisible to the agent command counter. `check_only_chars` now includes review output where present.
- The initial overview is part of the prompt. Its preparation contributes to elapsed time. Only follow-up calls by the agent contribute to the tool counts. Both call and command ratios use all attempts divided by verified fixes, with the same task bootstrap as the token ratios. Raw totals also show the number of calls for a fixed number of attempts.
- The [offline replay](batch_replay.py) deliberately requests overlapping ranges around the first changed hunk and pairs the parent failure log with the upstream production diff. It checks line preservation and visibility of failure names at the default budgets. These inputs are never used to orient the agent.

## Reproducing the direct context trial

This [trial](reports/direct-pilot.md) uses [six new upstream fixes](direct_tasks.json) in six repositories. It compares ordinary search, compact navigation and direct source context. All three receive the same reminder to use the suite's interpreter for additional Python checks. Compact and direct have the same test wrapper, available commands and instructions. Only the initial map response changes. Compact gets the 2,000-character task overview. Direct gets candidate code with a 2,800-character budget. Both modes can use the same local CLI after the first response.

Score the [54 primary rows](reports/direct-pilot.json) and optionally the [18 follow-up rows](reports/direct-followup.json) using only the standard library. The [tool counts](#counting-agent-calls) and token accounting follow the previous trial.

```sh
python3 bench/batch_metrics.py bench/reports/direct-pilot.json --direct
python3 bench/batch_metrics.py bench/reports/direct-pilot.json --direct --followup bench/reports/direct-followup.json
```

For fresh attempts follow the runtime and isolation instructions above. Provide Git clones named `click`, `nanostores`, `packaging`, `humanize`, `commander.js` and `attrs`. Set `pmap` to an absolute launcher path for the [original direct ranking](https://github.com/lstcrsdd/method-project-map/tree/2de8516ef2c24f084e030228cb3db0742dae37f8) and `ranked_pmap` for the [revised ranking](https://github.com/lstcrsdd/method-project-map/tree/3016d6274af0ed61002ada03952d275000336abe). Both use the same optional language grammars. Run the current harness from the repository root.

```sh
set -e
out=$(mktemp -d)
python3 bench/real_fixes.py "$clones" "$out/controls" --direct
python3 bench/pilot_agent.py stage "$out/run" --direct --clones "$clones" --pmap "$pmap"
python3 bench/compact_followup.py stage "$out/ranked" --direct --clones "$clones" --pmap "$ranked_pmap"
python3 -m bench.direct_replay "$clones" "$out/run" --ranked "$out/ranked"
```

The [replay](direct_replay.py) looks at the changed paths and zero-context diff only after the responses are generated. A hunk counts when at least one printed line intersects its range on the parent. For a pure insertion, either adjacent parent line counts. A heading or declaration range alone never counts as visible code. This diagnostic does not establish that the agent used the snippet or that the upstream patch is the only correct fix.

For the additional historical check, include a `structlog` clone and use a Python environment with the optional grammars. Run `python3 -m bench.direct_replay "$clones" --history`. This compares the shipped `--with-source` and `--direct` defaults on 18 previous task prompts and clean parent trees. It does not launch agents.

After reviewing staging, the next block **launches 54 Codex sessions**. The primary comparison is direct versus search. The compact arm isolates the effect of replacing the first response.

```sh
python3 bench/pilot_agent.py launch "$out/run" --direct
python3 bench/grade_pilot.py "$clones" "$out/run" --direct > "$out/attempts.json"
python3 bench/batch_metrics.py "$out/attempts.json" --direct
```

The optional follow-up **launches 18 further sessions** on the same tasks. It uses the revised ranker, the same prompt and budget, and three concurrent tasks per batch. These later runs were designed after inspecting missed source regions. The scorer keeps them separate and reuses the initial controls.

```sh
python3 bench/compact_followup.py launch "$out/ranked" --direct
python3 bench/compact_followup.py grade "$out/ranked" --direct --clones "$clones" > "$out/ranked.json"
python3 bench/batch_metrics.py "$out/attempts.json" --direct --followup "$out/ranked.json"
```

## Reproducing the independent comparison

Read the [frozen protocol](holdout-protocol.md), [task manifest](holdout_tasks.json) and [report](reports/holdout.md). Recompute the paired estimates and inspect each task offline with the standard library. The scorer also accepts subsets of whole tasks, so check that the primary result includes 20 tasks and 60 triples.

```sh
python3 -m bench.holdout_metrics bench/reports/holdout.json
```

For a fresh run, follow the isolation guidance above. Use the same CLI and model as the first pilot, Python 3.14.8, Node 24.24.0 and the same tree-sitter versions. The test interpreter had pytest 9.0.2, hypothesis 6.179.0, pretend 1.0.9, tomli_w 1.2.0, simplejson 4.3.0 and time-machine 3.6.0. Test runs disable pytest plugin autoload. Keep the map in separate environments with the optional grammars. Use the harness in this checkout and set absolute paths for the following inputs.

- `clones` contains Git repositories named `click`, `packaging`, `humanize`, `attrs`, `structlog`, `marshmallow`, `commander.js` and `nanostores`, with each fix and its first parent.
- `previous` points to a `pmap` executable running [0.21](https://github.com/lstcrsdd/method-project-map/tree/76789024fe72925fb957ffbf18b4f95673641120). `current` runs the [frozen 0.22 search](https://github.com/lstcrsdd/method-project-map/tree/951805873f5cc40b060f5ac5b938f844f783a275). A separate virtual environment per revision with `pip install '.[langs]'` works. Do not copy upstream tests or labels into the map.
- `out` is a fresh directory outside the repository. Keep both that directory and the temporary source snapshots until verification finishes. Prepare the Node dependencies separately. The primary trial pinned fake-timers 15.5.0. The report also checks the patches with the upstream 11.2.2 dependency.

```sh
set -e
npm install --prefix "$out/deps" --ignore-scripts --no-audit --no-fund --save-exact \
    @sinonjs/fake-timers@15.5.0 @sinonjs/commons@3.0.1 type-detect@4.0.8
export PMAP_TRIAL_NODE_MODULES="$out/deps/node_modules"
python3 -m bench.holdout controls "$out/controls" --clones "$clones"
python3 -m bench.holdout stage "$out/run" --clones "$clones" \
    --previous "$previous" --current "$current" --jobs 3
python3 -m bench.holdout_replay "$out/run" "$clones" > "$out/replay.json"
```

Check the controls, snapshots, staged prompts and [expected path and line counts](reports/holdout-replay.json) before continuing. Replay reads the upstream diff after staging and never supplies results to agents. Use only disposable, trusted workspaces. The next block **launches 180 Codex sessions** through the signed-in CLI. Up to three triples run at once. Prompts, tool results and code encountered by Codex go to the configured model service. The map itself runs locally.

```sh
python3 -m bench.holdout launch "$out/run" --jobs 3
python3 -m bench.holdout grade "$out/run" --clones "$clones" --jobs 2 > "$out/attempts.json"
python3 -m bench.holdout_metrics "$out/attempts.json"
```

The runner refuses to relaunch any started slot. Use `--start N --stop M` for a half-open range of zero-based triples. Preserve failed attempts. After a CLI infrastructure error, keep the affected logs, review the interruption and stage the entire affected triple afresh in a different directory before resuming. Never publish raw workspace paths, generated patches or agent logs.

To reproduce the separate Nanostores sensitivity check, keep the same generated patches. In a disposable copy of the evaluator change the required fake-timers version in `real_fixes.py` to 11.2.2 and point `PMAP_TRIAL_NODE_MODULES` to a matching install. Public test counts with this version are 85 (`mixed-path`), 92 (`removed-listener`), 84 (`previous-value`) and 71 (`preserve-snapshots`). Update only those public counts in the copy of the manifest. Run `controls` and `grade` for those tasks with separate logs. Compare public failures and all hidden counts. Keep these results separate from the primary grades.

## Reproducing the method and line comparison

See the [protocol](localization-protocol.md), [12 tasks](localization_tasks.json), [report](reports/localization.md) and [coverage by location](reports/localization-replay.json). To rescore the [108 sanitized attempts](reports/localization.json) offline, use the standard library from the repository root.

```sh
python3 -m bench.holdout_metrics bench/reports/localization.json --localization
```

For fresh attempts follow the isolation and runtime instructions for the independent comparison. Use the same CLI, model, Python packages, grammar versions, and Node runtime. Use fresh output directories. Set `clones` to an absolute directory containing Git checkouts of `attrs`, `click`, `marshmallow`, `nanostores`, `packaging` and `structlog`. Include the fix commits and first parents. Set `previous` and `current` to absolute executable paths for the [0.22 baseline](https://github.com/lstcrsdd/method-project-map/tree/32619672a50d64c9960070e531510a6805f8db2a) and [frozen search](https://github.com/lstcrsdd/method-project-map/tree/1ee56b53970e8992f5be8256bcdca4bb6acd54f0) with grammars. Use the test interpreter for controls, staging and grading, and a Python with the optional grammars for replay.

```sh
set -e
npm install --prefix "$out/deps" --ignore-scripts --no-audit --no-fund --save-exact \
    @sinonjs/fake-timers@11.2.2 @sinonjs/commons@3.0.1 type-detect@4.0.8
export PMAP_TRIAL_NODE_MODULES="$out/deps/node_modules"
python3 -m bench.holdout controls "$out/controls" --localization --clones "$clones"
python3 -m bench.holdout stage "$out/run" --localization --clones "$clones" \
    --previous "$previous" --current "$current" --jobs 3
python3 -m bench.localization_replay "$out/run" "$clones" > "$out/replay.json"
```

The replay reads the parent revision and zero-context diff outside the agent workspace. It checks the prompts across all repeats, counts numbered lines in changed declarations and reports which parent regions appeared. Check the snapshots and control logs. The next block **launches 108 Codex sessions** through the configured service. This sends prompts and code encountered by Codex to that service. The local map and offline scoring commands need no model access.

```sh
python3 -m bench.holdout launch "$out/run" --localization --jobs 3
python3 -m bench.holdout grade "$out/run" --localization --clones "$clones" --jobs 2 > "$out/attempts.json"
python3 -m bench.holdout_metrics "$out/attempts.json" --localization
```

For the secondary dependency check, use a separate installation of fake-timers 15.5.0 as in the previous trial. In a disposable copy of the manifest set `timer_version` to `15.5.0` for `missing-prior-state` and `initial-value` only. Their public counts are 54 and 27 respectively with that reporter. Run the controls and grade those same 18 patches in a separate log directory. Compare hidden outcomes and public failures. Keep the primary results unchanged.

The [development replay](reports/localization-development.json) uses the **previous** 20 tasks. With the previous trial’s fake-timers 15.5.0 installation, grammar-enabled Python and the eight clones from that trial, recompute it without model calls. Compare with the `alternatives` counts in [the earlier replay](reports/holdout-replay.json).

```sh
python3 - "$clones" <<'PY'
import json
from pathlib import Path
import sys
from bench.direct_replay import historical
from bench.holdout import CASES

rows = [dict(task=c["task"], **historical(Path(sys.argv[1]), c)["direct"]) for c in CASES]
print(json.dumps(rows, indent=2))
PY
```

## Reproducing the error path comparison

Read the [frozen protocol](error-path-protocol.md), [task manifest](error_path_tasks.json), [results](reports/error-paths.md) and [coverage by location](reports/error-paths-replay.json). Recompute the task-paired intervals from all 108 sanitized rows offline.

```sh
python3 -m bench.holdout_metrics bench/reports/error-paths.json --error-paths
```

For fresh attempts use the isolation and Python environment from the [independent comparison](#reproducing-the-independent-comparison) plus MarkupSafe 3.0.4. This sample needs no Node dependencies. Set `clones` to an absolute directory containing Git checkouts of `attrs`, `click`, `jinja`, `marshmallow`, `packaging` and `structlog`, with the named commits and their first parents. Use a fresh `out` outside the repository. Set `previous` and `current` to absolute paths to separate installations of [0.23](https://github.com/lstcrsdd/method-project-map/tree/2c4a7f40056a1385499b44ab92b0aea26fe81873) and the [frozen error search](https://github.com/lstcrsdd/method-project-map/tree/0a2442a9ec3cb9e856a9adec12103c99945ffc95). Run the harness from this checkout. The replay counts changes in unmapped Python stubs in the file and region totals.

```sh
set -e
python3 -m bench.holdout controls "$out/controls" --error-paths --clones "$clones"
python3 -m bench.holdout stage "$out/run" --error-paths --clones "$clones" \
    --previous "$previous" --current "$current" --jobs 3
python3 -m bench.localization_replay "$out/run" "$clones" --error-paths > "$out/replay.json"
```

Review the control runs and staged prompts. The next block **launches 108 Codex sessions**. It sends task prompts and the code read by the agents to the configured service. Keep the temporary snapshots until grading and the optional stub check finish.

```sh
python3 -m bench.holdout launch "$out/run" --error-paths --jobs 3
python3 -m bench.holdout grade "$out/run" --error-paths --clones "$clones" --jobs 2 > "$out/attempts.json"
python3 -m bench.holdout_metrics "$out/attempts.json" --error-paths
```

The following secondary check inspects the specific public declaration added upstream in attrs. Run it on the local attempts, then rescore the copy. This checks one class and its base, without a full type checker.

```sh
python3 - "$out" <<'PY'
import ast
import json
from pathlib import Path
import sys

out = Path(sys.argv[1])
rows = json.loads((out / "attempts.json").read_text())
for row in rows:
    if row["task"] != "illegal-field-name":
        continue
    slot = out / "run" / f"illegal-field-name-{row['repeat']}-{row['mode']}"
    folder = Path(json.loads((slot / "job.json").read_text())["folder"])
    stub = ast.parse((folder / "src/attr/exceptions.pyi").read_text())
    ok = any(isinstance(c, ast.ClassDef) and c.name == "IllegalFieldNameError"
             and any(isinstance(b, ast.Name) and b.id == "ValueError" for b in c.bases)
             for c in stub.body)
    row["success"] = row["success"] and ok
    print(slot.name, ok)
(out / "with-stubs.json").write_text(json.dumps(rows))
PY
python3 -m bench.holdout_metrics "$out/with-stubs.json" --error-paths
```

## Reproducing the traceback and type comparison

See the [protocol](typed-protocol.md), [12 tasks and private consumer programs](typed_tasks.json), [report](reports/typed.md) and [coverage by location](reports/typed-replay.json). Recompute the paired estimates without model calls using the standard library from the repository root.

```sh
python3 -m bench.holdout_metrics bench/reports/typed.json --typed
```

For a fresh run, follow the [isolation and Python instructions](#reproducing-the-independent-comparison). Keep `out` outside the repository. Use absolute paths throughout. The test interpreter was Python 3.14.8 with the packages listed there plus MarkupSafe 3.0.4. Use Node 24.24.0 and set `clones` to a directory of Git checkouts of `attrs`, `click`, `marshmallow`, `nanostores`, `packaging` and `structlog`, including each fix and its first parent. Set `previous` and `current` to separate map executables built with the optional grammars from [0.24](https://github.com/lstcrsdd/method-project-map/tree/87fc4492526800e2c523526e16ea59870e99d2b4) and the [frozen 0.25 implementation](https://github.com/lstcrsdd/method-project-map/tree/d6dec6f847215e56f8cee279fad7719f01494f46). Use this checkout’s harness.

```sh
set -e
python3 -m pip install --target "$out/mypy" mypy==2.5.0
npm install --prefix "$out/deps" --ignore-scripts --no-audit --no-fund --save-exact \
    typescript@5.9.3 @sinonjs/fake-timers@11.2.2 @sinonjs/commons@3.0.1 type-detect@4.0.8
export PMAP_TRIAL_NODE_MODULES="$out/deps/node_modules"
export PMAP_TRIAL_MYPY="$out/mypy"
export PMAP_TRIAL_TSC="$out/deps/node_modules/typescript/bin/tsc"
python3 -m bench.holdout controls "$out/controls" --typed --clones "$clones"
python3 -m bench.holdout stage "$out/run" --typed --clones "$clones" \
    --previous "$previous" --current "$current" --jobs 3
python3 -m bench.localization_replay "$out/run" "$clones" --typed > "$out/replay.json"
```

Read the control logs and staged prompts. A task has to fail at least one hidden runtime or type check on the parent. Controls check both revisions twice. For plain type issues the runtime suites guard against regressions. For traceback cases the replay compares the last Python frame or first Node frame in the supplied, cropped trace against actual numbered lines. Type files count separately from exact changes to their contents.

The next block **launches 108 Codex sessions** and sends task prompts and code read by the agents to the configured service. All agents get the same reminder about public types. The consumer programs and compiler output stay outside the coding sessions. Keep the temporary snapshots until grading is complete.

```sh
python3 -m bench.holdout launch "$out/run" --typed --jobs 3
python3 -m bench.holdout grade "$out/run" --typed --clones "$clones" --jobs 3 > "$out/attempts.json"
python3 -m bench.holdout_metrics "$out/attempts.json" --typed
```

Each attempt gets three clean copies with the agent’s production changes. The first runs the public suite. The second runs the held-out upstream module. In the third, [the type checker](type_probe.py) compiles one consumer from the manifest. Python uses mypy with a Python 3.12 target and silent import checking. TypeScript uses strict checking, NodeNext resolution and `--skipLibCheck`. These settings test the consumer’s view of the API. Internal errors in dependencies may go undetected. A compiler invocation counts as one check regardless of the number of diagnostics. The scorer rejects missing counts and inconsistent success flags.

## Reproducing the public declaration comparison

Read the [frozen protocol](member-protocol.md), [task manifest](member_tasks.json) and [report](reports/members.md). Recompute the estimates from the published rows with the standard library, without agent calls.

```sh
python3 -m bench.holdout_metrics bench/reports/members.json --members
```

For a new experiment use the same isolation, Python, Node and local tool paths as in the [preceding type comparison](#reproducing-the-traceback-and-type-comparison). Keep the manifest, original Git history, compiler programs and grader outside the agent snapshots. Set `previous` to an executable at [0.25](https://github.com/lstcrsdd/method-project-map/tree/9eb1f5c03aa2b65e55fa9e6ab552a60d2592d176) and `current` to the [frozen 0.26 executable](https://github.com/lstcrsdd/method-project-map/tree/f84febfce06669904de51f6943b23d591372bf93), with the optional grammars. Use this checkout for the harness. Under `clones` provide Git repositories named `attrs`, `click`, `es-toolkit`, `humanize`, `ky`, `marshmallow` and `nanostores` with the selected commits and first parents. Use a new output directory.

```sh
set -e
python3 -m bench.holdout controls "$out/controls" --members --clones "$clones"
python3 -m bench.holdout stage "$out/run" --members --clones "$clones" \
    --previous "$previous" --current "$current" --jobs 3
python3 -m bench.localization_replay "$out/run" "$clones" --members > "$out/replay.json"
python3 -m bench.member_replay "$out/run" "$clones" > "$out/locations.json"
```

Check parent and upstream outcomes twice before launch. The parent must fail at least one hidden check, and the upstream fix must clear all three. Every consumer in this sample includes negative examples. Python uses mypy with unused suppressions rejected in the probe. TypeScript uses `--strict --noEmit` with declaration checking enabled. Nano Stores uses NodeNext. Ky and ES Toolkit use ESNext with Bundler resolution and TypeScript import extensions. Ky also checks exact optional properties, and its probe supplies two test-only assertion types. Ky and ES Toolkit use paired small Node programs in the manifest. Each runs in a separate snapshot. Only the public program is visible during coding. The other five repositories use upstream tests.

The [manual target ranges](member_targets.json) stay outside staging. They refer to the first parent. A range is visible if numbered code overlaps it. A visible edit must also overlap an upstream change within that range. The [full diff replay](reports/members-replay.json) includes implementation changes and insertions, so its counts differ from the [member audit](reports/member-locations.json).

The following commands **launch 108 Codex sessions** and send prompts and agent-selected code to the configured service. Read the staged prompts first.

```sh
python3 -m bench.holdout launch "$out/run" --members --jobs 3
python3 -m bench.holdout grade "$out/run" --members --clones "$clones" --jobs 3 > "$out/attempts.json"
python3 -m bench.holdout_metrics "$out/attempts.json" --members
```

The [eight additional navigation queries](reports/public-navigation.json) need no model. For each query, export regular files from the recorded revision of HTTPX or Remeda into a fresh directory. Run each pinned executable with `context DIR --direct --max-chars 2800 --task "$prompt"`, using the full prompt including any line breaks. The `typed` and `members` columns represent 0.25 and 0.26. Count a complete match only if the answer contains every line from `start` through `end` under the exact path as numbered source. The separate `marked` flag requires a type declaration candidate label in the target range. The `via` field identifies the public entry point and is never passed to the tool.
