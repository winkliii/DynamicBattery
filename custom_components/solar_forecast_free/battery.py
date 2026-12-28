"""Battery charge optimisation: the decision, without Home Assistant.

The rules (kept identical to the original automation this is based on):

* Restore the charge limit to the maximum when the optimisation is switched
  off, at sunset and while the sun is below the horizon.
* Otherwise every few minutes:
  - target = current charging power + grid export - export threshold,
    clamped to [0, maximum] and rounded to 100 W;
  - the target is used only if every value is valid, today's forecast is at
    least the daily threshold, sunset is more than N hours away, and the
    remaining P10 forecast minus the house (+ car) consumption until sunset
    still covers what the battery is missing times a safety factor;
  - otherwise the limit is the maximum.
* The limit is changed only when the difference is at least the minimum step,
  or when the target is 0 or the maximum (and differs from the current value).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

STATE_OFF = "off"
STATE_NIGHT = "night"
STATE_DELAYING = "delaying"
STATE_CHARGING = "charging_max"

REASON_SWITCHED_OFF = "switched_off"
REASON_NIGHT = "night"
REASON_MISSING_DATA = "missing_data"
REASON_LOW_FORECAST = "forecast_below_threshold"
REASON_SUNSET = "sunset_soon"
REASON_NOT_ENOUGH = "forecast_insufficient"
REASON_OK = "ok"


@dataclass(frozen=True, slots=True)
class BatteryParams:
    """User settings (defaults = the original automation)."""

    max_charge_w: float = 7500
    capacity_kwh: float = 20
    house_kw: float = 0.8
    safety_factor: float = 1.5
    reserve_hours: float = 2.5
    min_step_w: float = 300
    car_threshold_w: float = 300
    export_threshold_w: float = 5000
    forecast_threshold_kwh: float = 40


@dataclass(frozen=True, slots=True)
class BatteryInputs:
    """Current values; None = unknown / unavailable."""

    enabled: bool
    sun_up: bool
    restore_event: bool  # switched off or sunset just happened
    current_limit_w: float | None
    soc: float | None
    battery_power_w: float | None  # positive = charging
    export_w: float | None  # positive = sent to the grid
    car_w: float | None
    forecast_today_kwh: float | None
    forecast_remaining_p10_kwh: float | None
    hours_to_sunset: float


@dataclass(slots=True)
class BatteryDecision:
    """What to do and why."""

    state: str
    reason: str
    target_w: float
    apply: bool
    details: dict[str, float | bool | None] = field(default_factory=dict)


def round_100(value: float) -> int:
    """Round to 100 W, halves away from zero (like Jinja's round)."""
    return int(math.floor(value / 100 + 0.5) * 100)


def decide(inp: BatteryInputs, par: BatteryParams) -> BatteryDecision:
    """Decide the charge limit."""
    limit_max = par.max_charge_w
    current = inp.current_limit_w

    if inp.restore_event or not inp.enabled or not inp.sun_up:
        return BatteryDecision(
            state=STATE_OFF if not inp.enabled else STATE_NIGHT,
            reason=REASON_SWITCHED_OFF if not inp.enabled else REASON_NIGHT,
            target_w=limit_max,
            apply=current is None or current != limit_max,
        )

    soc = inp.soc if inp.soc is not None else -1.0
    export = max(inp.export_w or 0.0, 0.0)
    charging = max(inp.battery_power_w or 0.0, 0.0)
    cur = current if current is not None else -1.0
    fc_day = inp.forecast_today_kwh if inp.forecast_today_kwh is not None else -1.0
    fc_rest = inp.forecast_remaining_p10_kwh if inp.forecast_remaining_p10_kwh is not None else -1.0
    car_w = inp.car_w or 0.0
    car_kw = round(car_w / 1000, 2) if car_w > par.car_threshold_w else 0.0
    consumption_kw = par.house_kw + car_kw
    hours = round(inp.hours_to_sunset, 2)
    needed = round((100 - soc) / 100 * par.capacity_kwh, 2)
    available = round(fc_rest - consumption_kw * hours, 2)

    valid = (
        soc >= 0
        and cur >= 0
        and fc_rest >= 0
        and fc_day >= 0
        and inp.export_w is not None
        and inp.battery_power_w is not None
    )
    good_day = fc_day >= par.forecast_threshold_kwh
    safe = (
        valid and good_day and hours > par.reserve_hours and available >= needed * par.safety_factor
    )

    if safe:
        raw = charging + export - par.export_threshold_w
        target = float(round_100(min(max(raw, 0.0), limit_max)))
        state, reason = STATE_DELAYING, REASON_OK
    else:
        target = limit_max
        state = STATE_CHARGING
        if not valid:
            reason = REASON_MISSING_DATA
        elif not good_day:
            reason = REASON_LOW_FORECAST
        elif hours <= par.reserve_hours:
            reason = REASON_SUNSET
        else:
            reason = REASON_NOT_ENOUGH

    apply = abs(target - cur) >= par.min_step_w or (target in (0, limit_max) and target != cur)
    return BatteryDecision(
        state=state,
        reason=reason,
        target_w=target,
        apply=apply,
        details={
            "soc": inp.soc,
            "needed_kwh": needed,
            "available_kwh": available,
            "hours_to_sunset": hours,
            "consumption_kw": round(consumption_kw, 2),
            "car_kw": car_kw,
            "forecast_today_kwh": inp.forecast_today_kwh,
            "forecast_remaining_p10_kwh": inp.forecast_remaining_p10_kwh,
            "data_valid": valid,
            "good_day": good_day,
        },
    )


def gain_power_w(
    enabled: bool,
    pv_w: float | None,
    load_w: float | None,
    battery_power_w: float | None,
    inverter_limit_w: float | None,
    export_limit_w: float | None,
) -> float:
    """Production saved by delaying the charge (W).

    Without the optimisation the battery would have been full earlier and the
    part of the PV power above what the inverter / grid can take would be lost.
    The saving is the charging power, at most that excess.
    """
    if not enabled or pv_w is None:
        return 0.0
    charging = max(battery_power_w or 0.0, 0.0)
    limits = [v for v in (inverter_limit_w,) if v]
    if export_limit_w is not None:
        limits.append(export_limit_w + max(load_w or 0.0, 0.0))
    if not limits:
        return 0.0
    excess = max(pv_w - min(limits), 0.0)
    return round(min(charging, excess))
