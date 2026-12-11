"""Kommandozeile: python -m brauen <befehl> …"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import daten, lager


def _rezept_import(a):
    from .mmum import importiere
    for datei in a.dateien:
        r = importiere(datei)
        ziel = daten.REZEPTE / f"{daten.slug(r['name'])}.yaml"
        daten.speichere(ziel, r, kopf=f"Importiert aus {Path(datei).name} – Originalrezept, nicht von Hand ändern.")
        print(f"✓ {ziel.relative_to(daten.WURZEL)}")
        for x in r["annahmen"]:
            print(f"  Annahme: {x}")


def _anpassen(a):
    from .anpassen import anpassen
    r = daten.lade(daten.rezept_pfad(a.rezept))
    neu = anpassen(r, liter=a.liter, ersatz_uebernehmen=a.ersatz_uebernehmen)
    ziel = daten.REZEPTE / "angepasst" / f"{daten.slug(r['name'])}.yaml"
    daten.speichere(ziel, neu, kopf=f"An Anlage/Lager angepasst am {date.today():%d.%m.%Y}. "
                                    "Neu erzeugen mit: python -m brauen anpassen …")
    print(f"✓ {ziel.relative_to(daten.WURZEL)}\n")
    for z in neu["aenderungen"]:
        print(f"  • {z}")
    k = neu["berechnet"]
    print(f"\n  Ergebnis: {neu['ausschlag_l']:g} L, {neu['stammwuerze']:g} °P, {k['ibu']:g} IBU"
          + (f", {k['ebc']:g} EBC" if k.get("ebc") else "")
          + (f", {k['alkohol']:g} % Alk." if k.get("alkohol") else ""))
    if neu["ersatzvorschlaege"]:
        print("\n  Ersatzvorschläge (übernehmen mit --ersatz-uebernehmen):")
        for e in neu["ersatzvorschlaege"]:
            print(f"    {e['fuer']} ({e['menge']:g} {e['einheit']}) → {', '.join(e['ersatz'])}")
    if neu.get("hefe_reserve"):
        print(f"\n  ⚠ {lager.reserve_text(neu['hefe_reserve'])}")
    if neu["fehlmengen"]:
        print("\n  Fehlt im Lager:")
        for f in neu["fehlmengen"]:
            print(f"    {f['art']:9} {f['name']}: {f['menge']:g} {f['einheit']}")


def _brauen(a):
    from .bier import anlegen
    pfad = daten.rezept_pfad(a.rezept)
    if "angepasst" not in str(pfad):
        kandidat = daten.REZEPTE / "angepasst" / pfad.name
        if not kandidat.exists():
            sys.exit(f"Erst anpassen: python -m brauen anpassen {a.rezept}")
        pfad = kandidat
    ziel, bier, protokoll = anlegen(pfad, date.fromisoformat(a.datum), ausfuehren=a.ja)
    print(f"{'✓' if a.ja else 'Vorschau:'} {ziel.relative_to(daten.WURZEL)} (Sud {bier['sud']:02d})")
    for z in protokoll:
        print(f"  {z}")
    if not a.ja:
        print("\nNichts gespeichert. Mit --ja anlegen und abbuchen.")


def _lager(a):
    for art in lager.ARTEN:
        eintraege = daten.lager(art)
        print(f"\n{art.upper()} ({len(eintraege)})")
        for e in eintraege:
            name = e[lager.NAMENSFELD[art]]
            menge = e.get(lager.MENGENFELD[art])
            einheit = e.get("einheit", lager.EINHEIT.get(art, ""))
            extra = f"  α {e['alpha']} %" if e.get("alpha") else ""
            if d := lager.mhd_datum(e.get("mhd")):
                extra += f"  MHD {d:%d.%m.%Y}"
                extra += {"abgelaufen": "  ⚠ ABGELAUFEN", "bald": "  ⚠ läuft bald ab"}.get(lager.mhd_status(e), "")
                if art == "hefe" and lager.mhd_status(e) == "abgelaufen":
                    andere = [x for x in eintraege if x is not e and lager.mhd_status(x) != "abgelaufen"]
                    p = lager.hefe_reserve(e["name"], e.get("packungen") or 1, [e, *andere])
                    frisch = [x for x in (p or {}).get("reserve", [])]
                    extra += f" – Reserve: {', '.join(frisch)}" if frisch else " – KEINE Reserve"
            elif art == "hefe":
                extra += "  MHD ?"
            print(f"  {name:28} {menge if menge is not None else '?':>8} {einheit}{extra}")


def _hefe_import(a):
    import sys
    from .hefe_import import lese, uebernehmen
    text = sys.stdin.read() if a.datei == "-" else Path(a.datei).read_text(encoding="utf-8")
    bloecke = lese(text)
    if not bloecke:
        raise SystemExit("Keine Braureka-Daten erkannt (erwartet: ID, Name, Typ, Form, Labor, …)")
    for m in uebernehmen(bloecke):
        print(f"✓ {m}")


def _inventur(a):
    from .inventur import erzeuge_pdf
    if falsch := [x for x in a.arten if x not in lager.ARTEN]:
        raise SystemExit(f"Unbekannt: {', '.join(falsch)} – erlaubt: {', '.join(lager.ARTEN)}")
    print(f"✓ {erzeuge_pdf(a.arten or list(lager.ARTEN))}")


def einkaufsliste() -> list[str]:
    """Fehlmengen aller geplanten Biere mit Rezept, in Braureihenfolge."""
    from .bier import alle, rezept_von
    bestaende = {a: daten.lager(a) for a in lager.ARTEN}
    fehlt = []
    for _, b in sorted(alle(), key=lambda x: str(x[1].get("braudatum"))):
        if b.get("status") != "geplant" or not (r := rezept_von(b)):
            continue
        if r.get("hefe") and (p := lager.hefe_reserve(r["hefe"], r.get("hefe_packungen", 1), bestaende["hefe"],
                                                       date.fromisoformat(str(b["braudatum"])))) \
                and not p["reserve"]:
            gruppe = f", Gruppe {p['gruppe']}" if p.get("gruppe") else ""
            fehlt.append(f"hefe: Reserve für {r['hefe']}{gruppe} – abgelaufen: {', '.join(p['abgelaufen'])}"
                         f"  ({b['name']}, {b['braudatum']})")
        bestaende, prot = lager.abbuchen(lager.bedarf(r), bestaende)
        fehlt += [f"{z.removeprefix('FEHLT ')}  ({b['name']}, {b['braudatum']})" for z in prot if z.startswith("FEHLT")]
    return fehlt


def _einkauf(a):
    liste = einkaufsliste()
    print("\n".join(liste) if liste else "Für alle geplanten Biere ist genug im Lager.")


def _banderole(a):
    from .banderole import dateiname, erzeuge_pdf
    from .bier import lade
    _, b = lade(a.bier)
    ziel = daten.AUSGABE / f"{dateiname(b)}.pdf"
    erzeuge_pdf(b, ziel, a.anzahl, a.ml)
    print(f"✓ {ziel}")


def _protokoll(a):
    from .protokoll import erzeuge_pdf
    ziel = erzeuge_pdf(a.ziel)
    print(f"✓ {ziel}")


def _ods_import(a):
    from . import ods_import
    biere = ods_import.brauplan(Path(a.brauplan))
    for p in ods_import.schreibe_biere(biere, a.ueberschreiben):
        print(f"✓ {p.relative_to(daten.WURZEL)}")
    if a.einkaufsliste:
        neu = ods_import.einkaufsliste(Path(a.einkaufsliste))
        for art, liste in neu.items():
            if liste and (a.ueberschreiben or not daten.lager(art)):
                daten.speichere_lager(art, liste)
                print(f"✓ {daten.datei('lager', art).relative_to(daten.WURZEL)} ({len(liste)} Einträge)")


def _seite(a):
    from .seite import erzeuge
    erzeuge()
    print("✓ docs/ erzeugt – ansehen mit: mkdocs serve -a 0.0.0.0:8000")


def main(argv=None):
    p = argparse.ArgumentParser(prog="brauen", description="NUMB33R5 Hausbrauerei")
    sub = p.add_subparsers(dest="befehl", required=True)

    s = sub.add_parser("import", help="MMuM-JSON als Rezept übernehmen")
    s.add_argument("dateien", nargs="+")
    s.set_defaults(f=_rezept_import)

    s = sub.add_parser("anpassen", help="Rezept an Anlage und Lager anpassen")
    s.add_argument("rezept")
    s.add_argument("--liter", type=float)
    s.add_argument("--ersatz-uebernehmen", action="store_true")
    s.set_defaults(f=_anpassen)

    s = sub.add_parser("brauen", help="Bier aus angepasstem Rezept anlegen und Zutaten abbuchen")
    s.add_argument("rezept")
    s.add_argument("--datum", required=True, help="JJJJ-MM-TT")
    s.add_argument("--ja", action="store_true", help="wirklich speichern und abbuchen")
    s.set_defaults(f=_brauen)

    sub.add_parser("lager", help="Lagerbestand anzeigen").set_defaults(f=_lager)
    s = sub.add_parser("hefe-import", help="Von braureka.de kopierte Hefedaten in den Katalog übernehmen")
    s.add_argument("datei", help="Textdatei, oder - für Einfügen (Ende mit Strg+D)")
    s.set_defaults(f=_hefe_import)

    s = sub.add_parser("inventur", help="Inventurliste zum Ausdrucken (Standard: alle Arten)")
    s.add_argument("arten", nargs="*", metavar="ART",
                   help="malz, hopfen, hefe, sonstiges")
    s.set_defaults(f=_inventur)
    sub.add_parser("einkauf", help="Einkaufsliste für geplante Biere").set_defaults(f=_einkauf)

    s = sub.add_parser("banderole", help="Banderolen-PDF für ein Bier")
    s.add_argument("bier")
    s.add_argument("--anzahl", type=int, help="Anzahl Banderolen (Standard: Flaschen laut Messwerten)")
    s.add_argument("--ml", type=int, help="Füllmenge")
    s.set_defaults(f=_banderole)

    s = sub.add_parser("protokoll", help="Brauprotokoll zum Ausdrucken (Bier oder Rezept)")
    s.add_argument("ziel")
    s.set_defaults(f=_protokoll)

    s = sub.add_parser("ods-import", help="Brauplan-ODS und Einkaufsliste übernehmen")
    s.add_argument("brauplan")
    s.add_argument("--einkaufsliste")
    s.add_argument("--ueberschreiben", action="store_true")
    s.set_defaults(f=_ods_import)

    sub.add_parser("seite", help="Markdown für die GitHub Page erzeugen").set_defaults(f=_seite)

    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
