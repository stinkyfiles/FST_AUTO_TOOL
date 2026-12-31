"""
Afspeler voor FST AUTO TOOL.
Speelt een opgenomen reeks af in FUTSimpleTrader. Stopt bij noodstop, coin-doel of verkochte kaarten.
"""

from __future__ import annotations

import time
from pathlib import Path

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.15
    PYAUTO_AVAILABLE = True
except ImportError:
    PYAUTO_AVAILABLE = False

try:
    import pygetwindow as gw
    WINDOWS_AVAILABLE = True
except ImportError:
    WINDOWS_AVAILABLE = False


class TakeoverPlayer:
    def __init__(self):
        self.available = PYAUTO_AVAILABLE
        self.running = False
        self.stop_requested = False

    def find_fst_window(self):
        if not WINDOWS_AVAILABLE:
            return None
        try:
            titles = gw.getAllTitles()
            for title in titles:
                low = title.lower()
                if "futsimple" in low or "fut simple" in low or "gallery solver" in low or "futsimpletrader" in low:
                    wins = gw.getWindowsWithTitle(title)
                    if wins:
                        return wins[0]
        except Exception:
            return None
        return None

    def focus_fst(self) -> tuple[bool, str]:
        win = self.find_fst_window()
        if win is None:
            return False, "FUTSimpleTrader-venster niet gevonden. Open de app eerst."
        try:
            if win.isMinimized:
                win.restore()
            win.activate()
            time.sleep(0.4)
            return True, f"Venster actief: {win.title}"
        except Exception as e:
            return False, f"Venster niet te activeren: {e}"

    def play_once(self, steps: list, delay: float = 0.35) -> tuple[int, str]:
        if not self.available:
            return 0, "pyautogui ontbreekt. Installeer met: pip install pyautogui pygetwindow"
        ok, msg = self.focus_fst()
        if not ok:
            return 0, msg
        done = 0
        for step in steps:
            if self.stop_requested:
                return done, "Gestopt."
            kind = step.get("type")
            if kind == "click":
                x, y = int(step.get("x", 0)), int(step.get("y", 0))
                button = step.get("button", "left")
                pyautogui.moveTo(x, y, duration=0.15)
                pyautogui.click(x, y, button=button)
                done += 1
            elif kind == "key":
                key = step.get("key", "")
                if key:
                    try:
                        pyautogui.press(key.lower() if len(key) == 1 else key)
                    except Exception:
                        pass
                    done += 1
            time.sleep(delay)
        return done, f"{done} stappen uitgevoerd."

    def read_coins(self) -> int | None:
        """Probeert het coin-getal rechtsboven te lezen. Geeft None als OCR faalt."""
        try:
            from PIL import ImageGrab
            import pytesseract
            import re
            # Typische coin-positie in de EA web app, rechtsboven. Aanpasbaar later.
            img = ImageGrab.grab(bbox=(1500, 40, 1900, 120))
            text = pytesseract.image_to_string(img)
            nums = re.findall(r"[\d\.]{4,}", text.replace(",", "").replace(" ", ""))
            if nums:
                return int(nums[0].replace(".", ""))
        except Exception:
            return None
        return None
