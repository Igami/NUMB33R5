"""Einmalige Übernahme: 'Brauplan 2026.ods' → data/biere, 'Einkaufsliste 2026.md' → data/lager."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime
from pathlib import Path

from . import daten

T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
TX = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def ods_zeilen(pfad: Path) -> list[list[str]]:
    with zipfile.ZipFile(pfad) as z:
        wurzel = ET.fromstring(z.read("content.xml"))
    tabelle = next(wurzel.iter(T + "table"))
    zeilen = []
    for row in tabelle.iter(T + "table-row"):
        zellen = []
        for c in row:
            n = min(int(c.get(T + "number-columns-repeated", "1")), 50)
            text = "\n".join("".join(p.itertext()) for p in c.findall(TX + "p"))
            zellen += [text.strip()] * n
        while zellen and not zellen[-1]:
            zellen.pop()
        zeilen.append(zellen)
    return zeilen


def _hopfenliste(text: str) -> list[str]:
    return [h.strip() for h in re.split(r"[/,\n]", text or "") if h.strip()]


def brauplan(pfad: Path, heute: date | None = None) -> list[dict]:
    heute = heute or date.today()
    zeilen = ods_zeilen(pfad)
    kopf = [k.lower() for k in zeilen[0]]
    biere = []
    for z in zeilen[1:]:
        z = z + [""] * (len(kopf) - len(z))
        d = dict(zip(kopf, z))
        if not d.get("name"):
            continue
        datum = datetime.strptime(d["brautag"], "%d.%m.%y").date() if d.get("brautag") else None
        status = "idee" if datum is None else ("gebraut" if datum < heute else "geplant")
        biere.append({
            "name": d["name"], "sorte": d.get("sorte", ""), "status": status,
            "braudatum": datum.isoformat() if datum else None,
            "sud": None, "rezept": None,
            "hefe": d.get("hefe", ""), "gaertemperatur": d.get("t_gär", ""),
            "anlass": d.get("anlass", ""),
            "hopfen_geplant": {"vorderwuerze": _hopfenliste(d.get("vorderwürze")),
                               "aroma": _hopfenliste(d.get("aromahopfen")),
                               "stopfen": _hopfenliste(d.get("stopfhopfen"))},
            "notizen": f"Aus {Path(pfad).name} übernommen – Sud-Nr., Messwerte und Rezept ergänzen.",
        })
    return biere


def schreibe_biere(biere: list[dict], ueberschreiben: bool = False) -> list[Path]:
    from .bier import bier_vorlage
    pfade = []
    for b in biere:
        prefix = b["braudatum"] or "idee"
        pfad = daten.DATA / "biere" / f"{prefix}-{daten.slug(b['name'])}.yaml"
        if pfad.exists() and not ueberschreiben:
            continue
        daten.speichere(pfad, bier_vorlage(**b))
        pfade.append(pfad)
    return pfade


_ZEILE = re.compile(r"^\s*(Hefe|Hopfen|Sonstiges|Malz)\s+(.+?)(?:\s+(\d+(?:[.,]\d+)?)\s*(kg|g|x)?)?\s*$")


def einkaufsliste(pfad: Path) -> dict[str, list[dict]]:
    lager: dict[str, list[dict]] = {"malz": [], "hopfen": [], "hefe": [], "sonstiges": []}
    for zeile in Path(pfad).read_text(encoding="utf-8").splitlines():
        m = _ZEILE.match(zeile)
        if not m:
            continue
        art, name, menge, einheit = m.groups()
        if art == "Hefe" and menge and einheit != "x":   # "Wyeast 1007" ist ein Name, keine Menge
            name, menge, einheit = f"{name} {menge}", None, None
        menge = float(menge.replace(",", ".")) if menge else None
        if art == "Hefe":
            lager["hefe"].append({"name": name, "packungen": int(menge or 1)})
        elif art == "Hopfen":
            k = daten.finde_im_katalog("hopfen", name)
            lager["hopfen"].append({"sorte": k["name"] if k else name, "g": menge or 0,
                                    "alpha": None, "form": "Pellets", "erntejahr": None})
        elif art == "Malz":
            lager["malz"].append({"name": name, "kg": (menge or 0) / (1000 if einheit == "g" else 1)})
        else:
            if einheit == "x" or menge is None:
                lager["sonstiges"].append({"name": name, "menge": menge or 1, "einheit": "Stk"})
            else:
                lager["sonstiges"].append({"name": name, "menge": menge, "einheit": einheit or "g"})
    return lager
