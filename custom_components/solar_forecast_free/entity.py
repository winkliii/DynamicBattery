"""Common entity base."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import ATTRIBUTION, DOMAIN, NAME


class SolarForecastEntity(Entity):
    """Entity attached to the integration's device."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, entry, key: str) -> None:
        """Initialize."""
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title or NAME,
            manufacturer="Open-Meteo",
            model="PV forecast (P10 / P50 / P90)",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://open-meteo.com/",
        )
