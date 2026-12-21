"""Lock platform."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.lock import LockEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KeyWeConfigEntry, KeyWeCoordinator
from .entity import KeyWeEntity
from .errors import KeyWeError

SERVICE_SET_OTP = "set_otp"
SERVICE_CLEAR_OTP = "clear_otp"
ATTR_CODE = "code"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KeyWeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the lock entity."""
    async_add_entities([KeyWeLock(entry.runtime_data)])

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_SET_OTP,
        {vol.Required(ATTR_CODE): vol.All(cv.string, vol.Match(r"^\d{4}$"))},
        "async_set_otp",
    )
    platform.async_register_entity_service(SERVICE_CLEAR_OTP, None, "async_clear_otp")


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

    async def async_set_otp(self, code: str) -> None:
        """Arm a one-time keypad code."""
        try:
            await self.coordinator.async_set_otp(code)
        except KeyWeError as err:
            raise HomeAssistantError(f"Failed to set the OTP: {err}") from err

    async def async_clear_otp(self) -> None:
        """Disarm the one-time keypad code."""
        try:
            await self.coordinator.async_clear_otp()
        except KeyWeError as err:
            raise HomeAssistantError(f"Failed to clear the OTP: {err}") from err
