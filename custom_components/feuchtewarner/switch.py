"""Schalter: Benachrichtigungen gesamt und je Raum, Alexa-Ansage je Raum."""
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
    async_add_entities([Schalter(fw, "benachrichtigung", fw, "benachrichtigen", "mdi:bell-ring")])
    for sid, raum in fw.raeume.items():
        ents = [Schalter(fw, "benachrichtigung", raum, "benachrichtigen", "mdi:bell-ring", raum)]
        if raum.ansage_geraete:
            ents.append(Schalter(fw, "ansage", raum, "ansage", "mdi:account-voice", raum))
        async_add_entities(ents, config_subentry_id=sid)


class Schalter(FwEntity, SwitchEntity, RestoreEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, fw: Feuchtewarner, key: str, ziel: Feuchtewarner | Raum, attr: str, icon: str,
                 raum: Raum | None = None) -> None:
        super().__init__(fw, key, raum)
        self._ziel, self._attr = ziel, attr
        self._attr_icon = icon

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            setattr(self._ziel, self._attr, last.state != STATE_OFF)

    @property
    def is_on(self) -> bool:
        return getattr(self._ziel, self._attr)

    async def async_turn_on(self, **kwargs: Any) -> None:
        setattr(self._ziel, self._attr, True)
        self.fw.aktualisieren()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        setattr(self._ziel, self._attr, False)
        self.async_write_ha_state()
