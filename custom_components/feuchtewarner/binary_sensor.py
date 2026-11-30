"""Binärsensor „Warnung“ je Raum – praktisch für eigene Automationen."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FeuchtewarnerEntry
from .const import ALARM
from .entity import FwEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FeuchtewarnerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    fw = entry.runtime_data
    for sid, raum in fw.raeume.items():
        async_add_entities([Warnung(fw, "warnung", raum)], config_subentry_id=sid)


class Warnung(FwEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def available(self) -> bool:
        return self.raum.bewertung is not None

    @property
    def is_on(self) -> bool:
        return bool(self.raum.bewertung and self.raum.bewertung.status in ALARM)
