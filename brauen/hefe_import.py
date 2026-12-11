"""Hefedaten übernehmen, die von braureka.de (Hefe-Detailansicht) kopiert wurden."""
from __future__ import annotations

import re

from . import daten

# Braureka-Beschriftung → Spalte in data/katalog/hefe.tsv
FELDER = {"ID": "braureka_id", "Name": "voller_name", "Typ": "typ", "Form": "form", "Labor": "labor",
          "Produktnummer": "produktnummer", "Link": "link", "Herkunft": "herkunft", "Temperatur": "temp_bereich",
          "Ausflockung": "ausflockung", "EVG": "evg", "Geeignet für": "geeignet_fuer",
          "Ersatzsorten": "ersatzsorten", "Beschreibung": "beschreibung_de"}
SPALTEN = ["name", "aliase", "gruppe", "temp", "typ", "form", "labor", "produktnummer", "voller_name", "herkunft",
           "temp_bereich", "evg", "ausflockung", "geeignet_fuer", "ersatzsorten", "link", "braureka_id",
           "beschreibung_de", "beschreibung_en"]


def lese(text: str) -> list[dict]:
    """Ein oder mehrere Blöcke 'Beschriftung' / 'Wert' (je eigene Zeile oder 'Beschriftung: Wert')."""
    bloecke, akt, feld = [], {}, None
    for zeile in text.splitlines():
        z = zeile.strip()
        if not z:
            continue
        kopf, _, rest = z.partition(":")
        if z in FELDER or (rest and kopf.strip() in FELDER):
            name = z if z in FELDER else kopf.strip()
            if name == "ID" and akt:
                bloecke.append(akt)
                akt = {}
            feld = FELDER[name]
            if rest.strip() and z not in FELDER:
                akt[feld] = rest.strip()
        elif feld:
            akt[feld] = f"{akt[feld]} {z}" if feld in akt else z
    if akt:
        bloecke.append(akt)
    for b in bloecke:
        for k in ("form", "ausflockung"):
            if b.get(k):
                b[k] = b[k].lower()
        if b.get("temp_bereich"):
            b["temp_bereich"] = re.sub(r"\s*-\s*", "–", b["temp_bereich"]).replace(" ", "")
        if b.get("evg"):
            b["evg"] = re.sub(r"\s*-\s*", "–", b["evg"]).replace("%", "").strip()
        if str(b.get("braureka_id", "")).isdigit():
            b["braureka_id"] = int(b["braureka_id"])
    return bloecke


def uebernehmen(bloecke: list[dict]) -> list[str]:
    """Fügt die Daten in den Hefekatalog ein (vorhandene Sorte wird ergänzt, eigene Felder bleiben)."""
    pfad = daten.DATA / "katalog" / "hefe.tsv"
    katalog = daten.katalog("hefe")
    meldungen = []
    for b in bloecke:
        treffer = None
        for suchname in filter(None, [b.get("produktnummer"), b.get("voller_name")]):
            if k := daten.finde_im_katalog("hefe", suchname):
                treffer = next(e for e in katalog if e["name"] == k["name"])
                break
        if treffer:
            treffer.update({k: v for k, v in b.items() if v not in (None, "")})
            aliase = treffer.get("aliase") or []
            if b.get("voller_name") and not daten.gleicher_name(b["voller_name"], treffer["name"]) \
                    and b["voller_name"] not in aliase:
                treffer["aliase"] = [*aliase, b["voller_name"]]
            meldungen.append(f"ergänzt: {treffer['name']}")
        else:
            neu = {"name": b.get("produktnummer") or b.get("voller_name"), **b}
            if b.get("voller_name") and b["voller_name"] != neu["name"]:
                neu["aliase"] = [b["voller_name"]]
            katalog.append(neu)
            meldungen.append(f"neu: {neu['name']} – bitte 'gruppe' und 'temp' eintragen")
    sortiert = [{k: e.get(k) for k in [*SPALTEN, *[x for x in e if x not in SPALTEN]]} for e in katalog]
    daten.speichere_tsv(pfad, sortiert)
    return meldungen
