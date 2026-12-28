"""Energy dashboard solar forecast platform."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import SolarForecastCoordinator


async def async_get_solar_forecast(
    hass: HomeAssistant, config_entry_id: str
) -> dict[str, dict[str, float | int]] | None:
    """Return the hourly P50 forecast (Wh) for the Energy dashboard."""
    entry = hass.config_entries.async_get_entry(config_entry_id)
    if (
        entry is None
        or entry.domain != DOMAIN
        or not isinstance(getattr(entry, "runtime_data", None), SolarForecastCoordinator)
    ):
        return None
    forecast = entry.runtime_data.data
    if forecast is None or forecast.first is None or forecast.last is None:
        return None
    hours: dict[str, float | int] = {}
    cur = forecast.first.replace(minute=0, second=0, microsecond=0)
    while cur < forecast.last:
        nxt = cur + timedelta(hours=1)
        hours[cur.isoformat()] = round(forecast.energy(cur, nxt) * 1000)
        cur = nxt
    return {"wh_hours": hours}
