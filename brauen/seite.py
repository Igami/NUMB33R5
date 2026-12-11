"""Erzeugt docs/ (Markdown + SVG + druckbare HTML-Protokolle) für MkDocs / GitHub Pages."""
from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

from . import daten, lager
from .anpassen import kennwerte
from .banderole import vorschau
from .bier import STATUS, alle, rezept_von, werte

HOPFEN_PLAN = {"vorderwuerze": "Vorderwürze", "aroma": "Aroma", "stopfen": "Stopfen"}
STATUS_TEXT = {"idee": "💡 Idee", "geplant": "📅 geplant", "gebraut": "🍺 gebraut",
               "abgefuellt": "🍾 abgefüllt", "getrunken": "✅ getrunken", "vernichtet": "🗑 vernichtet"}


MESSWERTE = {
    "hauptguss_l": "Hauptguss (L)", "hauptguss_c": "Hauptguss (°C)", "maische_ph": "pH Maische",
    "nachguss_l": "Nachguss (L)", "nachguss_c": "Nachguss (°C)", "vorderwuerze_p": "Vorderwürze (°P)",
    "pfannevoll_l": "Pfannevoll (L)", "pfannevoll_p": "Pfannevoll (°P)", "ausschlag_l": "Ausschlag (L)",
    "stammwuerze": "Stammwürze (°P)", "anstell_c": "Anstelltemperatur (°C)", "anstellzeit": "Anstellzeit",
    "hefe_charge": "Hefe-Charge", "restextrakt": "Restextrakt (°P)", "abfuelldatum": "Abfülldatum",
    "abfuell_l": "Abgefüllt (L)", "zucker_g": "Zucker (g)",
}


def _z(x, stellen=1, einheit=""):
    if x is None or x == "":
        return "–"
    t = f"{float(x):.{stellen}f}".replace(".", ",")
    return f"{t} {einheit}".strip()


def _datum(d) -> str:
    return date.fromisoformat(str(d)).strftime("%d.%m.%Y") if d else "–"


def _tabelle(kopf: list[str], zeilen: list[list]) -> str:
    if not zeilen:
        return "_keine Einträge_\n"
    out = ["| " + " | ".join(kopf) + " |", "|" + "---|" * len(kopf)]
    out += ["| " + " | ".join("–" if c in (None, "") else str(c).replace("|", "\\|") for c in z) + " |"
            for z in zeilen]
    return "\n".join(out) + "\n"


def _schreibe(pfad: Path, text: str) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- Rezepte
def rezept_md(r: dict, link_protokoll: str | None = None) -> str:
    k = r.get("berechnet") or kennwerte(r)
    ma = r.get("maischen") or {}
    t = [f"# {r['name']}\n", f"*{r.get('sorte', '')}*"
         + (f" · Rezept von {r['autor']}" if r.get("autor") else "")
         + (f" · {r['quelle']}" if r.get("quelle") else "") + "\n"]
    if r.get("beschreibung"):
        t.append(f"> {r['beschreibung']}\n")
    if link_protokoll:
        t.append(f"[🖨 Brauprotokoll zum Ausdrucken]({link_protokoll}){{ .md-button }}\n")
    t.append(_tabelle(["Ausschlag", "Stammwürze", "Bittere", "Farbe", "Alkohol", "SHA"],
                      [[_z(r.get("ausschlag_l"), 1, "L"), _z(r.get("stammwuerze"), 1, "°P"),
                        _z(k.get("ibu"), 0, "IBU"), _z(k.get("ebc") or r.get("ebc"), 0, "EBC"),
                        _z(k.get("alkohol") or r.get("alkohol"), 1, "%"), _z(r.get("sha"), 0, "%")]]))
    schuett = sum(m["kg"] for m in r["malze"]) or 1
    t.append("## Schüttung\n")
    t.append(_tabelle(["Malz", "kg", "Anteil"],
                      [[m["name"], _z(m["kg"], 2), f"{m['kg'] / schuett * 100:.0f} %"] for m in r["malze"]]))
    t.append("## Maischen\n")
    t.append(f"Hauptguss **{_z(ma.get('hauptguss_l'), 1, 'L')}**, einmaischen bei {_z(ma.get('einmaisch_c'), 0, '°C')}\n")
    t.append(_tabelle(["Rast", "Temperatur", "Dauer"],
                      [[i + 1, _z(x["c"], 0, "°C"), _z(x["min"], 0, "min")] for i, x in enumerate(ma.get("rasten", []))]))
    t.append(f"\nAbmaischen bei {_z(ma.get('abmaisch_c'), 0, '°C')}, Nachguss **{_z(ma.get('nachguss_l'), 1, 'L')}**\n")
    t.append(f"## Kochen ({_z(r.get('kochzeit_min'), 0, 'min')})\n")
    typ = {"kochen": "Kochen", "vorderwuerze": "Vorderwürze", "whirlpool": "Whirlpool"}
    t.append(_tabelle(["Gabe", "Hopfen", "Menge", "Alpha"],
                      [[typ.get(h.get("typ"), h.get("typ")) + (f" {h['min']:.0f} min" if h.get("typ") == "kochen" else ""),
                        h["sorte"], _z(h["g"], 0, "g"), _z(h.get("alpha"), 1, "%")] for h in r.get("hopfen", [])]))
    if r.get("stopfhopfen"):
        t.append("\n**Stopfhopfen:** " + ", ".join(f"{h['sorte']} {h['g']:.0f} g" for h in r["stopfhopfen"]) + "\n")
    if r.get("sonstiges"):
        t.append("\n**Weitere Zutaten:** " + ", ".join(
            f"{s['name']} {_z(s['menge'], 1)} {s.get('einheit', '')} ({s.get('zeitpunkt')})" for s in r["sonstiges"]) + "\n")
    t.append(f"\n## Gärung\n\nHefe **{r.get('hefe')}**"
             + (f" ({r['hefe_packungen']} Pck.)" if r.get("hefe_packungen") else "")
             + f" bei {r.get('gaertemperatur')} °C"
             + (f", Restextrakt ≈ {_z(r.get('restextrakt'), 1, '°P')}" if r.get("restextrakt") is not None else "")
             + (f", Karbonisierung {_z(r.get('co2'), 1, 'g/L CO₂')}" if r.get("co2") else "")
             + (f" → {_z(k.get('zucker_g'), 0, 'g')} Zucker" if k.get("zucker_g") else "") + "\n")
    for titel, feld in [("Änderungen bei der Anpassung", "aenderungen"), ("Annahmen beim Import", "annahmen")]:
        if r.get(feld):
            t.append(f"\n## {titel}\n\n" + "\n".join(f"- {x}" for x in r[feld]) + "\n")
    if r.get("ersatzvorschlaege"):
        t.append("\n## Ersatzvorschläge\n\n" + "\n".join(
            f"- {e['fuer']} → {', '.join(e['ersatz'])}" for e in r["ersatzvorschlaege"]) + "\n")
    if r.get("hefe_reserve"):
        from .lager import reserve_text
        t.append(f"\n!!! warning \"Hefe\"\n    {reserve_text(r['hefe_reserve'])}\n")
    if r.get("fehlmengen"):
        t.append("\n## Fehlt im Lager\n\n" + _tabelle(["Art", "Zutat", "Menge"],
                 [[f["art"], f["name"], f"{f['menge']:g} {f['einheit']}"] for f in r["fehlmengen"]]))
    if r.get("anmerkung"):
        t.append("\n## Anmerkung des Autors\n\n" + "\n".join(f"> {z}" for z in r["anmerkung"].splitlines()) + "\n")
    return "\n".join(t)


# ---------------------------------------------------------------- Biere
def bier_md(pfad: Path, b: dict, brauerei: dict, docs: Path) -> str:
    stem = pfad.stem
    w = werte(b)
    m = b.get("messwerte") or {}
    t = [f"# {b['name']}\n", f"*{b.get('sorte', '')}* · {STATUS_TEXT.get(b.get('status'), b.get('status'))}"
         + (f" · Anlass: {b['anlass']}" if b.get("anlass") else "") + "\n"]
    svg = docs / "biere" / f"{stem}.svg"
    _schreibe(svg, vorschau(b, brauerei))
    t.append(f"![Banderole {b['name']}]({stem}.svg){{ width=100% }}\n")
    knoepfe = []
    if b.get("rezept"):
        rz = Path(b["rezept"]).stem
        knoepfe.append(f"[📖 Rezept](../rezepte/{rz}.md){{ .md-button }}")
        knoepfe.append(f"[🖨 Brauprotokoll](../protokolle/{stem}.html){{ .md-button }}")
    if knoepfe:
        t.append(" ".join(knoepfe) + "\n")
    t.append(_tabelle(["Braudatum", "Sud", "Hefe", "Gärtemp.", "Stammwürze", "Alkohol", "IBU", "Menge"],
                      [[_datum(b.get("braudatum")), f"{b['sud']:02d}" if b.get("sud") else "–", b.get("hefe"),
                        f"{b.get('gaertemperatur')} °C" if b.get("gaertemperatur") else "–",
                        _z(w["stammwuerze"], 1, "°P"), _z(w["alkohol"], 1, "%"), _z(w["ibu"], 0),
                        _z(w["liter"], 0, "L")]]))
    hp = b.get("hopfen_geplant") or {}
    if any(hp.values()):
        t.append("\n**Hopfen (Plan):** " + " · ".join(
            f"{HOPFEN_PLAN.get(k, k)}: {', '.join(v)}" for k, v in hp.items() if v) + "\n")
    gemessen = [[MESSWERTE.get(k, k), _datum(v) if k == "abfuelldatum" else v] for k, v in m.items()
                if v not in (None, [], "") and not isinstance(v, list)]
    if gemessen:
        t.append("\n## Messwerte\n\n" + _tabelle(["Wert", "Ist"], gemessen))
    if m.get("gaerung"):
        t.append("\n## Gärverlauf\n\n" + _tabelle(["Datum", "°C", "°P", "Notiz"],
                 [[_datum(g.get("datum")), g.get("c"), g.get("plato"), g.get("notiz")] for g in m["gaerung"]]))
    if m.get("flaschen"):
        t.append("\n**Abgefüllt:** " + ", ".join(f"{f['anzahl']} × {f['ml']} ml" for f in m["flaschen"]) + "\n")
    if b.get("notizen"):
        t.append(f"\n## Notizen\n\n{b['notizen']}\n")
    return "\n".join(t)


def biere_index(biere: list[tuple[Path, dict]]) -> str:
    def zeile(p, b):
        return [_datum(b.get("braudatum")), f"{b['sud']:02d}" if b.get("sud") else "",
                f"[{b['name']}]({p.stem}.md)", b.get("sorte"), b.get("hefe"), b.get("anlass"),
                STATUS_TEXT.get(b.get("status"), b.get("status"))]
    kopf = ["Datum", "Sud", "Name", "Sorte", "Hefe", "Anlass", "Status"]
    t = ["# Biere\n"]
    jahre = sorted({str(b.get("braudatum"))[:4] for _, b in biere if b.get("braudatum")}, reverse=True)
    for j in jahre:
        t.append(f"## {j}\n")
        t.append(_tabelle(kopf, [zeile(p, b) for p, b in sorted(biere, key=lambda x: str(x[1].get("braudatum")))
                                 if str(b.get("braudatum")).startswith(j)]))
    ideen = [(p, b) for p, b in biere if not b.get("braudatum")]
    if ideen:
        t.append("## Ideen\n")
        t.append(_tabelle(["Name", "Sorte", "Hefe", "Hopfen"],
                          [[f"[{b['name']}]({p.stem}.md)", b.get("sorte"), b.get("hefe"),
                            ", ".join(dict.fromkeys(sum((b.get("hopfen_geplant") or {}).values(), [])))]
                           for p, b in ideen]))
    return "\n".join(t)


# ---------------------------------------------------------------- Lager / Ausrüstung
def lager_md() -> str:
    t = ["# Zutatendepot\n", "Gepflegt in `data/lager/` (YAML oder TSV).\n"]
    from .lager import mhd_datum, mhd_status

    def _mhd(e):
        d = mhd_datum(e.get("mhd"))
        if not d:
            return None
        return f"{d:%d.%m.%Y}" + {"abgelaufen": " ⚠ abgelaufen", "bald": " ⚠ bald"}.get(mhd_status(e), "")

    t.append("## Malz\n" + _tabelle(["Malz", "kg", "EBC", "Bio", "MHD"],
             [[e["name"], _z(e.get("kg"), 2), e.get("ebc"), "✓" if e.get("bio") else "", _mhd(e)]
              for e in daten.lager("malz")]))
    t.append("## Hopfen\n" + _tabelle(["Sorte", "g", "Alpha %", "Form", "Erntejahr"],
             [[e["sorte"], _z(e.get("g"), 0), _z(e.get("alpha"), 1), e.get("form"), e.get("erntejahr")]
              for e in daten.lager("hopfen")]))
    def _hefe(e):
        k = daten.finde_im_katalog("hefe", e["name"]) or {}
        return [e["name"], k.get("labor"), k.get("form"), k.get("temp_bereich"), k.get("evg"), e.get("packungen"),
                e.get("netto"), _mhd(e), e.get("notiz"), f"[Datenblatt]({k['link']})" if k.get("link") else None]

    t.append("## Hefe\n" + _tabelle(["Hefe", "Labor", "Form", "Temp.", "EVG %", "Pck.", "Netto", "MHD", "Notiz", ""],
             [_hefe(e) for e in daten.lager("hefe")]))
    t.append("## Sonstiges\n" + _tabelle(["Zutat", "Menge"],
             [[e["name"], f"{e.get('menge'):g} {e.get('einheit', '')}"] for e in daten.lager("sonstiges")]))
    return "\n".join(t)


def ausruestung_md() -> str:
    a = daten.anlage()
    namen = {"ausschlag_l": "Ausschlagwürze (L)", "sha": "Sudhausausbeute (%)", "verdampfung_l_h": "Verdampfung (L/h)",
             "treberverlust_l_pro_kg": "Treberverlust (L/kg)", "totvolumen_l": "Totvolumen (L)",
             "hauptguss_l_pro_kg": "Hauptguss (L/kg Schüttung)", "gaerverlust_l": "Gärverlust (L)",
             "hefe_liter_pro_packung": "Liter je Hefepackung"}
    t = ["# Ausrüstung\n", f"## Anlagenprofil: {a.get('name', '')}\n",
         _tabelle(["Kenngröße", "Wert"], [[namen.get(k, k), v] for k, v in a.items() if k != "name"])]
    inv = daten.lade(daten.DATA / "ausruestung.yaml", [])
    t.append("## Inventar\n" + _tabelle(["Gerät", "Kategorie", "Volumen (L)", "Anzahl", "Notiz"],
             [[e["name"], e.get("kategorie"), e.get("volumen_l"), e.get("anzahl"), e.get("notiz")] for e in inv]))
    return "\n".join(t)


def index_md(biere, einkauf: list[str]) -> str:
    heute = date.today().isoformat()
    geplant = [(p, b) for p, b in biere if b.get("status") == "geplant" and str(b.get("braudatum")) >= heute]
    zuletzt = [(p, b) for p, b in biere if b.get("status") in ("gebraut", "abgefuellt")]
    t = ["# #ℕUMB33R5 Hausbrauerei\n", "Brauplanung, Rezepte, Zutatendepot und Ausrüstung.\n"]
    t.append("## Nächste Brautage\n" + _tabelle(["Datum", "Bier", "Sorte"],
             [[_datum(b["braudatum"]), f"[{b['name']}](biere/{p.stem}.md)", b.get("sorte")]
              for p, b in sorted(geplant, key=lambda x: str(x[1]["braudatum"]))[:5]]))
    t.append("## Zuletzt gebraut\n" + _tabelle(["Datum", "Bier", "Status"],
             [[_datum(b["braudatum"]), f"[{b['name']}](biere/{p.stem}.md)", STATUS_TEXT.get(b["status"])]
              for p, b in sorted(zuletzt, key=lambda x: str(x[1]["braudatum"]), reverse=True)[:5]]))
    t.append("## Einkaufsliste\n" + ("\n".join(f"- {z}" for z in einkauf) + "\n" if einkauf
                                      else "Für alle geplanten Biere mit Rezept ist genug im Lager.\n"))
    return "\n".join(t)


# ---------------------------------------------------------------- Hauptfunktion
def erzeuge(docs: Path | None = None) -> Path:
    from .cli import einkaufsliste
    from .protokoll import html as protokoll_html
    docs = docs or daten.WURZEL / "docs"
    if docs.exists():
        shutil.rmtree(docs)
    brauerei = daten.brauerei()
    biere = alle()

    for p, b in biere:
        _schreibe(docs / "biere" / f"{p.stem}.md", bier_md(p, b, brauerei, docs))
        if b.get("rezept") and rezept_von(b):
            _schreibe(docs / "protokolle" / f"{p.stem}.html", protokoll_html(str(p))[0])
    _schreibe(docs / "biere" / "index.md", biere_index(biere))

    rezepte = []
    for rp in sorted(daten.REZEPTE.glob("*.yaml")):
        r = daten.lade(rp)
        angepasst = daten.REZEPTE / "angepasst" / rp.name
        if angepasst.exists():
            ra = daten.lade(angepasst)
            _schreibe(docs / "protokolle" / f"{rp.stem}.html", protokoll_html(str(angepasst))[0])
            _schreibe(docs / "rezepte" / f"{rp.stem}.md", rezept_md(ra, f"../protokolle/{rp.stem}.html")
                      + f"\n\n---\n\n[Originalrezept]({rp.stem}-original.md)\n")
        else:
            _schreibe(docs / "rezepte" / f"{rp.stem}.md", rezept_md(r))
        _schreibe(docs / "rezepte" / f"{rp.stem}-original.md", rezept_md(r))
        rezepte.append((rp.stem, r, angepasst.exists()))
    # Weitere Fassungen (z. B. mehrfach gebraute Rezepte): angepasst/ ohne gleichnamiges Original
    for ap in sorted((daten.REZEPTE / "angepasst").glob("*.yaml")):
        if (daten.REZEPTE / ap.name).exists():
            continue
        r = daten.lade(ap)
        _schreibe(docs / "protokolle" / f"{ap.stem}.html", protokoll_html(str(ap))[0])
        _schreibe(docs / "rezepte" / f"{ap.stem}.md", rezept_md(r, f"../protokolle/{ap.stem}.html"))
        rezepte.append((ap.stem, r, True))
    _schreibe(docs / "rezepte" / "index.md", "# Rezepte\n\n" + _tabelle(
        ["Rezept", "Sorte", "Stammwürze", "IBU", "angepasst"],
        [[f"[{r['name']}]({s}.md)", r.get("sorte"), _z(r.get("stammwuerze"), 1, "°P"), _z(r.get("ibu"), 0),
          "✓" if a else ""] for s, r, a in rezepte]))

    _schreibe(docs / "lager.md", lager_md())
    _schreibe(docs / "ausruestung.md", ausruestung_md())
    _schreibe(docs / "index.md", index_md(biere, einkaufsliste()))
    return docs
