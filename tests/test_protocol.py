"""Protocol tests against a published session capture."""

import pytest

from custom_components.keywe.protocol import (
    WELCOME,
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

APP = bytes.fromhex("924b035fbda56ae5ef0ed05a00000000")


def test_common_key() -> None:
    key = make_common_key(bytes.fromhex("8cc8f40f4c93"))
    assert key.hex() == "c88ff4150f4a4c27934a6c5e6741efac"


def test_reference_session() -> None:
    common = make_common_key(bytes.fromhex("8cc8f40f4c93"))
    door = decrypt(common, bytes.fromhex("fb2b28c68b3f99c514b98fada4bf0b89"))
    assert door.hex() == "9640f30c93da533f533f533f00000000"

    app_key = make_app_key(APP, door)
    door_key = make_door_key(APP, door)
    assert app_key.hex() == "e022c1193ebb3882efc9cf79b6e557d1"
    assert door_key.hex() == "e211c3763c3f3a07dacb917b29e71ad3"

    hello = decrypt(door_key, bytes.fromhex("2844ba5b54d184340d730cfb47dca87d"))
    assert hello.startswith(b"Hello")
    assert encrypt(app_key, WELCOME).hex() == "0979cc4a735c1c61d93e247eab9669e1"


def test_common_key_needs_six_bytes() -> None:
    with pytest.raises(ValueError, match="6 bytes"):
        make_common_key(b"\x00" * 5)


SEQ = b"\x00\x01"


@pytest.mark.parametrize(
    ("packet", "expected"),
    [
        (cmd_door_mode(SEQ), "000102011011" + "03"),
        (cmd_door_status(SEQ), "00010205020000000007" + "03"),
        (cmd_disconnect(SEQ), "000102011213" + "03"),
        (cmd_unlock(SEQ), "00010205030000000008" + "03"),
        (cmd_lock(SEQ), "000102010400" + "03"),
    ],
)
def test_packets(packet: bytes, expected: str) -> None:
    assert len(packet) == 16
    assert packet.hex().startswith(expected)


def test_ekey_verify_checksum() -> None:
    ekey = bytes.fromhex("a1b2c3d4e5f6")
    packet = cmd_ekey_verify(SEQ, ekey)
    checksum = (sum(ekey) + 0x39) & 0xFF
    assert packet[:5] == bytes([0, 1, 0x02, 9, 0x30])
    assert packet[5:11] == ekey
    assert packet[11:13] == b"\x00\x00"
    assert packet[13] == checksum
    assert packet[14] == 0x03


def test_ekey_verify_length() -> None:
    with pytest.raises(ValueError, match="6 bytes"):
        cmd_ekey_verify(SEQ, b"\x00" * 5)


def test_otp_set_packet() -> None:
    packet = cmd_otp_set(b"\x00\x01", "1234")
    assert packet.hex() == "0001020505123400005003" + "00" * 5


def test_otp_set_overflow_checksum() -> None:
    assert cmd_otp_set(b"\x00\x01", "9999")[9] == 0x3C


def test_otp_set_leading_zeros() -> None:
    assert cmd_otp_set(b"\x00\x01", "0042")[5:10].hex() == "004200004c"


@pytest.mark.parametrize("code", ["123", "12345", "12ab", ""])
def test_otp_set_rejects_bad_codes(code: str) -> None:
    with pytest.raises(ValueError, match="4 digits"):
        cmd_otp_set(b"\x00\x01", code)


def test_otp_clear_packet() -> None:
    packet = cmd_otp_clear(b"\x00\x01")
    assert packet.hex() == "0001020506000000000b03" + "00" * 5
