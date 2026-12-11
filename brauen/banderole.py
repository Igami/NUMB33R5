"""Banderolen (210 × 27 mm Streifen, 11 pro A4) als SVG → PDF via rsvg-convert.

Positionen in pt, abgenommen aus banderole/referenz/neue Banderole.pdf.
"""
from __future__ import annotations

import functools
import math
import shutil
import subprocess
import tempfile
from datetime import date
from html import escape
from pathlib import Path

from . import berechnung as b
from . import daten
from .bier import rezept_von, werte

BREITE, HOEHE = 595.28, 76.535          # 210 × 27 mm
A4_HOEHE = 841.89
PRO_SEITE = 11
GRAU = "#9a9a9a"
SERIF = "Liberation Serif, Times New Roman, serif"
MONO = "Liberation Mono, Courier New, monospace"

# Spalten
LINKS = (96.5, 220.7)       # Name/Sorte/Werte
MITTE_X = 297.6
RECHTS = (374.4, 498.6)     # Zutaten/Hinweise
RECHTS_X = 436.5
DATUM_X = [252.25, 274.95, 297.6, 320.3, 343.0]


# ---------------------------------------------------------------- Textbreiten
@functools.cache
def _font(stil: str, groesse: float):
    from PIL import ImageFont
    muster = {"serif": "Liberation Serif", "serif-bold": "Liberation Serif:bold", "mono": "Liberation Mono"}[stil]
    try:
        datei = subprocess.run(["fc-match", "-f", "%{file}", muster], capture_output=True, text=True,
                               check=True).stdout
        return ImageFont.truetype(datei, int(groesse * 100))
    except Exception:
        return None


def breite(text: str, stil: str, groesse: float) -> float:
    if stil == "mono":
        return 0.6 * groesse * len(text)
    f = _font(stil, groesse)
    return f.getlength(text) / 100 if f else 0.5 * groesse * len(text)


def umbrechen(text: str, stil: str, groesse: float, max_breite: float) -> list[str]:
    zeilen, aktuell = [], ""
    for wort in text.split():
        probe = f"{aktuell} {wort}".strip()
        if aktuell and breite(probe, stil, groesse) > max_breite:
            zeilen.append(aktuell)
            aktuell = wort
        else:
            aktuell = probe
    if aktuell:
        zeilen.append(aktuell)
    return zeilen


# ---------------------------------------------------------------- SVG-Bausteine
def _text(x, y, inhalt, groesse, familie=SERIF, anker="middle", farbe="#000", gewicht="normal", extra=""):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-family="{familie}" font-size="{groesse}" '
            f'font-weight="{gewicht}" fill="{farbe}" text-anchor="{anker}"{extra}>{escape(inhalt)}</text>')


def _linie(x1, y1, x2, y2, staerke=0.5):
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="#000" stroke-width="{staerke}"/>'


def doppel_n(x: float, y: float, hoehe: float, drehung: float = 0, strich: float = 1.0,
             breit: float = 1.0) -> str:
    """Das ℕ als Pfad (x,y = Mitte). Glyphe im Raster 70 × 100; strich skaliert die Linienstärke."""
    s = hoehe / 100
    st, se, ba = 7 * strich, 6 * strich, 5 * strich
    return (f'<g transform="translate({x:.2f},{y:.2f}) rotate({drehung}) scale({s * breit:.4f},{s:.4f}) translate(-35,-50)" '
            f'stroke="#000" fill="none" stroke-linecap="square">'
            f'<line x1="9" y1="2" x2="9" y2="98" stroke-width="{st:g}"/>'
            f'<line x1="0" y1="97" x2="20" y2="97" stroke-width="{se:g}"/>'
            f'<line x1="61" y1="2" x2="61" y2="98" stroke-width="{st:g}"/>'
            f'<line x1="50" y1="3" x2="70" y2="3" stroke-width="{se:g}"/>'
            f'<polygon points="6,2 20,2 64,98 50,98" stroke-width="{ba:g}" stroke-linejoin="miter"/>'
            f'</g>')


def _logo() -> str:
    """'#ℕUMB33R5' – # und UMB33R5 als Text, ℕ als Pfad."""
    gr = 14
    w_raute, w_rest = breite("#", "serif", gr), breite("UMB33R5", "serif", gr)
    w_n, h_n = 14.0, 15.5
    start = MITTE_X - (w_raute + w_n + w_rest) / 2
    base = 28.97
    return "".join([
        _text(start, base, "#", gr, anker="start"),
        doppel_n(start + w_raute + w_n / 2, base - h_n / 2, h_n, strich=0.75, breit=1.25),
        _text(start + w_raute + w_n, base, "UMB33R5", gr, anker="start"),
    ])


# ---------------------------------------------------------------- Inhalte
def _zahl(x, stellen=1) -> str:
    return f"{x:.{stellen}f}".replace(".", ",")


def zutaten_text(bier: dict, rezept: dict | None, brauerei: dict) -> tuple[str, bool]:
    """('Zutaten: Wasser, …', bio_hinweis_noetig)."""
    if (bier.get("banderole") or {}).get("zutaten"):
        t = bier["banderole"]["zutaten"]
        return (t if t.lower().startswith("zutaten") else f"Zutaten: {t}"), "*" in t
    if not rezept:
        return "Zutaten: Wasser, Gerstenmalz, Hopfen, Hefe", False
    gruppen: dict[str, float] = {}
    bio = {}
    for m in rezept.get("malze", []):
        k = daten.finde_im_katalog("malz", m["name"]) or {}
        z = k.get("zutat", m["name"])
        gruppen[z] = gruppen.get(z, 0) + m["kg"]
        lager_bio = any(e.get("bio") for e in daten.lager("malz") if daten.gleicher_name(e["name"], m["name"], "malz"))
        bio[z] = bio.get(z, False) or lager_bio or bool(brauerei.get("malz_bio"))
    gesamt = sum(gruppen.values()) or 1
    prozent = (bier.get("banderole") or {}).get("prozent", False)
    teile = ["Wasser"]
    for z, kg in sorted(gruppen.items(), key=lambda x: -x[1]):
        stern = "*" if bio[z] else ""
        teile.append(f"{round(kg / gesamt * 100)}% {z}{stern}" if prozent else f"{z}{stern}")
    hopfen = []
    for h in rezept.get("hopfen", []) + rezept.get("stopfhopfen", []):
        k = daten.finde_im_katalog("hopfen", h["sorte"])
        n = k["name"] if k else h["sorte"]
        if n not in hopfen:
            hopfen.append(n)
    if hopfen:
        teile.append(f"Hopfen ({', '.join(hopfen)})")
    for s in rezept.get("sonstiges", []):
        if s.get("etikett", True) and s["name"] not in teile:
            teile.append(s["name"])
    if rezept.get("hefe"):
        teile.append(f"Hefe ({rezept['hefe']})")
    return "Zutaten: " + ", ".join(teile), any(bio.values())


def streifen(bier: dict, ml: int, brauerei: dict) -> str:
    """SVG-Gruppe eines Streifens (Koordinaten 0..BREITE × 0..HOEHE)."""
    rezept = rezept_von(bier)
    w = werte(bier)
    bd = bier.get("banderole") or {}
    m = bier.get("messwerte") or {}
    el = []

    # Pfand / UVP (gedreht)
    el.append(f'<g transform="translate(82.2,38.3) rotate(90)">'
              + _text(0, 0, f"{_zahl(brauerei.get('pfand', 0.15), 2)} € Pfand", 6, MONO) + "</g>")
    preis = b.uvp(ml, brauerei.get("preis_pro_ml", 0.01105))
    el.append(f'<g transform="translate(513.1,38.3) rotate(-90)">'
              + _text(0, 0, f"UVP {_zahl(preis, 2)} €", 6, MONO) + "</g>")

    # Name: eine Zeile 13 pt, sonst zwei Zeilen, notfalls kleiner
    name = bd.get("name") or bier["name"]
    max_b = LINKS[1] - LINKS[0] - 4
    mitte_l = (LINKS[0] + LINKS[1]) / 2
    if "/" not in name and breite(name, "serif-bold", 13) <= max_b:
        el.append(_text(mitte_l, 30.2, name, 13, gewicht="bold"))
    else:
        for gr in (12, 11, 10, 9, 8):
            zeilen = [z.strip() for z in name.split("/")] if "/" in name else umbrechen(name, "serif-bold", gr, max_b)
            if len(zeilen) <= 2 and all(breite(z, "serif-bold", gr) <= max_b for z in zeilen):
                break
        zeilen = zeilen[:2]
        if len(zeilen) == 1:
            el.append(_text(mitte_l, 30.2, zeilen[0], gr, gewicht="bold"))
        else:
            el.append(_text(mitte_l, 31.2 - gr * 1.05, zeilen[0], gr, gewicht="bold"))
            el.append(_text(mitte_l, 31.2, zeilen[1], gr, gewicht="bold"))

    sorte = bd.get("sorte") or bier.get("sorte") or (rezept or {}).get("sorte", "")
    if bier.get("nummer"):
        sorte = f"{sorte} #{bier['nummer']}"
    el.append(_text(mitte_l, 39.9, sorte, 6, MONO))
    el.append(_linie(LINKS[0], 42.5, LINKS[1], 42.5))

    insp = bd.get("inspiriert")
    if insp is None and rezept and rezept.get("quelle"):
        insp = f"inspiriert durch {rezept['quelle'].removeprefix('www.')}"
    if insp:
        el.append(_text(mitte_l, 48.1, insp, 7, farbe=GRAU))
    if brauerei.get("website"):
        el.append(_text(mitte_l, 55.8, f"mehr Informationen unter {brauerei['website']}", 7, farbe=GRAU))

    sp1, sp2 = (LINKS[0] + 155.5) / 2, (161.6 + LINKS[1]) / 2
    alk = f"Alk. {_zahl(w['alkohol'])} Vol.%" if w["alkohol"] is not None else "Alk. ?? Vol.%"
    el.append(_text(sp1, 62.5, f"℮ {ml} ml", 6, MONO))
    el.append(_text(sp2, 62.5, alk, 6, MONO))
    el.append(_linie(LINKS[0], 65.2, 155.5, 65.2))
    el.append(_linie(161.6, 65.2, LINKS[1], 65.2))
    el.append(_text(sp1, 71.0, f"{w['ibu']:.0f} IBU" if w["ibu"] is not None else "?? IBU", 6, MONO))
    el.append(_text(sp2, 71.0, f"Stw. {_zahl(w['stammwuerze'])} °P" if w["stammwuerze"] else "Stw. ?? °P", 6, MONO))

    # Absender
    adr = brauerei.get("absender", [])
    for (x, l, r), t in zip([(252.2, 232.6, 271.8), (298.1, 278.3, 317.9), (343.3, 324.4, 362.2)], adr):
        el.append(_text(x, 9.44, t, 7))
        el.append(_linie(l, 11.2, r, 11.2))

    el.append(_logo())
    el.append(_text(MITTE_X, 42.7, brauerei.get("slogan", "Hausbrauerei"), 9))

    # Abfülldatum / Sud / Menge
    for x, t in [(275.0, "Abfülldatum"), (320.3, "Sud"), (343.0, "Menge")]:
        el.append(_text(x, 51.2, t, 6, MONO))
    el.append(_linie(243.7, 53.3, 306.4, 53.3))
    el.append(_linie(308.5, 53.3, 329.4, 53.3))
    el.append(_linie(331.6, 53.3, 351.7, 53.3))
    abf = m.get("abfuelldatum")
    abf = date.fromisoformat(str(abf)) if abf else None
    liter = w["liter"]
    felder = ([f"{abf:%d}", f"{abf:%m}", f"{abf:%y}"] if abf else ["", "", ""]) + [
        f"{bier['sud']:02d}" if bier.get("sud") else "",
        f"{liter:.0f}" if liter else ""]
    for x, t, u in zip(DATUM_X, felder, ["TT", "MM", "JJ", "pa", "l"]):
        el.append(_text(x, 64.2, t, 12, MONO))
        el.append(_text(x, 72.5, u, 6, MONO, farbe=GRAU))
    for x in (263.6, 286.3, 308.9, 331.6):
        el.append(_linie(x, 55.0, x, 67.0))

    # Zutaten
    zt, bio = zutaten_text(bier, rezept, brauerei)
    for gr in (7, 6.5, 6, 5.5, 5):
        zeilen = umbrechen(zt, "serif", gr, RECHTS[1] - RECHTS[0] - 1)
        if len(zeilen) * gr * 1.1 <= 40.0 - 6.0 or gr == 5:
            break
    zh = gr * 1.1
    erste = 40.0 - (len(zeilen) - 1) * zh
    for i, z in enumerate(zeilen):
        el.append(_text(RECHTS[0] + 0.8, erste + i * zh, z, gr, anker="start"))
    el.append(_linie(RECHTS[0], 42.5, RECHTS[1], 42.5))
    if bio:
        el.append(_text(RECHTS_X, 48.4, "*aus ökologischem Anbau", 6, MONO, farbe=GRAU))
    for y, t in zip((56.1, 63.3), brauerei.get("hinweis", [])):
        el.append(_text(RECHTS_X, y, t, 6, MONO))
    el.append(_linie(RECHTS[0], 65.2, RECHTS[1], 65.2))
    if abf:
        mhd = b.mhd(abf, brauerei.get("mhd_wochen", 42))
        el.append(_text(RECHTS_X, 71.0, f"mindestens haltbar bis {mhd:%d.%m.%Y}", 6, MONO))

    el.append(doppel_n(564.0, 46.5, 30, -45))
    return "\n".join(el)


def seiten(bier: dict, flaschen: list[tuple[int, int]], brauerei: dict, schnittlinien: bool = True) -> list[str]:
    """Liste von A4-SVGs. flaschen: [(ml, anzahl)]."""
    liste = [ml for ml, n in flaschen for _ in range(n)]
    cache = {ml: streifen(bier, ml, brauerei) for ml in set(liste)}
    out = []
    for s in range(math.ceil(len(liste) / PRO_SEITE)):
        teil = liste[s * PRO_SEITE:(s + 1) * PRO_SEITE]
        g = []
        for i, ml in enumerate(teil):
            y = i * HOEHE
            g.append(f'<g transform="translate(0,{y:.3f})">{cache[ml]}</g>')
            if schnittlinien:
                g.append(f'<line x1="0" y1="{y + HOEHE:.3f}" x2="{BREITE}" y2="{y + HOEHE:.3f}" '
                         f'stroke="#ccc" stroke-width="0.2" stroke-dasharray="2,2"/>')
        out.append(_svg(BREITE, A4_HOEHE, "\n".join(g), "210mm", "297mm"))
    return out


def vorschau(bier: dict, brauerei: dict, ml: int | None = None) -> str:
    """Ein einzelner Streifen als SVG (für die Webseite)."""
    ml = ml or (brauerei.get("flasche_ml") or 330)
    inhalt = f'<rect width="{BREITE}" height="{HOEHE}" fill="#fff"/>' + streifen(bier, ml, brauerei)
    return _svg(BREITE, HOEHE, inhalt, "210mm", "27mm")


def _svg(w, h, inhalt, bw, bh) -> str:
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{bw}" height="{bh}" viewBox="0 0 {w} {h}">\n'
            f'{inhalt}\n</svg>\n')


def flaschen_von(bier: dict, anzahl: int | None, ml: int | None, brauerei: dict) -> list[tuple[int, int]]:
    if anzahl:
        return [(ml or brauerei.get("flasche_ml", 330), anzahl)]
    f = (bier.get("messwerte") or {}).get("flaschen") or []
    if f:
        return [(int(x["ml"]), int(x["anzahl"])) for x in f]
    return [(ml or brauerei.get("flasche_ml", 330), PRO_SEITE)]


def dateiname(bier: dict) -> str:
    m = bier.get("messwerte") or {}
    d = m.get("abfuelldatum") or bier.get("braudatum") or date.today().isoformat()
    d = date.fromisoformat(str(d))
    sud = f"_{bier['sud']:02d}" if bier.get("sud") else ""
    return f"{d:%y%m%d}{sud}_{daten.slug(bier['name']).replace('-', '_')}"


def erzeuge_pdf(bier: dict, ziel: Path, anzahl: int | None = None, ml: int | None = None) -> Path:
    brauerei = daten.brauerei()
    svgs = seiten(bier, flaschen_von(bier, anzahl, ml, brauerei), brauerei)
    if not shutil.which("rsvg-convert"):
        raise RuntimeError("rsvg-convert fehlt (Paket librsvg2-bin bzw. librsvg2-tools)")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        dateien = []
        for i, s in enumerate(svgs):
            p = Path(tmp) / f"seite{i:02d}.svg"
            p.write_text(s, encoding="utf-8")
            dateien.append(str(p))
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", str(ziel), *dateien], check=True)
    return ziel
