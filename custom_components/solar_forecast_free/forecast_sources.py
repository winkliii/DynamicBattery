"""Other solar forecast integrations installed in Home Assistant.

The battery optimisation can use their forecast for today instead of the
built-in Open-Meteo one. Several entries of the same integration (one per
panel plane, as Forecast.Solar does) are added together.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

INTERNAL = "internal"


@dataclass(frozen=True)
class Provider:
    """How to read one forecast integration."""

    name: str
    today: str
    remaining: str
    p10_attr: str | None = None


PROVIDERS: dict[str, Provider] = {
    "solcast_solar": Provider(
        "Solcast", "forecast_today", "forecast_remaining_today", "estimate10"
    ),
    "forecast_solar": Provider(
        "Forecast.Solar", "energy_production_today", "energy_production_today_remaining"
    ),
    "open_meteo_solar_forecast": Provider(
        "Open-Meteo Solar Forecast", "energy_production_today", "energy_production_today_remaining"
    ),
}


ENERGY_UNITS = ("wh", "kwh", "mwh")


def _entities(hass: HomeAssistant, platform: str, key: str) -> list[str]:
    """Energy sensors of the integration whose id ends with the key (peak power etc. left out)."""
    pattern = re.compile(rf"^sensor\.(?:.*_)?{re.escape(key)}(?:_\d+)?$")
    out = []
    for e in er.async_get(hass).entities.values():
        if e.platform != platform or e.disabled_by is not None or not pattern.match(e.entity_id):
            continue
        state = hass.states.get(e.entity_id)
        unit = str(
            (state.attributes.get("unit_of_measurement") if state else e.unit_of_measurement) or ""
        ).lower()
        if unit in ENERGY_UNITS:
            out.append(e.entity_id)
    return sorted(out)


def _kwh(hass: HomeAssistant, entity_id: str, attr: str | None = None) -> float | None:
    state = hass.states.get(entity_id)
    if state is None:
        return None
    raw = state.attributes.get(attr) if attr else state.state
    if raw in (None, STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "kWh").lower()
    return value / 1000 if unit == "wh" else value * 1000 if unit == "mwh" else value


def read(hass: HomeAssistant, source: str) -> tuple[float | None, float | None, bool]:
    """(today kWh, remaining today kWh, remaining is P10) of an integration."""
    prov = PROVIDERS.get(source)
    if prov is None:
        return None, None, False
    today_ids = _entities(hass, source, prov.today)
    rem_ids = _entities(hass, source, prov.remaining)
    if not today_ids or not rem_ids:
        return None, None, False
    today = [_kwh(hass, e) for e in today_ids]
    p10 = prov.p10_attr is not None and all(
        _kwh(hass, e, prov.p10_attr) is not None for e in rem_ids
    )
    remaining = [_kwh(hass, e, prov.p10_attr if p10 else None) for e in rem_ids]
    if any(v is None for v in today) or any(v is None for v in remaining):
        return None, None, p10
    return round(sum(today), 2), round(sum(remaining), 2), p10


def available(hass: HomeAssistant) -> list[dict[str, object]]:
    """The forecast integrations found, with today's values."""
    out = []
    for key, prov in PROVIDERS.items():
        if not _entities(hass, key, prov.today):
            continue
        today, remaining, p10 = read(hass, key)
        out.append(
            {
                "key": key,
                "name": prov.name,
                "today_kwh": today,
                "remaining_kwh": remaining,
                "p10": p10,
                "entities": len(_entities(hass, key, prov.today)),
            }
        )
    return out
