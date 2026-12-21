# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Home Assistant custom integration (domain `keywe`, distributed through HACS) that controls a KeyWe Bluetooth door lock offline. Requires Home Assistant 2026.12+ and Python 3.14.

## Verification (required)

After every implementation, always run all of these and fix any failure before reporting the work as done:

```sh
uvx ruff check .
uvx ruff format --check .   # drop --check to apply formatting
uv run --no-project --python 3.14 \
  --with pytest-homeassistant-custom-component \
  --with bleak --with bleak-retry-connector --with habluetooth==7.1.2 \
  --with bluetooth-adapters --with bluetooth-auto-recovery --with bluetooth-data-tools \
  --with aiousbwatcher --with serialx \
  pytest -q
```

There is no project venv or dependency file; `uv` builds a cached environment. The extra packages are requirements of Home Assistant's own `bluetooth` and `usb` components, which the integration imports. If a Home Assistant update causes a `ModuleNotFoundError`, look in those components' `manifest.json` for the missing package. Keep `habluetooth` pinned to the version in the `bluetooth` component's `manifest.json`: a newer one breaks the plugin's fixtures with an `AttributeError` on `habluetooth.util.recover_adapter`.

To run a single test, replace `pytest -q` with e.g. `pytest tests/test_client.py::test_status`.

CI only runs hassfest and HACS validation, not pytest or ruff, so local runs are the only check on tests and lint.

## Architecture

Layers, from the bottom up:

- `protocol.py`: pure functions for key derivation, AES-ECB and packet building. No I/O.
- `client.py`: `KeyWeClient` opens one short BLE session per operation (connect, handshake, eKey verify, action, disconnect), so the lock's battery and other clients such as a phone aren't held up. An `asyncio.Lock` serialises operations, so a command waits for a running poll.
- `coordinator.py`: polls status and relays lock/unlock. Commands return a status read in the same session, which is published directly instead of triggering a refresh. After an unlock it schedules a re-check to catch the lock's own auto-lock.
- `lock.py`, `binary_sensor.py`: thin entities over the coordinator's `KeyWeStatus`.

Behaviour that isn't obvious from a single file:

- **MAC vs address**: the key derivation needs the lock's real MAC, taken from its advertised name `KeyWe_<MAC>` and stored as the config entry's `unique_id`. `CONF_ADDRESS` is only for connecting and can differ from the MAC (e.g. on macOS), so never derive keys from it.
- **Mode check**: only status reads (polls and config flow) query control/registration mode. Lock and unlock skip it to save a round trip.
- **Wrong eKey**: the lock goes silent rather than replying with an error, so a timeout during eKey verify is treated as `KeyWeAuthError`.
- **Rejected commands**: the lock refuses a lock/unlock when already in that state. The client then reads the status and raises only if the state isn't the requested one.
- **Errors**: `KeyWeAuthError` during a poll starts Home Assistant's reauth flow; other `KeyWeError`s become `UpdateFailed`. Entities turn `KeyWeError` into `HomeAssistantError`.

## Tests

`tests/fake_lock.py` implements the lock's side of the protocol and doubles as the Bleak client; tests patch `establish_connection` to return it. When the client uses a new command or reply, teach `FakeLock` about it too. Passing tests don't prove that the real lock accepts a changed command sequence, so say so when changing one.
