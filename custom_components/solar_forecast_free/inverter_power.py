"""The inverters' rated power, read from Home Assistant instead of typed in.

First the inverter integration's own "rated power" sensors (one per inverter,
added up); without them the power written in the inverter's model name
(SUN2000-10KTL-M1 → 10 kW, S6-GR1P5K → 5 kW). Hubs, meters and batteries that
hang from the inverters are left out.
"""

from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

RATED_WORDS = (
    "rated_power",
    "nominal_power",
    "nominal_active_power",
    "rated_output",
    "rated_active_power",
    "power_max_capacity",
)
MAX_WORDS = ("maximum_active_power", "max_active_power", "p_max")
BAD = ("batter", "grid", "export", "import", "meter", "charg", "feed", "load", "string", "pv_")
HUBS = (
    "emma",
    "smartguard",
    "smart_guard",
    "dongle",
    "smartlogger",
    "meter",
    "luna",
    "dtsu",
    "batter",
)
MODEL_KW = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d)?)\s?K(?:TL|W|-|\b|$)", re.IGNORECASE)


def _norm(v: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(v or "").lower())


def _kw(state: Any) -> float | None:
    try:
        v = float(state.state)
    except (TypeError, ValueError):
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
    kw = v / 1000 if unit == "w" else v * 1000 if unit == "mw" else v if unit == "kw" else None
    return kw if kw and 0.3 <= kw <= 5000 else None


def read_inverter_kw(hass: HomeAssistant) -> dict[str, Any] | None:
    """{kw, source: sensors|model, items: [...]} or None when nothing tells it."""
    from .detect import INVERTER_PLATFORMS  # noqa: PLC0415

    reg = er.async_get(hass)
    devices = dr.async_get(hass)
    best: dict[str, tuple[int, float, str]] = {}
    for entry in reg.entities.values():
        if entry.domain != "sensor" or entry.platform not in INVERTER_PLATFORMS:
            continue
        text = _norm(f"{entry.entity_id} {entry.original_name or ''}")
        rank = (
            2
            if any(w in text for w in RATED_WORDS)
            else 1
            if any(w in text for w in MAX_WORDS)
            else 0
        )
        if not rank or any(w in text for w in BAD) or any(h in text for h in HUBS):
            continue
        state = hass.states.get(entry.entity_id)
        kw = _kw(state) if state else None
        if kw is None:
            continue
        key = entry.device_id or entry.entity_id
        if key not in best or rank > best[key][0]:
            best[key] = (rank, kw, entry.entity_id)
    if best:
        items = [e for _, _, e in best.values()]
        return {
            "kw": round(sum(k for _, k, _ in best.values()), 2),
            "source": "sensors",
            "items": items,
        }
    total, items = 0.0, []
    for dev in devices.devices.values():
        if not any(
            (ce := hass.config_entries.async_get_entry(eid)) is not None
            and ce.domain in INVERTER_PLATFORMS
            for eid in dev.config_entries
        ):
            continue
        model = str(dev.model or "")
        name = _norm(f"{dev.name} {model}")
        if any(h in name for h in HUBS):
            continue
        m = MODEL_KW.search(model)
        if not m:
            continue
        kw = float(m.group(1))
        if 0.5 <= kw <= 500:
            total += kw
            items.append(model)
    if items:
        return {"kw": round(total, 2), "source": "model", "items": items}
    return None
