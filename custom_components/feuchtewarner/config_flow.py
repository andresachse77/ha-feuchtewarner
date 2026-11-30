"""Einrichtung über die Oberfläche: Hub (Außensensor, Benachrichtigung) und Räume als Unter-Einträge."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow, OptionsFlow, SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    EntitySelector, EntitySelectorConfig, NumberSelector, NumberSelectorConfig, NumberSelectorMode,
    SelectSelector, SelectSelectorConfig, SelectSelectorMode, TextSelector, TimeSelector,
)

from .const import (
    CONF_ANSAGE, CONF_AUSSEN_FEUCHTE, CONF_AUSSEN_TEMP, CONF_FENSTER, CONF_FEUCHTE, CONF_MODUS,
    CONF_NAME, CONF_NOTIFY, CONF_RUHE_BIS, CONF_RUHE_VON, CONF_TEMP, CONF_VERZOEGERUNG,
    CONF_WIEDERHOLEN, DOMAIN, MODI, MODUS_LUEFTEN, STD_VERZ_MIN, SUBENTRY_RAUM,
)

TEMP = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="temperature"))
FEUCHTE = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="humidity"))


def _hub_schema(hass: HomeAssistant) -> vol.Schema:
    dienste = sorted(
        d for d in hass.services.async_services_for_domain("notify")
        if d not in ("send_message", "persistent_notification")
    )
    return vol.Schema({
        vol.Required(CONF_AUSSEN_TEMP): TEMP,
        vol.Required(CONF_AUSSEN_FEUCHTE): FEUCHTE,
        vol.Optional(CONF_NOTIFY, default=[]): SelectSelector(SelectSelectorConfig(
            options=dienste, multiple=True, mode=SelectSelectorMode.LIST, custom_value=True)),
        vol.Required(CONF_RUHE_VON, default="22:00:00"): TimeSelector(),
        vol.Required(CONF_RUHE_BIS, default="07:00:00"): TimeSelector(),
        vol.Required(CONF_VERZOEGERUNG, default=STD_VERZ_MIN): NumberSelector(NumberSelectorConfig(
            min=0, max=240, step=5, unit_of_measurement="min", mode=NumberSelectorMode.BOX)),
        vol.Required(CONF_WIEDERHOLEN, default=0): NumberSelector(NumberSelectorConfig(
            min=0, max=240, step=5, unit_of_measurement="min", mode=NumberSelectorMode.BOX)),
    })


RAUM_SCHEMA = vol.Schema({
    vol.Required(CONF_NAME): TextSelector(),
    vol.Required(CONF_TEMP): TEMP,
    vol.Required(CONF_FEUCHTE): FEUCHTE,
    vol.Required(CONF_MODUS, default=MODUS_LUEFTEN): SelectSelector(SelectSelectorConfig(
        options=MODI, translation_key=CONF_MODUS, mode=SelectSelectorMode.LIST)),
    vol.Optional(CONF_ANSAGE): EntitySelector(EntitySelectorConfig(
        domain="media_player", integration="alexa_media", multiple=True)),
    vol.Optional(CONF_FENSTER): EntitySelector(EntitySelectorConfig(
        domain="binary_sensor", device_class=["window", "door", "opening"], multiple=True)),
})


class FeuchtewarnerConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Feuchtewarner", data={}, options=user_input)
        return self.async_show_form(step_id="user", data_schema=_hub_schema(self.hass))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FeuchtewarnerOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_RAUM: RaumFlow}


class FeuchtewarnerOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(_hub_schema(self.hass), self.config_entry.options),
        )


class RaumFlow(ConfigSubentryFlow):
    """Raum hinzufügen / bearbeiten."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        return self.async_show_form(step_id="user", data_schema=RAUM_SCHEMA)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        sub = self._get_reconfigure_subentry()
        if user_input is not None:
            return self.async_update_and_abort(
                self._get_entry(), sub, title=user_input[CONF_NAME], data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(RAUM_SCHEMA, sub.data),
        )
