# Following calls to the line that raises an error

**Direct 0.24 found one more exception origin, with no measurable extra token saving over 0.23.** Compared with ordinary search it used 6.4% less uncached input per runtime-verified fix. An additional public type declaration check erased that advantage. The 20% goal remains open and direct context stays opt-in.

[Tasks and upstream commits](../error_path_tasks.json) · [108 graded attempts](error-paths.json) · [Coverage by location](error-paths-replay.json) · [Protocol](../error-path-protocol.md) · [Reproduction](../agent-evaluation.md#reproducing-the-error-path-comparison) · [Issue #12](https://github.com/lstcrsdd/method-project-map/issues/12)

## Did the agent see where the exception started?

**In nine tasks with an identifiable exception origin inside the library, the first answer showed that line in three cases, up from two.** On the other three tasks the tests did not produce such an exception. This is a retrospective check, separate from the planned diff comparison.

Direct 0.24 changed the initial answer for three of the twelve tasks. Each change came with a `Possible error site` label. Two labels pointed to the actual exception. One was unrelated.

- **Marshmallow.** The new answer followed the call from `Constant.__init__` at line 2079 to the check of `required` and `load_default` in `Field.__init__`. It showed the `ValueError` on line 217. Both versions already showed the caller that needed fixing.
- **Jinja.** The label pointed to `FileSystemLoader.get_source` at line 207, where the parent raises `TemplateNotFound`. Both versions printed the line.
- **attrs.** The map followed `field` to `attrib` and highlighted a `ValueError` about competing defaults on line 184. That branch was unrelated to invalid identifiers. The new exception class does not exist in the parent. The failing tests access the missing class before invoking the API. Separate probes of the invalid inputs did not execute line 184.

For this check we reran the hidden suites on unmodified parents, read the tracebacks and used Python exception events for caught or rewritten failures. We tracked the exception of interest back to its first project frame, including cases where the test caught the expected type but rejected its message or cause. We compared the path and line to the actual numbered source in the staged responses. Each task counts once. The links point to the parent source.

| Task | Exception | First project frame | Shown by |
| --- | --- | --- | --- |
| `required-constant-field` | ValueError | [`fields.py:217`](https://github.com/marshmallow-code/marshmallow/blob/fea5428567960f15be0c9a3a4b99c0d9bb63848c/src/marshmallow/fields.py#L217) | 0.24 |
| `translation-errors` | TemplateSyntaxError | [`parser.py:86`](https://github.com/pallets/jinja/blob/716795349a41d4983a9a4771f7d883c96ea17be7/src/jinja2/parser.py#L86) | neither |
| `group-error-loss` | InvalidRequirement | [`requirements.py:80`](https://github.com/pypa/packaging/blob/cf100d20e09c270cb6e19e72edbd0d40728de501/src/packaging/requirements.py#L80) | neither |
| `missing-renderer` | NameError | [`dev.py:391`](https://github.com/hynek/structlog/blob/65636b30feeb261c3289ca96e699a9b51d4d554c/src/structlog/dev.py#L391) | both |
| `scientific-overflow` | OverflowError | [`filters.py:1001`](https://github.com/pallets/jinja/blob/20be10e566a505cc47bdec5fa6ad56d5fbdfb4ae/src/jinja2/filters.py#L1001) | neither |
| `lost-abort-cause` | Abort | [`core.py:1091`](https://github.com/pallets/click/blob/df9ad4085d60710b507b54c8fc369ee186eb1d64/src/click/core.py#L1091) | neither |
| `required-block-body` | AttributeError | [`parser.py:317`](https://github.com/pallets/jinja/blob/37f5b058ee4aaa01994ae4d378fc015bde484933/src/jinja2/parser.py#L317) | neither |
| `literal-placeholder` | InvalidMetadata | [`metadata.py:627`](https://github.com/pypa/packaging/blob/30824d9e3b33372a81af5e7a1d7e2ceb95e348c6/src/packaging/metadata.py#L627) | neither |
| `loader-path-message` | TemplateNotFound | [`loaders.py:207`](https://github.com/pallets/jinja/blob/ed5f76206aa0a1e86ef087a18bc69643b484f029/src/jinja2/loaders.py#L207) | both |

Three tasks were excluded **only from this nine-task diagnostic**. Besides attrs, `enum-attribute` failed because the expected exception was absent. The Click pager test on macOS detected an open temporary file during cleanup. The exception in that test originated in the test itself, and the Windows permission error was not observed on this host.

## Did the agent see the code that changed?

| First answer | Direct 0.23 | Direct 0.24 |
| --- | ---: | ---: |
| Changed files mentioned, including hints | 9/15 | 10/15 |
| Tasks mentioning a changed file | 9/12 | 9/12 |
| Changed declarations with some code shown | 5/24 | 5/24 |
| Changed regions with some code shown | 4/55 | 4/55 |
| Tasks showing any changed region | 2/12 | 2/12 |
| Numbered source lines across tasks | 580 | 584 |

The extra file was in attrs. The number of visible edit locations stayed flat. Only the Marshmallow constant and Jinja loader tasks showed lines from the eventual fix. In Jinja’s translation case the exception comes from a generic parser helper, while the message is chosen by its caller. For the overflow case, conversion itself raises in `filters.py`. An explicit `raise OverflowError` in `sandbox.py` was an unrelated lexical hit in both versions.

The replay compares prompts with the first-parent diff after staging. A changed declaration is the smallest mapped function, method or class enclosing the region. Insertions can touch either adjacent line, but both must fit inside the declaration for attribution. Module-level changes and a Python stub count toward file and region totals even where there is no mapped declaration. A header or path hint alone never counts as visible code.

## What did a verified fix cost?

| Measure | Search | Direct 0.23 | Direct 0.24 |
| --- | ---: | ---: | ---: |
| Verified attempts | 36/36 | 36/36 | 36/36 |
| Uncached input per verified fix | 20,783 | 19,439 | 19,463 |
| Uncached input per attempt | 20,783 | 19,439 | 19,463 |
| Agent tool calls | 193 | 187 | 194 |
| Calls per verified fix | 5.36 | 5.19 | 5.39 |
| Shell commands | 180 | 231 | 243 |
| Commands per verified fix | 5.00 | 6.42 | 6.75 |
| Input including cache reads | 6,104,999 | 5,810,747 | 6,009,709 |
| Cached input | 5,356,828 | 5,110,941 | 5,309,051 |
| Uncached input | 748,171 | 699,806 | 700,658 |
| Output tokens | 30,340 | 23,522 | 23,229 |
| Elapsed seconds, summed | 1,383.8 | 1,303.1 | 1,335.3 |
| Seconds per attempt | 38.4 | 36.2 | 37.1 |
| Overview characters | 0 | 80,733 | 80,994 |
| Shell output characters | 597,876 | 328,979 | 330,353 |
| Standalone test output characters | 13,504 | 1,035 | 2,930 |

All 108 attempts passed both runtime suites in two independent grading runs. No session timed out or required a replacement. All CLI sessions reported a skills context budget warning, with skill descriptions and some skills omitted. Every session completed with usage data. The agent ran the supplied test command in every attempt.

Relative to search, 0.24 saved 6.4% in uncached input per runtime success (paired 95% interval, 3.0–9.4% less). This includes compact test output and session-aware source reads. It required 35% more shell commands. Relative to 0.23, uncached input rose 0.1%, with an interval spanning parity. Agent calls were effectively unchanged relative to search.

Ratios below one favor the first workflow. Intervals use 10,000 paired bootstrap draws of whole tasks, including all repeats, with seed 7.

| Ratio per verified fix | Uncached input | Agent calls | Shell commands |
| --- | ---: | ---: | ---: |
| 0.24 / Search | 0.936 (0.906–0.970) | 1.005 (0.907–1.121) | 1.350 (1.188–1.511) |
| 0.24 / 0.23 | 1.001 (0.987–1.013) | 1.037 (0.971–1.118) | 1.052 (1.000–1.107) |
| 0.23 / Search | 0.935 (0.900–0.973) | 0.969 (0.891–1.055) | 1.283 (1.122–1.429) |

The three tasks with different map responses accounted for nine attempts per workflow. Here 0.24 used 194,024 uncached input tokens against 195,114 for 0.23, a ratio of 0.994 (0.950–1.022). Across the other nine tasks the prompts were identical and the ratio was 1.004 (0.993–1.015). Either difference could be run-to-run variation. Grouping by six repositories instead of twelve tasks gave a ratio of 0.936 (0.917–0.951) against search. These small subgroups are exploratory.

### Public declaration check

A post-run check inspected `src/attr/exceptions.pyi` for the [public exception class and base added upstream](https://github.com/python-attrs/attrs/commit/677ed4001c84f77c2ebc6ac36445334a8bb23ea6). All nine attrs attempts passed at runtime. Search supplied the declaration in all three repeats. Direct 0.23 supplied it in repeat two only. Direct 0.24 omitted it in all three. No other task was rescored.

| With the additional declaration check | Search | Direct 0.23 | Direct 0.24 |
| --- | ---: | ---: | ---: |
| Successful attempts | 36/36 | 34/36 | 33/36 |
| Uncached input per successful fix | 20,783 | 20,583 | 21,232 |

Counting all usage, 0.24 now cost 2.2% more per success than search (ratio 1.022, paired 95% interval 0.920–1.251). This single task changes the conclusion. The sample does not establish a general regression. Include applicable type checks before the next trial.

### Individual tasks

The first two columns of results count declarations and regions with visible numbered lines. Pass counts give search, 0.23 and 0.24 in that order. The last three columns show average uncached input per **attempt**, including failures.

| Project and task | Definitions 0.23 → 0.24 | Hunks 0.23 → 0.24 | Passed search / 0.23 / 0.24 | Search | 0.23 | 0.24 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [click · masked-pager-error](https://github.com/pallets/click/commit/fc5c7f45da0a4443f60ba2d322fe4bf829977739) | 0 → 0 / 1 | 0 → 0 / 1 | 3/3/3 | 22,280 | 18,468 | 18,640 |
| [marshmallow · required-constant-field](https://github.com/marshmallow-code/marshmallow/commit/070dde08bad456e743a0d2e1842c142a799a9568) | 2 → 2 / 2 | 2 → 2 / 2 | 3/3/3 | 21,230 | 20,708 | 19,678 |
| [jinja · translation-errors](https://github.com/pallets/jinja/commit/19a55db3b411343309f2faaffaedbb089e841895) | 0 → 0 / 1 | 0 → 0 / 4 | 3/3/3 | 19,824 | 18,095 | 18,750 |
| [packaging · group-error-loss](https://github.com/pypa/packaging/commit/30824d9e3b33372a81af5e7a1d7e2ceb95e348c6) | 0 → 0 / 1 | 0 → 0 / 2 | 3/3/3 | 22,616 | 19,955 | 20,408 |
| [structlog · missing-renderer](https://github.com/hynek/structlog/commit/1f7765e7645e42cdf0f228cc75d531ace3d31e92) | 0 → 0 / 0 | 0 → 0 / 4 | 3/3/3 | 19,127 | 19,152 | 18,677 |
| [jinja · scientific-overflow](https://github.com/pallets/jinja/commit/2eb4542cbab101910d220229a8f09c94f76c19d1) | 0 → 0 / 1 | 0 → 0 / 1 | 3/3/3 | 17,942 | 17,198 | 17,113 |
| [click · lost-abort-cause](https://github.com/pallets/click/commit/422e211018e9ef8ff9a840878464d35c4c6519ac) | 0 → 0 / 1 | 0 → 0 / 2 | 3/3/3 | 17,199 | 18,408 | 18,482 |
| [attrs · illegal-field-name](https://github.com/python-attrs/attrs/commit/677ed4001c84f77c2ebc6ac36445334a8bb23ea6) | 1 → 1 / 3 | 0 → 0 / 14 | 3/3/3 | 30,505 | 26,614 | 27,211 |
| [jinja · required-block-body](https://github.com/pallets/jinja/commit/051df10c7b95b735ee53eeb1e9c8de1eb48ead14) | 0 → 0 / 1 | 0 → 0 / 1 | 3/3/3 | 18,963 | 17,607 | 17,510 |
| [packaging · literal-placeholder](https://github.com/pypa/packaging/commit/458b0ae53e5a4261df851657d147e590b4546eb2) | 0 → 0 / 11 | 0 → 0 / 20 | 3/3/3 | 22,121 | 22,092 | 22,061 |
| [marshmallow · enum-attribute](https://github.com/marshmallow-code/marshmallow/commit/024b5d09e9f026f0f96d220e243be69346687ce0) | 1 → 1 / 1 | 0 → 0 / 2 | 3/3/3 | 19,135 | 17,256 | 17,237 |
| [jinja · loader-path-message](https://github.com/pallets/jinja/commit/227edfd372f174fdae1ff74972de6a532af6c76e) | 1 → 1 / 1 | 2 → 2 / 2 | 3/3/3 | 18,449 | 17,716 | 17,786 |

## Design and limits

- Separate selectors chose new upstream fixes and checked the parent and fixed revisions. The [frozen search](https://github.com/lstcrsdd/method-project-map/tree/0a2442a9ec3cb9e856a9adec12103c99945ffc95) and protocol were committed before the developer opened the manifests. All twelve selected tasks were retained. All are Python, including four from Jinja. The commits differ from earlier tasks but projects, functions and model training data can overlap. JS and TS received local integration tests only in this round.
- On both control runs the parent passed the public tests and failed 29 held-out cases across the twelve tasks. The upstream fixes cleared those failures. Agents received the parent sources and public tests. Verification used fresh copies with the agent’s production changes and the public and upstream hidden suites.
- Codex CLI 0.180.0-alpha.5.1 ran `gpt-6.1-sol` with medium effort and a five-minute limit. Each task had three repeats per workflow, rotating order within triples with up to three concurrent triples. Ordinary search used shell navigation and raw test output. Both map versions used the same instructions, local tools, compact test output and a 2,800-character limit. The comparison with 0.23 best isolates the new navigation logic.
- Input per verified fix divides all uncached input by successful attempts. Failed attempts retain their cost. CLI usage includes repeated context. No billing data was available. Agent calls can include several commands. Times sum overlapping sessions, excluding preparation and independent grading.
- The [review fixes](https://github.com/lstcrsdd/method-project-map/commit/a44c2df44e0ad3067038b411037e3d466424ef68) address same-name nested functions and multiline exceptions. The final CLI, generated plugin and MCP returned byte-identical text to all 36 staged 0.24 responses. The underlying run used the frozen commit.

The next useful test is whether the agent can distinguish a reported error from an error requested as part of the fix. For implicit failures and errors assembled by a caller, a short runtime traceback could guide the search when the user has one. Measure that separately from plain symptom prompts.
