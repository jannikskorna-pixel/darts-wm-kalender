#!/usr/bin/env python3
"""Erzeugt eine ICS-Datei mit allen Spielen deutscher Spieler bei der PDC-Darts-WM.

Quelle: der Wikipedia-Artikel "<Jahr> PDC World Darts Championship" (Rohtext).
Der Artikel wird während der WM laufend mit Spielplan und Ergebnissen gefüllt.
Jeder Lauf erzeugt die Datei komplett neu; die UIDs bleiben pro Match gleich,
dadurch aktualisieren Kalender-Abos bestehende Termine statt Dubletten anzulegen.

Aufruf:  python3 darts_ics.py [--jahr 2027] [--quelle datei.wiki] [--aus pfad.ics]
"""
import argparse
import datetime as dt
import re
import sys
import urllib.parse
import urllib.request

LAND = "GER"
TITEL_PREFIX = "🎯"
# Geschätzte Matchdauer je Runde (Minuten) – nur für die ungefähre Uhrzeit im Kalender.
MATCH_MINUTEN = {"1": 50, "2": 50, "3": 65, "4": 65, "QF": 90, "SF": 110, "F": 150}
RUNDEN_NAME = {"1": "1. Runde", "2": "2. Runde", "3": "3. Runde", "4": "Achtelfinale",
               "QF": "Viertelfinale", "SF": "Halbfinale", "F": "Finale"}
MONATE = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August",
     "September", "October", "November", "December"], start=1)}


def lade_wikitext(jahr: int) -> str:
    titel = f"{jahr} PDC World Darts Championship"
    url = ("https://en.wikipedia.org/w/index.php?action=raw&title="
           + urllib.parse.quote(titel.replace(" ", "_")))
    req = urllib.request.Request(url, headers={"User-Agent": "darts-wm-ics/1.0 (private calendar feed)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def bereinige(zelle: str) -> str:
    """Wiki-Markup aus einer Tabellenzelle entfernen."""
    z = zelle.strip()
    # Zellattribute wie  style="..." |  oder  rowspan=4|  abschneiden
    m = re.match(r'^(?:[a-z\-]+\s*=\s*("[^"]*"|[^|\s]+)\s*)+\|(?!\|)(.*)$', z)
    if m:
        z = m.group(2)
    z = re.sub(r"\{\{dart score\|(\d+)\|(\d+)\}\}", r"\1–\2", z)
    z = re.sub(r"\{\{(?:#invoke:DartsRankings\|)?PDCFlag\|([^|}]*)[^}]*\}\}", r"\1", z)
    z = re.sub(r"\{\{flagathlete\|(.*?)\|[A-Z]{3}\}\}", r"\1", z)
    z = re.sub(r"\{\{n/a\}\}|\{\{[^}]*\}\}", "", z)
    z = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", z)
    z = re.sub(r"<[^>]+>", "", z)
    z = z.replace("'''", "").replace("''", "")
    return z.strip()


def deutsche_spieler(wiki: str) -> set[str]:
    namen = set()
    for m in re.finditer(r"\{\{flagathlete\|(.*?)\|" + LAND + r"\}\}", wiki):
        namen.add(bereinige("{{flagathlete|" + m.group(1) + "|" + LAND + "}}"))
    return {n for n in namen if n}


def spieler_und_average(zelle: str) -> tuple[str, str | None, bool]:
    gewonnen = "'''" in zelle
    text = bereinige(zelle)
    m = re.match(r"^(.*?)\s+(\d{2,3}\.\d{2})$", text)
    if m:
        return m.group(1).strip(), m.group(2), gewonnen
    return text, None, gewonnen


def parse_spielplan(wiki: str, start_jahr: int) -> list[dict]:
    teil = wiki.split("==Schedule==", 1)
    if len(teil) < 2:
        teil = re.split(r"==\s*Schedule\s*==", wiki, maxsplit=1)
    if len(teil) < 2:
        return []
    abschnitt = re.split(r"\n==[^=]", teil[1], maxsplit=1)[0]

    spiele, datum, session, runde, session_pos = [], None, None, None, 0
    for zeile in abschnitt.splitlines():
        m = re.search(r"title=\s*\w+day,\s*(\d{1,2})\s+(\w+)(?:\s+(\d{4}))?", zeile)
        if m and "hidden begin" in zeile:
            monat = MONATE[m.group(2)]
            jahr = int(m.group(3)) if m.group(3) else (start_jahr if monat >= 7 else start_jahr + 1)
            datum = dt.date(jahr, monat, int(m.group(1)))
            continue
        m = re.search(r"(Afternoon|Evening|Morning)\s+session\s*\((\d{1,2}):(\d{2})", zeile)
        if m:
            session = (m.group(1), int(m.group(2)), int(m.group(3)))
            session_pos = 0
            continue
        if not zeile.startswith("|") or "||" not in zeile or datum is None or session is None:
            continue
        zellen = zeile[1:].split("||")
        nr = bereinige(zellen[0])
        if not nr.isdigit():
            continue
        rest = zellen[1:]
        kandidat = bereinige(rest[0]) if rest else ""
        if kandidat in RUNDEN_NAME:
            runde = kandidat
            rest = rest[1:]
        if len(rest) < 3:
            continue
        p1, avg1, sieg1 = spieler_und_average(rest[0])
        score = bereinige(rest[1])
        p2, avg2, sieg2 = spieler_und_average(rest[2])
        start_utc = dt.datetime(datum.year, datum.month, datum.day, session[1], session[2],
                                tzinfo=dt.timezone.utc)
        dauer = MATCH_MINUTEN.get(runde or "1", 60)
        spiele.append({
            "nr": int(nr), "runde": runde, "p1": p1, "p2": p2, "avg1": avg1, "avg2": avg2,
            "sieg1": sieg1, "sieg2": sieg2, "score": score if re.match(r"^\d+–\d+$", score) else "",
            "session_start": start_utc, "pos": session_pos,
            "start": start_utc + dt.timedelta(minutes=dauer * session_pos),
            "dauer": dauer, "session": session[0],
        })
        session_pos += 1
    # Matches pro Session zählen (für "Match x von y")
    pro_session = {}
    for s in spiele:
        pro_session[s["session_start"]] = pro_session.get(s["session_start"], 0) + 1
    for s in spiele:
        s["session_anzahl"] = pro_session[s["session_start"]]
    return spiele


def ics_text(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def falte(zeile: str) -> str:
    """ICS-Zeilen nach 75 Oktetts umbrechen (RFC 5545)."""
    roh = zeile.encode("utf-8")
    if len(roh) <= 75:
        return zeile
    teile, aktuell = [], b""
    for ch in zeile:
        b = ch.encode("utf-8")
        if len(aktuell) + len(b) > (75 if not teile else 74):
            teile.append(aktuell.decode("utf-8"))
            aktuell = b""
        aktuell += b
    teile.append(aktuell.decode("utf-8"))
    return "\r\n ".join(teile)


def baue_ics(spiele: list[dict], deutsche: set[str], jahr: int) -> str:
    jetzt = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    z = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//darts-wm-ics//DE", "CALSCALE:GREGORIAN",
         "METHOD:PUBLISH", f"X-WR-CALNAME:Darts-WM {jahr} – Deutsche Spieler",
         "X-WR-TIMEZONE:Europe/Berlin", "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
         "X-PUBLISHED-TTL:PT1H"]
    for s in spiele:
        de1, de2 = s["p1"] in deutsche, s["p2"] in deutsche
        if not (de1 or de2):
            continue
        runde = RUNDEN_NAME.get(s["runde"] or "", "WM-Spiel")
        gegner_offen = not s["p1"] or not s["p2"]
        p1 = s["p1"] or "offen"
        p2 = s["p2"] or "offen"
        if s["score"]:
            a, b = s["score"].split("–")
            de_sieg = (de1 and s["sieg1"]) or (de2 and s["sieg2"])
            symbol = "✅" if de_sieg else "❌"
            titel = f"{symbol} {p1} {a}:{b} {p2} ({runde})"
        else:
            titel = f"{TITEL_PREFIX} {p1} – {p2} ({runde})"
        lokal = s["session_start"].astimezone(dt.timezone(dt.timedelta(hours=1)))
        beschreibung = [
            f"{runde}, Match {s['nr']} der WM",
            f"Session-Beginn: {lokal:%H:%M} Uhr (MEZ), Match {s['pos'] + 1} von {s['session_anzahl']} der Session",
            "Uhrzeit des Matches ist geschätzt – je nach Länge der vorherigen Spiele früher oder später.",
        ]
        if s["avg1"] or s["avg2"]:
            beschreibung.append(f"Averages: {p1} {s['avg1'] or '–'} | {p2} {s['avg2'] or '–'}")
        if gegner_offen:
            beschreibung.append("Gegner steht noch nicht fest.")
        ende = s["start"] + dt.timedelta(minutes=s["dauer"])
        z += ["BEGIN:VEVENT",
              f"UID:darts-wm-{jahr}-match-{s['nr']:03d}@darts-wm-ics",
              f"DTSTAMP:{jetzt}",
              f"LAST-MODIFIED:{jetzt}",
              f"DTSTART:{s['start']:%Y%m%dT%H%M%SZ}",
              f"DTEND:{ende:%Y%m%dT%H%M%SZ}",
              falte("SUMMARY:" + ics_text(titel)),
              falte("DESCRIPTION:" + ics_text("\n".join(beschreibung))),
              "LOCATION:Alexandra Palace\\, London",
              "END:VEVENT"]
    z.append("END:VCALENDAR")
    return "\r\n".join(z) + "\r\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    heute = dt.date.today()
    ap.add_argument("--jahr", type=int, default=heute.year + 1 if heute.month >= 7 else heute.year,
                    help="WM-Jahr laut Wikipedia-Titel (Finale im Januar), z. B. 2027")
    ap.add_argument("--quelle", help="lokale Wikitext-Datei statt Download")
    ap.add_argument("--aus", default="docs/darts-wm.ics")
    args = ap.parse_args()

    wiki = open(args.quelle, encoding="utf-8").read() if args.quelle else lade_wikitext(args.jahr)
    deutsche = deutsche_spieler(wiki)
    spiele = parse_spielplan(wiki, args.jahr - 1)
    ics = baue_ics(spiele, deutsche, args.jahr)
    anzahl = ics.count("BEGIN:VEVENT")
    if not deutsche:
        print("Keine deutschen Spieler gefunden – Datei wird nicht überschrieben.", file=sys.stderr)
        return 1
    def ohne_zeitstempel(text: str) -> list[str]:
        return [l for l in text.split("\r\n") if not l.startswith(("DTSTAMP:", "LAST-MODIFIED:"))]

    try:
        alt = open(args.aus, encoding="utf-8", newline="").read()
    except FileNotFoundError:
        alt = ""
    if ohne_zeitstempel(alt) == ohne_zeitstempel(ics):
        print("Keine inhaltliche Änderung – Datei bleibt unverändert.")
        return 0
    with open(args.aus, "w", encoding="utf-8", newline="") as f:
        f.write(ics)
    print(f"{len(deutsche)} deutsche Spieler: {', '.join(sorted(deutsche))}")
    print(f"{len(spiele)} Matches im Spielplan, davon {anzahl} mit deutscher Beteiligung -> {args.aus}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
