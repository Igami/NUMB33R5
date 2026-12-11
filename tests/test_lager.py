from brauen import daten, lager
from brauen.ods_import import einkaufsliste


def test_abbuchen_aeltestes_zuerst(wurzel):
    bestand = {"malz": [{"name": "Pilsner Malz", "kg": 3, "mhd": "2027-06"},
                        {"name": "Pilsner", "kg": 2, "mhd": "2026-12"}],
               "hopfen": [{"sorte": "Cascade DE", "g": 30}], "hefe": [], "sonstiges": [
                   {"name": "Kartoffeln", "menge": 2, "einheit": "kg"}]}
    bedarf = [{"art": "malz", "name": "Pilsner Malz", "menge": 3.5, "einheit": "kg"},
              {"art": "hopfen", "name": "Cascade", "menge": 40, "einheit": "g"},
              {"art": "sonstiges", "name": "Kartoffeln", "menge": 500, "einheit": "g"}]
    neu, prot = lager.abbuchen(bedarf, bestand)
    assert [e["kg"] for e in neu["malz"]] == [1.5]          # 2 kg (älter) zuerst, dann 1,5 kg übrig
    assert neu["hopfen"] == []
    assert neu["sonstiges"][0]["menge"] == 1.5
    assert any(z.startswith("FEHLT hopfen: Cascade 10") for z in prot)


def test_bedarf_fasst_zusammen(alex):
    alex["hopfen"].append({"sorte": "Perle", "g": 5, "alpha": 7, "typ": "whirlpool", "min": 0})
    b = {x["name"]: x["menge"] for x in lager.bedarf(alex)}
    assert b["Perle"] == 20


def test_einkaufsliste_lesen(wurzel, tmp_path):
    p = tmp_path / "e.md"
    p.write_text("    Hefe M42 2x\nHefe Wyeast 1007\n    Hopfen Athanum 120g\nSonstiges Kartoffeln mehligkochend 2kg\n"
                 "Sonstiges Zitrone\n", encoding="utf-8")
    l = einkaufsliste(p)
    assert l["hefe"] == [{"name": "M42", "packungen": 2}, {"name": "Wyeast 1007", "packungen": 1}]
    assert l["hopfen"][0]["sorte"] == "Ahtanum" and l["hopfen"][0]["g"] == 120
    assert l["sonstiges"][0] == {"name": "Kartoffeln mehligkochend", "menge": 2.0, "einheit": "kg"}
    assert l["sonstiges"][1]["einheit"] == "Stk"


def test_namensabgleich(wurzel):
    assert daten.gleicher_name("Weizen Malz", "Weizenmalz hell", "malz")
    assert daten.gleicher_name("Mittelfrüh", "Hallertauer Mittelfrüh", "hopfen")
    assert not daten.gleicher_name("Carafa Spezial II", "Carafa Spezial III", "malz")


def test_mhd_formate_und_status():
    from datetime import date
    assert lager.mhd_datum("03/2027") == date(2027, 3, 31)
    assert lager.mhd_datum("2027-02") == date(2027, 2, 28)
    assert lager.mhd_datum("15.01.27") == date(2027, 1, 15)
    assert lager.mhd_datum(date(2027, 5, 1)) == date(2027, 5, 1)
    assert lager.mhd_datum(None) is None
    heute = date(2026, 11, 27)
    assert lager.mhd_status({"mhd": "2026-10"}, heute) == "abgelaufen"
    assert lager.mhd_status({"mhd": "2026-12"}, heute) == "bald"
    assert lager.mhd_status({"mhd": "2027-06"}, heute) is None


def test_hefe_aelteste_mhd_zuerst(wurzel):
    bestand = {"malz": [], "hopfen": [], "sonstiges": [],
               "hefe": [{"name": "US-05", "packungen": 1, "mhd": "06/2027"},
                        {"name": "Safale US-05", "packungen": 1, "mhd": "2027-01-31"}]}
    neu, _ = lager.abbuchen([{"art": "hefe", "name": "US-05", "menge": 1, "einheit": "Pck."}], bestand)
    assert neu["hefe"] == [{"name": "US-05", "packungen": 1, "mhd": "06/2027"}]


def test_inventurliste(wurzel):
    from brauen.inventur import html
    t = html(["hefe"])
    assert "Inventur" in t and "MHD Ist" in t


def test_tsv_lesen_und_zurueckschreiben(wurzel):
    p = daten.DATA / "lager" / "hefe.tsv"
    p.write_text("# Kommentar\nname\tpackungen\tnetto\tmhd\tcharge\tpreis\n"
                 "US-05\t2\t11,5 g\t03/2027\t0123\t3,95\nWyeast 1007\t1\t\t\t\t\n", encoding="utf-8")
    l = daten.lager("hefe")
    assert l[0] == {"name": "US-05", "packungen": 2, "netto": "11,5 g", "mhd": "03/2027", "charge": "0123",
                    "preis": 3.95}
    assert l[1] == {"name": "Wyeast 1007", "packungen": 1}
    neu, _ = lager.abbuchen([{"art": "hefe", "name": "Safale US-05", "menge": 1, "einheit": "Pck."}],
                            {"malz": [], "hopfen": [], "sonstiges": [], "hefe": l})
    daten.speichere_lager("hefe", neu["hefe"])
    text = p.read_text(encoding="utf-8")
    assert text.startswith("# Kommentar\nname\tpackungen\tnetto\tmhd\tcharge\tpreis\n")
    assert "US-05\t1\t11,5 g\t03/2027\t0123\t3,95\n" in text
    assert not (daten.DATA / "lager" / "hefe.yaml").exists()


def test_katalog_aus_tsv():
    k = daten.finde_im_katalog("hefe", "Safale US-05")
    assert k["name"] == "US-05" and k["labor"] == "Fermentis" and k["temp"] == 18


def test_braureka_import(wurzel):
    from brauen.hefe_import import lese, uebernehmen
    b = lese("ID: 65\nName: LalBrew Nottingham Ale\nForm: Trocken\nLabor: Lallemand\nProduktnummer: Nottingham\n"
             "Link: https://x.de/a.pdf\nTemperatur: 10 - 22°C\nEVG: 75 - 85%\nBeschreibung\nZeile eins.\nZeile zwei.\n"
             "ID\n999\nName\nNeue Hefe\nProduktnummer\nXY-1\n")
    assert len(b) == 2
    assert b[0] == {"braureka_id": 65, "voller_name": "LalBrew Nottingham Ale", "form": "trocken", "labor": "Lallemand",
                    "produktnummer": "Nottingham", "link": "https://x.de/a.pdf", "temp_bereich": "10–22°C",
                    "evg": "75–85", "beschreibung_de": "Zeile eins. Zeile zwei."}
    m = uebernehmen(b)
    assert m[0] == "ergänzt: Nottingham" and m[1].startswith("neu: XY-1")
    k = daten.finde_im_katalog("hefe", "LalBrew Nottingham Ale")
    assert k["name"] == "Nottingham" and k["gruppe"] == "ale-neutral" and k["evg"] == "75–85"
    assert daten.finde_im_katalog("hefe", "Neue Hefe")["name"] == "XY-1"


def test_hefe_reserve(wurzel):
    from datetime import date
    heute = date(2026, 11, 28)
    bestand = [{"name": "Nottingham", "packungen": 1, "mhd": "07/2026"},
               {"name": "W-34/70", "packungen": 1, "mhd": "03/2025"},
               {"name": "BRY-97", "packungen": 1, "mhd": "01/2027"},
               {"name": "Bavarian Wheat 11", "packungen": 1, "mhd": "10/2027"}]
    # Andere Hefe der gleichen Gruppe zählt als Reserve
    p = lager.hefe_reserve("Nottingham", 1, bestand, heute)
    assert p["abgelaufen"] == ["Nottingham (MHD 07/2026)"] and p["reserve"] == ["BRY-97 (MHD 01/2027)"]
    # Keine geeignete frische Hefe (Weizenhefe passt nicht zum Lager)
    p = lager.hefe_reserve("W-34/70", 1, bestand, heute)
    assert p["reserve"] == [] and "KEINE Reserve" in lager.reserve_text(p)
    # Frische Packung derselben Sorte: kein Hinweis
    assert lager.hefe_reserve("BRY-97", 1, bestand, heute) is None
    # Zum Braudatum abgelaufen, die zweite (frischere) Packung derselben Sorte ist Reserve
    bestand2 = [{"name": "US-05", "packungen": 1, "mhd": "01/2027"}, {"name": "US-05", "packungen": 1, "mhd": "03/2028"}]
    p = lager.hefe_reserve("US-05", 1, bestand2, date(2027, 2, 15))
    assert p["reserve"][0] == "US-05 (MHD 03/2028)"
