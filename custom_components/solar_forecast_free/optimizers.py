"""Panels grouped by orientation from the data of their optimizers.

With one optimizer per panel (e.g. Huawei SUN2000-450W-P2), Home Assistant
keeps every panel's power. On the sunny hours of the last two weeks the panels
that face the same way produce the same *shape* through the day; those are
grouped, counted, and each group's orientation and tilt is found with the
same fit as for the whole system (partly clear days and shade included).
Panels that produce clearly less than the rest of their group are listed
apart: shade, dirt or a faulty optimizer.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

OPT_MODEL = re.compile(r"(?:SUN2000-(\d{3,4})W-P|MERC-(\d{3,4})W)", re.IGNORECASE)
POWER_END = ("_output_power", "_power")
ENERGY_END = ("_total_energy", "_energy")
DAYS = 14
GROUP_DIST = 0.06  # shape difference below which two panels face alike (5 % noise ≈ 0.045)
SAME_AZ = 10  # groups fitted this close are one roof
SAME_TILT = 5
WEAK = 0.8  # below this share of the group's typical panel = to be checked
MIN_SUN_HOURS = 6


def find_optimizers(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Every optimizer device with a power sensor: [{device, name, power, energy, wp}]."""
    reg = er.async_get(hass)
    devs = dr.async_get(hass)
    out = []
    for dev in devs.devices.values():
        m = OPT_MODEL.search(str(dev.model or ""))
        if not m:
            continue
        ents = er.async_entries_for_device(reg, dev.id, include_disabled_entities=False)
        power = next(
            (
                e.entity_id
                for e in ents
                if e.domain == "sensor" and e.entity_id.endswith(POWER_END[0])
            ),
            None,
        ) or next(
            (
                e.entity_id
                for e in ents
                if e.domain == "sensor" and e.entity_id.endswith(POWER_END[1])
            ),
            None,
        )
        if not power:
            continue
        energy = next(
            (
                e.entity_id
                for e in ents
                if e.domain == "sensor" and e.entity_id.endswith(ENERGY_END)
            ),
            None,
        )
        out.append(
            {
                "device": dev.id,
                "name": dev.name_by_user or dev.name or power,
                "power": power,
                "energy": energy,
                "wp": int(m.group(1) or m.group(2)),
            }
        )
    return sorted(out, key=lambda o: o["name"])


async def async_hourly(
    hass: HomeAssistant, entities: list[str], days: int = DAYS
) -> dict[str, dict[str, dict[str, float]]]:
    """entity → day → hour start (ISO, UTC) → mean power in kW."""
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
        statistics_during_period,
    )

    end = dt_util.start_of_local_day()
    start = end - timedelta(days=days)
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.as_utc(start),
        dt_util.as_utc(end),
        set(entities),
        "hour",
        {"power": "kW"},
        {"mean"},
    )
    out: dict[str, dict[str, dict[str, float]]] = {}
    for eid, rows in stats.items():
        for row in rows:
            if row.get("mean") is None:
                continue
            b = row["start"]
            t = dt_util.utc_from_timestamp(b) if isinstance(b, (int, float)) else dt_util.as_utc(b)
            day = dt_util.as_local(t).date().isoformat()
            out.setdefault(eid, {}).setdefault(day, {})[t.isoformat()] = max(
                float(row["mean"]), 0.0
            )
    return out


def _shape(series: dict[str, dict[str, float]], days: dict[str, list[str]]) -> list[float]:
    vec: list[float] = []
    for day in sorted(days):
        keys = days[day]
        vals = [series.get(day, {}).get(k, 0.0) for k in keys]
        tot = sum(vals)
        vec.extend(v / tot if tot > 0 else 0.0 for v in vals)
    return vec


def group(shapes: dict[str, list[float]], limit: float = GROUP_DIST) -> list[list[str]]:
    """Panels whose daily shapes are alike, in groups (largest first)."""
    groups: list[tuple[list[str], list[float]]] = []
    for name, vec in sorted(shapes.items(), key=lambda kv: -sum(kv[1])):
        best, d_best = None, math.inf
        for i, (_, c) in enumerate(groups):
            d = _rms(vec, c)
            if d < d_best:
                best, d_best = i, d
        if best is not None and d_best < limit:
            members, c = groups[best]
            members.append(name)
            k = len(members)
            groups[best] = (members, [(ci * (k - 1) + v) / k for ci, v in zip(c, vec, strict=True)])
        else:
            groups.append(([name], list(vec)))
    # a second pass: put every panel in its nearest group, then merge close groups
    cents = [c for _, c in groups]
    final: dict[int, list[str]] = {}
    for name, vec in shapes.items():
        i = min(range(len(cents)), key=lambda j: _rms(vec, cents[j]))
        final.setdefault(i, []).append(name)
    out = sorted((sorted(v) for v in final.values()), key=len, reverse=True)
    return out


def _rms(a: list[float], b: list[float]) -> float:
    """Shape difference relative to the shape's own size (0 = identical)."""
    num = sum((x - y) ** 2 for x, y in zip(a, b, strict=True))
    den = sum(x * x for x in a) + sum(y * y for y in b)
    return math.sqrt(2 * num / den) if den > 0 else math.inf


def analyse(
    optimizers: list[dict[str, Any]],
    data: dict[str, dict[str, dict[str, float]]],
    weather: dict[str, tuple[Any, datetime, float]],
    fit_one: Any,
    limit_kw: float | None,
) -> dict[str, Any]:
    """Groups, their orientation and the weak panels (runs in an executor).

    `fit_one(actual)` fits one plane of 1 kWp on day → hour → kW and returns
    the orient.fit result.
    """
    from . import orient  # noqa: PLC0415

    by_power = {o["power"]: o for o in optimizers if o["power"] in data}
    out: dict[str, Any] = {"optimizers": len(optimizers), "groups": [], "weak": []}
    if len(by_power) < 2:
        out["reason"] = "no_data" if optimizers else "no_optimizers"
        return out
    total: dict[str, dict[str, float]] = {}
    for series in (data[p] for p in by_power):
        for day, hrs in series.items():
            for k, v in hrs.items():
                total.setdefault(day, {})[k] = total.get(day, {}).get(k, 0.0) + v
    full = orient.clear_days(weather, total, limit_kw)
    part = orient.partly_clear_days(weather, total, limit_kw, set(full))
    days = {**full, **part}
    if sum(len(v) for v in days.values()) < MIN_SUN_HOURS * 2:
        out["reason"] = "few_clear_days"
        return out
    shapes = {p: _shape(data[p], days) for p in by_power}
    out["days"] = sorted(days)

    def summed(members: list[str]) -> dict[str, dict[str, float]]:
        actual: dict[str, dict[str, float]] = {}
        for p in members:
            for day, hrs in data[p].items():
                for k, v in hrs.items():
                    actual.setdefault(day, {})[k] = actual.get(day, {}).get(k, 0.0) + v
        return actual

    fitted = [(m, fit_one(summed(m))) for m in group(shapes)]
    merged = True
    while merged:  # groups that came out facing the same way are one roof
        merged = False
        for i in range(len(fitted)):
            for j in range(i + 1, len(fitted)):
                a = (fitted[i][1].get("planes") or [{}])[0]
                b = (fitted[j][1].get("planes") or [{}])[0]
                if (
                    a.get("azimuth") is not None
                    and b.get("azimuth") is not None
                    and orient._circ(a["azimuth"], b["azimuth"]) <= SAME_AZ  # noqa: SLF001
                    and abs(a["tilt"] - b["tilt"]) <= SAME_TILT
                ):
                    m = fitted[i][0] + fitted[j][0]
                    fitted[i] = (m, fit_one(summed(m)))
                    del fitted[j]
                    merged = True
                    break
            if merged:
                break
    fitted.sort(key=lambda x: -len(x[0]))
    for gi, (members, res) in enumerate(fitted, 1):
        energy = {
            p: sum(data[p].get(d, {}).get(k, 0.0) for d, ks in days.items() for k in ks)
            for p in members
        }
        plane = res["planes"][0] if res.get("planes") else {}
        wp = [by_power[p]["wp"] for p in members]
        typical = sorted(energy.values())[len(energy) // 2] if energy else 0.0
        for p in members:
            if typical > 0 and energy[p] < WEAK * typical:
                out["weak"].append(
                    {
                        "name": by_power[p]["name"],
                        "power": p,
                        "group": gi,
                        "share": round(energy[p] / typical, 2),
                    }
                )
        out["groups"].append(
            {
                "index": gi,
                "panels": len(members),
                "kwp": round(sum(wp) / 1000, 2),
                "wp": max(set(wp), key=wp.count),
                "azimuth": plane.get("azimuth"),
                "tilt": plane.get("tilt"),
                "azimuth_pm": plane.get("azimuth_pm"),
                "shaded_hours": res.get("shaded_hours", []),
                "members": [by_power[p]["name"] for p in members],
            }
        )
    return out
