"""Check, once at installation, which way the battery and grid sensors read.

The inverter is put for a short time in a known state:

1. battery charge limit 0, discharge limit 0 and PV production 0: the house
   takes everything from the grid, so the grid sensor must show import
   (negative export) and the battery sensor about 0;
2. discharge back to its value, charge and PV still 0: the battery covers the
   house, so the battery sensor must show discharging (negative).

The original values are always written back at the end, also on errors.
"""

from __future__ import annotations

import asyncio
import logging
from statistics import median
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from .const import (
    CONF_BAT_LIMIT_ENTITY,
    CONF_BAT_POWER_ENTITY,
    CONF_BAT_POWER_INVERT,
    CONF_DISCHARGE_LIMIT_ENTITY,
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_INVERT,
    CONF_LOAD_ENTITY,
    CONF_PV_LIMIT_ENTITY,
    CONF_PV_POWER_ENTITY,
)

_LOGGER = logging.getLogger(__name__)

SETTLE_S = 40.0  # inverters need some time to follow a new limit
SAMPLES = 6
SAMPLE_GAP_S = 3.0
CLEAR_W = 100.0  # below this a reading is not clear enough to decide


class CheckError(Exception):
    """The check cannot run."""


def _value(hass: HomeAssistant, entity_id: str | None) -> float | None:
    from .optimizer import power_w  # noqa: PLC0415

    return power_w(hass.states.get(entity_id)) if entity_id else None


async def _set(hass: HomeAssistant, entity_id: str, value: float) -> None:
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        raise CheckError(f"{entity_id} is unavailable")
    lo, hi = state.attributes.get("min"), state.attributes.get("max")
    if lo is not None:
        value = max(value, float(lo))
    if hi is not None:
        value = min(value, float(hi))
    if float(value).is_integer():
        value = int(value)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )


async def _samples(hass: HomeAssistant, cfg: dict[str, Any]) -> dict[str, float | None]:
    keys = {
        "grid": cfg.get(CONF_EXPORT_ENTITY),
        "battery": cfg.get(CONF_BAT_POWER_ENTITY),
        "pv": cfg.get(CONF_PV_POWER_ENTITY),
        "load": cfg.get(CONF_LOAD_ENTITY),
    }
    seen: dict[str, list[float]] = {k: [] for k in keys}
    for i in range(SAMPLES):
        if i:
            await asyncio.sleep(SAMPLE_GAP_S)
        for key, entity_id in keys.items():
            if (v := _value(hass, entity_id)) is not None:
                seen[key].append(v)
    return {k: (round(median(v)) if v else None) for k, v in seen.items()}


def _flag(raw: float | None, should_be_negative: bool, current: bool) -> tuple[bool | None, str]:
    """New invert flag from a raw reading, or None if it is not clear."""
    if raw is None:
        return None, "no_reading"
    if abs(raw) < CLEAR_W:
        return None, "too_small"
    raw_negative = raw < 0
    invert = raw_negative != should_be_negative
    return invert, "ok" if invert == current else "inverted"


async def async_check_signs(hass: HomeAssistant, optimizer: Any) -> dict[str, Any]:
    """Run the check and return the readings and the invert flags found."""
    cfg = optimizer.cfg
    charge = cfg.get(CONF_BAT_LIMIT_ENTITY)
    discharge = cfg.get(CONF_DISCHARGE_LIMIT_ENTITY)
    pv_limit = cfg.get(CONF_PV_LIMIT_ENTITY)
    if not charge or not discharge or not pv_limit:
        raise CheckError("missing_limits")
    if not cfg.get(CONF_EXPORT_ENTITY) or not cfg.get(CONF_BAT_POWER_ENTITY):
        raise CheckError("missing_sensors")
    if optimizer.checking:
        raise CheckError("already_running")
    bats = optimizer.batteries()
    charges = [b.limit for b in bats]
    discharges = [b.discharge for b in bats if b.discharge]
    originals: dict[str, str] = {}
    for entity_id in (*charges, *discharges, pv_limit):
        state = hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            raise CheckError(f"{entity_id} is unavailable")
        originals[entity_id] = state.state
    optimizer.checking = True
    optimizer.notify()
    result: dict[str, Any] = {}
    try:
        # 1: everything from the grid
        for entity_id in (*charges, *discharges, pv_limit):
            await _set(hass, entity_id, 0)
        await asyncio.sleep(SETTLE_S)
        step1 = await _samples(hass, cfg)
        # 2: the battery covers the house
        for entity_id in discharges:
            await _set(hass, entity_id, float(originals[entity_id]))
        await asyncio.sleep(SETTLE_S)
        step2 = await _samples(hass, cfg)
    finally:
        for entity_id, value in originals.items():
            try:
                await _set(hass, entity_id, float(value))
            except Exception:  # noqa: BLE001 - try to restore every one of them
                _LOGGER.exception("Could not restore %s to %s", entity_id, value)
        optimizer.checking = False
        optimizer.notify()

    grid_invert, grid_status = _flag(step1["grid"], True, bool(cfg.get(CONF_EXPORT_INVERT)))
    bat_invert, bat_status = _flag(step2["battery"], True, bool(cfg.get(CONF_BAT_POWER_INVERT)))
    result = {
        "step1": step1,
        "step2": step2,
        "grid_export_invert": grid_invert,
        "grid_status": grid_status,
        "battery_power_invert": bat_invert,
        "battery_status": bat_status,
        "pv_ok": step1["pv"] is None or step1["pv"] < CLEAR_W,
        "restored": originals,
    }
    _LOGGER.info("Sign check: %s", result)
    return result
