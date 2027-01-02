"""Dashboard card, sidebar page and the websocket commands they use."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:  # Home Assistant 2026.x
    import probatio as vol
except ImportError:  # pragma: no cover
    import voluptuous as vol

from types import MappingProxyType

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import (
    BATTERY_KEYS,
    CONF_ALBEDO,
    CONF_AZIMUTH,
    CONF_CALIBRATION_SENSOR,
    CONF_ENSEMBLE_MODELS,
    CONF_FORECAST_DAYS,
    CONF_INVERTER_KW,
    CONF_KWP,
    CONF_LOSSES,
    CONF_MAX_AC_KW,
    CONF_NAME,
    CONF_NIGHT_DISCHARGE,
    CONF_TEMP_COEFF,
    CONF_TILT,
    CONF_UPDATE_MINUTES,
    CONF_VOLT_CURVE_AUTO,
    CONF_VOLT_MODE,
    DEFAULT_ALBEDO,
    DEFAULT_ENSEMBLE_MODELS,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_LOSSES,
    DEFAULT_TEMP_COEFF,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
    ENSEMBLE_MODEL_OPTIONS,
    MAX_PLANES,
    MIN_UPDATE_MINUTES,
    PANEL_URL,
    STATIC_URL,
    SUBENTRY_TYPE_PLANE,
)
from .coordinator import OPTION_KEYS, SolarForecastConfigEntry, entry_settings

CARD_FILE = "solar-forecast-free-card.js"
FRONTEND_DIR = Path(__file__).parent / "www"
VERSION = "0.25.0"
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
    "battery_house_only",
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
    websocket_api.async_register_command(hass, ws_save_forecast)
    websocket_api.async_register_command(hass, ws_check_signs)
    websocket_api.async_register_command(hass, ws_approve_test)
    websocket_api.async_register_command(hass, ws_orientation)
    websocket_api.async_register_command(hass, ws_night)
    websocket_api.async_register_command(hass, ws_voltage)


async def async_register_panel(hass: HomeAssistant, entry: SolarForecastConfigEntry) -> None:
    """Add the sidebar page of this entry."""
    panels: dict[str, str] = hass.data[DOMAIN]["panels"]
    url = PANEL_URL
    n = 2
    while url in panels.values() and panels.get(entry.entry_id) != url:
        url = f"{PANEL_URL}-{n}"
        n += 1
    panels[entry.entry_id] = url
    title = "Dynamic Battery"  # one title for every user, whatever their language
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
                "forecast": {
                    **_forecast_settings(entry, settings),
                    "sources": _sources(hass, entry),
                    "orient": _orient_public(coord),
                    "inverter_auto": getattr(coord, "inverter_auto", None),
                },
                "strings": _strings(hass, coord),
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


FORECAST_NUMBERS = {
    CONF_INVERTER_KW: (0.1, 10000.0),
    CONF_MAX_AC_KW: (0.1, 10000.0),
    CONF_LOSSES: (0.0, 50.0),
    CONF_TEMP_COEFF: (-1.0, 0.0),
    CONF_ALBEDO: (0.0, 1.0),
    CONF_UPDATE_MINUTES: (MIN_UPDATE_MINUTES, 240),
    CONF_FORECAST_DAYS: (2, 14),
}


def _forecast_settings(entry: SolarForecastConfigEntry, settings: dict[str, Any]) -> dict[str, Any]:
    return {
        "latitude": settings.get("latitude"),
        "longitude": settings.get("longitude"),
        CONF_INVERTER_KW: settings.get(CONF_INVERTER_KW),
        CONF_MAX_AC_KW: settings.get(CONF_MAX_AC_KW),
        CONF_LOSSES: settings.get(CONF_LOSSES, DEFAULT_LOSSES),
        CONF_TEMP_COEFF: settings.get(CONF_TEMP_COEFF, DEFAULT_TEMP_COEFF),
        CONF_ALBEDO: settings.get(CONF_ALBEDO, DEFAULT_ALBEDO),
        CONF_CALIBRATION_SENSOR: settings.get(CONF_CALIBRATION_SENSOR),
        CONF_ENSEMBLE_MODELS: settings.get(CONF_ENSEMBLE_MODELS, DEFAULT_ENSEMBLE_MODELS),
        CONF_UPDATE_MINUTES: settings.get(CONF_UPDATE_MINUTES, DEFAULT_UPDATE_MINUTES),
        CONF_FORECAST_DAYS: settings.get(CONF_FORECAST_DAYS, DEFAULT_FORECAST_DAYS),
        "models": list(ENSEMBLE_MODEL_OPTIONS),
        "planes": [
            {
                "subentry_id": sub.subentry_id,
                CONF_NAME: sub.data.get(CONF_NAME),
                CONF_AZIMUTH: sub.data.get(CONF_AZIMUTH),
                CONF_TILT: sub.data.get(CONF_TILT),
                CONF_KWP: sub.data.get(CONF_KWP),
            }
            for sub in entry.get_subentries_of_type(SUBENTRY_TYPE_PLANE)
        ],
        "max_planes": MAX_PLANES,
    }


def _plane(raw: dict[str, Any]) -> dict[str, Any]:
    name = str(raw.get(CONF_NAME) or "").strip() or "Plane"
    azimuth = float(raw[CONF_AZIMUTH])
    tilt = float(raw[CONF_TILT])
    kwp = float(raw[CONF_KWP])
    if not (0 <= azimuth <= 360 and 0 <= tilt <= 90 and 0 < kwp <= 10000):
        raise ValueError(name)
    return {CONF_NAME: name[:60], CONF_AZIMUTH: azimuth, CONF_TILT: tilt, CONF_KWP: kwp}


def _plane_title(data: dict[str, Any]) -> str:
    return (
        f"{data[CONF_NAME]} ({data[CONF_KWP]:g} kWp, "
        f"{int(data[CONF_AZIMUTH])}° / {int(data[CONF_TILT])}°)"
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_forecast",
        vol.Required("entry_id"): str,
        vol.Required("settings"): dict,
        vol.Required("planes"): list,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_forecast(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save the forecast settings and the planes chosen on the page (reloads the entry)."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], "not_found", "Entry not found")
        return
    try:
        planes = [(p.get("subentry_id"), _plane(p)) for p in msg["planes"]]
    except (KeyError, TypeError, ValueError) as err:
        connection.send_error(msg["id"], "invalid_plane", f"Invalid plane: {err}")
        return
    if not planes or len(planes) > MAX_PLANES:
        connection.send_error(msg["id"], "invalid_plane", f"1 to {MAX_PLANES} planes")
        return
    new = msg["settings"]
    current = entry_settings(entry)
    options = {k: current[k] for k in OPTION_KEYS if k in current}
    try:
        lat, lon = float(new["latitude"]), float(new["longitude"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("location")
        options["latitude"], options["longitude"] = lat, lon
        for key, (lo, hi) in FORECAST_NUMBERS.items():
            value = new.get(key)
            if value in (None, ""):
                if key in (CONF_INVERTER_KW, CONF_MAX_AC_KW):
                    options.pop(key, None)
                continue
            value = float(value)
            if not lo <= value <= hi:
                raise ValueError(key)
            options[key] = int(value) if key in (CONF_UPDATE_MINUTES, CONF_FORECAST_DAYS) else value
    except (KeyError, TypeError, ValueError) as err:
        connection.send_error(msg["id"], "invalid", f"Invalid value: {err}")
        return
    if new.get(CONF_CALIBRATION_SENSOR):
        options[CONF_CALIBRATION_SENSOR] = str(new[CONF_CALIBRATION_SENSOR])
    else:
        options.pop(CONF_CALIBRATION_SENSOR, None)
    models = [m for m in new.get(CONF_ENSEMBLE_MODELS) or [] if m in ENSEMBLE_MODEL_OPTIONS]
    options[CONF_ENSEMBLE_MODELS] = models

    keep = {sid for sid, _ in planes if sid}
    for sub in list(entry.get_subentries_of_type(SUBENTRY_TYPE_PLANE)):
        if sub.subentry_id not in keep:
            hass.config_entries.async_remove_subentry(entry, sub.subentry_id)
    for sid, data in planes:
        sub = entry.subentries.get(sid) if sid else None
        if sub is not None:
            if dict(sub.data) != data:
                hass.config_entries.async_update_subentry(
                    entry, sub, data=data, title=_plane_title(data)
                )
        else:
            hass.config_entries.async_add_subentry(
                entry,
                ConfigSubentry(
                    data=MappingProxyType(data),
                    subentry_type=SUBENTRY_TYPE_PLANE,
                    title=_plane_title(data),
                    unique_id=None,
                ),
            )
    hass.config_entries.async_update_entry(entry, options=options)
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/check_signs", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_check_signs(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Put the inverter in known states for ~2 minutes and read the signs."""
    from .calibrate import CheckError, async_check_signs  # noqa: PLC0415

    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    optimizer = getattr(getattr(entry, "runtime_data", None), "optimizer", None)
    if entry is None or entry.domain != DOMAIN or optimizer is None:
        connection.send_error(msg["id"], "not_found", "Battery optimisation not configured")
        return
    try:
        result = await async_check_signs(hass, optimizer)
    except CheckError as err:
        connection.send_error(msg["id"], "check_failed", str(err))
        return
    connection.send_result(msg["id"], result)


def _orient_public(coord: Any) -> dict[str, Any] | None:
    res = coord.orientation() if hasattr(coord, "orientation") else None
    if not res:
        return None
    return {k: v for k, v in res.items() if k != "sugg"}


def _strings(hass: HomeAssistant, coord: Any) -> list[dict[str, Any]]:
    """The PV strings with sensors on, plus what the orientation guess found for them."""
    from . import strings  # noqa: PLC0415

    found = strings.string_entities(hass)
    res = coord.orientation() if hasattr(coord, "orientation") else None

    def key(s: dict[str, Any]) -> str:
        return s.get("power") or s.get("voltage") or ""

    known = {key(s): s for s in (res or {}).get("strings", [])}
    for s in found:
        k = known.get(key(s))
        if k:
            s.update({x: k.get(x) for x in ("azimuth", "tilt", "share", "days")})
    return found


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/voltage",
        vol.Required("entry_id"): str,
        vol.Optional("mode"): vol.In(["off", "auto", "manual"]),
        vol.Optional("feed_w"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1_000_000)),
        vol.Optional("curve_write"): bool,
        vol.Optional("curve_auto"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_voltage(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Voltage guard: switch the mode, or set the feed-in limit by hand (manual mode)."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    optimizer = getattr(getattr(entry, "runtime_data", None), "optimizer", None)
    if entry is None or entry.domain != DOMAIN or optimizer is None:
        connection.send_error(msg["id"], "not_found", "Entry not found")
        return
    if "feed_w" in msg:
        try:
            await optimizer.voltage.set_by_hand(msg["feed_w"])
        except Exception as err:  # noqa: BLE001
            connection.send_error(msg["id"], "failed", str(err))
            return
    if msg.get("curve_write"):
        if not await optimizer.voltage.async_write_curve(force=True):
            connection.send_error(
                msg["id"], "failed", optimizer.voltage.curve_error or "not written"
            )
            return
    if "mode" in msg or "curve_auto" in msg:
        if msg.get("mode") == "off":
            await optimizer.voltage.async_restore()
        current = entry_settings(entry)
        options = {k: current[k] for k in OPTION_KEYS if k in current}
        if "mode" in msg:
            options[CONF_VOLT_MODE] = msg["mode"]
        if "curve_auto" in msg:
            options[CONF_VOLT_CURVE_AUTO] = msg["curve_auto"]
        hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], optimizer.voltage.public())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/night",
        vol.Required("entry_id"): str,
        vol.Optional("action", default="get"): vol.In(["get", "stop", "plan", "on", "off"]),
    }
)
@websocket_api.async_response
async def ws_night(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Night discharge: state, plan again now, stop now."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    optimizer = getattr(getattr(entry, "runtime_data", None), "optimizer", None)
    if entry is None or entry.domain != DOMAIN or optimizer is None:
        connection.send_error(msg["id"], "not_found", "Entry not found")
        return
    if msg["action"] in ("on", "off"):
        if not connection.user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "Admin only")
            return
        current = entry_settings(entry)
        options = {k: current[k] for k in OPTION_KEYS if k in current}
        options[CONF_NIGHT_DISCHARGE] = msg["action"] == "on"
        if msg["action"] == "off":
            await optimizer.night.stop("off")
            await optimizer._save()  # noqa: SLF001
        hass.config_entries.async_update_entry(entry, options=options)
        connection.send_result(msg["id"], {"ok": True, "on": options[CONF_NIGHT_DISCHARGE]})
        return
    if msg["action"] == "stop":
        if not connection.user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "Admin only")
            return
        await optimizer.night.stop("manual")
        await optimizer._save()  # noqa: SLF001
    elif msg["action"] == "plan":
        optimizer.night.plan = optimizer.night.compute()
    connection.send_result(msg["id"], optimizer.night.public())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/orientation",
        vol.Required("entry_id"): str,
        vol.Optional("action", default="get"): vol.In(["get", "run", "apply", "dismiss"]),
    }
)
@websocket_api.async_response
async def ws_orientation(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Orientation guessed from production: show, compute now, apply to the planes, dismiss."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN or not hasattr(entry, "runtime_data"):
        connection.send_error(msg["id"], "not_found", "Entry not found")
        return
    coord = entry.runtime_data
    action = msg["action"]
    if action != "get" and not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Admin only")
        return
    if action == "run":
        connection.send_result(msg["id"], _orient_public_res(await coord.async_orientation()))
        return
    if action == "dismiss":
        coord.dismiss_orientation()
        connection.send_result(msg["id"], {"ok": True})
        return
    res = coord.orientation()
    if action == "apply":
        if not res or not res.get("planes"):
            connection.send_error(msg["id"], "no_suggestion", "Nothing to apply")
            return
        for p in res["planes"]:
            sub = entry.subentries.get(p.get("subentry_id") or "")
            if sub is None:
                continue
            data = {**sub.data, CONF_AZIMUTH: float(p["azimuth"]), CONF_TILT: float(p["tilt"])}
            hass.config_entries.async_update_subentry(entry, sub, data=data)
        coord.dismiss_orientation()
        hass.config_entries.async_schedule_reload(entry.entry_id)
        connection.send_result(msg["id"], {"ok": True})
        return
    connection.send_result(msg["id"], _orient_public_res(res))


def _orient_public_res(res: dict[str, Any] | None) -> dict[str, Any] | None:
    return {k: v for k, v in res.items() if k != "sugg"} if res else None


def _sources(hass: HomeAssistant, entry: Any) -> list[dict[str, Any]]:
    """The built-in forecast plus the forecast integrations found in Home Assistant."""
    from . import forecast_sources  # noqa: PLC0415
    from .coordinator import SECOND_MODEL_NAME  # noqa: PLC0415

    coord = getattr(entry, "runtime_data", None)
    data = getattr(coord, "data", None)
    today = second = None
    try:
        from datetime import timedelta  # noqa: PLC0415

        from homeassistant.util import dt as dt_util  # noqa: PLC0415

        day = dt_util.now().date()
        start = dt_util.as_utc(dt_util.start_of_local_day(day))
        end = dt_util.as_utc(dt_util.start_of_local_day(day + timedelta(days=1)))
        if data is not None:
            today = round(data.energy(start, end), 2)
        if coord is not None and hasattr(coord, "second_energy"):
            v = coord.second_energy(start, end)
            second = round(v, 2) if v is not None else None
    except Exception:  # noqa: BLE001 - only for display
        today = None
    return [
        {
            "key": "internal",
            "name": "Dynamic Battery (Open-Meteo)",
            "today_kwh": today,
            "p10": True,
        },
        *(
            [
                {
                    "key": "second_model",
                    "name": SECOND_MODEL_NAME,
                    "today_kwh": second,
                    "p10": False,
                    "info": True,
                }
            ]
            if second is not None
            else []
        ),
        *forecast_sources.available(hass),
    ]


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/approve_test",
        vol.Required("entry_id"): str,
        vol.Optional("services"): [str],
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_approve_test(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the phone approval request now, as a test (to the phones chosen on the page)."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    optimizer = getattr(getattr(entry, "runtime_data", None), "optimizer", None)
    if entry is None or entry.domain != DOMAIN or optimizer is None:
        connection.send_error(msg["id"], "not_found", "Battery optimisation not configured")
        return
    old = optimizer.cfg.get("approve_notify")
    if "services" in msg:
        optimizer.cfg["approve_notify"] = msg["services"]
    try:
        sent = await optimizer.async_ask_approval(test=True)
    finally:
        optimizer.cfg["approve_notify"] = old
    connection.send_result(msg["id"], {"sent": sent})
