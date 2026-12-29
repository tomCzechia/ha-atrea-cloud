"""Přidání integrace."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aiohttp import DummyCookieJar
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import AtreaAuthError, AtreaClient, AtreaError, AtreaUnit
from .const import CONF_CO2_RANGE, CONF_UNIT, DEFAULT_CO2_RANGE, DOMAIN, MIN_POWER
from .const import PRESETS

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class AtreaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Průvodce."""

    VERSION = 1

    def __init__(self) -> None:
        self._login: dict[str, str] = {}
        self._units: list[AtreaUnit] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> AtreaOptionsFlow:
        """Nastavení výkonů."""
        return AtreaOptionsFlow()

    async def _check(self, username: str, password: str) -> dict[str, str]:
        client = AtreaClient(
            async_create_clientsession(self.hass, cookie_jar=DummyCookieJar()),
            username,
            password,
        )
        try:
            await client.async_login()
            self._units = await client.async_units()
        except AtreaAuthError:
            return {"base": "invalid_auth"}
        except AtreaError:
            return {"base": "cannot_connect"}
        return {} if self._units else {"base": "no_units"}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Jméno a heslo."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._check(
                user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if not errors:
                self._login = user_input
                if len(self._units) == 1:
                    return await self._create(self._units[0])
                return await self.async_step_unit()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_USERNAME): str,
                        vol.Required(CONF_PASSWORD): PASSWORD,
                    }
                ),
                {CONF_USERNAME: (user_input or {}).get(CONF_USERNAME, "")},
            ),
            errors=errors,
        )

    async def async_step_unit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Výběr, když je jednotek víc."""
        if user_input is not None:
            return await self._create(
                next(u for u in self._units if u.ident == user_input[CONF_UNIT])
            )
        options = [SelectOptionDict(value=u.ident, label=u.title) for u in self._units]
        return self.async_show_form(
            step_id="unit",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_UNIT): SelectSelector(
                        SelectSelectorConfig(options=options)
                    )
                }
            ),
        )

    async def _create(self, unit: AtreaUnit) -> ConfigFlowResult:
        await self.async_set_unique_id(unit.ident)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=unit.title, data={**self._login, CONF_UNIT: unit.ident}
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Heslo přestalo platit."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Zadat nové heslo."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._check(
                entry.data[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}),
            errors=errors,
        )


class AtreaOptionsFlow(OptionsFlowWithReload):
    """Kolik procent znamená které větrání."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Tři výkony, každý jiný, a rozsah čidla CO2."""
        errors: dict[str, str] = {}
        if user_input is not None:
            values = {key: int(user_input[key]) for key in (*PRESETS, CONF_CO2_RANGE)}
            if values["low"] < values["standard"] < values["high"]:
                return self.async_create_entry(data=values)
            errors["base"] = "order"
        power = NumberSelector(
            NumberSelectorConfig(
                min=MIN_POWER, max=100, step=1, unit_of_measurement="%"
            )
        )
        co2_range = NumberSelector(
            NumberSelectorConfig(
                min=1000, max=10000, step=500, unit_of_measurement="ppm"
            )
        )
        current = user_input or {
            **PRESETS,
            CONF_CO2_RANGE: DEFAULT_CO2_RANGE,
            **self.config_entry.options,
        }
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    **{vol.Required(k, default=current[k]): power for k in PRESETS},
                    vol.Required(
                        CONF_CO2_RANGE, default=current[CONF_CO2_RANGE]
                    ): co2_range,
                }
            ),
            errors=errors,
        )
