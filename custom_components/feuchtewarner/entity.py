"""Gemeinsame Basis aller Feuchtewarner-Entitäten."""
from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, MODUS_ENTFEUCHTER, VERSION
from .coordinator import Feuchtewarner, Raum


class FwEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, fw: Feuchtewarner, key: str, raum: Raum | None = None) -> None:
        self.fw = fw
        self.raum = raum
        self._attr_translation_key = key
        if raum is not None:
            self._attr_unique_id = f"{raum.sid}_{key}"
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, raum.sid)},
                name=raum.name,
                manufacturer="Feuchtewarner",
                model="Entfeuchter-Raum" if raum.modus == MODUS_ENTFEUCHTER else "Lüftungs-Raum",
                sw_version=VERSION,
                suggested_area=raum.bereich,
                entry_type=DeviceEntryType.SERVICE,
            )
        else:
            self._attr_unique_id = f"{fw.entry.entry_id}_{key}"
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, fw.entry.entry_id)},
                name="Feuchtewarner",
                manufacturer="Feuchtewarner",
                model="Außen & Einstellungen",
                sw_version=VERSION,
                entry_type=DeviceEntryType.SERVICE,
            )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.fw.signal, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()
