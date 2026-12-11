"""Inventurliste zum Ausdrucken (HTML → PDF mit WeasyPrint)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from . import daten, lager

# Spalten je Art: (Überschrift, Feld oder None für leer, Breite in mm)
SPALTEN = {
    "hefe": [("Hefe", "name", 38), ("Form", "form", 15), ("Bestand", "packungen", 15), ("Ist", None, 13),
             ("Netto", "netto", 17), ("MHD", "mhd", 22), ("MHD Ist", None, 22), ("Charge / Notiz", None, 0)],
    "malz": [("Malz", "name", 50), ("Bestand kg", "kg", 18), ("Ist kg", None, 18), ("EBC", "ebc", 12),
             ("Bio", "bio", 10), ("MHD", "mhd", 22), ("MHD Ist", None, 22), ("Notiz", None, 0)],
    "hopfen": [("Sorte", "sorte", 40), ("Bestand g", "g", 16), ("Ist g", None, 16), ("Alpha %", "alpha", 15),
               ("Alpha Ist", None, 15), ("Form", "form", 14), ("Ernte", "erntejahr", 14), ("Notiz", None, 0)],
    "sonstiges": [("Zutat", "name", 56), ("Bestand", "menge", 18), ("Einheit", "einheit", 14), ("Ist", None, 18),
                  ("MHD", "mhd", 22), ("MHD Ist", None, 22), ("Notiz", None, 0)],
}
TITEL = {"hefe": "Hefe", "malz": "Malz", "hopfen": "Hopfen", "sonstiges": "Sonstiges"}
LEERZEILEN = 8


def _wert(art: str, e: dict, feld: str) -> str:
    v = e.get(feld)
    if feld == "form" and not v and (k := daten.finde_im_katalog("hefe", e.get("name", ""))):
        v = k.get("form")
    if feld == "mhd":
        d = lager.mhd_datum(v)
        v = d.strftime("%d.%m.%Y") if d else ""
    if feld == "bio":
        v = "✓" if v else ""
    if isinstance(v, float):
        v = f"{v:g}".replace(".", ",")
    return "" if v is None else str(v)


def html(arten: list[str]) -> str:
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "vorlagen"), autoescape=True,
                      undefined=StrictUndefined)
    abschnitte = []
    for art in arten:
        eintraege = sorted(daten.lager(art), key=lambda e: str(e[lager.NAMENSFELD[art]]).lower())
        zeilen = [[_wert(art, e, f) if f else "" for _, f, _ in SPALTEN[art]] for e in eintraege]
        abschnitte.append({"titel": TITEL[art], "datei": str(daten.datei("lager", art).relative_to(daten.WURZEL)),
                           "spalten": [(t, b) for t, _, b in SPALTEN[art]], "zeilen": zeilen,
                           "leer": LEERZEILEN})
    return env.get_template("inventur.html").render(abschnitte=abschnitte, heute=date.today().strftime("%d.%m.%Y"))


def erzeuge_pdf(arten: list[str]) -> Path:
    from weasyprint import HTML
    name = "_".join(arten) if len(arten) < len(lager.ARTEN) else "alles"
    ziel = daten.AUSGABE / f"{date.today():%y%m%d}_Inventur_{name}.pdf"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html(arten)).write_pdf(ziel)
    return ziel
