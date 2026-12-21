"""Pure KeyWe BLE protocol helpers: key derivation, framing and packet builders.

The protocol is publicly documented (F-Secure Labs 2019, Black Hills InfoSec 2020).
All payloads are AES-128-ECB over 16-byte blocks.
"""

from __future__ import annotations

import re
import struct

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# Shared 16-byte base values, identical for every lock of this generation.
COMMON_KEY_BASE = bytes.fromhex("358f5d157f4a6327954a6c5e6741efac")
APP_KEY_BASE = bytes.fromhex("50a92c5092d65c09b1650e91d65019b7")
DOOR_KEY_BASE = bytes.fromhex("6f501c96a501d346f50c18b760e135a4")

WELCOME = b"Welcome" + b"\x00" * 9

CMD_DOOR_STATUS = 0x02
CMD_DOOR_OPEN = 0x03
CMD_DOOR_CLOSE = 0x04
CMD_OTP_SET = 0x05
CMD_OTP_CLEAR = 0x06
CMD_DOOR_MODE = 0x10
CMD_DISCONNECT = 0x12
CMD_EKEY_VERIFY = 0x30

# Loop-carried divider values of the key derivation.
_IV9 = (0, 1, 1, 2, 3, 3, 4, 5)


def make_common_key(mac: bytes) -> bytes:
    """Return the CommonKey: the base with five MAC bytes poked in."""
    if len(mac) != 6:
        raise ValueError("MAC must be 6 bytes")
    key = bytearray(COMMON_KEY_BASE)
    off = mac[1] % 5
    key[off + 0] = mac[1]
    key[off + 2] = mac[2]
    key[off + 4] = mac[3]
    key[off + 6] = mac[4]
    key[off + 8] = mac[5]
    return bytes(key)


def _sums(nonce: bytes) -> list[int]:
    return [
        (nonce[i * 3] + nonce[i * 3 + 1] + nonce[i * 3 + 2]) & 0xFF for i in range(4)
    ]


def make_app_key(app: bytes, door: bytes) -> bytes:
    """Derive the AppKey (client -> lock) from the two handshake nonces."""
    app_s, door_s = _sums(app), _sums(door)
    key = bytearray(APP_KEY_BASE)
    for i in range(8):
        p = i * 2
        key[p] = (key[p] + app_s[p % 3]) & 0xFF
        key[p + 1] = (key[p + 1] + door_s[p + 1 - 3 * _IV9[i]]) & 0xFF
    _overwrite(key, app_s, door_s, 0)
    return bytes(key)


def make_door_key(app: bytes, door: bytes) -> bytes:
    """Derive the DoorKey (lock -> client) from the two handshake nonces."""
    app_s, door_s = _sums(app), _sums(door)
    key = bytearray(DOOR_KEY_BASE)
    for i in range(8):
        p = i * 2
        key[p] = (key[p] + door_s[p % 3]) & 0xFF
        key[p + 1] = (key[p + 1] + app_s[p + 1 - 3 * _IV9[i]]) & 0xFF
    _overwrite(key, app_s, door_s, 2)
    return bytes(key)


def _overwrite(key: bytearray, app_s: list[int], door_s: list[int], xor: int) -> None:
    """Apply the parity-driven overwrites (DoorKey values are XOR-ed with 2)."""
    shift = 0 if app_s[0] & 1 == 0 else 1
    for i in range(4):
        key[i * 2 + shift] = app_s[i] ^ xor
    shift = 0 if door_s[0] & 1 == 0 else 1
    for i in range(4):
        key[8 + i * 2 + shift] = door_s[i] ^ xor


def encrypt(key: bytes, plain: bytes) -> bytes:
    """AES-128-ECB encrypt, zero-padding to a multiple of 16 bytes."""
    plain += b"\x00" * ((16 - len(plain) % 16) % 16)
    encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()  # noqa: S305 - protocol mandates ECB
    return encryptor.update(plain) + encryptor.finalize()


def decrypt(key: bytes, cipher: bytes) -> bytes:
    """AES-128-ECB decrypt a multiple-of-16-byte buffer."""
    decryptor = Cipher(algorithms.AES(key), modes.ECB()).decryptor()  # noqa: S305 - protocol mandates ECB
    return decryptor.update(cipher) + decryptor.finalize()


class Seq:
    """Per-connection command sequence counter."""

    def __init__(self) -> None:
        """Start at zero."""
        self._n = 0

    def next(self) -> bytes:
        """Return the next 2-byte big-endian sequence value."""
        self._n += 1
        return bytes([(self._n >> 8) & 0xFF, self._n & 0xFF])


def cmd_packet(seq: bytes, opcode: int, param: bytes) -> bytes:
    """Build ``[seq_hi, seq_lo, 0x02, len, cmd, params..., 0x03]`` padded to 16."""
    body = seq + bytes([0x02, len(param), opcode]) + param + b"\x03"
    if len(body) > 16:
        raise ValueError("command too long")
    return body + b"\x00" * (16 - len(body))


def cmd_door_mode(seq: bytes) -> bytes:
    """Ask whether the lock is in CONTROL or REGISTRATION mode."""
    return cmd_packet(seq, CMD_DOOR_MODE, b"\x11")


def cmd_door_status(seq: bytes) -> bytes:
    """Read locked / opened / low-battery status."""
    return cmd_packet(seq, CMD_DOOR_STATUS, b"\x00\x00\x00\x00\x07")


def cmd_disconnect(seq: bytes) -> bytes:
    """Tell the lock the session is over."""
    return cmd_packet(seq, CMD_DISCONNECT, b"\x13")


def cmd_ekey_verify(seq: bytes, ekey: bytes) -> bytes:
    """Authenticate the session with the 6-byte eKey."""
    if len(ekey) != 6:
        raise ValueError("eKey must be 6 bytes")
    checksum = (sum(ekey) + 0x39) & 0xFF
    return cmd_packet(seq, CMD_EKEY_VERIFY, ekey + b"\x00\x00" + bytes([checksum]))


def cmd_unlock(seq: bytes, duration: int = 0) -> bytes:
    """Open the door; ``duration`` 0 is what the original app sends."""
    param = struct.pack("<I", duration) + bytes([(duration + 8) & 0xFF])
    return cmd_packet(seq, CMD_DOOR_OPEN, param)


def cmd_lock(seq: bytes) -> bytes:
    """Close (lock) the door."""
    return cmd_packet(seq, CMD_DOOR_CLOSE, b"\x00")


def cmd_otp_set(seq: bytes, code: str) -> bytes:
    """Arm a one-time keypad code: 4 digits, each pair packed as one hex byte."""
    if not re.fullmatch(r"\d{4}", code):
        raise ValueError("OTP must be exactly 4 digits")
    b1, b2 = int(code[:2], 16), int(code[2:], 16)
    checksum = (b1 + b2 + 0x0A) & 0xFF
    return cmd_packet(seq, CMD_OTP_SET, bytes([b1, b2, 0, 0, checksum]))


def cmd_otp_clear(seq: bytes) -> bytes:
    """Disarm the one-time keypad code."""
    return cmd_packet(seq, CMD_OTP_CLEAR, b"\x00\x00\x00\x00\x0b")
