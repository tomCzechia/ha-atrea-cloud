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
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import AtreaLayout, LayoutItem
from .const import CONF_CO2_RANGE, DEFAULT_CO2_RANGE
from .coordinator import AtreaConfigEntry, AtreaCoordinator
from .entity import AtreaEntity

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


# Plynulé vstupy v milivoltech a registry, které říkají, jestli jsou zapnuté.
ANALOG_INPUTS = {"IN1": ("I10203", "H10644"), "IN2": ("I10204", "H10651")}


def _find_co2(layout: AtreaLayout, registers: dict[str, int]) -> str | None:
    """Vstup, který montážník v jednotce pojmenoval CO2."""
    # Při jiném zapojení (H11300) jsou ve stejných registrech teploty.
    if registers.get("H11300") != 0:
        return None
    for name, (register, enabled) in ANALOG_INPUTS.items():
        label = layout.texts.get(name, "").upper().replace("₂", "2")
        if "CO2" in label and register in registers and registers.get(enabled):
            return register
    return None


def _find_flows(registers: dict[str, int]) -> dict[str, str]:
    """Změřený průtok přívodu a odtahu, prohození určuje H10501."""
    if registers.get("H10510") != 0 or not {"I12402", "I12452"} <= set(registers):
        return {}
    if registers.get("H10501") == 1:
        return {"supply_flow": "I12402", "extract_flow": "I12452"}
    if registers.get("H10501") == 2:
        return {"supply_flow": "I12452", "extract_flow": "I12402"}
    return {}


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
    if register := _find_co2(layout, registers):
        entities.append(AtreaCO2(coordinator, register))
    for key, register in _find_flows(registers).items():
        entities.append(AtreaFlow(coordinator, key, register))
    async_add_entities(entities)


class AtreaTemperature(AtreaEntity, SensorEntity):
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


class AtreaPower(AtreaEntity, SensorEntity):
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


class AtreaCO2(AtreaEntity, SensorEntity):
    """Čidlo CO2 zapojené do jednotky, 0 až 10 V."""

    _attr_device_class = SensorDeviceClass.CO2
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "ppm"

    def __init__(self, coordinator, register: str) -> None:
        super().__init__(coordinator, "co2")
        self._register = register
        self._range = coordinator.config_entry.options.get(
            CONF_CO2_RANGE, DEFAULT_CO2_RANGE
        )

    @property
    def native_value(self) -> int | None:
        """Nula voltů znamená odpojené čidlo, ne čistý vzduch."""
        raw = self.coordinator.data.registers.get(self._register)
        return round(raw * self._range / 10000) if raw else None


class AtreaFlow(AtreaEntity, SensorEntity):
    """Změřený průtok v setinách procenta."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator, key: str, register: str) -> None:
        super().__init__(coordinator, key)
        self._register = register

    @property
    def native_value(self) -> float | None:
        """Hodnota."""
        raw = self.coordinator.data.registers.get(self._register)
        return None if raw is None else raw / 100


class AtreaMode(AtreaEntity, SensorEntity):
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


class AtreaStamp(AtreaEntity, SensorEntity):
    """Čas dat podle hodin jednotky."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AtreaCoordinator) -> None:
        super().__init__(coordinator, "unit_time")

    @property
    def native_value(self) -> str | None:
        """Text, protože hodiny jednotky nemusí jít správně."""
        return self.coordinator.data.timestamp or None
