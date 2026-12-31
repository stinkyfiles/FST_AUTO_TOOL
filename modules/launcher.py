"""Zoekt en opent de FUTSimpleTrader-desktopapp op Windows."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

PATH_FILE = Path(__file__).resolve().parent.parent / "data" / "fst_path.txt"

NAMES = ("futsimple", "fut simple", "futsimpletrader", "simple trader")


def _saved() -> str | None:
    try:
        text = PATH_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text if text and Path(text).exists() else None


def _remember(path: str) -> None:
    try:
        PATH_FILE.parent.mkdir(parents=True, exist_ok=True)
        PATH_FILE.write_text(path, encoding="utf-8")
    except OSError:
        pass


def _window_open() -> bool:
    try:
        import pygetwindow as gw
        for title in gw.getAllTitles():
            low = title.lower()
            if any(n in low for n in ("futsimple", "fut simple", "gallery solver", "futsimpletrader")):
                return True
    except Exception:
        return False
    return False


def _focus() -> bool:
    try:
        import pygetwindow as gw
        for title in gw.getAllTitles():
            low = title.lower()
            if any(n in low for n in ("futsimple", "fut simple", "gallery solver", "futsimpletrader")):
                wins = gw.getWindowsWithTitle(title)
                if not wins:
                    continue
                win = wins[0]
                if win.isMinimized:
                    win.restore()
                win.activate()
                return True
    except Exception:
        return False
    return False


def _search() -> str | None:
    script = r"""
$patterns = 'futsimple','fut simple','simpletrader','simple trader'
$roots = @(
  "$env:APPDATA\Microsoft\Windows\Start Menu",
  "$env:ProgramData\Microsoft\Windows\Start Menu",
  "$env:USERPROFILE\Desktop",
  "$env:LOCALAPPDATA\Programs",
  "$env:LOCALAPPDATA"
)
$hits = @()
foreach ($root in $roots) {
  if (-not (Test-Path $root)) { continue }
  Get-ChildItem -Path $root -Recurse -Depth 4 -ErrorAction SilentlyContinue -Include *.lnk,*.exe |
    Where-Object { $n = $_.Name.ToLower(); $patterns | Where-Object { $n -like "*$($_)*" } } |
    ForEach-Object { $hits += $_.FullName }
  if ($hits.Count -ge 3) { break }
}
$hits | Select-Object -First 3
"""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=12,
        )
    except Exception:
        return None
    for line in out.stdout.splitlines():
        line = line.strip()
        if line and Path(line).exists():
            return line
    return None


def _start(path: str) -> None:
    if path.lower().endswith(".lnk"):
        os.startfile(path)  # type: ignore[attr-defined]
        return
    subprocess.Popen([path], cwd=str(Path(path).parent))


def ensure_fst(wait_s: float = 12) -> tuple[bool, str]:
    """Open FUTSimpleTrader, of zet het bestaande venster vooraan."""
    if _window_open():
        _focus()
        return True, "FUTSimpleTrader stond al open en staat vooraan."
    path = _saved() or _search()
    if not path:
        try:
            os.startfile("https://futsimpletrader.com")  # type: ignore[attr-defined]
        except Exception:
            pass
        return False, "FUTSimpleTrader niet gevonden. De site is geopend. Installeer de Windows-app, of zet een snelkoppeling op het bureaublad met 'FUT' in de naam."
    try:
        _start(path)
    except Exception as e:
        return False, f"Starten mislukt: {e}"
    _remember(path)
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if _window_open():
            time.sleep(0.4)
            _focus()
            return True, f"FUTSimpleTrader geopend: {Path(path).name}"
        time.sleep(0.4)
    return True, "Start gestuurd. Het venster was nog niet zichtbaar. Wacht tot de app klaar is en neem dan op."
