"""Sensors compatible with the Solcast / Forecast.Solar integrations."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .battery import (
    REASON_LOW_FORECAST,
    REASON_MISSING_DATA,
    REASON_NIGHT,
    REASON_NOT_ENOUGH,
    REASON_OK,
    REASON_SUNSET,
    REASON_SWITCHED_OFF,
    REC_NOT_FULL,
    REC_NOT_NEEDED,
    REC_RECOMMENDED,
    REC_UNKNOWN,
    STATE_CHARGING,
    STATE_DELAYING,
    STATE_NIGHT,
    STATE_OFF,
)
from .const import ATTRIBUTION, DOMAIN, NAME
from .coordinator import SolarForecastConfigEntry, SolarForecastCoordinator
from .entity import SolarForecastEntity
from .forecast import Forecast
from .optimizer import BatteryOptimizer

PARALLEL_UPDATES = 0

HALF_HOUR = timedelta(minutes=30)
HOUR = timedelta(hours=1)


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = dt_util.start_of_local_day(day)
    end = dt_util.start_of_local_day(day + timedelta(days=1))
    return dt_util.as_utc(start), dt_util.as_utc(end)


def _local_blocks(
    forecast: Forecast, start: datetime, end: datetime, length: timedelta
) -> list[dict[str, Any]]:
    blocks = forecast.blocks(start, end, length)
    for block in blocks:
        block["period_start"] = dt_util.as_local(block["period_start"])
    return blocks


def _day_attrs(forecast: Forecast, day: date) -> dict[str, Any]:
    start, end = _day_bounds(day)
    return {
        "estimate": round(forecast.energy(start, end), 4),
        "estimate10": round(forecast.energy(start, end, "p10"), 4),
        "estimate90": round(forecast.energy(start, end, "p90"), 4),
        "dayname": dt_util.as_local(start).strftime("%A"),
        "detailedForecast": _local_blocks(forecast, start, end, HALF_HOUR),
        "detailedHourly": _local_blocks(forecast, start, end, HOUR),
    }


def _today() -> date:
    return dt_util.now().date()


def _day_energy(offset: int) -> Callable[[SolarForecastCoordinator, datetime], Any]:
    def value(coord: SolarForecastCoordinator, now: datetime) -> Any:
        start, end = _day_bounds(_today() + timedelta(days=offset))
        if coord.data.last is None or coord.data.last < end:
            return None
        return round(coord.data.energy(start, end), 3)

    return value


def _day_attributes(offset: int) -> Callable[[SolarForecastCoordinator, datetime], dict[str, Any]]:
    def attrs(coord: SolarForecastCoordinator, now: datetime) -> dict[str, Any]:
        return _day_attrs(coord.data, _today() + timedelta(days=offset))

    return attrs


def _remaining(coord: SolarForecastCoordinator, now: datetime) -> Any:
    _, end = _day_bounds(_today())
    return round(coord.data.energy(now, end), 3)


def _remaining_attrs(coord: SolarForecastCoordinator, now: datetime) -> dict[str, Any]:
    _, end = _day_bounds(_today())
    data = coord.data
    return {
        "estimate": round(data.energy(now, end), 4),
        "estimate10": round(data.energy(now, end, "p10"), 4),
        "estimate90": round(data.energy(now, end, "p90"), 4),
    }


def _hour_energy(offset: int) -> Callable[[SolarForecastCoordinator, datetime], Any]:
    def value(coord: SolarForecastCoordinator, now: datetime) -> Any:
        start = (
            dt_util.as_utc(dt_util.as_local(now).replace(minute=0, second=0, microsecond=0))
            + HOUR * offset
        )
        return round(coord.data.energy(start, start + HOUR) * 1000)

    return value


def _hour_attrs(offset: int) -> Callable[[SolarForecastCoordinator, datetime], dict[str, Any]]:
    def attrs(coord: SolarForecastCoordinator, now: datetime) -> dict[str, Any]:
        start = (
            dt_util.as_utc(dt_util.as_local(now).replace(minute=0, second=0, microsecond=0))
            + HOUR * offset
        )
        data = coord.data
        return {
            "estimate": round(data.energy(start, start + HOUR) * 1000),
            "estimate10": round(data.energy(start, start + HOUR, "p10") * 1000),
            "estimate90": round(data.energy(start, start + HOUR, "p90") * 1000),
        }

    return attrs


def _power(minutes: int) -> Callable[[SolarForecastCoordinator, datetime], Any]:
    def value(coord: SolarForecastCoordinator, now: datetime) -> Any:
        kw = coord.data.power_at(now + timedelta(minutes=minutes))
        return None if kw is None else round(kw * 1000)

    return value


def _power_attrs(minutes: int) -> Callable[[SolarForecastCoordinator, datetime], dict[str, Any]]:
    def attrs(coord: SolarForecastCoordinator, now: datetime) -> dict[str, Any]:
        when = now + timedelta(minutes=minutes)
        out: dict[str, Any] = {}
        for key, attr in (("estimate", "p50"), ("estimate10", "p10"), ("estimate90", "p90")):
            kw = coord.data.power_at(when, attr)
            out[key] = None if kw is None else round(kw * 1000)
        return out

    return attrs


def _peak(offset: int, want_time: bool) -> Callable[[SolarForecastCoordinator, datetime], Any]:
    def value(coord: SolarForecastCoordinator, now: datetime) -> Any:
        start, end = _day_bounds(_today() + timedelta(days=offset))
        peak = coord.data.peak(start, end)
        if peak is None:
            return None
        if want_time:
            return peak[0] if peak[1] > 0 else None
        return round(peak[1] * 1000)

    return value


def _calibration_attrs(coord: SolarForecastCoordinator, now: datetime) -> dict[str, Any]:
    return {
        "sensor": coord.calibration_sensor,
        "daily_ratios": coord.calibration_days,
    }


def _last_polled_attrs(coord: SolarForecastCoordinator, now: datetime) -> dict[str, Any]:
    data = coord.data
    return {
        "last_error": coord.last_error,
        "ensemble_hours": data.ensemble_hours,
        "ensemble_models": coord.models,
        "limit_kw": coord.limit,
        "total_kwp": coord.total_kwp,
    }


@dataclass(frozen=True, kw_only=True)
class SolarSensorDescription(SensorEntityDescription):
    """Describes one forecast sensor."""

    value: Callable[[SolarForecastCoordinator, datetime], Any]
    attrs: Callable[[SolarForecastCoordinator, datetime], dict[str, Any]] | None = None


ENERGY = {
    "device_class": SensorDeviceClass.ENERGY,
    "native_unit_of_measurement": UnitOfEnergy.KILO_WATT_HOUR,
    "suggested_display_precision": 2,
}
ENERGY_WH = {
    "device_class": SensorDeviceClass.ENERGY,
    "native_unit_of_measurement": UnitOfEnergy.WATT_HOUR,
    "suggested_display_precision": 0,
}
POWER = {
    "device_class": SensorDeviceClass.POWER,
    "native_unit_of_measurement": UnitOfPower.WATT,
    "suggested_display_precision": 0,
}


def _descriptions(days: int) -> list[SolarSensorDescription]:
    out = [
        SolarSensorDescription(
            key="forecast_today",
            translation_key="forecast_today",
            value=_day_energy(0),
            attrs=_day_attributes(0),
            **ENERGY,
        ),
        SolarSensorDescription(
            key="forecast_tomorrow",
            translation_key="forecast_tomorrow",
            value=_day_energy(1),
            attrs=_day_attributes(1),
            **ENERGY,
        ),
    ]
    for n in range(3, min(days, 7) + 1):
        out.append(
            SolarSensorDescription(
                key=f"forecast_day_{n}",
                translation_key=f"forecast_day_{n}",
                value=_day_energy(n - 1),
                attrs=_day_attributes(n - 1),
                entity_registry_enabled_default=False,
                **ENERGY,
            )
        )
    out += [
        SolarSensorDescription(
            key="forecast_remaining_today",
            translation_key="forecast_remaining_today",
            value=_remaining,
            attrs=_remaining_attrs,
            **ENERGY,
        ),
        SolarSensorDescription(
            key="forecast_this_hour",
            translation_key="forecast_this_hour",
            value=_hour_energy(0),
            attrs=_hour_attrs(0),
            **ENERGY_WH,
        ),
        SolarSensorDescription(
            key="forecast_next_hour",
            translation_key="forecast_next_hour",
            value=_hour_energy(1),
            attrs=_hour_attrs(1),
            **ENERGY_WH,
        ),
        SolarSensorDescription(
            key="power_now",
            translation_key="power_now",
            value=_power(0),
            attrs=_power_attrs(0),
            **POWER,
        ),
        SolarSensorDescription(
            key="power_in_30_minutes",
            translation_key="power_in_30_minutes",
            value=_power(30),
            attrs=_power_attrs(30),
            **POWER,
        ),
        SolarSensorDescription(
            key="power_in_1_hour",
            translation_key="power_in_1_hour",
            value=_power(60),
            attrs=_power_attrs(60),
            **POWER,
        ),
        SolarSensorDescription(
            key="peak_forecast_today",
            translation_key="peak_forecast_today",
            value=_peak(0, False),
            **POWER,
        ),
        SolarSensorDescription(
            key="peak_time_today",
            translation_key="peak_time_today",
            value=_peak(0, True),
            device_class=SensorDeviceClass.TIMESTAMP,
        ),
        SolarSensorDescription(
            key="peak_forecast_tomorrow",
            translation_key="peak_forecast_tomorrow",
            value=_peak(1, False),
            **POWER,
        ),
        SolarSensorDescription(
            key="peak_time_tomorrow",
            translation_key="peak_time_tomorrow",
            value=_peak(1, True),
            device_class=SensorDeviceClass.TIMESTAMP,
        ),
        SolarSensorDescription(
            key="api_last_polled",
            translation_key="api_last_polled",
            value=lambda c, now: c.data_age,
            attrs=_last_polled_attrs,
            device_class=SensorDeviceClass.TIMESTAMP,
            entity_category=EntityCategory.DIAGNOSTIC,
        ),
        SolarSensorDescription(
            key="calibration_factor",
            translation_key="calibration_factor",
            value=lambda c, now: c.factor,
            attrs=_calibration_attrs,
            suggested_display_precision=3,
            entity_category=EntityCategory.DIAGNOSTIC,
        ),
    ]
    return out


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolarForecastConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        SolarForecastSensor(coordinator, description)
        for description in _descriptions(coordinator.days)
    ]
    if coordinator.optimizer is not None:
        entities += [
            BatterySensor(entry, coordinator.optimizer, desc, hass.config.currency)
            for desc in BATTERY_SENSORS
        ]
    async_add_entities(entities)


class SolarForecastSensor(CoordinatorEntity[SolarForecastCoordinator], SensorEntity):
    """One forecast value."""

    entity_description: SolarSensorDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _unrecorded_attributes = frozenset({"detailedForecast", "detailedHourly", "daily_ratios"})

    def __init__(
        self, coordinator: SolarForecastCoordinator, description: SolarSensorDescription
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title or NAME,
            manufacturer="Open-Meteo",
            model="PV forecast (P10 / P50 / P90)",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://open-meteo.com/",
        )

    @property
    def native_value(self) -> Any:
        """Current value."""
        return self.entity_description.value(self.coordinator, dt_util.utcnow())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Solcast-style attributes."""
        if self.entity_description.attrs is None:
            return None
        return self.entity_description.attrs(self.coordinator, dt_util.utcnow())


# --------------------------------------------------------------------- battery
@dataclass(frozen=True, kw_only=True)
class BatterySensorDescription(SensorEntityDescription):
    """Describes one battery optimisation sensor."""

    value: Callable[[BatteryOptimizer], Any]
    money: bool = False
    attrs: Callable[[BatteryOptimizer], dict[str, Any]] | None = None


def _status_attrs(opt: BatteryOptimizer) -> dict[str, Any]:
    info = opt.card_info()
    d = info["decision"] or {}
    return {
        "reason": d.get("reason"),
        "target_w": d.get("target_w"),
        "needed_kwh": d.get("needed_kwh"),
        "available_kwh": d.get("available_kwh"),
        "hours_to_sunset": d.get("hours_to_sunset"),
        "consumption_kw": d.get("consumption_kw"),
        "forecast_today_kwh": d.get("forecast_today_kwh"),
        "forecast_remaining_p10_kwh": d.get("forecast_remaining_p10_kwh"),
        "export_w": d.get("export_w"),
        "battery_charge_w": d.get("battery_charge_w"),
        "export_threshold_w": d.get("export_threshold_w"),
        "last_set": info["last_set"],
        "last_error": info["last_error"],
    }


def _ts(value: str | None) -> datetime | None:
    return dt_util.parse_datetime(value) if value else None


def _rec_attrs(opt: BatteryOptimizer) -> dict[str, Any]:
    return {k: v for k, v in opt.recommendation.items() if k != "state"}


BATTERY_SENSORS: tuple[BatterySensorDescription, ...] = (
    BatterySensorDescription(
        key="optimization_recommendation",
        translation_key="optimization_recommendation",
        device_class=SensorDeviceClass.ENUM,
        options=[REC_RECOMMENDED, REC_NOT_NEEDED, REC_NOT_FULL, REC_UNKNOWN],
        value=lambda o: o.recommendation.get("state"),
        attrs=_rec_attrs,
    ),
    BatterySensorDescription(
        key="battery_time_to_full",
        translation_key="battery_time_to_full",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value=lambda o: o.live_charge()["time_to_full_min"],
    ),
    BatterySensorDescription(
        key="battery_full_at",
        translation_key="battery_full_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda o: _ts(o.recommendation.get("full_at_forecast")),
    ),
    BatterySensorDescription(
        key="optimization_expected_gain",
        translation_key="optimization_expected_gain",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=lambda o: o.recommendation.get("expected_gain_kwh"),
    ),
    BatterySensorDescription(
        key="battery_optimization_status",
        translation_key="battery_optimization_status",
        device_class=SensorDeviceClass.ENUM,
        options=[STATE_OFF, STATE_NIGHT, STATE_DELAYING, STATE_CHARGING],
        value=lambda o: o.decision.state if o.decision else None,
    ),
    BatterySensorDescription(
        key="battery_optimization_reason",
        translation_key="battery_optimization_reason",
        device_class=SensorDeviceClass.ENUM,
        options=[
            REASON_SWITCHED_OFF,
            REASON_NIGHT,
            REASON_MISSING_DATA,
            REASON_LOW_FORECAST,
            REASON_SUNSET,
            REASON_NOT_ENOUGH,
            REASON_OK,
        ],
        value=lambda o: o.decision.reason if o.decision else None,
    ),
    BatterySensorDescription(
        key="battery_target_limit",
        translation_key="battery_target_limit",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        value=lambda o: o.decision.target_w if o.decision else None,
    ),
    BatterySensorDescription(
        key="optimization_gain_power",
        translation_key="optimization_gain_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value=lambda o: o.gain_w,
    ),
    BatterySensorDescription(
        key="optimization_gain_energy",
        translation_key="optimization_gain_energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=lambda o: round(o.energy["total"], 4),
    ),
    BatterySensorDescription(
        key="optimization_gain_today",
        translation_key="optimization_gain_today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=lambda o: round(o.energy["today"], 4),
    ),
    BatterySensorDescription(
        key="optimization_gain_month",
        translation_key="optimization_gain_month",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=lambda o: round(o.energy["month"], 4),
    ),
    BatterySensorDescription(
        key="optimization_gain_money_today",
        translation_key="optimization_gain_money_today",
        money=True,
        value=lambda o: round(o.money["today"], 2),
    ),
    BatterySensorDescription(
        key="optimization_gain_money_month",
        translation_key="optimization_gain_money_month",
        money=True,
        value=lambda o: round(o.money["month"], 2),
    ),
    BatterySensorDescription(
        key="optimization_gain_money_total",
        translation_key="optimization_gain_money_total",
        money=True,
        value=lambda o: round(o.money["total"], 2),
    ),
)


class BatterySensor(SolarForecastEntity, SensorEntity):
    """A value of the battery optimisation."""

    entity_description: BatterySensorDescription

    def __init__(self, entry, optimizer: BatteryOptimizer, description, currency: str) -> None:
        """Initialize."""
        super().__init__(entry, description.key)
        self.entity_description = description
        self._opt = optimizer
        if description.money:
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = currency
            self._attr_suggested_display_precision = 2

    async def async_added_to_hass(self) -> None:
        """Follow the optimizer."""
        self.async_on_remove(self._opt.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> Any:
        """Current value."""
        return self.entity_description.value(self._opt)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Details of the decision on the status sensor."""
        if self.entity_description.key == "battery_optimization_status":
            return _status_attrs(self._opt)
        if self.entity_description.attrs is not None:
            return self.entity_description.attrs(self._opt)
        return None
