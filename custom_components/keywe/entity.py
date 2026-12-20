"""Base entity for KeyWe."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import KeyWeCoordinator


class KeyWeEntity(CoordinatorEntity[KeyWeCoordinator]):
    """Entity tied to one lock."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: KeyWeCoordinator, key: str) -> None:
        """Set unique ID and device info."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            manufacturer="KeyWe",
            name=entry.title,
        )
