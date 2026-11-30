"""Regler: Zielwert, Mindestdifferenz, Wand-Kalibrierung, Entfeuchter-Grenzwert und -Verzögerung."""
from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FeuchtewarnerEntry
from .const import MODUS_ENTFEUCHTER
from .coordinator import Feuchtewarner, Raum
from .entity import FwEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FeuchtewarnerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    fw = entry.runtime_data
    async_add_entities([
        Regler(fw, "ziel_rf", fw, "ziel_rf", 40, 80, 1, PERCENTAGE, "mdi:water-percent"),
        Regler(fw, "min_differenz", fw, "min_diff", 0.2, 3.0, 0.1, "g/m³", "mdi:delta"),
    ])
    for sid, raum in fw.raeume.items():
        ents = [Regler(fw, "kalibrierung", raum, "kalibrierung", 1.0, 3.0, 0.05, None, "mdi:wall", raum)]
        if raum.modus == MODUS_ENTFEUCHTER:
            ents += [
                Regler(fw, "grenzwert", raum, "grenzwert", 40, 90, 1, PERCENTAGE, "mdi:water-alert", raum),
                Regler(fw, "verzoegerung", raum, "verzoegerung_h", 0.5, 12, 0.5, UnitOfTime.HOURS,
                       "mdi:timer-sand", raum),
            ]
        async_add_entities(ents, config_subentry_id=sid)


class Regler(FwEntity, RestoreNumber):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, fw: Feuchtewarner, key: str, ziel: object, attr: str, minimum: float,
                 maximum: float, schritt: float, einheit: str | None, icon: str,
                 raum: Raum | None = None) -> None:
        super().__init__(fw, key, raum)
        self._ziel, self._attr = ziel, attr
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = schritt
        self._attr_native_unit_of_measurement = einheit
        self._attr_icon = icon

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) and last.native_value is not None:
            setattr(self._ziel, self._attr, float(last.native_value))
            self.fw.aktualisieren()

    @property
    def native_value(self) -> float:
        return getattr(self._ziel, self._attr)

    async def async_set_native_value(self, value: float) -> None:
        setattr(self._ziel, self._attr, float(value))
        self.fw.aktualisieren()
        self.async_write_ha_state()
