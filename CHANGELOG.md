# Changelog

## 0.26.0

- Follow named and wildcard re-exports in local Python and TypeScript code, including aliases in package stubs. Rank overloads using the owner, arguments and literal values. Distinguish property reads and writes.
- Keep a locator for the outermost matched caller when a traceback contains more than two local definitions.
- [Measure public type lookup](bench/reports/members.md) on 12 new fixes with mandatory consumer checks, including TypeScript declaration diagnostics. Audit overload and property locations separately.

## 0.25.0

- Match Python, pytest and Node.js stack frames in direct context, including implicit errors. Show a second local frame when available and prioritize observed exceptions over requested replacements.
- Include companion Python and TypeScript declarations and named types from resolved imports. Read companion files through CLI and MCP source and bundle requests.
- [Compare three workflows](bench/reports/typed.md) on 12 new upstream fixes with a separate mypy or TypeScript consumer check required for every success.

## 0.24.0

- Follow up to three resolved calls to a possible Python `raise` or JavaScript/TypeScript `throw` in direct context. Show the branch, call sites and named reference within the same budget. An exception class in a report can point back to its use.
- [Compare the workflows](bench/reports/error-paths.md) on 12 fresh Python tasks. Check runtime error locations separately from changed lines, test outcomes and uncached input per verified fix.

## 0.23.0

- Focus direct context on an implementation using class and module names, named arguments and resolved calls from short wrappers. Identify the owning class in method headings and mark the matching line in long definitions. A described subclass can include its local base. Long excerpts can share the existing budget.
- [Compare the first answer and verified changes](bench/reports/localization.md) on 12 new upstream tasks across six repositories. Measure changed declarations, exact diff regions, token usage and agent calls separately.

## 0.22.0

- Keep up to three other candidate files with line numbers in `--direct` and MCP direct context. The same character limit applies and all previously visible source lines stay in place.
- [Check the result on 20 independent fixes](bench/reports/holdout.md) in eight repositories. Compare ordinary search and both direct versions across 180 Codex attempts. Report path coverage separately from visible code, test outcomes and token usage.

## 0.21.0

- Search mapped implementations by symptom or quoted diagnostic with `pmap context . --task TEXT --direct` or MCP `pmap_overview` with `direct: true`. Return numbered excerpts around strong matches, including local bindings and module-level code. Existing context modes and startup hooks keep their defaults.
- [Measure the first response](bench/reports/direct-pilot.md) on six new upstream fixes. Count verified patches, agent calls, shell commands and tokens separately. Check exactly which changed regions appeared in the initial response.

## 0.20.0

- Read up to 16 mapped symbols or file ranges together with `pmap bundle` or MCP `pmap_bundle`. Adjacent and overlapping sections share one character budget. Add `--with-source` to task context or `with_source` to MCP `pmap_overview` to include short matching definitions.
- Run tests and inspect tracked edits with `pmap run-tests --review -- COMMAND ...`. A failing test command takes precedence over Git errors. The test log remains separate from the diff.
- Measure agent calls separately from shell commands in a [new real-fix trial](bench/reports/batch-pilot.md) with public and held-out checks.

## 0.19.0

- Read inclusive file ranges with `pmap source --lines`. Reuse a task ID with `--session` or MCP `pmap_source` to skip unchanged overlaps. Omit the session for a full reread.
- Use `pmap run-tests -- COMMAND ...` to bound output, retain the command status and prioritize pytest and Node spec summaries. Optional `--log` saves the complete output in a new file.
- Compare ordinary search, adaptive context and compact reads and tests on [six new upstream fixes](bench/reports/compact-pilot.md). The separate follow-up tests shorter location searches and diffs.

## 0.18.0

- Add optional task context to the CLI, MCP server and bundled plugin. `pmap context . --task 'Cart.total'` returns matching paths and line ranges, with selected incoming references for a single match. Pipe a diff with `--task -`. Unknown names and symptoms get a short overview. Existing requests without a task keep their previous budgets.
- Compare ordinary search, an 8,000-character overview and adaptive context in [54 matched Codex attempts](bench/reports/adaptive-pilot.md). Recompute the paired comparisons locally from the published counts.

## 0.17.0

- Suggest JS and TS tests through shared module variables, object methods and callbacks keyed by an exported Symbol. At depth two or higher, hybrid JSON reports explain these with `state_hint`, `callback_hint` and `effect_evidence`. Check test order and isolation when investigating shared state.
- Use the containing directory for JS and TS `index` name matches. Keep the wider list with `--include-additional`.
- Add optional PMF `module_state` metadata. Rescan to populate it. Deferred calls and Symbol dispatch are inferred and never establish a resolved call.
- [Replay 35 new changes](bench/reports/impact-state.md) in Valibot and Nano Stores. Priority fell from 423 suggestions to 313, reaching 74 of 74 failures, up from 72. On the earlier 30 TypeScript changes, both order-dependent Valibot failures returned to priority.

## 0.16.0

- Rank tests behind two star re-exports using named imports and resolved calls. Keep ambiguous paths and ordinary runtime imports in priority. Preserve the wider list with `--include-additional`.
- Track TypeScript interface extension as type-only and retry parsing consecutive generic interface signatures. Use a `usage_hint` for named calls through a module that constructs the class and binds a matching method.
- Record named ES import aliases in the optional PMF field `import_bindings`. Rescan to populate it. Maps without this field retain wider re-export coverage.
- [Replay 30 TypeScript changes](bench/reports/impact-ts.md). Priority fell from 488 to 253 suggestions with the same 217 of 219 failures reached. Two tests failed through shared state in Valibot. Replaying the previous 59 JS and TS changes reduced suggestions from 1,555 to 1,396 without losing any previously reached failing file.

## 0.15.0

- Track direct method calls on local constants constructed from JS and TS imports inside callbacks. Retain wider file coverage when an untyped method call could hide indirect users.
- Keep partial parse warnings visible without always expanding unrelated tests. Prioritize existing tests named after direct consumers. For module-level changes at depth two or higher, `reexport_hint` allows one extra step through an explicit star re-export.
- [Replay 59 changes in five JS and TS projects](bench/reports/impact-js.md). Priority suggestions fell from 1,863 to 1,555. Reached failing files rose from 65 to 70 of 71. The remaining file was added with its fix. On the final ten changes suggestions increased from 99 to 118 with the same coverage.
- Add offline verification for paired Vitest and node:test reports. Report missed tests absent from the parent revision.

## 0.14.0

- **Default change for Git reviews.** `pmap impact` and `pmap impact --since REV` now prioritize tests with hybrid ranking. This affects `--tests-only`, JSON, MCP and Python `review()`. For both tiers use `--include-additional` or read `test_candidates` and `additional_tests` in JSON. Scripts needing the former list can use `--files` or set `hybrid` to false. Explicit file paths still use file mode.
- Add a Python `usage_hint` for tests that exercise methods through classes or typed factories. The ranking recovered the earlier Click and Jinja misses without changing resolved links.
- [Check 48 changes in four other projects](bench/reports/impact-dispatch.md). Both hybrid versions included all 37 files with repeated failures in 333 suggestions, compared with 561 in file mode. A new counter tracks changes for which every observed failing file was selected.

## 0.13.0

- Recover indirect test users through local calls and Python initializers. A new `chain_hint` in hybrid mode counts file crossings without changing symbol evidence.
- Move likely Python support files into the reserve alongside the full candidate list. Narrow indirect file expansion for mixed edits when all touched declarations in that file have test links.
- [Rechecked the Packaging miss and 38 new changes](bench/reports/impact-validation.md). On the new sample, both hybrid versions reached 28 of 30 failing files. Priority suggestions fell from 471 to 410. The scorer now separates unmeasured suggestions from checked files without a reproduced failure.

## 0.12.0

- Hybrid review now retains call and inheritance paths within the requested depth for uncovered declarations and module edits. A nearby unit test no longer crowds out more distant tests reached by calls. Import-only fallback stays local.
- Improve `name_hint` ranking for test filenames matching words in identifiers or a method’s class. Name matches cannot create a new dependency.
- [Reproduced failures](bench/reports/impact-failures.md) in historical versions of Click, Jinja, Packaging and Ky. Added paired-run verification and a static replay. The new shortlist recovered all six failing files among the 16 previously demoted co-edits. A separate sample improved from 30 to 32 of 33 failing files at the cost of 101 more suggestions. File mode remains the default.

## 0.11.0

- [Replayed 283 changes across eight external projects](bench/reports/impact-external.md). File analysis remains the default. On 123 held-out changes the hybrid shortlist reduced suggestions by 38% but moved 16 co-edited tests to the second tier.
- Add `--include-additional` to `impact --hybrid --tests-only` for both tiers in priority order. MCP accepts `include_additional: true`. Hybrid mode now also considers the nearest file paths made up of calls or inheritance, and uses test names to promote existing candidates.
- Suggest a larger depth when no tests are in range and one more step reaches a test. Keep out-of-range tests out of the list.
- Track literal CommonJS dependencies through `module.exports = require(...)` and package-root imports such as `require('..')`. Recheck cached JS maps when the scanner version or the root entry changes.

## 0.10.0

- `pmap impact --hybrid --tests-only` combines declaration and file evidence for Git edits or named symbols. It keeps edited tests, resolved callers and nearby tests for changes with weak symbol evidence. The default file mode and `--symbols` remain available.
- Use `--hybrid --json` to see the priority list, additional tests, a reason for each path and the supporting symbol links. The MCP tool accepts `hybrid: true`.
- The [history replay](bench/reports/impact-history.md) now compares all three modes. A regression test compares the shortlist to actual failures after two deliberate edits in a small fixture.

## 0.9.0

- `pmap impact --symbols` traces the declarations touched by Git changes. It matches line ranges on both sides of the diff, reports former callers of removed or renamed declarations under the old commit and flags edits outside mapped declarations.
- Pass a symbol ID or unambiguous name to follow callers without Git. Same-file calls count as steps. The MCP tool accepts `symbols: true`, with optional names in `paths`.
- The [history replay](bench/reports/impact-history.md) compares file and symbol suggestions. File mode remains the default for broad review.

## 0.8.0

- `pmap impact` now traces former dependents of deleted and moved sources in the comparison commit. The report keeps old file locations separate and labels them with the commit ID. Explicit paths still work without Git.
- `pmap impact --tests-only --limit 3` lists the first three suggested test files. Changed tests come first, followed by nearby dependencies with calls or inheritance ahead of imports at equal distance. The MCP tool supports `tests_only` and `limit`.
- [Replay test suggestions](bench/reports/impact-history.md) on earlier commits with the test edits held out.

## 0.7.0

- `pmap impact` and `pmap_impact` trace dependent files from Git changes or explicit paths. Each result includes a source line when available. The report lists candidate tests, unmapped paths and gaps in scan coverage separately.
- `pmap_check` now reports missing handlers and mismatched signatures even without a design file.
- A change to the set of ignored files, removal of a broken source file or a change in language counts now refreshes the map. CLI and MCP save snapshots atomically. Queries recover in memory if a snapshot cannot be read.
- Fixed wheel builds by moving package metadata out of the optional dependencies. Added `pmap --version` and a verification script for the installed CLI, the test suite and the generated plugin.

## 0.6.2 — 2026-10-27

Two fixes to the note after an edit, both found by replaying the 25 edits Codex made in a 48-run benchmark:

- A Codex patch whose hunk has unchanged lines between its changes was not undone, so the note could not tell what the edit changed and kept showing a JNI difference the edit had just fixed. Each hunk is now undone as one block, unchanged lines included; on the replayed edits the note now says `✓ the two sides agree now` there.
- An edit that changed several files at once (a C function, its header and every call) was compared one file at a time, so a change that kept every side in agreement was reported as `✓ the two sides agree now`. All files of one edit are now put back together before the comparison; that edit now gets no such line.

## 0.6.1 — 2026-10-26

- **The note after an edit says what the edit changed between languages**: a gap it closed or opened, a JNI or C function whose two sides now agree or differ. The files on that link (both ends, the files that spell out its name, the Dart helpers that send on the channel) are mapped twice, with the edited file as it was and as it is, so the line comes from the edit alone; a link those files cannot show is missed, not guessed. The old text is rebuilt from the Edit or apply_patch that made the change; after a whole-file Write the note says nothing about it. About 0.1 s on a plugin and 0.4 s on the 3,000 files of the Flutter SDK's packages. In the cross-language benchmark the note had said nothing on the fixes in the Kotlin and C++ channel handlers; on those fixes it now says `✓ gap closed: …`, and on the Rust side of a JNI fix `✓ the two sides agree now: …`. A fix to the keys of an event payload still gets no such line: the map does not compare payload keys.
- The note no longer shows a gap, a difference or a link that the edit has just undone (the cached map is refreshed in the background after each edit).
- `pmap twins` no longer lists the handlers of one Flutter channel on different platforms as copies: they are the two ends of one link, and a branch one of them lacks is a gap.

## 0.6.0 — 2026-10-25

**The same logic in several languages.** An app shipped on several platforms often has one piece of logic written by hand in each language. `pmap twins` finds such copies: functions in different languages that use the same rare string literals and constants (resolved through each language's constants), with where each is reached from. Pairs where one side writes the keys and the other reads them are listed apart as two ends of one format. Tests, generated and vendored files are skipped; about a second on a 2,000-file repository. `pmap twins --exec --config twins.json` builds and runs the copies on the same inputs, taken from the repository's own tests (string literals in any language that match a pattern), compares the outputs key by key and can pass each output to a judge, a program that checks it. For each difference it names the line in every copy that writes the key and when that line last changed. It reports differences, not bugs: the reference copy is only the base of the comparison. A difference counts as documented only when a comment or a `*.md` line says it is intended; `--strict` fails a CI job on any other. Test strings it cannot use as they are (interpolated, concatenated) are listed as not executed. On a team's client app written in Swift, C#, Java and Rust, the first run found that the Swift copy kept the brackets of an IPv6 host and passed ports above 65535 through; the app's own config checker refused those outputs. After an edit, the note names the other copies of the function that changed.

**Signatures and names that differ.** A link whose two ends are both known can still disagree, and no compiler sees it. `pmap check .` lists, in a new section, and `--strict` fails on: a JNI function that takes a different number of parameters than its Kotlin or Java declaration, or a parameter of a clearly different type; a C ABI function called or declared with another number of arguments than its Rust or C definition takes (header, `dart:ffi` binding, Swift, C, C++ or Go call); a channel that Dart uses under one name while a platform registers a near name that no Dart code uses. A gap also names the method the platform handles instead, when no Dart code sends it. Only certain counts are compared; on real code (the Flutter SDK, 111 pub.dev packages with native code, Go's cgo tests, four apps) the checks reported nothing and every compared pair agreed. The overview marks these `[MISMATCH]`, the note after an edit shows them on the link, and the web map lists them under the gaps. In the map file they are a `mismatch` key on the link (`bridge`), and gaps may carry `orphan`.

**Fix.** With an iOS and a macOS NetworkExtension provider, each app is linked to the provider in its own platform folder (0.5 linked the macOS app to both and showed the iOS one).

## 0.5.1 — 2026-10-24

Documentation, examples and test projects. The map, its links, gaps and notes are the same as in 0.5.0.

- The examples in the README, the guide, the format specification, the agent skill and the web map's help use an audio player now: [examples/audio_player](examples/audio_player), a Flutter plugin (Dart, Swift, Kotlin, C++) whose Windows side has no branch for `setSpeed`. The outputs shown are what `pmap check .` and the note after an edit print on it. Like the test projects, the example is left out of this repository's own map (`.pmapignore`).
- The test projects for Swift, Dart, Rust, C++ and the links between languages are renamed (`tests/fixtures/langs/*_player`) and describe an audio player. Their maps have the same nodes, links and gaps as before the rename.

## 0.5.0 — 2026-10-20

**Links between languages.** The map follows the calls that no compiler checks, so a Flutter app is no longer a set of islands, one per language:

- Flutter platform channels: `MethodChannel`, `EventChannel` and `BasicMessageChannel` calls in Dart reach the Swift, Kotlin, Java and C++ branch that handles each method (`case "connect":`, `"connect" ->`, `call.method_name() == "connect"`), and native calls back into Dart; channel names may come from constants.
- The C ABI: `dart:ffi` lookups and `@Native`, and Swift, C/C++ and Go (cgo) calls, reach `#[no_mangle]` / `export_name` Rust functions, C definitions, `@_cdecl` Swift and `//export` Go functions. A C++ call bound to a header declaration now goes to the definition in the other language.
- Pigeon: the generated `*.g.dart` stays on the map, and a call through the generated API reaches the app's Swift, Kotlin or Java implementation of it (checked on url_launcher_ios and url_launcher_android).
- JNI (`external fun` / `native` to `Java_…` functions), flutter_rust_bridge, UniFFI and Tauri commands.
- Hand-offs through the system, as possible links: Apple NetworkExtension, from the app that starts its extension to the extension's provider; Android `startService(Intent(…, X::class.java))` to `X.onStartCommand`.
- Real plugins wrap the call, and the map follows them: helpers that take the method name (`_call('pause', id)`, an extension `call` on `MethodChannel`), files that serve two channels (told apart by the handler each channel is given), `let method = call.method` aliases, handlers that answer every method alike. Checked on pub.dev plugins: audioplayers (Dart, Kotlin, Swift, C++) gets 73 links, all confirmed, each of its 23 channel methods reaching its branch on every platform; connectivity_plus gets 7.
- A channel method that one platform does not handle is a **gap**, a crash at run time: `[GAP]` in the overview, listed by `pmap check .` even without a design (`--strict` fails on it).
- In the map file such edges carry `bridge` (`via`, `name`, `method`, `to`, `missing`); the field is optional, so the format version stays 0.2.0.

**Notes after edits.** `pmap hook post-edit` runs after Claude Code's Edit / Write and Codex's apply_patch. In a few lines it tells the agent what depends on the code it just changed: callers in other files and the other side of every link between languages. It says nothing when nothing outside the file depends on the change, and never repeats itself within a session. It reads a compact index cached next to the map: 0.4 s on the 1,700-file Flutter framework. `pmap connect` adds it for Claude Code (`~/.claude/settings.json`) and Codex (`~/.codex/hooks.json`; trust it once in `/hooks`); the plugin carries it too.

**Session start.** Codex now gets the overview at session start as well (a `SessionStart` hook). The overview is shorter (4,000 characters instead of 7,500: the benchmark showed it costs as many tokens as it saves) and leads with the links between languages. The map is cached in `~/.pmap/cache` and reused while the files are unchanged; a large project without a map is scanned in the background instead of holding up the session.

**C headers** wrapped in `#ifdef __cplusplus` / `extern "C" {` parse without errors.

**mDm schemes as the design.** Without a `design.yaml`, a `PROJECT.mdm` written by [mDm](https://method-network.com/) is the design map (spec section 4.1):

- functions and objects with a `код:` line become subsystems (`f-2-1`, `o-zayavka`); folders, `file:Name` and node ids in `код:` resolve to files;
- the scheme's wiring is what the code may use: a function → its objects (required), functions joined by an object, a function and its subfunctions, objects handled by one function (permitted either way);
- objects with the same `код:` are one data type («Заявка» and «Проверенная заявка» share one class) and one subsystem;
- anything else is a divergence, reported with the function names; functions without `код:` are listed in a warning;
- the agent overview opens with the functions and their paths; `PROJECT.mdm` marks a code project for the hook.

**Honest check:** `pmap check` names every language whose grammar is missing — those files are not on the map, so "no divergences" does not cover them.

**Format:** an allowed dependency may say `required: false` — it is permitted but its absence is not reported. Optional, so the format version stays 0.2.0.

## 0.4.0 — 2026-10-19

**More languages:** Swift, Dart / Flutter, Rust and C / C++ (Win32, C++/WinRT).

- **Swift:** SwiftPM and Xcode modules, protocols, extensions.
- **Dart:** `package:` imports, `export` barrels, prefixes, `part` files, widgets, mixins and extensions.
- **Rust:** crates and workspaces, `mod` files, `use` paths, `pub use`, `impl` blocks and traits, `Self`, `?` and `unwrap()`.
- **C / C++:** `#include`, namespaces, methods defined outside their class (header declarations give way to definitions).

**Gemini CLI:** `pmap connect --gemini` (also part of `--all`) adds the MCP server to `~/.gemini/settings.json` and a rule to `~/.gemini/GEMINI.md`.

**Better links in every typed language:**
- A call through a variable or field of a project class is now **confirmed** when no subclass overrides the method, because the compiler checks declared types. Through an interface, protocol or trait it stays **possible**. Python keeps its rule, since annotations are not checked.
- Types follow call chains (`a.b().c()`), fields of variables, getters and static fields in the middle of a chain, enum variants and generic bounds (`P: Trait`, `impl Trait`).
- Values made by library calls, and methods inherited from library types, are library calls, not gaps in the map.

**Measured on real code** (share of the calls the map judges):

| Code | Confirmed / possible / unresolved |
|---|---|
| Flutter framework | 90% / 3% / 7% |
| Go `net/http` | 73% / 4% / 23% |
| Rust `time` | 65% / 4% / 31% |
| Rust `openmls`, library code | 61% / 0% / 39% |

## 0.3.0 — 2026-10-19

**Languages besides Python.** TypeScript / JavaScript, Go, Java, Kotlin and C# are mapped with tree-sitter, with the same confidence rules as Python (resolved / inferred / unresolved). One project may mix languages.

- TypeScript / JavaScript: ES modules and CommonJS, `tsconfig` / `jsconfig` path aliases, barrel re-exports, monorepo packages, JSX components.
- Go: `go.mod` modules, packages spread over files, methods on receivers, embedding, interfaces.
- Java / Kotlin: packages, single, wildcard and static imports, same-package classes, Kotlin top-level functions.
- C#: block and file-scoped namespaces, `using`, `using static`, `global using`, aliases, records, top-level statements.
- Variable types come from declarations, constructors and the declared result types of project functions, also through fields.
- The grammars are optional: `pmap langs` shows what is installed, `pmap langs install` puts them into `~/.pmap/venv`. The installers do it by default; `--python-only` skips it.
- The map gets a `languages` section, and files parsed with errors are reported as `partial_parse`. The format version stays 0.2.0 because both fields are optional.

**Interface.**
- An English / Russian switch, a one-minute guided tour and a built-in reference.
- A project switcher with the system folder dialog, a typed path and recent projects.
- *Show in Finder / Explorer*.
- Shorter package labels for Java-style source trees and a languages panel.
- Link options for published maps: `?lang=`, `?tour=0`, `#open=`, `#select=` and `#view=design`.

**Start and install.**
- `pmap ui` and a **Method Project Map** app shortcut on macOS, Windows and Linux. They open the last project and reuse a running map. The map stops on its own after its tab is closed.
- Launchers run Python in isolated mode, so a project's own `pmap` or `json.py` can never be imported by the map.

**Docs.** User guides in English and Russian, `README.ru.md`, screenshots.

## 0.2.0 — 2026-10-19

First public version: the Python scanner with explicit confidence levels, the PMF 0.2 format and JSON Schema, the Reflexion check against `design.yaml`, the block-diagram web UI, an MCP server, the session-start overview for Claude Code and Codex, the plugin, and the agent benchmark.
