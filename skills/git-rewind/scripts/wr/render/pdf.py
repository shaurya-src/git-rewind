"""HTML -> PDF using a locally installed Chromium-family browser in headless mode."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import safeio

_MAC = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"]
_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome", "msedge"]
_WIN = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]


# The report is a local file with inline everything: the browser has no reason to touch the network, so it cannot.
# Verified together on Chrome 158 (macOS): the PDF is identical with and without them.
OFFLINE_FLAGS = ["--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-default-apps",
                 "--no-first-run", "--host-resolver-rules=MAP * ~NOTFOUND"]


def find_browser():
    env = os.environ.get("GIT_REWIND_BROWSER")
    if env and os.path.exists(env):
        return env
    for p in _MAC + _WIN:
        if os.path.exists(p):
            return p
    for n in _NAMES:
        found = shutil.which(n)
        if found:
            return found
    return None


def to_pdf(html_path, pdf_path):
    """Returns (ok, message). Never raises: the HTML report is already usable if PDF fails."""
    browser = find_browser()
    if not browser:
        return False, "No Chrome/Chromium/Edge found. Open report.html in a browser and print to PDF (A4, margins default), or set GIT_REWIND_BROWSER."
    html_path, pdf_path = Path(html_path).resolve(), Path(pdf_path).resolve()
    try:
        safeio.confine(str(pdf_path))
    except safeio.PathError as e:
        return False, str(e)
    with tempfile.TemporaryDirectory() as profile:  # throwaway profile: never touches the user's browser data
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={profile}",
               *OFFLINE_FLAGS, f"--print-to-pdf={pdf_path}", html_path.as_uri()]
        if sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return False, "Browser timed out while printing the PDF."
    if pdf_path.exists() and pdf_path.stat().st_size > 0:
        safeio.restrict(str(pdf_path))
        return True, str(pdf_path)
    return False, f"Browser did not produce a PDF: {(p.stderr or '')[-200:]}"
