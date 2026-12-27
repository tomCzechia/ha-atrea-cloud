"""Podklad pro doladění: popis obrazovky a hodnoty, bez účtu a čísla jednotky."""

from __future__ import annotations

from dataclasses import asdict
import re
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import AtreaConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AtreaConfigEntry
) -> dict[str, Any]:
    """Hodnoty jen u registrů z obrazovky a provozních bloků, jinde pouze názvy."""
    coordinator = entry.runtime_data
    layout, registers = coordinator.layout, coordinator.data.registers
    items = [asdict(item) for item in layout.items]
    shown = set(re.findall(r"[A-Z]\d{5}", str(items)))
    values = {
        name: value
        for name, value in registers.items()
        if name in shown or "10000" <= name[1:] <= "11999"
    }
    return {
        "layout": items,
        "options": layout.options,
        "values": values,
        "other_registers": sorted(set(registers) - set(values)),
    }
