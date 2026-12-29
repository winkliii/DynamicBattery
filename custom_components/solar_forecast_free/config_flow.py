"""Config flow: location and system in the entry, one subentry per plane."""

from __future__ import annotations

from typing import Any

try:  # Home Assistant 2026.x
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    BATTERY_KEYS,
    CONF_ALBEDO,
    CONF_AZIMUTH,
    CONF_BACKUP_SOC_ENTITY,
    CONF_BAT_INTERVAL,
    CONF_BAT_LIMIT_ENTITY,
    CONF_BAT_POWER_ENTITY,
    CONF_BAT_POWER_INVERT,
    CONF_BAT_SOC_ENTITY,
    CONF_BAT_VOLTAGE_ENTITY,
    CONF_CALIBRATION_SENSOR,
    CONF_CAPACITY_KWH,
    CONF_CAR_ENTITY,
    CONF_CAR_METER_ENTITY,
    CONF_CAR_METER_SEPARATE,
    CONF_CAR_THRESHOLD_W,
    CONF_DISCHARGE_LIMIT_ENTITY,
    CONF_ENSEMBLE_MODELS,
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_INVERT,
    CONF_EXPORT_LIMIT_KW,
    CONF_EXTRA_LOADS,
    CONF_FC_SOURCE,
    CONF_FORECAST_DAYS,
    CONF_HOUSE_ENTITY,
    CONF_HOUSE_KW,
    CONF_HOUSE_SEPARATE,
    CONF_INVERTER_KW,
    CONF_KWP,
    CONF_LOAD_ENTITY,
    CONF_LOCATION,
    CONF_LOSSES,
    CONF_MAX_AC_KW,
    CONF_MAX_CHARGE_W,
    CONF_MAX_SOC_ENTITY,
    CONF_MIN_SOC_ENTITY,
    CONF_MIN_STEP_W,
    CONF_NAME,
    CONF_NOTIFY_RECOMMEND,
    CONF_PRICE,
    CONF_PRICE_ENTITY,
    CONF_PV_LIMIT_ENTITY,
    CONF_PV_POWER_ENTITY,
    CONF_RESERVE_HOURS,
    CONF_SAFETY_FACTOR,
    CONF_SHOW_PANEL,
    CONF_TEMP_COEFF,
    CONF_TILT,
    CONF_UPDATE_MINUTES,
    DEFAULT_ALBEDO,
    DEFAULT_AZIMUTH,
    DEFAULT_BAT_INTERVAL,
    DEFAULT_CAPACITY_KWH,
    DEFAULT_CAR_THRESHOLD_W,
    DEFAULT_ENSEMBLE_MODELS,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_HOUSE_KW,
    DEFAULT_KWP,
    DEFAULT_LOSSES,
    DEFAULT_MIN_STEP_W,
    DEFAULT_RESERVE_HOURS,
    DEFAULT_SAFETY_FACTOR,
    DEFAULT_TEMP_COEFF,
    DEFAULT_TILT,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
    ENSEMBLE_MODEL_OPTIONS,
    MAX_PLANES,
    MIN_UPDATE_MINUTES,
    NAME,
    SUBENTRY_TYPE_PLANE,
)
from .coordinator import OPTION_KEYS, entry_settings


def _number(
    minimum: float, maximum: float, step: float, unit: str | None = None
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


PLANE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): selector.TextSelector(),
        vol.Required(CONF_AZIMUTH): _number(0, 359, 1, "°"),
        vol.Required(CONF_TILT): _number(0, 90, 1, "°"),
        vol.Required(CONF_KWP): _number(0.05, 10000, 0.01, "kWp"),
    }
)

SYSTEM_FIELDS = {
    vol.Optional(CONF_INVERTER_KW): _number(0.1, 10000, 0.1, "kW"),
    vol.Optional(CONF_MAX_AC_KW): _number(0.1, 10000, 0.1, "kW"),
    vol.Required(CONF_LOSSES, default=DEFAULT_LOSSES): _number(0, 50, 0.5, "%"),
}


def _entity(
    domain: str | list[str], device_class: str | None = None, multiple: bool = False
) -> selector.EntitySelector:
    config = selector.EntitySelectorConfig(domain=domain, multiple=multiple)
    if device_class:
        config["device_class"] = device_class
    return selector.EntitySelector(config)


BATTERY_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_BAT_LIMIT_ENTITY): _entity("number"),
        vol.Optional(CONF_BAT_SOC_ENTITY): _entity("sensor", "battery"),
        vol.Optional(CONF_BAT_POWER_ENTITY): _entity("sensor", "power"),
        vol.Optional(CONF_BAT_POWER_INVERT): selector.BooleanSelector(),
        vol.Optional(CONF_BAT_VOLTAGE_ENTITY): _entity("sensor", "voltage"),
        vol.Optional(CONF_EXPORT_ENTITY): _entity("sensor", "power"),
        vol.Optional(CONF_EXPORT_INVERT): selector.BooleanSelector(),
        vol.Optional(CONF_CAR_ENTITY): _entity("sensor", "power"),
        vol.Optional(CONF_FC_SOURCE, default="internal"): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    "internal",
                    "solcast_solar",
                    "forecast_solar",
                    "open_meteo_solar_forecast",
                ],
                translation_key=CONF_FC_SOURCE,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(CONF_CAR_METER_SEPARATE, default=False): selector.BooleanSelector(),
        vol.Optional(CONF_CAR_METER_ENTITY): _entity("sensor", "power"),
        vol.Optional(CONF_EXTRA_LOADS): _entity("sensor", "power", multiple=True),
        vol.Optional(CONF_BACKUP_SOC_ENTITY): _entity(["number", "sensor", "input_number"]),
        vol.Optional(CONF_MIN_SOC_ENTITY): _entity(["number", "sensor", "input_number"]),
        vol.Optional(CONF_MAX_SOC_ENTITY): _entity(["number", "sensor", "input_number"]),
        vol.Optional(CONF_DISCHARGE_LIMIT_ENTITY): _entity("number"),
        vol.Optional(CONF_PV_LIMIT_ENTITY): _entity("number"),
        vol.Optional(CONF_HOUSE_SEPARATE, default=False): selector.BooleanSelector(),
        vol.Optional(CONF_HOUSE_ENTITY): _entity("sensor", "power"),
        vol.Optional(CONF_MAX_CHARGE_W): _number(0, 100000, 100, "W"),
        vol.Optional(CONF_CAPACITY_KWH): _number(0.5, 2000, 0.1, "kWh"),
        vol.Optional(CONF_HOUSE_KW): _number(0, 100, 0.1, "kW"),
        vol.Optional(CONF_SAFETY_FACTOR): _number(1, 5, 0.1),
        vol.Optional(CONF_RESERVE_HOURS): _number(0, 12, 0.5, "h"),
        vol.Optional(CONF_MIN_STEP_W): _number(0, 5000, 50, "W"),
        vol.Optional(CONF_CAR_THRESHOLD_W): _number(0, 22000, 50, "W"),
        vol.Optional(CONF_BAT_INTERVAL): _number(30, 900, 10, "s"),
        vol.Optional(CONF_SHOW_PANEL): selector.BooleanSelector(),
        vol.Optional(CONF_NOTIFY_RECOMMEND): selector.BooleanSelector(),
        vol.Optional(CONF_PV_POWER_ENTITY): _entity("sensor", "power"),
        vol.Optional(CONF_LOAD_ENTITY): _entity("sensor", "power"),
        vol.Optional(CONF_EXPORT_LIMIT_KW): _number(0, 10000, 0.1, "kW"),
        vol.Optional(CONF_PRICE_ENTITY): _entity(["input_number", "sensor", "number"]),
        vol.Optional(CONF_PRICE): _number(0, 100, 0.001),
    }
)

BATTERY_DEFAULTS = {
    CONF_CAPACITY_KWH: DEFAULT_CAPACITY_KWH,
    CONF_HOUSE_KW: DEFAULT_HOUSE_KW,
    CONF_SAFETY_FACTOR: DEFAULT_SAFETY_FACTOR,
    CONF_RESERVE_HOURS: DEFAULT_RESERVE_HOURS,
    CONF_MIN_STEP_W: DEFAULT_MIN_STEP_W,
    CONF_CAR_THRESHOLD_W: DEFAULT_CAR_THRESHOLD_W,
    CONF_BAT_INTERVAL: DEFAULT_BAT_INTERVAL,
    CONF_SHOW_PANEL: True,
    CONF_NOTIFY_RECOMMEND: True,
}


def _plane_title(data: dict[str, Any]) -> str:
    return (
        f"{data[CONF_NAME]} ({float(data[CONF_KWP]):g} kWp, "
        f"{int(data[CONF_AZIMUTH])}° / {int(data[CONF_TILT])}°)"
    )


def _plane_data(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_NAME: str(user_input[CONF_NAME]).strip() or "Plane",
        CONF_AZIMUTH: float(user_input[CONF_AZIMUTH]),
        CONF_TILT: float(user_input[CONF_TILT]),
        CONF_KWP: float(user_input[CONF_KWP]),
    }


def _system_data(user_input: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {CONF_LOSSES: float(user_input.get(CONF_LOSSES, DEFAULT_LOSSES))}
    for key in (CONF_INVERTER_KW, CONF_MAX_AC_KW):
        if user_input.get(key) not in (None, ""):
            out[key] = float(user_input[key])
    return out


def _location(user_input: dict[str, Any]) -> dict[str, float]:
    loc = user_input[CONF_LOCATION]
    return {CONF_LATITUDE: float(loc[CONF_LATITUDE]), CONF_LONGITUDE: float(loc[CONF_LONGITUDE])}


class SolarForecastFreeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial setup."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SolarForecastFreeOptionsFlow:
        """Return the options flow."""
        return SolarForecastFreeOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Planes are subentries."""
        return {SUBENTRY_TYPE_PLANE: PlaneSubentryFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Location, system limits and the first plane."""
        if user_input is not None:
            plane = _plane_data(user_input)
            return self.async_create_entry(
                title=str(user_input.get("title") or NAME).strip() or NAME,
                data={**_location(user_input), **_system_data(user_input)},
                subentries=[
                    {
                        "subentry_type": SUBENTRY_TYPE_PLANE,
                        "data": plane,
                        "title": _plane_title(plane),
                        "unique_id": None,
                    }
                ],
            )

        schema = vol.Schema(
            {
                vol.Required("title", default=NAME): selector.TextSelector(),
                vol.Required(CONF_LOCATION): selector.LocationSelector(
                    selector.LocationSelectorConfig(radius=False)
                ),
                **SYSTEM_FIELDS,
            }
        ).extend(PLANE_SCHEMA.schema)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {
                    CONF_LOCATION: {
                        CONF_LATITUDE: self.hass.config.latitude,
                        CONF_LONGITUDE: self.hass.config.longitude,
                    },
                    CONF_NAME: "South",
                    CONF_AZIMUTH: DEFAULT_AZIMUTH,
                    CONF_TILT: DEFAULT_TILT,
                    CONF_KWP: DEFAULT_KWP,
                },
            ),
        )


class SolarForecastFreeOptionsFlow(OptionsFlow):
    """Location, model and calibration settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose what to change."""
        return self.async_show_menu(step_id="init", menu_options=["forecast", "battery"])

    async def async_step_forecast(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Forecast settings."""
        current = entry_settings(self.config_entry)
        errors: dict[str, str] = {}
        if user_input is not None:
            data: dict[str, Any] = {
                **_location(user_input),
                **_system_data(user_input),
                CONF_TEMP_COEFF: float(user_input[CONF_TEMP_COEFF]),
                CONF_ALBEDO: float(user_input[CONF_ALBEDO]),
                CONF_ENSEMBLE_MODELS: list(user_input.get(CONF_ENSEMBLE_MODELS, [])),
                CONF_UPDATE_MINUTES: int(user_input[CONF_UPDATE_MINUTES]),
                CONF_FORECAST_DAYS: int(user_input[CONF_FORECAST_DAYS]),
            }
            if user_input.get(CONF_CALIBRATION_SENSOR):
                data[CONF_CALIBRATION_SENSOR] = user_input[CONF_CALIBRATION_SENSOR]
            for key in BATTERY_KEYS:
                if current.get(key) not in (None, ""):
                    data[key] = current[key]
            return self.async_create_entry(title="", data=data)

        schema = vol.Schema(
            {
                vol.Required(CONF_LOCATION): selector.LocationSelector(
                    selector.LocationSelectorConfig(radius=False)
                ),
                **SYSTEM_FIELDS,
                vol.Required(CONF_TEMP_COEFF): _number(-1, 0, 0.01, "%/°C"),
                vol.Required(CONF_ALBEDO): _number(0, 1, 0.01),
                vol.Optional(CONF_CALIBRATION_SENSOR): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class=["energy", "power"])
                ),
                vol.Optional(CONF_ENSEMBLE_MODELS): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(ENSEMBLE_MODEL_OPTIONS),
                        multiple=True,
                        translation_key=CONF_ENSEMBLE_MODELS,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                vol.Required(CONF_UPDATE_MINUTES): _number(MIN_UPDATE_MINUTES, 240, 5, "min"),
                vol.Required(CONF_FORECAST_DAYS): _number(2, 14, 1),
            }
        )
        suggested = {
            CONF_LOCATION: {
                CONF_LATITUDE: current[CONF_LATITUDE],
                CONF_LONGITUDE: current[CONF_LONGITUDE],
            },
            CONF_LOSSES: current.get(CONF_LOSSES, DEFAULT_LOSSES),
            CONF_TEMP_COEFF: current.get(CONF_TEMP_COEFF, DEFAULT_TEMP_COEFF),
            CONF_ALBEDO: current.get(CONF_ALBEDO, DEFAULT_ALBEDO),
            CONF_ENSEMBLE_MODELS: current.get(CONF_ENSEMBLE_MODELS, DEFAULT_ENSEMBLE_MODELS),
            CONF_UPDATE_MINUTES: current.get(CONF_UPDATE_MINUTES, DEFAULT_UPDATE_MINUTES),
            CONF_FORECAST_DAYS: current.get(CONF_FORECAST_DAYS, DEFAULT_FORECAST_DAYS),
        }
        for key in (CONF_INVERTER_KW, CONF_MAX_AC_KW, CONF_CALIBRATION_SENSOR):
            if current.get(key) not in (None, ""):
                suggested[key] = current[key]
        return self.async_show_form(
            step_id="forecast",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_battery(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Battery charge optimisation: entities and parameters."""
        current = {**entry_settings(self.config_entry), **getattr(self, "_found_new", {})}
        if user_input is not None and user_input.get("detect_again"):
            from .detect import detect_entities, merge_new  # noqa: PLC0415

            entered = {k: v for k, v in user_input.items() if k in BATTERY_KEYS}
            new, added = merge_new({**current, **entered}, detect_entities(self.hass)["found"])
            self._found_new = {**getattr(self, "_found_new", {}), **new}
            return self._battery_form({**current, **entered, **new}, added)
        if user_input is not None:
            data = {k: v for k, v in current.items() if k in OPTION_KEYS and k not in BATTERY_KEYS}
            in_form = {str(k) for k in BATTERY_SCHEMA.schema}
            for key in BATTERY_KEYS:
                value = user_input.get(key) if key in in_form else current.get(key)
                if value not in (None, "", []):
                    data[key] = value
            return self.async_create_entry(title="", data=data)
        detected: dict[str, Any] = {}
        if not current.get(CONF_BAT_LIMIT_ENTITY):
            # first time: pre-fill what was found in Home Assistant
            from .detect import detect_entities  # noqa: PLC0415

            detected = detect_entities(self.hass)["found"]
        return self._battery_form({**detected, **current}, None)

    def _battery_form(self, values: dict[str, Any], added: list[str] | None) -> ConfigFlowResult:
        """The battery form; `added` = what a new detection found (None = not run)."""
        if added is None:
            found = ""
        elif added:
            found = "\n\n🔍 " + ", ".join(added)
        else:
            found = "\n\n🔍 —"
        return self.async_show_form(
            step_id="battery",
            data_schema=self.add_suggested_values_to_schema(
                BATTERY_SCHEMA.extend(
                    {vol.Optional("detect_again", default=False): selector.BooleanSelector()}
                ),
                {
                    **BATTERY_DEFAULTS,
                    **{
                        k: v for k, v in values.items() if k in BATTERY_KEYS and v not in (None, "")
                    },
                },
            ),
            description_placeholders={"found": found},
        )


class PlaneSubentryFlow(ConfigSubentryFlow):
    """Add or edit a plane of panels."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add a plane."""
        entry = self._get_entry()
        if len(entry.get_subentries_of_type(SUBENTRY_TYPE_PLANE)) >= MAX_PLANES:
            return self.async_abort(reason="max_planes")
        if user_input is not None:
            plane = _plane_data(user_input)
            return self.async_create_entry(title=_plane_title(plane), data=plane)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                PLANE_SCHEMA,
                {CONF_AZIMUTH: DEFAULT_AZIMUTH, CONF_TILT: DEFAULT_TILT, CONF_KWP: DEFAULT_KWP},
            ),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Edit a plane."""
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            plane = _plane_data(user_input)
            return self.async_update_and_abort(
                self._get_entry(), subentry, data=plane, title=_plane_title(plane)
            )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(PLANE_SCHEMA, dict(subentry.data)),
        )
