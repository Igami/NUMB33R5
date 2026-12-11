"""Laden/Speichern der YAML-Daten und Namensabgleich."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any

import yaml

def _finde_wurzel() -> Path:
    """Repo-Verzeichnis: $BRAUEN_WURZEL, sonst erstes Verzeichnis ab cwd aufwärts mit data/katalog,
    sonst neben dem Paket (bei pip install -e)."""
    import os
    if os.environ.get("BRAUEN_WURZEL"):
        return Path(os.environ["BRAUEN_WURZEL"]).resolve()
    for p in [Path.cwd(), *Path.cwd().parents]:
        if (p / "data" / "katalog").is_dir():
            return p
    return Path(__file__).resolve().parent.parent


WURZEL = _finde_wurzel()
DATA = WURZEL / "data"
REZEPTE = WURZEL / "rezepte"
AUSGABE = WURZEL / "ausgabe"


def setze_wurzel(pfad: Path) -> None:
    """Für Tests: Daten aus einem anderen Verzeichnis lesen."""
    global WURZEL, DATA, REZEPTE, AUSGABE
    WURZEL = Path(pfad)
    DATA = WURZEL / "data"
    REZEPTE = WURZEL / "rezepte"
    AUSGABE = WURZEL / "ausgabe"


class _Dumper(yaml.SafeDumper):
    pass


def _str_repr(dumper, data):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_repr)


def lade(pfad: Path, standard: Any = None) -> Any:
    pfad = Path(pfad)
    if not pfad.exists():
        return standard
    with pfad.open(encoding="utf-8") as f:
        inhalt = yaml.safe_load(f)
    return standard if inhalt is None else inhalt


def speichere(pfad: Path, inhalt: Any, kopf: str | None = None) -> None:
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.dump(inhalt, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=100)
    if kopf:
        text = "".join(f"# {z}\n" if z else "#\n" for z in kopf.splitlines()) + text
    pfad.write_text(text, encoding="utf-8")


def slug(text: str) -> str:
    t = text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    t = t.replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue")
    t = t.replace("ø", "oe").replace("Ø", "Oe")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()
    return t or "ohne-name"


_FUELL = {"malz", "hopfen", "hefe", "de", "us", "nz", "uk", "pellets", "pellet", "dolden", "typ"}


def norm(name: str) -> str:
    """Vereinfachter Vergleichsschlüssel für Zutatennamen."""
    t = slug(re.sub(r"\(.*?\)", " ", name or ""))
    teile = [w for w in t.split("-") if w and w not in _FUELL]
    t = "".join(teile)
    return t.removesuffix("malz")


# ---------------------------------------------------------------- Tabellen (TSV)
# Spalten, die nie in Zahlen umgewandelt werden; Listen-Spalten werden an Kommas getrennt.
TEXTSPALTEN = {"name", "sorte", "hersteller", "labor", "produktnummer", "voller_name", "herkunft", "link",
               "charge", "notiz", "mhd", "gekauft", "netto", "einheit", "beschreibung_de", "beschreibung_en",
               "typ", "gruppe", "form", "temp_bereich", "evg", "ausflockung", "geeignet_fuer", "ersatzsorten"}
LISTENSPALTEN = {"aliase"}


def _tsv_wert(spalte: str, text: str):
    text = text.strip()
    if spalte in LISTENSPALTEN:
        return [x.strip() for x in text.split(",") if x.strip()]
    if spalte in TEXTSPALTEN:
        return text
    if text.lower() in ("ja", "true", "x", "✓"):
        return True
    if text.lower() in ("nein", "false"):
        return False
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+[.,]\d+", text):
        return float(text.replace(",", "."))
    return text


def lade_tsv(pfad: Path) -> list[dict]:
    """Tabulatorgetrennt, erste Nicht-Kommentarzeile = Spaltennamen, #-Zeilen sind Kommentare.
    Leere Zellen werden weggelassen."""
    zeilen = [z for z in Path(pfad).read_text(encoding="utf-8").splitlines()
              if z.strip() and not z.lstrip().startswith("#")]
    if not zeilen:
        return []
    kopf = [k.strip() for k in zeilen[0].split("\t")]
    out = []
    for z in zeilen[1:]:
        zellen = z.split("\t")
        e = {k: _tsv_wert(k, v) for k, v in zip(kopf, zellen) if k and v.strip()}
        if e:
            out.append(e)
    return out


def _tsv_text(spalte: str, v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "ja" if v else ""
    if isinstance(v, list):
        return ", ".join(map(str, v))
    if isinstance(v, float):
        return f"{v:g}".replace(".", ",")
    return str(v).replace("\t", " ").replace("\n", " ")


def speichere_tsv(pfad: Path, eintraege: list[dict]) -> None:
    """Schreibt zurück und behält Kommentarzeilen und Spaltenreihenfolge der vorhandenen Datei."""
    pfad = Path(pfad)
    kommentare, kopf = [], []
    if pfad.exists():
        for z in pfad.read_text(encoding="utf-8").splitlines():
            if z.lstrip().startswith("#"):
                kommentare.append(z)
            elif z.strip() and not kopf:
                kopf = [k.strip() for k in z.split("\t")]
    for e in eintraege:
        kopf += [k for k in e if k not in kopf]
    zeilen = kommentare + ["\t".join(kopf)]
    zeilen += ["\t".join(_tsv_text(k, e.get(k)) for k in kopf) for e in eintraege]
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")


def _tabelle(ordner: Path, art: str) -> list[dict]:
    if (ordner / f"{art}.tsv").exists():
        return lade_tsv(ordner / f"{art}.tsv")
    return lade(ordner / f"{art}.yaml", [])


def datei(bereich: str, art: str) -> Path:
    """Tatsächliche Datei (TSV vor YAML) für 'lager' oder 'katalog'."""
    tsv = DATA / bereich / f"{art}.tsv"
    return tsv if tsv.exists() else DATA / bereich / f"{art}.yaml"


# ---------------------------------------------------------------- Kataloge
def katalog(art: str) -> list[dict]:
    return _tabelle(DATA / "katalog", art)


def finde_im_katalog(art: str, name: str) -> dict | None:
    n = norm(name)
    beste = None
    for eintrag in katalog(art):
        namen = [eintrag["name"], *eintrag.get("aliase", [])]
        schluessel = [norm(x) for x in namen]
        if n in schluessel:
            return eintrag
        if beste is None and any(s and (n.startswith(s) or s.startswith(n)) and min(len(n), len(s)) >= 4
                                 for s in schluessel):
            beste = eintrag
    return beste


def gleicher_name(a: str, b: str, art: str | None = None) -> bool:
    if norm(a) == norm(b):
        return True
    if art:
        ka, kb = finde_im_katalog(art, a), finde_im_katalog(art, b)
        if ka and kb and ka["name"] == kb["name"]:
            return True
    return False


# ---------------------------------------------------------------- Zugriffe
def anlage() -> dict:
    return lade(DATA / "anlage.yaml", {})


def brauerei() -> dict:
    return lade(DATA / "brauerei.yaml", {})


def lager(art: str) -> list[dict]:
    return _tabelle(DATA / "lager", art)


def speichere_lager(art: str, eintraege: list[dict]) -> None:
    pfad = datei("lager", art)
    if pfad.suffix == ".tsv":
        speichere_tsv(pfad, eintraege)
    else:
        speichere(pfad, eintraege)


def rezept_pfad(name: str) -> Path:
    p = Path(name)
    if p.exists():
        return p
    for kandidat in (REZEPTE / f"{name}.yaml", REZEPTE / f"{slug(name)}.yaml",
                     REZEPTE / "angepasst" / f"{slug(name)}.yaml"):
        if kandidat.exists():
            return kandidat
    raise FileNotFoundError(f"Rezept '{name}' nicht gefunden (gesucht in {REZEPTE})")


def bier_pfade() -> list[Path]:
    return sorted((DATA / "biere").glob("*.yaml"))


def bier_pfad(name: str) -> Path:
    p = Path(name)
    if p.exists():
        return p
    s = slug(name)
    treffer = [x for x in bier_pfade() if x.stem == name or s in x.stem]
    if len(treffer) == 1:
        return treffer[0]
    if not treffer:
        raise FileNotFoundError(f"Bier '{name}' nicht in {DATA / 'biere'} gefunden")
    raise ValueError(f"'{name}' ist nicht eindeutig: " + ", ".join(t.stem for t in treffer))
