"""OTP service tests."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.keywe.client import KeyWeStatus
from custom_components.keywe.const import CONF_EKEY, DOMAIN
from custom_components.keywe.errors import KeyWeCommandError

ENTITY = "lock.keywe_8cc8f40f8452"
STATUS = KeyWeStatus(locked=True, opened=False, low_battery=False)
CLIENT = "custom_components.keywe.coordinator.KeyWeClient"


@pytest.fixture
async def client(hass: HomeAssistant):
    """Set up the integration with a mocked client; yield the OTP mocks."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="8CC8F40F8452",
        title="KeyWe_8CC8F40F8452",
        data={"address": "AA:BB:CC:DD:EE:FF", CONF_EKEY: "a1b2c3d4e5f6"},
    )
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.keywe.coordinator.bluetooth.async_ble_device_from_address",
            return_value=MagicMock(),
        ),
        patch(f"{CLIENT}.async_status", return_value=STATUS),
        patch(f"{CLIENT}.async_set_otp", new_callable=AsyncMock) as set_otp,
        patch(f"{CLIENT}.async_clear_otp", new_callable=AsyncMock) as clear_otp,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield MagicMock(set_otp=set_otp, clear_otp=clear_otp)


async def _set(hass: HomeAssistant, code) -> None:
    await hass.services.async_call(
        DOMAIN, "set_otp", {"entity_id": ENTITY, "code": code}, blocking=True
    )


async def test_set_otp(hass: HomeAssistant, client) -> None:
    await _set(hass, "1234")
    client.set_otp.assert_awaited_once()
    assert client.set_otp.await_args.args[1] == "1234"


async def test_set_otp_keeps_leading_zeros(hass: HomeAssistant, client) -> None:
    await _set(hass, "0042")
    assert client.set_otp.await_args.args[1] == "0042"


async def test_set_otp_accepts_integer(hass: HomeAssistant, client) -> None:
    await _set(hass, 1234)
    assert client.set_otp.await_args.args[1] == "1234"


@pytest.mark.parametrize("code", ["123", "12345", "12ab", ""])
async def test_set_otp_rejects_bad_code(hass: HomeAssistant, client, code: str) -> None:
    with pytest.raises(vol.Invalid):
        await _set(hass, code)
    client.set_otp.assert_not_awaited()


async def test_clear_otp(hass: HomeAssistant, client) -> None:
    await hass.services.async_call(
        DOMAIN, "clear_otp", {"entity_id": ENTITY}, blocking=True
    )
    client.clear_otp.assert_awaited_once()


async def test_set_otp_failure_is_ha_error(hass: HomeAssistant, client) -> None:
    client.set_otp.side_effect = KeyWeCommandError("nope")
    with pytest.raises(HomeAssistantError, match="set the OTP"):
        await _set(hass, "1234")


async def test_clear_otp_failure_is_ha_error(hass: HomeAssistant, client) -> None:
    client.clear_otp.side_effect = KeyWeCommandError("nope")
    with pytest.raises(HomeAssistantError, match="clear the OTP"):
        await hass.services.async_call(
            DOMAIN, "clear_otp", {"entity_id": ENTITY}, blocking=True
        )
