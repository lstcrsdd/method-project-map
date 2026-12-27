---
name: project-map
description: Navigate code repositories (Python, TypeScript/JavaScript, Go, Java, Kotlin, C#, Swift, Dart, Rust, C/C++) with Method Project Map (pmap), a static, LLM-free map of packages, files, classes, functions and the call/import links between them — including links between languages that no compiler checks (Flutter platform channels, Pigeon, FFI, JNI, flutter_rust_bridge, UniFFI, Tauri). Use when starting work in a codebase, locating where behaviour is implemented, tracing callers and callees across languages, checking what a change affects, or checking architecture rules — before reading many files.
license: MIT
---

# Method Project Map (pmap)

`pmap` reads the code statically and answers "where is it and what touches it" without reading whole files — also across languages: from a Dart `invokeMethod('connect')` to the Swift, Kotlin and C++ branches that handle it, from Swift or C++ to the Rust function behind a C symbol. Python is built in; TypeScript/JavaScript, Go, Java, Kotlin, C#, Swift, Dart, Rust and C/C++ need the optional grammars (`{{PMAP}} langs` shows what is installed, `{{PMAP}} langs install` adds them).

Run `{{PMAP}}` from the repository root or pass `--repo <dir>` for source queries elsewhere. The MCP server offers `pmap_overview`, `pmap_find`, `pmap_show`, `pmap_source`, `pmap_bundle`, `pmap_impact` and `pmap_check`. Test execution is CLI only.

## When starting a task

For a symptom with distinctive words, try `{{PMAP}} context . --task 'expired uploads still retry' --direct` or MCP `pmap_overview` with `task` and `direct: true`. Include the class name or failing argument such as `retries=0` if known. In a long definition, `match L42` marks the line used to center the excerpt. A second excerpt tagged `[base]` is a same-file base class. For errors, include the entry point, exception type and quoted message. Verify `Possible error site` against the traceback or failing test. The static path follows up to three resolved calls and may include a caught or unrelated exception. Reuse the numbered code if it answers the question. These are candidate excerpts, so verify them and expand missing lines when needed. For a wrong match, check the `path:line` hints under `Other candidates`, search the error text or request ordinary task context.

For a traceback, use `{{PMAP}} context . --task - --direct < failure.log` or pass the stack as the MCP task. Check the first matched frame and the caller against the current source. For a public API, include a concrete call or property assignment with the public owner. Check the proposed overload, setter or re-exported declaration, including `.pyi` and `.d.ts`. Use `source PATH --lines START-END` or `bundle` to expand a hint. Run the applicable type checker and regression tests.

1. Reuse an overview already in context. For a known task, try `{{PMAP}} context . --task 'Cart.total'` or pass `task` to `pmap_overview`. Use a short description, identifier or path. Add `--with-source` (MCP `with_source: true`) to include short, unambiguous definitions when they fit. Verify `[name only]` matches. With no match you get a small overview. For broader orientation use `{{PMAP}} context . --max-chars 8000`. After edits inspect the changed nodes and their callers before requesting another overview.
2. Locate instead of grepping blindly: `{{PMAP}} find <name>` (exact names, `Class.method`, or a guessed name — it suggests close matches).
3. Inspect one node: `{{PMAP}} show <node-id | file path>` — location, signature, members, what it uses and who uses it, with line numbers. Python ids look like `sym:pkg.module:Class.method`; other languages use the file path: `sym:src/billing/invoice.ts:InvoiceService.issue`.
4. Read only what you need: `{{PMAP}} source <node-id>` prints just that function or class. Open whole files only when the surrounding code matters.

Use plain text search as well when a symptom names literal strings, config keys or data; the map complements search, it does not replace reading the code you change.

## Keep repeated output small

- When you already know several locations, you can group independent reads in one call with `{{PMAP}} bundle src/cart.py:40-68 tests/test_cart.py:10-22` or MCP `pmap_bundle` with a `refs` array. Use focused ranges or symbol IDs within 8,000 characters total. Expand any truncated section you need. A bundle has no session history.
- When you need locations, try `rg -n -o 'name|other'` and then read the relevant range once. Use `{{PMAP}} source path/to/file.py --lines 40-68 --session TASK_ID` or MCP `pmap_source` with `ref`, `lines` and `session`. Pick a fresh ID for this task and reuse it across reads. Omit the session if earlier output was lost. After edits, start with `git diff -U0` and expand when context matters.
- For a noisy test command you would already run, use `{{PMAP}} run-tests -- python -m pytest -q` or `{{PMAP}} run-tests -- node --test --test-reporter=spec`. The process exit code is authoritative. Check skipped tests and warnings. For full diagnostics run the command directly or use `--log NEW_FILE` before `--` to keep a private copy. Avoid saving sensitive logs in the repository.
- To review tracked edits and tests together, use `{{PMAP}} run-tests --review -- python -m pytest -q`. Inspect the test status, Git whitespace check and short diff against HEAD. Check untracked files separately. For edge cases the suite misses, run focused probes with the same interpreter and environment as the suite.

## Trust rules

- `resolved` links are proven statically — rely on them.
- `inferred` links are candidates (calls through an interface / protocol / trait, methods a subclass overrides, Python annotations, several possible bindings) — verify in code.
- `unresolved` calls have unknown targets (dynamic dispatch, callbacks, untyped variables) — the map is silent there; read the code.
- Calls into libraries and the standard library get no edge; the import records the dependency.
- The map never invents edges, but it cannot see code outside the repository, monkey-patching or `getattr` tricks.
- Maps refresh themselves when files change; `{{PMAP}} stale` lists files changed since the last saved scan.

## Links between languages

A Flutter app reaches Swift, Kotlin and C++ through a channel name and a method name (plain strings); Dart, Swift, C++ and Kotlin reach Rust or C through symbol names (FFI, JNI), Pigeon, flutter_rust_bridge, UniFFI or Tauri commands. No compiler checks these, so a rename on one side breaks the app at run time only. The map links both sides (`show` prints `via channel audio/player "pause" -> ios/Classes/AudioPlayerPlugin.swift:88`), the overview lists them, and a channel method that some platform does not handle is a **gap** (`[GAP]` in the overview, `{{PMAP}} check .`). When you change one side of a link, change or check the other side in the same task.

## After changing code

Git comparisons default to hybrid ranking. Use `--files` or MCP `hybrid: false` for the previous file list. To run likely tests first while retaining wider coverage, use `{{PMAP}} impact --tests-only --include-additional` or MCP `pmap_impact` with `hybrid: true, tests_only: true, include_additional: true`. Omit the last option for just the shortlist. Check `{{PMAP}} impact --hybrid --json` for `additional_tests` and `test_reasons`. A `name_hint` affects ranking only. In JS and TS Git reviews, `reexport_hint` allows one extra `export *` step for module-level edits at depth two or higher. Through another re-export, named calls to independent declarations can put a test in the reserve. A JS or TS `usage_hint` for `.bind()` requires checking which object owns the bound method. Run the type checker for TypeScript interface changes. For JS/TS `state_hint` and `callback_hint`, inspect `effect_evidence` in the JSON report. Check the actual receiver and rerun suspected state leaks in reversed order and with file isolation. Review scan warnings even when unrelated partial parses leave a shortlist. A `chain_hint` counts file crossings through specific callers and can associate a Python initializer with its class. Verify that construction runs the initializer. A Python `usage_hint` combines class or typed factory use with test names and a method calling the changed declaration. Verify the indirect call at runtime. Check the reserve for Python helpers or custom discovery. A `call_path` links files through calls or inheritance and may pass through different functions in one file. If the result suggests a larger depth, review that wider set. Keep the full suite for validation.

Use `{{PMAP}} impact --symbols` for the declarations touched by Git edits, or `{{PMAP}} impact --symbols <node-id>` to follow one symbol through resolved callers, including calls within a file. MCP: `pmap_impact` with `symbols: true` and optional `paths: ["<node-id>"]`. For broad review keep the file-level pass below. Dynamic calls and changes outside mapped declarations can escape the focused view.

Run `{{PMAP}} impact` (MCP `pmap_impact`) for the current Git changes or `{{PMAP}} impact path/to/file.py` for specific files. Follow the line numbers to review dependent files. Test candidates are suggestions based on paths and static links. For a short list use `{{PMAP}} impact --tests-only --limit 3`. After a deletion or move, check the former callers in the section labelled with a Git commit. Those line numbers belong to that commit. Verify the current code before editing it.

After each edit, a short note may appear ("Method Project Map — code elsewhere depends on what you just changed"): callers in other files and the other side of every link between languages for the declarations you touched. Read it and update or check what it names before you finish; it is silent when nothing outside the file depends on the change. When it lists the same logic in other languages (a function written by hand again in Swift, Kotlin, Rust…), decide whether the same change is needed there; `{{PMAP}} twins .` lists such copies, and `{{PMAP}} twins . --exec --config twins.json` runs them on the same inputs when the project has a config.

If the repository has a `design.yaml`, run `{{PMAP}} check .` and fix any new *divergence* (a dependency the design does not allow) unless the task is to change the architecture.

A project designed in mDm has a `PROJECT.mdm` (functions, the objects they take and give). Without `design.yaml` it is the design: after building a function, write `код: <paths>` under it (or call the mDm MCP tool `set_code`), then `{{PMAP}} check .`. A divergence means the code wires together what the scheme keeps apart; fix the code, or record a question for the scheme's author (`G… ?` line / `add_gap`) rather than editing the scheme.

## For people

`{{PMAP}} ui .` opens an interactive block-diagram of the project in the browser; `{{PMAP}} html . -o map.html` writes it as one shareable file.
