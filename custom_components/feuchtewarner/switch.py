"""Schalter: Benachrichtigungen gesamt und je Raum."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import FeuchtewarnerEntry
from .coordinator import Feuchtewarner, Raum
from .entity import FwEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FeuchtewarnerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    fw = entry.runtime_data
    async_add_entities([Benachrichtigung(fw, fw)])
    for sid, raum in fw.raeume.items():
        async_add_entities([Benachrichtigung(fw, raum, raum)], config_subentry_id=sid)


class Benachrichtigung(FwEntity, SwitchEntity, RestoreEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:bell-ring"

    def __init__(self, fw: Feuchtewarner, ziel: Feuchtewarner | Raum, raum: Raum | None = None) -> None:
        super().__init__(fw, "benachrichtigung", raum)
        self._ziel = ziel

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._ziel.benachrichtigen = last.state != STATE_OFF

    @property
    def is_on(self) -> bool:
        return self._ziel.benachrichtigen

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._ziel.benachrichtigen = True
        self.fw.aktualisieren()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._ziel.benachrichtigen = False
        self.async_write_ha_state()
