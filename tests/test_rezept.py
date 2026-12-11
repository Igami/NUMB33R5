import pytest

from brauen import berechnung as b
from brauen import daten
from brauen.anpassen import anpassen
from brauen.mmum import importiere

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_import_alex(alex):
    assert alex["ausschlag_l"] == pytest.approx(23.7, abs=0.1)
    assert alex["sha"] == pytest.approx(57.1, abs=0.2)
    assert alex["restextrakt"] == 4.7
    assert len(alex["annahmen"]) == 3
    assert [m["name"] for m in alex["malze"]][0] == "Pilsner Malz"


def test_import_brut_ipa():
    r = importiere(REPO / "rezepte" / "import" / "D_C_Brut_IPA.json")
    assert r["ausschlag_l"] == 40
    assert [h["typ"] for h in r["hopfen"]] == ["kochen", "whirlpool", "whirlpool", "whirlpool"]
    assert {h["sorte"] for h in r["stopfhopfen"]} == {"Solero", "Galaxy", "Nectaron", "Sorachi Ace"}
    assert r["restextrakt"] == pytest.approx(1.4, abs=0.05)
    assert "Ascorbinsäure" in [s["name"] for s in r["sonstiges"]]


ANLAGE = {"ausschlag_l": 20, "sha": 65, "verdampfung_l_h": 3, "treberverlust_l_pro_kg": 1,
          "totvolumen_l": 1, "hauptguss_l_pro_kg": 3.5}


def test_skalieren(wurzel, alex):
    r = anpassen(alex, ANLAGE)
    schuettung = sum(m["kg"] for m in r["malze"])
    assert schuettung == pytest.approx(b.schuettung_fuer(20, 12.9, 65), abs=0.03)
    anteil_alt = alex["malze"][1]["kg"] / sum(m["kg"] for m in alex["malze"])
    assert r["malze"][1]["kg"] / schuettung == pytest.approx(anteil_alt, abs=0.01)
    assert r["berechnet"]["ibu"] == pytest.approx(31, abs=1.5)
    assert r["maischen"]["hauptguss_l"] == pytest.approx(schuettung * 3.5, abs=0.1)
    assert r["pfannevoll_l"] == 23
    # leeres Lager → alles fehlt
    assert {f["name"] for f in r["fehlmengen"]} >= {"Herkules", "OGA9", "Pilsner Malz"}


def test_alpha_aus_lager_und_ersatz(wurzel, alex):
    daten.speichere_lager("hopfen", [{"sorte": "Herkules", "g": 100, "alpha": 15.0},
                                     {"sorte": "Perle", "g": 5, "alpha": 8.0},
                                     {"sorte": "Hallertauer Tradition", "g": 50, "alpha": 6.0}])
    daten.speichere_lager("hefe", [{"name": "K-97", "packungen": 2}])
    daten.speichere(daten.DATA / "ersatz.yaml", {"hopfen": {"Perle": ["Hallertauer Tradition"]},
                                                  "hefe": {"OGA9": ["K-97"]}})
    r = anpassen(alex, ANLAGE)
    herkules = r["hopfen"][0]
    assert herkules["alpha"] == 15.0
    assert herkules["g"] > alex["hopfen"][0]["g"] * 20 / 23.7   # niedrigeres Alpha → mehr Hopfen
    vorschlaege = {e["fuer"]: e["ersatz"] for e in r["ersatzvorschlaege"]}
    assert vorschlaege["Perle"][0] == "Hallertauer Tradition"
    assert vorschlaege["OGA9"] == ["K-97"]

    r2 = anpassen(alex, ANLAGE, ersatz_uebernehmen=True)
    assert r2["hefe"] == "K-97"
    assert r2["hopfen"][1]["sorte"] == "Hallertauer Tradition"
    assert r2["hopfen"][1]["alpha"] == 6.0
    assert not [f for f in r2["fehlmengen"] if f["art"] in ("hopfen", "hefe")]
    assert r2["berechnet"]["ibu"] == pytest.approx(31, abs=1.5)
