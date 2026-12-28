"""Battery charge optimisation running inside Home Assistant."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, State, callback
from homeassistant.helpers.event import async_track_sunset, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import get_astral_event_next, is_up
from homeassistant.util import dt as dt_util

from .battery import BatteryDecision, BatteryInputs, BatteryParams, decide, gain_power_w
from .const import (
    CONF_BAT_INTERVAL,
    CONF_BAT_LIMIT_ENTITY,
    CONF_BAT_POWER_ENTITY,
    CONF_BAT_POWER_INVERT,
    CONF_BAT_SOC_ENTITY,
    CONF_CAPACITY_KWH,
    CONF_CAR_ENTITY,
    CONF_CAR_THRESHOLD_W,
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_INVERT,
    CONF_EXPORT_LIMIT_KW,
    CONF_HOUSE_KW,
    CONF_INVERTER_KW,
    CONF_LOAD_ENTITY,
    CONF_MAX_CHARGE_W,
    CONF_MIN_STEP_W,
    CONF_PRICE,
    CONF_PRICE_ENTITY,
    CONF_PV_POWER_ENTITY,
    CONF_RESERVE_HOURS,
    CONF_SAFETY_FACTOR,
    DEFAULT_BAT_INTERVAL,
    DEFAULT_CAPACITY_KWH,
    DEFAULT_CAR_THRESHOLD_W,
    DEFAULT_EXPORT_THRESHOLD_W,
    DEFAULT_FORECAST_THRESHOLD_KWH,
    DEFAULT_HOUSE_KW,
    DEFAULT_MIN_STEP_W,
    DEFAULT_RESERVE_HOURS,
    DEFAULT_SAFETY_FACTOR,
    DOMAIN,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

GAIN_TICK = timedelta(seconds=30)
POWER_UNITS = {"w": 1.0, "kw": 1000.0, "mw": 1_000_000.0}


def _float(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(state.state)
    except ValueError:
        return None


def power_w(state: State | None, invert: bool = False) -> float | None:
    """Power of a sensor in W, whatever its unit (W, kW, MW)."""
    value = _float(state)
    if value is None or state is None:
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
    value *= POWER_UNITS.get(unit, 1.0)
    return -value if invert else value


class BatteryOptimizer:
    """Adjusts a `number` charge-limit entity from the forecast and live power."""

    def __init__(self, hass: HomeAssistant, coordinator: Any, settings: dict[str, Any]) -> None:
        """Initialize."""
        self.hass = hass
        self.coordinator = coordinator
        self.cfg = settings
        self.entry_id: str = coordinator.config_entry.entry_id
        self.limit_entity: str = settings[CONF_BAT_LIMIT_ENTITY]
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{self.entry_id}.battery"
        )
        self.enabled = False
        self.export_threshold_w = float(DEFAULT_EXPORT_THRESHOLD_W)
        self.forecast_threshold_kwh = float(DEFAULT_FORECAST_THRESHOLD_KWH)
        self.decision: BatteryDecision | None = None
        self.last_set: tuple[datetime, float] | None = None
        self.last_error: str | None = None
        self.gain_w = 0.0
        self.energy = {"total": 0.0, "today": 0.0, "month": 0.0}
        self.money = {"total": 0.0, "today": 0.0, "month": 0.0}
        self._day = ""
        self._month = ""
        self._gain_at: datetime | None = None
        self._listeners: list[Callable[[], None]] = []
        self._unsub: list[CALLBACK_TYPE] = []

    # ------------------------------------------------------------------ setup
    @property
    def max_charge_w(self) -> float:
        """Maximum charge limit: the setting, else the entity's max."""
        configured = self.cfg.get(CONF_MAX_CHARGE_W)
        if configured:
            return float(configured)
        state = self.hass.states.get(self.limit_entity)
        if state is not None and state.attributes.get("max") is not None:
            return float(state.attributes["max"]) * self._limit_factor(state)
        return 7500.0

    @property
    def params(self) -> BatteryParams:
        """Current parameters."""
        c = self.cfg
        return BatteryParams(
            max_charge_w=self.max_charge_w,
            capacity_kwh=float(c.get(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH)),
            house_kw=float(c.get(CONF_HOUSE_KW, DEFAULT_HOUSE_KW)),
            safety_factor=float(c.get(CONF_SAFETY_FACTOR, DEFAULT_SAFETY_FACTOR)),
            reserve_hours=float(c.get(CONF_RESERVE_HOURS, DEFAULT_RESERVE_HOURS)),
            min_step_w=float(c.get(CONF_MIN_STEP_W, DEFAULT_MIN_STEP_W)),
            car_threshold_w=float(c.get(CONF_CAR_THRESHOLD_W, DEFAULT_CAR_THRESHOLD_W)),
            export_threshold_w=self.export_threshold_w,
            forecast_threshold_kwh=self.forecast_threshold_kwh,
        )

    async def async_start(self) -> None:
        """Load saved state and start the timers."""
        saved = await self._store.async_load() or {}
        self.enabled = bool(saved.get("enabled", False))
        self.export_threshold_w = float(saved.get("export_threshold_w", DEFAULT_EXPORT_THRESHOLD_W))
        self.forecast_threshold_kwh = float(
            saved.get("forecast_threshold_kwh", DEFAULT_FORECAST_THRESHOLD_KWH)
        )
        self.energy.update(saved.get("energy", {}))
        self.money.update(saved.get("money", {}))
        self._day = saved.get("day", "")
        self._month = saved.get("month", "")
        interval = timedelta(seconds=int(self.cfg.get(CONF_BAT_INTERVAL, DEFAULT_BAT_INTERVAL)))
        self._unsub.append(async_track_time_interval(self.hass, self._tick_timer, interval))
        self._unsub.append(async_track_time_interval(self.hass, self._gain_timer, GAIN_TICK))
        self._unsub.append(async_track_sunset(self.hass, self._sunset))
        self._unsub.append(self.coordinator.async_add_listener(self._notify))
        await self.async_tick()

    async def async_stop(self) -> None:
        """Stop; leave the battery charging at full power."""
        for unsub in self._unsub:
            unsub()
        self._unsub.clear()
        if self.enabled:
            await self._set_limit(self.max_charge_w)
        await self._save()

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        """Entities register here to be updated."""
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    async def _save(self) -> None:
        await self._store.async_save(
            {
                "enabled": self.enabled,
                "export_threshold_w": self.export_threshold_w,
                "forecast_threshold_kwh": self.forecast_threshold_kwh,
                "energy": self.energy,
                "money": self.money,
                "day": self._day,
                "month": self._month,
            }
        )

    # --------------------------------------------------------------- controls
    async def async_set_enabled(self, enabled: bool) -> None:
        """Switch the optimisation on / off."""
        self.enabled = enabled
        await self._save()
        await self.async_tick(restore=not enabled)

    async def async_set_threshold(self, key: str, value: float) -> None:
        """Change the export or forecast threshold."""
        if key == "export_threshold_w":
            self.export_threshold_w = float(value)
        else:
            self.forecast_threshold_kwh = float(value)
        await self._save()
        await self.async_tick()

    # ------------------------------------------------------------------ logic
    async def _tick_timer(self, now: datetime) -> None:
        await self.async_tick()

    async def _sunset(self) -> None:
        await self.async_tick(restore=True)

    def _forecast(self) -> tuple[float | None, float | None]:
        data = getattr(self.coordinator, "data", None)
        if data is None or data.first is None or data.last is None:
            return None, None
        today = dt_util.now().date()
        start = dt_util.as_utc(dt_util.start_of_local_day(today))
        end = dt_util.as_utc(dt_util.start_of_local_day(today + timedelta(days=1)))
        if data.first > start or data.last < end:
            return None, None
        now = dt_util.utcnow()
        return data.energy(start, end), data.energy(now, end, "p10")

    @staticmethod
    def _limit_factor(state: State) -> float:
        unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
        return POWER_UNITS.get(unit, 1.0)

    def inputs(self, restore: bool = False) -> BatteryInputs:
        """Collect the current values."""
        st = self.hass.states.get
        c = self.cfg
        limit_state = st(self.limit_entity)
        current = None
        if (value := _float(limit_state)) is not None and limit_state is not None:
            current = value * self._limit_factor(limit_state)
        today, remaining = self._forecast()
        now = dt_util.utcnow()
        sunset = get_astral_event_next(self.hass, "sunset", now)
        return BatteryInputs(
            enabled=self.enabled,
            sun_up=is_up(self.hass, now),
            restore_event=restore,
            current_limit_w=current,
            soc=_float(st(c.get(CONF_BAT_SOC_ENTITY) or "")),
            battery_power_w=power_w(
                st(c.get(CONF_BAT_POWER_ENTITY) or ""), bool(c.get(CONF_BAT_POWER_INVERT))
            ),
            export_w=power_w(st(c.get(CONF_EXPORT_ENTITY) or ""), bool(c.get(CONF_EXPORT_INVERT))),
            car_w=power_w(st(c.get(CONF_CAR_ENTITY) or "")) if c.get(CONF_CAR_ENTITY) else 0.0,
            forecast_today_kwh=today,
            forecast_remaining_p10_kwh=remaining,
            hours_to_sunset=(sunset - now).total_seconds() / 3600,
        )

    async def async_tick(self, restore: bool = False) -> None:
        """Run the decision and change the limit if needed."""
        try:
            decision = decide(self.inputs(restore), self.params)
        except Exception as err:  # noqa: BLE001 - a bad sensor must not kill the loop
            self.last_error = str(err)
            _LOGGER.exception("Battery optimisation failed")
            self._notify()
            return
        self.decision = decision
        if decision.apply:
            await self._set_limit(decision.target_w)
        self._notify()

    async def _set_limit(self, target_w: float) -> None:
        state = self.hass.states.get(self.limit_entity)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            self.last_error = f"{self.limit_entity} is unavailable"
            return
        factor = self._limit_factor(state)
        value = target_w / factor
        lo = state.attributes.get("min")
        hi = state.attributes.get("max")
        if lo is not None:
            value = max(value, float(lo))
        if hi is not None:
            value = min(value, float(hi))
        step = float(state.attributes.get("step") or 0)
        if step > 0:
            value = round(round(value / step) * step, 6)
        if float(value).is_integer():
            value = int(value)
        try:
            await self.hass.services.async_call(
                "number",
                "set_value",
                {"entity_id": self.limit_entity, "value": value},
                blocking=True,
            )
        except Exception as err:  # noqa: BLE001
            self.last_error = f"Could not set {self.limit_entity}: {err}"
            _LOGGER.warning(self.last_error)
            return
        self.last_error = None
        self.last_set = (dt_util.utcnow(), target_w)

    # ------------------------------------------------------------------- gain
    def price(self) -> float:
        """Value of one kWh saved (injection tariff)."""
        entity = self.cfg.get(CONF_PRICE_ENTITY)
        if entity and (value := _float(self.hass.states.get(entity))) is not None:
            return value
        return float(self.cfg.get(CONF_PRICE) or 0.0)

    def _current_gain_w(self) -> float:
        st = self.hass.states.get
        c = self.cfg
        inverter = c.get(CONF_INVERTER_KW)
        export_limit = c.get(CONF_EXPORT_LIMIT_KW)
        return gain_power_w(
            self.enabled,
            power_w(st(c.get(CONF_PV_POWER_ENTITY) or "")),
            power_w(st(c.get(CONF_LOAD_ENTITY) or "")),
            power_w(st(c.get(CONF_BAT_POWER_ENTITY) or ""), bool(c.get(CONF_BAT_POWER_INVERT))),
            float(inverter) * 1000 if inverter else None,
            float(export_limit) * 1000 if export_limit is not None and export_limit != "" else None,
        )

    async def _gain_timer(self, now: datetime) -> None:
        self.update_gain(now)

    @callback
    def update_gain(self, now: datetime | None = None) -> None:
        """Integrate the saved power (left Riemann sum)."""
        now = now or dt_util.utcnow()
        local = dt_util.as_local(now)
        day, month = local.date().isoformat(), local.strftime("%Y-%m")
        if day != self._day:
            self._day = day
            self.energy["today"] = 0.0
            self.money["today"] = 0.0
        if month != self._month:
            self._month = month
            self.energy["month"] = 0.0
            self.money["month"] = 0.0
        if self._gain_at is not None and self.gain_w > 0:
            hours = min((now - self._gain_at).total_seconds(), 600) / 3600
            kwh = self.gain_w / 1000 * hours
            lei = kwh * self.price()
            for key in self.energy:
                self.energy[key] += kwh
                self.money[key] += lei
        self._gain_at = now
        self.gain_w = self._current_gain_w()
        self._store.async_delay_save(
            lambda: {
                "enabled": self.enabled,
                "export_threshold_w": self.export_threshold_w,
                "forecast_threshold_kwh": self.forecast_threshold_kwh,
                "energy": self.energy,
                "money": self.money,
                "day": self._day,
                "month": self._month,
            },
            60,
        )
        self._notify()

    # ------------------------------------------------------------------ card
    def card_info(self) -> dict[str, Any]:
        """Everything the dashboard card needs."""
        c = self.cfg
        d = self.decision
        return {
            "limit_entity": self.limit_entity,
            "soc_entity": c.get(CONF_BAT_SOC_ENTITY),
            "battery_power_entity": c.get(CONF_BAT_POWER_ENTITY),
            "battery_power_invert": bool(c.get(CONF_BAT_POWER_INVERT)),
            "export_entity": c.get(CONF_EXPORT_ENTITY),
            "export_invert": bool(c.get(CONF_EXPORT_INVERT)),
            "car_entity": c.get(CONF_CAR_ENTITY),
            "pv_entity": c.get(CONF_PV_POWER_ENTITY),
            "price_entity": c.get(CONF_PRICE_ENTITY),
            "price": self.price(),
            "max_charge_w": self.max_charge_w,
            "enabled": self.enabled,
            "decision": None
            if d is None
            else {"state": d.state, "reason": d.reason, "target_w": d.target_w, **d.details},
            "last_set": None
            if self.last_set is None
            else {"at": self.last_set[0].isoformat(), "value_w": self.last_set[1]},
            "last_error": self.last_error,
        }
