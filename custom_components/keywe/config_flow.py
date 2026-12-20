"""Config flow for the EPIC KeyWe Door Lock integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .client import KeyWeClient
from .const import (
    CONF_AUTO_LOCK_DELAY,
    CONF_EKEY,
    CONF_SCAN_INTERVAL,
    DEFAULT_AUTO_LOCK_DELAY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_AUTO_LOCK_DELAY,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    NAME_PREFIX,
)
from .coordinator import KeyWeConfigEntry
from .errors import KeyWeAuthError, KeyWeError

_LOGGER = logging.getLogger(__name__)


def mac_from_name(name: str | None) -> str | None:
    """Return the lock MAC (12 uppercase hex chars) from ``KeyWe_<MAC>``."""
    if not name or not name.startswith(NAME_PREFIX):
        return None
    mac = name[len(NAME_PREFIX) :]
    try:
        if len(bytes.fromhex(mac)) != 6:
            return None
    except ValueError:
        return None
    return mac.upper()


def parse_ekey(value: str) -> str | None:
    """Return the eKey as 12 lowercase hex chars, or None if malformed."""
    cleaned = value.replace(":", "").replace(" ", "").strip()
    try:
        if len(bytes.fromhex(cleaned)) != 6:
            return None
    except ValueError:
        return None
    return cleaned.lower()


class KeyWeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for KeyWe."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._discovery: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a Bluetooth discovery."""
        mac = mac_from_name(discovery_info.name)
        if mac is None:
            return self.async_abort(reason="not_supported")
        await self.async_set_unique_id(mac)
        self._abort_if_unique_id_configured(
            updates={CONF_ADDRESS: discovery_info.address}
        )
        self._discovery = discovery_info
        self.context["title_placeholders"] = {"name": discovery_info.name}
        return await self.async_step_ekey()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick a discovered lock."""
        if user_input is not None:
            self._discovery = self._discovered[user_input[CONF_ADDRESS]]
            await self.async_set_unique_id(mac_from_name(self._discovery.name))
            self._abort_if_unique_id_configured()
            return await self.async_step_ekey()

        current = self._async_current_ids()
        self._discovered = {
            info.address: info
            for info in bluetooth.async_discovered_service_info(self.hass, True)
            if (mac := mac_from_name(info.name)) and mac not in current
        }
        if not self._discovered:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(
                        {a: i.name for a, i in self._discovered.items()}
                    ),
                }
            ),
        )

    async def async_step_ekey(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the eKey and verify it against the lock."""
        if self._discovery is None:
            return self.async_abort(reason="not_supported")
        errors: dict[str, str] = {}
        if user_input is not None:
            if (ekey := parse_ekey(user_input[CONF_EKEY])) is None:
                errors["base"] = "invalid_ekey_format"
            elif error := await self._async_check(self._discovery.address, ekey):
                errors["base"] = error
            else:
                return self.async_create_entry(
                    title=self._discovery.name,
                    data={CONF_ADDRESS: self._discovery.address, CONF_EKEY: ekey},
                )
        return self.async_show_form(
            step_id="ekey",
            data_schema=vol.Schema({vol.Required(CONF_EKEY): str}),
            description_placeholders={"name": self._discovery.name},
            errors=errors,
        )

    async def _async_check(self, address: str, ekey: str) -> str | None:
        """Try a real session; return an error key or None."""
        device = bluetooth.async_ble_device_from_address(
            self.hass, address, connectable=True
        )
        if device is None:
            return "cannot_connect"
        client = KeyWeClient(bytes.fromhex(self.unique_id), bytes.fromhex(ekey))
        try:
            await client.async_status(device)
        except KeyWeAuthError:
            return "invalid_auth"
        except KeyWeError:
            return "cannot_connect"
        return None

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new eKey."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if (ekey := parse_ekey(user_input[CONF_EKEY])) is None:
                errors["base"] = "invalid_ekey_format"
            elif error := await self._async_check(entry.data[CONF_ADDRESS], ekey):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_EKEY: ekey}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_EKEY): str}),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: KeyWeConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return KeyWeOptionsFlow()


class KeyWeOptionsFlow(OptionsFlow):
    """Options: how often to poll the lock."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        delay = self.config_entry.options.get(
            CONF_AUTO_LOCK_DELAY, DEFAULT_AUTO_LOCK_DELAY
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=1,
                            unit_of_measurement="min",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Required(CONF_AUTO_LOCK_DELAY, default=delay): NumberSelector(
                        NumberSelectorConfig(
                            min=0,
                            max=MAX_AUTO_LOCK_DELAY,
                            step=1,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                }
            ),
        )
