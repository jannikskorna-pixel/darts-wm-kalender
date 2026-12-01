# Darts-WM – Kalender der deutschen Spieler

Abonnierbarer Kalender (ICS) mit allen Spielen deutscher Spieler bei der PDC-Darts-WM.
Ein GitHub-Actions-Job liest alle 20 Minuten den Wikipedia-Artikel zur WM aus und
aktualisiert `docs/darts-wm.ics`: neue Paarungen kommen dazu, nach dem Spiel steht das
Ergebnis im Titel (✅/❌) und die Averages in der Beschreibung.

- Uhrzeiten sind geschätzt (Session-Beginn + Position des Matches in der Session).
- Für die nächste WM nichts ändern: das Skript wählt das WM-Jahr selbst
  (ab Juli das Folgejahr, weil das Finale im Januar ist).

Lokal testen:

```bash
python3 darts_ics.py --jahr 2027 --aus docs/darts-wm.ics
```
