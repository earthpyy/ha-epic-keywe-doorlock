"""Client tests against the in-memory lock."""

from unittest.mock import MagicMock, patch

import pytest

from custom_components.keywe.client import KeyWeClient, KeyWeStatus
from custom_components.keywe.errors import (
    KeyWeAuthError,
    KeyWeCommandError,
    KeyWeConnectionError,
)
from custom_components.keywe.protocol import CMD_DOOR_MODE, CMD_OTP_SET

from .fake_lock import EKEY, MAC, FakeLock

DEVICE = MagicMock(address="AA:BB", name="KeyWe_8CC8F40F8452")


@pytest.fixture(autouse=True)
def fast_timeout():
    """Make a silent lock fail quickly."""
    with patch("custom_components.keywe.client.PACKET_TIMEOUT", 0.05):
        yield


def _client(fake: FakeLock, ekey: bytes = EKEY):
    patcher = patch(
        "custom_components.keywe.client.establish_connection",
        return_value=fake,
    )
    return KeyWeClient(MAC, ekey), patcher


async def test_status() -> None:
    fake = FakeLock()
    fake.low_battery = True
    client, patcher = _client(fake)
    with patcher:
        status = await client.async_status(DEVICE)
    assert status == KeyWeStatus(locked=True, opened=False, low_battery=True)
    assert fake.disconnect_received
    assert fake.disconnected


async def test_unlock_then_lock() -> None:
    fake = FakeLock()
    client, patcher = _client(fake)
    with patcher:
        assert (await client.async_unlock(DEVICE)).locked is False
        assert (await client.async_lock(DEVICE)).locked is True


async def test_only_status_checks_mode() -> None:
    fake = FakeLock()
    client, patcher = _client(fake)
    with patcher:
        await client.async_unlock(DEVICE)
        await client.async_lock(DEVICE)
        assert CMD_DOOR_MODE not in fake.commands
        await client.async_status(DEVICE)
    assert CMD_DOOR_MODE in fake.commands


async def test_unlock_rejected() -> None:
    fake = FakeLock()
    fake.unlock_result = 2
    client, patcher = _client(fake)
    with patcher, pytest.raises(KeyWeCommandError):
        await client.async_unlock(DEVICE)
    assert fake.disconnected


async def test_unlock_when_already_unlocked_reports_state() -> None:
    fake = FakeLock()
    fake.locked = False
    fake.unlock_result = 2
    client, patcher = _client(fake)
    with patcher:
        assert (await client.async_unlock(DEVICE)).locked is False
    assert fake.disconnected


async def test_lock_when_already_locked_reports_state() -> None:
    fake = FakeLock()
    client, patcher = _client(fake)
    fake.lock_result = 2
    with patcher:
        assert (await client.async_lock(DEVICE)).locked is True


async def test_wrong_ekey_is_auth_error() -> None:
    fake = FakeLock()
    client, patcher = _client(fake, ekey=b"\x00" * 6)
    with patcher, pytest.raises(KeyWeAuthError):
        await client.async_status(DEVICE)
    assert fake.disconnected


async def test_registration_mode_is_auth_error() -> None:
    fake = FakeLock(control_mode=False)
    client, patcher = _client(fake)
    with patcher, pytest.raises(KeyWeAuthError):
        await client.async_status(DEVICE)


async def test_connect_failure() -> None:
    from bleak.exc import BleakError

    client = KeyWeClient(MAC, EKEY)
    with (
        patch(
            "custom_components.keywe.client.establish_connection",
            side_effect=BleakError("nope"),
        ),
        pytest.raises(KeyWeConnectionError),
    ):
        await client.async_status(DEVICE)


async def test_set_otp() -> None:
    fake = FakeLock()
    client, patcher = _client(fake)
    with patcher:
        await client.async_set_otp(DEVICE, "1234")
    assert fake.otp == "1234"
    assert CMD_OTP_SET in fake.commands
    assert CMD_DOOR_MODE not in fake.commands
    assert fake.disconnect_received
    assert fake.disconnected


async def test_clear_otp() -> None:
    fake = FakeLock()
    client, patcher = _client(fake)
    with patcher:
        await client.async_set_otp(DEVICE, "1234")
        await client.async_clear_otp(DEVICE)
    assert fake.otp is None


async def test_set_otp_rejected() -> None:
    fake = FakeLock()
    fake.otp_result = 2
    client, patcher = _client(fake)
    with patcher, pytest.raises(KeyWeCommandError):
        await client.async_set_otp(DEVICE, "1234")
    assert fake.otp is None
    assert fake.disconnected


async def test_clear_otp_rejected() -> None:
    fake = FakeLock()
    fake.otp_result = 2
    client, patcher = _client(fake)
    with patcher, pytest.raises(KeyWeCommandError):
        await client.async_clear_otp(DEVICE)


async def test_set_otp_wrong_ekey() -> None:
    fake = FakeLock()
    client, patcher = _client(fake, ekey=b"\x00" * 6)
    with patcher, pytest.raises(KeyWeAuthError):
        await client.async_set_otp(DEVICE, "1234")
