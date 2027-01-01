"""Battery charge optimisation running inside Home Assistant."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, State, callback
from homeassistant.helpers.event import async_track_sunset, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import get_astral_event_date, get_astral_event_next, is_up
from homeassistant.util import dt as dt_util

from .battery import (
    REC_RECOMMENDED,
    REC_UNKNOWN,
    BatteryDecision,
    BatteryInputs,
    BatteryParams,
    SimPeriod,
    SimResult,
    auto_threshold_kwh,
    decide,
    gain_power_w,
    next_morning_soc,
    recommend,
    simulate_day,
    split_power,
    time_to_full_h,
)
from .const import (
    CONF_APPROVE_NOTIFY,
    CONF_BACKUP_SOC_ENTITY,
    CONF_BAT_INTERVAL,
    CONF_BAT_LIMIT_ENTITY,
    CONF_BAT_POWER_ENTITY,
    CONF_BAT_POWER_INVERT,
    CONF_BAT_SOC_ENTITY,
    CONF_BAT_VOLTAGE_ENTITY,
    CONF_CAPACITY_KWH,
    CONF_CAR_ENTITY,
    CONF_CAR_METER_ENTITY,
    CONF_CAR_METER_SEPARATE,
    CONF_CAR_THRESHOLD_W,
    CONF_DISCHARGE_LIMIT_ENTITY,
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_INVERT,
    CONF_EXPORT_LIMIT_KW,
    CONF_EXTRA_BATTERIES,
    CONF_EXTRA_INVERTERS,
    CONF_EXTRA_LOADS,
    CONF_FC_SOURCE,
    CONF_HOUSE_ENTITY,
    CONF_HOUSE_KW,
    CONF_HOUSE_SEPARATE,
    CONF_INVERTER_KW,
    CONF_LOAD_ENTITY,
    CONF_MAX_AC_KW,
    CONF_MAX_CHARGE_W,
    CONF_MAX_SOC_ENTITY,
    CONF_MIN_SOC_ENTITY,
    CONF_MIN_STEP_W,
    CONF_NOTIFY_RECOMMEND,
    CONF_PRICE,
    CONF_PRICE_ENTITY,
    CONF_PV_ENERGY_ENTITY,
    CONF_PV_LIMIT_ENTITY,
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
HOUSE_MARGIN_W = 150.0  # discharge a bit more than the house uses, so it never imports for it
HOUSE_STEP_W = 100.0  # discharge limit written in steps, only when it changes this much
SIGN_PV_W = 50.0  # below this there is no production
SIGN_BAT_W = 50.0  # discharging more than this could feed the grid
SIGN_EXPORT_W = 150.0  # export reading that cannot be noise
SIGN_SAMPLES = 6  # consecutive 30 s checks (3 minutes) before the sign is flipped
REC_DAYS = 7
DEFAULT_START_SOC = 20.0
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


@dataclass(slots=True)
class Battery:
    """One battery (with its inverter) the optimisation controls."""

    limit: str
    soc: str | None
    power: str | None
    invert: bool
    capacity_kwh: float
    max_w: float | None  # set by hand; None = the entity's max
    discharge: str | None
    voltage: str | None = None  # battery voltage sensor, for limits in A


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
        self._asked_day = ""
        self.only_today: str | None = None
        self.export_threshold_w = float(DEFAULT_EXPORT_THRESHOLD_W)
        self.forecast_threshold_kwh = float(DEFAULT_FORECAST_THRESHOLD_KWH)  # manual value
        self.auto_threshold = True
        self.house_only = False  # the battery covers only the house, not the car
        self.house_model: dict[str, Any] | None = None
        from .night import NightDischarge  # noqa: PLC0415

        self.night = NightDischarge(self)
        from .voltage import VoltageGuard  # noqa: PLC0415

        self.voltage = VoltageGuard(self)
        self.discharge_normal_w: float | None = None  # discharge limit before we lowered it
        self.discharge_normal: dict[str, float] = {}  # the same, for each battery
        self.house_only_active = False
        self.calc_threshold_kwh: float | None = None  # recommended for today
        self.decision: BatteryDecision | None = None
        self.last_set: tuple[datetime, float] | None = None
        self.last_error: str | None = None
        self.gain_w = 0.0
        self.energy = {"total": 0.0, "today": 0.0, "month": 0.0}
        self.money = {"total": 0.0, "today": 0.0, "month": 0.0}
        self._day = ""
        self._month = ""
        self._gain_at: datetime | None = None
        self.recommendation: dict[str, Any] = {"state": REC_UNKNOWN, "days": []}
        self._sign_bad = 0
        self.checking = False  # the sign check controls the inverter for a while
        self._notified_day = ""
        self._listeners: list[Callable[[], None]] = []
        self._unsub: list[CALLBACK_TYPE] = []

    # ------------------------------------------------------------------ setup
    def batteries(self) -> list[Battery]:
        """The first battery (the main settings) and the other inverters' batteries."""
        c = self.cfg
        cap = float(c.get(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH))
        out = [
            Battery(
                limit=self.limit_entity,
                soc=c.get(CONF_BAT_SOC_ENTITY) or None,
                power=c.get(CONF_BAT_POWER_ENTITY) or None,
                invert=bool(c.get(CONF_BAT_POWER_INVERT)),
                capacity_kwh=cap,
                max_w=float(c[CONF_MAX_CHARGE_W]) if c.get(CONF_MAX_CHARGE_W) else None,
                discharge=c.get(CONF_DISCHARGE_LIMIT_ENTITY) or None,
                voltage=c.get(CONF_BAT_VOLTAGE_ENTITY) or None,
            )
        ]
        for item in c.get(CONF_EXTRA_BATTERIES) or []:
            if not isinstance(item, dict) or not item.get("limit"):
                continue
            if item["limit"] in {b.limit for b in out}:
                continue
            try:
                extra_cap = float(item.get("capacity_kwh") or cap)
            except (TypeError, ValueError):
                extra_cap = cap
            try:
                extra_max = float(item["max_w"]) if item.get("max_w") else None
            except (TypeError, ValueError):
                extra_max = None
            out.append(
                Battery(
                    limit=str(item["limit"]),
                    soc=item.get("soc") or None,
                    power=item.get("power") or None,
                    invert=bool(item.get("invert")),
                    capacity_kwh=extra_cap,
                    max_w=extra_max,
                    discharge=item.get("discharge") or None,
                    voltage=item.get("voltage") or None,
                )
            )
        return out

    def _bat_max_w(self, bat: Battery, main: bool) -> float:
        """Maximum charge of one battery: the setting, else its entity's max."""
        if bat.max_w:
            return bat.max_w
        state = self.hass.states.get(bat.limit)
        if state is not None and state.attributes.get("max") is not None:
            factor = self._limit_factor(state)
            if factor is not None:
                return float(state.attributes["max"]) * factor
        return 7500.0 if main else 0.0

    @property
    def max_charge_w(self) -> float:
        """Maximum charge limit: the sum of the batteries' maximums."""
        return sum(self._bat_max_w(b, i == 0) for i, b in enumerate(self.batteries()))

    @property
    def capacity_kwh(self) -> float:
        """Total capacity of the batteries."""
        return sum(b.capacity_kwh for b in self.batteries())

    def soc_now(self) -> float | None:
        """State of charge of all batteries together (weighted by capacity)."""
        st = self.hass.states.get
        known = [
            (v, b.capacity_kwh)
            for b in self.batteries()
            if (v := _float(st(b.soc or ""))) is not None
        ]
        total = sum(cap for _, cap in known)
        if not known or total <= 0:
            return None
        return sum(v * cap for v, cap in known) / total

    def battery_power_now(self) -> float | None:
        """Charging (+) / discharging (-) power of all batteries together."""
        st = self.hass.states.get
        values = [
            v
            for b in self.batteries()
            if b.power and (v := power_w(st(b.power), b.invert)) is not None
        ]
        return sum(values) if values else None

    def limit_now_w(self) -> float | None:
        """The charge limits set now, added together."""
        total, seen = 0.0, False
        for b in self.batteries():
            state = self.hass.states.get(b.limit)
            if (value := _float(state)) is not None and state is not None:
                if (factor := self._limit_factor(state)) is None:
                    continue
                total += value * factor
                seen = True
        return total if seen else None

    @property
    def params(self) -> BatteryParams:
        """Current parameters."""
        c = self.cfg
        return BatteryParams(
            max_charge_w=self.max_charge_w,
            capacity_kwh=self.capacity_kwh,
            house_kw=self.house_kw_now(),
            safety_factor=float(c.get(CONF_SAFETY_FACTOR, DEFAULT_SAFETY_FACTOR)),
            reserve_hours=float(c.get(CONF_RESERVE_HOURS, DEFAULT_RESERVE_HOURS)),
            min_step_w=float(c.get(CONF_MIN_STEP_W, DEFAULT_MIN_STEP_W)),
            car_threshold_w=float(c.get(CONF_CAR_THRESHOLD_W, DEFAULT_CAR_THRESHOLD_W)),
            export_threshold_w=self.export_threshold_w,
            forecast_threshold_kwh=self.effective_threshold_kwh,
            **self._soc_limits(),
        )

    def export_w_now(self) -> float | None:
        """Power sent into the grid now (W, positive = export)."""
        c = self.cfg
        return power_w(
            self.hass.states.get(c.get(CONF_EXPORT_ENTITY) or ""), bool(c.get(CONF_EXPORT_INVERT))
        )

    def house_kw_fixed(self) -> float:
        """The fixed house consumption from the settings."""
        return float(self.cfg.get(CONF_HOUSE_KW, DEFAULT_HOUSE_KW))

    def house_kw_between(self, start: Any, end: Any) -> float:
        """Expected house consumption (kW): learned from history, else the fixed value."""
        from .consumption import average  # noqa: PLC0415

        m = self.house_model
        v = average(m, start, end) if m and m.get("usable") else None
        return round(v, 3) if v is not None else self.house_kw_fixed()

    def house_kw_now(self) -> float:
        """House consumption for the decision: from now until sunset (or the next 3 h)."""
        now = dt_util.utcnow()
        sunset = get_astral_event_date(self.hass, "sunset", dt_util.now().date())
        end = sunset if sunset is not None and sunset > now + timedelta(minutes=30) else None
        return self.house_kw_between(now, end or now + timedelta(hours=3))

    def house_source(self) -> tuple[str | None, str | None]:
        """The sensor to learn from and the one to subtract (the car), if any."""
        c = self.cfg
        if c.get(CONF_HOUSE_SEPARATE) and c.get(CONF_HOUSE_ENTITY):
            return c[CONF_HOUSE_ENTITY], None
        return c.get(CONF_LOAD_ENTITY), self.car_entity()

    async def async_learn_house(self, *_: Any) -> None:
        """Learn the house consumption from the recorder's statistics (once a day)."""
        from .consumption import async_hourly_kw, fit  # noqa: PLC0415

        entity, minus = self.house_source()
        if not entity:
            self.house_model = None
            return
        try:
            samples = await async_hourly_kw(self.hass, entity, minus)
            self.house_model = fit(samples, dt_util.now(), self.house_kw_fixed())
            self.house_model["entity"] = entity
            self.house_model["at"] = dt_util.utcnow().isoformat()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("House consumption not learned: %s", err)
            self.house_model = {"usable": False, "reason": "error", "error": str(err)}
        self._notify()

    def _soc_limits(self) -> dict[str, float]:
        """End-of-charge and lowest usable SOC, read from the inverter settings."""
        st = self.hass.states.get
        c = self.cfg
        out: dict[str, float] = {}
        top = _float(st(c.get(CONF_MAX_SOC_ENTITY) or ""))
        if top is not None and 1 <= top <= 100:
            out["max_soc"] = top
        floors = [
            v
            for k in (CONF_MIN_SOC_ENTITY, CONF_BACKUP_SOC_ENTITY)
            if (v := _float(st(c.get(k) or ""))) is not None and 0 <= v < 100
        ]
        if floors:
            out["min_soc"] = max(floors)
        return out

    def soc_settings(self) -> dict[str, Any]:
        """The three battery settings for the page."""
        st = self.hass.states.get
        c = self.cfg
        return {
            key: {"entity_id": c.get(conf), "value": _float(st(c.get(conf) or ""))}
            for key, conf in (
                ("backup", CONF_BACKUP_SOC_ENTITY),
                ("min", CONF_MIN_SOC_ENTITY),
                ("max", CONF_MAX_SOC_ENTITY),
            )
            if c.get(conf)
        }

    @property
    def effective_threshold_kwh(self) -> float:
        """Daily forecast threshold in use: calculated (automatic) or manual."""
        if self.auto_threshold and self.calc_threshold_kwh is not None:
            return self.calc_threshold_kwh
        return self.forecast_threshold_kwh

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
        self._notified_day = saved.get("notified_day", "")
        self.auto_threshold = bool(saved.get("auto_threshold", True))
        self.house_only = bool(saved.get("house_only", False))
        self.discharge_normal_w = saved.get("discharge_normal_w")
        self.discharge_normal = dict(saved.get("discharge_normal") or {})
        self._asked_day = saved.get("asked_day", "")
        self.only_today = saved.get("only_today") or None
        self.night.restore(saved)
        await self.voltage.async_start(saved)
        self.hass.async_create_background_task(
            self.voltage.async_learn_history(), f"{DOMAIN} voltage trips history"
        )
        self._unsub.append(
            self.hass.bus.async_listen("mobile_app_notification_action", self._phone_answer)
        )
        interval = timedelta(seconds=int(self.cfg.get(CONF_BAT_INTERVAL, DEFAULT_BAT_INTERVAL)))
        self._unsub.append(async_track_time_interval(self.hass, self._tick_timer, interval))
        self._unsub.append(async_track_time_interval(self.hass, self._gain_timer, GAIN_TICK))
        self._unsub.append(async_track_sunset(self.hass, self._sunset))
        self._unsub.append(
            async_track_time_interval(self.hass, self.async_learn_house, timedelta(hours=24))
        )
        self.hass.async_create_background_task(
            self.async_learn_house(), f"{DOMAIN} learn house consumption"
        )
        self._unsub.append(self.coordinator.async_add_listener(self._notify))
        await self.async_tick()

    async def async_stop(self) -> None:
        """Stop; leave the battery charging at full power."""
        for unsub in self._unsub:
            unsub()
        self._unsub.clear()
        await self.voltage.async_stop()
        if self.enabled:
            await self._set_limit(self.max_charge_w)
        await self._house_restore()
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
                "notified_day": self._notified_day,
                "auto_threshold": self.auto_threshold,
                "house_only": self.house_only,
                "discharge_normal_w": self.discharge_normal_w,
                "discharge_normal": self.discharge_normal,
                "asked_day": self._asked_day,
                "only_today": self.only_today,
                **self.night.saved(),
                **self.voltage.saved(),
            }
        )

    # --------------------------------------------------------------- controls
    async def async_set_enabled(self, enabled: bool) -> None:
        """Switch the optimisation on / off."""
        self.enabled = enabled
        if not enabled:
            self.only_today = None
        await self._save()
        await self.async_tick(restore=not enabled)

    async def async_set_threshold(self, key: str, value: float) -> None:
        """Change the export or forecast threshold."""
        if key == "export_threshold_w":
            self.export_threshold_w = float(value)
        else:
            # a value typed by hand means manual mode
            self.forecast_threshold_kwh = float(value)
            self.auto_threshold = False
        await self._save()
        await self.async_tick()

    async def async_set_house_only(self, on: bool) -> None:
        """The battery covers only the house consumption (not the car)."""
        self.house_only = on
        await self._save()
        await self.async_house_tick()

    def house_w(self) -> float | None:
        """House consumption without the car.

        With a separate meter for the house in the panel (ticked), that meter;
        otherwise the total consumption minus the car.
        """
        st = self.hass.states.get
        c = self.cfg
        if c.get(CONF_HOUSE_SEPARATE) and c.get(CONF_HOUSE_ENTITY):
            return power_w(st(c[CONF_HOUSE_ENTITY]))
        load = power_w(st(c.get(CONF_LOAD_ENTITY) or ""))
        if load is None:
            return None
        car = power_w(st(self.car_entity() or "")) or 0.0
        return max(load - max(car, 0.0), 0.0)

    def inverters(self) -> list[dict[str, str]]:
        """Every inverter's solar power (and today's yield): the first one, then the others."""
        c = self.cfg
        out: list[dict[str, str]] = []
        if c.get(CONF_PV_POWER_ENTITY):
            out.append(
                {
                    "pv": c[CONF_PV_POWER_ENTITY],
                    "energy": c.get(CONF_PV_ENERGY_ENTITY) or "",
                    "name": "",
                }
            )
        for item in c.get(CONF_EXTRA_INVERTERS) or []:
            if (
                isinstance(item, dict)
                and item.get("pv")
                and item["pv"] not in {i["pv"] for i in out}
            ):
                out.append(
                    {
                        "pv": str(item["pv"]),
                        "energy": str(item.get("energy") or ""),
                        "name": str(item.get("name") or ""),
                    }
                )
        return out

    def pv_w(self) -> float | None:
        """Solar production now (all inverters), if a PV power entity is set."""
        total, seen = 0.0, False
        for inv in self.inverters():
            w = power_w(self.hass.states.get(inv["pv"]))
            if w is not None:
                total += w
                seen = True
        return total if seen else None

    def car_entity(self) -> str | None:
        """The car's power: the separate smart meter if ticked, else the charger."""
        c = self.cfg
        if c.get(CONF_CAR_METER_SEPARATE) and c.get(CONF_CAR_METER_ENTITY):
            return c[CONF_CAR_METER_ENTITY]
        return c.get(CONF_CAR_ENTITY)

    def car_w(self) -> float:
        car = power_w(self.hass.states.get(self.car_entity() or ""))
        return max(car or 0.0, 0.0)

    async def _write_w(self, entity_id: str, watts: float) -> bool:
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return False
        factor = self._limit_factor(state)
        if factor is None:
            self.last_error = f"{entity_id} is in A: set the battery voltage sensor"
            return False
        value = watts / factor
        lo, hi = state.attributes.get("min"), state.attributes.get("max")
        if lo is not None:
            value = max(value, float(lo))
        if hi is not None:
            value = min(value, float(hi))
        step = float(state.attributes.get("step") or 0)
        if step > 0:
            value = round(round(value / step) * step, 6)
        if float(value).is_integer():
            value = int(value)
        if _float(state) == float(value):
            return True  # already there (a limit in A moves in big steps)
        await self.hass.services.async_call(
            "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
        )
        return True

    def _discharge_entities(self) -> list[Battery]:
        return [b for b in self.batteries() if b.discharge]

    def _discharge_now_w(self) -> float | None:
        total, seen = 0.0, False
        for b in self._discharge_entities():
            state = self.hass.states.get(b.discharge or "")
            if (value := _float(state)) is not None and state is not None:
                if (factor := self._limit_factor(state)) is None:
                    continue
                total += value * factor
                seen = True
        return total if seen else None

    async def _house_restore(self) -> None:
        bats = self._discharge_entities()
        if self.discharge_normal_w is None or not bats:
            self.house_only_active = False
            return
        normal = self.discharge_normal or {}
        done = True
        for b in bats:
            value = normal.get(b.discharge or "")
            if value is None and len(bats) == 1:
                value = self.discharge_normal_w
            if value is None:
                continue
            done = await self._write_w(b.discharge or "", value) and done
        if done:
            self.discharge_normal_w = None
            self.discharge_normal = {}
            self.house_only_active = False
            await self._save()

    async def async_house_tick(self) -> None:
        """While the car charges, let the battery discharge only what the house uses."""
        if self.checking:
            return
        bats = self._discharge_entities()
        threshold = float(self.cfg.get(CONF_CAR_THRESHOLD_W, DEFAULT_CAR_THRESHOLD_W))
        house = self.house_w()
        if not self.house_only or not bats or self.car_w() <= threshold or house is None:
            await self._house_restore()
            self._notify()
            return
        current = self._discharge_now_w()
        if current is None:
            return
        st = self.hass.states.get
        if self.discharge_normal_w is None:
            self.discharge_normal_w = current
            self.discharge_normal = {}
            for b in bats:
                state = st(b.discharge or "")
                factor = self._limit_factor(state) if state is not None else None
                if (value := _float(state)) is not None and factor is not None:
                    self.discharge_normal[b.discharge or ""] = value * factor
            await self._save()
        target = min(
            self.discharge_normal_w,
            -(-(house + HOUSE_MARGIN_W) // HOUSE_STEP_W) * HOUSE_STEP_W,
        )
        if abs(target - current) >= HOUSE_STEP_W or (target == 0) != (current == 0):
            if len(bats) == 1:
                await self._write_w(bats[0].discharge or "", target)
            else:
                normal = self.discharge_normal or {}
                bottom = self.params.min_soc
                caps, have = [], []
                for b in bats:
                    caps.append(normal.get(b.discharge or "", 0.0))
                    soc = _float(st(b.soc or ""))
                    left = 0.5 if soc is None else max(soc - bottom, 0.0) / 100
                    have.append(left * b.capacity_kwh)
                for b, watts in zip(bats, split_power(target, caps, have), strict=True):
                    step = round(watts / HOUSE_STEP_W) * HOUSE_STEP_W
                    await self._write_w(b.discharge or "", step)
        self.house_only_active = True
        self._notify()

    async def async_set_auto_threshold(self, auto: bool) -> None:
        """Calculate the daily threshold automatically, or use the manual value."""
        self.auto_threshold = auto
        await self._save()
        await self.async_tick()

    # ------------------------------------------------------------------ logic
    async def _tick_timer(self, now: datetime) -> None:
        await self.async_tick()

    async def _sunset(self) -> None:
        if self.enabled and self.only_today:
            # approved from the phone "only for today"
            await self.async_set_enabled(False)
            return
        await self.async_tick(restore=True)

    def forecast_source(self) -> str:
        """Which forecast the optimisation uses: the built-in one or another integration."""
        return str(self.cfg.get(CONF_FC_SOURCE) or "internal")

    def _forecast(self) -> tuple[float | None, float | None]:
        source = self.forecast_source()
        if source != "internal":
            from . import forecast_sources  # noqa: PLC0415

            today, remaining, _p10 = forecast_sources.read(self.hass, source)
            return today, remaining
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

    def _limit_factor(self, state: State) -> float | None:
        """W per unit of a limit entity: 1 for W, the battery voltage for A."""
        unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
        if unit != "a":
            return POWER_UNITS.get(unit, 1.0)
        for b in self.batteries():
            if state.entity_id in (b.limit, b.discharge):
                volts = _float(self.hass.states.get(b.voltage or ""))
                vs = self.hass.states.get(b.voltage or "")
                if volts is not None and vs is not None:
                    vu = str(vs.attributes.get("unit_of_measurement") or "V").lower()
                    volts *= {"kv": 1000.0, "mv": 0.001}.get(vu, 1.0)
                return volts if volts and 10 <= volts <= 1500 else None
        return None

    def inputs(self, restore: bool = False) -> BatteryInputs:
        """Collect the current values."""
        st = self.hass.states.get
        c = self.cfg
        current = self.limit_now_w()
        today, remaining = self._forecast()
        now = dt_util.utcnow()
        sunset = get_astral_event_next(self.hass, "sunset", now)
        return BatteryInputs(
            enabled=self.enabled,
            sun_up=is_up(self.hass, now),
            restore_event=restore,
            current_limit_w=current,
            soc=self.soc_now(),
            battery_power_w=self.battery_power_now(),
            export_w=power_w(st(c.get(CONF_EXPORT_ENTITY) or ""), bool(c.get(CONF_EXPORT_INVERT))),
            car_w=self._car_and_extra_w(),
            forecast_today_kwh=today,
            forecast_remaining_p10_kwh=remaining,
            hours_to_sunset=(sunset - now).total_seconds() / 3600,
        )

    def live_charge(self) -> dict[str, Any]:
        """Charging power now and the time until 100 % at that power."""
        soc = self.soc_now()
        power = self.battery_power_now()
        charge = max(power, 0.0) if power is not None else None
        par = self.params
        hours = time_to_full_h(soc, charge, par.capacity_kwh, par.max_soc)
        return {
            "soc": soc,
            "charge_w": charge,
            "time_to_full_min": None if hours is None else round(hours * 60),
            "full_at": None
            if hours is None
            else (dt_util.utcnow() + timedelta(hours=hours)).replace(microsecond=0).isoformat(),
        }

    def _car_and_extra_w(self) -> float | None:
        """EV charger plus the extra big loads, counted as consumption until sunset."""
        st = self.hass.states.get
        c = self.cfg
        total = 0.0
        car = self.car_entity()
        if car:
            value = power_w(st(car))
            if value is None:
                return None
            total += max(value, 0.0)
        for entity_id in c.get(CONF_EXTRA_LOADS) or []:
            if entity_id and entity_id != car and (value := power_w(st(entity_id))) is not None:
                total += max(value, 0.0)
        return total

    def notify(self) -> None:
        """Update the entities."""
        self._notify()

    async def async_tick(self, restore: bool = False) -> None:
        """Run the decision and change the limit if needed."""
        if self.checking:
            return
        if self.enabled and self.only_today and self.only_today < dt_util.now().date().isoformat():
            await self.async_set_enabled(False)
            return
        try:
            self.calc_threshold_kwh = self._day_threshold(dt_util.now().date())
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Daily threshold calculation failed")
        try:
            decision = decide(self.inputs(restore), self.params)
        except Exception as err:  # noqa: BLE001 - a bad sensor must not kill the loop
            self.last_error = str(err)
            _LOGGER.exception("Battery optimisation failed")
            self._notify()
            return
        need = self.voltage.charge_needed_w() if self.enabled else None
        if need is not None and decision.target_w < need:
            # the feed-in is lowered for the grid voltage: the battery takes what the
            # grid cannot, only as much as needed (not the maximum)
            target = min(self.max_charge_w, round(need / 100) * 100)
            now = self.limit_now_w()
            decision = replace(
                decision,
                target_w=target,
                apply=now is None or abs(now - target) >= self.params.min_step_w,
            )
        self.decision = decision
        if decision.apply:
            await self._set_limit(decision.target_w)
        try:
            self.recommendation = self.compute_recommendation()
        except Exception:  # noqa: BLE001 - never break the control loop for it
            _LOGGER.exception("Battery recommendation failed")
        await self._recommend_notification()
        night_before = (self.night.running, self.night.last)
        try:
            await self.night.tick()
        except Exception:  # noqa: BLE001 - never break the control loop for it
            _LOGGER.exception("Night discharge failed")
        if (self.night.running, self.night.last) != night_before:
            await self._save()
        self._notify()

    # -------------------------------------------------------- recommendation
    def _out_limit_kw(self) -> float | None:
        values = [
            float(v)
            for v in (self._inverter_kw(), self.cfg.get(CONF_MAX_AC_KW))
            if v not in (None, "", 0)
        ]
        return min(values) if values else None

    def _inverter_kw(self) -> float | None:
        """Typed in, else read from the inverters (by the forecast coordinator)."""
        if self.cfg.get(CONF_INVERTER_KW) not in (None, "", 0):
            return float(self.cfg[CONF_INVERTER_KW])
        get = getattr(self.coordinator, "inverter_kw", None)
        return get() if callable(get) else None

    def _day_periods(self, date: Any) -> list[SimPeriod] | None:
        """The whole day's forecast (from midnight), None if not covered."""
        data = getattr(self.coordinator, "data", None)
        if data is None or data.first is None or data.last is None:
            return None
        day_start = dt_util.as_utc(dt_util.start_of_local_day(date))
        day_end = dt_util.as_utc(dt_util.start_of_local_day(date + timedelta(days=1)))
        if data.first > day_start or data.last < day_end:
            return None
        factor = data.factor or 1.0
        return [
            SimPeriod(
                start_h=(max(per.start, day_start) - day_start).total_seconds() / 3600,
                hours=hours,
                pv_kw=per.raw * factor,
                p10_kw=per.p10,
            )
            for per, hours in data._iter(day_start, day_end)  # noqa: SLF001
        ]

    def _day_threshold(self, date: Any) -> float | None:
        """Recommended daily threshold for a day, from its forecast shape and the system."""
        periods = self._day_periods(date)
        if not periods:
            return None
        export = self.cfg.get(CONF_EXPORT_LIMIT_KW)
        return auto_threshold_kwh(
            periods,
            self.params,
            self._out_limit_kw(),
            float(export) if export not in (None, "") else None,
        )

    def compute_recommendation(self) -> dict[str, Any]:
        """Simulate today (from now) and the next days with and without the optimisation."""
        data = getattr(self.coordinator, "data", None)
        if data is None or not data.periods:
            return {"state": REC_UNKNOWN, "days": []}
        par = self.params
        export = self.cfg.get(CONF_EXPORT_LIMIT_KW)
        export_kw = float(export) if export not in (None, "") else None
        out_kw = self._out_limit_kw()
        factor = data.factor or 1.0
        now = dt_util.utcnow()
        today = dt_util.now().date()
        soc = self.soc_now()
        start_soc = DEFAULT_START_SOC if soc is None else soc
        results: list[SimResult | None] = []
        today_full: str | None = None
        days: list[dict[str, Any]] = []
        for offset in range(REC_DAYS):
            date = today + timedelta(days=offset)
            day_start = dt_util.as_utc(dt_util.start_of_local_day(date))
            day_end = dt_util.as_utc(dt_util.start_of_local_day(date + timedelta(days=1)))
            if data.first is None or data.last is None or data.last < day_end:
                break
            sunrise = get_astral_event_date(self.hass, "sunrise", date)
            sunset = get_astral_event_date(self.hass, "sunset", date)
            begin = max(now, day_start)
            if sunset is None or begin >= sunset:
                continue
            periods = [
                SimPeriod(
                    start_h=(max(per.start, begin) - begin).total_seconds() / 3600,
                    hours=hours,
                    pv_kw=per.raw * factor,
                    p10_kw=per.p10,
                )
                for per, hours in data._iter(begin, day_end)  # noqa: SLF001
            ]
            par_day = replace(par, house_kw=self.house_kw_between(begin, sunset))
            if self.auto_threshold:
                thr = self.calc_threshold_kwh if offset == 0 else self._day_threshold(date)
                if thr is not None:
                    par_day = replace(par, forecast_threshold_kwh=thr)
            res = simulate_day(
                periods,
                par_day,
                out_kw,
                export_kw,
                start_soc,
                (sunset - begin).total_seconds() / 3600,
                data.energy(day_start, day_end) if data.first <= day_start else 0.0,
            )
            results.append(res)
            if offset == 0:
                full_h = res.full_h_optimised if self.enabled else res.full_h_normal
                today_full = (
                    None if full_h is None else (begin + timedelta(hours=full_h)).isoformat()
                )
            days.append(
                {
                    "date": date.isoformat(),
                    "pv_kwh": round(res.pv_kwh, 2),
                    "gain_kwh": round(res.gain_kwh, 2),
                    "lost_without_kwh": round(res.lost_normal_kwh, 2),
                    "lost_with_kwh": round(res.lost_optimised_kwh, 2),
                    "soc_end_without": round(res.soc_end_normal),
                    "soc_end_with": round(res.soc_end_optimised),
                    "delayed_hours": round(res.delayed_hours, 2),
                    "threshold_kwh": par_day.forecast_threshold_kwh,
                }
            )
            daylight = (sunset - sunrise).total_seconds() / 3600 if sunrise is not None else 12.0
            night_end = sunset + timedelta(hours=24 - daylight)
            par_night = replace(par, house_kw=self.house_kw_between(sunset, night_end))
            start_soc = next_morning_soc(res.soc_end_normal, par_night, 24 - daylight)
        gain = sum(d["gain_kwh"] for d in days)
        price = self.price()
        return {
            "state": recommend(results),
            "days": days,
            "expected_gain_kwh": round(gain, 2),
            "expected_gain_money": round(gain * price, 2),
            "days_worth_it": sum(1 for d in days if d["gain_kwh"] >= 0.5),
            "best_day": max(days, key=lambda d: d["gain_kwh"])["date"] if days else None,
            "full_at_forecast": today_full,
            "inverter_kw": out_kw,
            "export_limit_kw": export_kw,
            "capacity_kwh": par.capacity_kwh,
            "max_charge_w": par.max_charge_w,
        }

    def _panel_url(self) -> str:
        panels = self.hass.data.get(DOMAIN, {}).get("panels", {})
        return panels.get(self.entry_id, "optimizare-baterie")

    # ------------------------------------------------------ approval by phone
    def approve_services(self) -> list[str]:
        """notify.mobile_app_* services that get the approval request."""
        raw = self.cfg.get(CONF_APPROVE_NOTIFY) or []
        if isinstance(raw, str):
            raw = [raw]
        out = []
        for s in raw:
            name = str(s).removeprefix("notify.")
            if name and self.hass.services.has_service("notify", name):
                out.append(name)
        return out

    def _action(self, what: str) -> str:
        return f"DYNBAT_{what}_{self.entry_id}"

    async def async_ask_approval(self, test: bool = False) -> int:
        """Send the approval request to the phones. Returns how many got it."""
        services = self.approve_services()
        if not services:
            return 0
        rec = self.recommendation
        gain = rec.get("expected_gain_kwh") or 0
        money = rec.get("expected_gain_money") or 0
        if (self.hass.config.language or "en").startswith("ro"):
            title = "Pornesc optimizarea bateriei?"
            msg = (
                "Prognoza arată producție care s-ar pierde la limita de injecție: "
                f"cu încărcarea amânată se câștigă ~{gain:.1f} kWh ({money:.2f}). "
                "Bateria se umple tot până la apus."
            )
            if test:
                msg = "Probă din Dynamic Battery. " + msg
            labels = ("Pornește", "Doar azi", "Nu")
        else:
            title = "Turn on the battery optimisation?"
            msg = (
                "The forecast shows production that would be cut at the export limit: "
                f"delaying the charge saves ~{gain:.1f} kWh ({money:.2f}). "
                "The battery still fills before sunset."
            )
            if test:
                msg = "Test from Dynamic Battery. " + msg
            labels = ("Turn on", "Only today", "No")
        url = f"/{self._panel_url()}"
        data = {
            "tag": f"dynbat_{self.entry_id}",
            "url": url,
            "clickAction": url,
            "actions": [
                {"action": self._action("ON"), "title": labels[0]},
                {"action": self._action("TODAY"), "title": labels[1]},
                {"action": self._action("NO"), "title": labels[2]},
            ],
        }
        sent = 0
        for name in services:
            try:
                await self.hass.services.async_call(
                    "notify", name, {"title": title, "message": msg, "data": data}, blocking=True
                )
                sent += 1
            except Exception:  # noqa: BLE001 - one phone must not stop the others
                _LOGGER.exception("Approval notification to %s failed", name)
        return sent

    async def _phone_answer(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        suffix = f"_{self.entry_id}"
        if not action.startswith("DYNBAT_") or not action.endswith(suffix):
            return
        what = action.removeprefix("DYNBAT_").removesuffix(suffix)
        ro = (self.hass.config.language or "en").startswith("ro")
        if what in ("ON", "TODAY"):
            await self.async_set_enabled(True)
            if what == "TODAY":
                self.only_today = dt_util.now().date().isoformat()
                await self._save()
            if ro:
                text = "Optimizarea bateriei e pornită" + (
                    " pentru azi (se oprește la apus)." if what == "TODAY" else "."
                )
            else:
                text = "Battery optimisation is on" + (
                    " for today (off at sunset)." if what == "TODAY" else "."
                )
        elif what == "NO":
            text = "Optimizarea rămâne oprită." if ro else "The optimisation stays off."
        else:
            return
        for name in self.approve_services():
            try:
                await self.hass.services.async_call(
                    "notify",
                    name,
                    {
                        "title": "Dynamic Battery",
                        "message": text,
                        "data": {"tag": f"dynbat_{self.entry_id}"},
                    },
                    blocking=False,
                )
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Confirmation to %s failed", name)
        self._notify()

    async def _recommend_notification(self) -> None:
        nid = f"{DOMAIN}_{self.entry_id}_recommendation"
        rec = self.recommendation
        if not self.enabled and rec.get("state") == REC_RECOMMENDED and self.approve_services():
            day = dt_util.now().date().isoformat()
            if self._asked_day != day and is_up(self.hass):
                self._asked_day = day
                await self._save()
                await self.async_ask_approval()
        if self.enabled or rec.get("state") != REC_RECOMMENDED:
            if self.enabled:
                persistent_notification.async_dismiss(self.hass, nid)
            return
        if not self.cfg.get(CONF_NOTIFY_RECOMMEND, True):
            return
        day = dt_util.now().date().isoformat()
        if self._notified_day == day:
            return
        self._notified_day = day
        await self._save()
        gain, money = rec.get("expected_gain_kwh", 0), rec.get("expected_gain_money", 0)
        worth = rec.get("days_worth_it", 0)
        if (self.hass.config.language or "en").startswith("ro"):
            title = "Optimizarea bateriei e recomandată"
            msg = (
                f"În următoarele zile prognoza arată producție care s-ar pierde la limita "
                f"invertorului / de injecție. Cu încărcarea amânată se salvează aproximativ "
                f"**{gain:.1f} kWh** ({money:.2f}) în {worth} zile, iar bateria se umple tot până la apus.\n\n"
                f"Pornește comutatorul „Optimizare baterie” din pagina [Optimizare baterie](/{self._panel_url()})."
            )
        else:
            title = "Battery optimisation recommended"
            msg = (
                f"The forecast for the next days shows production that would be cut at the "
                f"inverter / export limit. Delaying the charge saves about **{gain:.1f} kWh** "
                f"({money:.2f}) over {worth} days, and the battery still fills before sunset.\n\n"
                f'Turn on the switch "Battery optimisation" on the [Battery optimisation](/{self._panel_url()}) page.'
            )
        persistent_notification.async_create(self.hass, msg, title=title, notification_id=nid)

    def _charge_shares(self, target_w: float) -> list[tuple[Battery, float]]:
        """The charge limit of each battery for a total, by what each still needs."""
        bats = self.batteries()
        st = self.hass.states.get
        ok = [
            b
            for b in bats
            if (state := st(b.limit)) is not None
            and state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE)
        ]
        if len(bats) == 1:
            return [(b, target_w) for b in ok]
        top = self.params.max_soc
        caps, need = [], []
        for b in ok:
            caps.append(self._bat_max_w(b, b is bats[0]))
            soc = _float(st(b.soc or ""))
            missing = 0.5 if soc is None else max(top - soc, 0.0) / 100
            need.append(missing * b.capacity_kwh)
        return list(zip(ok, split_power(target_w, caps, need), strict=True))

    async def _set_limit(self, target_w: float) -> None:
        bats = self.batteries()
        shares = self._charge_shares(target_w)
        missing = [b.limit for b in bats if b.limit not in {x.limit for x, _ in shares}]
        errors = [f"{e} is unavailable" for e in missing]
        for bat, watts in shares:
            try:
                if not await self._write_w(bat.limit, watts):
                    errors.append(self.last_error or f"{bat.limit} is unavailable")
            except Exception as err:  # noqa: BLE001
                errors.append(f"Could not set {bat.limit}: {err}")
                _LOGGER.warning(errors[-1])
        if not shares:
            self.last_error = "; ".join(errors)
            return
        self.last_error = "; ".join(errors) or None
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
        inverter = self._inverter_kw()
        export_limit = c.get(CONF_EXPORT_LIMIT_KW)
        return gain_power_w(
            self.enabled,
            self.pv_w(),
            power_w(st(c.get(CONF_LOAD_ENTITY) or "")),
            self.battery_power_now(),
            float(inverter) * 1000 if inverter else None,
            float(export_limit) * 1000 if export_limit is not None and export_limit != "" else None,
        )

    async def _gain_timer(self, now: datetime) -> None:
        self.update_gain(now)
        await self._check_export_sign()
        try:
            await self.async_house_tick()
        except Exception:  # noqa: BLE001 - never stop the timer
            _LOGGER.exception("Battery for the house only")

    def export_impossible(self) -> bool | None:
        """True when the export sensor shows export that cannot exist.

        With no PV production (or the sun below the horizon) and the battery not
        discharging nothing can be sent to the grid; a positive reading means
        the sensor's sign is the other way round. None = cannot tell now.
        """
        st = self.hass.states.get
        c = self.cfg
        export = power_w(st(c.get(CONF_EXPORT_ENTITY) or ""), bool(c.get(CONF_EXPORT_INVERT)))
        battery = self.battery_power_now()
        if export is None or battery is None:
            return None
        pv = self.pv_w()
        sun = st("sun.sun")
        no_pv = (pv is not None and pv < SIGN_PV_W) or (
            pv is None and sun is not None and (sun.attributes.get("elevation") or 0) < -3
        )
        if not no_pv or battery < -SIGN_BAT_W:
            return None
        if export > SIGN_EXPORT_W:
            return True
        if export < -SIGN_EXPORT_W:
            return False
        return None

    async def _check_export_sign(self) -> None:
        if self.checking:
            return
        verdict = self.export_impossible()
        if verdict is None:
            return
        if not verdict:
            self._sign_bad = 0
            return
        self._sign_bad += 1
        if self._sign_bad < SIGN_SAMPLES:
            return
        self._sign_bad = 0
        entry = self.coordinator.config_entry
        invert = not bool(self.cfg.get(CONF_EXPORT_INVERT))
        _LOGGER.warning(
            "%s shows export with no production and no battery discharge: inverting its sign",
            self.cfg.get(CONF_EXPORT_ENTITY),
        )
        ro = (self.hass.config.language or "en").startswith("ro")
        persistent_notification.async_create(
            self.hass,
            (
                f"`{self.cfg.get(CONF_EXPORT_ENTITY)}` arăta injecție în rețea fără producție și fără "
                "descărcarea bateriei, ceea ce nu se poate. Semnul senzorului e invers, așa că am pus "
                "bifa „Inversează semnul” la injecție. O poți schimba din ⚙ Setări."
                if ro
                else f"`{self.cfg.get(CONF_EXPORT_ENTITY)}` showed export with no production and no "
                "battery discharge, which is impossible. Its sign is the other way round, so "
                '"Invert grid sign" was ticked. You can change it in ⚙ Settings.'
            ),
            title="Dynamic Battery",
            notification_id=f"{DOMAIN}_{self.entry_id}_export_sign",
        )
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_EXPORT_INVERT: invert}
        )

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
                "notified_day": self._notified_day,
                "auto_threshold": self.auto_threshold,
                "house_only": self.house_only,
                "discharge_normal_w": self.discharge_normal_w,
                "discharge_normal": self.discharge_normal,
            },
            60,
        )
        self._notify()

    # ------------------------------------------------------------------ card
    def threshold_info(self) -> dict[str, Any]:
        """The daily threshold: mode, value in use, recommended and manual value."""
        return {
            "mode": "auto" if self.auto_threshold else "manual",
            "value_kwh": self.effective_threshold_kwh,
            "recommended_kwh": self.calc_threshold_kwh,
            "manual_kwh": self.forecast_threshold_kwh,
        }

    def _house_model_public(self) -> dict[str, Any] | None:
        m = self.house_model
        if not m:
            return None
        out = {
            k: m.get(k)
            for k in ("usable", "days", "mae_model", "mae_fixed", "fixed_kw", "reason", "at")
        }
        if m.get("usable"):
            from .consumption import predict  # noqa: PLC0415

            now = dt_util.now().replace(minute=0, second=0, microsecond=0)
            out["next"] = [round(predict(m, now + timedelta(hours=h)) or 0, 2) for h in range(24)]
            out["kw_now"] = self.house_kw_now()
        return out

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
            "car_entity": self.car_entity(),
            "extra_load_entities": list(c.get(CONF_EXTRA_LOADS) or []),
            "pv_entity": c.get(CONF_PV_POWER_ENTITY),
            "inverters": self.inverters(),
            "price_entity": c.get(CONF_PRICE_ENTITY),
            "price": self.price(),
            "max_charge_w": self.max_charge_w,
            "capacity_kwh": self.capacity_kwh,
            "batteries": [
                {
                    "limit": b.limit,
                    "soc": b.soc,
                    "power": b.power,
                    "invert": b.invert,
                    "capacity_kwh": b.capacity_kwh,
                    "voltage": b.voltage,
                    "limit_w_per_unit": self._limit_factor(st)
                    if (st := self.hass.states.get(b.limit)) is not None
                    else None,
                }
                for b in self.batteries()
            ],
            "only_today": bool(self.enabled and self.only_today),
            "approve_phones": len(self.approve_services()),
            "enabled": self.enabled,
            "decision": None
            if d is None
            else {"state": d.state, "reason": d.reason, "target_w": d.target_w, **d.details},
            "last_set": None
            if self.last_set is None
            else {"at": self.last_set[0].isoformat(), "value_w": self.last_set[1]},
            "last_error": self.last_error,
            "recommendation": self.recommendation,
            "threshold": self.threshold_info(),
            "live": self.live_charge(),
            "checking": self.checking,
            "house_only": self.house_only,
            "house_only_active": self.house_only_active,
            "house_w": self.house_w(),
            "house_entity": (
                c.get(CONF_HOUSE_ENTITY)
                if c.get(CONF_HOUSE_SEPARATE) and c.get(CONF_HOUSE_ENTITY)
                else c.get(CONF_LOAD_ENTITY)
            ),
            "house_model": self._house_model_public(),
            "night": self.night.public(),
            "voltage": self.voltage.public(),
            "house_minus_car": not (c.get(CONF_HOUSE_SEPARATE) and c.get(CONF_HOUSE_ENTITY)),
            "load_entity": c.get(CONF_LOAD_ENTITY),
            "discharge_limit_w": self._discharge_now_w(),
            "can_house_only": bool(c.get(CONF_DISCHARGE_LIMIT_ENTITY) and self.car_entity()),
            "can_check": bool(
                c.get(CONF_DISCHARGE_LIMIT_ENTITY)
                and c.get(CONF_PV_LIMIT_ENTITY)
                and c.get(CONF_EXPORT_ENTITY)
                and c.get(CONF_BAT_POWER_ENTITY)
            ),
            "soc_settings": self.soc_settings(),
        }
