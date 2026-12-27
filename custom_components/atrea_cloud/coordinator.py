"""Pravidelné čtení."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import AtreaAuthError, AtreaClient, AtreaData, AtreaError, AtreaLayout
from .api import AtreaSessionError
from .const import CONF_UNIT, DOMAIN, SCAN_INTERVAL, STALE_AFTER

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
        self._stamp: str | None = None
        self._moved: datetime | None = None

    async def _read(self) -> AtreaData:
        if not self.client.has_session:
            await self.client.async_connect(self.ident)
        if self.layout is None:
            self.layout = await self.client.async_layout(self.ident)
        return await self.client.async_data(self.ident)

    async def _async_update_data(self) -> AtreaData:
        try:
            try:
                data = await self._read()
            except AtreaSessionError:
                self.client.drop_session()
                data = await self._read()
        except AtreaAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AtreaError as err:
            self.client.drop_session()
            raise UpdateFailed(str(err)) from err

        now = dt_util.utcnow()
        if data.timestamp != self._stamp or self._moved is None:
            self._stamp, self._moved = data.timestamp, now
        elif now - self._moved > STALE_AFTER:
            self.client.drop_session()
            raise UpdateFailed("Jednotka přestala posílat čerstvá data")
        return data
