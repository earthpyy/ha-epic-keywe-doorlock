"""Coordinator polling the lock status."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import KeyWeClient, KeyWeStatus
from .const import (
    CONF_AUTO_LOCK_DELAY,
    CONF_SCAN_INTERVAL,
    DEFAULT_AUTO_LOCK_DELAY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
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
        self._recheck_cancel: CALLBACK_TYPE | None = None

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
        self._cancel_recheck()
        self.async_set_updated_data(status)

    async def async_unlock(self) -> None:
        """Unlock the door and publish the resulting status."""
        status = await self.client.async_unlock(self._ble_device())
        self.async_set_updated_data(status)
        self._schedule_recheck()

    async def async_set_otp(self, code: str) -> None:
        """Arm a one-time keypad code."""
        await self.client.async_set_otp(self._ble_device(), code)

    async def async_clear_otp(self) -> None:
        """Disarm the one-time keypad code."""
        await self.client.async_clear_otp(self._ble_device())

    @callback
    def _schedule_recheck(self) -> None:
        """Re-read the status once the lock should have auto-locked."""
        self._cancel_recheck()
        delay = self.config_entry.options.get(
            CONF_AUTO_LOCK_DELAY, DEFAULT_AUTO_LOCK_DELAY
        )
        if delay > 0:
            self._recheck_cancel = async_call_later(
                self.hass, delay, self._async_recheck
            )

    @callback
    def _cancel_recheck(self) -> None:
        if self._recheck_cancel is not None:
            self._recheck_cancel()
            self._recheck_cancel = None

    async def _async_recheck(self, _now: datetime) -> None:
        self._recheck_cancel = None
        await self.async_request_refresh()

    @callback
    def async_shutdown_recheck(self) -> None:
        """Cancel any pending recheck (on unload)."""
        self._cancel_recheck()
