# Method Project Map Agent Protocol (PMAP-1)

How a coding agent (Claude Code, Codex, or any MCP-capable agent) gets and uses a project map. The same rules hold for every transport (hook, CLI, MCP), so an agent behaves the same whichever is available.

## 1. Delivery: the map comes to the agent

Benchmarks and real sessions showed that agents almost never call map tools on their own. With the overview placed in the prompt, they read about half as much code (0.55x, 95% CI 0.49–0.59), fix quality stays the same, and total tokens do not change measurably. So the map is **pushed**, not merely offered, at the two moments where it adds something an agent does not see by itself:

1. **After an edit** (`PostToolUse`): what depends on the code just changed — callers in other files and the other side of every link between languages (section 5).
2. **At session start** (`SessionStart`): a short overview — languages, links between languages and gaps, then packages and files.

| Agent | Mechanism | Installed by |
|---|---|---|
| Claude Code | `SessionStart` → `pmap hook session-start`; `PostToolUse` on `Edit\|Write\|MultiEdit` → `pmap hook post-edit`; both answer with `hookSpecificOutput.additionalContext` | `pmap connect --claude` or the plugin |
| Codex | the same two hooks in `~/.codex/hooks.json` (`apply_patch` edits); Codex runs them once they are trusted in `/hooks` | `pmap connect --codex` |
| Gemini CLI | rule in `~/.gemini/GEMINI.md` (read by every session) + MCP server in `~/.gemini/settings.json` | `pmap connect --gemini` |
| Any agent | `pmap context <repo> --max-chars 8000` or MCP `pmap_overview` | — |

The hook acts only in code projects, which it recognises in two ways:
- a project marker (`.git`, `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements.txt`, `package.json`, `tsconfig.json`, `go.mod`, `pom.xml`, `build.gradle(.kts)`, `settings.gradle(.kts)`, `Cargo.toml`, `pubspec.yaml`, `Package.swift`, `CMakeLists.txt`, `*.sln`, `*.csproj`, `*.vcxproj`, `*.xcodeproj`, `design.yaml`, `.pmap`);
- or a folder that directly contains a Python package.

Languages besides Python (TypeScript / JavaScript, Go, Java, Kotlin, C#, Swift, Dart, Rust, C / C++) are on the map when their tree-sitter grammars are installed (`pmap langs install`); the overview names any language that is not.

It stays silent in the home folder, outside projects, and on any error. Output is kept under Claude Code's 10,000-character limit.

Both hooks share a cached map in `~/.pmap/cache` (one file per project, outside the repository), reused while the files are unchanged and refreshed in the background after every edit. A large project without a map is scanned in the background rather than holding up the session.

## 2. Overview format

The overview is plain text built by progressive disclosure (spec section 6B), about 4,000 characters. It unfolds in this order:
0. Languages, then the links between languages (one line per channel or kind of link) with gaps first (`[GAP] channel …: "status" is called from Dart (…) but Kotlin (android) does not handle it (…)`).
1. Packages, with their description and `uses:`.
2. Files, one line each: description, main names, length.
3. Signatures.
4. Methods.

Within each level, the most widely used code comes first. A final line says what was cut and how to get it.

### Task context

When a task is available before orientation, try `pmap context . --task 'Cart.total'` or `pmap_overview {"task":"Cart.total"}`. For a local patch use `git diff | pmap context . --task -`. Pass untrusted text on stdin or as an MCP argument. Keep secrets out of command lines. The formatter uses the local map and no model. A client can still send the returned text to its agent.

The task budget defaults to 2,000 characters. Omit the task for the original overview (4,000 in the CLI, 8,000 in MCP). Reuse any overview already supplied. The session hook has no task and keeps its usual behaviour.

- Use an exact node ID, a repository-relative path with optional line number, or a code name such as `Cart.total`, `parse_input` or `readFile`. Mark a plain word in a sentence with backticks or parentheses. A unified diff supplies paths from its file headers only.
- Up to six matches give paths, line ranges, IDs and reasons. A `[name only]` match ignores an unmatched qualifier, so check the binding. Multiple matches are alternatives. A unique candidate can have up to three incoming references from distinct files, tests first. These follow resolved calls, imports or inheritance. A reference in a test file does not establish execution or coverage.
- Without a match the result is the budgeted overview. For missing languages or a partial scan, check `pmap langs` and the full overview. Expand a candidate with `show` or `source`, and use `impact` for broader test selection. A small budget can omit lines or truncate the first line.

## 3. On-demand queries

| Need | CLI | MCP tool |
|---|---|---|
| Overview | `pmap context . --max-chars N` | `pmap_overview {max_chars}` |
| Task context | `pmap context . --task 'src/cart.py:42'` | `pmap_overview {task, max_chars}` |
| Locate a symbol (exact, `Class.method`, or a guess) | `pmap find <name>` | `pmap_find {name}` |
| One node: location, signature, members, uses / used by | `pmap show <node-id \| path>` | `pmap_show {ref}` |
| Read one symbol instead of a whole file | `pmap source <node-id>` | `pmap_source {ref, context_lines}` |
| Expand an earlier read | `pmap source src/cart.py --lines 30-80 --session cart-42` | `pmap_source {ref, lines, session}` |
| Compact test output | `pmap run-tests -- python -m pytest -q` | CLI only |
| Dependent files and candidate tests | `pmap impact [paths...] [--depth N]` | `pmap_impact {paths?, depth?}` |
| Trace callers of changed declarations | `pmap impact --symbols [name or ID ...]` | `pmap_impact {symbols: true, paths?}` |
| Combine file and declaration evidence | `pmap impact --hybrid --tests-only` | `pmap_impact {hybrid: true, tests_only: true}` |
| Prioritize test files | `pmap impact --tests-only --limit 3` | `pmap_impact {tests_only: true, limit: 3}` |
| Review working tree against a commit | `pmap impact --since REV` | `pmap_impact {since}` |
| Cross-language checks and optional architecture rules | `pmap check .` | `pmap_check {design?}` |
| What changed since the saved scan | `pmap stale .` | `pmap_stale` |
| Save a fresh map | `pmap scan .` | `pmap_scan` |

### Reading and checking a change

Use the location of a symbol or a one-based inclusive file range. `--lines 30-80` overrides the symbol bounds in the same file. `--context N` extends the range before the 400-line cap. A session remembers only lines emitted within that cap. Pick a fresh identifier for each task. The CLI and MCP can share one when they use the same local `PMAP_HOME`. After a file changes the next read shows the full requested range. To recover output after context loss or terminal truncation, omit the session parameter. External reads such as `rg` and `git diff` do not update this history.

History is opt-in. Files under `~/.pmap/sessions/reads-*.json` contain hashed file identities, content digests and line intervals. The session name is hashed in the filename. Reads ignore state after 48 hours of inactivity. The existing hook cleanup can remove old files. At most 128 files and 128 intervals per file are remembered per session. A missing, corrupt or unwritable cache can repeat text. Concurrent reads can also repeat text. No raw source is saved by this feature.

The CLI wrapper runs only the test command you supply. It forwards arguments directly, combines stdout and stderr, and reports the child exit code (128 plus the signal on POSIX). It recognizes pytest summaries and the Node spec reporter. It prioritizes summaries and failure names over progress output. Other tools receive a bounded excerpt. The default cap is 2,000 characters, configurable with `--max-chars`. Very long runs use the first and last 128 KiB. Truncation can hide diagnostics and failure names. A zero exit alone cannot establish that the expected tests ran.

For a complete copy, use `pmap run-tests --log /path/to/new.log -- COMMAND ...`. The log contains both raw streams and may contain private data. The file must be new. A log creation error prevents launching the command. Without `--log`, the wrapper keeps no persistent copy. Run the command directly for streaming output. MCP exposes source reads only here and cannot launch test processes.

### Following dependencies

In symbol mode each hop is one resolved edge, even within a file. Without explicit names, Git changes select the innermost declarations covering the edited lines. Git comparisons default to hybrid ranking. Explicit file paths use file mode. To restore the earlier Git behavior, use `--files` or MCP `hybrid: false`.

Hybrid mode accepts the same names or IDs as symbol mode. Use only one of `hybrid` and `symbols`. A hybrid list is a suggested starting point. The CLI's `--hybrid --json` keeps `test_candidates` and `additional_tests` separate and explains both in `test_reasons`. Avoid treating absence from either list as evidence that a test can be skipped.

Add `--include-additional` or MCP `include_additional: true` to show the second tier. A `name_hint` only changes the priority of a test with an existing dependency path. It cannot establish a call. A `chain_hint` follows callers with a depth budget in file crossings. Python construction is a hint, so verify that the class actually runs its initializer. A Python `usage_hint` combines class or typed factory use with test names and a method calling the changed declaration. Verify the indirect call at runtime. Check the reserve for custom Python discovery and test helpers. If `next_test_depth` is present, repeat with that depth for tests just outside the original range.

For deleted or moved sources the Git report includes former dependencies. The paths and line numbers in that section refer to the displayed commit. Check the current source before making a change. A coverage warning means the result may be incomplete.

The MCP tools take an optional `repo`. It defaults to `$PMAP_REPO`, then `$CLAUDE_PROJECT_DIR`, then the server's working directory. Pass it explicitly when the server's working directory is not the project, as with Codex plugins.

Node ids look like this:
- `mod:<package.module>` for a Python module, `mod:<file path>` for a file in another language;
- `sym:<package.module>:<Name>` / `sym:<file path>:<Name>` for a class or function;
- `sym:<package.module>:<Class>.<method>` / `sym:<file path>:<Class>.<method>` for a method.

A file path or a qualified name also works.

## 4. Trust rules (normative)

1. `resolved`: the link is proven statically. Agents may rely on it.
2. `inferred`: candidates exist (annotated parameter, overridable method, several bindings), listed in `candidates`. Agents must verify them in code.
3. `unresolved`: the target is unknown. The map says nothing about it; agents read the code.
4. A stale map is never served silently. Every transport rescans when files have changed.
5. The map is not a substitute for reading the code that is about to change. It decides *what* to read.

## 5. After changes

**The note after an edit.** After Claude Code's Edit / Write or Codex's apply_patch, `pmap hook post-edit` finds the declarations the edit touched (by line; a deleted or renamed declaration by the name its old text declared) and lists what depends on them outside the file:
- `→ path:line  Name  (Language, channel audio/player "pause")` — the other side of a link this code makes;
- `← path:line  Name  (Language, C ABI player_core_start)` — code in another language that reaches this declaration; for a channel handler only the callers of the branches the edit touched;
- `! "status" is not handled in Kotlin (android)` — a gap this code is part of;
- `used in N other files` — callers in other files: all of them when the edit touched the declaration's head or removed it, one summary line for an edit inside the body.

It is silent when nothing outside the file depends on the change, and each declaration is noted at most once per session (twice if a body edit is followed by a head edit). Agents should update or check what the note names before finishing the task.

**Links between languages.** A link through a channel, a C symbol, JNI or a generated binding is checked by no compiler. When one side changes (a method renamed, an argument added, a symbol's signature changed), change the other side in the same task. `pmap check .` lists every channel method a platform does not handle, with or without a design.

If `design.yaml` exists, run `pmap check .`. A new *divergence* means a dependency the design does not allow. Fix it unless the task is to change the architecture.

A project designed in mDm has `PROJECT.mdm`; without `design.yaml` it is the design (spec section 4.1). After building a function, record where it lives: a `код: <paths>` line under the function (` · код: <paths>` on an object), or the mDm MCP tool `set_code`. Then `pmap check .`. A divergence there means the code wires together what the scheme keeps apart: fix the code; if the scheme is what is wrong, record a question for its author (a `G… ?` line or the mDm tool `add_gap`) instead of editing the scheme.

## 6. Installation footprint

`pmap connect` writes only these:
- `~/.pmap/` — a copy of `pmap` and the `pmap` / `pmap.cmd` launchers; at run time also `cache/` (one map per project) and `sessions/` (which notes a session has had, kept two days);
- `~/.claude/skills/project-map/` and `~/.codex/skills/project-map/` — the skill;
- `~/.claude/settings.json` — one `SessionStart` and one `PostToolUse` entry;
- `~/.codex/hooks.json` — the same two entries for Codex;
- `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` — a `<!-- pmap:start -->…<!-- pmap:end -->` block;
- `~/.codex/config.toml` — a `# >>> pmap … # <<< pmap` block;
- `~/.gemini/settings.json` — an `mcpServers.pmap` entry, and `~/.gemini/GEMINI.md` — a marked rule block;
- the user-scope MCP registration, made through `claude mcp add` when the CLI exists.

Before the first change, each config file is backed up as `<name>.bak-pmap`. `pmap disconnect --all` removes exactly these additions.
