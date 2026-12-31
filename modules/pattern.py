"""
Patroon-module voor FST AUTO TOOL.
Zet een opname om in een begrijpelijk patroon van handelingen.
De tool stelt de volgende stap voor. De gebruiker voert hem zelf uit.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import json


class PatternEngine:
    def __init__(self, patterns_dir: Path):
        self.patterns_dir = patterns_dir
        self.patterns_dir.mkdir(parents=True, exist_ok=True)
        self.current = None
        self.index = 0

    def from_recording(self, recording: dict) -> dict:
        steps = recording.get("steps", [])
        pattern_steps = []
        for i, s in enumerate(steps, start=1):
            if s.get("type") == "click":
                pattern_steps.append({
                    "nr": i,
                    "actie": f"Klik {s.get('button', 'left')} op positie ({s.get('x')}, {s.get('y')})",
                    "soort": "klik",
                    "x": s.get("x"),
                    "y": s.get("y"),
                    "hint": "Doe deze klik zelf in FUTSimpleTrader.",
                })
            elif s.get("type") == "key":
                pattern_steps.append({
                    "nr": i,
                    "actie": f"Toets {s.get('key')}",
                    "soort": "toets",
                    "hint": "Druk deze toets zelf.",
                })
        pattern = {
            "naam": recording.get("name", "patroon"),
            "aangemaakt": datetime.now().isoformat(),
            "bron": "opname",
            "stappen": pattern_steps,
            "notitie": "Patroon geleerd uit jouw opname. Jij voert de stappen uit.",
        }
        path = self.patterns_dir / f"{pattern['naam']}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(pattern, f, indent=2, ensure_ascii=False)
        self.current = pattern
        self.index = 0
        return pattern

    def load_latest(self) -> dict | None:
        files = sorted(self.patterns_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            return None
        with open(files[0], "r", encoding="utf-8") as f:
            self.current = json.load(f)
            self.index = 0
            return self.current

    def next_step(self) -> dict | None:
        if not self.current or not self.current.get("stappen"):
            return None
        steps = self.current["stappen"]
        if self.index >= len(steps):
            self.index = 0
        step = steps[self.index]
        self.index += 1
        step = dict(step)
        step["van"] = len(steps)
        step["huidig"] = self.index
        return step

    def peek(self) -> dict | None:
        if not self.current or not self.current.get("stappen"):
            return None
        steps = self.current["stappen"]
        i = min(self.index, len(steps) - 1)
        step = dict(steps[i])
        step["van"] = len(steps)
        step["huidig"] = i + 1
        return step
