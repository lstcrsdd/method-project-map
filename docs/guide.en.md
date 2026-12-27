# Method Project Map — user guide

[Русская версия](guide.ru.md) · [Back to README](../README.md) · [Method Network](https://method-network.com/)

This guide covers installing Method Project Map, reading the map, checking architecture, connecting AI agents and every command. The map itself has the same material built in: press **?** for the reference or take the one-minute tour.

- [1. Install](#1-install)
- [2. First start](#2-first-start)
- [3. Reading the map](#3-reading-the-map)
- [4. Projects and what goes on the map](#4-projects-and-what-goes-on-the-map)
- [5. Checking architecture with design.yaml](#5-checking-architecture-with-designyaml)
- [6. AI agents](#6-ai-agents)
- [7. Sharing a map](#7-sharing-a-map)
- [8. Command reference](#8-command-reference)
- [9. Troubleshooting](#9-troubleshooting)
- [10. Uninstall](#10-uninstall)

## 1. Install

You need **Python 3.9 or newer** to run the tool, whatever language your project is in. Python projects need nothing else. For TypeScript / JavaScript, Go, Java, Kotlin, C#, Swift, Dart, Rust and C / C++ the installer downloads the tree-sitter grammars (about 15 MB from PyPI) into its own environment, `~/.pmap/venv`; `--python-only` skips that, and `pmap langs install` adds it later.

```bash
git clone https://github.com/lstcrsdd/method-project-map.git
cd method-project-map
```

| | macOS / Linux | Windows |
|---|---|---|
| Install and connect Claude Code (default) | `./install.sh` | `install.bat` |
| Install and connect Codex | `./install.sh --codex` | `install.bat --codex` |
| Install and connect every agent (Claude Code, Codex, Gemini CLI) | `./install.sh --all` | `install.bat --all` |
| Install without connecting any agent | `./install.sh --none` | `install.bat --none` |
| Skip the grammars for other languages | add `--python-only` | add `--python-only` |

The installer:

1. copies the tool to `~/.pmap` and creates the `pmap` command in `~/.pmap/bin` (`pmap.cmd` on Windows);
2. creates a **Method Project Map** shortcut:
   - macOS: `~/Applications/Method Project Map.app` (found by Spotlight and Launchpad);
   - Windows: an entry in the Start menu;
   - Linux: an entry in the application menu (`~/.local/share/applications/method-project-map.desktop`);
3. connects the AI agent you chose (see [section 6](#6-ai-agents)).

Optional: add `~/.pmap/bin` to your `PATH` to type just `pmap`.

**Without installing.** You can also run the map straight from the downloaded folder: double-click `Method Project Map.command` (macOS) or `pmap-ui.bat` (Windows), or run `./pmap-ui.sh` (Linux, macOS).

## 2. First start

Open the **Method Project Map** shortcut or run `pmap ui`.

- The first time, a folder dialog asks which project to show (Finder on macOS, Explorer on Windows, the desktop's dialog on Linux).
- Later starts open the last project straight away.
- The map opens in your browser. A one-minute tour is offered on the first visit; you can take it again at any time with **?** → **Take the 1-minute tour**.
- Starting the shortcut again does not start a second copy: it opens the map that is already running.
- The map stops by itself about 15 minutes after its browser tab is closed.

On macOS the first start of the shortcut may ask whether *Method Project Map* may read files in the project folder (for example on an external disk). Allow it once.

To open a particular project from a terminal: `pmap ui /path/to/project`.

## 3. Reading the map

![Overview](images/overview-en.png)

### Three levels

| Level | A card is | Shows |
|---|---|---|
| **Overview** | a package (folder of code) | all packages, stacked in layers |
| **Package** | a file of that package | the files in layers, plus the packages it uses and is used by |
| **File** | a class or function | three columns: who uses the file · what is inside · what it uses |

- **Click** a card to select it and see its links.
- **Double-click** it, or press **Open** in the side panel, to go inside.
- The path at the top (*All packages › billing › invoices.py*), `Esc` or `Backspace` take you one level up.
- The **Files** tree on the left jumps to any package, file, class or function.

### Layers

Cards are stacked by dependency:

- the **top layer** uses the layers below and nothing uses it: entry points, command line, tests;
- the **foundation** at the bottom depends on nothing in view: models, utilities, the core;
- the layers in between build on the ones under them.

When code at the bottom uses code at the top, the design usually deserves a closer look.

### Arrows and colours

Arrows are drawn **only for the selected card**, so the picture stays readable:

- **blue** — what the selected item uses;
- **green** — what uses the selected item;
- a card with a **red** frame both uses the selection and is used by it (a cycle);
- **dashed amber** — a possible link (see below).

Cards that are not related to the selection fade. Click an empty spot to clear the selection.

### Inside a file

![File view](images/file-en.png)

The left column lists the files that use this file, the middle one its classes, functions and methods, the right one the files it uses (libraries are folded into one card). Click a function or method to keep only **its own** callers and callees; **show all** brings the whole file back.

### Confirmed, possible and unresolved links

The map never presents a guess as a fact. Every link has a confidence level:

| Label | Meaning | What to do |
|---|---|---|
| **confirmed** (`resolved`) | proven from the code: a direct import, a call of an imported function, a base class, a method of a typed variable's class that no subclass overrides | rely on it |
| **possible** (`inferred`) | likely but not proven: a call through an interface, protocol or trait, a method a subclass overrides, a Python annotation, a variable assigned in several places | check it in the code; hidden by default, turn on **Possible links** |
| **unresolved** | the target is unknown | listed in the side panel as *Calls the map could not resolve*; read the code |

The analysis is static and closed-world: it does not see calls from code outside the repository, functions replaced at run time (monkey-patching) or lookups by name with `getattr`.

### Links between languages

A mobile or desktop app often spans several languages: a Flutter UI in Dart, Swift for Apple platforms, Kotlin or Java for Android, C++ for Windows, a Rust core. They call each other through **names no compiler checks**: a platform-channel name and method name, a C symbol, a JNI function name. The map links both sides:

- **Flutter platform channels**: a Dart `invokeMethod('pause')` goes to the branch that handles `"pause"` in Swift (`case "pause":`), Kotlin (`"pause" ->`), Java and C++ (`method_name() == "pause"`); native code calling back into Dart, event channels (`receiveBroadcastStream` to `onListen`) and message channels too.
- **C ABI (FFI)**: `dart:ffi` lookups and `@Native`, and calls from Swift, C/C++ and Go, go to the `#[no_mangle]` Rust function or the C definition with that symbol.
- **JNI**: Kotlin `external fun` and Java `native` methods go to their `Java_…` functions.
- **Generated bindings**: Pigeon (a call through the generated Dart API goes to the app's Swift, Kotlin or Java implementation), flutter_rust_bridge, UniFFI, Tauri commands.
- **System hand-offs** (possible links, the system decides): Apple NetworkExtension, from the app that starts its extension to the extension's provider; Android `startService(Intent(…))` to the service's `onStartCommand`.

In the map these are ordinary links marked as bridges, with where they land on the other side: packages of different languages are joined on the overview, the side panel says *via channel audio/player "pause" → ios/Classes/AudioPlayerPlugin.swift:88*, and the overview panel lists every channel and kind of link.

A **gap** is a channel method called from one side that a platform handling the channel does not handle — for example, Dart asks for `setSpeed` and the C++ handler for Windows has no branch for it ([examples/audio_player](../examples/audio_player)). On that platform the call fails at run time. A call inside a platform check (`if (Platform.isIOS)`, `TargetPlatform.android`) counts only for the platforms it names. Gaps are shown first in the overview panel and listed by `pmap check .`.

### Side panel

The right panel describes the selection: what it is (the first line of its docstring), its signature, what it contains, what it uses and who uses it, with line numbers. Buttons:

- **Open** — go inside;
- **Show source** — the code of just this function or class (live map only);
- **Show in Finder / Explorer** — the file in your file manager (live map only).

### Search and keys

| Key | Action |
|---|---|
| `/` | search classes, functions, methods and files |
| `↑` `↓` `Enter` | choose and open a search result |
| `Esc`, `Backspace` | one level up; close a window |
| `→` `←` `Esc` | next, back and end in the tour |

### Language

**RU / EN** in the header switches the interface language; the choice is remembered. Descriptions taken from the code (docstrings) stay as written.

## 4. Projects and what goes on the map

Click the **project name** at the top left to:

- choose another folder in Finder / Explorer;
- paste the full path of a project folder;
- reopen one of the recent projects;
- show the current project folder in Finder / Explorer.

Any folder with source code works. A home folder or a whole disk is refused: choose one project.

**Languages.** Python is built in. TypeScript / JavaScript, Go, Java, Kotlin, C#, Swift, Dart, Rust and C / C++ need the grammars (`pmap langs` shows what is installed, `pmap langs install` adds the rest). Languages can be mixed in one project; the project panel lists them and flags any that are not on the map. What the map follows:

| Language | Imports and names | Calls |
|---|---|---|
| TypeScript / JavaScript | relative paths, `tsconfig` / `jsconfig` `baseUrl` and `paths`, `index` files, re-exports (`export * from`), monorepo packages by name, `require()` | functions and classes, `new X()`, JSX `<Component />`, methods through typed parameters, fields and `new` |
| Go | `go.mod` module paths, aliases, all files of a package | package functions, struct literals, methods (exact for concrete types, possible through interfaces), embedding |
| Java / Kotlin | package declarations, single, wildcard and static imports, same-package classes, Kotlin aliases and top-level functions | static and instance methods, constructors, implicit `this`, typed fields and locals |
| C# | namespaces (block and file-scoped) and their parents, `using`, `using static`, `global using`, aliases | static and instance methods, constructors, implicit `this`, typed fields, properties and locals |
| Swift | the module's files (SwiftPM target or Xcode folder), `import` of other modules | types, `init`, methods incl. extensions, protocols, implicit `self`, typed properties and locals |
| Dart / Flutter | `package:` and relative imports, `export` barrels, `as` prefixes, `show`, `part` files | constructors and widgets, methods incl. extensions and mixins, implicit `this`, closures with typed parameters |
| Rust | crates, workspaces, `mod` files, `use` with `crate::` / `self::` / `super::`, `pub use` | functions, `Type::new()`, methods from `impl` blocks and traits, `Self`, typed `let`, `?` and `unwrap()` |
| C / C++ | `#include` (next to the file or by path suffix), namespaces, `using namespace` | functions and methods, `Type::m` defined in a .cpp, constructors, `obj.m()` / `ptr->m()` on typed variables |

Ids of non-Python code use the file path: `sym:src/billing/invoice.ts:InvoiceService.issue`.

**Import roots.** Projects with a `src/` layout are detected automatically. For other layouts run `pmap scan . --root DIR` once (repeat `--root` for several roots): the saved map remembers them.

**Leaving code out.** Generated or third-party (vendored) code can drown the real structure. Put a `.pmapignore` file in the project root:

```text
# one glob per line; a trailing / leaves out a whole folder
vendor/
generated/
*_pb2.py
```

**Freshness.** The live map watches the files and refreshes itself when they change. A saved map (`.pmap/actual.json` from `pmap scan`) is used only while it matches the files on disk; otherwise the project is rescanned. A stale map is never shown silently.

## 5. Checking architecture with design.yaml

Write down the intended architecture and let the map check the real code against it (the *Reflexion model*, Murphy & Notkin, 1995).

Put `design.yaml` in the project root (`.pmap/design.yaml` and `pmap.design.yaml` also work):

```yaml
pmf_version: "0.1.0"
kind: "design"
project:
  name: "shop"
  description: "Order service with a layered architecture"

subsystems:
  - id: "ui"
    name: "User interface"
    paths: ["app/ui/**"]
  - id: "services"
    name: "Business logic"
    paths: ["app/services/**"]
  - id: "db"
    name: "Database"
    paths: ["app/db/**"]
  - id: "models"
    name: "Domain models"
    paths: ["app/models/**"]

allowed_dependencies:
  - from: "ui"
    to: "services"
  - from: "ui"
    to: "models"
  - from: "services"
    to: "db"
  - from: "services"
    to: "models"
  - from: "db"
    to: "models"
```

- `subsystems` — the parts of the system; `paths` are globs relative to the project root.
- `allowed_dependencies` — which subsystem may use which. Everything else is forbidden.

The map then gets an **Architecture** view:

![Architecture view](images/design-en.png)

- **green** — allowed and used (*convergence*);
- **red** — used but not allowed (*divergence*), with the file and line it comes from;
- **dotted** — allowed but unused (*absence*).

In a terminal or CI:

```bash
pmap check .              # report
pmap check . --json       # machine-readable report
pmap check . --strict     # exit code 1 when there are violations (for CI)
```

Only confirmed links count. Use `--include-type-only` to count type-only dependencies such as imports under `if TYPE_CHECKING:` and TypeScript interface extension.

A working example lives in [`examples/`](../examples): `pmap serve examples/toy_project --design examples/design.yaml --open` shows one deliberate violation (`ui → db`).

### Gaps between languages in CI

`pmap check .` also checks the links between languages, with or without a `design.yaml`: every channel method that some platform does not handle is reported with the file and line on both sides, and `--strict` makes the command fail on it. Without a design, only this part runs.

### An mDm scheme instead of design.yaml

A project designed in [mDm](https://method-network.com/) has `PROJECT.mdm` in its root: a functional scheme of functions and the objects they take (`из:`) and give (`в:`). Once a function is built, the coding agent writes under it where it lives:

```text
2 Подобрать слот
  из: Заявка, Расписание мастера
  в: Бронь
  код: app/booking/slots/
```

Without a `design.yaml` the map checks the code against this scheme (`pmap check .`, or explicitly `pmap check . --design PROJECT.mdm`). Functions and objects with `код:` become subsystems. Whatever the scheme wires together is allowed: a function uses its objects; functions joined by an object, and a function with its subfunctions, use each other. Anything else is a violation: a wire in the code that the scheme does not have. Functions without `код:` are listed in a warning. Details: [the specification](../spec/PMF-v0.md), section 4.1.

## 6. AI agents

Agents waste much of their context reading files just to find their way. Method Project Map gives them the map instead.

### What connecting does

**Connect to AI** in the map, the installer, or `pmap connect` set up:

| | Claude Code | Codex |
|---|---|---|
| Skill `project-map` (how to use the map) | `~/.claude/skills/project-map/` | `~/.codex/skills/project-map/` |
| Overview of the project at the start of each session | `SessionStart` hook in `~/.claude/settings.json` | `SessionStart` hook in `~/.codex/hooks.json` |
| Note after each edit: what depends on the changed code | `PostToolUse` hook in `~/.claude/settings.json` | `PostToolUse` hook in `~/.codex/hooks.json` |
| Rule to look at the map before reading files | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` |
| MCP server `pmap` | registered with `claude mcp add --scope user` | `~/.codex/config.toml` |

Every change is a marked block; each config file is backed up as `<name>.bak-pmap` before the first change. **Disconnect** (or `pmap disconnect --all`) removes exactly these additions. Codex runs new hooks only after you trust them: open `/hooks` in Codex once and trust the two `pmap` hooks.

The hook works only in code projects (it looks for `.git`, `pyproject.toml`, `package.json`, `go.mod`, `pom.xml`, `build.gradle`, `*.csproj` and similar, or for a folder with Python packages). It stays silent elsewhere, in the home folder and on any error.

### As a plugin

Instead of `pmap connect` you can install the plugin from this repository (it bundles the skill, the hook, the MCP server and the `pmap` command):

```text
# Claude Code
/plugin marketplace add lstcrsdd/method-project-map
/plugin install project-map@method-project-map

# Codex
codex plugin marketplace add lstcrsdd/method-project-map
codex plugin add project-map
```

Use either the plugin or `pmap connect --claude`, not both: each adds the session-start overview.

### What the agent gets

**After each edit**, a short note on what depends on the code the agent just changed: callers in other files and the other side of every link between languages, with file and line. For an edit inside a function body it is one line; when the edit touches a declaration's head, or deletes it, every user is listed. It says nothing when nothing outside the file depends on the change and never repeats itself within a session:

```text
Method Project Map — code elsewhere depends on what you just changed; keep it in step:
player_core_start (rust/src/ffi.rs:15)
  ← windows/runner/player_channel.cpp:18  PlayerChannel::HandleMethodCall  (C/C++, C ABI player_core_start)
  ← macos/Runner/ExtensionController.swift:8  ExtensionController.connect  (Swift, C ABI player_core_start)
  = native/player_core.h:10  declares player_core_start for C, C++ and Swift — keep it in step
```

The note comes from a cached map (`~/.pmap/cache`), refreshed in the background after every edit, so it costs well under a second.

**At the start of a session**, a compact overview (about 4,000 characters): languages, the links between them and any gaps, then packages with their purpose and dependencies, files with one-line descriptions and signatures — the most widely used code first. In a large project that has no map yet, the map is built in the background and the overview arrives with the next session. Then precise queries:

| Need | Command | MCP tool |
|---|---|---|
| Overview | `pmap context . --max-chars 8000` | `pmap_overview` |
| Start from a task | `pmap context . --task 'Cart.total'` | `pmap_overview {"task":"Cart.total"}` |
| Include short definitions | `pmap context . --task 'Cart.total' --with-source` | `pmap_overview {"task":"Cart.total","with_source":true}` |
| Find code by symptom | `pmap context . --task 'expired uploads still retry' --direct` | `pmap_overview {"task":"expired uploads still retry","direct":true}` |
| Where is a class or function (also suggests near names) | `pmap find NAME` | `pmap_find` |
| One item: location, signature, links, users | `pmap show REF` | `pmap_show` |
| The code of one function or class instead of a whole file | `pmap source REF` | `pmap_source` |
| Read several sections together | `pmap bundle src/cart.py:40-68 tests/test_cart.py:10-22` | `pmap_bundle {"refs":["src/cart.py:40-68","tests/test_cart.py:10-22"]}` |
| Dependent files and candidate tests | `pmap impact [paths...]` | `pmap_impact` |
| Cross-language and architecture checks | `pmap check .` | `pmap_check` |
| What changed since the saved scan | `pmap stale .` | `pmap_stale` |
| Save a fresh map | `pmap scan .` | `pmap_scan` |

`REF` is a node id (`sym:pkg.module:Class.method`, `mod:pkg.module`), a file path or a qualified name. The rules agents follow are in [AGENT_PROTOCOL.md](AGENT_PROTOCOL.md).

For task context, pass a short bug report, a function name or a path like `src/cart.py:42`. You can also pipe a patch with `git diff | pmap context . --task -`. The map shows candidate locations and, for one match, up to three related files. Check the qualifier when you see `[name only]`. Without a match you get a small overview. The default task budget is 2,000 characters. Use `--max-chars` to change it. See the [three-mode trial](../bench/reports/adaptive-pilot.md).

### Reading several sections in one call

For a symptom, try `--direct`. Use terms from the code or put a diagnostic in quotes. The local search uses no translation or model calls. The default limit for numbered excerpts is 2,800 characters. The heading gives the declaration range and can identify the class that owns a method. Only the numbered lines are shown.

When two classes have a method with the same name, include the class in the report. Include named arguments such as `retries=0` to bring conditions that use them into view. In a long definition, `match L42` identifies the line used to center the excerpt. The actual change may belong elsewhere. If the class inherits behavior from a local base, a second excerpt marked `[base]` can show that class. Two close matches may share the same budget.

For example, try `pmap context . --task 'parse_input() raises ValueError "quantity missing"' --direct`. In Python, JavaScript and TypeScript, `Possible error site` can follow up to three resolved calls into other files to show a matching `raise` or `throw`. Quoting the error message helps distinguish branches. If only a local exception class is named in a report, the map can also find a call that raises it. A bare symbol or explicit file and line keeps the lookup local.

Verify the result with a test or traceback. A handler can catch the exception, an unrelated branch can raise the same type, and some errors arise implicitly. A nearby helper or a mention of the exception can appear as an extra excerpt. Its label explains how it was found.

#### Reading a traceback or a type declaration

```sh
pmap context . --task - --direct < failure.log
pmap context . --task 'src/parser.pyi:18' --direct
pmap bundle src/parser.py:28-42 src/parser.pyi:14-20
```

Supply the log as the task string in MCP. Python tracebacks, short pytest frames and Node.js stacks can point directly at implicit failures. A response headed `Reported stack` shows up to two distinct matching local definitions in order from the innermost frame. A stale line, a different function name or a renamed build file can prevent a match. If no frame matches, check the checkout and try a short symptom without the stack. The map does not apply JavaScript source maps.

The same budget can include a neighboring `.pyi`, `.d.ts`, `.d.mts` or `.d.cts` file, a type from a resolved signature import, or a declaration behind a local re-export. When more than two local stack frames match, look for `Outer frame` to see which API called into the helper.

For an overload, include the argument count, named arguments or literal values. For a property, include the public owner and an assignment if looking for a setter. Use these examples in separate checkouts of HTTPX and Remeda respectively.

```sh
pmap context . --direct --task 'httpx.HTTPError.request'
pmap context . --direct --task 'R.add(5)(10)'
```

In MCP pass the same text as `task` with `direct: true`. The first example finds the getter in `httpx/_exceptions.py`. The second finds the signature in `packages/remeda/src/add.ts` that accepts one number and returns a function. Read neighboring overloads with `pmap source packages/remeda/src/add.ts --lines 25-40`.

A label like `type declaration candidate L33` points to a likely match. Local aliases and star exports can lead to the same declaration. The search follows up to four export steps. Complex nested expressions, generic inference, dynamic exports and conflicting wildcard names can produce an incomplete or wrong match. Verify the consumer with mypy or TypeScript and run the runtime tests.

If the match looks wrong, look under `Other candidates` for up to three more files. For example, for `src/upload.py:42` read nearby lines with `pmap source src/upload.py --lines 32-52`. Drop `--direct` for ordinary task navigation. Use either `--direct` or `--with-source`.

If you already know the function name, `--with-source` can include the code in the first answer. Up to three unambiguous definitions must fit in full alongside the locations. The default total limit is 4,000 characters.

Group independent searches or reads into one agent tool call. Use `bundle` with up to 16 mapped references, mixing symbols and focused file ranges. It merges adjacent or overlapping ranges in a file and shares 8,000 characters across all results by default. If a name is missing from the map, check the warning and use the other results. If the answer is truncated, narrow the ranges or increase `--max-chars`. Bundles and inline code leave session history unchanged.

### Repeated reads and test output

Choose a fresh session ID for each task. The second call below expands the first range. Lines are one-based and inclusive.

```sh
pmap source src/cart.py --lines 40-68 --session cart-42
pmap source src/cart.py --lines 30-90 --session cart-42
pmap run-tests -- python -m pytest -q
```

For MCP use `pmap_source` with `ref`, `lines` and `session`. The map stores local file digests and line intervals. Changing the file or omitting the ID restores the complete requested range. External commands such as `rg` and `git diff` do not update this history.

The CLI test wrapper preserves the exit status and defaults to a 2,000-character limit. Use `--max-chars` to change it. To inspect full diagnostics without rerunning the tests, pass `--log` and a new filename outside the repository before `--`. The log may contain sensitive data. See the [six-task comparison](../bench/reports/compact-pilot.md).

In a Git repository with a commit, `pmap run-tests --review -- python -m pytest -q` also checks whitespace and shows a short diff of staged and unstaged changes against HEAD. Check untracked files separately. The command returns the first failure among tests, whitespace check and diff. Only test output goes into the optional log. Review the patch and probe any required edge cases the tests missed.

### Does it help?

In an [earlier experiment](../bench/reports/round3-codex-2026-10-19.md) on a partly generated Python project, Codex passed the hidden tests and regression suite in all 30 runs per mode. With an overview, commands returned **45% fewer characters**. The first relevant file usually opened on the second command either way. The estimated ratio for uncached input was 1.00 (95% interval 0.80–1.14), so savings remain uncertain.

In the [six-task pilot on real fixes](../bench/reports/real-pilot.md), the first command named the upstream file with the overview and the second did without it. Uncached input savings were inconclusive. For a known identifier try a direct lookup. Use the map when you need callers, evidence across files or help checking a change. See the [text measurements](../bench/reports/context-cost.md) and [evaluation protocol](../bench/agent-evaluation.md).

## 7. Sharing a map

```bash
pmap html /path/to/project -o map.html
```

writes one self-contained page: no server, no internet, works from a file or any static hosting. It is a snapshot: project switching, source and *Show in Finder* need the live map.

Useful address options for a published page:

| Address | Effect |
|---|---|
| `map.html?lang=en` / `?lang=ru` | interface language |
| `map.html?tour=0` | do not offer the tour |
| `map.html#select=pkg:app/billing` | open with a package selected |
| `map.html#open=mod:app.billing.invoices` | open a file |
| `map.html#open=sym:app.billing.invoices:Invoice` | open a class or function |
| `map.html#view=design` | open the Architecture view |

`pmap mermaid . --level subsystem|module` and the **Mermaid** button export diagrams as Mermaid text for documentation.

## 8. Command reference

All commands: `pmap <command> --help`.

| Command | What it does | Main options |
|---|---|---|
| `pmap ui [FOLDER]` | open the map: the folder, else the last project, else ask | `--port` |
| `pmap serve [FOLDER]` | the live map for development; runs until stopped | `--open`, `--port`, `--host`, `--design` |
| `pmap html [FOLDER]` | save a self-contained page | `-o FILE`, `--design` |
| `pmap scan FOLDER` | save the map to `.pmap/actual.json` | `--root DIR` (repeatable), `--output` |
| `pmap context FOLDER` | text overview for an AI agent | `--task TEXT`, `--with-source`, `--direct`, `--max-chars N`, `--design` |
| `pmap find NAME` | find classes, functions, methods | `--repo`, `--limit` |
| `pmap show REF` | one node with links and users | `--repo` |
| `pmap source REF` | source of one node | `--repo`, `--context N`, `--lines START-END`, `--session ID` |
| `pmap bundle REF [REF...]` | several sections of source | `--repo`, `--max-chars N` |
| `pmap run-tests [options] -- COMMAND` | run tests with compact output | `--review`, `--log FILE`, `--max-chars N` |
| `pmap impact [paths...]` | Dependent files and candidate tests | `--repo`, `--since REV`, `--files`, `--symbols`, `--hybrid`, `--include-additional`, `--depth N`, `--tests-only`, `--limit N`, `--json` |
| `pmap check FOLDER` | compare with `design.yaml`; list gaps between languages | `--design`, `--json`, `--strict`, `--include-type-only` |
| `pmap twins FOLDER` | find the same logic written by hand in several languages; `--exec` runs the copies on the same inputs and compares the output | `--exec`, `--config FILE`, `--strict`, `--json`, `--md`, `--min-score` |
| `pmap stale FOLDER` | changed since the last scan | `--json` |
| `pmap mermaid FOLDER` | Mermaid diagram | `--level subsystem\|module`, `--design` |
| `pmap mcp` | MCP server over stdio | `--repo` |
| `pmap connect` / `disconnect` | AI agents | `--claude`, `--codex`, `--gemini`, `--all` |
| `pmap connection` | which agents are connected | |
| `pmap shortcut` | create the app shortcut | `--remove` |
| `pmap langs` | which language grammars are installed | `install` |
| `pmap hook session-start` / `post-edit` | used by the Claude Code and Codex hooks | |

**Trace a function or method.** Use `pmap impact --symbols Class.method` or pass one or more exact IDs from `pmap find`. An ambiguous short name produces a list of IDs to choose from. The MCP equivalent is `pmap_impact` with `{"symbols": true, "paths": ["Class.method"]}`. Explicit references work without Git.

With no names, `pmap impact --symbols` uses the line ranges before and after each Git edit. Add `--since main` for another local baseline. An edit within a method selects that method. Two declarations sharing a line can both appear. A removed declaration’s old callers appear with the comparison commit, including when its file still exists. Changes outside declarations trigger a warning. JSON exposes `symbols`, `outside_symbols` and historical `baseline.symbols` when available.

The default depth of two counts resolved links between individual nodes, including same-file calls. This helps answer a narrow question about a specific function. Dynamic dispatch, module imports and indirect references may require a broader review with `pmap impact`. The two modes can suggest different tests.

**Review a change.** Run `pmap impact` against HEAD, or `pmap impact --since main` against another local revision. The comparison includes staged, unstaged and non-ignored untracked paths. Explicit file paths use only the current map. By default the report follows two dependency steps. `--depth 1` restricts it to direct users.

For removed and moved sources, the tool reads regular source files and manifests from Git into a temporary directory, applies that revision's ignore rules and runs the scanner. No checkout or prior scan is needed. A move has an old path and a new path. Old links are evidence about the comparison commit, even if a caller has since been updated. JSON keeps them under `baseline` with the full commit ID. If the snapshot exceeds 256 MiB or cannot be read, the current report still works and `history_error` explains the gap.

Git comparisons use hybrid ranking by default, including `--since`. The output of `pmap impact --tests-only` is the priority list. Add `--limit 3` for the first three paths or `--include-additional` to include the reserve. Warnings go to stderr. The CLI never runs tests.

For the pre-0.14 behavior, use `pmap impact --files` or MCP `{"hybrid": false}`. Use `review(..., hybrid=False)` in Python. File mode orders changed tests first, then the closest users, with calls and inheritance before imports at the same distance. Explicit file paths still select this mode.

**Choose tests to run first.** Run `pmap impact --hybrid --tests-only` for Git changes or `pmap impact --hybrid Class.method --tests-only` for a named declaration. Use `--since` or `--depth` as above. MCP accepts `{"hybrid": true, "tests_only": true}` with optional names or IDs in `paths`. The `--files`, `--symbols` and `--hybrid` flags are mutually exclusive.

The priority list starts with edited tests (`edited`) and tests connected to changed declarations (`symbol`). For each declaration without a test path, it adds all tests tied at the closest file distance (`nearest_file`). In mixed edits, direct test users of files with module-level changes also qualify. With no selected declarations, missing grammars or relevant scan errors the tool retains the wider candidates (`file_fallback`). A missing Git snapshot triggers the same precaution for available results.

For JavaScript and TypeScript, a partial parse in a separate config or test file still triggers a warning. Hybrid mode keeps its shortlist when partial parses are outside the changed files and the known runtime dependencies of those files and candidate tests. A partially parsed test stays in the priority list. If another fully parsed candidate depends on that test, the wide fallback applies. An untyped call with the changed method’s name in the same file keeps file-level coverage. It never proves a call to that method. At depth two or higher a linked test can also match the exact file name of a direct consumer. For example, `rank-test.js` can exercise a comparator that `rank.js` passes as a value.

When a JS or TS edit includes module-level lines, `reexport_hint` can add tests through an explicit `export *` of that file. At depth two or higher, hybrid allows one extra step for that re-export. Depth one stays direct. File and symbol traversals keep their normal depth. [See the paired JS and TS runs](../bench/reports/impact-js.md).

For example, suppose a test imports `read as load` through two index files that also re-export the changed `write` module. If `load()` resolves to an independent `read` definition, the test can move to the reserve. Every relevant route must have this evidence for every imported name. Namespace imports, incomplete paths and calls back into changed code keep the wider selection. A stronger reason in either Git revision takes precedence. [See the TypeScript replay](../bench/reports/impact-ts.md).

A JS or TS `usage_hint` can also flag a test calling a named import from a module that constructs the changed method's class and uses `.bind()` on a method with that name. Verify the receiver before relying on the hint. TypeScript interface extension stays on the map as a type-only link. Run the TypeScript checker separately for type changes.

**Shared state and deferred calls.** At depth two or higher in JS/TS, `state_hint` looks for tests that observe a module variable written by the changed code or by a directly called function. A changed reader can also suggest tests that call the same getter and write the same binding. Edited tests can trigger these hints when they call setters. `callback_hint` covers calls inside object literal methods and handlers registered and invoked through the same exported Symbol. A test called `index.test.ts` takes its name from its directory.

Read `effect_evidence` in the hybrid JSON report for the matching binding, call sites or callback registration. A `commit` field identifies evidence from the previous revision. These are possible effects. Receivers, cleanup and execution order may differ at runtime. Run suspected suites together, in reverse order and in isolation. [See the Valibot experiment](../bench/reports/impact-state.md). Rescan older saved maps to populate the new metadata.

Use `pmap impact --hybrid --json` for the priority list in `test_candidates`, the remaining paths in `additional_tests` and the reason per path in `test_reasons`. The two lists together preserve the candidates found by either traversal. `symbol_evidence` records declarations and links, including a separate section under `baseline` for former callers. The shortlist can miss dynamic calls and dependencies beyond the chosen depth. Run the full suite before merging.

For a wider run, use `pmap impact --hybrid --tests-only --include-additional`. It prints priority paths followed by the reserve, once per file. A `--limit` on this output applies to the combined list. In regular text or MCP (`include_additional: true`), each tier has its own display limit. JSON always contains both tiers.

A `chain_hint` follows specific callers and inheritance links. Only file crossings count toward the depth here. Local helpers can lead to another test even when the changed function has a direct test. A Python class call may run `__init__`, so the ranking can follow the initializer back to class users. This hint never changes the graph or the stricter `--symbols` results.

For uncovered declarations and files with only module-level edits, `call_path` also follows calls and inheritance between files. Different functions in one file can form part of this broader path. For a mixed edit where every changed declaration in that file has a test link, direct file users stay in priority and unrelated indirect users can stay in reserve.

Alongside Python test modules, likely support files such as `conftest.py` and example apps usually go to the reserve. The tool looks for filenames beginning with `test` or ending in `_test.py`, names starting with `test` or `Test`, and the hooks `load_tests` and `runTest`. Edited tests still come first. Check the reserve if your project uses custom test discovery.

A Python `usage_hint` looks for tests that may exercise a method indirectly, for example through a property or decorator. The method must call the changed declaration. The test must call the owning class or a matching factory that accepts that class as a type parameter. A matching test class name or two shared words in the method and test names provide additional evidence. This can promote an existing candidate only. Verify the runtime path before relying on it.

A matching test name (`name_hint`) can promote an already linked test. For instance, `response-size.ts` matches two consecutive words in `limitResponseSize`, and `test_commands.py` matches a method’s owner `Command`. This is a ranking hint only. [See the paired test runs and limitations](../bench/reports/impact-dispatch.md).

When no test is in range, the file and hybrid modes check one more step for a hint. For example, a test may import a package root that forwards to a library that imports the changed file. A report with `next_test_depth: 3` means you can repeat with `--depth 3`. Raising the depth may greatly expand the list. [External evaluation and limits](../bench/reports/impact-external.md).

## 9. Troubleshooting

| What you see | Why and what to do |
|---|---|
| *stopped — open Method Project Map again* | the map stopped after its tab was closed or idle; start it again |
| *No source files in …* | choose the project folder itself, not the folder above or next to it |
| A language is marked *not on the map* | its grammar is missing: run `pmap langs install`, then reopen the map |
| *That is too wide …* | a home folder, a disk or a folder with more than 20,000 source files; choose one project |
| macOS asks for access to files | allow it once; the shortcut must read the project folder |
| A file is missing from the map | see *Files the map could not read* in the project panel (syntax error), or check `.pmapignore` |
| An expected link is missing | turn on **Possible links**; calls through variables, `getattr` or code outside the repository cannot be proven |
| Another program uses port 8765 | nothing to do: the map takes the next free port |
| The agent does not get an overview | `pmap connection` shows what is connected; the hook acts only in code projects |

## 10. Uninstall

```bash
~/.pmap/bin/pmap disconnect --all     # remove the agent connections
~/.pmap/bin/pmap shortcut --remove    # remove the app shortcut
rm -rf ~/.pmap                        # remove the tool (Windows: delete %USERPROFILE%\.pmap)
```
