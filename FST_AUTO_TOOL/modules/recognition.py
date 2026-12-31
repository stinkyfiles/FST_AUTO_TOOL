"""
Herkenningsmodule voor FUT Gallery Solver screenshots.
Ondersteunt optionele OCR (pytesseract + Pillow). Valt terug op simulatie als libraries ontbreken.
"""

from pathlib import Path

try:
    from PIL import Image
    import pytesseract
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False

class ScreenRecognizer:
    def __init__(self):
        self.last_analysis = None
        self.ocr_available = OCR_AVAILABLE
    
    def analyze_screenshot(self, image_path: str) -> dict:
        path = Path(image_path)
        if not path.exists():
            return {"error": "Bestand niet gevonden", "status": "failed", "sets": []}
        
        if not self.ocr_available:
            return self._fallback_analysis(path)
        
        try:
            img = Image.open(path)
            text = pytesseract.image_to_string(img, lang="eng")
            sets = self._extract_sets_from_text(text)
            tokens = self._extract_tokens(text)
            return {
                "status": "ocr",
                "sets": sets,
                "tokens_now": tokens.get("now"),
                "tokens_reachable": tokens.get("reachable"),
                "raw_text_preview": text[:300],
                "note": "OCR-resultaat. Controleer handmatig op fouten."
            }
        except Exception as e:
            return {
                "status": "ocr_failed",
                "error": str(e),
                "sets": [],
                "note": "OCR mislukt. Gebruik fallback of controleer Tesseract-installatie."
            }
    
    def _fallback_analysis(self, path: Path) -> dict:
        return {
            "status": "simulated",
            "sets": [
                {"name": "Orlando City Soccer Club", "league": "MLS", "gain": 604, "cost": 450},
                {"name": "FC Augsburg", "league": "Bundesliga", "gain": 320, "cost": 350},
                {"name": "Liverpool", "league": "Premier League", "gain": 1200, "cost": 8500},
            ],
            "tokens_now": 6629,
            "tokens_reachable": 7233,
            "note": "OCR niet beschikbaar. Dit is een voorbeeldlijst. Installeer pytesseract + Pillow voor echte herkenning."
        }
    
    def _extract_sets_from_text(self, text: str) -> list:
        # Eenvoudige heuristiek: zoek bekende club-achtige regels
        known = [
            "Orlando City", "Liverpool", "FC Augsburg", "New York Red Bulls",
            "Sporting CP", "Al Fayha", "Al Khulood", "Atlante FC", "Club Necaxa"
        ]
        found = []
        lower = text.lower()
        for name in known:
            if name.lower() in lower:
                found.append({"name": name, "league": "onbekend", "gain": 0, "cost": 0})
        return found or [{"name": "Geen sets herkend", "league": "-", "gain": 0, "cost": 0}]
    
    def _extract_tokens(self, text: str) -> dict:
        # Zoek getallen die op tokens lijken
        import re
        numbers = re.findall(r"\d{3,}", text.replace(".", "").replace(",", ""))
        if len(numbers) >= 2:
            return {"now": int(numbers[0]), "reachable": int(numbers[1])}
        return {"now": None, "reachable": None}
    
    def detect_buy_dialog(self, image_path: str) -> bool:
        if not self.ocr_available:
            return False
        try:
            text = pytesseract.image_to_string(Image.open(image_path)).lower()
            return "buy gallery" in text or "relist at cost" in text or "buy 1 cards" in text
        except Exception:
            return False
