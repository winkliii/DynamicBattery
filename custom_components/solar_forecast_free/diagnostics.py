"""Diagnostics support."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant

from .coordinator import SolarForecastConfigEntry

TO_REDACT = {CONF_LATITUDE, CONF_LONGITUDE, "location"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SolarForecastConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coord = entry.runtime_data
    data = coord.data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": async_redact_data(dict(entry.options), TO_REDACT),
        "planes": [{"azimuth": p.azimuth, "tilt": p.tilt, "kwp": p.kwp} for p in coord.planes],
        "limit_kw": coord.limit,
        "models": coord.models,
        "factor": coord.factor,
        "calibration_days": coord.calibration_days,
        "last_error": coord.last_error,
        "data_age": coord.data_age.isoformat() if coord.data_age else None,
        "periods": len(data.periods) if data else 0,
        "ensemble_hours": data.ensemble_hours if data else 0,
    }
