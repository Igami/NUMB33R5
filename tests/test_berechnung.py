from datetime import date

import pytest

from brauen import berechnung as b


def test_plato_sg_rundweg():
    for p in (8, 12.9, 18):
        assert b.sg_zu_plato(b.plato_zu_sg(p)) == pytest.approx(p, abs=0.05)
    assert b.plato_zu_sg(12) == pytest.approx(1.0484, abs=0.001)


def test_tinseth_alex():
    gaben = [{"g": 15, "alpha": 17.7, "min": 60, "typ": "kochen"},
             {"g": 15, "alpha": 11, "min": 10, "typ": "kochen"}]
    assert b.ibu(gaben, 23.7, 12.9, 60) == pytest.approx(31, abs=0.3)


def test_whirlpool_und_stopfen_ohne_bittere():
    assert b.ibu([{"g": 50, "alpha": 12, "min": 0, "typ": "whirlpool"}], 20, 12, 60) == 0


def test_alpha_korrektur():
    gabe = {"g": 15, "alpha": 17.7, "min": 60, "typ": "kochen"}
    ziel = b.ibu_gabe(gabe, 23.7, 12.9, 60)
    assert b.gramm_fuer_ibu(ziel, 15.0, gabe, 23.7, 12.9, 60) == pytest.approx(17.7, abs=0.05)


def test_alkohol_und_evg():
    assert b.alkohol_vol(12.9, 4.7) == pytest.approx(4.4, abs=0.1)
    assert b.evg(12.9, 4.7) == pytest.approx(63.6, abs=0.1)


def test_zucker():
    assert b.zucker_g(20, 5.0, 18) == pytest.approx(124, abs=5)
    assert b.zucker_g(20, 1.0, 10) == 0


def test_etikett():
    assert b.uvp(330, 0.01105) == 3.65
    assert b.mhd(date(2026, 11, 8)) == date(2027, 8, 29)
