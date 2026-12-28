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
    CONF_ALBEDO,
    CONF_AZIMUTH,
    CONF_CALIBRATION_SENSOR,
    CONF_ENSEMBLE_MODELS,
    CONF_FORECAST_DAYS,
    CONF_INVERTER_KW,
    CONF_KWP,
    CONF_LOCATION,
    CONF_LOSSES,
    CONF_MAX_AC_KW,
    CONF_NAME,
    CONF_TEMP_COEFF,
    CONF_TILT,
    CONF_UPDATE_MINUTES,
    DEFAULT_ALBEDO,
    DEFAULT_AZIMUTH,
    DEFAULT_ENSEMBLE_MODELS,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_KWP,
    DEFAULT_LOSSES,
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
from .coordinator import entry_settings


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
        """Manage the options."""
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
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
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
