"""Read a Git revision for static analysis without checking it out or touching the index."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Iterator

from pmap.langs import EXT_TO_LANGUAGE
from pmap.models import ActualMap
from pmap.scanner import ProjectScanner, is_ignored, load_ignore_patterns

# Include the configuration and auxiliary sources read directly by the resolvers.
_MANIFESTS = {"tsconfig.json", "jsconfig.json", "tsconfig.base.json", "package.json",
              "Cargo.toml", "pubspec.yaml", "go.mod"}
_SOURCE = {".py", *EXT_TO_LANGUAGE}
_AUXILIARY = {".m", ".mm", ".modulemap"}
_MAX_BYTES = 256 * 1024 * 1024
_BATCH_BYTES = 8 * 1024 * 1024


def git(root: Path, *args: str, data: bytes | None = None, allow_missing: bool = False) -> bytes:
    try:
        proc = subprocess.run(["git", *args], cwd=root, input=data, capture_output=True, timeout=30,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Cannot run Git: {exc}. Pass file paths instead.") from exc
    if proc.returncode and not (allow_missing and proc.returncode == 1):
        raise ValueError(proc.stderr.decode(errors="replace").strip() or "Cannot read Git changes")
    return proc.stdout


def changes(root: Path, since: str | None) -> tuple[str, list[str], list[str]]:
    """Pin one commit for both diff and scan. Moves are represented by their old and new paths."""
    rev = since if since is not None else "HEAD"
    if not rev or rev.startswith("-") or "\0" in rev:
        raise ValueError("Expected a Git revision, such as HEAD or main")
    commit = git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", rev + "^{commit}",
                 allow_missing=True).decode("ascii").strip()
    removed = []
    if commit:
        raw = git(root, "diff", "--relative", "--no-ext-diff", "--no-textconv", "--no-renames",
                  "--name-status", "-z", commit, "--", ".")
        fields = raw.split(b"\0")
        paths = set()
        for status, name in zip(fields[::2], fields[1::2]):
            path = os.fsdecode(name)
            paths.add(path)
            if status in (b"D", b"T") and Path(path).suffix in _SOURCE:
                removed.append(path)
    elif since is None:  # no first commit yet
        paths = {os.fsdecode(p) for p in git(root, "ls-files", "-z", "--cached", "--", ".").split(b"\0") if p}
    else:
        raise ValueError(f"Unknown Git revision {rev!r}")
    others = git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", ".")
    paths.update(os.fsdecode(p) for p in others.split(b"\0") if p)
    return commit, sorted(paths), sorted(removed)


def _sources(root: Path, commit: str) -> Iterator[tuple[Path, bytes, int]]:
    listing = git(root, "ls-tree", "-r", "-z", "-l", commit, "--", ".")
    for row in listing.split(b"\0"):
        if not row:
            continue
        header, name = row.split(b"\t", 1)
        mode, _, oid, size = header.split()
        if mode not in (b"100644", b"100755"):  # never materialize symlinks or submodules
            continue
        path = Path(os.fsdecode(name))
        if path.anchor or ".." in path.parts or path.as_posix() != os.fsdecode(name):
            raise ValueError("Unsupported Git snapshot path")
        if any(part in {"node_modules", ".git", ".pmap", ".venv", "venv", "build", "dist", "__pycache__"}
               for part in path.parts[:-1]):
            continue
        if path.name in _MANIFESTS or path.suffix in _SOURCE or path.suffix in _AUXILIARY or name == b".pmapignore":
            yield path, oid, int(size)


def _write_batch(root: Path, dest: Path, batch: list[tuple[Path, bytes, int]]) -> None:
    # Object ids, not filenames, go through the line-based batch protocol.
    data = git(root, "cat-file", "--batch", data=b"".join(oid + b"\n" for _, oid, _ in batch))
    pos = 0
    for path, oid, size in batch:
        header = oid + b" blob " + str(size).encode() + b"\n"
        start = pos + len(header)
        end = start + size
        if data[pos:start] != header or data[end:end + 1] != b"\n":
            raise ValueError(f"Cannot read Git blob for {path}")
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(memoryview(data)[start:end])
        pos = end + 1


def revision_map(root: Path, commit: str, import_roots: list[str] | None = None, *,
                 overlay: tuple[str, set[str]] | None = None) -> ActualMap:
    """Scan regular blobs, optionally replacing selected paths from a second pinned tree."""
    with tempfile.TemporaryDirectory(prefix="pmap-history-") as tmp:
        dest = Path(tmp)
        entries = list(_sources(root, commit))
        if overlay is not None:
            end, paths = overlay
            entries = [e for e in entries if e[0].as_posix() not in paths]
            entries.extend(e for e in _sources(root, end) if e[0].as_posix() in paths)
        ignore = []
        total = 0
        for entry in entries:
            if entry[0].as_posix() == ".pmapignore":
                total = entry[2]
                if total > _BATCH_BYTES:
                    raise ValueError("Oversized .pmapignore in Git snapshot")
                _write_batch(root, dest, [entry])
                ignore = load_ignore_patterns(dest)
                break
        batch = []
        pending = 0
        for entry in entries:
            path, _, size = entry
            if path.as_posix() == ".pmapignore" or is_ignored(path.as_posix(), ignore):
                continue
            total += size
            if total > _MAX_BYTES:
                raise ValueError("Git snapshot exceeds the 256 MiB source limit")
            if batch and (pending + size > _BATCH_BYTES or len(batch) >= 1024):
                _write_batch(root, dest, batch)
                batch, pending = [], 0
            batch.append(entry)
            pending += size
        if batch:
            _write_batch(root, dest, batch)
        roots = [r for r in import_roots or [] if r != "." and not Path(r).anchor
                 and ".." not in Path(r).parts and (dest / r).is_dir()]
        if roots == ["src"]:
            roots = []  # let the historical layout decide whether src is a package
        return ProjectScanner(import_roots=roots or None).scan_repository(dest)
