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
HUAWEI = "huawei_solar"
DEFAULT_POWER_W = 3000
STOP_BEFORE_SUNRISE = timedelta(minutes=30)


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
        """huawei | script | None (no way to discharge)."""
        m = self.cfg.get(CONF_NIGHT_METHOD) or "auto"
        if m in ("auto", "script") and self.cfg.get(CONF_NIGHT_SCRIPT_START):
            if m == "script" or not self._huawei_device():
                return "script"
        if m in ("auto", "huawei") and self._huawei_device():
            return "huawei"
        return None

    def _huawei_device(self) -> str | None:
        if not self.opt.hass.services.has_service(HUAWEI, "forcible_discharge_soc"):
            return None
        ent = er.async_get(self.opt.hass).async_get(self.cfg.get(CONF_BAT_SOC_ENTITY) or "")
        return ent.device_id if ent and ent.platform == HUAWEI and ent.device_id else None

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
            if method == "huawei":
                power = await self._huawei_start(target, power)
            else:
                await self._script(self.cfg[CONF_NIGHT_SCRIPT_START], target, power)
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
        }
        _LOGGER.info("Night discharge started to %s %% (%s W, %s)", round(target), power, method)
        self.opt._notify()  # noqa: SLF001

    async def _huawei_start(self, target: float, power: int) -> int:
        """Start it; above the battery's maximum, start again at the maximum."""
        data = {"device_id": self._huawei_device(), "target_soc": round(target)}
        try:
            await self.opt.hass.services.async_call(
                HUAWEI, "forcible_discharge_soc", {**data, "power": power}, blocking=True
            )
        except ValueError as err:
            m = re.search(r"more than (\d+)", str(err))
            if not m:
                raise
            power = int(m.group(1))
            await self.opt.hass.services.async_call(
                HUAWEI, "forcible_discharge_soc", {**data, "power": power}, blocking=True
            )
        return power

    async def stop(self, why: str = "manual") -> None:
        run = self.running
        if not run:
            return
        try:
            if run["method"] == "huawei":
                dev = self._huawei_device()
                if dev and self.opt.hass.services.has_service(HUAWEI, "stop_forcible_charge"):
                    await self.opt.hass.services.async_call(
                        HUAWEI, "stop_forcible_charge", {"device_id": dev}, blocking=True
                    )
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
