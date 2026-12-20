"""Lock platform."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.core import HomeAssistant, callback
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

    @callback
    def _handle_coordinator_update(self) -> None:
        """Clear the transitional state once fresh data arrives."""
        self._attr_is_locking = False
        self._attr_is_unlocking = False
        super()._handle_coordinator_update()

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the door."""
        self._attr_is_locking = True
        self.async_write_ha_state()
        try:
            await self.coordinator.async_lock()
        except KeyWeError as err:
            raise HomeAssistantError(f"Failed to lock: {err}") from err
        finally:
            self._attr_is_locking = False
            self.async_write_ha_state()

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the door."""
        self._attr_is_unlocking = True
        self.async_write_ha_state()
        try:
            await self.coordinator.async_unlock()
        except KeyWeError as err:
            raise HomeAssistantError(f"Failed to unlock: {err}") from err
        finally:
            self._attr_is_unlocking = False
            self.async_write_ha_state()
