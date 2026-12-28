"""Thresholds of the battery optimisation, adjustable from dashboards."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SolarForecastConfigEntry
from .entity import SolarForecastEntity
from .optimizer import BatteryOptimizer

PARALLEL_UPDATES = 0

NUMBERS = (
    ("export_threshold_w", UnitOfPower.WATT, 0, 50000, 100),
    ("forecast_threshold_kwh", UnitOfEnergy.KILO_WATT_HOUR, 0, 500, 1),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolarForecastConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the threshold numbers."""
    optimizer = entry.runtime_data.optimizer
    if optimizer is not None:
        async_add_entities(ThresholdNumber(entry, optimizer, *n) for n in NUMBERS)


class ThresholdNumber(SolarForecastEntity, NumberEntity):
    """One threshold."""

    _attr_mode = NumberMode.BOX

    def __init__(self, entry, optimizer: BatteryOptimizer, key, unit, lo, hi, step) -> None:
        """Initialize."""
        super().__init__(entry, key)
        self._opt = optimizer
        self._key = key
        self._attr_native_unit_of_measurement = unit
        self._attr_native_min_value = lo
        self._attr_native_max_value = hi
        self._attr_native_step = step

    async def async_added_to_hass(self) -> None:
        """Follow the optimizer."""
        self.async_on_remove(self._opt.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> float:
        """Current value (the daily threshold: the one in use, auto or manual)."""
        if self._key == "forecast_threshold_kwh":
            return self._opt.effective_threshold_kwh
        return getattr(self._opt, self._key)

    @property
    def extra_state_attributes(self) -> dict | None:
        """Mode and recommended value of the daily threshold."""
        if self._key != "forecast_threshold_kwh":
            return None
        info = self._opt.threshold_info()
        return {
            "mode": info["mode"],
            "recommended_kwh": info["recommended_kwh"],
            "manual_kwh": info["manual_kwh"],
        }

    async def async_set_native_value(self, value: float) -> None:
        """Change the threshold."""
        await self._opt.async_set_threshold(self._key, value)
