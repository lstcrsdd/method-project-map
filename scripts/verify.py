"""Verify an installed distribution, the bundled plugin and the source tests in one run."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(langs: bool) -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        env = tmp / "env"
        venv.create(env, with_pip=True)
        bin_dir = env / ("Scripts" if os.name == "nt" else "bin")
        python = bin_dir / "python"
        cli = bin_dir / "pmap"
        if os.name == "nt":
            python, cli = python.with_suffix(".exe"), cli.with_suffix(".exe")
        clean = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}

        def run(*cmd, cwd=tmp):
            subprocess.run(cmd, check=True, cwd=cwd, env=clean)

        run(python, "-m", "pip", "install", ".[langs]" if langs else ".", cwd=ROOT)
        if langs:
            run(python, "-c", "from pmap import langs; assert all(map(langs.available, langs.LANGUAGES))")
        toy = ROOT / "examples/toy_project"
        run(cli, "--version")
        run(cli, "context", toy, "--task", "validate_discount")
        run(cli, "context", toy, "--task", "validate_discount()", "--with-source")
        run(cli, "context", toy, "--task", "invalid order parameters", "--direct")
        run(cli, "bundle", "app/services/order_service.py:8-12", "app/db/repository.py:1-5", "--repo", toy)
        run(cli, "source", "app/services/order_service.py", "--repo", toy, "--lines", "8-12")
        run(cli, "run-tests", "--", python, "-c", "print('test command executed')")
        run(cli, "impact", "app/db/repository.py", "--repo", toy)
        run(cli, "impact", "--symbols", "validate_discount", "--repo", toy)
        run(cli, "impact", "--hybrid", "validate_discount", "--include-additional", "--repo", toy)
        run(cli, "html", toy, "-o", "demo.html")
        if not (tmp / "demo.html").stat().st_size:
            raise SystemExit("Empty HTML export")

        # Generate into a disposable checkout so a check cannot overwrite local changes.
        stage = tmp / "stage"
        for name in ("pmap", "scripts"):
            shutil.copytree(ROOT / name, stage / name, ignore=shutil.ignore_patterns("__pycache__"))
        run(python, stage / "scripts/build_plugin.py", cwd=stage)

        def bundle(root):
            base = root / "plugins/project-map"
            return {p.relative_to(base): p.read_bytes() for p in base.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith("._")}

        if bundle(stage) != bundle(ROOT):
            raise SystemExit("Plugin out of date. Run python3 scripts/build_plugin.py")
        run(python, "-m", "unittest", "discover", "-s", "tests", cwd=ROOT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--langs", action="store_true", help="Install and require all optional grammars")
    verify(parser.parse_args().langs)
