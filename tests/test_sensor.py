"""Setup, sensors, Energy dashboard, cache and calibration."""

import re
from datetime import timedelta
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.solar_forecast_free.const import DOMAIN, ENSEMBLE_URL, FORECAST_URL
from custom_components.solar_forecast_free.coordinator import SolarForecastCoordinator
from custom_components.solar_forecast_free.energy import async_get_solar_forecast

from .conftest import NOW, ensemble_answer, entry_kwargs, forecast_answer


async def _setup(hass: HomeAssistant, **data) -> MockConfigEntry:
    entry = MockConfigEntry(**entry_kwargs(**data))
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _eid(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    reg = er.async_get(hass)
    eid = reg.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
    assert eid, key
    return eid


@pytest.fixture(autouse=True)
def _frozen(freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOW)


async def test_sensors_like_solcast(hass: HomeAssistant, mock_api) -> None:
    entry = await _setup(hass, inverter_kw=6.0)
    assert entry.state is ConfigEntryState.LOADED

    today = hass.states.get(_eid(hass, entry, "forecast_today"))
    assert today.attributes["unit_of_measurement"] == "kWh"
    value = float(today.state)
    attrs = today.attributes
    assert attrs["estimate"] == pytest.approx(value, abs=0.01)
    assert attrs["estimate10"] < attrs["estimate"] < attrs["estimate90"]
    assert len(attrs["detailedForecast"]) == 48
    first = attrs["detailedForecast"][0]
    assert set(first) == {"period_start", "pv_estimate", "pv_estimate10", "pv_estimate90"}
    assert first["period_start"].hour == 0  # local midnight
    assert len(attrs["detailedHourly"]) == 24

    remaining = hass.states.get(_eid(hass, entry, "forecast_remaining_today"))
    assert 0 < float(remaining.state) < value
    assert remaining.attributes["estimate10"] <= float(remaining.state)
    assert remaining.attributes["estimate90"] >= float(remaining.state)

    tomorrow = hass.states.get(_eid(hass, entry, "forecast_tomorrow"))
    assert float(tomorrow.state) > 40

    power = hass.states.get(_eid(hass, entry, "power_now"))
    assert power.attributes["unit_of_measurement"] == "W"
    assert 3000 < float(power.state) <= 6000

    peak = hass.states.get(_eid(hass, entry, "peak_forecast_today"))
    assert float(peak.state) == pytest.approx(6000)  # clipped at the inverter
    assert hass.states.get(_eid(hass, entry, "peak_time_today")).state.startswith("2026-06-21T")
    assert float(hass.states.get(_eid(hass, entry, "forecast_this_hour")).state) > 2000
    assert hass.states.get(_eid(hass, entry, "calibration_factor")).state == "1.0"

    # Day 3+ exist but are disabled by default, like extra Solcast days.
    reg = er.async_get(hass)
    day3 = reg.async_get(_eid(hass, entry, "forecast_day_3"))
    assert day3.disabled_by is not None


async def test_energy_dashboard(hass: HomeAssistant, mock_api) -> None:
    entry = await _setup(hass)
    result = await async_get_solar_forecast(hass, entry.entry_id)
    hours = result["wh_hours"]
    assert len(hours) >= 24 * 7
    assert max(hours.values()) <= 8800
    assert await async_get_solar_forecast(hass, "nope") is None


async def test_one_call_per_endpoint_and_cache(
    hass: HomeAssistant, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _setup(hass)
    # one forecast call + the second weather model + one per ensemble model
    assert mock_api.call_count == 4
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_api.call_count == 4  # interval not reached yet

    freezer.tick(timedelta(minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_api.call_count == 6  # the deterministic forecast + the second model
    assert entry.runtime_data.second_energy(NOW, NOW + timedelta(days=1)) is not None

    # Service: still respects the minimum interval
    await hass.services.async_call(DOMAIN, "update_forecast", blocking=True)
    assert mock_api.call_count == 6
    assert entry.state is ConfigEntryState.LOADED


async def test_failure_keeps_cached_forecast(
    hass: HomeAssistant, aioclient_mock, freezer: FrozenDateTimeFactory
) -> None:
    start = NOW - timedelta(days=1)
    aioclient_mock.get(re.compile(re.escape(FORECAST_URL) + ".*"), json=forecast_answer(start))
    aioclient_mock.get(re.compile(re.escape(ENSEMBLE_URL) + ".*"), json=ensemble_answer(start))
    entry = await _setup(hass)
    eid = _eid(hass, entry, "forecast_today")
    before = hass.states.get(eid).state

    aioclient_mock.clear_requests()
    aioclient_mock.get(re.compile(re.escape(FORECAST_URL) + ".*"), status=503)
    aioclient_mock.get(re.compile(re.escape(ENSEMBLE_URL) + ".*"), status=503)
    with patch("custom_components.solar_forecast_free.api.asyncio.sleep", return_value=None):
        freezer.tick(timedelta(minutes=40))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    state = hass.states.get(eid)
    assert state.state == before  # cached data still used
    assert aioclient_mock.call_count == 3  # retried 3 times
    assert entry.runtime_data.last_error == "HTTP 503"


async def test_rate_limit_backs_off(
    hass: HomeAssistant, aioclient_mock, freezer: FrozenDateTimeFactory
) -> None:
    start = NOW - timedelta(days=1)
    aioclient_mock.get(re.compile(re.escape(FORECAST_URL) + ".*"), json=forecast_answer(start))
    aioclient_mock.get(re.compile(re.escape(ENSEMBLE_URL) + ".*"), json=ensemble_answer(start))
    entry = await _setup(hass)

    aioclient_mock.clear_requests()
    aioclient_mock.get(re.compile(re.escape(FORECAST_URL) + ".*"), status=429)
    freezer.tick(timedelta(minutes=35))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1  # 429 is not retried
    freezer.tick(timedelta(minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1  # still backing off
    assert "Rate limited" in entry.runtime_data.last_error


async def test_no_data_at_all_retries_setup(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        re.compile(re.escape(FORECAST_URL) + ".*"), status=400, json={"reason": "bad"}
    )
    entry = MockConfigEntry(**entry_kwargs())
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_calibration_from_real_production(
    hass: HomeAssistant, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _setup(hass, calibration_sensor="sensor.pv_energy")
    coord: SolarForecastCoordinator = entry.runtime_data
    hist = coord._cache["hist"]
    assert len(hist) == 24

    async def fake_actual(self, day):
        return {k: v * 0.8 for k, v in self._cache["hist"].items()}

    with patch.object(SolarForecastCoordinator, "_actual_hours", fake_actual):
        for _ in range(4):
            freezer.tick(timedelta(days=1))
            async_fire_time_changed(hass)
            await hass.async_block_till_done()
    assert coord.factor == pytest.approx(0.8, abs=0.01)
    state = hass.states.get(_eid(hass, entry, "calibration_factor"))
    assert float(state.state) == pytest.approx(0.8, abs=0.01)
    assert len(state.attributes["daily_ratios"]) >= 3


async def test_unload(hass: HomeAssistant, mock_api) -> None:
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
