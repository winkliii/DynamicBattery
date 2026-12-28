"""Constants for the Solar Forecast Free integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "solar_forecast_free"
NAME: Final = "Solar Forecast Free"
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
