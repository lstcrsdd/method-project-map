# How much text does Project Map save?

**On 35 changes, version 0.17.0 saved a median of five tokens per priority list.** A direct search for a known Valibot function was cheaper than asking for its callers through the map. Neither measurement establishes a saving on a complete coding task.

## What reached the reader

We replayed the same production changes with [0.16.0](https://github.com/lstcrsdd/method-project-map/tree/48cbba32942f583762d1811423415ee67fc9587f) and [0.17.0](https://github.com/lstcrsdd/method-project-map/tree/20bc5ca2d7cf8c836bcb85a5a8df5611f9985c01). We counted the text of the priority test paths in output order, with a newline after each path, as in `pmap impact --tests-only`. We encoded each change separately with `o200k_base`. No reserve, stderr warnings, tool instructions, prompts, model output or caching enter this count.

| Project | Changes | Paths 0.16 → 0.17 | Estimated tokens 0.16 → 0.17 | Reproduced failures reached |
| --- | ---: | ---: | ---: | ---: |
| Valibot | 13 | 184 → 190 | 2,183 → 2,256 | 26 → 28 of 28 |
| Nano Stores | 22 | 239 → 123 | 1,424 → 730 | 46 → 46 of 46 |
| Total | 35 | 423 → 313 | 3,607 → 2,986 | 72 → 74 of 74 |

The difference was 621 tokens across all 35 changes, about 18 per change on average. Twenty lists got shorter, thirteen stayed the same length and two grew. All reductions came from Nano Stores. The extra Valibot suggestions included two failing cache suites. The earlier order-dependent Valibot example is excluded. See the [per-change CSV](shortlists-0.17.csv) and [experiment design and exclusions](impact-state.md).

## When plain search wins

On the [parent of Valibot 5308066](https://github.com/fabian-hiller/valibot/tree/cadada035c421878c3e88087b291ce642c91c06f), the name `getGlobalConfig` was known. Both methods found the same nine call sites, matched by file and line.

| Query | Estimated tokens returned |
| --- | ---: |
| Literal search for `getGlobalConfig(` | 248 |
| `pmap find` then `pmap show` | 48 + 395 = 443 |

The map also supplied caller identities and confidence. These can be useful with aliases or ambiguous names. For this exact spelling the search lines were enough. An initial overview would add more text, so both measurements omit it. The comparison covers one lookup and says little about diagnosing an unfamiliar symptom.

## What full-agent runs tell us

The [earlier Codex experiment](round3-codex-2026-10-19.md) used six injected bugs on a partly generated Python project and a 24,000-character overview. Each arm passed 30 of 30 runs. The ratios below compare task medians, aggregated by geometric mean. The intervals resample runs within each task and mode.

| Metric with overview divided by baseline | Ratio | 95% interval |
| --- | ---: | ---: |
| Command output in characters | 0.55 | 0.49–0.59 |
| Total input tokens | 0.93 | 0.83–1.02 |
| Uncached input tokens | 1.00 | 0.80–1.14 |
| Output tokens | 0.85 | 0.71–0.98 |

The evidence supports shorter command output in that experiment. Total and uncached input savings remain uncertain. The experiment predates the current ranking. The [next evaluation](../agent-evaluation.md) will count failed attempts and include setup time on real fixes.

## Reproduce the comparison

Use a full Project Map checkout, Git, ripgrep, and local Git clones at `$clones/valibot` and `$clones/nanostores` containing the [pinned revisions](../impact-state.json) and their parents. In a separate benchmark environment we used Python 3.14, tree-sitter 0.26.0, tree-sitter-typescript 0.23.2, tree-sitter-javascript 0.25.0 and tiktoken 0.14.0. Only the measurement command needs tiktoken. The first tokenizer run may download its public vocabulary. Source and paths are encoded locally.

From the Project Map repository root, set `clones` to the absolute path of the directory containing both clones. Both versions use the same replay code. The scripts read Git objects without running upstream tests.

```sh
set -e
clones=/path/to/clones
work=$(mktemp -d)
for pair in before:48cbba3 after:20bc5ca
do
  dir="$work/${pair%:*}"
  mkdir -p "$dir"
  git archive "${pair#*:}" pmap | tar -x -C "$dir"
  git archive 20bc5ca bench/impact_failures.py bench/impact_external.py bench/impact-state.json | tar -x -C "$dir"
  for sample in state-valibot state-nano state-final
  do
    python3 "$dir/bench/impact_failures.py" "$clones" --sample "$sample" > "$dir/$sample.json"
  done
done
python3 bench/shortlist_cost.py "$work/before" "$work/after" > "$work/shortlists.csv"
diff -u bench/reports/shortlists-0.17.csv "$work/shortlists.csv"
```

For the lookup, continue in the same shell. The final check compares locations before counting the text.

```sh
mkdir "$work/lookup"
git -C "$clones/valibot" archive cadada035c421878c3e88087b291ce642c91c06f library/src | tar -x -C "$work/lookup"
(cd "$work/lookup" && rg --no-config -n -F 'getGlobalConfig(' library/src) > "$work/rg.txt"
(
  cd "$work/after"
  python3 -m pmap find getGlobalConfig --repo "$work/lookup" > "$work/find.txt"
  python3 -m pmap show sym:library/src/storages/globalConfig/globalConfig.ts:getGlobalConfig --repo "$work/lookup" > "$work/show.txt"
)
python3 - "$work" <<'PY'
import re, sys, tiktoken
from pathlib import Path
texts = {name: (Path(sys.argv[1]) / (name + ".txt")).read_text()
         for name in ("rg", "find", "show")}
search = re.findall(r"^([^:]+:\d+):", texts["rg"], re.M)
mapped = re.findall(r" @ (.+:\d+)$", texts["show"], re.M)
assert sorted(search) == sorted(mapped) and len(search) == 9
enc = tiktoken.get_encoding("o200k_base")
print({k: len(enc.encode_ordinary(v)) for k, v in texts.items()})
PY
```
