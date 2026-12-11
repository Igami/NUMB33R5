"""Zutatendepot: Bestand abfragen, Bedarf eines Rezepts, abbuchen."""
from __future__ import annotations

import calendar
import copy
import math
import re
from datetime import date, timedelta

from . import daten

ARTEN = ("malz", "hopfen", "hefe", "sonstiges")
NAMENSFELD = {"malz": "name", "hopfen": "sorte", "hefe": "name", "sonstiges": "name"}
MENGENFELD = {"malz": "kg", "hopfen": "g", "hefe": "packungen", "sonstiges": "menge"}
EINHEIT = {"malz": "kg", "hopfen": "g", "hefe": "Pck."}

_UMRECHNUNG = {"g": ("g", 1), "kg": ("g", 1000), "mg": ("g", 0.001), "ml": ("ml", 1), "l": ("ml", 1000),
               "stk": ("stk", 1), "stück": ("stk", 1), "x": ("stk", 1), "": ("stk", 1)}


def basis(menge: float, einheit: str) -> tuple[float, str]:
    e, f = _UMRECHNUNG.get((einheit or "").lower(), (einheit, 1))
    return menge * f, e


def eintraege(art: str, name: str, bestand: list[dict] | None = None) -> list[dict]:
    bestand = daten.lager(art) if bestand is None else bestand
    katalog_art = art if art != "sonstiges" else None
    return [e for e in bestand if daten.gleicher_name(e[NAMENSFELD[art]], name, katalog_art)]


def verfuegbar(art: str, name: str, einheit: str | None = None, bestand: list[dict] | None = None) -> float:
    summe = 0.0
    for e in eintraege(art, name, bestand):
        menge = e.get(MENGENFELD[art]) or 0
        if art == "sonstiges":
            m, eb = basis(menge, e.get("einheit", ""))
            ziel = basis(1, einheit or e.get("einheit", ""))[1]
            if eb != ziel:
                continue
            menge = m
        summe += menge
    return summe


def alpha(sorte: str, bestand: list[dict] | None = None) -> float | None:
    """Mengengewichtetes Alpha der Lagerbestände einer Sorte."""
    es = [e for e in eintraege("hopfen", sorte, bestand) if e.get("alpha") and e.get("g")]
    if not es:
        return None
    return round(sum(e["alpha"] * e["g"] for e in es) / sum(e["g"] for e in es), 1)


def hefe_packungen(liter: float, anlage: dict) -> int:
    return max(1, math.ceil(liter / anlage.get("hefe_liter_pro_packung", 23)))


def bedarf(rezept: dict) -> list[dict]:
    """Alle Zutaten eines (angepassten) Rezepts, zusammengefasst je Sorte.
    Mengen: Malz kg, Hopfen g, Hefe Packungen, Sonstiges in Basiseinheit (g/ml/stk)."""
    liste: list[dict] = []

    def add(art, name, menge, einheit):
        for x in liste:
            if x["art"] == art and x["einheit"] == einheit and daten.gleicher_name(
                    x["name"], name, art if art != "sonstiges" else None):
                x["menge"] += menge
                return
        liste.append({"art": art, "name": name, "menge": menge, "einheit": einheit})

    for m in rezept.get("malze", []):
        add("malz", m["name"], m["kg"], "kg")
    for h in rezept.get("hopfen", []) + rezept.get("stopfhopfen", []):
        add("hopfen", h["sorte"], h["g"], "g")
    if rezept.get("hefe"):
        add("hefe", rezept["hefe"], rezept.get("hefe_packungen", 1), "Pck.")
    for s in rezept.get("sonstiges", []):
        m, e = basis(s["menge"], s.get("einheit", ""))
        add("sonstiges", s["name"], m, e)
    for x in liste:
        x["menge"] = round(x["menge"], 3)
    return liste


def pruefe(bedarfsliste: list[dict], bestaende: dict | None = None) -> list[dict]:
    """Ergänzt je Position 'vorhanden' und 'fehlt'."""
    bestaende = bestaende or {a: daten.lager(a) for a in ARTEN}
    out = []
    for x in bedarfsliste:
        vorhanden = verfuegbar(x["art"], x["name"], x["einheit"], bestaende[x["art"]])
        out.append({**x, "vorhanden": round(vorhanden, 3), "fehlt": round(max(0.0, x["menge"] - vorhanden), 3)})
    return out


BALD_TAGE = 60


def mhd_datum(wert) -> date | None:
    """MHD als Datum. Erlaubt: 2027-03-31, 2027-03, 03/2027, 03.2027, 31.03.2027 (Monat → Monatsende)."""
    if wert in (None, ""):
        return None
    if isinstance(wert, date):
        return wert
    s = str(wert).strip()
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s):
        j, mo, t = map(int, m.groups())
    elif m := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", s):
        t, mo, j = map(int, m.groups())
    elif m := re.fullmatch(r"(\d{4})-(\d{1,2})", s):
        j, mo = map(int, m.groups())
        t = None
    elif m := re.fullmatch(r"(\d{1,2})[./](\d{2,4})", s):
        mo, j = map(int, m.groups())
        t = None
    else:
        raise ValueError(f"MHD '{s}' nicht lesbar (z. B. 2027-03-31 oder 03/2027)")
    j += 2000 if j < 100 else 0
    return date(j, mo, t or calendar.monthrange(j, mo)[1])


def mhd_status(e: dict, heute: date | None = None) -> str | None:
    """'abgelaufen', 'bald' (innerhalb BALD_TAGE) oder None."""
    d = mhd_datum(e.get("mhd"))
    if not d:
        return None
    heute = heute or date.today()
    if d < heute:
        return "abgelaufen"
    if d <= heute + timedelta(days=BALD_TAGE):
        return "bald"
    return None


def _sortierschluessel(e: dict):
    d = mhd_datum(e.get("mhd"))
    return (d.isoformat() if d else "9999", str(e.get("erntejahr") or "9999"))


# ---------------------------------------------------------------- Hefe-Reserve
def _abgelaufen(e: dict, datum: date) -> bool:
    d = mhd_datum(e.get("mhd"))
    return bool(d and d < datum)


def _beschreibe(e: dict) -> str:
    d = mhd_datum(e.get("mhd"))
    return f"{e['name']} (MHD {d:%m/%Y})" if d else e["name"]


def reserve_kandidaten(name: str) -> list[str]:
    """Sortennamen, die als Reserve für eine Hefe taugen: ersatz.yaml, dann gleiche Katalog-Gruppe."""
    namen = []
    for original, liste in (daten.lade(daten.DATA / "ersatz.yaml", {}).get("hefe") or {}).items():
        if daten.gleicher_name(original, name, "hefe"):
            namen += list(liste)
    k = daten.finde_im_katalog("hefe", name)
    if k and k.get("gruppe"):
        namen += [e["name"] for e in daten.katalog("hefe") if e.get("gruppe") == k["gruppe"] and e["name"] != k["name"]]
    return namen


def hefe_reserve(name: str, packungen: float, bestand: list[dict], datum: date | None = None) -> dict | None:
    """Prüft, ob für die Hefe eines Suds eine abgelaufene Packung verwendet würde (ältestes MHD zuerst).
    Dann: frische Reserve im Lager? Rückgabe None, wenn keine abgelaufene Packung im Spiel ist."""
    datum = datum or date.today()
    rest, benutzt, uebrig = packungen, [], []
    for e in sorted(eintraege("hefe", name, bestand), key=_sortierschluessel):
        n = min(e.get("packungen") or 0, rest)
        rest -= n
        if n > 0:
            benutzt.append(e)
        if (e.get("packungen") or 0) - n > 0:
            uebrig.append(e)
    abgelaufen = [e for e in benutzt if _abgelaufen(e, datum)]
    if not abgelaufen:
        return None
    reserve = [e for e in uebrig if not _abgelaufen(e, datum)]
    for kandidat in reserve_kandidaten(name):
        reserve += [e for e in eintraege("hefe", kandidat, bestand)
                    if (e.get("packungen") or 0) > 0 and not _abgelaufen(e, datum) and e not in reserve]
    k = daten.finde_im_katalog("hefe", name) or {}
    return {"hefe": name, "gruppe": k.get("gruppe"), "abgelaufen": [_beschreibe(e) for e in abgelaufen],
            "reserve": [_beschreibe(e) for e in reserve]}


def reserve_text(pruefung: dict) -> str:
    alt = ", ".join(pruefung["abgelaufen"])
    if pruefung["reserve"]:
        return f"Hefe abgelaufen: {alt} – Reserve im Lager: {', '.join(pruefung['reserve'])}"
    gruppe = f" (Gruppe {pruefung['gruppe']})" if pruefung.get("gruppe") else ""
    return f"Hefe abgelaufen: {alt} – KEINE Reserve im Lager, Ersatz{gruppe} kaufen"


def abbuchen(bedarfsliste: list[dict], bestaende: dict | None = None) -> tuple[dict, list[str]]:
    """Zieht den Bedarf vom Bestand ab (ältestes MHD/Erntejahr zuerst).
    Gibt neue Bestände und Protokollzeilen zurück; Bestände werden nicht gespeichert."""
    bestaende = copy.deepcopy(bestaende or {a: daten.lager(a) for a in ARTEN})
    protokoll = []
    for x in bedarfsliste:
        art, rest = x["art"], x["menge"]
        feld = MENGENFELD[art]
        for e in sorted(eintraege(art, x["name"], bestaende[art]), key=_sortierschluessel):
            if rest <= 0:
                break
            if art == "sonstiges":
                vorrat, eb = basis(e.get(feld) or 0, e.get("einheit", ""))
                if eb != x["einheit"]:
                    continue
                faktor = basis(1, e.get("einheit", ""))[0]
            else:
                vorrat, faktor = e.get(feld) or 0, 1
            nehmen = min(vorrat, rest)
            e[feld] = round((vorrat - nehmen) / faktor, 3)
            rest -= nehmen
            protokoll.append(f"{art}: {e[NAMENSFELD[art]]} −{nehmen:g} {x['einheit']} (Rest {e[feld]:g})")
        if rest > 1e-9:
            protokoll.append(f"FEHLT {art}: {x['name']} {rest:g} {x['einheit']}")
    for art in ARTEN:
        bestaende[art] = [e for e in bestaende[art] if (e.get(MENGENFELD[art]) or 0) > 0 or e.get("behalten")]
    return bestaende, protokoll
