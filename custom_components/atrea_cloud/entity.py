"""Společný základ entit."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AtreaCoordinator


class AtreaEntity(CoordinatorEntity[AtreaCoordinator]):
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
