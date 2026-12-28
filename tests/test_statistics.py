"""Calibration input from the recorder's long-term statistics."""

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from .conftest import LAT, LON, NOW
from .test_sensor import _setup


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Start the recorder before hass and the custom integrations."""
    return


@pytest.fixture(autouse=True)
async def bucharest(recorder_mock, hass):
    """The recorder must start before hass; then the usual location."""
    await hass.config.async_set_time_zone("Europe/Bucharest")
    hass.config.latitude = LAT
    hass.config.longitude = LON


@pytest.fixture(autouse=True)
def _frozen(freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOW)


async def test_actual_hours_from_statistics(hass: HomeAssistant, mock_api) -> None:
    """The calibration reads hourly production from long-term statistics."""
    from datetime import date

    from homeassistant.components.recorder.models import (
        StatisticData,
        StatisticMeanType,
        StatisticMetaData,
    )
    from homeassistant.components.recorder.statistics import async_import_statistics
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.components.recorder.common import (
        async_wait_recording_done,
    )

    entry = await _setup(hass, calibration_sensor="sensor.pv_energy")
    day = date(2026, 6, 20)
    start = dt_util.as_utc(dt_util.start_of_local_day(day))
    total = 0.0
    rows = []
    for h in range(24):
        total += 1.5 if 5 <= h <= 15 else 0.0
        rows.append(StatisticData(start=start + timedelta(hours=h), state=total, sum=total))
    async_import_statistics(
        hass,
        StatisticMetaData(
            has_sum=True,
            mean_type=StatisticMeanType.NONE,
            name="PV",
            source="recorder",
            statistic_id="sensor.pv_energy",
            unit_class="energy",
            unit_of_measurement="kWh",
        ),
        rows,
    )
    await async_wait_recording_done(hass)
    hours = await entry.runtime_data._actual_hours(day)
    assert sum(hours.values()) == pytest.approx(1.5 * 11, abs=0.01)
