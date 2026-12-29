"""Pravidelné čtení."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import AtreaAuthError, AtreaClient, AtreaData, AtreaError, AtreaLayout
from .api import AtreaSessionError, PowerControl, find_power_control
from .const import CONF_UNIT, CONFIRM_POLL, CONFIRM_WAIT, DOMAIN, FAST_FOR
from .const import FAST_INTERVAL, MIN_POWER, MODE_REGISTER, SCAN_INTERVAL, STALE_AFTER

_LOGGER = logging.getLogger(__name__)

type AtreaConfigEntry = ConfigEntry[AtreaCoordinator]


class AtreaCoordinator(DataUpdateCoordinator[AtreaData]):
    """Drží relaci a poslední hodnoty."""

    config_entry: AtreaConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: AtreaConfigEntry, client: AtreaClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        self.ident: str = entry.data[CONF_UNIT]
        self.layout: AtreaLayout | None = None
        self._lock = asyncio.Lock()
        self._stamp: str | None = None
        self._moved: datetime | None = None
        self._fast_until: datetime | None = None

    def _read_faster(self) -> None:
        """Chvíli číst častěji, než se jednotka po změně ustálí."""
        self._fast_until = dt_util.utcnow() + FAST_FOR
        self.update_interval = FAST_INTERVAL

    async def _read(self) -> AtreaData:
        if not self.client.has_session:
            await self.client.async_connect(self.ident)
        if self.layout is None:
            self.layout = await self.client.async_layout(self.ident)
        return await self.client.async_data(self.ident)

    @property
    def power_control(self) -> PowerControl | None:
        """Jak zapsat výkon, pokud to jednotka umí."""
        if self.layout is None or self.data is None:
            return None
        return find_power_control(self.layout, self.data.registers)

    async def async_set_power(self, value: int) -> None:
        """Zapsat výkon jednou a počkat, až ho jednotka potvrdí."""
        if not MIN_POWER <= value <= 100:
            raise HomeAssistantError(f"Výkon musí být {MIN_POWER} až 100 %")
        async with self._lock:
            try:
                data = await self._read_fresh()
                control = find_power_control(self.layout, data.registers)
                if control is None:
                    raise HomeAssistantError("Tahle jednotka zápis výkonu nepodporuje")
                values = {control.target: value}
                # Týdenní program se jen dočasně přebije, stejně jako na portálu.
                if data.registers[control.schedule] == 1:
                    values[control.schedule] = 2
                await self.client.async_write(self.ident, values)
                self._read_faster()
                for _ in range(CONFIRM_WAIT // CONFIRM_POLL):
                    await asyncio.sleep(CONFIRM_POLL)
                    data = await self.client.async_data(self.ident)
                    if data.registers.get(control.target) == value:
                        self.async_set_updated_data(data)
                        return
            except AtreaError as err:
                raise HomeAssistantError(
                    f"Nevím, jestli jednotka výkon změnila: {err}"
                ) from err
        self.async_set_updated_data(data)
        raise HomeAssistantError("Jednotka změnu výkonu nepotvrdila")

    async def _read_fresh(self) -> AtreaData:
        """Přečíst hodnoty, při vypršení relace ji jednou obnovit."""
        try:
            return await self._read()
        except AtreaSessionError:
            self.client.drop_session()
            return await self._read()

    async def _async_update_data(self) -> AtreaData:
        if self._fast_until is not None and dt_util.utcnow() >= self._fast_until:
            self._fast_until = None
            self.update_interval = SCAN_INTERVAL
        try:
            async with self._lock:
                data = await self._read_fresh()
        except AtreaAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AtreaError as err:
            self.client.drop_session()
            raise UpdateFailed(str(err)) from err

        now = dt_util.utcnow()
        if self.data is not None and data.registers.get(
            MODE_REGISTER
        ) != self.data.registers.get(MODE_REGISTER):
            self._read_faster()
        if data.timestamp != self._stamp or self._moved is None:
            self._stamp, self._moved = data.timestamp, now
        elif now - self._moved > STALE_AFTER:
            self.client.drop_session()
            raise UpdateFailed("Jednotka přestala posílat čerstvá data")
        return data
