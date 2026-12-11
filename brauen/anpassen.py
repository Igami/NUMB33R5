"""Rezept an Anlage und Zutatendepot anpassen."""
from __future__ import annotations

import copy
from datetime import date

from . import berechnung as b
from . import daten, lager


def _r(x, n=2):
    return round(x + 0, n)


def _farbe(name: str, bestaende: dict) -> float | None:
    for e in lager.eintraege("malz", name, bestaende["malz"]):
        if e.get("ebc") is not None:
            return e["ebc"]
    k = daten.finde_im_katalog("malz", name)
    return k.get("ebc") if k else None


def kennwerte(rezept: dict, bestaende: dict | None = None) -> dict:
    """Berechnete IBU/EBC/Alkohol/Zucker eines Rezepts."""
    bestaende = bestaende or {a: daten.lager(a) for a in lager.ARTEN}
    v, stw, koch = rezept["ausschlag_l"], rezept["stammwuerze"], rezept.get("kochzeit_min", 60)
    werte = {"ibu": _r(b.ibu(rezept["hopfen"], v, stw, koch), 1)}
    ebc = b.ebc_morey([{"kg": m["kg"], "ebc": _farbe(m["name"], bestaende)} for m in rezept["malze"]], v)
    werte["ebc"] = _r(ebc, 0) if ebc else None
    if rezept.get("restextrakt") is not None:
        werte["alkohol"] = _r(b.alkohol_vol(stw, rezept["restextrakt"]), 1)
    temp = _gaertemp_max(rezept.get("gaertemperatur"))
    if rezept.get("co2") and temp is not None:
        werte["zucker_g"] = _r(b.zucker_g(v, rezept["co2"], temp), 0)
        werte["zucker_g_pro_l"] = _r(b.zucker_g(1, rezept["co2"], temp), 1)
    return werte


def _gaertemp_max(text) -> float | None:
    import re
    zahlen = [float(z.replace(",", ".")) for z in re.findall(r"\d+(?:[.,]\d+)?", str(text or ""))]
    return max(zahlen) if zahlen else None


# ---------------------------------------------------------------- Ersatz
def _kandidaten(art: str, name: str, ersatz: dict) -> list[str]:
    feste = []
    for original, liste in (ersatz.get(art) or {}).items():
        if daten.gleicher_name(original, name, art):
            feste = list(liste)
    k = daten.finde_im_katalog(art, name)
    auto = []
    if k:
        for e in daten.katalog(art):
            if e["name"] == k["name"]:
                continue
            if art == "hopfen" and e.get("gruppe") == k.get("gruppe"):
                auto.append((abs(e.get("alpha", 0) - k.get("alpha", 0)), e["name"]))
            elif art == "malz" and e.get("kategorie") == k.get("kategorie"):
                diff = abs(e["ebc"] - k["ebc"])
                if diff <= max(3, 0.2 * k["ebc"]):
                    auto.append((diff, e["name"]))
            elif art == "hefe" and e.get("gruppe") == k.get("gruppe"):
                auto.append((0, e["name"]))
    return feste + [n for _, n in sorted(auto) if n not in feste]


def ersatz_vorschlaege(position: dict, bestaende: dict, ersatz: dict,
                       reserviert: dict | None = None) -> list[dict]:
    """Ersatz aus dem Lager, der die ganze benötigte Menge abdeckt.
    reserviert: {(art, katalogname): menge}, die schon anderweitig verplant ist."""
    reserviert = reserviert or {}
    art = position["art"]
    if art == "sonstiges":
        return []
    out = []
    for name in _kandidaten(art, position["name"], ersatz):
        vorhanden = lager.verfuegbar(art, name, position["einheit"], bestaende[art])
        vorhanden -= reserviert.get((art, _schluessel(art, name)), 0)
        if vorhanden >= position["menge"]:
            lagername = lager.eintraege(art, name, bestaende[art])[0][lager.NAMENSFELD[art]]
            out.append({"name": lagername, "vorhanden": vorhanden})
    return out


def _schluessel(art: str, name: str) -> str:
    k = daten.finde_im_katalog(art, name) if art != "sonstiges" else None
    return k["name"] if k else daten.norm(name)


# ---------------------------------------------------------------- Anpassen
def anpassen(rezept: dict, anlage: dict | None = None, liter: float | None = None,
             ersatz_uebernehmen: bool = False, bestaende: dict | None = None,
             ersatz: dict | None = None) -> dict:
    anlage = anlage if anlage is not None else daten.anlage()
    bestaende = bestaende or {a: daten.lager(a) for a in lager.ARTEN}
    ersatz = ersatz if ersatz is not None else daten.lade(daten.DATA / "ersatz.yaml", {})
    r = copy.deepcopy(rezept)
    log: list[str] = []

    v_alt = rezept["ausschlag_l"]
    v = float(liter or anlage.get("ausschlag_l") or v_alt)
    sha = float(anlage.get("sha") or rezept.get("sha"))
    stw = rezept["stammwuerze"]
    koch = rezept.get("kochzeit_min", 60)
    faktor_v = v / v_alt

    # 1. Schüttung
    s_alt = sum(m["kg"] for m in rezept["malze"])
    s_neu = b.schuettung_fuer(v, stw, sha)
    for m in r["malze"]:
        m["kg"] = _r(m["kg"] / s_alt * s_neu, 2)
    log.append(f"Schüttung {s_alt:.2f} kg → {s_neu:.2f} kg ({v_alt:g} L/{rezept.get('sha') or '?'} % SHA → "
               f"{v:g} L/{sha:g} % SHA, Anteile unverändert)")

    # Wasser
    ma = r["maischen"]
    hg_alt, ng_alt = ma.get("hauptguss_l"), ma.get("nachguss_l")
    if anlage.get("hauptguss_l_pro_kg"):
        ma["hauptguss_l"] = _r(s_neu * anlage["hauptguss_l_pro_kg"], 1)
    elif hg_alt:
        ma["hauptguss_l"] = _r(hg_alt * s_neu / s_alt, 1)
    if anlage.get("verdampfung_l_h") is not None and anlage.get("treberverlust_l_pro_kg") is not None:
        pfannevoll = v + anlage["verdampfung_l_h"] * koch / 60
        gesamt = pfannevoll + anlage["treberverlust_l_pro_kg"] * s_neu + anlage.get("totvolumen_l", 0)
        ma["nachguss_l"] = _r(max(0.0, gesamt - (ma.get("hauptguss_l") or 0)), 1)
        r["pfannevoll_l"] = _r(pfannevoll, 1)
    elif ng_alt:
        ma["nachguss_l"] = _r(ng_alt * faktor_v, 1)
    log.append(f"Hauptguss {hg_alt} → {ma.get('hauptguss_l')} L, Nachguss {ng_alt} → {ma.get('nachguss_l')} L")

    # 2. Hopfen
    for alt, neu in zip(rezept["hopfen"], r["hopfen"]):
        _hopfen_setzen(neu, alt, alt["sorte"], v_alt, v, stw, koch, bestaende, log)
    for h in r.get("stopfhopfen", []):
        h["g"] = _r(h["g"] * faktor_v, 0)
    for s in r.get("sonstiges", []):
        s["menge"] = _r(s["menge"] * faktor_v, 2)
    r["hefe_packungen"] = lager.hefe_packungen(v, anlage)
    r["ausschlag_l"] = v
    r["sha"] = sha

    # 3. Bestand prüfen, Ersatz
    vorschlaege = []
    geprueft = lager.pruefe(lager.bedarf(r), bestaende)
    # was das Rezept selbst aus dem Lager braucht, steht nicht als Ersatz zur Verfügung
    reserviert = {(p["art"], _schluessel(p["art"], p["name"])): min(p["menge"], p["vorhanden"]) for p in geprueft}
    for pos in geprueft:
        if pos["fehlt"] <= 0:
            continue
        kandidaten = ersatz_vorschlaege(pos, bestaende, ersatz, reserviert)
        if not kandidaten:
            continue
        schl = (pos["art"], _schluessel(pos["art"], kandidaten[0]["name"]))
        reserviert[schl] = reserviert.get(schl, 0) + pos["menge"]
        vorschlaege.append({"art": pos["art"], "fuer": pos["name"], "menge": pos["menge"],
                            "einheit": pos["einheit"], "ersatz": [k["name"] for k in kandidaten]})
        if ersatz_uebernehmen:
            _ersetze(r, rezept, pos["art"], pos["name"], kandidaten[0]["name"], v_alt, v, stw, koch,
                     bestaende, log)

    # 4. Fehlmengen
    r["fehlmengen"] = [{"art": p["art"], "name": p["name"], "menge": p["fehlt"], "einheit": p["einheit"]}
                       for p in lager.pruefe(lager.bedarf(r), bestaende) if p["fehlt"] > 0]
    r["ersatzvorschlaege"] = vorschlaege
    r["berechnet"] = kennwerte(r, bestaende)
    r["angepasst"] = {"am": date.today().isoformat(), "basis": rezept.get("name"),
                      "liter": v, "sha": sha, "ersatz_uebernommen": ersatz_uebernehmen}
    r["aenderungen"] = log
    r["hefe_reserve"] = (lager.hefe_reserve(r["hefe"], r.get("hefe_packungen", 1), bestaende["hefe"])
                         if r.get("hefe") else None)
    return r


def _hopfen_setzen(neu: dict, alt: dict, sorte: str, v_alt, v, stw, koch, bestaende, log):
    """Menge so setzen, dass die Gabe so viele IBU liefert wie im Original."""
    neu["sorte"] = sorte
    if alt.get("typ", "kochen") in ("kochen", "vorderwuerze") and alt.get("alpha"):
        ziel = b.ibu_gabe(alt, v_alt, stw, koch)
        a = lager.alpha(sorte, bestaende["hopfen"])
        if a is None:
            k = daten.finde_im_katalog("hopfen", sorte)
            a = alt["alpha"] if sorte == alt["sorte"] else (k or {}).get("alpha", alt["alpha"])
        neu["alpha"] = a
        neu["g"] = _r(b.gramm_fuer_ibu(ziel, a, alt, v, stw, koch), 0)
        hinweis = f" (Alpha {alt['alpha']:g} → {a:g} %)" if a != alt["alpha"] or sorte != alt["sorte"] else ""
        log.append(f"Hopfen {sorte} {alt.get('min', 0):g} min: {alt['g']:g} g → {neu['g']:g} g "
                   f"für {ziel:.1f} IBU{hinweis}")
    else:
        neu["g"] = _r(alt["g"] * v / v_alt, 0)
        a = lager.alpha(sorte, bestaende["hopfen"])
        if a:
            neu["alpha"] = a


def _ersetze(r, original, art, alt_name, neu_name, v_alt, v, stw, koch, bestaende, log):
    log.append(f"Ersatz übernommen: {alt_name} → {neu_name}")
    if art == "malz":
        for m in r["malze"]:
            if daten.gleicher_name(m["name"], alt_name, "malz"):
                m["name"] = neu_name
    elif art == "hefe":
        r["hefe"] = neu_name
    elif art == "hopfen":
        for alt, neu in zip(original["hopfen"], r["hopfen"]):
            if daten.gleicher_name(neu["sorte"], alt_name, "hopfen"):
                _hopfen_setzen(neu, alt, neu_name, v_alt, v, stw, koch, bestaende, log)
        for h in r.get("stopfhopfen", []):
            if daten.gleicher_name(h["sorte"], alt_name, "hopfen"):
                h["sorte"] = neu_name
