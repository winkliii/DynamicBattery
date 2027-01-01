"""Discharging the battery into the grid at night, before a day that would be cut.

In summer the battery often still holds half its charge at sunrise; on a
sunny day it fills by noon and the inverter / export limit then cuts the rest
of the production. Exported at night instead, that energy is not lost and
tomorrow's panels fill the battery again. It is done only before days whose
forecast shows production that would be cut, only as much as needed, never
below the morning reserve, and the day's dynamic charging is not touched.

The discharge is started with the Huawei Solar "forcible discharge to SOC"
action (the inverter stops on its own at the target) or, for other inverters,
with two scripts chosen by the user (they get `target_soc` and `power_w`).
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Any

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.sun import get_astral_event_date, get_astral_event_next
from homeassistant.util import dt as dt_util

from .battery import night_morning_target
from .const import (
    CONF_BAT_SOC_ENTITY,
    CONF_EXPORT_LIMIT_KW,
    CONF_NIGHT_DISCHARGE,
    CONF_NIGHT_METHOD,
    CONF_NIGHT_POWER_W,
    CONF_NIGHT_RESERVE,
    CONF_NIGHT_SCRIPT_START,
    CONF_NIGHT_SCRIPT_STOP,
    CONF_NIGHT_START_H,
    DEFAULT_NIGHT_RESERVE,
    DEFAULT_NIGHT_START_H,
)

_LOGGER = logging.getLogger(__name__)
# Huawei Solar and its fork Huawei Solar Plus (same services, other domain).
HUAWEI_DOMAINS = ("huawei_solar", "huawei_solar_plus")
DEFAULT_POWER_W = 3000
STOP_BEFORE_SUNRISE = timedelta(minutes=30)

# Forced discharge recipes of other brands, read from their integrations' own
# entities. Each step: (domain, object_id pattern, value). For a select the value
# is a pattern of the option to choose; for a number it is "power" (W, or the
# negative of it for "-power"). When the night ends every entity gets back the
# value it had before.
RECIPES: dict[str, dict[str, Any]] = {
    "victron": {
        "steps": [("number", r"ess_acpowersetpoint", "-power")],
    },
    "sungrow": {
        "steps": [
            ("select", r"ems_mode", r"forced"),
            ("select", r"battery_forced_charge_discharge$", r"discharge"),
            ("number", r"battery_forced_charge_discharge_power", "power"),
        ],
    },
    "foxess": {
        "steps": [
            ("select", r"(?:^|_)work_mode$", r"force.?discharge"),
            ("number", r"force_discharge_power", "power"),
        ],
    },
    "solaredge": {
        "steps": [
            ("select", r"storage_control_mode", r"remote"),
            (
                "select",
                r"storage_(?:command|default)_mode",
                r"maximi[sz]e export|discharge to maxim",
            ),
            ("number", r"storage_discharge_limit", "power"),
        ],
    },
    "goodwe": {
        "steps": [("select", r"(?:inverter_)?operation_mode", r"eco_discharge|eco discharge")],
    },
    "solis": {
        "steps": [
            ("select", r"rc_force(?:_battery)?_charge_?discharge", r"discharge"),
            ("number", r"rc_force_battery_discharge_power", "power"),
        ],
    },
}


class NightDischarge:
    """Plans and runs the night discharge for one battery optimiser."""

    def __init__(self, opt: Any) -> None:
        """Initialize."""
        self.opt = opt
        self.plan: dict[str, Any] | None = None
        self.running: dict[str, Any] | None = None  # {target_soc, until, method, night}
        self.last: dict[str, Any] | None = None  # the last night's result
        self.error: str | None = None

    # ------------------------------------------------------------------ setup
    @property
    def cfg(self) -> dict[str, Any]:
        return self.opt.cfg

    @property
    def on(self) -> bool:
        return bool(self.cfg.get(CONF_NIGHT_DISCHARGE))

    def method(self) -> str | None:
        """huawei | <brand recipe> | script | None (no way to discharge)."""
        m = self.cfg.get(CONF_NIGHT_METHOD) or "auto"
        if m == "script":
            return "script" if self.cfg.get(CONF_NIGHT_SCRIPT_START) else None
        if m in ("auto", "huawei") and self._huawei_device():
            return "huawei"
        if m in ("auto", "brand") and (r := self._recipe()):
            return r[0]
        if m == "auto" and self.cfg.get(CONF_NIGHT_SCRIPT_START):
            return "script"
        return None

    def _recipe(self) -> tuple[str, list[tuple[str, str, str, str]]] | None:
        """The first brand whose entities are all there: (name, [(domain, entity, value, kind)])."""
        states = self.opt.hass.states
        ids = {d: [s.entity_id for s in states.async_all(d)] for d in ("select", "number")}
        for name, rec in RECIPES.items():
            found = []
            for domain, pat, value in rec["steps"]:
                rx = re.compile(pat, re.IGNORECASE)
                eid = next((e for e in ids[domain] if rx.search(e.split(".", 1)[1])), None)
                if eid is None:
                    break
                if domain == "select":
                    opts = states.get(eid).attributes.get("options") or []
                    ov = re.compile(value, re.IGNORECASE)
                    opt = next((o for o in opts if ov.search(str(o))), None)
                    if opt is None:
                        break
                    found.append((domain, eid, opt, "option"))
                else:
                    found.append((domain, eid, value, "number"))
            else:
                return name, found
        return None

    def _huawei(self) -> tuple[str, str] | None:
        """(integration domain, device id) of the Huawei battery, when its service exists."""
        ent = er.async_get(self.opt.hass).async_get(self.cfg.get(CONF_BAT_SOC_ENTITY) or "")
        if not ent or ent.platform not in HUAWEI_DOMAINS or not ent.device_id:
            return None
        if not self.opt.hass.services.has_service(ent.platform, "forcible_discharge_soc"):
            return None
        return ent.platform, ent.device_id

    def _huawei_device(self) -> str | None:
        hw = self._huawei()
        return hw[1] if hw else None

    def power_w(self) -> int:
        v = self.cfg.get(CONF_NIGHT_POWER_W)
        if v not in (None, "", 0):
            return int(float(v))
        lim = self.cfg.get(CONF_EXPORT_LIMIT_KW)
        if lim not in (None, "", 0):
            return int(float(lim) * 1000)
        return DEFAULT_POWER_W

    def reserve(self) -> float:
        v = self.cfg.get(CONF_NIGHT_RESERVE)
        return float(v) if v not in (None, "") else DEFAULT_NIGHT_RESERVE

    def start_hour(self) -> int:
        v = self.cfg.get(CONF_NIGHT_START_H)
        return int(float(v)) % 24 if v not in (None, "") else DEFAULT_NIGHT_START_H

    # ------------------------------------------------------------------- plan
    def compute(self) -> dict[str, Any] | None:
        """Tonight's plan: how far to discharge, from what time, and why."""
        hass = self.opt.hass
        now = dt_util.utcnow()
        local = dt_util.now()
        sunset_today = get_astral_event_date(hass, "sunset", local.date())
        sunrise = get_astral_event_next(hass, "sunrise", now)
        if sunrise is None:
            return None
        day = dt_util.as_local(sunrise).date()  # the day the panels will fill the battery
        if sunset_today is not None and now < sunset_today - timedelta(hours=3):
            return None  # plan only from the late afternoon on
        soc = self.opt.soc_now()
        periods = self.opt._day_periods(day)  # noqa: SLF001
        if soc is None or not periods:
            return None
        par = self.opt.params
        night_kw = self.opt.house_kw_between(now, sunrise)
        hours = (sunrise - now).total_seconds() / 3600
        night_pct = night_kw * hours / max(par.capacity_kwh, 0.1) * 100
        morning = max(soc - night_pct, par.min_soc)
        export = self.cfg.get(CONF_EXPORT_LIMIT_KW)
        sunset_day = get_astral_event_date(hass, "sunset", day)
        day_start = dt_util.as_utc(dt_util.start_of_local_day(day))
        sunset_h = (sunset_day - day_start).total_seconds() / 3600 if sunset_day else 20.0
        data = self.opt.coordinator.data
        fc_day = data.energy(day_start, day_start + timedelta(days=1)) if data else 0.0
        res = night_morning_target(
            periods,
            par,
            self.opt._out_limit_kw(),  # noqa: SLF001
            float(export) if export not in (None, "") else None,
            morning,
            self.reserve(),
            self.opt.enabled,
            sunset_h,
            fc_day,
        )
        start = dt_util.as_utc(
            dt_util.start_of_local_day(local.date()) + timedelta(hours=self.start_hour())
        )
        if start < now - timedelta(hours=12):
            start += timedelta(days=1)
        plan = {
            "day": day.isoformat(),
            "soc_now": round(soc, 1),
            "morning_soc": round(morning, 1),
            "night_kwh": round(night_kw * hours, 2),
            "start": start.isoformat(),
            "sunrise": sunrise.isoformat(),
            "needed": res is not None,
        }
        if res:
            plan.update(res)
            plan["target_soc"] = round(min(res["morning_target_soc"] + night_pct, soc), 1)
        return plan

    # ---------------------------------------------------------------- control
    async def tick(self) -> None:
        """Called on every optimiser tick."""
        now = dt_util.utcnow()
        try:
            self.plan = self.compute()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Night discharge plan failed: %s", err)
            self.plan = None
        if self.running:
            soc = self.opt.soc_now()
            until = dt_util.parse_datetime(self.running["until"])
            done = soc is not None and soc <= self.running["target_soc"] + 0.5
            if not self.on or done or (until and now >= until):
                await self.stop("done" if done else "off" if not self.on else "sunrise")
            return
        p = self.plan
        if not (self.on and p and p.get("needed")):
            return
        start = dt_util.parse_datetime(p["start"])
        sunrise = dt_util.parse_datetime(p["sunrise"])
        if not start or not sunrise or not (start <= now < sunrise - STOP_BEFORE_SUNRISE):
            return
        if self.last and self.last.get("night") == p["day"]:
            return  # already done tonight
        soc = self.opt.soc_now()
        if soc is None or soc <= p["target_soc"] + 1:
            return
        await self.start(p["target_soc"], sunrise - STOP_BEFORE_SUNRISE, p["day"])

    async def start(self, target: float, until: Any, night: str) -> None:
        method = self.method()
        if method is None:
            self.error = "no_method"
            return
        power = self.power_w()
        try:
            prev: dict[str, str] = {}
            if method == "huawei":
                power = await self._huawei_start(target, power)
            elif method == "script":
                await self._script(self.cfg[CONF_NIGHT_SCRIPT_START], target, power)
            else:
                prev, power = await self._recipe_start(power)
        except Exception as err:  # noqa: BLE001
            self.error = str(err)
            _LOGGER.warning("Night discharge could not start: %s", err)
            return
        self.error = None
        self.running = {
            "target_soc": round(target, 1),
            "until": until.isoformat(),
            "method": method,
            "night": night,
            "soc_start": self.opt.soc_now(),
            "at": dt_util.utcnow().isoformat(),
            "power_w": power,
            "prev": prev,
        }
        _LOGGER.info("Night discharge started to %s %% (%s W, %s)", round(target), power, method)
        self.opt._notify()  # noqa: SLF001

    async def _huawei_start(self, target: float, power: int) -> int:
        """Start it; above the battery's maximum, start again at the maximum."""
        domain, device = self._huawei() or ("huawei_solar", None)
        data = {"device_id": device, "target_soc": round(target)}
        try:
            await self.opt.hass.services.async_call(
                domain, "forcible_discharge_soc", {**data, "power": power}, blocking=True
            )
        except ValueError as err:
            m = re.search(r"more than (\d+)", str(err))
            if not m:
                raise
            power = int(m.group(1))
            await self.opt.hass.services.async_call(
                domain, "forcible_discharge_soc", {**data, "power": power}, blocking=True
            )
        return power

    async def _recipe_start(self, power: int) -> tuple[dict[str, str], int]:
        """Set the brand's entities, keeping what they were (to give it back)."""
        rec = self._recipe()
        if rec is None:
            raise RuntimeError("the discharge entities are gone")
        hass, prev = self.opt.hass, {}
        for domain, eid, value, kind in rec[1]:
            st = hass.states.get(eid)
            prev[eid] = st.state if st else ""
            if kind == "option":
                await hass.services.async_call(
                    "select", "select_option", {"entity_id": eid, "option": value}, blocking=True
                )
                continue
            watts = float(power)
            hi = st.attributes.get("max") if st else None
            unit = st.attributes.get("unit_of_measurement") if st else "W"
            val = watts / 1000 if unit == "kW" else watts
            if hi is not None:
                val = min(val, float(hi))
                power = int(val * 1000 if unit == "kW" else val)
            if value == "-power":
                lo = st.attributes.get("min") if st else None
                val = -val if lo is None else max(-val, float(lo))
            await hass.services.async_call(
                domain, "set_value", {"entity_id": eid, "value": val}, blocking=True
            )
        return prev, power

    async def _recipe_stop(self, prev: dict[str, str]) -> None:
        hass = self.opt.hass
        for eid, old in reversed(list(prev.items())):
            if old in ("", "unknown", "unavailable"):
                continue
            domain = eid.split(".", 1)[0]
            if domain == "select":
                await hass.services.async_call(
                    "select", "select_option", {"entity_id": eid, "option": old}, blocking=True
                )
            else:
                await hass.services.async_call(
                    domain, "set_value", {"entity_id": eid, "value": float(old)}, blocking=True
                )

    async def stop(self, why: str = "manual") -> None:
        run = self.running
        if not run:
            return
        try:
            if run["method"] == "huawei":
                hw = self._huawei()
                if hw and self.opt.hass.services.has_service(hw[0], "stop_forcible_charge"):
                    await self.opt.hass.services.async_call(
                        hw[0], "stop_forcible_charge", {"device_id": hw[1]}, blocking=True
                    )
            elif run["method"] not in ("script", "huawei"):
                await self._recipe_stop(run.get("prev") or {})
            elif self.cfg.get(CONF_NIGHT_SCRIPT_STOP):
                await self._script(self.cfg[CONF_NIGHT_SCRIPT_STOP], run["target_soc"], 0)
        except Exception as err:  # noqa: BLE001
            self.error = str(err)
            _LOGGER.warning("Night discharge could not stop: %s", err)
        soc = self.opt.soc_now()
        start = run.get("soc_start")
        cap = self.opt.params.capacity_kwh
        self.last = {
            "night": run["night"],
            "why": why,
            "soc_end": soc,
            "exported_kwh": round(max((start or 0) - (soc or 0), 0) / 100 * cap, 2)
            if start is not None and soc is not None
            else None,
            "at": dt_util.utcnow().isoformat(),
        }
        self.running = None
        self.opt._notify()  # noqa: SLF001

    async def _script(self, entity: str, target: float, power: int) -> None:
        await self.opt.hass.services.async_call(
            "script",
            "turn_on",
            {"entity_id": entity, "variables": {"target_soc": round(target), "power_w": power}},
            blocking=True,
        )

    # ------------------------------------------------------------------ state
    def restore(self, saved: dict[str, Any]) -> None:
        self.running = saved.get("night_running") or None
        self.last = saved.get("night_last") or None

    def saved(self) -> dict[str, Any]:
        return {"night_running": self.running, "night_last": self.last}

    def public(self) -> dict[str, Any]:
        return {
            "on": self.on,
            "method": self.method(),
            "reserve_soc": self.reserve(),
            "start_hour": self.start_hour(),
            "power_w": self.power_w(),
            "plan": self.plan,
            "running": self.running,
            "last": self.last,
            "error": self.error,
        }
