"""Atrea Cloud."""

from __future__ import annotations

from aiohttp import DummyCookieJar

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import AtreaClient
from .coordinator import AtreaConfigEntry, AtreaCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: AtreaConfigEntry) -> bool:
    """Spustit."""
    client = AtreaClient(
        async_create_clientsession(hass, cookie_jar=DummyCookieJar()),
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    coordinator = AtreaCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AtreaConfigEntry) -> bool:
    """Zastavit."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
