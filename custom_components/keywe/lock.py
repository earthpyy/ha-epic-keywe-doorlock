"""Lock platform."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KeyWeConfigEntry, KeyWeCoordinator
from .entity import KeyWeEntity
from .errors import KeyWeError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KeyWeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the lock entity."""
    async_add_entities([KeyWeLock(entry.runtime_data)])


class KeyWeLock(KeyWeEntity, LockEntity):
    """The door lock."""

    _attr_name = None

    def __init__(self, coordinator: KeyWeCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "lock")

    @property
    def is_locked(self) -> bool:
        """Return true if the bolt is locked."""
        return self.coordinator.data.locked

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the door."""
        try:
            await self.coordinator.async_lock()
        except KeyWeError as err:
            raise HomeAssistantError(f"Failed to lock: {err}") from err

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the door."""
        try:
            await self.coordinator.async_unlock()
        except KeyWeError as err:
            raise HomeAssistantError(f"Failed to unlock: {err}") from err
