# EPIC KeyWe Door Lock for Home Assistant

<img src="https://raw.githubusercontent.com/earthpyy/ha-epic-keywe-doorlock/main/custom_components/keywe/brand/icon.png" alt="EPIC KeyWe Door Lock icon" width="128">

Control a KeyWe (Guardtec) Bluetooth smart lock from Home Assistant, fully offline. The vendor's cloud shut down in December 2023; this integration speaks the lock's BLE protocol directly.

## Features

- `lock` entity to lock and unlock the door.
- `binary_sensor` for door open and low battery.
- Status is polled every 5 minutes (1-60, configurable in the integration options). Each poll or command opens a short Bluetooth session and disconnects afterwards, so the lock's battery and its other clients (such as a phone) are not held up.

## One-time password

Arm a single-use 4-digit keypad code, for example for a guest:

```yaml
action: keywe.set_otp
target:
  entity_id: lock.front_door
data:
  code: "0042"   # quote it, or YAML drops the leading zeros
```

`keywe.clear_otp` disarms it again. The integration does not show whether a code is currently armed.

To use it from a dashboard, add an `input_text` helper (pattern `^\d{4}$`) for the code, a script that calls `keywe.set_otp` with `{{ states('input_text.guest_code') }}`, and a button card with a `perform-action` tap action for the script. Do the same for `keywe.clear_otp`.

## Requirements

Home Assistant 2026.12 or later, with a Bluetooth adapter (or Bluetooth proxy) within range of the lock.

## Installation

1. Go to **Settings** > **Marketplace**.
2. Select **Add from link**.
3. Enter `earthpyy/ha-epic-keywe-doorlock` and select **Add**.
4. Open the repository and install it.

## Setup

1. Add the integration. A nearby lock named `KeyWe_<MAC>` is discovered automatically; otherwise choose it from the list.
2. Enter the lock's eKey: 12 hex characters (6 bytes), for example `a1b2c3d4e5f6`. This is the credential issued when the lock was set up. It is stored in the config entry.
3. The integration checks the eKey with a real session before saving. If the lock later rejects it, Home Assistant asks you to re-enter it.

The lock must be in normal (control) mode. Registering a new eKey is not supported here.

This project is not affiliated with the lock's manufacturer.
