<h1 align="center">Method Project Map</h1>

<p align="center">
  <b>See how a codebase is built — and let your AI agent see it too.</b>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python | TypeScript | JavaScript | Go | Java | Kotlin | C# | Swift | Dart | Rust | C/C++" src="https://img.shields.io/badge/languages-Python%20%7C%20TS%2FJS%20%7C%20Go%20%7C%20Java%20%7C%20Kotlin%20%7C%20C%23%20%7C%20Swift%20%7C%20Dart%20%7C%20Rust%20%7C%20C%2B%2B-8A2BE2.svg">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB.svg">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-brightgreen.svg">
  <img alt="macOS | Linux | Windows" src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg">
</p>

<p align="center">
  <b>English</b> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  A project by <a href="https://method-network.com/"><b>Method Network</b></a>
</p>

![Method Project Map: packages stacked in layers, the links of the selected package](docs/images/overview-en.png)

**Method Project Map** reads a codebase statically (Python, TypeScript / JavaScript, Go, Java, Kotlin, C#, Swift, Dart / Flutter, Rust, C / C++) and draws its structure: packages, files, classes, functions, and who imports, calls and inherits whom. No AI and no network are involved: the map is computed, so it is the same every time and refreshes itself when the code changes.

One map serves three jobs:

- **For people**, an interactive block diagram in the browser. Packages are stacked in layers, from entry points down to the foundation; click a card to see what it uses and what uses it — also across languages: from a Flutter screen through a platform channel into Swift, Kotlin or C++, and on into a Rust core.
- **For AI coding agents** (Claude Code, Codex, any MCP client): right after the agent edits code, a short note names what depends on that code elsewhere — callers in other files and the other side of every link between languages — so a change does not stop halfway. Plus a compact overview at the start of a session and precise queries instead of reading whole files.
- **For architects and CI**, the intended architecture (`design.yaml`) checked against the real code, and the **gaps between languages**: a channel method that one platform does not handle. Every finding comes with the file and line.

Every link carries a confidence level: **confirmed**, **possible** or **unresolved**. The map never presents a guess as a fact.

## What should I check after a change?

Try the bundled example with Python 3.9+ before installing anything. Suppose you change how orders are stored. Which parts of the app depend on that file?

```bash
git clone https://github.com/lstcrsdd/method-project-map.git
cd method-project-map
python3 -m pmap impact app/db/repository.py --repo examples/toy_project
```

```text
Review: app/db/repository.py
Dependent files: 2 (resolved links, depth 2)
  1  app/services/order_service.py:19  calls app/db/repository.py
  2  app/ui/cli.py:17  calls app/services/order_service.py
```

The service calls the repository on line 19. The CLI calls the service on line 17. Open those lines to see whether your change affects either caller.

**Which callers use one function?** Try the discount calculation in the same example.

```bash
python3 -m pmap impact --symbols validate_discount --repo examples/toy_project
```

The report follows `validate_discount` to `OrderService.create_order` in the same file (line 23), then to `handle_create_order` in the CLI (line 18). Run `pmap impact --symbols` without a name to select declarations from a Git diff. For a wider review, including imports and module-level changes, use `pmap impact --files`.

In your own repository, run `pmap impact` to review staged, unstaged and untracked changes against HEAD. Use `pmap impact --since main --depth 3 --json` for all results against a local revision, or pass specific files without Git. Paths are relative to the project root. With the checkout above you can also run `python3 -m pmap impact pmap/loader.py` to see candidate tests in this project.

**Which tests should I run first?** For Git changes, `pmap impact --tests-only` now prints the hybrid shortlist. Add `--include-additional` to print the reserve next. On [48 historical changes across four Python projects](bench/reports/impact-dispatch.md), hybrid selected 333 paths against 561 in file mode. Both reached all 37 files with reproduced failures.

On [35 new changes in Valibot and Nano Stores](bench/reports/impact-state.md), version 0.17.0 reduced priority suggestions from 423 to 313 and reached all 74 reproduced failures, up from 72. The reduction came from Nano Stores. Valibot gained six suggestions, including two failing cache suites. The new shared-state hints also recovered both earlier order-dependent failures in Valibot on the [previous 30 TypeScript changes](bench/reports/impact-ts.md).

**Upgrading from 0.13 or earlier?** Use `pmap impact --files --tests-only` in scripts that expect the old list. Explicit file paths still use file mode. In Git reviews, `--json` separates `test_candidates` and `additional_tests` and shows the reason for each path in `test_reasons`. Static analysis can miss dynamic calls. Run the full suite before merging.

When Git shows a source file was removed or moved, the report also lists its former dependents. The commit ID beside them tells you which version the line numbers belong to. This works without switching branches or saving a map first.

## Quick start

You need Python 3.9 or newer to run the tool, whatever language your project is in. The installer also fetches the tree-sitter grammars for the other languages (about 15 MB from PyPI, into `~/.pmap/venv`); add `--python-only` to skip them.

```bash
git clone https://github.com/lstcrsdd/method-project-map.git
cd method-project-map
./install.sh          # Windows: install.bat
```

Then open **Method Project Map** from Applications (macOS), the Start menu (Windows) or the app menu (Linux), or run `~/.pmap/bin/pmap ui`. The first time, it asks which project folder to show, and it offers a one-minute tour.

<details>
<summary>Installer options and running without installing</summary>

| | macOS / Linux | Windows |
|---|---|---|
| Install and connect Claude Code (default) | `./install.sh` | `install.bat` |
| …connect Codex / both agents | `./install.sh --codex` / `--all` | `install.bat --codex` / `--all` |
| Install without connecting any agent | `./install.sh --none` | `install.bat --none` |
| Skip the grammars for other languages | `./install.sh --python-only` | `install.bat --python-only` |
| Run from the downloaded folder | `./pmap-ui.sh`, or double-click `Method Project Map.command` on macOS | double-click `pmap-ui.bat` |

Everything goes to `~/.pmap`, plus the app shortcut. To undo: `pmap disconnect --all`, `pmap shortcut --remove`, then delete `~/.pmap`.
</details>

## What you can do

| | |
|---|---|
| **Browse in three levels**: overview → package → file. Inside a file you see three columns: who uses it, what it contains, what it uses. Click a function to keep only its own callers and callees. | ![File view](docs/images/file-en.png) |
| **Check the architecture**: describe the subsystems and the allowed dependencies in `design.yaml`. The Architecture view and `pmap check` show where the code breaks the rules; `pmap check --strict` fails a CI job when it does. | ![Architecture view](docs/images/design-en.png) |

More:

- switch between projects in Finder, Explorer or the recent list;
- search classes, functions and files by name;
- show the code of a single function;
- open a file in Finder or Explorer;
- export diagrams to Mermaid;
- save the whole map as one self-contained HTML page for a website or wiki;
- use the interface in **English and Russian**, with a built-in reference and a guided tour.

## Languages

| Language | What the map understands |
|---|---|
| **Python** | imports (relative, `src/` layouts, re-exports), calls through scopes and type annotations, inheritance — built in, no dependencies |
| **TypeScript / JavaScript** | ES modules and CommonJS, `tsconfig` path aliases, barrel re-exports, monorepo packages, JSX components |
| **Go** | `go.mod` modules, packages spread over files, methods on receivers, embedding, interfaces |
| **Java / Kotlin** | packages, single, wildcard and static imports, same-package classes, Kotlin top-level functions, both in one project |
| **C#** | block and file-scoped namespaces, `using`, `using static`, `global using`, aliases, records, top-level statements |
| **Swift** | SwiftPM and Xcode modules (files of a module see each other), `import`, protocols, extensions, `init` |
| **Dart / Flutter** | `package:` and relative imports, `export` barrels, `as` prefixes, `part` files, widgets, mixins, extensions |
| **Rust** | crates and workspaces, `mod` files, `use` with `crate::` / `self::` / `super::`, `pub use` re-exports, `impl` blocks and traits |
| **C / C++** | `#include`, namespaces and `using namespace`, classes, methods defined outside the class (`Type::m` in a .cpp), Win32 and C++/WinRT calls left to the headers |

One project may mix languages. Variable types are followed through declarations, constructors, the declared results of project functions (also along `a.b().c()` chains, `?`, `unwrap()`) and field types. In typed languages the compiler checks declared types, so a call on a project class is **confirmed** unless a subclass overrides the method; through an interface, protocol or trait it is **possible**. Values made by libraries are recognised as such: calls on them are library calls, not gaps in the map.

Measured on real code (calls the map judges; library calls excluded):

| Code | Files | Time | Confirmed | Possible | Unresolved |
|---|---|---|---|---|---|
| Flutter framework (Dart) | 1,712 | 20 s | 90% | 3% | 7% |
| Go `net/http` | 157 | 0.6 s | 73% | 4% | 23% |
| Rust `time` crate | 164 | 0.3 s | 65% | 4% | 31% |
| Rust `openmls` crate, library code | 263 | 0.5 s | 61% | 0% | 39% |

What stays unresolved is genuinely unknown to a static reader: code generated by macros, closures without types, values from functions without declared types. `pmap langs` shows which grammars are installed; `pmap langs install` adds them.

## Links between languages

Some calls are checked by no compiler: a Flutter app reaches Swift, Kotlin and C++ through a channel name and a method name, both plain strings, and Dart, Swift, C++ and Kotlin reach a Rust core through symbol names. Rename one side and the app still builds; it fails at run time. The map links both sides:

| Link | From | To |
|---|---|---|
| Flutter platform channels (method, event, message) | `invokeMethod('pause')` in Dart, and back | the `case "pause":` / `"pause" ->` / `method_name() == "pause"` branch in Swift, Kotlin, Java, C++ |
| C ABI (FFI) | `dart:ffi` `lookup` / `@Native`, Swift, C/C++, Go (cgo) | `#[no_mangle]` Rust functions, C definitions, `@_cdecl`, `//export` |
| JNI | `external fun` / `native` in Kotlin and Java | `Java_<package>_<class>_<method>` in Rust or C |
| Generated bindings | Pigeon, flutter_rust_bridge, UniFFI, Tauri `invoke` | the Swift / Kotlin / Java implementation of the Pigeon API, the Rust function or command |
| System hand-offs (possible links) | NetworkExtension (Apple): the app starts its extension; Android `startService(Intent(…))` | the extension's provider; the service's `onStartCommand` |

On [examples/audio_player](examples/audio_player), a Flutter plugin whose Windows side has no branch for `setSpeed`:

```text
$ cd examples/audio_player
$ pmap check .
No design map (design.yaml or PROJECT.mdm): only the links between languages are checked.

Links between languages: 25 (channel 25)
[!] GAPS (a platform that handles the channel does not handle this method):
  ✗ channel audio/player: "setSpeed" is called from Dart (lib/player.dart:59) but C/C++ (windows) does not handle it (windows/audio_player_plugin.cpp:43)
```

A **gap** is a channel method that one platform does not handle: the call crashes on that platform only. `pmap check .` lists gaps, with or without a `design.yaml`, and `--strict` fails a CI job on them. When the platform handles a method that no Dart code sends, the gap names it: `(Android handles "relase" at …ControlHandler.kt:24, which no Dart code sends)`.

Both ends of a link can also be found and still disagree. `pmap check .` lists these as **signatures and names that differ**, and `--strict` fails on them too:

```text
[!] SIGNATURES AND NAMES THAT DIFFER (both sides are known and do not agree):
  ✗ C ABI player_core_open: Rust takes 2 parameters (rust/src/ffi.rs:7); native/player_core.h:10 declares 1; ios/Runner/CoreBridge.swift:6 passes 1
  ✗ JNI NativeCore.load: Kotlin declares parameter 1 as uri: String (…/NativeCore.kt:16), Rust takes it as uri: jboolean (rust/src/jni.rs:28)
  ✗ JNI NativeCore.setVolume: Kotlin declares 2 parameters (…/NativeCore.kt:14), Rust takes 1 after env and this (rust/src/jni.rs:23)
  ✗ event channel player/levels (lib/player/player_channel.dart:11): no iOS code in this project registers this name; iOS code registers player/level, which no Dart code listens to (ios/Runner/StatsChannel.swift:8)
```

(from the test project `tests/fixtures/langs/contracts_player`). A count is compared only when both sides are certain: macros, variadics, overloaded natives, trailing closures and C functions declared with `()` are skipped, not reported, and a channel name is paired only with a near name in the same package. On real code (the Flutter SDK, 111 pub.dev packages with native code, Go's cgo tests and four apps with 18 to 333 links each) the checks reported nothing: the 1,699 C ABI uses and 42 JNI functions whose two sides were both known all agreed. The channel-name check met no candidate there, so it has been tried on test projects only.

## The same logic in several languages

An app shipped on several platforms often has one piece of logic written by hand in each language: parsing a link, building a config, formatting a value. Nothing checks that the copies stay the same. `pmap twins` finds such copies; `pmap twins --exec` runs them on the same inputs and compares what they print.

**Finding them** is static and takes about a second on a 2,000-file repository. Functions in different languages that use the same rare string literals and constants (keys such as `"codec"` or `"peer_cidr"`) form a candidate group. Tests, generated and vendored files are skipped. A candidate may be a hand-written copy, the other end of one format (one side writes the keys, the other reads them; listed separately), or unrelated, so a group is a lead, not proof:

```text
$ pmap twins tests/fixtures/twins
1 candidate group: functions in different languages that use the same rare string literals. Each may be a hand-written copy, the other end of one format, or unrelated (static, not proof; `--exec` compares outputs)

buildConfig / build_config  (literal overlap 1.00, twin:327d6fc44e)
  kotlin/StreamLink.kt:11  buildConfig  (Kotlin, no proven callers in the map; overlap 1.00 with buildConfig: 26 of 27 literals, same name: yes; ...)
  python/stream_link.py:17  build_config  (Python, reached from app code; overlap 1.00 with buildConfig: 23 of 23 literals, same name: yes; ...)
  rust/main.rs:44  build_config  (Rust, reached from app code; ...)
  swift/main.swift:14  buildConfig  (Swift, reached from app code; ...)
  shared literals: "peer", "cache", "codec", "enabled", "fallback", "host", "kind", "local" (+19 more)
```

**Running them** takes a config: how to build and run each copy (one input per line on stdin, one output per line on stdout) and, optionally, a judge, a program that checks one output (for example the tool that will read the config). The inputs come from the repository's own tests: every string literal, in any language, that matches `from_tests`.

```json
{
  "groups": [{
    "name": "stream link -> player config",
    "inputs": {"from_tests": "(?:stream|podcast)://.*"},
    "reference": "rust",
    "judge": ["python3", "{config_dir}/check_config.py", "{file}"],
    "copies": [
      {"name": "rust", "language": "Rust", "files": ["rust/main.rs"],
       "build": ["rustc", "-o", "{work}/twin", "{repo}/rust/main.rs"], "run": ["{work}/twin"]},
      {"name": "swift", "language": "Swift", "files": ["swift/main.swift"],
       "build": ["swiftc", "-o", "{work}/twin", "{repo}/swift/main.swift"], "run": ["{work}/twin"]},
      {"name": "python", "language": "Python", "files": ["python/stream_link.py"],
       "run": ["python3", "{repo}/python/stream_link.py"]}
    ]
  }]
}
```

```text
$ pmap twins tests/fixtures/twins --exec --config twins.json
stream link -> player config
  inputs: 5 from tests, 0 synthetic
  agree on 2 of 5 inputs: 1 identical outputs the judge accepts, 0 identical outputs the judge refuses, 1 rejected by every copy
  compared against rust (the base chosen in the config; pmap does not assume it is right)
  ...
2. the judge accepted the output of rust, python and refused the output of swift  [no explanation found]  1 input(s)
     first input: stream://listener@[2001:db8::1]:8443?codec=opus#Name (tests/test_links.py:13)
     swift (first input): refused: FATAL: cannot parse prefix '[2001:db8::1]/128'
4. sources[0].host  (different values: rust+python vs swift)  [no explanation found]  1 input(s)
     rust (first input): "2001:db8::1"
     swift (first input): "[2001:db8::1]"
     writer in swift: swift/main.swift:27 (the only line writing the key; line last changed: ...)
       comment near it: swift/main.swift:23: // URLComponents keeps the brackets of an IPv6 host.
6. sources[0].eq  (present in one, absent in another: rust+swift vs python)  [documented]  1 input(s)
     documented at python/stream_link.py:4: Intended difference: this copy never writes `eq` ...
```

How to read the report:

- A difference is a difference, not a bug. pmap does not know which copy is right; `reference` is only the base the others are compared against.
- For each differing key it names the line in each copy that writes it and when that line last changed (`git blame`).
- A difference is `[documented]` only when a comment in one of the copies or a `*.md` line says it is intended. Fingerprints listed in `twins-accepted.json` next to the config are known differences. `--strict` exits with 1 on any other difference, for CI.
- Test strings that cannot be used as they are (interpolated, concatenated) are listed as not executed, never dropped silently; copies are built from the committed files (`git` at `rev`, default `HEAD`).

On a team's client app written in Swift, C#, Java and Rust, the first run over 69 links from its tests and one written for the run found two differences the app's own config checker confirms: the Swift copy kept the brackets of an IPv6 host and passed ports above 65535 through, and the checker refused both outputs, while the Rust copy rejected or fixed those inputs.

After an edit, the note names the other copies of the function you changed ("same logic in other languages … check whether the same change is needed there").

## For AI agents

```bash
pmap connect --claude      # or --codex, --gemini, --all; undo with pmap disconnect --all
```

This installs, for Claude Code and Codex:

- a **note after each edit** (a `PostToolUse` hook): what depends on the code the agent just changed, in other files and other languages. It is silent when nothing does, and it never repeats itself within a session. After a change to `AudioPlayer.pause` in the example plugin:

  ```text
  Method Project Map — code elsewhere depends on what you just changed; keep it in step:
  AudioPlayer.pause (lib/player.dart:41)
    → android/src/main/kotlin/dev/example/audio_player/AudioPlayerPlugin.kt:112  AudioPlayerPlugin.onMethodCall  (Kotlin, channel audio/player "pause")
    → ios/Classes/AudioPlayerPlugin.swift:88  AudioPlayerPlugin.handle  (Swift, channel audio/player "pause")
    → windows/audio_player_plugin.cpp:57  AudioPlayerPlugin::HandleMethodCall  (C/C++, channel audio/player "pause")
    used in 1 other file:
      lib/ui/controls.dart:23  Controls.onPause
  ```

  When the edit changes a link between languages, the note says so first. The files on that link are mapped twice, before and after the edit, so the line comes from the edit alone. Adding the missing branch to the Windows side of the example plugin gives:

  ```text
  This edit changed what the map finds between languages:
    ✓ gap closed: channel audio/player "setSpeed" is handled in C/C++ (windows) now
  ```

  A rename on one side gives `✗ new gap: …` for each platform it breaks, and a JNI or C function whose parameters stop matching gives `✗ the two sides differ now: …`. After a whole-file Write the old text is unknown, so the note says nothing about what changed.

- a short **overview at session start** (a `SessionStart` hook): languages, links between languages and gaps, then packages and files;
- a skill, a rule, and an MCP server with the tools `pmap_overview`, `pmap_find`, `pmap_show`, `pmap_source`, `pmap_bundle`, `pmap_impact`, `pmap_check`, `pmap_stale` and `pmap_scan`.

Every change is a marked block with a backup. Codex runs the hooks once you trust them: open `/hooks` in Codex.

The same can be installed as a plugin:

```text
/plugin marketplace add lstcrsdd/method-project-map      # Claude Code
/plugin install project-map@method-project-map
```

Agents follow one protocol whatever the transport. Rely on `resolved` links, verify `inferred` ones, read the code for `unresolved`. See [docs/AGENT_PROTOCOL.md](docs/AGENT_PROTOCOL.md).

### Start with a task

```sh
pmap context . --task 'Cart.total'
pmap context . --task 'src/cart.py:42'
git diff | pmap context . --task -
```

In MCP, pass `{"task":"Cart.total"}` to `pmap_overview`. A match gives paths, line ranges and IDs for `pmap show` or `pmap source`. With a single match you may also see tests and callers. Check the module or class for `[name only]` matches. A symptom without a recognizable name gets a short overview. Task context defaults to 2,000 characters. Omit the task to keep the usual overview.

If you know only the symptom, use words from the source or a quoted error message. Direct search shows numbered excerpts. Include a class name or a failing argument like `retries=0` to help locate a method or branch. In long definitions, `match L42` points to the line that guided the excerpt. If other files also match, look under `Other candidates` for up to three more paths with line numbers. Check the match before editing. In MCP pass `direct: true` alongside `task` in `pmap_overview`.

```sh
pmap context examples/toy_project --task 'handle_create_order() raises ValueError "Invalid order parameters"' --direct
```

Here the call on line 18 in `app/ui/cli.py` leads to `OrderService.create_order`. The excerpt shows the guard on line 25 and the `raise` on line 26. For Python, JavaScript and TypeScript, `Possible error site` can follow up to three resolved calls. Confirm the path with a failing test or traceback before editing.

If you have a traceback, pass it directly. The first excerpt shows the innermost matching project frame, even when a built-in operation raised the error. A second excerpt can show the caller.

```sh
pmap context . --direct --task - < failure.log
```

For API changes, check the related type declaration in the response. Read more with `pmap source src/client.pyi --lines 20-40` or `pmap bundle src/client.js:10-24 src/client.d.ts:7-18`. Run the project’s type checks as well as its tests.

For a specific overload or property, include the public name and a concrete call. In a checkout of [Remeda](https://github.com/remeda/remeda/blob/800d4e823054b7ee999bc8b7c061f65b6be5805a/packages/remeda/src/add.ts#L33), this selects the one-argument overload that returns a function.

```sh
pmap context . --direct --task 'R.add(5)(10)'
```

The map follows local re-exports and aliases. The selected signature is a candidate. Confirm it with the package’s type checker. [More examples and limits](docs/guide.en.md#reading-a-traceback-or-a-type-declaration).

### Keep test output and repeated reads short

```sh
pmap source src/cart.py --lines 40-68 --session cart-42
pmap source src/cart.py --lines 30-90 --session cart-42
pmap run-tests -- python -m pytest -q
pmap run-tests -- node --test --test-reporter=spec
```

With a fresh session ID per task, the second read skips unchanged lines 40–68. Omit the session for a full reread. The test wrapper preserves the exit status and prioritizes summaries and failure names within 2,000 characters. Add `--log NEW_FILE` before `--` to save the complete output. See [limits and data storage](docs/AGENT_PROTOCOL.md#reading-and-checking-a-change).

For several known locations, group reads in one call. To see short matching definitions in the first response, add `--with-source` to your task. Use `--review` inside a Git repository to include the whitespace check and a short diff of tracked changes against HEAD.

```sh
pmap context . --task 'Cart.total' --with-source
pmap bundle src/cart.py:40-68 tests/test_cart.py:10-22
pmap run-tests --review -- python -m pytest -q
```

In MCP, use `pmap_overview` with `with_source: true` and `pmap_bundle` with a `refs` array. The test command runs only in the CLI.

### Benchmark

In [the public API experiment](bench/reports/members.md), Codex made 108 attempts on 12 new fixes across seven repositories. Each fix had to pass runtime tests and a private mypy or TypeScript check. For TypeScript, the compiler also checked imported declaration files.

| Measure | Ordinary search | Direct 0.25 | Direct 0.26 |
| --- | ---: | ---: | ---: |
| Passed runtime and type checks | 36/36 | 36/36 | 36/36 |
| Uncached input per verified fix | 22,639 | 19,600 | 19,763 |
| Agent tool calls | 190 | 176 | 177 |
| Shell commands | 181 | 246 | 240 |

Direct 0.26 used **12.7% less uncached input per verified fix** than ordinary search (paired 95% interval, 8.2–17.0% less). This includes compact test output. Compared with 0.25 it used 0.8% more input, with no clear difference. Repeated source lines in command results increased from 339 to 375.

The first response showed 8 of 42 labelled public declarations, up from 5 with 0.25. It showed a changed region in 6 of 12 tasks. On a separate [navigation check](bench/reports/public-navigation.json) with explicit calls and property names, 0.26 returned all eight target signatures in HTTPX and Remeda. The [20% target](https://github.com/lstcrsdd/method-project-map/issues/12) remains open.

Earlier trials cover [tracebacks and types](bench/reports/typed.md), [static error paths](bench/reports/error-paths.md), [methods and lines](bench/reports/localization.md), [alternative paths on 20 tasks](bench/reports/holdout.md), [direct search](bench/reports/direct-pilot.md), [batched commands](bench/reports/batch-pilot.md), [compact reads and tests](bench/reports/compact-pilot.md) and [adaptive context](bench/reports/adaptive-pilot.md).

## With mDm

[mDm](https://method-network.com/) is the functional-scheme editor of the same Method Network. The scheme it hands to a coding agent (`PROJECT.mdm`) works as this map's design: the agent adds a `код:` line with paths to each function, and `pmap check .` compares the wiring in the code with the wiring on the scheme. The agent's overview starts with the functions and where they live. Details: [the guide](docs/guide.en.md#an-mdm-scheme-instead-of-designyaml).

## Documentation

- **User guide**: [English](docs/guide.en.md) · [Русский](docs/guide.ru.md). Covers installation, reading the map, `design.yaml`, AI agents, every command and troubleshooting.
- **Agent protocol**: [docs/AGENT_PROTOCOL.md](docs/AGENT_PROTOCOL.md). Describes how agents get and use the map.
- **Changelog**: [CHANGELOG.md](CHANGELOG.md).
- **Map format (PMF 0.2)**: [spec/PMF-v0.md](spec/PMF-v0.md) and the [JSON Schema](spec/pmf-v0.schema.json).

## How it works

1. **Scan.** Python's own `ast` parser reads Python files, tree-sitter the other languages. Imports, calls and base classes are resolved through scopes, import roots (`src/` layouts are detected) and type annotations. A link that cannot be proven is marked `inferred`, with its candidates, or `unresolved`. It is never silently promoted.
2. **Map.** The result is an *actual map* in the PMF format (`.pmap/actual.json`), with file hashes so that a stale map is never served.
3. **Compare.** An optional *design map* (`design.yaml`) is compared with the actual map using the Reflexion model (Murphy & Notkin, 1995). The result is convergences, divergences and absences.
4. **Deliver.** The same map is served to people (web UI), agents (overview, CLI, MCP) and CI (`pmap check`).

## Repository layout

```text
pmap/            the tool: scanner, parsers (pmap/langs for languages besides Python), queries, Reflexion, web UI, MCP server
spec/            PMF 0.2 format specification and JSON Schema
docs/            user guides (EN/RU), agent protocol, screenshots
plugins/         generated plugin for Claude Code and Codex (scripts/build_plugin.py)
examples/        toy_project: a small project with design.yaml and one deliberate architecture violation;
                 audio_player: a Flutter plugin with one deliberate gap (no setSpeed on Windows)
bench/           agent benchmark: tasks, synthetic projects, hidden tests, reports
tests/           unit tests and one small project per language (python3 -m unittest discover -s tests)
```

## Limitations

- No type checker: calls on values whose type the map cannot see (untyped variables, library return values) stay unresolved.
- Links between languages are found by names: a channel or symbol name built at run time is not followed; Objective-C and React Native modules are not read yet.
- Generated or vendored code clutters the map; leave it out with `.pmapignore`.
- Static, closed-world analysis: no calls from code outside the repository, no monkey-patching, no `getattr` by name.
- The Windows installer, the Windows and Linux shortcuts and folder dialogs, and the Codex plugin install have not been tried on real machines yet; Swift and C++ have been checked on test projects only. Reports are welcome.

## Contributing

Issues and pull requests are welcome. Before sending a change, run `python3 -m unittest discover -s tests` on Python 3.9 or newer. After changing `pmap/`, rebuild the plugin with `python3 scripts/build_plugin.py`. Notes for coding agents are in [AGENTS.md](AGENTS.md).

For a clean install, CLI smoke test, plugin comparison and full test run, use `python3 scripts/verify.py`. Add `--langs` to install and require every optional grammar. This creates a temporary virtual environment and needs access to PyPI.

## License

[MIT](LICENSE) © lstcrsdd · [Method Network](https://method-network.com/)
