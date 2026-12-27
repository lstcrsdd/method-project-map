# Independent task selection for issue 12

These decisions precede opening the three candidate manifests. Selection and control runs are delegated separately from development. The selectors can use upstream history and run test controls. They must not evaluate the map on selected snapshots. Only the 24 earlier pilot tasks are used for tuning. Do not edit the ranker or agent guidance after seeing the new tasks.

## Sample

Use the first 20 eligible fixes, seven from each of two Python pools and six JS/TS fixes, across at least five repositories. Require new upstream fixes distinct from previous real-fix and impact datasets, plain symptom prompts, an unchanged runnable public suite, and reproducible held-out failures fixed upstream. Reject harness failures, duplicated bugs or leaked answers before launch and document any replacements. Include available multi-language cases and report actual scope separately. This is independence by task, not by repository or model training history.

## Frozen comparison

- Search uses ordinary navigation and raw test output. Direct runs the previous release at commit `76789024fe72925fb957ffbf18b4f95673641120`. Alternatives runs the new release pinned alongside this protocol.
- Both map arms use identical direct prompts and test wrappers. The only navigation change is a list of other candidate files under the same 2,800-character limit. Use the same signed-in CLI model, effort, five-minute limit, isolated snapshot and interpreter reminder as the preceding direct trial.
- Launch three fresh attempts for every task in each arm. Rotate arm submission order within triples. Up to three triples may run concurrently. Keep all completed attempts and timeouts. For an infrastructure failure, stop that group, document the interruption and repeat the entire affected triple on fresh snapshots without changing the instructions.
- Compare all uncached input divided by independently verified fixes in alternatives versus search. Count failures in the numerator. The target is at least 20% lower with no observed pass-rate loss and an interval below parity. Use a paired bootstrap of whole tasks with all repeats, 10,000 draws and seed 7. Compare alternatives versus direct separately. Also report raw agent calls, shell commands, output, total and cached input, time, failures and unavailable monetary cost.
- After staging, compare actual printed paths and numbered source lines with upstream production changes. A suggested path is not a code hit. Measure extra paths as well as recoveries. Leave the sample intact even if the outcome is negative.
