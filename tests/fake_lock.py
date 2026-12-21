"""An in-memory lock that speaks the KeyWe protocol, for client tests."""

from __future__ import annotations

from custom_components.keywe.const import NOTIFY_UUID, WRITE_UUID
from custom_components.keywe.protocol import (
    decrypt,
    encrypt,
    make_app_key,
    make_common_key,
    make_door_key,
)

MAC = bytes.fromhex("8cc8f40f8452")
EKEY = bytes.fromhex("a1b2c3d4e5f6")
DOOR_NUMBER = bytes.fromhex("9640f30c93da533f533f533f00000000")


def _reply(cmd: int, payload: dict[int, int]) -> bytes:
    out = bytearray(16)
    out[2], out[3], out[4] = 0x02, 0x08, cmd
    for pos, val in payload.items():
        out[pos] = val
    return bytes(out)


class FakeLock:
    """Lock side of the protocol, also acting as the Bleak client."""

    def __init__(self, *, ekey: bytes = EKEY, control_mode: bool = True) -> None:
        self.ekey = ekey
        self.control_mode = control_mode
        self.locked = True
        self.opened = False
        self.low_battery = False
        self.unlock_result = 1
        self.lock_result = 1
        self.otp: str | None = None
        self.otp_result = 1
        self.commands: list[int] = []
        self.disconnect_received = False
        self.disconnected = False
        self._callback = None
        self._step = 0
        self._common = make_common_key(MAC)
        self._app_key = b""
        self._door_key = b""

    # --- Bleak client surface ---
    async def start_notify(self, uuid: str, callback) -> None:
        assert uuid == NOTIFY_UUID
        self._callback = callback

    async def write_gatt_char(
        self, uuid: str, data: bytes, response: bool = True
    ) -> None:
        assert uuid == WRITE_UUID
        if self._step == 0:
            app_number = decrypt(self._common, data)
            self._app_key = make_app_key(app_number, DOOR_NUMBER)
            self._door_key = make_door_key(app_number, DOOR_NUMBER)
            self._notify(encrypt(self._common, DOOR_NUMBER))
            self._notify(encrypt(self._door_key, b"Hello"))
            self._step = 1
        elif self._step == 1:
            assert decrypt(self._app_key, data).startswith(b"Welcome")
            self._notify(encrypt(self._door_key, b"START"))
            self._step = 2
        else:
            self._command(decrypt(self._app_key, data))

    async def disconnect(self) -> None:
        self.disconnected = True
        self._step = 0  # a new connection starts a fresh handshake

    # --- lock behaviour ---
    def _notify(self, data: bytes) -> None:
        self._callback(None, bytearray(data))

    def _command(self, plain: bytes) -> None:
        cmd = plain[4]
        self.commands.append(cmd)
        if cmd == 0x10:
            self._notify(
                encrypt(self._door_key, _reply(cmd, {5: 1 if self.control_mode else 0}))
            )
        elif cmd == 0x30:
            if plain[5:11] == self.ekey:
                self._notify(encrypt(self._door_key, _reply(cmd, {5: 1})))
            # a wrong eKey makes the lock go silent
        elif cmd == 0x02:
            self._notify(
                encrypt(
                    self._door_key,
                    _reply(
                        cmd,
                        {
                            5: 0 if self.locked else 1,
                            6: int(self.opened),
                            7: int(self.low_battery),
                        },
                    ),
                )
            )
        elif cmd == 0x03:
            if self.unlock_result == 1:
                self.locked = False
            self._notify(encrypt(self._door_key, _reply(cmd, {10: self.unlock_result})))
        elif cmd == 0x04:
            if self.lock_result == 1:
                self.locked = True
            self._notify(encrypt(self._door_key, _reply(cmd, {9: self.lock_result})))
        elif cmd == 0x05:
            if self.otp_result == 1:
                self.otp = plain[5:7].hex()
            self._notify(
                encrypt(
                    self._door_key,
                    _reply(cmd, {9: plain[5], 10: plain[6], 11: self.otp_result}),
                )
            )
        elif cmd == 0x06:
            if self.otp_result == 1:
                self.otp = None
            self._notify(encrypt(self._door_key, _reply(cmd, {9: self.otp_result})))
        elif cmd == 0x12:
            self.disconnect_received = True
