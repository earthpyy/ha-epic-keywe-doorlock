# EPIC KeyWe Door Lock for Home Assistant

<img src="https://raw.githubusercontent.com/earthpyy/ha-epic-keywe-doorlock/main/custom_components/keywe/brand/icon.png" alt="EPIC KeyWe Door Lock icon" width="128">

Control a KeyWe (Guardtec) Bluetooth smart lock from Home Assistant, fully offline. The vendor's cloud shut down in December 2023; this integration speaks the lock's publicly documented BLE protocol directly.

## Features

- `lock` entity to lock and unlock the door.
- `binary_sensor` for door open and low battery.
- Status is polled every 5 minutes (1-60, configurable in the integration options). Each poll or command opens a short Bluetooth session and disconnects afterwards, so the lock's battery and its other clients (such as a phone) are not held up.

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
