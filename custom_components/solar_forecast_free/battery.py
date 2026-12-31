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
    max_soc: float = 100  # end-of-charge SOC of the inverter
    min_soc: float = 10  # the battery is not used below this (backup / end of discharge)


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
            # While switched off the inverter is left alone (another automation
            # or the user may control it); the limit is restored only once, when
            # the switch is turned off, and at night / sunset while it is on.
            apply=(inp.restore_event or inp.enabled)
            and current is not None
            and current != limit_max,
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
    needed = round(max(par.max_soc - soc, 0) / 100 * par.capacity_kwh, 2)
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
            "export_w": round(export),
            "battery_charge_w": round(charging),
            "export_threshold_w": par.export_threshold_w,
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


# ----------------------------------------------------------------- recommendation
REC_RECOMMENDED = "recommended"
REC_NOT_NEEDED = "not_needed"
REC_NOT_FULL = "battery_not_full"
REC_UNKNOWN = "unknown"

MIN_GAIN_KWH = 0.5  # below this a day is not worth delaying the charge
SOC_TOLERANCE = 2.0  # % the optimised day may end below the normal one


@dataclass(frozen=True, slots=True)
class SimPeriod:
    """One forecast period for the simulation."""

    start_h: float  # hours from the start of the simulation
    hours: float  # length of the period
    pv_kw: float  # DC production (P50, calibrated, before inverter clipping)
    p10_kw: float  # pessimistic production (for the safety check)


@dataclass(frozen=True, slots=True)
class SimResult:
    """One simulated day, with and without delaying the charge."""

    pv_kwh: float
    lost_normal_kwh: float
    lost_optimised_kwh: float
    soc_end_normal: float
    soc_end_optimised: float
    delayed_hours: float
    full_h_normal: float | None = None  # hours from the start until 100 %, None = not today
    full_h_optimised: float | None = None

    @property
    def gain_kwh(self) -> float:
        """Production saved by the optimisation."""
        return max(self.lost_normal_kwh - self.lost_optimised_kwh, 0.0)


def simulate_day(
    periods: list[SimPeriod],
    par: BatteryParams,
    inverter_kw: float | None,
    export_limit_kw: float | None,
    start_soc: float,
    sunset_h: float,
    forecast_day_kwh: float,
) -> SimResult:
    """Simulate the battery on one day from the forecast.

    Normal: the battery takes the PV surplus as soon as there is one, until it
    is full; what the inverter / grid cannot take after that is lost.
    Optimised: while the same conditions as `decide` hold, the battery takes
    only the surplus above the export threshold (and always what could not be
    exported); otherwise it charges like normal.
    """
    cap = max(par.capacity_kwh, 0.1)
    full = cap * min(max(par.max_soc, 1.0), 100.0) / 100
    max_kw = par.max_charge_w / 1000
    house = par.house_kw
    out_caps = [v for v in (inverter_kw,) if v]
    if export_limit_kw is not None:
        out_caps.append(export_limit_kw + house)
    out_cap = min(out_caps) if out_caps else math.inf
    threshold = par.export_threshold_w / 1000
    good_day = forecast_day_kwh >= par.forecast_threshold_kwh

    def run(optimised: bool) -> tuple[float, float, float, float | None]:
        stored = cap * min(max(start_soc, 0.0), 100.0) / 100
        lost = 0.0
        delayed = 0.0
        full_h: float | None = 0.0 if stored >= full - 1e-6 else None
        for i, per in enumerate(periods):
            room = max(full - stored, 0.0) / per.hours
            surplus = max(per.pv_kw - house, 0.0)
            charge = min(max_kw, surplus, room)
            if optimised and good_day:
                left = sunset_h - per.start_h
                p10_left = sum(q.p10_kw * q.hours for q in periods[i:] if q.start_h < sunset_h)
                needed = max(full - stored, 0.0)
                if (
                    left > par.reserve_hours
                    and p10_left - house * max(left, 0.0) >= needed * par.safety_factor
                ):
                    wanted = max(surplus - threshold, per.pv_kw - out_cap, 0.0)
                    charge = min(max_kw, wanted, room)
                    delayed += per.hours
            before = stored
            stored += charge * per.hours
            if full_h is None and stored >= full - 1e-6 and charge > 0:
                full_h = per.start_h + (full - before) / charge
            lost += max(per.pv_kw - charge - out_cap, 0.0) * per.hours
        return lost, stored / cap * 100, delayed, full_h

    lost_n, soc_n, _, full_n = run(False)
    lost_o, soc_o, delayed, full_o = run(True)
    return SimResult(
        pv_kwh=sum(p.pv_kw * p.hours for p in periods),
        lost_normal_kwh=lost_n,
        lost_optimised_kwh=lost_o,
        soc_end_normal=soc_n,
        soc_end_optimised=soc_o,
        delayed_hours=delayed,
        full_h_normal=full_n,
        full_h_optimised=full_o,
    )


def recommend(days: list[SimResult | None]) -> str:
    """Overall recommendation from today (remaining) and the next days."""
    known = [d for d in days if d is not None]
    if not known:
        return REC_UNKNOWN
    worth = [d for d in known if d.gain_kwh >= MIN_GAIN_KWH]
    if not worth:
        return REC_NOT_NEEDED
    if any(d.soc_end_optimised >= d.soc_end_normal - SOC_TOLERANCE for d in worth):
        return REC_RECOMMENDED
    return REC_NOT_FULL


def time_to_full_h(
    soc: float | None, charge_w: float | None, capacity_kwh: float, max_soc: float = 100
) -> float | None:
    """Hours until full (end-of-charge SOC) at the current charging power (None = not charging)."""
    if soc is None or charge_w is None or charge_w < 50:
        return None
    return max(max_soc - soc, 0) / 100 * capacity_kwh / (charge_w / 1000)


def next_morning_soc(soc_end: float, par: BatteryParams, night_hours: float) -> float:
    """State of charge in the morning after the night's consumption."""
    used = par.house_kw * max(night_hours, 0.0) / max(par.capacity_kwh, 0.1) * 100
    return max(soc_end - used, par.min_soc)


# ------------------------------------------------------------ automatic threshold
AUTO_START_SOC = 20.0  # battery assumed nearly empty in the morning (conservative)


def _lost_normal(
    periods: list[SimPeriod], par: BatteryParams, out_cap: float, scale: float, start_soc: float
) -> float:
    cap = max(par.capacity_kwh, 0.1)
    full = cap * min(max(par.max_soc, 1.0), 100.0) / 100
    max_kw = par.max_charge_w / 1000
    stored = cap * start_soc / 100
    lost = 0.0
    for per in periods:
        pv = per.pv_kw * scale
        room = max(full - stored, 0.0) / per.hours
        charge = min(max_kw, max(pv - par.house_kw, 0.0), room)
        stored += charge * per.hours
        lost += max(pv - charge - out_cap, 0.0) * per.hours
    return lost


def auto_threshold_kwh(
    periods: list[SimPeriod],
    par: BatteryParams,
    inverter_kw: float | None,
    export_limit_kw: float | None,
    start_soc: float | None = None,
) -> float | None:
    """Daily production from which normal charging starts to lose energy.

    The day's forecast shape is scaled up or down until, with the battery
    charging as soon as there is surplus, at least MIN_GAIN_KWH would be cut
    at the inverter / export limit. Below that there is nothing to save, so
    there is no reason to delay the charge. None = nothing can be lost.
    """
    total = sum(p.pv_kw * p.hours for p in periods)
    if total <= 0:
        return None
    caps = [v for v in (inverter_kw,) if v]
    if export_limit_kw is not None:
        caps.append(export_limit_kw + par.house_kw)
    if not caps:
        return None
    out_cap = min(caps)
    if start_soc is None:
        start_soc = max(AUTO_START_SOC, par.min_soc)
    hi = 1.0
    while _lost_normal(periods, par, out_cap, hi, start_soc) < MIN_GAIN_KWH:
        hi *= 2
        if hi > 1024:
            return None
    lo = 0.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if _lost_normal(periods, par, out_cap, mid, start_soc) >= MIN_GAIN_KWH:
            hi = mid
        else:
            lo = mid
    return round(total * hi, 1)


def split_power(total_w: float, caps_w: list[float], weights: list[float]) -> list[float]:
    """Share a power between batteries.

    Each gets a part proportional to its weight (the energy it still needs), never
    more than its own maximum; what does not fit goes to the others. If some power
    is still left (the batteries that need nothing), it is shared by the maximums.
    """
    out = [0.0] * len(caps_w)
    left = max(float(total_w), 0.0)
    for use_weights in (True, False):
        open_ = [i for i, c in enumerate(caps_w) if c > out[i] + 1e-9]
        while left > 1e-6 and open_:
            w = {i: (max(weights[i], 0.0) if use_weights else caps_w[i]) for i in open_}
            total = sum(w.values())
            if total <= 0:
                break
            full = []
            given = 0.0
            for i in open_:
                share = left * w[i] / total
                room = caps_w[i] - out[i]
                if share >= room:
                    share = room
                    full.append(i)
                out[i] += share
                given += share
            left -= given
            if not full:
                left = 0.0 if left < 1e-6 else left
                break
            open_ = [i for i in open_ if i not in full]
    return out


# ------------------------------------------------------------ night discharge
NIGHT_MIN_GAIN_KWH = 0.5  # below this it is not worth a battery cycle


def night_morning_target(
    periods: list[SimPeriod],
    par: BatteryParams,
    inverter_kw: float | None,
    export_limit_kw: float | None,
    morning_soc: float,
    reserve_soc: float,
    optimised: bool,
    sunset_h: float = 24.0,
    forecast_day_kwh: float = 0.0,
) -> dict[str, float] | None:
    """How low the battery may start tomorrow so that no production is cut.

    `morning_soc` is the SOC the battery would have at sunrise without
    discharging. Tomorrow is simulated starting lower and lower (down to
    `reserve_soc`); the highest start that already loses (almost) as little as
    possible is chosen. None when nothing would be cut or too little is saved.
    """
    floor = max(reserve_soc, par.min_soc)
    if morning_soc <= floor + 1 or not periods:
        return None

    def lost(start: float) -> float:
        r = simulate_day(
            periods, par, inverter_kw, export_limit_kw, start, sunset_h, forecast_day_kwh
        )
        return r.lost_optimised_kwh if optimised else r.lost_normal_kwh

    before = lost(morning_soc)
    if before < NIGHT_MIN_GAIN_KWH:
        return None
    best = lost(floor)
    if before - best < NIGHT_MIN_GAIN_KWH:
        return None
    lo, hi = floor, morning_soc  # lost(lo) ≈ best; find the highest start that keeps it
    for _ in range(20):
        mid = (lo + hi) / 2
        if lost(mid) <= best + 0.1:
            lo = mid
        else:
            hi = mid
    target = math.floor(lo)
    target = max(target, floor)
    return {
        "morning_target_soc": float(target),
        "lost_before_kwh": round(before, 2),
        "lost_after_kwh": round(lost(target), 2),
        "export_kwh": round((morning_soc - target) / 100 * par.capacity_kwh, 2),
    }
