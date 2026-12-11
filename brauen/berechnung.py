"""Brauformeln. Volumina in L, Massen in kg (Malz) bzw. g (Hopfen), Würze in °P."""
from __future__ import annotations

import math
from datetime import date, timedelta

# Utilisation-Faktor für Vorderwürzehopfung relativ zur Kochzeit (übliche Annahme +10 %)
VORDERWUERZE_FAKTOR = 1.1


def plato_zu_sg(plato: float) -> float:
    return 1 + plato / (258.6 - (plato / 258.2) * 227.1)


def sg_zu_plato(sg: float) -> float:
    return -616.868 + 1111.14 * sg - 630.272 * sg**2 + 135.997 * sg**3


def extrakt_kg(liter: float, plato: float) -> float:
    """Gelöster Extrakt in einer Würze."""
    return liter * plato_zu_sg(plato) * plato / 100


def sudhausausbeute(liter: float, plato: float, schuettung_kg: float) -> float:
    """SHA in % (Extrakt in der Ausschlagwürze / Schüttung)."""
    return extrakt_kg(liter, plato) / schuettung_kg * 100


def schuettung_fuer(liter: float, plato: float, sha: float) -> float:
    return extrakt_kg(liter, plato) / (sha / 100)


# ---------------------------------------------------------------- Bittere
def tinseth_ausnutzung(sg: float, minuten: float) -> float:
    bigness = 1.65 * 0.000125 ** (sg - 1)
    zeit = (1 - math.exp(-0.04 * minuten)) / 4.15
    return bigness * zeit


def hopfen_ausnutzung(gabe: dict, sg: float, kochzeit: float) -> float:
    """Ausnutzung einer Hopfengabe ({typ, min}). Whirlpool/Stopfen zählen nicht zur Bittere."""
    typ = gabe.get("typ", "kochen")
    if typ == "vorderwuerze":
        return tinseth_ausnutzung(sg, kochzeit) * VORDERWUERZE_FAKTOR
    if typ == "kochen":
        return tinseth_ausnutzung(sg, gabe.get("min", 0))
    return 0.0


def ibu_gabe(gabe: dict, liter: float, plato: float, kochzeit: float) -> float:
    u = hopfen_ausnutzung(gabe, plato_zu_sg(plato), kochzeit)
    return gabe["alpha"] / 100 * gabe["g"] * 1000 * u / liter


def ibu(gaben: list[dict], liter: float, plato: float, kochzeit: float) -> float:
    return sum(ibu_gabe(g, liter, plato, kochzeit) for g in gaben if g.get("alpha"))


def gramm_fuer_ibu(ziel_ibu: float, alpha: float, gabe: dict, liter: float, plato: float,
                   kochzeit: float) -> float:
    u = hopfen_ausnutzung(gabe, plato_zu_sg(plato), kochzeit)
    if u == 0 or alpha == 0:
        return 0.0
    return ziel_ibu * liter / (alpha / 100 * 1000 * u)


def liter_fuer_ibu(ziel_ibu: float, gaben: list[dict], plato: float, kochzeit: float) -> float:
    """Volumen, bei dem die Gaben die Ziel-IBU ergeben (IBU ist ∝ 1/V)."""
    bei_1l = ibu(gaben, 1.0, plato, kochzeit)
    return bei_1l / ziel_ibu if ziel_ibu else 0.0


# ---------------------------------------------------------------- Farbe
def ebc_morey(malze: list[dict], liter: float) -> float | None:
    """malze: [{kg, ebc}]. None, wenn eine Farbe fehlt."""
    if not malze or any(m.get("ebc") is None for m in malze):
        return None
    mcu = sum(m["kg"] * 2.20462 * (m["ebc"] / 1.97) for m in malze) / (liter / 3.78541)
    return 1.4922 * mcu**0.6859 * 1.97


# ---------------------------------------------------------------- Gärung
def alkohol_vol(stammwuerze: float, restextrakt: float) -> float:
    return (plato_zu_sg(stammwuerze) - plato_zu_sg(restextrakt)) * 131.25


def restextrakt_aus_evg(stammwuerze: float, evg_prozent: float) -> float:
    return stammwuerze * (1 - evg_prozent / 100)


def evg(stammwuerze: float, restextrakt: float) -> float:
    return (1 - restextrakt / stammwuerze) * 100


def rest_co2(temp_c: float) -> float:
    """Gelöstes CO2 (g/L) nach der Gärung bei der höchsten Gärtemperatur."""
    f = temp_c * 9 / 5 + 32
    vol = 3.0378 - 0.050062 * f + 0.00026555 * f**2
    return vol * 1.976


def zucker_g(liter: float, ziel_co2: float, gaertemp_c: float) -> float:
    """Haushaltszucker für die Flaschengärung (1 g Saccharose → ~0,51 g CO2)."""
    return max(0.0, (ziel_co2 - rest_co2(gaertemp_c)) / 0.51 * liter)


# ---------------------------------------------------------------- Etikett
def mhd(abfuelldatum: date, wochen: int = 42) -> date:
    return abfuelldatum + timedelta(weeks=wochen)


def uvp(ml: float, preis_pro_ml: float) -> float:
    return round(ml * preis_pro_ml + 1e-9, 2)
