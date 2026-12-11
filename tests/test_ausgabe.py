import shutil

import pytest

from brauen import banderole, daten
from brauen.bier import bier_vorlage


@pytest.fixture
def bier(wurzel, alex):
    daten.speichere(daten.REZEPTE / "angepasst" / "alex.yaml", alex)
    daten.speichere(daten.DATA / "brauerei.yaml", {"absender": ["A", "B", "C"], "website": "x.de",
                                                   "hinweis": ["Prost"], "malz_bio": True})
    b = bier_vorlage("Hier kommt Alex", "Altbier", "abgefuellt", "2026-12-06", 7, "rezepte/angepasst/alex.yaml")
    b["messwerte"].update({"abfuelldatum": "2027-01-10", "abfuell_l": 19, "flaschen": [{"ml": 330, "anzahl": 12}]})
    return b


def test_zutaten(bier):
    text, bio = banderole.zutaten_text(bier, daten.lade(daten.REZEPTE / "angepasst" / "alex.yaml"), daten.brauerei())
    assert text.startswith("Zutaten: Wasser, Gerstenmalz*, Weizenmalz*, Gerstenröstmalz*")
    assert "Hopfen (Herkules, Perle)" in text and text.endswith("Hefe (OGA9)")
    assert bio


def test_banderole_svg(bier):
    seiten = banderole.seiten(bier, banderole.flaschen_von(bier, None, None, daten.brauerei()), daten.brauerei())
    assert len(seiten) == 2                      # 12 Flaschen → 11 + 1
    s = seiten[0]
    for erwartet in ("Hier kommt Alex", "Altbier", "Alk. 4,4 Vol.%", "31 IBU", "Stw. 12,9 °P",
                     "UVP 3,65 €", "mindestens haltbar bis 31.10.2027", ">07<", ">19<"):
        assert erwartet in s, erwartet
    assert banderole.dateiname(bier) == "270110_07_hier_kommt_alex"


@pytest.mark.skipif(not shutil.which("rsvg-convert"), reason="rsvg-convert fehlt")
def test_banderole_pdf(bier, tmp_path):
    p = banderole.erzeuge_pdf(bier, tmp_path / "b.pdf")
    assert p.read_bytes()[:4] == b"%PDF"


def test_protokoll(bier):
    daten.speichere(daten.DATA / "biere" / "2026-12-06-hier-kommt-alex.yaml", bier)
    from brauen.protokoll import html
    text, r, b = html("hier-kommt-alex")
    for erwartet in ("Hier kommt Alex", "Hauptguss", "20 L", "57 °C · 10 min", "Herkules", "Gärverlauf",
                     "06.12.2026"):
        assert erwartet in text, erwartet
