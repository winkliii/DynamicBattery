"""Panels grouped by orientation from the data of their optimizers.

With one optimizer per panel (e.g. Huawei SUN2000-450W-P2), Home Assistant
keeps every panel's power. On the sunny hours of the last year the panels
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

# Panel-level devices: optimizers and microinverters (one device per panel, or
# per channel on multi-panel microinverters). The number in the model is taken
# as the panel power only where it really is one.
OPT_MODEL = re.compile(
    r"(?:SUN2000-(\d{3,4})W-P|MERC-(\d{3,4})W|\bTS4\b|TS4-|\bS[45]\d\d\b|\bP[3-9]\d\d\b"
    r"|\bIQ[5-8]|\bM2[15]\d\b|\bHM[ST]?-\d|\bDS3|\bQS1|\bYC[16]\d\d|\bSUN-M\d|optimi[sz]er|micro.?inverter)",
    re.IGNORECASE,
)
PANEL_WP = re.compile(r"SUN2000-(\d{3,4})W-P|MERC-(\d{3,4})W", re.IGNORECASE)
CHANNEL = re.compile(r"(?:^|_)(?:ch|channel|pv|port|input|dc)_?(\d{1,2})_(?:dc_)?power$")
POWER_END = ("_output_power", "_dc_power", "_power")
ENERGY_END = ("_total_energy", "_lifetime_energy", "_yield_total", "_energy")
MIN_SAME_MODEL = 4  # as many devices of one model with a power sensor = panel-level
PANEL_MAX_W = 1000
DAYS = 365  # a year of history: clear days in every season
GROUP_DIST = 0.06  # shape difference below which two panels face alike (5 % noise ≈ 0.045)
SAME_AZ = 10  # groups fitted this close are one roof
SAME_TILT = 5
WEAK = 0.8  # below this share of the group's typical panel = to be checked
MIN_SUN_HOURS = 6


def _power_sensors(hass: HomeAssistant, ents: list[Any]) -> list[str]:
    """The panel power sensors of a device: each channel, else the one output power."""
    sens = [e for e in ents if e.domain == "sensor"]
    chans = sorted(
        (e.entity_id for e in sens if CHANNEL.search(e.entity_id.split(".", 1)[1])),
        key=lambda x: int(CHANNEL.search(x.split(".", 1)[1]).group(1)),
    )
    if len(chans) >= 2:
        return chans
    for end in POWER_END:
        for e in sens:
            if e.entity_id.endswith(end) and "reactive" not in e.entity_id:
                st = hass.states.get(e.entity_id)
                unit = (st.attributes.get("unit_of_measurement") if st else "") or "W"
                if unit in ("W", "kW"):
                    return [e.entity_id]
    return []


def find_optimizers(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Every panel-level power sensor: [{device, name, power, energy, wp}].

    Optimizers and microinverters of any brand: a known model (Huawei, Tigo,
    SolarEdge, Enphase, Hoymiles, APsystems, Deye micro…), or at least
    MIN_SAME_MODEL devices of the same model each with a power sensor. A
    multi-panel microinverter gives one entry per channel. `wp` is the panel
    power when the model tells it, else None (estimated from the data later).
    """
    reg = er.async_get(hass)
    devs = dr.async_get(hass)
    by_model: dict[str, list[Any]] = {}
    for dev in devs.devices.values():
        model = str(dev.model or "").strip()
        if model and not re.search(
            r"batter|luna|meter|dongle|emma|charger|gateway|envoy", model, re.I
        ):
            by_model.setdefault(model, []).append(dev)
    out = []
    known_total = sum(len(g) for m, g in by_model.items() if OPT_MODEL.search(m))
    for model, group in by_model.items():
        known = bool(OPT_MODEL.search(model))
        if (known and known_total < 2) or (not known and len(group) < MIN_SAME_MODEL):
            continue  # one device alone is no panel-level system
        m = PANEL_WP.search(model)
        wp = int(m.group(1) or m.group(2)) if m else None
        for dev in group:
            ents = er.async_entries_for_device(reg, dev.id, include_disabled_entities=False)
            powers = _power_sensors(hass, ents)
            if not powers or (not known and len(powers) > 8):
                continue
            energy = next(
                (
                    e.entity_id
                    for e in ents
                    if e.domain == "sensor" and e.entity_id.endswith(ENERGY_END)
                ),
                None,
            )
            name = dev.name_by_user or dev.name or powers[0]
            for i, p in enumerate(powers, 1):
                out.append(
                    {
                        "device": dev.id,
                        "name": name if len(powers) == 1 else f"{name} · {i}",
                        "power": p,
                        "energy": energy if len(powers) == 1 else None,
                        "wp": wp,
                        "model": model,
                    }
                )
    if len(out) < 2:
        return []
    return sorted(out, key=lambda o: o["name"])


async def async_hourly(
    hass: HomeAssistant, entities: list[str], days: int = DAYS
) -> dict[str, dict[str, dict[str, float]]]:
    """entity → day → hour start (ISO, UTC) → mean power in kW."""
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
        statistics_during_period,
    )

    end = dt_util.now()  # today's production counts too
    start = dt_util.start_of_local_day() - timedelta(days=days)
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


def _estimated_wp(series: dict[str, dict[str, float]]) -> int:
    """Panel power guessed from the best hours seen (kW means → Wp, in 5 W steps)."""
    vals = sorted(v for hrs in series.values() for v in hrs.values())
    if not vals:
        return 400
    top = vals[int(len(vals) * 0.98)] * 1000 / 0.8  # rarely above 80 % of Wp in an hour
    return int(min(max(round(top / 5) * 5, 100), PANEL_MAX_W))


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
        wp = [by_power[p]["wp"] or _estimated_wp(data[p]) for p in members]
        estimated = any(by_power[p]["wp"] is None for p in members)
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
                "wp_estimated": estimated,
                "azimuth": plane.get("azimuth"),
                "tilt": plane.get("tilt"),
                "azimuth_pm": plane.get("azimuth_pm"),
                "shaded_hours": res.get("shaded_hours", []),
                "members": [by_power[p]["name"] for p in members],
            }
        )
    return out
