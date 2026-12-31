"""
FST AUTO TOOL - Lokale Windows assistent voor FUT Gallery via FUTSimpleTrader.
Start altijd in UIT. Geen automatische echte aankopen.
"""

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import customtkinter as ctk
from tkinter import filedialog, StringVar

try:
    from modules.recognition import ScreenRecognizer
    RECOGNITION_AVAILABLE = True
except ImportError:
    RECOGNITION_AVAILABLE = False

try:
    from modules.recorder import ActionRecorder
    RECORDER_AVAILABLE = True
except ImportError:
    RECORDER_AVAILABLE = False

try:
    from modules.player import TakeoverPlayer
    PLAYER_AVAILABLE = True
except ImportError:
    PLAYER_AVAILABLE = False

try:
    from modules.launcher import ensure_fst
except ImportError:
    def ensure_fst(wait_s: float = 12):
        return False, "Launcher ontbreekt."

try:
    from modules.pattern import PatternEngine
    PATTERN_AVAILABLE = True
except ImportError:
    PATTERN_AVAILABLE = False

try:
    import keyboard
    KEYBOARD_AVAILABLE = True
except ImportError:
    KEYBOARD_AVAILABLE = False

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
LOG_FILE = DATA_DIR / "gallery_log.txt"
PROGRESS_FILE = DATA_DIR / "progress.json"
RECORDINGS_DIR = DATA_DIR / "recordings"
RECORDINGS_DIR.mkdir(exist_ok=True)
PATTERNS_DIR = DATA_DIR / "patterns"
PATTERNS_DIR.mkdir(exist_ok=True)

LOG_FIELDS = [
    "datum_tijd", "spelersnaam", "club", "league", "aankoopprijs",
    "gekocht_of_geselecteerd", "punten_voor", "punten_na", "puntenwinst",
    "clubset_voltooid", "leagueset_voltooid", "alleen_puntenverbetering",
    "nog_ontbrekende_spelers", "status_handeling",
]

C = {
    "bg": "#0c1210",
    "card": "#121a17",
    "inset": "#0a100e",
    "line": "#24302b",
    "text": "#e8f2eb",
    "muted": "#8aa396",
    "mint": "#3dcc8a",
    "mint_ink": "#062016",
    "gold": "#e6b325",
    "gold_ink": "#1c1504",
    "danger": "#e23d3d",
    "ghost": "#1c2824",
}


class ProgressTracker:
    def __init__(self):
        self.data = self.load()

    def load(self):
        if PROGRESS_FILE.exists():
            with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        return {
            "completed_sets": [],
            "processed_players": [],
            "total_tokens": 0,
            "total_score_gain": 0,
            "last_update": None,
        }

    def save(self):
        self.data["last_update"] = datetime.now().isoformat()
        with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)

    def is_player_processed(self, player, club):
        return f"{player}|{club}" in self.data["processed_players"]

    def mark_player(self, player, club, set_completed=False):
        key = f"{player}|{club}"
        if key not in self.data["processed_players"]:
            self.data["processed_players"].append(key)
        if set_completed and club not in self.data["completed_sets"]:
            self.data["completed_sets"].append(club)
        self.save()

    def add_points(self, tokens, score):
        self.data["total_tokens"] += tokens
        self.data["total_score_gain"] += score
        self.save()

    def get_summary(self):
        return {
            "completed_sets": len(self.data["completed_sets"]),
            "processed_players": len(self.data["processed_players"]),
            "total_tokens": self.data["total_tokens"],
            "total_score_gain": self.data["total_score_gain"],
            "last_update": self.data.get("last_update"),
        }


class ProposalEngine:
    SAMPLE_SETS = [
        {"club": "Orlando City Soccer Club", "league": "MLS", "missing": 8, "gain": 604, "cost": 450, "priority": 90},
        {"club": "FC Augsburg", "league": "Bundesliga", "missing": 5, "gain": 320, "cost": 350, "priority": 85},
        {"club": "New York Red Bulls", "league": "MLS", "missing": 10, "gain": 480, "cost": 550, "priority": 75},
        {"club": "Sporting CP", "league": "Liga Portugal", "missing": 7, "gain": 410, "cost": 620, "priority": 70},
        {"club": "Al Fayha", "league": "Saudi Pro League", "missing": 6, "gain": 280, "cost": 400, "priority": 65},
        {"club": "Liverpool", "league": "Premier League", "missing": 12, "gain": 1200, "cost": 8500, "priority": 40},
        {"club": "Atlante FC", "league": "Liga MX", "missing": 9, "gain": 350, "cost": 700, "priority": 55},
        {"club": "Club Necaxa", "league": "Liga MX", "missing": 11, "gain": 390, "cost": 800, "priority": 50},
    ]

    def suggest_next(self, tracker: ProgressTracker) -> dict:
        completed = set(tracker.data.get("completed_sets", []))
        processed = set(tracker.data.get("processed_players", []))
        candidates = []
        for s in self.SAMPLE_SETS:
            if s["club"] in completed:
                continue
            score = s["priority"]
            club_processed = sum(1 for p in processed if s["club"] in p)
            score += max(0, 20 - club_processed * 5)
            if s["cost"] < 600:
                score += 10
            candidates.append((score, s))
        if not candidates:
            return {
                "actie": "Refresh Recommendations in Gallery Solver",
                "club": "-",
                "league": "-",
                "reden": "Alle bekende high-priority sets zijn afgerond.",
                "volgende_stap": "Klik Refresh en sorteer opnieuw op Biggest gain",
                "geschatte_kosten": 0,
                "priority_score": 0,
            }
        candidates.sort(key=lambda x: x[0], reverse=True)
        best = candidates[0][1]
        return {
            "actie": "Open Gallery Solver → sorteer op Biggest gain → selecteer set",
            "club": best["club"],
            "league": best["league"],
            "reden": f"Dynamische prioriteit {candidates[0][0]} · {best['missing']} ontbrekend · ~{best['gain']} tokens",
            "volgende_stap": "Selecteer de goedkoopste ontbrekende kaart en kies 'Relist at cost'",
            "geschatte_kosten": best["cost"],
            "priority_score": candidates[0][0],
        }

    def update_from_ocr(self, ocr_sets: list):
        for item in ocr_sets:
            name = item.get("name", "")
            if name and not any(s["club"] == name for s in self.SAMPLE_SETS):
                self.SAMPLE_SETS.append({
                    "club": name,
                    "league": item.get("league", "onbekend"),
                    "missing": 5,
                    "gain": item.get("gain", 200),
                    "cost": item.get("cost", 500),
                    "priority": 60,
                })


class Logger:
    def __init__(self):
        self.entries = []
        self.ensure_file()

    def ensure_file(self):
        if not LOG_FILE.exists():
            with open(LOG_FILE, "w", encoding="utf-8") as f:
                f.write("FST AUTO TOOL LOGBOEK\n")
                f.write("Overzichtelijke tabel - openen met Kladblok\n")
                f.write("=" * 120 + "\n\n")
                self._write_header(f)

    def _write_header(self, f):
        f.write(
            f"{'Datum/Tijd':<20} {'Speler':<22} {'Club':<28} {'League':<12} "
            f"{'Prijs':>8} {'Type':<12} {'Pts+':>6} {'Set?':<6} {'Ontbr.':>6} Status\n"
        )
        f.write("-" * 120 + "\n")

    def log(self, entry: dict):
        if self.is_duplicate(entry):
            return False
        for field in LOG_FIELDS:
            entry.setdefault(field, "")
        self.entries.append(entry)
        self._append_line(entry)
        return True

    def _append_line(self, entry):
        line = (
            f"{str(entry.get('datum_tijd','')):<20} "
            f"{str(entry.get('spelersnaam',''))[:21]:<22} "
            f"{str(entry.get('club',''))[:27]:<28} "
            f"{str(entry.get('league',''))[:11]:<12} "
            f"{str(entry.get('aankoopprijs','')):>8} "
            f"{str(entry.get('gekocht_of_geselecteerd',''))[:11]:<12} "
            f"{str(entry.get('puntenwinst','')):>6} "
            f"{str(entry.get('clubset_voltooid',''))[:5]:<6} "
            f"{str(entry.get('nog_ontbrekende_spelers','')):>6} "
            f"{str(entry.get('status_handeling',''))}\n"
        )
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)

    def is_duplicate(self, entry):
        for existing in self.entries[-20:]:
            if (existing.get("spelersnaam") == entry.get("spelersnaam")
                    and existing.get("club") == entry.get("club")
                    and existing.get("status_handeling") == entry.get("status_handeling")):
                return True
        return False


class FSTAutoTool(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("FST AUTO TOOL")
        self.geometry("1120x820")
        self.minsize(980, 700)
        self.configure(fg_color=C["bg"])
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.mode = "UIT"
        self.running = False
        self.emergency_stop = False
        self.current_status = "Inactief. UIT."
        self.current_club = "-"
        self.current_league = "-"
        self.current_player = "-"
        self.navigation_enabled = False

        self.tracker = ProgressTracker()
        self.logger = Logger()
        self.proposals = ProposalEngine()
        self.recognizer = ScreenRecognizer() if RECOGNITION_AVAILABLE else None
        self.recorder = ActionRecorder(RECORDINGS_DIR) if RECORDER_AVAILABLE else None
        self.last_recording = None
        self.plan_index = 0
        self.patterns = PatternEngine(PATTERNS_DIR) if PATTERN_AVAILABLE else None
        self.player = TakeoverPlayer() if PLAYER_AVAILABLE else None
        self.playing = False
        self.goal_mode = "tokens"
        self.recordings = {"tokens": None, "points": None, "transfer": None}

        self.sim_queue = [{
            "spelersnaam": "Adrián Marín",
            "club": "Orlando City Soccer Club",
            "league": "MLS",
            "aankoopprijs": 450,
            "gekocht_of_geselecteerd": "gekocht",
            "punten_voor": 6629,
            "punten_na": 7233,
            "puntenwinst": 604,
            "clubset_voltooid": "nee",
            "leagueset_voltooid": "nee",
            "alleen_puntenverbetering": "ja",
            "nog_ontbrekende_spelers": 8,
            "status_handeling": "gesimuleerd - relist at cost",
        }]

        self.build_gui()
        self.update_status_display()
        self.start_hotkey_listener()
        self._paint_mode()

    def build_gui(self):
        shell = ctk.CTkFrame(self, fg_color=C["bg"])
        shell.pack(fill="both", expand=True, padx=18, pady=14)

        header = ctk.CTkFrame(shell, fg_color="transparent")
        header.pack(fill="x")

        mark = ctk.CTkFrame(header, width=42, height=42, corner_radius=12, fg_color=C["gold"])
        mark.pack(side="left", padx=(0, 12))
        mark.pack_propagate(False)
        ctk.CTkLabel(mark, text="FST", font=("Segoe UI", 11, "bold"), text_color=C["gold_ink"]).place(relx=0.5, rely=0.5, anchor="center")

        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left")
        ctk.CTkLabel(titles, text="FST AUTO TOOL", font=("Segoe UI", 22, "bold"), text_color=C["text"]).pack(anchor="w")
        ctk.CTkLabel(titles, text="Gallery via FUTSimpleTrader", font=("Segoe UI", 11), text_color=C["muted"]).pack(anchor="w")

        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.pack(side="right")
        self.mode_seg = ctk.CTkSegmentedButton(
            controls, values=["Uit", "Test", "Aan"],
            command=self._on_mode_segment,
            selected_color=C["gold"], selected_hover_color="#c99a1c",
            unselected_color=C["ghost"], unselected_hover_color="#283632",
            text_color=C["text"], font=("Segoe UI", 12, "bold"),
            corner_radius=10, height=36,
        )
        self.mode_seg.set("Uit")
        self.mode_seg.pack(side="left", padx=(0, 10))
        self.reset_btn = ctk.CTkButton(
            controls, text="Reset", width=88, height=36, corner_radius=10,
            fg_color=C["ghost"], hover_color="#283632", text_color=C["text"],
            border_width=1, border_color=C["line"], command=self.reset_after_stop,
        )
        self.reset_btn.pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            controls, text="Noodstop", width=110, height=36, corner_radius=10,
            fg_color=C["danger"], hover_color="#c43232", text_color="white",
            font=("Segoe UI", 12, "bold"), command=self.emergency_stop_action,
        ).pack(side="left")

        self.banner = ctk.CTkLabel(
            shell, text="", font=("Segoe UI", 12),
            fg_color="#3a2410", text_color=C["gold"], corner_radius=10, height=36,
        )

        body = ctk.CTkFrame(shell, fg_color="transparent")
        body.pack(fill="x", pady=(16, 0))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)

        proposal = ctk.CTkFrame(body, fg_color=C["card"], corner_radius=16)
        proposal.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        inner = ctk.CTkFrame(proposal, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=18, pady=16)
        ctk.CTkLabel(inner, text="VOLGENDE VOORSTEL", font=("Segoe UI", 10, "bold"), text_color=C["gold"]).pack(anchor="w")
        self.prop_club = StringVar(value="Nog geen voorstel")
        self.prop_meta = StringVar(value="Zet de modus op Test of Aan en vraag een voorstel.")
        self.prop_step = StringVar(value="")
        self.prop_cost = StringVar(value="")
        self.prop_score = StringVar(value="")
        ctk.CTkLabel(inner, textvariable=self.prop_club, font=("Segoe UI", 22, "bold"), text_color=C["text"], wraplength=520, justify="left").pack(anchor="w", pady=(8, 2))
        ctk.CTkLabel(inner, textvariable=self.prop_meta, font=("Segoe UI", 12), text_color=C["muted"], wraplength=520, justify="left").pack(anchor="w")
        chips = ctk.CTkFrame(inner, fg_color="transparent")
        chips.pack(anchor="w", pady=(10, 0))
        self.score_chip = ctk.CTkLabel(chips, textvariable=self.prop_score, font=("Segoe UI", 11, "bold"), fg_color=C["ghost"], text_color=C["gold"], corner_radius=8, padx=10, pady=4)
        self.score_chip.pack(side="left", padx=(0, 8))
        self.cost_chip = ctk.CTkLabel(chips, textvariable=self.prop_cost, font=("Segoe UI", 11, "bold"), fg_color="#123226", text_color=C["mint"], corner_radius=8, padx=10, pady=4)
        self.cost_chip.pack(side="left")
        ctk.CTkLabel(inner, textvariable=self.prop_step, font=("Segoe UI", 13), text_color=C["text"], wraplength=520, justify="left").pack(anchor="w", pady=(12, 0))

        status = ctk.CTkFrame(body, fg_color=C["card"], corner_radius=16)
        status.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        s_inner = ctk.CTkFrame(status, fg_color="transparent")
        s_inner.pack(fill="both", expand=True, padx=18, pady=16)
        ctk.CTkLabel(s_inner, text="STATUS", font=("Segoe UI", 10, "bold"), text_color=C["gold"]).pack(anchor="w")
        self.status_text = StringVar(value=self.current_status)
        ctk.CTkLabel(s_inner, textvariable=self.status_text, font=("Segoe UI", 13), text_color=C["text"], wraplength=280, justify="left").pack(anchor="w", pady=(8, 12))
        self.club_var = StringVar(value="-")
        self.league_var = StringVar(value="-")
        self.player_var = StringVar(value="-")
        for label, var in (("Club", self.club_var), ("League", self.league_var), ("Speler", self.player_var)):
            chip = ctk.CTkFrame(s_inner, fg_color=C["inset"], corner_radius=10)
            chip.pack(fill="x", pady=4)
            ctk.CTkLabel(chip, text=label.upper(), font=("Segoe UI", 9, "bold"), text_color=C["muted"]).pack(anchor="w", padx=12, pady=(8, 0))
            ctk.CTkLabel(chip, textvariable=var, font=("Segoe UI", 13, "bold"), text_color=C["text"]).pack(anchor="w", padx=12, pady=(0, 8))

        actions = ctk.CTkFrame(shell, fg_color=C["card"], corner_radius=16)
        actions.pack(fill="x", pady=(14, 0))
        a_inner = ctk.CTkFrame(actions, fg_color="transparent")
        a_inner.pack(fill="x", padx=14, pady=12)
        ctk.CTkLabel(a_inner, text="ACTIES", font=("Segoe UI", 10, "bold"), text_color=C["gold"]).pack(anchor="w", pady=(0, 8))
        row = ctk.CTkFrame(a_inner, fg_color="transparent")
        row.pack(fill="x")
        specs = [
            ("Volgende voorstel", self.show_proposal, "mint"),
            ("Simuleer", self.simulate_next, "ghost"),
            ("Screenshot lezen", self.analyze_screenshot, "ghost"),
            ("Navigatie", self.toggle_navigation, "ghost"),
            ("Handmatig", self.open_manual_entry, "ghost"),
            ("Voortgang", self.show_progress, "ghost"),
            ("Logboek", self.open_log, "ghost"),
        ]
        for i, (text, cmd, kind) in enumerate(specs):
            self._button(row, text, cmd, kind).grid(row=0, column=i, sticky="ew", padx=3)
            row.columnconfigure(i, weight=1)

        rec = ctk.CTkFrame(shell, fg_color=C["card"], corner_radius=16)
        rec.pack(fill="x", pady=(14, 0))
        r_inner = ctk.CTkFrame(rec, fg_color="transparent")
        r_inner.pack(fill="x", padx=14, pady=12)
        ctk.CTkLabel(r_inner, text="OPNAME  ·  leer de tool wat je in FUTSimpleTrader doet", font=("Segoe UI", 10, "bold"), text_color=C["gold"]).pack(anchor="w", pady=(0, 8))

        mode_row = ctk.CTkFrame(r_inner, fg_color="transparent")
        mode_row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(mode_row, text="Doel", font=("Segoe UI", 11), text_color=C["muted"]).pack(side="left", padx=(0, 8))
        self.goal_seg = ctk.CTkSegmentedButton(
            mode_row, values=["Tokens", "Gallerypoints"],
            command=self._on_goal_mode,
            selected_color=C["gold"], selected_hover_color="#c99a1c",
            unselected_color=C["ghost"], unselected_hover_color="#283632",
            text_color=C["text"], font=("Segoe UI", 12, "bold"),
            corner_radius=10, height=32,
        )
        self.goal_seg.set("Tokens")
        self.goal_seg.pack(side="left", padx=(0, 12))
        self.goal_hint = StringVar(value="Tokens: alleen volledige sets of level omhoog (D→S)")
        ctk.CTkLabel(mode_row, textvariable=self.goal_hint, font=("Segoe UI", 11), text_color=C["muted"]).pack(side="left")

        rrow = ctk.CTkFrame(r_inner, fg_color="transparent")
        rrow.pack(fill="x")
        self.rec_btn = self._button(rrow, "Opnemen Tokens", self.start_tokens_recording, "gold")
        self.rec_btn.pack(side="left", padx=(0, 6))
        self.points_btn = self._button(rrow, "Opnemen Points", self.start_points_recording, "ghost")
        self.points_btn.pack(side="left", padx=(0, 6))
        self.points_btn.configure(state="disabled")
        self.transfer_btn = self._button(rrow, "Opnemen Transferlijst (15s)", self.start_transfer_recording, "gold")
        self.transfer_btn.pack(side="left", padx=(0, 6))
        self.stop_rec_btn = self._button(rrow, "Stop opname", self.stop_recording, "danger")
        self.stop_rec_btn.pack(side="left", padx=(0, 6))
        self.stop_rec_btn.configure(state="disabled")
        self._button(rrow, "Start reeks", self.start_replay, "mint").pack(side="left", padx=(0, 6))
        self._button(rrow, "Stop reeks", self.stop_replay, "danger").pack(side="left")
        target_row = ctk.CTkFrame(r_inner, fg_color="transparent")
        target_row.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(target_row, text="Stop bij coins", font=("Segoe UI", 11), text_color=C["muted"]).pack(side="left", padx=(0, 8))
        self.coin_entry = ctk.CTkEntry(target_row, width=140, placeholder_text="bijv. 50000", fg_color=C["inset"], border_color=C["line"])
        self.coin_entry.pack(side="left", padx=(0, 12))
        ctk.CTkLabel(target_row, text="of als de relist-kaarten verkocht zijn. F12 stopt direct.", font=("Segoe UI", 11), text_color=C["muted"]).pack(side="left")
        self.rec_status = StringVar(value="Geen opname. Klik Opnemen, doe de stappen in FUTSimpleTrader, klik Stop.")
        ctk.CTkLabel(r_inner, textvariable=self.rec_status, font=("Segoe UI", 11), text_color=C["muted"], wraplength=980, justify="left").pack(anchor="w", pady=(8, 0))

        log_card = ctk.CTkFrame(shell, fg_color=C["card"], corner_radius=16)
        log_card.pack(fill="both", expand=True, pady=(14, 0))
        l_inner = ctk.CTkFrame(log_card, fg_color="transparent")
        l_inner.pack(fill="both", expand=True, padx=14, pady=12)
        ctk.CTkLabel(l_inner, text="LOG", font=("Segoe UI", 10, "bold"), text_color=C["gold"]).pack(anchor="w", pady=(0, 6))
        self.log_display = ctk.CTkTextbox(
            l_inner, height=140, fg_color=C["inset"], text_color=C["text"],
            font=("Consolas", 11), corner_radius=10, wrap="word",
        )
        self.log_display.pack(fill="both", expand=True)
        self.log_display.configure(state="disabled")

        ctk.CTkLabel(
            shell,
            text="Start in Uit. Kies Tokens of Gallerypoints. Transferlijst-opname is verplicht (max 15s). F12 stopt direct.",
            font=("Segoe UI", 10), text_color=C["muted"],
        ).pack(anchor="w", pady=(10, 0))

        self.refresh_log_display()

    def _button(self, parent, text, command, kind):
        styles = {
            "mint": dict(fg_color=C["mint"], hover_color="#2fb574", text_color=C["mint_ink"]),
            "gold": dict(fg_color=C["gold"], hover_color="#c99a1c", text_color=C["gold_ink"]),
            "danger": dict(fg_color=C["danger"], hover_color="#c43232", text_color="white"),
            "ghost": dict(fg_color=C["ghost"], hover_color="#283632", text_color=C["text"]),
        }
        return ctk.CTkButton(
            parent, text=text, command=command, height=36, corner_radius=10,
            font=("Segoe UI", 12, "bold"), **styles[kind],
        )

    def dialog(self, title, body, confirm="OK", cancel=None):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.configure(fg_color=C["card"])
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()
        result = {"ok": False}
        ctk.CTkLabel(win, text=title.upper(), font=("Segoe UI", 10, "bold"), text_color=C["gold"]).pack(anchor="w", padx=22, pady=(18, 4))
        ctk.CTkLabel(win, text=body, font=("Segoe UI", 13), text_color=C["text"], wraplength=420, justify="left").pack(anchor="w", padx=22, pady=(0, 16))
        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=22, pady=(0, 18))

        def close(ok):
            result["ok"] = ok
            win.destroy()

        if cancel:
            self._button(bar, cancel, lambda: close(False), "ghost").pack(side="right")
        self._button(bar, confirm, lambda: close(True), "mint").pack(side="right", padx=(0, 8))
        win.update_idletasks()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - 460) // 2)
        y = self.winfo_rooty() + 80
        win.geometry(f"460x220+{x}+{y}")
        self.wait_window(win)
        return result["ok"]

    def show_banner(self, text):
        if text:
            self.banner.configure(text="  " + text)
            if not self.banner.winfo_ismapped():
                self.banner.pack(fill="x", pady=(14, 0), before=self.banner.master.pack_slaves()[1])
        elif self.banner.winfo_ismapped():
            self.banner.pack_forget()

    def _paint_mode(self):
        label = "Uit" if self.mode == "UIT" else self.mode.capitalize()
        if self.emergency_stop:
            label = "Uit"
            self.reset_btn.configure(fg_color=C["gold"], text_color=C["gold_ink"], border_color=C["gold"])
            self.show_banner("Noodstop actief. Niets start vanzelf. Druk Reset om verder te gaan in Uit.")
        else:
            self.reset_btn.configure(fg_color=C["ghost"], text_color=C["text"], border_color=C["line"])
            self.show_banner("")
        try:
            self.mode_seg.set(label)
        except Exception:
            pass

    def blocked_by_stop(self):
        if not self.emergency_stop:
            return False
        self.show_banner("Noodstop actief. Druk Reset om opnieuw te starten.")
        self.append_log("Geblokkeerd: eerst Reset na noodstop")
        return True

    def _on_mode_segment(self, value):
        if value == "Test":
            self.set_test_mode()
        elif value == "Aan":
            self.set_aan_mode()
        else:
            self.set_uit_mode()

    def set_test_mode(self):
        if self.blocked_by_stop():
            self.mode_seg.set("Uit")
            return
        self.mode = "TEST"
        self.current_status = "Testmodus. Alleen simulatie, geen aankopen."
        self._paint_mode()
        self.update_status_display()
        self.append_log("Modus: TEST")

    def set_aan_mode(self):
        if self.blocked_by_stop():
            self.mode_seg.set("Uit")
            return
        if not self.dialog(
            "Toestemming",
            "Aan-modus zet nog steeds geen echte aankopen. Alleen voorstellen, logging en opname. Doorgaan?",
            confirm="Toestaan", cancel="Annuleer",
        ):
            self.mode_seg.set("Uit" if self.mode == "UIT" else self.mode.capitalize())
            return
        self.mode = "AAN"
        self.current_status = "Aan. Nog steeds geen automatische aankopen."
        self._paint_mode()
        self.update_status_display()
        self.append_log("Modus: AAN, met toestemming")

    def set_uit_mode(self):
        self.mode = "UIT"
        self.running = False
        self.current_status = "Uit. Geen nieuwe handelingen."
        self._paint_mode()
        self.update_status_display()
        self.append_log("Modus: UIT")

    def reset_after_stop(self):
        if not self.emergency_stop:
            self.show_banner("Reset is niet nodig. De app is niet in noodstop.")
            self.after(2500, lambda: self.show_banner("") if not self.emergency_stop else None)
            return
        self.emergency_stop = False
        self.navigation_enabled = False
        self.running = False
        self.mode = "UIT"
        self.current_status = "Gereset. Staat in Uit."
        self._paint_mode()
        self.update_status_display()
        self.append_log("Reset na noodstop. App staat in Uit.")

    def emergency_stop_action(self):
        if self.recorder and self.recorder.recording:
            self.stop_recording()
        if self.emergency_stop:
            return
        self.emergency_stop = True
        self.mode = "UIT"
        self.running = False
        self.navigation_enabled = False
        self.sim_queue.clear()
        self.current_status = "Noodstop. Wachtrij gewist. Druk Reset om verder te gaan."
        self._paint_mode()
        self.update_status_display()
        self.append_log("NOODSTOP. Niets start vanzelf.")

    def start_hotkey_listener(self):
        if not KEYBOARD_AVAILABLE:
            self.append_log("F12 niet actief. Installeer keyboard met: pip install keyboard")
            return

        def listener():
            while True:
                if keyboard.is_pressed("f12"):
                    self.after(0, self.emergency_stop_action)
                    time.sleep(1)
                time.sleep(0.1)

        threading.Thread(target=listener, daemon=True).start()
        self.append_log("F12 noodstop actief")

    def _on_goal_mode(self, value):
        self.goal_mode = "tokens" if value == "Tokens" else "points"
        if self.goal_mode == "tokens":
            self.goal_hint.set("Tokens: alleen volledige sets of level omhoog (D→S)")
            self.rec_btn.configure(state="normal")
            self.points_btn.configure(state="disabled")
        else:
            self.goal_hint.set("Gallerypoints: mag binnen grade verbeteren (bijv. B hoger, zonder naar A)")
            self.rec_btn.configure(state="disabled")
            self.points_btn.configure(state="normal")
        self.append_log(f"Doel: {value}")

    def start_tokens_recording(self):
        self._start_typed_recording("tokens", "Opname Tokens", "Neem de reeks op voor volledige sets of level omhoog (D tot S).")

    def start_points_recording(self):
        self._start_typed_recording("points", "Opname Gallerypoints", "Neem de reeks op voor punten binnen een grade (bijv. B hoger zonder naar A).")

    def start_transfer_recording(self):
        self._start_typed_recording(
            "transfer", "Opname Transferlijst",
            "Neem op hoe je verkochte spelers van de transferlijst haalt. Maximaal 15 seconden, omdat de lijst max 100 spelers heeft.",
            max_seconds=15,
        )

    def _start_typed_recording(self, kind: str, title: str, body: str, max_seconds: int | None = None):
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan om op te nemen.")
            return
        if not self.recorder:
            self.dialog("Opname", "De opname-module is niet beschikbaar.")
            return
        if not self.dialog(title, body + "\n\nFUTSimpleTrader wordt geopend. Start de opname?", confirm="Start", cancel="Annuleer"):
            return
        self.rec_status.set("FUTSimpleTrader openen...")
        self.update_idletasks()
        opened, open_msg = ensure_fst()
        self.append_log(open_msg)
        if not opened:
            self.dialog("FUTSimpleTrader", open_msg)
            return
        name = f"{kind}_{datetime.now().strftime('%H%M%S')}"
        x, y = self.winfo_rootx(), self.winfo_rooty()
        rect = (x, y, x + self.winfo_width(), y + self.winfo_height())
        ok, msg = self.recorder.start(name, max_seconds=max_seconds, ignore_rect=rect)
        if not ok:
            self.dialog("Opname", msg)
            return
        self._rec_kind = kind
        for b in (self.rec_btn, self.points_btn, self.transfer_btn):
            b.configure(state="disabled")
        self.stop_rec_btn.configure(state="normal")
        self.rec_status.set(f"Opname {kind} loopt" + (f" (max {max_seconds}s)" if max_seconds else "") + ". Klik alleen in FUTSimpleTrader. Klikken in dit venster tellen niet.")
        self.current_status = f"Opname {kind}"
        self.update_status_display()
        self.append_log(msg)
        self._poll_recording()

    def _poll_recording(self):
        if not self.recorder or not self.recorder.recording:
            return
        n = len(self.recorder.steps)
        kind = getattr(self, "_rec_kind", "opname")
        self.rec_status.set(f"Opname {kind} loopt · {n} klikken. Klik Stop opname als de reeks klaar is.")
        self.after(400, self._poll_recording)

    def stop_recording(self):
        if not self.recorder or not self.recorder.recording:
            return
        ok, msg, path = self.recorder.stop()
        kind = getattr(self, "_rec_kind", None)
        for b in (self.rec_btn, self.points_btn, self.transfer_btn):
            b.configure(state="normal")
        if self.goal_mode == "tokens":
            self.points_btn.configure(state="disabled")
        else:
            self.rec_btn.configure(state="disabled")
        self.stop_rec_btn.configure(state="disabled")
        if path and kind:
            rec = self.recorder.load(path)
            self.recordings[kind] = rec
            self.last_recording = rec
            n = len(rec.get("steps", []))
            self.rec_status.set(f"{kind} opgeslagen: {n} stappen.")
            self.append_log(f"{msg} ({kind})")
            if n < 2:
                self.dialog(
                    "Te weinig klikken",
                    f"Er is maar {n} klik bewaard.\n\n"
                    "Klik na Start in FUTSimpleTrader, niet in dit venster. "
                    "De teller onder de knoppen moet oplopen. Daarna Stop opname.",
                )
        else:
            self.rec_status.set(msg)
            self.append_log(msg)

    def show_recording(self):
        rec = self._latest_recording()
        if not rec:
            self.dialog("Opname", "Nog geen opname. Start er een en doe de stappen in FUTSimpleTrader.")
            return
        lines = self.recorder.describe(rec) if self.recorder else []
        body = f"{rec.get('name', 'opname')} · {len(rec.get('steps', []))} stappen\n\n" + "\n".join(lines[:12])
        if len(lines) > 12:
            body += f"\n… en {len(lines) - 12} meer"
        self.dialog("Opgenomen stappen", body)

    def use_recording_as_plan(self):
        rec = self._latest_recording()
        if not rec:
            self.dialog("Opname", "Nog geen opname om als plan te gebruiken.")
            return
        steps = rec.get("steps", [])
        clicks = [s for s in steps if s.get("type") == "click"]
        keys = [s for s in steps if s.get("type") == "key"]
        summary = (
            f"Plan uit opname '{rec.get('name')}': "
            f"{len(clicks)} klikken, {len(keys)} toetsen. "
            "De tool volgt dit als jouw gevraagde reeks. Afspelen vraagt per keer bevestiging."
        )
        self.prop_club.set("Opgenomen reeks")
        self.prop_meta.set(summary)
        self.prop_step.set("\n".join((self.recorder.describe(rec) if self.recorder else [])[:6]))
        self.prop_score.set(f"{len(steps)} stappen")
        self.prop_cost.set("geen aankoop")
        self.plan_index = 0
        self.current_status = f"Plan geladen: {rec.get('name')}"
        self.update_status_display()
        self.append_log(f"Plan geladen uit {rec.get('name')}")
        self._show_plan_step()
        self.dialog(
            "Plan geladen",
            "De reeks staat als plan. Gebruik Volgende stap om per handeling te zien wat je moet doen.\n\n"
            "Toon waar beweegt de muis alleen naar de plek. Er wordt niet geklikt en niets gekocht.",
        )

    def _latest_recording(self):
        if self.last_recording:
            return self.last_recording
        if not self.recorder:
            return None
        files = self.recorder.list_recordings()
        if not files:
            return None
        self.last_recording = self.recorder.load(files[0])
        return self.last_recording

    def _show_plan_step(self):
        rec = self._latest_recording()
        if not rec:
            self.show_banner("Geen plan. Neem eerst op of klik Gebruik als plan.")
            return
        steps = rec.get("steps", [])
        if not steps:
            self.show_banner("Deze opname heeft geen stappen.")
            return
        self.plan_index = max(0, min(self.plan_index, len(steps) - 1))
        step = steps[self.plan_index]
        total = len(steps)
        if step.get("type") == "click":
            action = f"Klik {step.get('button', 'left')} op ({step.get('x')}, {step.get('y')})"
            hint = "Doe deze klik zelf in FUTSimpleTrader. Toon waar wijst alleen de plek aan."
        else:
            action = f"Toets {step.get('key')}"
            hint = "Druk deze toets zelf. De tool typt niets."
        self.prop_club.set(f"Stap {self.plan_index + 1} van {total}")
        self.prop_meta.set(action)
        self.prop_step.set(hint)
        self.prop_score.set(rec.get("name", "plan"))
        self.prop_cost.set("geen aankoop")
        self.current_status = f"Stap {self.plan_index + 1}/{total}: {action}"
        self.update_status_display()
        self.append_log(self.current_status)

    def next_plan_step(self):
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan.")
            return
        rec = self._latest_recording()
        if not rec or not rec.get("steps"):
            self.show_banner("Geen plan. Neem eerst op en klik Gebruik als plan.")
            return
        if self.plan_index < len(rec["steps"]) - 1:
            self.plan_index += 1
        self._show_plan_step()

    def prev_plan_step(self):
        if self.blocked_by_stop():
            return
        rec = self._latest_recording()
        if not rec or not rec.get("steps"):
            return
        if self.plan_index > 0:
            self.plan_index -= 1
        self._show_plan_step()

    def show_where(self):
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan.")
            return
        rec = self._latest_recording()
        if not rec or not rec.get("steps"):
            self.show_banner("Geen plan om aan te wijzen.")
            return
        step = rec["steps"][self.plan_index]
        if step.get("type") != "click":
            self.show_banner("Deze stap is een toets, geen klik. Doe hem zelf.")
            return
        x, y = step.get("x"), step.get("y")
        if not self.dialog(
            "Alleen aanwijzen",
            f"De muis beweegt naar ({x}, {y}). Er wordt niet geklikt.\n\nDoorgaan?",
            confirm="Wijs aan", cancel="Annuleer",
        ):
            return
        try:
            import pyautogui
            pyautogui.FAILSAFE = True
            pyautogui.moveTo(x, y, duration=0.4)
            self.append_log(f"Muis gewezen naar ({x}, {y}). Niet geklikt.")
        except ImportError:
            self.dialog("PyAutoGUI", "Installeer pyautogui voor aanwijzen:\npip install pyautogui\n\nDe stap blijft staan. Klik zelf op die plek.")
        except Exception as e:
            self.append_log(f"Aanwijzen mislukt: {e}")
            self.show_banner("Aanwijzen mislukt. Doe de klik zelf.")

    def make_pattern(self):
        if not self.patterns:
            self.dialog("Patroon", "De patroonmodule is niet beschikbaar.")
            return
        rec = self._latest_recording()
        if not rec:
            self.dialog("Patroon", "Nog geen opname. Neem eerst op wat je wilt dat de tool begrijpt.")
            return
        pattern = self.patterns.from_recording(rec)
        n = len(pattern.get("stappen", []))
        self.rec_status.set(f"Patroon gemaakt: {pattern['naam']} · {n} stappen. Druk Volgende voorstel.")
        self.append_log(f"Patroon gemaakt uit opname: {n} stappen")
        self.dialog(
            "Patroon gemaakt",
            f"De tool heeft jouw reeks van {n} stappen geleerd als patroon.\n\n"
            "Druk Volgende voorstel om de eerste stap te zien. Jij doet de klikken zelf in FUTSimpleTrader.",
        )
        self.show_proposal()

    def start_replay(self):
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Aan om de reeks af te spelen.")
            return
        if self.playing:
            self.show_banner("De reeks loopt al.")
            return
        kind = self.goal_mode
        rec = self.recordings.get(kind)
        transfer = self.recordings.get("transfer")
        if not rec or not rec.get("steps"):
            self.dialog("Start reeks", f"Nog geen opname voor {kind}. Neem die eerst op.")
            return
        if not transfer or not transfer.get("steps"):
            self.dialog("Start reeks", "De transferlijst-opname ontbreekt. Die is verplicht (max 15s) zodat er ruimte blijft op de lijst.")
            return
        if not self.player or not self.player.available:
            self.dialog("Start reeks", "Installeer eerst:\npip install pyautogui pygetwindow")
            return
        target = 0
        try:
            raw = self.coin_entry.get().strip().replace(".", "").replace(",", "")
            if raw:
                target = int(raw)
        except Exception:
            target = 0
        rule = "alleen volledige sets of level omhoog" if kind == "tokens" else "mag binnen grade verbeteren"
        if not self.dialog(
            "Reeks afspelen",
            f"Doel: {kind} ({rule})\n"
            f"De tool speelt de {kind}-opname af en daarna de transferlijst-opname.\n\n"
            f"Stop bij {target or 'geen coin-doel'} coins. F12 stopt direct.\n"
            "Zorg dat FUTSimpleTrader open staat.\n\nDoorgaan?",
            confirm="Start", cancel="Annuleer",
        ):
            return
        self.rec_status.set("FUTSimpleTrader openen...")
        self.update_idletasks()
        opened, open_msg = ensure_fst()
        self.append_log(open_msg)
        if not opened:
            self.dialog("FUTSimpleTrader", open_msg)
            return
        self.playing = True
        self.player.stop_requested = False
        self.current_status = f"Reeks loopt ({kind})"
        self.update_status_display()
        self.append_log(f"Reeks gestart: {kind} + transferlijst")
        threading.Thread(target=self._replay_loop, args=(rec["steps"], transfer["steps"], target), daemon=True).start()

    def stop_replay(self):
        if self.player:
            self.player.stop_requested = True
        self.playing = False
        self.current_status = "Reeks gestopt"
        self.update_status_display()
        self.append_log("Reeks gestopt door gebruiker")

    def _replay_loop(self, steps: list, transfer_steps: list, target: int):
        cycles = 0
        while self.playing and not self.emergency_stop and not (self.player and self.player.stop_requested):
            cycles += 1
            done, msg = self.player.play_once(steps, delay=0.4)
            self.after(0, lambda m=msg, c=cycles: self.append_log(f"Cyclus {c}: {m}"))
            # Na elke cyclus de transferlijst legen (verplichte opname)
            if transfer_steps and self.playing and not self.emergency_stop:
                tdone, tmsg = self.player.play_once(transfer_steps, delay=0.3)
                self.after(0, lambda m=tmsg: self.append_log(f"Transferlijst: {m}"))
            if target:
                coins = self.player.read_coins()
                if coins is not None and coins >= target:
                    self.after(0, lambda: self.append_log(f"Coin-doel bereikt: {coins}"))
                    break
            for _ in range(16):
                if not self.playing or self.emergency_stop or (self.player and self.player.stop_requested):
                    break
                time.sleep(0.5)
        self.playing = False
        self.after(0, lambda: self._finish_replay())

    def _finish_replay(self):
        self.current_status = "Reeks klaar"
        self.update_status_display()
        self.append_log("Reeks afgerond")
        self.show_banner("Reeks gestopt. Controleer FUTSimpleTrader.")

    def show_proposal(self):
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan. In Uit worden geen voorstellen gedaan.")
            return
        if self.patterns and self.patterns.current:
            step = self.patterns.next_step()
            if step:
                self.prop_club.set(f"Stap {step.get('huidig')} van {step.get('van')}")
                self.prop_meta.set(step.get("actie", ""))
                self.prop_step.set(step.get("hint", "Doe deze stap zelf in FUTSimpleTrader."))
                self.prop_score.set(self.patterns.current.get("naam", "patroon"))
                self.prop_cost.set("geen aankoop")
                self.current_status = step.get("actie", "Volgende stap")
                self.update_status_display()
                self.append_log(f"Voorstel uit patroon: {step.get('actie')}")
                return
        proposal = self.proposals.suggest_next(self.tracker)
        self.prop_club.set(proposal["club"])
        self.prop_meta.set(proposal["reden"])
        self.prop_step.set(proposal["volgende_stap"])
        self.prop_cost.set(f"{proposal.get('geschatte_kosten', 0)} coins")
        self.prop_score.set(f"score {proposal.get('priority_score', '-')}")
        self.current_club = proposal["club"]
        self.current_league = proposal["league"]
        self.current_status = proposal["actie"]
        self.update_status_display()
        self.append_log(f"Voorstel: {proposal['club']} (score {proposal.get('priority_score', '-')})")
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan. In Uit worden geen voorstellen gedaan.")
            return
        proposal = self.proposals.suggest_next(self.tracker)
        self.prop_club.set(proposal["club"])
        self.prop_meta.set(proposal["reden"])
        self.prop_step.set(proposal["volgende_stap"])
        self.prop_cost.set(f"{proposal.get('geschatte_kosten', 0)} coins")
        self.prop_score.set(f"score {proposal.get('priority_score', '-')}")
        self.current_club = proposal["club"]
        self.current_league = proposal["league"]
        self.current_status = proposal["actie"]
        self.update_status_display()
        self.append_log(f"Voorstel: {proposal['club']} (score {proposal.get('priority_score', '-')})")

    def analyze_screenshot(self):
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan om een screenshot te lezen.")
            return
        if not self.recognizer:
            self.dialog("Herkenning", "De herkenningsmodule is niet beschikbaar.")
            return
        path = filedialog.askopenfilename(
            title="Kies screenshot van de Recommendations-lijst",
            filetypes=[("Afbeeldingen", "*.png *.jpg *.jpeg *.bmp"), ("Alle bestanden", "*.*")],
        )
        if not path:
            return
        result = self.recognizer.analyze_screenshot(path)
        if result.get("sets"):
            self.proposals.update_from_ocr(result["sets"])
        names = ", ".join(s.get("name", "?") for s in result.get("sets", [])[:4]) or "geen"
        self.current_status = f"Screenshot: {result.get('status')} · {names}"
        self.update_status_display()
        self.append_log(f"Screenshot {result.get('status')}: {len(result.get('sets', []))} sets")
        note = result.get("note") or ""
        self.dialog("Screenshot", f"Status: {result.get('status')}\nSets: {len(result.get('sets', []))}\n{names}\n\n{note}".strip())

    def toggle_navigation(self):
        if self.blocked_by_stop():
            return
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan.")
            return
        if not self.navigation_enabled:
            if not self.dialog(
                "Navigatie",
                "Dit koopt niets. Je krijgt alleen de stappen in FUTSimpleTrader. Inschakelen?",
                confirm="Inschakelen", cancel="Annuleer",
            ):
                return
            self.navigation_enabled = True
            self.prop_step.set(
                "1. Open Gallery Solver\n"
                "2. Recommendations, sorteer op Biggest gain\n"
                "3. Open de voorgestelde set\n"
                "4. Kies de goedkoopste kaart\n"
                "5. Relist at cost, en bevestig zelf"
            )
            self.append_log("Navigatie-assistent aan. Alleen begeleiding.")
        else:
            self.navigation_enabled = False
            self.append_log("Navigatie-assistent uit")
        self.current_status = "Navigatie " + ("aan" if self.navigation_enabled else "uit")
        self.update_status_display()

    def simulate_next(self):
        if self.mode == "UIT":
            self.show_banner("Zet eerst Test of Aan om te simuleren.")
            return
        if self.blocked_by_stop():
            return
        entry = self.sim_queue.pop(0) if self.sim_queue else self.generate_sim_entry()
        entry["datum_tijd"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry["status_handeling"] = "gesimuleerd - " + entry.get("status_handeling", "test")
        if self.logger.log(entry):
            self.tracker.mark_player(entry["spelersnaam"], entry["club"], entry["clubset_voltooid"] == "ja")
            self.tracker.add_points(int(entry.get("puntenwinst", 0) or 0), 0)
            self.current_club = entry["club"]
            self.current_league = entry["league"]
            self.current_player = entry["spelersnaam"]
            self.current_status = f"Gesimuleerd: {entry['spelersnaam']}"
            self.update_status_display()
            self.append_log(f"{entry['spelersnaam']} · {entry['club']} · +{entry['puntenwinst']}")
        else:
            self.append_log("Duplicaat overgeslagen")

    def generate_sim_entry(self):
        return {
            "spelersnaam": "Test Speler", "club": "Test Club", "league": "Test League",
            "aankoopprijs": 1000, "gekocht_of_geselecteerd": "geselecteerd",
            "punten_voor": 5000, "punten_na": 5200, "puntenwinst": 200,
            "clubset_voltooid": "nee", "leagueset_voltooid": "nee",
            "alleen_puntenverbetering": "ja", "nog_ontbrekende_spelers": 5,
            "status_handeling": "simulatie generiek",
        }

    def open_manual_entry(self):
        win = ctk.CTkToplevel(self)
        win.title("Handmatig loggen")
        win.configure(fg_color=C["card"])
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()
        ctk.CTkLabel(win, text="HANDMATIGE REGEL", font=("Segoe UI", 10, "bold"), text_color=C["gold"]).pack(anchor="w", padx=20, pady=(16, 8))
        fields = ["spelersnaam", "club", "league", "aankoopprijs", "puntenwinst", "nog_ontbrekende_spelers"]
        entries = {}
        for field in fields:
            ctk.CTkLabel(win, text=field, font=("Segoe UI", 10), text_color=C["muted"]).pack(anchor="w", padx=20)
            e = ctk.CTkEntry(win, width=360, fg_color=C["inset"], text_color=C["text"], border_color=C["line"])
            e.pack(padx=20, pady=(0, 8))
            entries[field] = e

        def save_manual():
            entry = {f: entries[f].get() for f in fields}
            entry["datum_tijd"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            entry["gekocht_of_geselecteerd"] = "handmatig"
            entry["punten_voor"] = "0"
            entry["punten_na"] = entry["puntenwinst"]
            entry["clubset_voltooid"] = "onbekend"
            entry["leagueset_voltooid"] = "onbekend"
            entry["alleen_puntenverbetering"] = "onbekend"
            entry["status_handeling"] = "handmatig ingevoerd"
            if self.logger.log(entry):
                self.append_log(f"Handmatig: {entry['spelersnaam']}")
                win.destroy()
            else:
                self.append_log("Duplicaat, niet opgeslagen")

        self._button(win, "Opslaan", save_manual, "mint").pack(anchor="e", padx=20, pady=(4, 16))

    def show_progress(self):
        s = self.tracker.get_summary()
        self.dialog(
            "Voortgang",
            f"Voltooide sets: {s['completed_sets']}\n"
            f"Verwerkte spelers: {s['processed_players']}\n"
            f"Tokens: {s['total_tokens']}\n"
            f"Laatste update: {s['last_update'] or 'nooit'}",
        )

    def open_log(self):
        try:
            os.startfile(LOG_FILE)
        except Exception:
            self.dialog("Logboek", f"Het bestand staat hier:\n{LOG_FILE}")

    def update_status_display(self):
        self.status_text.set(self.current_status)
        self.club_var.set(self.current_club)
        self.league_var.set(self.current_league)
        self.player_var.set(self.current_player)

    def append_log(self, text):
        self.log_display.configure(state="normal")
        self.log_display.insert("end", f"{datetime.now().strftime('%H:%M:%S')}   {text}\n")
        self.log_display.see("end")
        self.log_display.configure(state="disabled")

    def refresh_log_display(self):
        if not LOG_FILE.exists():
            return
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.read().strip().splitlines()
        self.log_display.configure(state="normal")
        self.log_display.delete("1.0", "end")
        self.log_display.insert("end", "\n".join(lines[-24:]))
        self.log_display.see("end")
        self.log_display.configure(state="disabled")

    def on_close(self):
        if self.recorder and self.recorder.recording:
            self.recorder.stop()
        self.tracker.save()
        self.destroy()


if __name__ == "__main__":
    FSTAutoTool().mainloop()
