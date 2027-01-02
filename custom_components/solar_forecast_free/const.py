"""Constants for the Dynamic Battery integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "solar_forecast_free"
NAME: Final = "Dynamic Battery"
ATTRIBUTION: Final = "Weather data by Open-Meteo.com (CC BY 4.0)"

SUBENTRY_TYPE_PLANE: Final = "plane"
MAX_PLANES: Final = 8

# Entry data / options
CONF_LOCATION: Final = "location"
CONF_LOSSES: Final = "losses"
CONF_INVERTER_KW: Final = "inverter_kw"
CONF_MAX_AC_KW: Final = "max_ac_kw"
CONF_TEMP_COEFF: Final = "temp_coeff"
CONF_ALBEDO: Final = "albedo"
CONF_ENSEMBLE_MODELS: Final = "ensemble_models"
CONF_CALIBRATION_SENSOR: Final = "calibration_sensor"
CONF_UPDATE_MINUTES: Final = "update_minutes"
CONF_FORECAST_DAYS: Final = "forecast_days"

# Plane (subentry) data
CONF_NAME: Final = "name"
CONF_AZIMUTH: Final = "azimuth"
CONF_TILT: Final = "tilt"
CONF_KWP: Final = "kwp"

DEFAULT_LOSSES: Final = 10.0  # percent: wiring, inverter, soiling, mismatch
DEFAULT_TEMP_COEFF: Final = -0.37  # %/°C (typical mono c-Si)
DEFAULT_ALBEDO: Final = 0.2
DEFAULT_AZIMUTH: Final = 180  # compass degrees, 180 = south
DEFAULT_TILT: Final = 30
DEFAULT_KWP: Final = 5.0
DEFAULT_UPDATE_MINUTES: Final = 30
MIN_UPDATE_MINUTES: Final = 15
DEFAULT_FORECAST_DAYS: Final = 7

ENSEMBLE_MODEL_OPTIONS: Final = (
    "icon_seamless",
    "ecmwf_ifs025",
    "gfs_seamless",
    "gem_global",
)
DEFAULT_ENSEMBLE_MODELS: Final = ["icon_seamless", "ecmwf_ifs025"]

# API
FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"
ENSEMBLE_URL: Final = "https://ensemble-api.open-meteo.com/v1/ensemble"
# Past weather for any range of dates (the forecasts as they were issued), for the orientation
HISTORICAL_URL: Final = "https://historical-forecast-api.open-meteo.com/v1/forecast"
ORIENT_DAYS: Final = 365  # history used to find the orientation (clear days all year)
ORIENT_FALLBACK_DAYS: Final = 92  # when the archive does not answer: the forecast API's past days
API_VARIABLES: Final = (
    "shortwave_radiation",
    "diffuse_radiation",
    "direct_normal_irradiance",
    "temperature_2m",
    "wind_speed_10m",
)
REQUEST_TIMEOUT: Final = 30
RETRY_ATTEMPTS: Final = 3
RETRY_BASE_DELAY: Final = 5  # seconds, doubled on each retry
ENSEMBLE_INTERVAL: Final = timedelta(hours=2)
# Even a manual refresh never calls the API more often than this.
MIN_API_INTERVAL: Final = timedelta(minutes=10)
# Cached data is used after an API failure while it still covers the next hours.
CACHE_MAX_AGE: Final = timedelta(hours=36)
# After a 429 answer we wait at least this long (or Retry-After, if longer).
RATE_LIMIT_BACKOFF: Final = timedelta(minutes=60)

# Fallback spread when no ensemble data covers a period.
FALLBACK_P10: Final = 0.7
FALLBACK_P90: Final = 1.15

# Calibration
CALIBRATION_DAYS: Final = 14
CALIBRATION_MIN_DAYS: Final = 3
CALIBRATION_MIN: Final = 0.5
CALIBRATION_MAX: Final = 1.5

STORAGE_VERSION: Final = 1

SERVICE_UPDATE: Final = "update_forecast"

# Battery charge optimisation (all optional; enabled when a charge limit entity is set)
CONF_BAT_LIMIT_ENTITY: Final = "charge_limit_entity"
CONF_BAT_SOC_ENTITY: Final = "battery_soc_entity"
CONF_BAT_POWER_ENTITY: Final = "battery_power_entity"
CONF_BAT_POWER_INVERT: Final = "battery_power_invert"
CONF_EXPORT_ENTITY: Final = "grid_export_entity"
CONF_EXPORT_INVERT: Final = "grid_export_invert"
CONF_CAR_ENTITY: Final = "car_charger_entity"
CONF_PV_POWER_ENTITY: Final = "pv_power_entity"
CONF_LOAD_ENTITY: Final = "house_load_entity"
CONF_EXPORT_LIMIT_KW: Final = "export_limit_kw"
CONF_PRICE_ENTITY: Final = "price_entity"
CONF_PRICE: Final = "price"
CONF_MAX_CHARGE_W: Final = "max_charge_w"
CONF_CAPACITY_KWH: Final = "capacity_kwh"
CONF_HOUSE_KW: Final = "house_kw"
CONF_SAFETY_FACTOR: Final = "safety_factor"
CONF_RESERVE_HOURS: Final = "reserve_hours"
CONF_MIN_STEP_W: Final = "min_step_w"
CONF_CAR_THRESHOLD_W: Final = "car_threshold_w"
CONF_BAT_INTERVAL: Final = "battery_interval_s"
CONF_SHOW_PANEL: Final = "show_panel"
CONF_NOTIFY_RECOMMEND: Final = "notify_recommendation"
CONF_EXTRA_LOADS: Final = "extra_load_entities"
CONF_BACKUP_SOC_ENTITY: Final = "backup_soc_entity"
CONF_MIN_SOC_ENTITY: Final = "min_soc_entity"
CONF_MAX_SOC_ENTITY: Final = "max_soc_entity"
CONF_DISCHARGE_LIMIT_ENTITY: Final = "discharge_limit_entity"
CONF_PV_LIMIT_ENTITY: Final = "pv_limit_entity"
CONF_HOUSE_ENTITY: Final = "house_meter_entity"
CONF_HOUSE_SEPARATE: Final = "house_meter_separate"
CONF_CAR_METER_SEPARATE: Final = "car_meter_separate"
CONF_CAR_METER_ENTITY: Final = "car_meter_entity"
CONF_FC_SOURCE: Final = "forecast_source"
CONF_APPROVE_NOTIFY: Final = "approve_notify"
CONF_BAT_VOLTAGE_ENTITY: Final = "battery_voltage_entity"  # for charge limits in A
CONF_EXTRA_BATTERIES: Final = (
    "extra_batteries"  # [{limit, soc, power, invert, capacity_kwh, discharge}]
)

CONF_PV_ENERGY_ENTITY: Final = "pv_energy_entity"  # today's yield of the (first) inverter
CONF_EXTRA_INVERTERS: Final = "extra_inverters"  # [{pv, energy, name}] the other inverters

# Night discharge into the grid before a day whose production would be cut
CONF_NIGHT_DISCHARGE: Final = "night_discharge"
CONF_NIGHT_START_H: Final = "night_discharge_start_hour"
CONF_NIGHT_RESERVE: Final = "night_discharge_reserve_soc"
CONF_NIGHT_POWER_W: Final = "night_discharge_power_w"
CONF_NIGHT_METHOD: Final = "night_discharge_method"  # auto | huawei | script
CONF_NIGHT_SCRIPT_START: Final = "night_discharge_script_start"
CONF_NIGHT_SCRIPT_STOP: Final = "night_discharge_script_stop"
DEFAULT_NIGHT_START_H: Final = 22

# AC overvoltage guard: lower the feed-in before the inverter trips
CONF_VOLT_MODE: Final = "voltage_guard"  # off | auto | manual
CONF_GRID_VOLTAGE_ENTITIES: Final = "grid_voltage_entities"
CONF_FEED_LIMIT_ENTITY: Final = "feed_limit_entity"
CONF_INVERTER_STATUS_ENTITIES: Final = "inverter_status_entities"
CONF_VOLT_TRIP: Final = "voltage_trip_v"  # empty = learned (253 V until then)
CONF_VOLT_MARGIN: Final = "voltage_margin_v"
CONF_REACTIVE_ENTITY: Final = "reactive_power_entity"
CONF_VOLT_CURVE_AUTO: Final = "voltage_curve_auto"
DEFAULT_NIGHT_RESERVE: Final = 20.0

DEFAULT_CAPACITY_KWH: Final = 20.0
DEFAULT_HOUSE_KW: Final = 0.8
DEFAULT_SAFETY_FACTOR: Final = 1.5
DEFAULT_RESERVE_HOURS: Final = 2.5
DEFAULT_MIN_STEP_W: Final = 300
DEFAULT_CAR_THRESHOLD_W: Final = 300
DEFAULT_EXPORT_THRESHOLD_W: Final = 5000
DEFAULT_FORECAST_THRESHOLD_KWH: Final = 40
DEFAULT_BAT_INTERVAL: Final = 120

BATTERY_KEYS: Final = (
    CONF_BAT_LIMIT_ENTITY,
    CONF_BAT_SOC_ENTITY,
    CONF_BAT_POWER_ENTITY,
    CONF_BAT_POWER_INVERT,
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_INVERT,
    CONF_CAR_ENTITY,
    CONF_PV_POWER_ENTITY,
    CONF_LOAD_ENTITY,
    CONF_EXPORT_LIMIT_KW,
    CONF_PRICE_ENTITY,
    CONF_PRICE,
    CONF_MAX_CHARGE_W,
    CONF_CAPACITY_KWH,
    CONF_HOUSE_KW,
    CONF_SAFETY_FACTOR,
    CONF_RESERVE_HOURS,
    CONF_MIN_STEP_W,
    CONF_CAR_THRESHOLD_W,
    CONF_BAT_INTERVAL,
    CONF_SHOW_PANEL,
    CONF_NOTIFY_RECOMMEND,
    CONF_EXTRA_LOADS,
    CONF_BACKUP_SOC_ENTITY,
    CONF_MIN_SOC_ENTITY,
    CONF_MAX_SOC_ENTITY,
    CONF_DISCHARGE_LIMIT_ENTITY,
    CONF_PV_LIMIT_ENTITY,
    CONF_HOUSE_ENTITY,
    CONF_HOUSE_SEPARATE,
    CONF_CAR_METER_SEPARATE,
    CONF_CAR_METER_ENTITY,
    CONF_FC_SOURCE,
    CONF_APPROVE_NOTIFY,
    CONF_EXTRA_BATTERIES,
    CONF_BAT_VOLTAGE_ENTITY,
    CONF_PV_ENERGY_ENTITY,
    CONF_EXTRA_INVERTERS,
    CONF_NIGHT_DISCHARGE,
    CONF_NIGHT_START_H,
    CONF_NIGHT_RESERVE,
    CONF_NIGHT_POWER_W,
    CONF_NIGHT_METHOD,
    CONF_NIGHT_SCRIPT_START,
    CONF_NIGHT_SCRIPT_STOP,
    CONF_VOLT_MODE,
    CONF_GRID_VOLTAGE_ENTITIES,
    CONF_FEED_LIMIT_ENTITY,
    CONF_INVERTER_STATUS_ENTITIES,
    CONF_VOLT_TRIP,
    CONF_VOLT_MARGIN,
    CONF_REACTIVE_ENTITY,
    CONF_VOLT_CURVE_AUTO,
)

PANEL_URL: Final = "optimizare-baterie"
STATIC_URL: Final = "/solar_forecast_free_static"
