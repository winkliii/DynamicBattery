"""Switch that turns the battery charge optimisation on and off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SolarForecastConfigEntry
from .entity import SolarForecastEntity
from .optimizer import BatteryOptimizer

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolarForecastConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch when the optimisation is configured."""
    optimizer = entry.runtime_data.optimizer
    if optimizer is not None:
        async_add_entities(
            [
                OptimizationSwitch(entry, optimizer),
                AutoThresholdSwitch(entry, optimizer),
                HouseOnlySwitch(entry, optimizer),
            ]
        )


class OptimizationSwitch(SolarForecastEntity, SwitchEntity):
    """Battery charge optimisation on / off."""

    def __init__(self, entry, optimizer: BatteryOptimizer) -> None:
        """Initialize."""
        super().__init__(entry, "battery_optimization")
        self._opt = optimizer

    async def async_added_to_hass(self) -> None:
        """Follow the optimizer."""
        self.async_on_remove(self._opt.add_listener(self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        """Return True when the optimisation runs."""
        return self._opt.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start optimising."""
        await self._opt.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop and charge at full power."""
        await self._opt.async_set_enabled(False)


class AutoThresholdSwitch(SolarForecastEntity, SwitchEntity):
    """Daily forecast threshold: calculated automatically (on) or manual (off)."""

    def __init__(self, entry, optimizer: BatteryOptimizer) -> None:
        """Initialize."""
        super().__init__(entry, "auto_forecast_threshold")
        self._opt = optimizer

    async def async_added_to_hass(self) -> None:
        """Follow the optimizer."""
        self.async_on_remove(self._opt.add_listener(self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        """Return True when the threshold is calculated."""
        return self._opt.auto_threshold

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Calculate the threshold automatically."""
        await self._opt.async_set_auto_threshold(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Use the manual threshold."""
        await self._opt.async_set_auto_threshold(False)


class HouseOnlySwitch(SolarForecastEntity, SwitchEntity):
    """While the car charges, the battery covers only the house."""

    def __init__(self, entry, optimizer: BatteryOptimizer) -> None:
        """Initialize."""
        super().__init__(entry, "battery_house_only")
        self._opt = optimizer

    async def async_added_to_hass(self) -> None:
        """Follow the optimizer."""
        self.async_on_remove(self._opt.add_listener(self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        """Return True when the battery covers only the house."""
        return self._opt.house_only

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Is it lowering the discharge now."""
        return {
            "active": self._opt.house_only_active,
            "house_w": self._opt.house_w(),
            "car_w": self._opt.car_w(),
            "pv_w": self._opt.pv_w(),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Cover only the house."""
        await self._opt.async_set_house_only(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Discharge normally."""
        await self._opt.async_set_house_only(False)
