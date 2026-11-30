"""Sensoren: Taupunkt, absolute Feuchte, Wandfeuchte, Empfehlung."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from . import FeuchtewarnerEntry
from .const import STATUS
from .coordinator import Feuchtewarner, Messung, Raum
from .entity import FwEntity

G_M3 = "g/m³"


async def async_setup_entry(
    hass: HomeAssistant, entry: FeuchtewarnerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    fw = entry.runtime_data
    async_add_entities([
        Taupunkt(fw, "aussen_taupunkt", fw.aussen),
        AbsFeuchte(fw, "aussen_absolute_feuchte", fw.aussen),
    ])
    for sid, raum in fw.raeume.items():
        async_add_entities([
            Taupunkt(fw, "taupunkt", raum, raum),
            AbsFeuchte(fw, "absolute_feuchte", raum, raum),
            Wandfeuchte(fw, "wandfeuchte", raum),
            Empfehlung(fw, "empfehlung", raum),
        ], config_subentry_id=sid)


class _Messwert(FwEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, fw: Feuchtewarner, key: str, messung: Messung, raum: Raum | None = None) -> None:
        super().__init__(fw, key, raum)
        self.messung = messung

    @property
    def available(self) -> bool:
        return self.messung.gueltig

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"quelle_temperatur": self.messung.temp_id, "quelle_luftfeuchte": self.messung.feuchte_id}


class Taupunkt(_Messwert):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_icon = "mdi:thermometer-water"

    @property
    def native_value(self) -> float | None:
        return self.messung.taupunkt


class AbsFeuchte(_Messwert):
    _attr_native_unit_of_measurement = G_M3
    _attr_icon = "mdi:water"
    _attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float | None:
        return self.messung.abs_feuchte


class Wandfeuchte(FwEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:wall"

    @property
    def available(self) -> bool:
        return self.raum.wandfeuchte is not None

    @property
    def native_value(self) -> float | None:
        return self.raum.wandfeuchte

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"wandtemperatur": self.raum.wandtemp, "kalibrierung": self.raum.kalibrierung}


class Empfehlung(FwEntity, SensorEntity, RestoreEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUS

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Laufende Behälter-Zeitmessung und gesendete Meldung über Neustarts retten
        if (last := await self.async_get_last_state()) is not None:
            if seit := last.attributes.get("ueber_grenzwert_seit"):
                self.raum.ueber_seit = dt_util.parse_datetime(seit)
            self.raum.gemeldet = last.attributes.get("gemeldet")
            self.raum.angesagt = last.attributes.get("angesagt")
            if um := last.attributes.get("angesagt_um"):
                self.raum.angesagt_um = dt_util.parse_datetime(um)

    @property
    def available(self) -> bool:
        return self.raum.bewertung is not None

    @property
    def native_value(self) -> str | None:
        return self.raum.bewertung.status if self.raum.bewertung else None

    @property
    def icon(self) -> str:
        return {
            "ok": "mdi:check-circle-outline", "lueften_empfohlen": "mdi:window-open",
            "lueften_dringend": "mdi:window-open-variant", "nicht_lueften": "mdi:window-closed-variant",
            "schimmelgefahr": "mdi:alert-octagon", "feuchte_steigt": "mdi:trending-up",
            "behaelter_voll": "mdi:cup-water",
        }.get(self.native_value, "mdi:help-circle-outline")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        b, r = self.raum.bewertung, self.raum
        return {
            "hinweis": b.hinweis if b else None,
            "differenz": b.differenz if b else None,
            "lueften_moeglich": b.lueften_moeglich if b else None,
            "dauer_min": b.dauer_min if b else None,
            "modus": r.modus,
            "quelle_temperatur": r.temp_id,
            "quelle_luftfeuchte": r.feuchte_id,
            "ueber_grenzwert_seit": r.ueber_seit.isoformat() if r.ueber_seit else None,
            "gemeldet": r.gemeldet,
            "angesagt": r.angesagt,
            "angesagt_um": r.angesagt_um.isoformat() if r.angesagt_um else None,
        }
