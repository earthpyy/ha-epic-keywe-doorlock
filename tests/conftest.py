"""Shared fixtures."""

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow loading custom_components in every test."""


@pytest.fixture(autouse=True)
def _no_real_bluetooth(hass):
    """Mark the Bluetooth dependencies as loaded so no real stack is set up."""
    hass.config.components.update({"bluetooth", "bluetooth_adapters"})
