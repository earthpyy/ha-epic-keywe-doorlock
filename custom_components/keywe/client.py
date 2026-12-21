"""BLE client for a KeyWe lock: one short-lived session per operation."""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import CONNECT_ATTEMPTS, NOTIFY_UUID, PACKET_TIMEOUT, WRITE_UUID
from .errors import (
    KeyWeAuthError,
    KeyWeCommandError,
    KeyWeConnectionError,
    KeyWeTimeoutError,
)
from .protocol import (
    WELCOME,
    Seq,
    cmd_disconnect,
    cmd_door_mode,
    cmd_door_status,
    cmd_ekey_verify,
    cmd_lock,
    cmd_otp_clear,
    cmd_otp_set,
    cmd_unlock,
    decrypt,
    encrypt,
    make_app_key,
    make_common_key,
    make_door_key,
)

_LOGGER = logging.getLogger(__name__)

_MODE_CONTROL = 1
_RESULT_SUCCESS = 1


@dataclass(frozen=True, slots=True)
class KeyWeStatus:
    """Lock state as reported by ``doorStatus``."""

    locked: bool
    opened: bool
    low_battery: bool


def parse_status(resp: bytes) -> KeyWeStatus:
    """Parse a decrypted ``doorStatus`` response."""
    return KeyWeStatus(
        locked=resp[5] == 0,
        opened=resp[6] == 1,
        low_battery=resp[7] == 1,
    )


class _Session:
    """An established, authenticated session with the lock."""

    def __init__(self, client: BleakClient, mac: bytes) -> None:
        self._client = client
        self._common = make_common_key(mac)
        self._queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._seq = Seq()
        self._app_key = b""
        self._door_key = b""

    def on_notify(self, _char: object, data: bytearray) -> None:
        """Queue a notification packet."""
        self._queue.put_nowait(bytes(data))

    async def _recv(self) -> bytes:
        try:
            async with asyncio.timeout(PACKET_TIMEOUT):
                return await self._queue.get()
        except TimeoutError as err:
            raise KeyWeTimeoutError("The lock did not answer in time") from err

    async def _send(self, key: bytes, plain: bytes) -> None:
        await self._client.write_gatt_char(
            WRITE_UUID, encrypt(key, plain), response=True
        )

    async def request(self, packet: bytes) -> bytes:
        """Send a command packet and return the decrypted reply."""
        await self._send(self._app_key, packet)
        return decrypt(self._door_key, await self._recv())

    async def handshake(self) -> None:
        """Exchange nonces, derive session keys and prove both sides."""
        app_number = secrets.token_bytes(16)
        await self._send(self._common, app_number)
        door_number = decrypt(self._common, await self._recv())
        self._app_key = make_app_key(app_number, door_number)
        self._door_key = make_door_key(app_number, door_number)

        if not decrypt(self._door_key, await self._recv()).startswith(b"Hello"):
            raise KeyWeConnectionError("Handshake failed: no Hello from the lock")
        await self._send(self._app_key, WELCOME)
        if not decrypt(self._door_key, await self._recv()).startswith(b"START"):
            raise KeyWeConnectionError("Handshake failed: no START from the lock")

    async def check_mode(self) -> None:
        """Check the lock is in control mode."""
        mode = await self.request(cmd_door_mode(self._seq.next()))
        if mode[5] != _MODE_CONTROL:
            raise KeyWeAuthError("The lock is in registration mode")

    async def authenticate(self, ekey: bytes) -> None:
        """Verify the eKey."""
        verify = await self._request_or_silence(cmd_ekey_verify(self._seq.next(), ekey))
        if verify is None or verify[5] != _RESULT_SUCCESS:
            raise KeyWeAuthError("The lock rejected the eKey")

    async def _request_or_silence(self, packet: bytes) -> bytes | None:
        """Like ``request``, but a silent lock (bad eKey) yields ``None``."""
        try:
            return await self.request(packet)
        except KeyWeTimeoutError:
            return None

    async def status(self) -> KeyWeStatus:
        """Read the lock status."""
        return parse_status(await self.request(cmd_door_status(self._seq.next())))

    async def unlock(self) -> None:
        """Send ``doorOpen``."""
        resp = await self.request(cmd_unlock(self._seq.next()))
        if resp[10] != _RESULT_SUCCESS:
            raise KeyWeCommandError(f"Unlock failed (result {resp[10]})")

    async def lock(self) -> None:
        """Send ``doorClose``."""
        resp = await self.request(cmd_lock(self._seq.next()))
        if resp[9] != _RESULT_SUCCESS:
            raise KeyWeCommandError(f"Lock failed (result {resp[9]})")

    async def set_otp(self, code: str) -> None:
        """Send ``otpSet``."""
        resp = await self.request(cmd_otp_set(self._seq.next(), code))
        if resp[11] != _RESULT_SUCCESS:
            raise KeyWeCommandError(f"Setting the OTP failed (result {resp[11]})")

    async def clear_otp(self) -> None:
        """Send ``otpClear``."""
        resp = await self.request(cmd_otp_clear(self._seq.next()))
        if resp[9] != _RESULT_SUCCESS:
            raise KeyWeCommandError(f"Clearing the OTP failed (result {resp[9]})")

    async def disconnect(self) -> None:
        """Tell the lock we are leaving; failures are irrelevant."""
        try:
            await self._send(self._app_key, cmd_disconnect(self._seq.next()))
        except BleakError, TimeoutError:
            _LOGGER.debug("Disconnect command failed", exc_info=True)


class KeyWeClient:
    """Runs one authenticated session per operation; operations never overlap."""

    def __init__(self, mac: bytes, ekey: bytes) -> None:
        """Store the lock MAC and eKey."""
        self._mac = mac
        self._ekey = ekey
        self._lock = asyncio.Lock()

    async def _run[T](
        self,
        device: BLEDevice,
        action: Callable[[_Session], Awaitable[T]],
        *,
        check_mode: bool = False,
    ) -> T:
        async with self._lock:
            try:
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    device,
                    device.name or device.address,
                    max_attempts=CONNECT_ATTEMPTS,
                )
            except (BleakError, TimeoutError) as err:
                raise KeyWeConnectionError(f"Could not connect: {err}") from err
            session = _Session(client, self._mac)
            try:
                await client.start_notify(NOTIFY_UUID, session.on_notify)
                await session.handshake()
                # Lock/unlock skip this round trip to act sooner.
                if check_mode:
                    await session.check_mode()
                await session.authenticate(self._ekey)
                result = await action(session)
            except BleakError as err:
                raise KeyWeConnectionError(f"Bluetooth error: {err}") from err
            else:
                await session.disconnect()
                return result
            finally:
                await client.disconnect()

    async def async_status(self, device: BLEDevice) -> KeyWeStatus:
        """Connect and read the lock status (also validates the eKey)."""
        return await self._run(device, _Session.status, check_mode=True)

    async def async_unlock(self, device: BLEDevice) -> KeyWeStatus:
        """Unlock, then return the fresh status from the same session."""

        async def action(session: _Session) -> KeyWeStatus:
            try:
                await session.unlock()
            except KeyWeCommandError:
                # Already unlocked (HA state was stale): just report the real state.
                status = await session.status()
                if status.locked:
                    raise
                return status
            return await session.status()

        return await self._run(device, action)

    async def async_lock(self, device: BLEDevice) -> KeyWeStatus:
        """Lock, then return the fresh status from the same session."""

        async def action(session: _Session) -> KeyWeStatus:
            try:
                await session.lock()
            except KeyWeCommandError:
                # Already locked (HA state was stale): just report the real state.
                status = await session.status()
                if not status.locked:
                    raise
                return status
            return await session.status()

        return await self._run(device, action)

    async def async_set_otp(self, device: BLEDevice, code: str) -> None:
        """Arm a one-time keypad code."""
        await self._run(device, lambda session: session.set_otp(code))

    async def async_clear_otp(self, device: BLEDevice) -> None:
        """Disarm the one-time keypad code."""
        await self._run(device, _Session.clear_otp)
