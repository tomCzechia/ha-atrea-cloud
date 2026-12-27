"""Senzory."""

from __future__ import annotations

import re

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import LayoutItem
from .const import DOMAIN
from .coordinator import AtreaConfigEntry, AtreaCoordinator

PARALLEL_UPDATES = 0

TEMPERATURES = {
    "$outdoorTemp": "outdoor_temperature",
    "$indoorTemp": "indoor_temperature",
    "$inletTemp": "inlet_temperature",
    "$requiredTemp": "required_temperature",
}
# 126,0 °C jednotka posílá, když čidlo chybí.
MISSING_SENSOR = 1260

MODES = {
    "$off": "Vypnuto",
    "$modeAuto": "Automat",
    "$ventilation": "Větrání",
    "$ventCirc": "Větrání s cirkulací",
    "$circulation": "Cirkulace",
    "$nightBefCool": "Noční předchlazení",
    "$disbalance": "Rozvážení",
    "$overPrVent": "Přetlak",
    "$startUp": "Náběh",
    "$runDown": "Doběh",
}


def _is_plain(item: LayoutItem) -> bool:
    """Zobrazení závislé na jiných registrech neodhadujeme."""
    return set(re.findall(r"[A-Z]\d{5}", item.display)) <= {item.register}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtreaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Přidat jen to, co jednotka opravdu nabízí."""
    coordinator = entry.runtime_data
    layout, registers = coordinator.layout, coordinator.data.registers
    entities: list[AtreaEntity] = [AtreaStamp(coordinator)]
    for title, key in TEMPERATURES.items():
        item = layout.find(title)
        if item and item.register in registers and _is_plain(item):
            entities.append(AtreaTemperature(coordinator, key, item))
    if (item := layout.find("$currentPower")) and item.register in registers:
        entities.append(AtreaPower(coordinator, item))
    if (item := layout.find("$currentMode")) and item.register in registers:
        entities.append(AtreaMode(coordinator, item))
    async_add_entities(entities)


class AtreaEntity(CoordinatorEntity[AtreaCoordinator], SensorEntity):
    """Společný základ."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AtreaCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.ident}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.ident)},
            name="Rekuperace",
            manufacturer="ATREA",
            model="RD5",
            entry_type=DeviceEntryType.SERVICE,
        )


class AtreaTemperature(AtreaEntity):
    """Teplota v desetinách stupně."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator, key: str, item: LayoutItem) -> None:
        super().__init__(coordinator, key)
        self._register = item.register

    @property
    def native_value(self) -> float | None:
        """Převést se znaménkem."""
        raw = self.coordinator.data.registers.get(self._register)
        if raw is None or raw == MISSING_SENSOR:
            return None
        return (raw - 65536 if raw > 32767 else raw) / 10


class AtreaPower(AtreaEntity):
    """Aktuální výkon větrání."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, item: LayoutItem) -> None:
        super().__init__(coordinator, "power")
        self._register = item.register
        # Procenta platí jen při přímém řízení otáček nebo stálém průtoku.
        if coordinator.data.registers.get("H10510") in (0, 1):
            self._attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self) -> int | None:
        """Hodnota."""
        return self.coordinator.data.registers.get(self._register)


class AtreaMode(AtreaEntity):
    """Aktuální režim."""

    def __init__(self, coordinator, item: LayoutItem) -> None:
        super().__init__(coordinator, "mode")
        self._register = item.register
        found = re.search(r"values\.([A-Z]\d{5})", item.display)
        self._switch = found[1] if found else None

    def _label(self, table: str, value: int) -> str:
        layout = self.coordinator.layout
        title = layout.options.get(table, {}).get(str(value), "")
        return MODES.get(title) or layout.texts.get(title) or f"Režim {value}"

    @property
    def native_value(self) -> str | None:
        """Vstup (vypínač, čidlo) má přednost před běžným režimem."""
        registers = self.coordinator.data.registers
        if self._switch and (value := registers.get(self._switch, 0)) > 0:
            return self._label("ModeText", value)
        value = registers.get(self._register)
        return None if value is None else self._label("Mode", value)


class AtreaStamp(AtreaEntity):
    """Čas dat podle hodin jednotky."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AtreaCoordinator) -> None:
        super().__init__(coordinator, "unit_time")

    @property
    def native_value(self) -> str | None:
        """Text, protože hodiny jednotky nemusí jít správně."""
        return self.coordinator.data.timestamp or None
