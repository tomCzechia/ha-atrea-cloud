"""Přepínač větrání."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PRESETS
from .coordinator import AtreaConfigEntry
from .entity import AtreaEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtreaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Přidat jen u jednotky, která zápis podporuje."""
    if entry.runtime_data.power_control:
        async_add_entities([AtreaPreset(entry.runtime_data, "preset")])


class AtreaPreset(AtreaEntity, SelectEntity):
    """Nízké, standardní a intenzivní větrání."""

    _attr_options = list(PRESETS)

    def _power(self, option: str) -> int:
        options = self.coordinator.config_entry.options
        return int(options.get(option, PRESETS[option]))

    @property
    def current_option(self) -> str | None:
        """Neznámé, když je nastavený jiný výkon."""
        if (control := self.coordinator.power_control) is None:
            return None
        power = self.coordinator.data.registers.get(control.target)
        return next((o for o in PRESETS if self._power(o) == power), None)

    async def async_select_option(self, option: str) -> None:
        """Přepnout."""
        await self.coordinator.async_set_power(self._power(option))
