# Does Project Map help an agent finish a real fix?

This is the plan for the next experiment in [issue #12](https://github.com/lstcrsdd/method-project-map/issues/12). The [current measurements](reports/context-cost.md) cover lookup size and historical test recommendations. The trial below has not run yet.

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
