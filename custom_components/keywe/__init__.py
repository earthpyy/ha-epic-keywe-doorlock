"""The EPIC KeyWe Door Lock integration."""

from __future__ import annotations

from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from .client import KeyWeClient
from .const import CONF_EKEY
from .coordinator import KeyWeConfigEntry, KeyWeCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.LOCK]


async def async_setup_entry(hass: HomeAssistant, entry: KeyWeConfigEntry) -> bool:
    """Set up a lock from a config entry."""
    client = KeyWeClient(
        mac=bytes.fromhex(entry.unique_id),
        ekey=bytes.fromhex(entry.data[CONF_EKEY]),
    )
    coordinator = KeyWeCoordinator(hass, entry, client, entry.data[CONF_ADDRESS])
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    entry.async_on_unload(coordinator.async_shutdown_recheck)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: KeyWeConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: KeyWeConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
