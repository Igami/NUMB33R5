"""Gebraute Biere: Vorlage, Anlegen aus Rezept, abgeleitete Werte."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from . import berechnung as b
from . import daten, lager

STATUS = ("idee", "geplant", "gebraut", "abgefuellt", "getrunken", "vernichtet")


def messwerte_vorlage() -> dict:
    """Ist-Werte – gleiche Felder und Reihenfolge wie im Brauprotokoll."""
    return {
        "hauptguss_l": None, "hauptguss_c": None, "maische_ph": None,
        "rasten": [],                       # [{c: 63, beginn: "10:15", jod: "normal"}]
        "nachguss_l": None, "nachguss_c": None,
        "vorderwuerze_p": None, "pfannevoll_l": None, "pfannevoll_p": None,
        "ausschlag_l": None, "stammwuerze": None, "anstell_c": None, "anstellzeit": None,
        "hefe_charge": None,
        "gaerung": [],                      # [{datum: 2026-12-07, c: 16, plato: 9.5, notiz: ""}]
        "restextrakt": None,
        "abfuelldatum": None, "abfuell_l": None, "zucker_g": None,
        "flaschen": [],                     # [{ml: 330, anzahl: 40}]
    }


def bier_vorlage(name: str, sorte: str = "", status: str = "geplant", braudatum=None, sud=None,
                 rezept=None, hefe="", gaertemperatur="", anlass="", notizen="", **weitere) -> dict:
    d = {"name": name, "sorte": sorte, "status": status, "braudatum": braudatum, "sud": sud,
         "nummer": None, "rezept": rezept, "hefe": hefe, "gaertemperatur": gaertemperatur,
         "anlass": anlass}
    d.update(weitere)
    d["messwerte"] = messwerte_vorlage()
    # Banderole: leere Felder werden aus Rezept/Messwerten berechnet
    d["banderole"] = {"name": None, "sorte": None, "zutaten": None, "inspiriert": None,
                      "ibu": None, "alkohol": None, "stammwuerze": None}
    d["notizen"] = notizen
    return d


def lade(name_oder_pfad: str) -> tuple[Path, dict]:
    pfad = daten.bier_pfad(name_oder_pfad)
    return pfad, daten.lade(pfad)


def alle() -> list[tuple[Path, dict]]:
    return [(p, daten.lade(p)) for p in daten.bier_pfade()]


def naechste_sud_nr(jahr: int) -> int:
    nummern = [d.get("sud") or 0 for _, d in alle()
               if str(d.get("braudatum") or "").startswith(str(jahr)) and d.get("sud")]
    return max(nummern, default=0) + 1


def rezept_von(bier: dict) -> dict | None:
    if not bier.get("rezept"):
        return None
    p = daten.WURZEL / bier["rezept"]
    return daten.lade(p) if p.exists() else None


def werte(bier: dict) -> dict:
    """Etikettenwerte: gemessen vor Rezept."""
    r = rezept_von(bier) or {}
    m = bier.get("messwerte") or {}
    stw = m.get("stammwuerze") or r.get("stammwuerze")
    rest = m.get("restextrakt") if m.get("restextrakt") is not None else r.get("restextrakt")
    alk = b.alkohol_vol(stw, rest) if (stw and rest is not None) else (r.get("berechnet") or {}).get(
        "alkohol", r.get("alkohol"))
    ibu = (r.get("berechnet") or {}).get("ibu", r.get("ibu"))
    bd = bier.get("banderole") or {}
    stw = bd.get("stammwuerze") or stw
    alk = bd.get("alkohol") if bd.get("alkohol") is not None else alk
    ibu = bd.get("ibu") if bd.get("ibu") is not None else ibu
    return {"stammwuerze": stw, "restextrakt": rest, "alkohol": alk, "ibu": ibu,
            "liter": m.get("abfuell_l") or m.get("ausschlag_l") or r.get("ausschlag_l")}


def anlegen(rezept_pfad: Path, braudatum: date, ausfuehren: bool = False) -> tuple[Path, dict, list[str]]:
    """Bier aus angepasstem Rezept anlegen und Zutaten abbuchen."""
    r = daten.lade(rezept_pfad)
    sud = naechste_sud_nr(braudatum.year)
    rel = str(Path(rezept_pfad).resolve().relative_to(daten.WURZEL))
    bier = bier_vorlage(r["name"], r.get("sorte", ""), "geplant", braudatum.isoformat(), sud, rel,
                        r.get("hefe", ""), r.get("gaertemperatur", ""))
    pfad = daten.DATA / "biere" / f"{braudatum.isoformat()}-{daten.slug(r['name'])}.yaml"
    if r.get("hefe") and (p := lager.hefe_reserve(r["hefe"], r.get("hefe_packungen", 1), daten.lager("hefe"),
                                                   braudatum)):
        bier["notizen"] = (bier.get("notizen") or "") + lager.reserve_text(p)
    neu, protokoll = lager.abbuchen(lager.bedarf(r))
    if r.get("hefe") and p:
        protokoll.insert(0, "⚠ " + lager.reserve_text(p))
    if ausfuehren:
        if pfad.exists():
            raise FileExistsError(f"{pfad} existiert bereits")
        daten.speichere(pfad, bier)
        for art in lager.ARTEN:
            daten.speichere_lager(art, neu[art])
    return pfad, bier, protokoll
