"""Závady jednotky."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AtreaConfigEntry, AtreaCoordinator
from .entity import AtreaEntity

PARALLEL_UPDATES = 0


def _faults(registers: dict[str, int]) -> list[str]:
    """Hlášení jsou v bloku D11100 až D11199."""
    return sorted(
        name for name, value in registers.items() if name.startswith("D111") and value
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtreaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Přidat, když jednotka hlášení posílá."""
    coordinator = entry.runtime_data
    if any(name.startswith("D111") for name in coordinator.data.registers):
        async_add_entities([AtreaFault(coordinator)])


class AtreaFault(AtreaEntity, BinarySensorEntity):
    """Aspoň jedno hlášení je aktivní."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: AtreaCoordinator) -> None:
        super().__init__(coordinator, "fault")

    @property
    def is_on(self) -> bool:
        """Stav."""
        return bool(_faults(self.coordinator.data.registers))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Čísla hlášení pro servis."""
        return {"codes": _faults(self.coordinator.data.registers)}
