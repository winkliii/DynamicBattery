"""Shared fixtures: synthetic Open-Meteo answers."""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from custom_components.solar_forecast_free.const import (
    CONF_AZIMUTH,
    CONF_INVERTER_KW,
    CONF_KWP,
    CONF_LOSSES,
    CONF_NAME,
    CONF_TILT,
    DOMAIN,
    ENSEMBLE_URL,
    FORECAST_URL,
    SUBENTRY_TYPE_PLANE,
)
from custom_components.solar_forecast_free.solar import solar_position

LAT, LON = 44.43, 26.10
NOW = datetime(2026, 6, 21, 7, 0, tzinfo=UTC)  # 10:00 in Bucharest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in every test."""
    return


@pytest.fixture(autouse=True)
async def bucharest(hass):
    """Use a real location / time zone."""
    await hass.config.async_set_time_zone("Europe/Bucharest")
    hass.config.latitude = LAT
    hass.config.longitude = LON


def clear_sky(when: datetime, scale: float = 1.0) -> tuple[float, float, float]:
    """Simple clear-sky irradiance (GHI, DHI, DNI)."""
    zen, _ = solar_position(when, LAT, LON)
    cz = math.cos(math.radians(zen))
    if cz <= 0:
        return 0.0, 0.0, 0.0
    dni = 900 * math.exp(-0.15 / max(cz, 0.05)) * scale
    dhi = 90 * cz**0.5 + (1 - scale) * 150 * cz
    return dni * cz + dhi, dhi, dni


def forecast_answer(start: datetime, days: int = 8, scale: float = 1.0) -> dict[str, Any]:
    """A minutely_15 answer as Open-Meteo sends it (timezone=UTC)."""
    block: dict[str, list] = {
        k: []
        for k in (
            "time",
            "shortwave_radiation",
            "diffuse_radiation",
            "direct_normal_irradiance",
            "temperature_2m",
            "wind_speed_10m",
        )
    }
    t = start.replace(hour=0, minute=0, second=0, microsecond=0)
    for i in range(days * 96):
        end = t + timedelta(minutes=15 * (i + 1))
        ghi, dhi, dni = clear_sky(end - timedelta(minutes=7.5), scale)
        block["time"].append(end.strftime("%Y-%m-%dT%H:%M"))
        block["shortwave_radiation"].append(round(ghi, 1))
        block["diffuse_radiation"].append(round(dhi, 1))
        block["direct_normal_irradiance"].append(round(dni, 1))
        block["temperature_2m"].append(22.0)
        block["wind_speed_10m"].append(2.0)
    return {"latitude": LAT, "longitude": LON, "minutely_15": block}


def ensemble_answer(start: datetime, days: int = 7, members: int = 9) -> dict[str, Any]:
    """An hourly ensemble answer with members between 40 % and 110 % sun."""
    block: dict[str, list] = {"time": []}
    t = start.replace(hour=0, minute=0, second=0, microsecond=0)
    scales = [0.4 + 0.7 * m / (members - 1) for m in range(members)]
    for i in range(days * 24):
        end = t + timedelta(hours=i + 1)
        block["time"].append(end.strftime("%Y-%m-%dT%H:%M"))
        for m, scale in enumerate(scales):
            suffix = "" if m == 0 else f"_member{m:02d}"
            ghi, dhi, dni = clear_sky(end - timedelta(minutes=30), scale)
            for key, value in (
                ("shortwave_radiation", ghi),
                ("diffuse_radiation", dhi),
                ("direct_normal_irradiance", dni),
                ("temperature_2m", 22.0),
                ("wind_speed_10m", 2.0),
            ):
                block.setdefault(key + suffix, []).append(round(value, 1))
    return {"latitude": LAT, "longitude": LON, "hourly": block}


@pytest.fixture
def mock_api(aioclient_mock):
    """Register both Open-Meteo endpoints."""
    start = NOW - timedelta(days=1)
    aioclient_mock.get(re.compile(re.escape(FORECAST_URL) + ".*"), json=forecast_answer(start))
    aioclient_mock.get(re.compile(re.escape(ENSEMBLE_URL) + ".*"), json=ensemble_answer(start))
    return aioclient_mock


def entry_kwargs(**data: Any) -> dict[str, Any]:
    """Arguments for MockConfigEntry with one plane."""
    from homeassistant.config_entries import ConfigSubentryData

    return {
        "domain": DOMAIN,
        "title": "PV",
        "data": {
            "latitude": LAT,
            "longitude": LON,
            CONF_LOSSES: 10.0,
            CONF_INVERTER_KW: 8.8,
            **data,
        },
        "subentries_data": [
            ConfigSubentryData(
                subentry_type=SUBENTRY_TYPE_PLANE,
                title="South",
                unique_id=None,
                data={CONF_NAME: "South", CONF_AZIMUTH: 180.0, CONF_TILT: 30.0, CONF_KWP: 6.0},
            ),
            ConfigSubentryData(
                subentry_type=SUBENTRY_TYPE_PLANE,
                title="West",
                unique_id=None,
                data={CONF_NAME: "West", CONF_AZIMUTH: 270.0, CONF_TILT: 20.0, CONF_KWP: 4.0},
            ),
        ],
    }
