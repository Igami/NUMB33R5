"""Brauprotokoll zum Ausdrucken (HTML → PDF mit WeasyPrint)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from . import daten
from .anpassen import kennwerte


def _zahl(x, stellen=1):
    if x is None or x == "":
        return ""
    x = float(x)
    if stellen == 0:
        return f"{x:.0f}"
    t = f"{x:.{stellen}f}".rstrip("0").rstrip(".")
    return t.replace(".", ",")


class _Obj(dict):
    """dict mit Attributzugriff für die Vorlage."""
    def __getattr__(self, k):
        v = self.get(k)
        if isinstance(v, dict):
            return _Obj(v)
        if isinstance(v, list):
            return [_Obj(x) if isinstance(x, dict) else x for x in v]
        return v


def _quelle(ziel: str) -> tuple[dict, dict | None, Path]:
    """Bier (mit Rezept) oder direkt ein Rezept."""
    p = Path(ziel)
    if p.exists() and p.resolve().is_relative_to(daten.REZEPTE.resolve()):
        return daten.lade(p), None, p.resolve()
    try:
        pfad = daten.bier_pfad(ziel)
        bier = daten.lade(pfad)
        if not bier.get("rezept"):
            raise SystemExit(f"{pfad.name} hat kein Rezept – erst 'rezept:' eintragen oder 'brauen brauen' nutzen.")
        rpfad = daten.WURZEL / bier["rezept"]
        return daten.lade(rpfad), bier, rpfad
    except FileNotFoundError:
        pass
    rpfad = daten.rezept_pfad(ziel)
    angepasst = daten.REZEPTE / "angepasst" / rpfad.name
    if angepasst.exists():
        rpfad = angepasst
    return daten.lade(rpfad), None, rpfad


def html(ziel: str) -> tuple[str, dict, dict | None]:
    r, bier, rpfad = _quelle(ziel)
    k = r.get("berechnet") or kennwerte(r)
    hopfen_summe: list[dict] = []
    for h in r.get("hopfen", []) + r.get("stopfhopfen", []):
        for x in hopfen_summe:
            if daten.gleicher_name(x["name"], h["sorte"], "hopfen"):
                x["g"] += h["g"]
                break
        else:
            hopfen_summe.append({"name": h["sorte"], "g": h["g"], "alpha": h.get("alpha")})
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "vorlagen"), autoescape=True,
                      undefined=StrictUndefined)
    env.globals["zahl"] = _zahl
    datum = None
    if bier and bier.get("braudatum"):
        datum = date.fromisoformat(str(bier["braudatum"])).strftime("%d.%m.%Y")
    text = env.get_template("protokoll.html").render(
        r=_Obj(r), k=_Obj(k), bier=_Obj(bier) if bier else None, datum=datum,
        schuettung=sum(m["kg"] for m in r["malze"]),
        hopfen_summe=[_Obj(h) for h in hopfen_summe],
        gaer_sonstiges=[_Obj(s) for s in r.get("sonstiges", []) if s.get("zeitpunkt") == "gaerung"],
        heute=date.today().strftime("%d.%m.%Y"),
        quelle=str(rpfad.relative_to(daten.WURZEL)) if rpfad.is_relative_to(daten.WURZEL) else rpfad.name,
    )
    return text, r, bier


def erzeuge_pdf(ziel: str) -> Path:
    from weasyprint import HTML
    text, r, bier = html(ziel)
    if bier:
        from .banderole import dateiname
        name = dateiname({**bier, "messwerte": {}})
    else:
        name = daten.slug(r["name"]).replace("-", "_")
    out = daten.AUSGABE / f"{name}_Protokoll.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=text, base_url=str(daten.WURZEL)).write_pdf(out)
    return out
