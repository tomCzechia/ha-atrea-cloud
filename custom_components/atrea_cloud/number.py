"""Výkon větrání v procentech."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MIN_POWER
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
        async_add_entities([AtreaPowerNumber(entry.runtime_data, "power_target")])


class AtreaPowerNumber(AtreaEntity, NumberEntity):
    """Nastavený výkon."""

    _attr_native_min_value = MIN_POWER
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> int | None:
        """Nastavená hodnota, ne okamžitý výkon."""
        if (control := self.coordinator.power_control) is None:
            return None
        return self.coordinator.data.registers.get(control.target)

    async def async_set_native_value(self, value: float) -> None:
        """Zapsat."""
        await self.coordinator.async_set_power(round(value))
