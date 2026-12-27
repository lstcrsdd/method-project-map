"""Optional local history of emitted line ranges. No source or filenames on disk."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import time

from pmap.connect import pmap_home


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()


def previously_shown(session: str, path: Path, text: str, start: int, end: int) -> set[int]:
    """Remember this view. A changed file or unavailable cache gives a full read."""
    if not isinstance(session, str) or not session.strip():
        raise ValueError("session must be a non-empty task identifier")
    if end < start:
        return set()
    directory = pmap_home() / "sessions"
    state = directory / ("reads-" + _digest(session) + ".json")
    key, version = _digest(str(path)), _digest(text)
    cutoff = time.time() - 48 * 3600
    try:
        history = json.loads(state.read_text(encoding="utf-8")) if state.stat().st_mtime > cutoff else {}
        entry = history.get(key, {})
        ranges = entry.get("ranges", []) if entry.get("version") == version else []
        if not isinstance(ranges, list) or not all(type(a) is int and type(b) is int and 1 <= a <= b
                                                   for a, b in ranges):
            raise ValueError("invalid ranges")
    except (OSError, ValueError, AttributeError, TypeError):
        history, ranges = {}, []
    seen = {n for a, b in ranges for n in range(max(a, start), min(b, end) + 1)}
    merged = []
    for a, b in sorted(ranges + [[start, end]]):
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    history.pop(key, None)
    history[key] = {"version": version, "ranges": merged[-128:]}
    # Concurrent writes can lose a view, which just repeats some lines later.
    tmp = None
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as handle:
            tmp = Path(handle.name)
            json.dump(dict(list(history.items())[-128:]), handle)
        tmp.replace(state)
    except OSError:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        return set()
    return seen
