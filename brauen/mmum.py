"""Import von Rezepten aus maischemalzundmehr.de (JSON-Export 1.x und 2.0)."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from . import berechnung as b
from .daten import finde_im_katalog

TYPEN = {"standard": "kochen", "vorderwuerze": "vorderwuerze", "vorderwürze": "vorderwuerze",
         "whirlpool": "whirlpool", "": "kochen"}


def _t(x):
    return html.unescape(x).strip() if isinstance(x, str) else x


def _zahl(x, standard=None):
    if x in (None, ""):
        return standard
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return standard


def _kg(menge, einheit):
    m = _zahl(menge, 0.0)
    return m / 1000 if (einheit or "kg").lower() == "g" else m


def _nummeriert(d: dict, muster: str) -> list[int]:
    """Indizes von Feldern wie 'Malz1', 'Hopfen_3_Sorte' (Exportformat 1.x)."""
    return sorted({int(m.group(1)) for k in d if (m := re.fullmatch(muster, k))})


def _v1_listen(d: dict) -> dict:
    """Wandelt die flachen Felder aus Export 1.x in Listen wie in 2.0 um."""
    if "Malze" in d:
        return d
    d = dict(d)
    d["Malze"] = [{"Name": d[f"Malz{i}"], "Menge": d.get(f"Malz{i}_Menge"),
                   "Einheit": d.get(f"Malz{i}_Einheit", "kg")}
                  for i in _nummeriert(d, r"Malz(\d+)") if d.get(f"Malz{i}")]
    d["Rasten"] = [{"Temperatur": d.get(f"Infusion_Rasttemperatur{i}"), "Zeit": d.get(f"Infusion_Rastzeit{i}")}
                   for i in _nummeriert(d, r"Infusion_Rasttemperatur(\d+)")]
    d["Hauptguss"] = d.get("Infusion_Hauptguss", d.get("Hauptguss"))
    d["Einmaischtemperatur"] = d.get("Infusion_Einmaischtemperatur", d.get("Einmaischtemperatur"))
    hopfen = []
    for i in _nummeriert(d, r"Hopfen_VWH_(\d+)_Sorte"):
        hopfen.append({"Sorte": d[f"Hopfen_VWH_{i}_Sorte"], "Menge": d.get(f"Hopfen_VWH_{i}_Menge"),
                       "Alpha": d.get(f"Hopfen_VWH_{i}_alpha"), "Zeit": d.get("Kochzeit_Wuerze"),
                       "Typ": "Vorderwuerze"})
    for i in _nummeriert(d, r"Hopfen_(\d+)_Sorte"):
        zeit = d.get(f"Hopfen_{i}_Kochzeit")
        hopfen.append({"Sorte": d[f"Hopfen_{i}_Sorte"], "Menge": d.get(f"Hopfen_{i}_Menge"),
                       "Alpha": d.get(f"Hopfen_{i}_alpha"),
                       "Zeit": 0 if str(zeit).lower() == "whirlpool" else zeit,
                       "Typ": "Whirlpool" if str(zeit).lower() == "whirlpool" else "Standard"})
    d["Hopfenkochen"] = hopfen
    d["Stopfhopfen"] = [{"Sorte": d[f"Stopfhopfen_{i}_Sorte"], "Menge": d.get(f"Stopfhopfen_{i}_Menge")}
                        for i in _nummeriert(d, r"Stopfhopfen_(\d+)_Sorte")]
    d["Gewuerze_etc"] = [{"Name": d[f"WeitereZutat_Wuerze_{i}_Name"],
                          "Menge": d.get(f"WeitereZutat_Wuerze_{i}_Menge"),
                          "Einheit": d.get(f"WeitereZutat_Wuerze_{i}_Einheit"),
                          "Kochzeit": d.get(f"WeitereZutat_Wuerze_{i}_Kochzeit")}
                         for i in _nummeriert(d, r"WeitereZutat_Wuerze_(\d+)_Name")]
    d["WeitereZutatGaerung"] = [{"Name": d[f"WeitereZutat_Gaerung_{i}_Name"],
                                 "Menge": d.get(f"WeitereZutat_Gaerung_{i}_Menge"),
                                 "Einheit": d.get(f"WeitereZutat_Gaerung_{i}_Einheit")}
                                for i in _nummeriert(d, r"WeitereZutat_Gaerung_(\d+)_Name")]
    return d


def importiere(pfad: Path | str) -> dict:
    roh = json.loads(Path(pfad).read_text(encoding="utf-8-sig"))
    d = _v1_listen(roh)
    annahmen: list[str] = []

    malze = [{"name": _t(m["Name"]), "kg": round(_kg(m.get("Menge"), m.get("Einheit")), 3)}
             for m in d.get("Malze", []) if m.get("Name")]

    kochzeit = _zahl(d.get("Kochzeit_Wuerze"), 60)
    hopfen = []
    for h in d.get("Hopfenkochen", []):
        typ = TYPEN.get(_t(h.get("Typ", "")).lower(), "kochen")
        gabe = {"sorte": _t(h["Sorte"]), "g": _zahl(h.get("Menge"), 0), "alpha": _zahl(h.get("Alpha")),
                "typ": typ}
        gabe["min"] = kochzeit if typ == "vorderwuerze" else _zahl(h.get("Zeit"), 0)
        hopfen.append(gabe)

    stopf = [{"sorte": _t(h["Sorte"]), "g": _zahl(h.get("Menge"), 0)} for h in d.get("Stopfhopfen", [])]
    sonstiges = [{"name": _t(z["Name"]), "menge": _zahl(z.get("Menge"), 0), "einheit": _t(z.get("Einheit", "g")),
                  "zeitpunkt": "kochen", "min": _zahl(z.get("Kochzeit"), 0)}
                 for z in d.get("Gewuerze_etc", [])]
    for z in d.get("WeitereZutatGaerung", []):
        name = _t(z["Name"])
        if (z.get("Einheit") or "g") == "g" and finde_im_katalog("hopfen", name):
            stopf.append({"sorte": name, "g": _zahl(z.get("Menge"), 0)})
            annahmen.append(f"'{name}' aus 'Weitere Zutaten Gärung' als Stopfhopfen übernommen.")
        else:
            sonstiges.append({"name": name, "menge": _zahl(z.get("Menge"), 0),
                              "einheit": _t(z.get("Einheit", "g")), "zeitpunkt": "gaerung"})

    stw = _zahl(d.get("Stammwuerze"))
    ibu_ziel = _zahl(d.get("Bittere"))
    liter = _zahl(d.get("Ausschlagwuerze"), 0)
    schuettung = sum(m["kg"] for m in malze)
    if not liter and ibu_ziel and stw and hopfen:
        liter = round(b.liter_fuer_ibu(ibu_ziel, hopfen, stw, kochzeit), 1)
        annahmen.append(f"Ausschlagwürze fehlte – aus {ibu_ziel:g} IBU (Tinseth) zurückgerechnet: {liter:g} L.")
    sha = _zahl(d.get("Sudhausausbeute"), 0)
    if not sha and liter and stw and schuettung:
        sha = round(b.sudhausausbeute(liter, stw, schuettung), 1)
        annahmen.append(f"Sudhausausbeute fehlte – aus Schüttung/Stammwürze/Volumen berechnet: {sha:g} %.")

    evg_roh = _zahl(d.get("Endvergaerungsgrad"))
    restextrakt = None
    if evg_roh is not None and stw:
        if evg_roh < 20:
            restextrakt = evg_roh
            annahmen.append(f"'Endvergaerungsgrad' {evg_roh:g} als Restextrakt in °P gedeutet "
                            f"(= {b.evg(stw, evg_roh):.0f} % scheinbarer EVG).")
        else:
            restextrakt = round(b.restextrakt_aus_evg(stw, evg_roh), 1)

    return {
        "name": _t(d.get("Name", Path(pfad).stem)),
        "sorte": _t(d.get("Sorte", "")),
        "autor": _t(d.get("Autor", "")),
        "quelle": _t(d.get("Rezeptquelle", "")),
        "datum": _t(d.get("Datum", "")),
        "beschreibung": _t(d.get("Kurzbeschreibung", "")),
        "anmerkung": _t(d.get("Anmerkung_Autor", "")).replace("\r\n", "\n"),
        "ausschlag_l": liter,
        "sha": sha,
        "stammwuerze": stw,
        "ibu": ibu_ziel,
        "ebc": _zahl(d.get("Farbe")),
        "alkohol": _zahl(d.get("Alkohol")),
        "restextrakt": restextrakt,
        "co2": _zahl(d.get("Karbonisierung")),
        "malze": malze,
        "maischen": {
            "form": _t(d.get("Maischform", "infusion")),
            "hauptguss_l": _zahl(d.get("Hauptguss")),
            "einmaisch_c": _zahl(d.get("Einmaischtemperatur")),
            "rasten": [{"c": _zahl(r.get("Temperatur")), "min": _zahl(r.get("Zeit"))}
                       for r in d.get("Rasten", []) if r.get("Temperatur") not in (None, "")],
            "abmaisch_c": _zahl(d.get("Abmaischtemperatur")),
            "nachguss_l": _zahl(d.get("Nachguss")),
        },
        "kochzeit_min": kochzeit,
        "hopfen": hopfen,
        "stopfhopfen": stopf,
        "sonstiges": sonstiges,
        "hefe": _t(d.get("Hefe", "")),
        "gaertemperatur": _t(str(d.get("Gaertemperatur", ""))),
        "annahmen": annahmen,
        "import_datei": Path(pfad).name,
    }
