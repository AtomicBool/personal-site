#!/usr/bin/env python3
"""Print a local HTML file to PDF with an installed Edge/Chrome.

No Playwright or WeasyPrint needed — this drives the browser's own
headless print-to-pdf mode.

Usage:
    python tools/make_pdf.py input.html output.pdf
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.tmpdir import project_tempdir, tmp_env  # noqa: E402

WINDOWS_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]

POSIX_CANDIDATES = [
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/snap/bin/chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]


def find_browser(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if Path(explicit).exists() else None

    for env_name in ("BROWSER_PATH", "CHROME_PATH", "EDGE_PATH"):
        value = os.environ.get(env_name)
        if value and Path(value).exists():
            return value

    for candidate in WINDOWS_CANDIDATES + POSIX_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate

    for name in ("msedge", "microsoft-edge", "google-chrome", "chrome", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _run(browser: str, profile: Path, pdf: Path, url: str, headless: str,
         timeout: int) -> subprocess.CompletedProcess:
    flags = [
        browser,
        headless,
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--mute-audio",
        "--no-pdf-header-footer",
        "--print-to-pdf-no-header",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=2500",
        f"--user-data-dir={profile}",
        f"--print-to-pdf={pdf}",
        url,
    ]
    return subprocess.run(
        flags,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
        env=tmp_env(),
    )


def _pdf_ready(pdf: Path) -> bool:
    try:
        return pdf.exists() and pdf.stat().st_size > 1000
    except OSError:
        return False


def _wait_for_pdf(pdf: Path, seconds: float = 8.0) -> bool:
    """Edge/Chrome may return before the PDF is flushed; give it a moment."""
    deadline = time.monotonic() + seconds
    while True:
        if _pdf_ready(pdf):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


def html_to_pdf(html_path: str | Path, pdf_path: str | Path,
                browser: str | None = None, timeout: int = 120) -> tuple[bool, str]:
    html_path = Path(html_path).resolve()
    pdf_path = Path(pdf_path).resolve()
    if not html_path.exists():
        return False, f"input not found: {html_path}"

    executable = find_browser(browser)
    if not executable:
        return False, "no Edge/Chrome found (set pdf.browser in site.yml)"

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        pdf_path.unlink(missing_ok=True)
    except OSError as exc:
        return False, f"cannot overwrite {pdf_path}: {exc}"
    url = html_path.as_uri()

    try:
        with project_tempdir(prefix="personal-site-pdf-") as tmp:
            last_error = ""
            for attempt, headless in enumerate(("--headless=new", "--headless")):
                # Fresh profile per attempt: if the previous browser is still
                # shutting down, a shared --user-data-dir makes the next launch
                # hand off to it and exit 0 without printing anything.
                profile = Path(tmp) / f"profile-{attempt}"
                profile.mkdir(parents=True, exist_ok=True)
                try:
                    result = _run(executable, profile, pdf_path, url, headless, timeout)
                except subprocess.TimeoutExpired:
                    last_error = f"browser timed out after {timeout}s"
                    continue
                if _wait_for_pdf(pdf_path):
                    return True, "ok"
                stderr = (result.stderr or b"").decode("utf-8", "replace").strip()
                last_error = stderr.splitlines()[-1] if stderr else (
                    f"browser exited {result.returncode} without writing a PDF"
                )
    except OSError as exc:
        return False, str(exc)

    return False, last_error or "browser did not write a PDF"


def main() -> None:
    parser = argparse.ArgumentParser(description="HTML -> PDF via Edge/Chrome")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--browser", default=None)
    args = parser.parse_args()

    ok, message = html_to_pdf(args.input, args.output, browser=args.browser)
    if ok:
        print(f"wrote {args.output}")
    else:
        print(f"failed: {message}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
