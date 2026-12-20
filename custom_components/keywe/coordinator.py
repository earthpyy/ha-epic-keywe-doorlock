"""Coordinator polling the lock status."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import KeyWeClient, KeyWeStatus
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .errors import KeyWeAuthError, KeyWeError

_LOGGER = logging.getLogger(__name__)

type KeyWeConfigEntry = ConfigEntry[KeyWeCoordinator]


class KeyWeCoordinator(DataUpdateCoordinator[KeyWeStatus]):
    """Polls ``doorStatus`` and relays lock/unlock commands."""

    config_entry: KeyWeConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: KeyWeConfigEntry,
        client: KeyWeClient,
        address: str,
    ) -> None:
        """Set up the coordinator."""
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=minutes),
        )
        self.client = client
        self.address = address

    def _ble_device(self):
        device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if device is None:
            raise UpdateFailed("The lock is not in Bluetooth range")
        return device

    async def _async_update_data(self) -> KeyWeStatus:
        try:
            return await self.client.async_status(self._ble_device())
        except KeyWeAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except KeyWeError as err:
            raise UpdateFailed(str(err)) from err

    async def async_lock(self) -> None:
        """Lock the door and publish the resulting status."""
        status = await self.client.async_lock(self._ble_device())
        self.async_set_updated_data(status)

    async def async_unlock(self) -> None:
        """Unlock the door and publish the resulting status."""
        status = await self.client.async_unlock(self._ble_device())
        self.async_set_updated_data(status)
