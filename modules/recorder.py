"""
Opname-module voor FST AUTO TOOL.
Neemt muisklikken en toetsen op terwijl de gebruiker in FUTSimpleTrader werkt,
zodat de tool weet welke reeks handelingen gevraagd wordt.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path

try:
    from pynput import mouse, keyboard as pynput_keyboard
    PYNPUT_AVAILABLE = True
except ImportError:
    PYNPUT_AVAILABLE = False

try:
    from PIL import ImageGrab
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


class ActionRecorder:
    """Neemt klikken en toetsen op. Slaat stappen op als JSON + optionele screenshots."""

    def __init__(self, recordings_dir: Path):
        self.recordings_dir = recordings_dir
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        self.steps: list[dict] = []
        self.recording = False
        self._mouse_listener = None
        self._key_listener = None
        self._lock = threading.Lock()
        self.name = ""
        self.started_at = None
        self.available = PYNPUT_AVAILABLE

    def start(self, name: str = "", max_seconds: int | None = None, ignore_rect=None) -> tuple[bool, str]:
        if not PYNPUT_AVAILABLE:
            return False, "pynput ontbreekt. Installeer met: pip install pynput"
        if self.recording:
            return False, "Er loopt al een opname."
        self.name = name or datetime.now().strftime("opname_%H%M%S")
        self.steps = []
        self.started_at = datetime.now()
        self.ignore_until = time.time() + 0.6
        self.ignore_rect = ignore_rect
        self.recording = True
        self.max_seconds = max_seconds
        self._mouse_listener = mouse.Listener(on_click=self._on_click)
        self._key_listener = pynput_keyboard.Listener(on_press=self._on_key)
        self._mouse_listener.start()
        self._key_listener.start()
        if max_seconds:
            threading.Timer(max_seconds, self._auto_stop).start()
        return True, f"Opname gestart: {self.name}" + (f" (max {max_seconds}s)" if max_seconds else "")

    def _auto_stop(self):
        if self.recording:
            self.stop()

    def stop(self) -> tuple[bool, str, Path | None]:
        if not self.recording:
            return False, "Geen actieve opname.", None
        self.recording = False
        for listener in (self._mouse_listener, self._key_listener):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        self._mouse_listener = None
        self._key_listener = None
        path = self._save()
        return True, f"Opname opgeslagen ({len(self.steps)} stappen).", path

    def _on_click(self, x, y, button, pressed):
        if not pressed or not self.recording:
            return
        if time.time() < getattr(self, "ignore_until", 0):
            return
        rect = getattr(self, "ignore_rect", None)
        if rect and rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]:
            return
        step = {
            "t": round(time.time() - self.started_at.timestamp(), 2),
            "type": "click",
            "x": int(x),
            "y": int(y),
            "button": str(button).split(".")[-1],
        }
        with self._lock:
            self.steps.append(step)

    def _on_key(self, key):
        if not self.recording:
            return
        # F12 is noodstop, niet opnemen als deel van de reeks
        try:
            name = key.char if hasattr(key, "char") and key.char else str(key).replace("Key.", "")
        except Exception:
            name = str(key)
        if name.lower() in ("f12",):
            return
        with self._lock:
            self.steps.append({
                "t": round(time.time() - self.started_at.timestamp(), 2),
                "type": "key",
                "key": name,
            })

    def _grab(self, x: int, y: int) -> str | None:
        if not PIL_AVAILABLE:
            return None
        try:
            # Klein venster rond de klik, zodat de tool later kan herkennen waar geklikt werd
            left = max(0, x - 80)
            top = max(0, y - 40)
            img = ImageGrab.grab(bbox=(left, top, left + 160, top + 80))
            folder = self.recordings_dir / "shots"
            folder.mkdir(exist_ok=True)
            fname = f"{self.name}_{len(self.steps):03d}.png"
            img.save(folder / fname)
            return f"shots/{fname}"
        except Exception:
            return None

    def _save(self) -> Path:
        payload = {
            "name": self.name,
            "created": datetime.now().isoformat(),
            "steps": self.steps,
            "note": "Opgenomen handelingen uit FUTSimpleTrader. Afspelen vraagt altijd bevestiging.",
        }
        path = self.recordings_dir / f"{self.name}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        return path

    def list_recordings(self) -> list[Path]:
        return sorted(self.recordings_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)

    def load(self, path: Path) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def describe(self, recording: dict) -> list[str]:
        lines = []
        for i, step in enumerate(recording.get("steps", []), 1):
            if step.get("type") == "click":
                lines.append(f"{i}. Klik {step.get('button', 'left')} op ({step.get('x')}, {step.get('y')})")
            else:
                lines.append(f"{i}. Toets {step.get('key')}")
        return lines or ["Geen stappen."]
