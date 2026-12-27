"""MCP server (stdio, newline-delimited JSON-RPC 2.0) exposing the project map to coding agents.

Run with `pmap mcp`. Works with any MCP client (Claude Code, Codex, ...). Standard library only.
The repository defaults to $PMAP_REPO, then $CLAUDE_PROJECT_DIR, then the working directory.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from pmap import __version__
from pmap.loader import MapCache, read_snapshot, write_snapshot
from pmap.mermaid import format_agent_context
from pmap.query import describe_node, find_nodes, format_find, resolve_ref, resolve_source_ref, source_of, suggest_nodes
from pmap.reflexion import check_reflexion, format_check
from pmap.stale import check_stale_nodes, find_unscanned_files, format_stale_text

PROTOCOL_VERSION = "2025-06-18"
SERVER_INSTRUCTIONS = (
    "Method Project Map: a static (no LLM) index of this repository's packages, modules, classes and functions and "
    "the call/import edges between them. Start a task with pmap_overview, then pmap_find / pmap_show to locate "
    "code and pmap_source to read one symbol instead of whole files. Edge confidence: resolved = proven; "
    "inferred = candidates, verify; unresolved = unknown. Maps are rescanned automatically when files change."
)

_REPO = {"type": "string", "description": "Repository root (default: the project directory)"}
TOOLS = [
    {
        "name": "pmap_overview",
        "description": "Compact repository overview. Pass a task to focus on relevant symbols and files. "
                       "Call this first.",
        "inputSchema": {"type": "object", "properties": {
            "repo": _REPO,
            "task": {"type": "string", "pattern": r"\S", "description": "Task description, symbol or file path"},
            "with_source": {"type": "boolean", "description": "Include short matched definitions with task (4000 characters by default)"},
            "direct": {"type": "boolean", "description": "Find source and related types from a symptom, stack trace or name. Exclusive with with_source."},
            "max_chars": {"type": "integer", "description": "Character budget (8000 overview, 2000 task, 4000 with source, 2800 direct)"},
        }},
    },
    {
        "name": "pmap_find",
        "description": "Find classes, functions and methods by name (exact, Class.method, substring); suggests "
                       "close names when nothing matches.",
        "inputSchema": {"type": "object", "required": ["name"], "properties": {
            "name": {"type": "string"}, "repo": _REPO, "limit": {"type": "integer"},
        }},
    },
    {
        "name": "pmap_show",
        "description": "One node (id like sym:pkg.mod:Class.method, a file path, or a qualified name): location, "
                       "signature, members, what it depends on and who uses it.",
        "inputSchema": {"type": "object", "required": ["ref"], "properties": {"ref": {"type": "string"}, "repo": _REPO}},
    },
    {
        "name": "pmap_source",
        "description": "Source lines of one node, numbered. Cheaper than reading the whole file.",
        "inputSchema": {"type": "object", "required": ["ref"], "properties": {
            "ref": {"type": "string"}, "repo": _REPO,
            "context_lines": {"type": "integer", "minimum": 0, "description": "Extra lines before/after (default 0)"},
            "lines": {"type": "string", "description": "Absolute inclusive START-END range within the file"},
            "session": {"type": "string", "description": "Unique task ID. Skip previously returned unchanged lines."},
        }},
    },
    {
        "name": "pmap_bundle",
        "description": "Read several local definitions and file ranges in one call. Overlapping ranges merge.",
        "inputSchema": {"type": "object", "required": ["refs"], "properties": {
            "refs": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 16,
                     "description": "Node IDs, qualified names, files or path:START-END"},
            "repo": _REPO, "max_chars": {"type": "integer", "minimum": 1, "default": 8000},
        }},
    },
    {
        "name": "pmap_impact",
        "description": "Review dependent files and test candidates via resolved links. Supply repository-relative "
                       "paths for file mode or compare Git changes with hybrid ranking (default HEAD). Removed files use "
                       "the old revision's links and line numbers.",
        "inputSchema": {"type": "object", "properties": {
            "repo": _REPO, "paths": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "limit": {"type": "integer", "minimum": 1, "default": 30},
            "hybrid": {"type": "boolean", "description": "Default for Git changes. Set false for file mode. "
                       "Set true with paths to rank tests for symbol names or IDs. Incompatible with symbols=true."},
            "include_additional": {"type": "boolean", "description": "With hybrid, show remaining tests too"},
            "symbols": {"type": "boolean", "description": "Trace individual symbols. Pass names or IDs in paths, "
                        "or omit paths to identify changed declarations from Git."},
            "tests_only": {"type": "boolean", "description": "Show just candidate tests and coverage warnings"},
            "since": {"type": "string"}, "depth": {"type": "integer", "minimum": 1, "default": 2},
        }},
    },
    {
        "name": "pmap_check",
        "description": "Check cross-language gaps and mismatches, plus architecture rules when a design.yaml "
                       "or PROJECT.mdm is present.",
        "inputSchema": {"type": "object", "properties": {
            "repo": _REPO,
            "design": {"type": "string", "description": "Path to design.yaml or PROJECT.mdm (auto-detected)"},
            "include_type_only": {"type": "boolean"},
        }},
    },
    {
        "name": "pmap_stale",
        "description": "Which mapped files changed since the last `pmap scan`, and which source files are new.",
        "inputSchema": {"type": "object", "properties": {"repo": _REPO}},
    },
    {
        "name": "pmap_scan",
        "description": "Rescan the repository and write .pmap/actual.json.",
        "inputSchema": {"type": "object", "properties": {"repo": _REPO}},
    },
]


class PmapServer:
    def __init__(self, default_repo: Optional[str] = None) -> None:
        self.default_repo = default_repo or os.environ.get("PMAP_REPO") or os.environ.get("CLAUDE_PROJECT_DIR") \
            or os.getcwd()
        self.cache = MapCache()
        self.tools: Dict[str, Callable[[Dict[str, Any]], str]] = {
            "pmap_overview": self.overview,
            "pmap_find": self.find,
            "pmap_show": self.show,
            "pmap_source": self.source,
            "pmap_bundle": self.bundle,
            "pmap_impact": self.impact,
            "pmap_check": self.check,
            "pmap_stale": self.stale,
            "pmap_scan": self.scan,
        }

    def repo(self, args: Dict[str, Any]) -> Path:
        root = Path(args.get("repo") or self.default_repo).expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"repository {root} does not exist")
        return root

    # ------------------------------------------------------------------ tools

    def overview(self, args: Dict[str, Any]) -> str:
        root = self.repo(args)
        include = args.get("with_source", False)
        direct = args.get("direct", False)
        if type(direct) is not bool or (direct and (include or "task" not in args)):
            raise ValueError("direct must be a boolean and requires a task without with_source")
        if type(include) is not bool or (include and "task" not in args):
            raise ValueError("with_source must be a boolean and requires a task when enabled")
        if "task" in args:
            task = args["task"]
            budget = args.get("max_chars", 2800 if direct else 4000 if include else 2000)
            if not isinstance(task, str) or not task.strip():
                raise ValueError("task must be a non-empty string")
            if type(budget) is not int or budget < 1:
                raise ValueError("max_chars must be a positive integer with task")
            from pmap.adaptive import format_task_context

            actual, design = self.cache.get_with_design(root)
            if direct:
                from pmap.direct import format_direct_context

                return format_direct_context(actual, task, root, budget, design)
            return format_task_context(actual, task, max_chars=budget, design=design,
                                       source_root=root if include else None)
        actual, design = self.cache.get_with_design(root)
        return format_agent_context(actual, design=design, max_chars=int(args.get("max_chars") or 8000))

    def find(self, args: Dict[str, Any]) -> str:
        actual = self.cache.get(self.repo(args))
        name = str(args["name"])
        found = find_nodes(actual, name, limit=int(args.get("limit") or 20))
        return format_find(found, name, [] if found else suggest_nodes(actual, name))

    def _node(self, args: Dict[str, Any], *, source=False):
        actual = self.cache.get(self.repo(args))
        ref = str(args["ref"])
        node = resolve_source_ref(actual, ref, self.repo(args)) if source else resolve_ref(actual, ref)
        if node is None:
            raise ValueError(f"unknown node {args['ref']!r}; use pmap_find to look up node ids")
        return actual, node

    def show(self, args: Dict[str, Any]) -> str:
        actual, node = self._node(args)
        return describe_node(actual, node)

    def source(self, args: Dict[str, Any]) -> str:
        _actual, node = self._node(args, source=True)
        return source_of(node, self.repo(args), context_lines=args.get("context_lines", 0),
                         lines=args.get("lines"), session=args.get("session"))

    def bundle(self, args: Dict[str, Any]) -> str:
        from pmap.bundle import bundle_sources

        root = self.repo(args)
        return bundle_sources(self.cache.get(root), root, args["refs"], args.get("max_chars", 8000))

    def impact(self, args: Dict[str, Any]) -> str:
        from pmap.impact import format_impact, review

        if "hybrid" in args and type(args["hybrid"]) is not bool:
            raise ValueError("hybrid must be a boolean")
        root = self.repo(args)
        report = review(self.cache.get(root), root, args.get("paths"), args.get("since"), args.get("depth", 2),
                        args.get("symbols", False), args.get("hybrid"))
        return format_impact(report, limit=args.get("limit", 30), tests_only=bool(args.get("tests_only")),
                             include_additional=args.get("include_additional", False))

    def check(self, args: Dict[str, Any]) -> str:
        root = self.repo(args)
        actual, design = self.cache.get_with_design(root, args.get("design"))
        report = check_reflexion(design, actual, include_type_only=bool(args.get("include_type_only"))) \
            if design is not None else None
        return format_check(actual, report)

    def stale(self, args: Dict[str, Any]) -> str:
        root = self.repo(args)
        actual_file = root / ".pmap" / "actual.json"
        if not actual_file.exists():
            return "No .pmap/actual.json yet; every tool scans in memory. Run pmap_scan to save a map.\n"
        saved = read_snapshot(actual_file)
        return format_stale_text(check_stale_nodes(root, saved), find_unscanned_files(root, saved))

    def scan(self, args: Dict[str, Any]) -> str:
        from pmap.scanner import ProjectScanner

        root = self.repo(args)
        actual = ProjectScanner().scan_repository(root)
        out = root / ".pmap" / "actual.json"
        write_snapshot(out, actual.to_dict())
        internal = sum(1 for n in actual.nodes if not n.external)
        return (f"Scanned {root.name}: {internal} nodes, {len(actual.edges)} edges, "
                f"{len(actual.errors)} unparsable files -> {out}\n")

    # ------------------------------------------------------------------ protocol

    def handle(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = message.get("method")
        msg_id = message.get("id")
        if msg_id is None:  # notification (e.g. notifications/initialized): no reply
            return None
        try:
            if method == "initialize":
                requested = (message.get("params") or {}).get("protocolVersion") or PROTOCOL_VERSION
                result: Any = {
                    "protocolVersion": requested,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "pmap", "version": __version__},
                    "instructions": SERVER_INSTRUCTIONS,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = message.get("params") or {}
                name = params.get("name")
                if name not in self.tools:
                    return _error(msg_id, -32602, f"unknown tool {name!r}")
                try:
                    text = self.tools[name](params.get("arguments") or {})
                    result = {"content": [{"type": "text", "text": text}], "isError": False}
                except Exception as exc:  # tool errors are results, not protocol errors
                    result = {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}
            else:
                return _error(msg_id, -32601, f"method {method!r} not found")
        except Exception as exc:  # pragma: no cover - defensive
            traceback.print_exc(file=sys.stderr)
            return _error(msg_id, -32603, str(exc))
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def serve_stdio(default_repo: Optional[str] = None, stdin=None, stdout=None) -> int:
    server = PmapServer(default_repo)
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            reply: Optional[Dict[str, Any]] = _error(None, -32700, "parse error")
        else:
            reply = server.handle(message)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0
