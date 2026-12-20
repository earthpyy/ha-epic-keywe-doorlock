"""Binary sensors: door open and low battery."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import KeyWeStatus
from .coordinator import KeyWeConfigEntry, KeyWeCoordinator
from .entity import KeyWeEntity


@dataclass(frozen=True, kw_only=True)
class KeyWeBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a KeyWe binary sensor."""

    value_fn: Callable[[KeyWeStatus], bool]


DESCRIPTIONS = (
    KeyWeBinarySensorDescription(
        key="door",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda status: status.opened,
    ),
    KeyWeBinarySensorDescription(
        key="low_battery",
        device_class=BinarySensorDeviceClass.BATTERY,
        value_fn=lambda status: status.low_battery,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KeyWeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(KeyWeBinarySensor(coordinator, d) for d in DESCRIPTIONS)


class KeyWeBinarySensor(KeyWeEntity, BinarySensorEntity):
    """A status flag of the lock."""

    entity_description: KeyWeBinarySensorDescription

    def __init__(
        self, coordinator: KeyWeCoordinator, description: KeyWeBinarySensorDescription
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return the flag value."""
        return self.entity_description.value_fn(self.coordinator.data)
