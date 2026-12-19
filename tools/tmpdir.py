#!/usr/bin/env python3
"""Project-local scratch directory: <project>/tmp.

Every temporary file this project creates (PDF browser profiles, embedding
worker IPC, preview caches) lives under ./tmp instead of the system temp
directory. Subprocesses get TEMP/TMP/TMPDIR pointed here too.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP_ROOT = ROOT / "tmp"


def ensure_tmp() -> Path:
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    return TMP_ROOT


def tmp_env(base: dict | None = None) -> dict:
    """Copy of the environment with TEMP/TMP/TMPDIR set to ./tmp."""
    env = dict(os.environ if base is None else base)
    root = str(ensure_tmp())
    env["TMPDIR"] = root
    env["TEMP"] = root
    env["TMP"] = root
    return env


def _cleanup(path: Path) -> None:
    # Edge/Chrome can keep a lockfile open for a moment after exiting; retry
    # briefly, then give up quietly instead of failing the build.
    for _ in range(10):
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return
        time.sleep(0.2)


@contextmanager
def project_tempdir(prefix: str = "personal-site-"):
    """TemporaryDirectory rooted at ./tmp, tolerant of Windows file locks."""
    ensure_tmp()
    path = Path(tempfile.mkdtemp(prefix=prefix, dir=str(TMP_ROOT)))
    try:
        yield path
    finally:
        _cleanup(path)
