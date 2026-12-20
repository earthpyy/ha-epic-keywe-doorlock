"""Config flow and setup tests."""

from unittest.mock import MagicMock, patch

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import SOURCE_BLUETOOTH
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.keywe.client import KeyWeStatus
from custom_components.keywe.const import CONF_EKEY, DOMAIN
from custom_components.keywe.errors import KeyWeAuthError, KeyWeConnectionError

ADDRESS = "AA:BB:CC:DD:EE:FF"
EKEY = "a1b2c3d4e5f6"
STATUS = KeyWeStatus(locked=True, opened=False, low_battery=False)


def _info() -> BluetoothServiceInfoBleak:
    device = MagicMock(address=ADDRESS)
    device.name = "KeyWe_8CC8F40F8452"
    return BluetoothServiceInfoBleak(
        name="KeyWe_8CC8F40F8452",
        address=ADDRESS,
        rssi=-60,
        manufacturer_data={},
        service_data={},
        service_uuids=[],
        source="local",
        device=device,
        advertisement=MagicMock(),
        connectable=True,
        time=0,
        tx_power=None,
    )


def _patch_device():
    return patch(
        "custom_components.keywe.config_flow.bluetooth.async_ble_device_from_address",
        return_value=MagicMock(),
    )


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=_info()
    )


async def test_bluetooth_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await _start(hass)
    assert result["step_id"] == "ekey"
    with (
        _patch_device(),
        patch(
            "custom_components.keywe.config_flow.KeyWeClient.async_status",
            return_value=STATUS,
        ),
        patch("custom_components.keywe.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EKEY: "A1:B2:C3:D4:E5:F6"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"address": ADDRESS, CONF_EKEY: EKEY}
    assert result["result"].unique_id == "8CC8F40F8452"


async def test_flow_errors_then_recovers(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EKEY: "xyz"}
    )
    assert result["errors"] == {"base": "invalid_ekey_format"}

    for exc, key in (
        (KeyWeAuthError, "invalid_auth"),
        (KeyWeConnectionError, "cannot_connect"),
    ):
        with (
            _patch_device(),
            patch(
                "custom_components.keywe.config_flow.KeyWeClient.async_status",
                side_effect=exc("x"),
            ),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {CONF_EKEY: EKEY}
            )
        assert result["errors"] == {"base": key}


async def test_out_of_range_is_cannot_connect(hass: HomeAssistant) -> None:
    result = await _start(hass)
    with patch(
        "custom_components.keywe.config_flow.bluetooth.async_ble_device_from_address",
        return_value=None,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EKEY: EKEY}
        )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_setup_and_commands(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="8CC8F40F8452",
        title="KeyWe_8CC8F40F8452",
        data={"address": ADDRESS, CONF_EKEY: EKEY},
    )
    entry.add_to_hass(hass)
    unlocked = KeyWeStatus(locked=False, opened=True, low_battery=True)
    with (
        patch(
            "custom_components.keywe.coordinator.bluetooth.async_ble_device_from_address",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.keywe.coordinator.KeyWeClient.async_status",
            return_value=STATUS,
        ),
        patch(
            "custom_components.keywe.coordinator.KeyWeClient.async_unlock",
            return_value=unlocked,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("lock.keywe_8cc8f40f8452").state == "locked"

        await hass.services.async_call(
            "lock",
            "unlock",
            {"entity_id": "lock.keywe_8cc8f40f8452"},
            blocking=True,
        )
        assert hass.states.get("lock.keywe_8cc8f40f8452").state == "unlocked"
        assert hass.states.get("binary_sensor.keywe_8cc8f40f8452_door").state == "on"
        assert hass.states.get("binary_sensor.keywe_8cc8f40f8452_battery").state == "on"
