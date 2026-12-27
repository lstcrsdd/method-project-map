"""Match pasted stack frames to local declarations without opening a supplied path."""

from __future__ import annotations

from collections import defaultdict
from pathlib import PurePosixPath
import re
from urllib.parse import unquote

from pmap.twins_harvest import is_test_path


_PYTHON = re.compile(r'''File ["'](.+?)["'], line (\d{1,9})(?:, in (.+))?$''')
_PYTEST = re.compile(r"(.+?\.py):(\d{1,9}): in (\S+)$")
_NODE = re.compile(r"at (?:async )?(?:.*? \()?(.+?\.[cm]?[jt]sx?):(\d{1,9}):\d{1,9}\)?$")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _frames(task):
    """Keep the last Python traceback innermost first. V8 lists the origin first."""
    lines = _ANSI.sub("", task).splitlines()
    python, js = [], []
    for i, raw in enumerate(lines):
        text = raw.strip()
        match = _PYTHON.fullmatch(text) or _PYTEST.fullmatch(text)
        if match:
            path, number, name = match.groups()
            following = lines[i + 1] if i + 1 < len(lines) else ""
            code = ""
            if following.startswith("    ") and not following.lstrip().startswith(("File ", "^", "~")):
                code = following.strip()
            python.append((path, int(number), name, code))
        else:
            match = _NODE.fullmatch(text)
            if match:
                path, number = match.groups()
                if path.startswith("file://"):
                    path = unquote(path[7:])
                js.append((path, int(number), None, ""))
    return list(reversed(python)) + js


def _local_path(raw, root, by_path):
    """Accept an exact project path or an unambiguous multi-component suffix."""
    path = raw.replace("\\", "/")
    if ".." in path.split("/") or "\x00" in path or "://" in path:
        return
    path = path.removeprefix("./").removeprefix(root.as_posix() + "/")
    if path in by_path:
        return path
    parts = PurePosixPath(path).parts
    if len(parts) < 2:
        return
    # Install locations can differ from a source checkout (e.g. src/package).
    for n in range(min(8, len(parts)), 1, -1):
        suffix = "/".join(parts[-n:])
        candidates = [p for p in by_path if p == suffix or p.endswith("/" + suffix)]
        if candidates:
            return candidates[0] if len(candidates) == 1 else None


def match_frames(task, nodes, sources):
    """None means no stack. An empty list means no frame could be verified."""
    frames = _frames(task)
    if not frames:
        return None
    by_path = defaultdict(list)
    for node in nodes.values():
        by_path[node.location.path].append(node)
    selected = []
    seen = set()
    for raw, line, name, code in frames[:64]:
        path = _local_path(raw, sources.root, by_path)
        if not path or is_test_path(path) or not line:
            continue
        owners = [n for n in by_path[path] if n.location.line_start <= line <= n.location.line_end]
        if not owners:
            continue
        owner = min(owners, key=lambda n: (n.kind == "module", n.location.line_end - n.location.line_start, n.id))
        if name and not name.startswith("<") and name.rsplit(".", 1)[-1] != owner.name:
            continue
        lines = sources.read(path)
        if not lines or line > len(lines) or code and code != lines[line - 1].strip():
            continue
        if owner.id in seen:
            continue
        seen.add(owner.id)
        if len(selected) == 3:
            selected.pop()  # Keep a compact locator for the outermost verified call.
        selected.append((owner, line))
    return selected
