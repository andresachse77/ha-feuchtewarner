"""Laufzeitlogik: liest Sensoren, bewertet Räume, verschickt Benachrichtigungen."""
from __future__ import annotations

import logging
from datetime import datetime, time, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util

from . import calc
from .const import (
    ALARM, ANSAGE, CONF_ANSAGE, CONF_AUSSEN_FEUCHTE, CONF_AUSSEN_TEMP, CONF_FENSTER, CONF_FEUCHTE,
    CONF_MODUS, CONF_NAME, CONF_NOTIFY, CONF_RUHE_BIS, CONF_RUHE_VON, CONF_TEMP, CONF_VERZOEGERUNG,
    CONF_WIEDERHOLEN, DOMAIN, MODUS_ENTFEUCHTER, MODUS_LUEFTEN, ST_DRINGEND, ST_SCHIMMEL,
    ST_VOLL, STATUS_TEXT, STD_GRENZWERT, STD_KALIBRIERUNG, STD_MIN_DIFF, STD_VERZ_H, STD_VERZ_MIN,
    STD_ZIEL_RF, SUBENTRY_RAUM,
)

OFFEN = {"on", "open", "tilted", "gekippt", "offen"}


def ansage_text(name: str, b: calc.Bewertung) -> str:
    """Kurzer, gut sprechbarer Text für Alexa."""
    d = b.dauer_min or 10
    if b.status == ST_VOLL:
        return f"{name}: Der Wasserbehälter des Entfeuchters ist vermutlich voll. Bitte leeren."
    if b.status == ST_SCHIMMEL:
        if b.lueften_moeglich:
            return f"{name}: Achtung, Schimmelgefahr. Bitte jetzt etwa {d} Minuten stoßlüften und danach gut heizen."
        return f"{name}: Achtung, Schimmelgefahr. Lüften hilft gerade nicht, bitte heizen."
    if b.status == ST_DRINGEND:
        return f"{name}: Die Luft ist sehr feucht. Bitte jetzt etwa {d} Minuten stoßlüften, Fenster ganz auf."
    return f"{name}: Bitte lüften. Etwa {d} Minuten stoßlüften, Fenster ganz auf."

_LOGGER = logging.getLogger(__name__)


def _zahl(state: State | None) -> float | None:
    if state is None:
        return None
    try:
        return float(state.state)
    except (TypeError, ValueError):
        return None


class Messung:
    """Ein Paar aus Temperatur- und Feuchtesensor."""

    def __init__(self, temp_id: str, feuchte_id: str) -> None:
        self.temp_id = temp_id
        self.feuchte_id = feuchte_id
        self.t: float | None = None
        self.rh: float | None = None

    def lesen(self, hass: HomeAssistant) -> None:
        self.t = _zahl(hass.states.get(self.temp_id))
        rh = _zahl(hass.states.get(self.feuchte_id))
        self.rh = None if rh is None else min(max(rh, 1.0), 100.0)

    @property
    def gueltig(self) -> bool:
        return self.t is not None and self.rh is not None

    @property
    def taupunkt(self) -> float | None:
        return round(calc.taupunkt(self.t, self.rh), 1) if self.gueltig else None

    @property
    def abs_feuchte(self) -> float | None:
        return round(calc.abs_feuchte(self.t, self.rh), 2) if self.gueltig else None


class Raum(Messung):
    """Ein überwachter Raum (Subentry)."""

    def __init__(self, sid: str, data: dict, bereich: str | None) -> None:
        super().__init__(data[CONF_TEMP], data[CONF_FEUCHTE])
        self.sid = sid
        self.name: str = data[CONF_NAME]
        self.modus: str = data.get(CONF_MODUS, MODUS_LUEFTEN)
        self.bereich = bereich
        self.ansage_geraete: list[str] = list(data.get(CONF_ANSAGE) or [])
        self.fenster: list[str] = list(data.get(CONF_FENSTER) or [])
        # Regler (werden von Number-/Switch-Entitäten wiederhergestellt)
        self.kalibrierung = STD_KALIBRIERUNG
        self.grenzwert = STD_GRENZWERT
        self.verzoegerung_h = STD_VERZ_H
        self.benachrichtigen = True
        self.ansage = True
        self.ansage_seit: datetime | None = None
        self.angesagt: str | None = None
        self.angesagt_um: datetime | None = None

    def fenster_offen(self, hass: HomeAssistant) -> bool:
        return any((s := hass.states.get(f)) is not None and s.state in OFFEN for f in self.fenster)
        # Ergebnisse / Zustand
        self.wandtemp: float | None = None
        self.wandfeuchte: float | None = None
        self.bewertung: calc.Bewertung | None = None
        self.ueber_seit: datetime | None = None
        self.alarm_seit: datetime | None = None
        self.gemeldet: str | None = None

    def berechnen(self, aussen: Messung, ziel: float, dmin: float, now: datetime) -> None:
        if not self.gueltig:
            self.wandtemp = self.wandfeuchte = self.bewertung = None
            return
        if aussen.t is not None:
            self.wandtemp = round(calc.wandtemp(self.t, aussen.t, self.kalibrierung), 1)
            self.wandfeuchte = round(calc.wandfeuchte(self.t, self.rh, self.wandtemp))
        else:
            self.wandtemp = self.wandfeuchte = None
        if self.modus == MODUS_ENTFEUCHTER:
            if self.rh >= self.grenzwert:
                self.ueber_seit = self.ueber_seit or now
            elif self.rh < self.grenzwert - 2:  # 2 % Hysterese
                self.ueber_seit = None
        else:
            self.ueber_seit = None
        vorher = bool(self.bewertung and self.bewertung.lueften_moeglich)
        self.bewertung = calc.bewerten(
            rh_in=self.rh, ah_in=calc.abs_feuchte(self.t, self.rh),
            ah_out=aussen.abs_feuchte, t_out=aussen.t, wand=self.wandfeuchte, t_wand=self.wandtemp,
            ziel=ziel, dmin=dmin, vorher=vorher, modus=self.modus, ueber_seit=self.ueber_seit,
            grenzwert=self.grenzwert, verz_h=self.verzoegerung_h, now=now,
        )


class Feuchtewarner:
    """Ein Feuchtewarner (Config-Entry) mit Außensensor und beliebig vielen Räumen."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        o = entry.options
        self.aussen = Messung(o[CONF_AUSSEN_TEMP], o[CONF_AUSSEN_FEUCHTE])
        self.notify_dienste: list[str] = list(o.get(CONF_NOTIFY, []))
        self.ruhe_von = dt_util.parse_time(o.get(CONF_RUHE_VON, "22:00:00")) or time(22)
        self.ruhe_bis = dt_util.parse_time(o.get(CONF_RUHE_BIS, "07:00:00")) or time(7)
        self.verzoegerung_min = float(o.get(CONF_VERZOEGERUNG, STD_VERZ_MIN))
        self.wiederholen_min = float(o.get(CONF_WIEDERHOLEN, 0))
        self.ziel_rf = STD_ZIEL_RF
        self.min_diff = STD_MIN_DIFF
        self.benachrichtigen = True
        self.signal = f"{DOMAIN}_{entry.entry_id}_update"
        self.raeume: dict[str, Raum] = {
            sid: Raum(sid, dict(sub.data), self._bereich(sub.data[CONF_TEMP]))
            for sid, sub in entry.subentries.items() if sub.subentry_type == SUBENTRY_RAUM
        }
        self._abmelden: list = []
        self._gestartet = False

    def _bereich(self, entity_id: str) -> str | None:
        ent = er.async_get(self.hass).async_get(entity_id)
        if ent is None:
            return None
        area_id = ent.area_id
        if area_id is None and ent.device_id:
            dev = dr.async_get(self.hass).async_get(ent.device_id)
            area_id = dev.area_id if dev else None
        area = ar.async_get(self.hass).async_get_area(area_id) if area_id else None
        return area.name if area else None

    def erwartete_unique_ids(self) -> set[str]:
        eid = self.entry.entry_id
        ids = {f"{eid}_{k}" for k in ("aussen_taupunkt", "aussen_absolute_feuchte", "ziel_rf",
                                       "min_differenz", "benachrichtigung")}
        for sid, r in self.raeume.items():
            keys = ["taupunkt", "absolute_feuchte", "wandfeuchte", "empfehlung", "warnung",
                    "kalibrierung", "benachrichtigung"]
            if r.modus == MODUS_ENTFEUCHTER:
                keys += ["grenzwert", "verzoegerung"]
            if r.ansage_geraete:
                keys.append("ansage")
            ids |= {f"{sid}_{k}" for k in keys}
        return ids

    # ---------------- Lebenszyklus ----------------
    @callback
    def start(self) -> None:
        quellen = {self.aussen.temp_id, self.aussen.feuchte_id}
        for r in self.raeume.values():
            quellen |= {r.temp_id, r.feuchte_id, *r.fenster}
        self._abmelden.append(async_track_state_change_event(self.hass, list(quellen), self._bei_aenderung))
        self._abmelden.append(async_track_time_interval(self.hass, self._bei_aenderung, timedelta(minutes=1)))
        self._gestartet = True
        self.aktualisieren()

    @callback
    def stop(self) -> None:
        for ab in self._abmelden:
            ab()
        self._abmelden.clear()
        self._gestartet = False

    @callback
    def _bei_aenderung(self, _: Event | datetime | None = None) -> None:
        self.aktualisieren()

    @callback
    def aktualisieren(self) -> None:
        """Alles neu berechnen und Entitäten benachrichtigen."""
        if not self._gestartet:
            return
        now = dt_util.now()
        self.aussen.lesen(self.hass)
        for r in self.raeume.values():
            r.lesen(self.hass)
            r.berechnen(self.aussen, self.ziel_rf, self.min_diff, now)
        self._melden(now)
        self._ansagen(now)
        async_dispatcher_send(self.hass, self.signal)

    # ---------------- Benachrichtigungen ----------------
    def _ruhezeit(self, now: datetime) -> bool:
        t = now.time()
        if self.ruhe_von == self.ruhe_bis:
            return False
        if self.ruhe_von < self.ruhe_bis:
            return self.ruhe_von <= t < self.ruhe_bis
        return t >= self.ruhe_von or t < self.ruhe_bis

    def _melden(self, now: datetime) -> None:
        for r in self.raeume.values():
            status = r.bewertung.status if r.bewertung else None
            if status not in ALARM:
                if r.gemeldet:
                    self._senden(r, None)
                    r.gemeldet = None
                r.alarm_seit = None
                continue
            r.alarm_seit = r.alarm_seit or now
            if r.gemeldet == status:
                continue
            verz = 0 if status == ST_VOLL else self.verzoegerung_min  # Behälter hat eigene Verzögerung
            if now - r.alarm_seit < timedelta(minutes=verz):
                continue
            if not (self.benachrichtigen and r.benachrichtigen and self.notify_dienste) or self._ruhezeit(now):
                continue  # wird nachgeholt, sobald erlaubt
            self._senden(r, status)
            r.gemeldet = status

    def _ansagen(self, now: datetime) -> None:
        """Sprachansage über Alexa-Echos im Raum (Alexa Media Player)."""
        for r in self.raeume.values():
            if not r.ansage_geraete:
                continue
            b = r.bewertung
            if b is None or b.status not in ANSAGE:
                r.ansage_seit = r.angesagt = r.angesagt_um = None
                continue
            r.ansage_seit = r.ansage_seit or now
            verz = 0 if b.status == ST_VOLL else self.verzoegerung_min
            if now - r.ansage_seit < timedelta(minutes=verz):
                continue
            wiederholung = (self.wiederholen_min > 0 and r.angesagt_um is not None
                            and now - r.angesagt_um >= timedelta(minutes=self.wiederholen_min))
            if r.angesagt == b.status and not wiederholung:
                continue
            if not (self.benachrichtigen and r.ansage) or self._ruhezeit(now) or r.fenster_offen(self.hass):
                continue
            if not self.hass.services.has_service("notify", "alexa_media"):
                _LOGGER.warning("Alexa-Ansage nicht möglich: notify.alexa_media fehlt (Alexa Media Player)")
                continue
            self.hass.async_create_task(self.hass.services.async_call(
                "notify", "alexa_media",
                {"message": ansage_text(r.name, b), "target": list(r.ansage_geraete),
                 "data": {"type": "announce"}},
                blocking=False))
            r.angesagt, r.angesagt_um = b.status, now

    def _senden(self, r: Raum, status: str | None) -> None:
        tag = f"{DOMAIN}_{r.sid}"
        if status is None:
            daten = {"message": "clear_notification", "data": {"tag": tag}}
        else:
            daten = {"title": f"{r.name}: {STATUS_TEXT[status]}", "message": r.bewertung.hinweis,
                     "data": {"tag": tag}}
        for dienst in self.notify_dienste:
            if not self.hass.services.has_service("notify", dienst):
                _LOGGER.warning("Benachrichtigungsdienst notify.%s gibt es nicht (mehr)", dienst)
                continue
            self.hass.async_create_task(
                self.hass.services.async_call("notify", dienst, dict(daten), blocking=False))
