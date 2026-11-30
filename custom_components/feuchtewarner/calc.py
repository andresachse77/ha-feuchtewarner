"""Reine Rechenlogik (ohne Home-Assistant-Abhängigkeiten, lokal testbar)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from .const import (
    MODUS_ENTFEUCHTER, ST_DRINGEND, ST_EMPFOHLEN, ST_NICHT, ST_OK, ST_SCHIMMEL, ST_STEIGT, ST_VOLL,
)


def psat(t: float) -> float:
    """Sättigungsdampfdruck in hPa (Magnus, über Wasser)."""
    return 6.112 * math.exp(17.62 * t / (243.12 + t))


def taupunkt(t: float, rh: float) -> float:
    g = math.log(max(rh, 1.0) / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def abs_feuchte(t: float, rh: float) -> float:
    """Absolute Feuchte in g/m³."""
    return 216.7 * (rh / 100 * psat(t)) / (273.15 + t)


def wandtemp(t_in: float, t_out: float, k: float) -> float:
    """Temperatur der kältesten Wandstelle (wie HA Mold Indicator)."""
    return t_out + (t_in - t_out) / max(k, 1.0)


def wandfeuchte(t_in: float, rh_in: float, t_wand: float) -> float:
    return min(rh_in * psat(t_in) / psat(t_wand), 100.0)


@dataclass
class Bewertung:
    status: str
    hinweis: str
    differenz: float | None = None
    lueften_moeglich: bool = False
    dauer_min: int = 0


def _zeit(ts: datetime, now: datetime) -> str:
    return f"{ts:%H:%M} Uhr" if ts.date() == now.date() else f"{ts:%d.%m. %H:%M} Uhr"


def bewerten(
    *, rh_in: float, ah_in: float, ah_out: float | None, t_out: float | None,
    wand: float | None, t_wand: float | None, ziel: float, dmin: float, vorher: bool,
    modus: str, ueber_seit: datetime | None, grenzwert: float, verz_h: float, now: datetime,
) -> Bewertung | None:
    wandinfo = (f"Kälteste Wandstelle ca. {t_wand:.1f} °C, dort ~{wand:.0f} % rel. Feuchte. "
                if wand is not None and t_wand is not None else "")

    # ---------- Entfeuchter-Raum: Behälterüberwachung ----------
    if modus == MODUS_ENTFEUCHTER:
        if ueber_seit and now - ueber_seit >= timedelta(hours=verz_h):
            std = (now - ueber_seit).total_seconds() / 3600
            return Bewertung(ST_VOLL,
                f"Seit {_zeit(ueber_seit, now)} ({std:.1f} h) über {grenzwert:.0f} %, jetzt {rh_in:.0f} %. "
                "Vermutlich ist der Wasserbehälter des Entfeuchters voll: leeren, dann läuft er wieder.")
        if wand is not None and wand >= 80:
            return Bewertung(ST_SCHIMMEL, wandinfo + "Entfeuchter prüfen.")
        if ueber_seit:
            return Bewertung(ST_STEIGT,
                f"Seit {_zeit(ueber_seit, now)} über {grenzwert:.0f} % (jetzt {rh_in:.0f} %). "
                f"Hält das {verz_h:g} h an, wird „Behälter voll?“ gemeldet.")
        return Bewertung(ST_OK, f"{rh_in:.0f} % – Entfeuchter arbeitet.")

    # ---------- Lüften-Raum ----------
    if ah_out is None or t_out is None:
        return None
    diff = round(ah_in - ah_out, 1)
    moeglich = diff >= (dmin / 2 if vorher else dmin)
    w = wand if wand is not None else 0
    bedarf = rh_in >= ziel or w >= 70
    dringend = rh_in >= ziel + 10 or w >= 75
    dauer = 5 if t_out < 0 else 10 if t_out < 10 else 15 if t_out < 20 else 20
    lueften = f"Stoßlüften ca. {dauer} min (Fenster ganz auf, nicht kippen)."

    if w >= 80:
        status = ST_SCHIMMEL
        hinweis = wandinfo + (f"Jetzt lüften! {lueften} Danach gut heizen." if moeglich else
                              "Draußen ist die Luft nicht trockener, Lüften hilft nicht. Heizen oder entfeuchten.")
    elif bedarf and moeglich:
        status = ST_DRINGEND if dringend else ST_EMPFOHLEN
        hinweis = f"Innen {rh_in:.0f} %, draußen ist die Luft {diff:.1f} g/m³ trockener. {lueften}"
    elif bedarf:
        status = ST_NICHT
        hinweis = (f"Innen {rh_in:.0f} %, aber draußen ist die Luft nicht trockener "
                   f"(Differenz {diff:.1f} g/m³). Fenster zu lassen, besser heizen oder entfeuchten.")
    else:
        status = ST_OK
        hinweis = f"Innen {rh_in:.0f} %, alles im grünen Bereich. " + (
            "Lüften wäre möglich." if moeglich else "Draußen feuchter, Fenster zu lassen.")
    return Bewertung(status, hinweis, diff, moeglich, dauer if moeglich else 0)
