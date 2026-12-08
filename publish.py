#!/usr/bin/env python3
"""Upload the generated docs/ folder to GitHub Pages.

Create ./publish.yml first (it is gitignored, so it may contain a token URL):

    remote: git@github.com:<owner>/<repo>.git
    branch: gh-pages        # optional, this is the default

Then run:

    python build.py
    python publish.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
CONFIG = ROOT / "content" / "publish.yml"


def git(args: list[str], cwd: Path) -> None:
    proc = subprocess.run(["git", *args], cwd=cwd)
    if proc.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed")


def main() -> None:
    if not CONFIG.is_file():
        sys.exit(
            "publish.yml not found. Create it with:\n\n"
            "    remote: git@github.com:<owner>/<repo>.git\n"
            "    branch: gh-pages\n"
        )

    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    remote = str(config.get("remote") or "").strip()
    branch = str(config.get("branch") or "gh-pages").strip()
    if not remote:
        sys.exit("publish.yml needs a `remote:` value")
    if not (DOCS / "index.html").is_file():
        sys.exit("docs/index.html not found; run `python build.py` first")

    with tempfile.TemporaryDirectory(prefix="pages-upload-") as tmp:
        work = Path(tmp)
        git(["init", "--quiet", "-b", "site"], work)
        git(["config", "core.autocrlf", "false"], work)
        git(["remote", "add", "origin", remote], work)
        shutil.copytree(DOCS, work, dirs_exist_ok=True)
        (work / ".nojekyll").touch()
        git(["add", "-A"], work)
        git(["commit", "--quiet", "-m", f"deploy: {time.strftime('%Y-%m-%d %H:%M:%S')}"], work)

        print(f"Uploading docs/ to {branch} ...")
        git(["push", "--force", "--quiet", "origin", f"HEAD:refs/heads/{branch}"], work)

    print("Done.")


if __name__ == "__main__":
    main()
