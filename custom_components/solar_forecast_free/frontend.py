"""Dashboard card, sidebar page and the websocket commands they use."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:  # Home Assistant 2026.x
    import probatio as vol
except ImportError:  # pragma: no cover
    import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import BATTERY_KEYS, DOMAIN, PANEL_URL, STATIC_URL
from .coordinator import OPTION_KEYS, SolarForecastConfigEntry, entry_settings

CARD_FILE = "solar-forecast-free-card.js"
FRONTEND_DIR = Path(__file__).parent / "www"
VERSION = "0.6.0"
MODULE_URL = f"{STATIC_URL}/{CARD_FILE}?v={VERSION}"

ENTITY_KEYS = (
    "forecast_today",
    "forecast_remaining_today",
    "forecast_tomorrow",
    "power_now",
    "battery_optimization",
    "battery_optimization_status",
    "battery_optimization_reason",
    "battery_target_limit",
    "export_threshold_w",
    "forecast_threshold_kwh",
    "optimization_gain_power",
    "optimization_gain_energy",
    "optimization_gain_today",
    "optimization_gain_month",
    "optimization_gain_money_today",
    "optimization_gain_money_month",
    "optimization_gain_money_total",
    "optimization_recommendation",
    "auto_forecast_threshold",
    "battery_time_to_full",
    "battery_full_at",
    "optimization_expected_gain",
)


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Serve the card once and register the websocket commands."""
    data = hass.data.setdefault(DOMAIN, {})
    if data.get("frontend"):
        return
    data["frontend"] = True
    data.setdefault("panels", {})
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), False)]
    )
    frontend.add_extra_js_url(hass, MODULE_URL)
    websocket_api.async_register_command(hass, ws_info)
    websocket_api.async_register_command(hass, ws_save_battery)
    websocket_api.async_register_command(hass, ws_detect)


async def async_register_panel(hass: HomeAssistant, entry: SolarForecastConfigEntry) -> None:
    """Add the sidebar page of this entry."""
    panels: dict[str, str] = hass.data[DOMAIN]["panels"]
    url = PANEL_URL
    n = 2
    while url in panels.values() and panels.get(entry.entry_id) != url:
        url = f"{PANEL_URL}-{n}"
        n += 1
    panels[entry.entry_id] = url
    title = "Optimizare baterie" if hass.config.language == "ro" else "Battery optimisation"
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=url,
        webcomponent_name="solar-forecast-free-panel",
        sidebar_title=title,
        sidebar_icon="mdi:battery-sync",
        module_url=MODULE_URL,
        config={"entry_id": entry.entry_id},
        require_admin=False,
    )


@callback
def async_remove_panel(hass: HomeAssistant, entry_id: str) -> None:
    """Remove the sidebar page of an entry."""
    panels: dict[str, str] = hass.data.get(DOMAIN, {}).get("panels", {})
    if (url := panels.pop(entry_id, None)) is not None:
        frontend.async_remove_panel(hass, url)


def _entities(hass: HomeAssistant, entry_id: str) -> dict[str, str]:
    reg = er.async_get(hass)
    out: dict[str, str] = {}
    for key in ENTITY_KEYS:
        for domain in ("sensor", "switch", "number"):
            if eid := reg.async_get_entity_id(domain, DOMAIN, f"{entry_id}_{key}"):
                out[key] = eid
                break
    return out


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/info", vol.Optional("entry_id"): str}
)
@callback
def ws_info(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Entities and settings of the entries (for the card)."""
    entries = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if msg.get("entry_id") and entry.entry_id != msg["entry_id"]:
            continue
        coord = entry.runtime_data
        settings = entry_settings(entry)
        entries.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "entities": _entities(hass, entry.entry_id),
                "battery": coord.optimizer.card_info() if coord.optimizer else None,
                "settings": {k: settings.get(k) for k in BATTERY_KEYS},
            }
        )
    connection.send_result(msg["id"], {"entries": entries, "is_admin": connection.user.is_admin})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_battery",
        vol.Required("entry_id"): str,
        vol.Required("settings"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_battery(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save the battery settings chosen on the page (reloads the entry)."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], "not_found", "Entry not found")
        return
    current = entry_settings(entry)
    options = {k: current[k] for k in OPTION_KEYS if k in current and k not in BATTERY_KEYS}
    for key, value in msg["settings"].items():
        if key in BATTERY_KEYS and value not in (None, ""):
            options[key] = value
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/detect"})
@websocket_api.require_admin
@callback
def ws_detect(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Suggest the battery entities found in Home Assistant."""
    from .detect import detect_entities  # noqa: PLC0415

    connection.send_result(msg["id"], detect_entities(hass))
