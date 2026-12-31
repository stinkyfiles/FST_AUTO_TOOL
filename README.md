# FST AUTO TOOL - Lokale Windows versie 1.3

## Wat is dit?
Een veilige lokale Windows-applicatie die je helpt bij het bijhouden en voorstellen van acties voor de FUT Gallery via FUTSimpleTrader.
Deze versie is functioneel voor **simulatie, logging, voortgangstracking en opname van jouw handelingen**.
Er worden **geen echte aankopen** gedaan. Alles start in Uit.

## Analyse van de video
Uit de aangeleverde video (28s) blijkt de herhaalde workflow:
1. Open Gallery Solver in FUTSimpleTrader (overlay rechts).
2. Bekijk Recommendations (tokens en score).
3. Ga naar "See all" / Recommendations lijst, sorteer op Biggest gain / Best value.
4. Selecteer een set (bijv. Orlando City Soccer Club).
5. Bekijk Planner: collected, missing, lineup.
6. Selecteer een ontbrekende kaart (bijv. Adrián Marín).
7. Open Buy gallery cards dialoog.
8. Kies "Relist at cost" (betaal alleen 5% tax, kaart wordt direct terug gelist).
9. Bevestig aankoop. Collected stijgt, missing daalt.
10. Herhaal voor volgende aanbevelingen.

FUTSimpleTrader doet al veel: ranking, planning, batch buy + relist. De handmatige stappen zijn selectie en navigatie.

## Vijf oplossingsmethoden
1. **Python + PyAutoGUI + OpenCV**: Schermherkenning en muisklikken. Krachtig maar risico op detectie/captcha.
2. **AutoHotkey**: Snelle macro's voor Windows-handelingen. Beperkt voor dynamische UI.
3. **OCR-assistent (screenshots)**: Analyseert scherm met Tesseract. Veilig, maar traag en foutgevoelig.
4. **Combinatie bestaande FUTSimpleTrader + lokale administratie**: Gebruik de tool voor acties, deze app voor tracking/voorstellen. Veiligst.
5. **Windows-dashboard met selectie**: Kiest volgende set en begeleidt toegestane stappen. Goede balans.

**Gekozen architectuur**: Methode 4 + 5. Een Python CustomTkinter dashboard (FST AUTO TOOL) dat lokale voortgang bijhoudt, logt, simuleert, voorstellen doet en jouw handelingen in FUTSimpleTrader kan opnemen. Geen omzeiling van beveiliging.

## Wat automatisch werkt (v1.3)
- GUI bedieningspaneel (Uit / Test / Aan / Noodstop + Reset)
- F12 noodstop (na installatie keyboard package)
- **Opname**: klik Opnemen, doe de stappen in FUTSimpleTrader, klik Stop. De tool slaat klikken, toetsen en een klein screenshot per klik op in `data/recordings`. Daarna: Toon stappen of Gebruik als plan.
- Automatisch logboek als overzichtelijke teksttabel (gallery_log.txt) – direct openen in Kladblok
- Voortgang opslaan (JSON) en laden na herstart
- Simulatie van handelingen (geen echte aankopen)
- **Volgende voorstel** met dynamische prioriteit (meer sets, rekening houdend met wat je al hebt gedaan)
- **Screenshot-herkenning** van de Recommendations-lijst (kies een afbeelding; gebruikt OCR als Pillow + pytesseract + Tesseract geïnstalleerd zijn, anders voorbeelddata)
- **Optionele navigatie-assistent** (alleen na expliciete toestemming; geeft stapsgewijze begeleiding, geen automatische aankopen)
- Handmatige log-invoer
- Duplicaatpreventie
- Statusweergave
- Donker, modern thema (CustomTkinter, ronde kaarten, goud/mint)

## Wat nog bevestiging / handmatig vereist
- Echte aankopen in FUTSimpleTrader (gebruik de bestaande "Buy & relist" knop)
- Selectie van welke set/kaart (voorstellen komen later)
- Navigatie in de web app (veilig houden)
- Verificatie van daadwerkelijke status na aankoop

## Installatie op Windows
1. Installeer Python 3.10+ van python.org (vink "Add to PATH" aan).
2. Open Command Prompt of PowerShell.
3. Ga naar de map `FST_AUTO_TOOL`.
4. Voer uit:
   ```
   pip install -r requirements.txt
   ```
   (customtkinter is verplicht voor de interface. keyboard is optioneel voor F12. pynput is nodig voor de opname.)
5. Start met:
   ```
   python main.py
   ```
   Of maak een snelkoppeling / .bat bestand:
   ```
   @echo off
   python main.py
   pause
   ```

## Testprocedure
1. Start de app → bevestig dat modus Uit is en de titel FST AUTO TOOL is.
2. Klik Test.
3. Klik "Simuleer" meerdere keren → controleer log en status.
4. Klik "Voortgang" → zie verwerkte spelers.
5. Klik "Logboek" → gallery_log.txt opent in Kladblok.
6. Druk op **Noodstop** (of F12). De app stopt. De **Reset**-knop wordt goud.
7. Druk **Reset**. De app staat weer in Uit.
8. Voorstellen verschijnen in het paneel links.
9. Opname: zet Test, klik **Opnemen**, doe de stappen in FUTSimpleTrader, klik **Stop opname**.
10. Klik **Gebruik als plan**, daarna **Volgende stap** om per handeling te zien wat je moet doen.
11. **Toon waar** beweegt de muis alleen naar de plek. Er wordt niet geklikt. Installeer daarvoor `pip install pyautogui`.

## Uitbreiding later
- Screenshot-herkenning van Recommendations.
- Voorstellen van volgende beste set op basis van lokale data.
- Optionele PyAutoGUI voor navigatie (alleen na expliciete toestemming, met delays).
- Koppeling met FUTSimpleTrader dashboard indien beschikbaar.

**Belangrijk**: Gebruik alleen de officiële FUTSimpleTrader functies. Automatiseer geen captcha's of limieten. Deze assistent ondersteunt administratie en simulatie.
