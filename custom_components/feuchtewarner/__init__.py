"""Feuchtewarner: Taupunkt, Lüftungsempfehlung, Schimmel- und Entfeuchter-Warnung."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, VERSION
from .coordinator import Feuchtewarner

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
STRATEGY_URL = "/feuchtewarner_static/feuchtewarner-strategy.js"

type FeuchtewarnerEntry = ConfigEntry[Feuchtewarner]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Dashboard-Strategie (automatisches Dashboard) bereitstellen."""
    if "frontend" not in hass.config.components or getattr(hass, "http", None) is None:
        return True
    pfad = Path(__file__).parent / "frontend" / "feuchtewarner-strategy.js"
    await hass.http.async_register_static_paths([StaticPathConfig(STRATEGY_URL, str(pfad), False)])
    add_extra_js_url(hass, f"{STRATEGY_URL}?v={VERSION}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FeuchtewarnerEntry) -> bool:
    fw = Feuchtewarner(hass, entry)
    entry.runtime_data = fw
    _aufraeumen(hass, entry, fw)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    fw.start()
    entry.async_on_unload(fw.stop)
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FeuchtewarnerEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _neu_laden(hass: HomeAssistant, entry: FeuchtewarnerEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _aufraeumen(hass: HomeAssistant, entry: FeuchtewarnerEntry, fw: Feuchtewarner) -> None:
    """Entitäten entfernen, die es nach einer Raumänderung nicht mehr gibt; Gerätenamen nachziehen."""
    ent_reg = er.async_get(hass)
    erwartet = fw.erwartete_unique_ids()
    for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if ent.unique_id not in erwartet:
            ent_reg.async_remove(ent.entity_id)
    dev_reg = dr.async_get(hass)
    for sid, raum in fw.raeume.items():
        dev = dev_reg.async_get_device(identifiers={(DOMAIN, sid)})
        if dev and dev.name != raum.name:
            dev_reg.async_update_device(dev.id, name=raum.name)
