"""The orientation guessed from clear-day production."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from custom_components.solar_forecast_free import orient
from custom_components.solar_forecast_free.solar import (
    Plane,
    SystemParams,
    solar_position,
    system_power,
)

LAT, LON = 45.0, 25.0
PARAMS = SystemParams(losses_pct=10, temp_coeff_pct=-0.37, albedo=0.2)


def _weather_block(
    days: int, cloudy: set[int] = frozenset(), patchy: set[int] = frozenset()
) -> dict:
    start = datetime(2026, 6, 1, tzinfo=UTC)
    t, ghi, dif, dni, temp, wind = [], [], [], [], [], []
    for h in range(days * 24):
        end = start + timedelta(hours=h + 1)
        mid = end - timedelta(minutes=30)
        zen, _ = solar_position(mid, LAT, LON)
        g = orient.clear_sky_ghi(zen)
        if (h // 24) in cloudy:
            g *= 0.3
        if (h // 24) in patchy and h % 24 in (8, 9, 10, 11):
            g *= 0.25  # clouds around noon (UTC)
        c = math.cos(math.radians(zen))
        d = 0.15 * g
        t.append(end.strftime("%Y-%m-%dT%H:%M"))
        ghi.append(g)
        dif.append(d)
        dni.append((g - d) / c if c > 0.05 else 0.0)
        temp.append(20.0)
        wind.append(2.0)
    return {
        "hourly": {
            "time": t,
            "shortwave_radiation": ghi,
            "diffuse_radiation": dif,
            "direct_normal_irradiance": dni,
            "temperature_2m": temp,
            "wind_speed_10m": wind,
        }
    }


def _measured(weather: dict, planes: list[Plane]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for key, (w, mid, _cs) in weather.items():
        out.setdefault(key[:10], {})[key] = system_power(planes, PARAMS, w, mid, LAT, LON)
    return out


def test_finds_the_real_orientation() -> None:
    weather = orient.weather_hours(_weather_block(5), LAT, LON)
    actual = _measured(weather, [Plane(azimuth=250, tilt=20, kwp=8)])
    res = orient.fit(
        [{"azimuth": 180, "tilt": 35, "kwp": 8, "name": "Roof"}],
        PARAMS,
        LAT,
        LON,
        weather,
        actual,
        None,
    )
    assert len(res["days"]) >= 3
    p = res["planes"][0]
    assert abs(p["azimuth"] - 250) <= 10
    assert abs(p["tilt"] - 20) <= 10
    assert res["worth"] is True


def test_nothing_to_suggest_when_already_right() -> None:
    weather = orient.weather_hours(_weather_block(5), LAT, LON)
    actual = _measured(weather, [Plane(azimuth=180, tilt=30, kwp=5)])
    res = orient.fit(
        [{"azimuth": 180, "tilt": 30, "kwp": 5}], PARAMS, LAT, LON, weather, actual, None
    )
    assert res["worth"] is False


def test_cloudy_days_are_left_out() -> None:
    weather = orient.weather_hours(_weather_block(5, cloudy={0, 1, 2}), LAT, LON)
    actual = _measured(weather, [Plane(azimuth=250, tilt=20, kwp=8)])
    res = orient.fit(
        [{"azimuth": 180, "tilt": 35, "kwp": 8}], PARAMS, LAT, LON, weather, actual, None
    )
    assert len(res["days"]) <= 2
    assert res["worth"] is False and res["reason"] == "few_clear_days"


async def test_string_sensors_enabled_and_paired(hass) -> None:
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.solar_forecast_free import strings

    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    for n in (1, 2):
        for kind in ("voltage", "current"):
            reg.async_get_or_create(
                "sensor",
                "huawei_solar",
                f"pv{n}{kind}",
                suggested_object_id=f"inverter_pv_{n}_{kind}",
                config_entry=entry,
                disabled_by=er.RegistryEntryDisabler.INTEGRATION,
            )
    done = await strings.async_enable_string_entities(hass)
    assert len(done) == 4
    assert reg.async_get("sensor.inverter_pv_1_voltage").disabled_by is None
    for n in (1, 2):
        hass.states.async_set(
            f"sensor.inverter_pv_{n}_voltage", "600", {"unit_of_measurement": "V"}
        )
        hass.states.async_set(f"sensor.inverter_pv_{n}_current", "2", {"unit_of_measurement": "A"})
    found = strings.string_entities(hass)
    assert [(s["index"], s["voltage"], s["current"]) for s in found] == [
        (1, "sensor.inverter_pv_1_voltage", "sensor.inverter_pv_1_current"),
        (2, "sensor.inverter_pv_2_voltage", "sensor.inverter_pv_2_current"),
    ]
    assert await strings.async_enable_string_entities(hass) == []


def test_partly_cloudy_days_count() -> None:
    weather = orient.weather_hours(_weather_block(5, patchy={0, 1, 2, 3}), LAT, LON)
    actual = _measured(weather, [Plane(azimuth=250, tilt=20, kwp=8)])
    res = orient.fit(
        [{"azimuth": 180, "tilt": 35, "kwp": 8}], PARAMS, LAT, LON, weather, actual, None
    )
    assert len(res["clear_days"]) == 1 and len(res["partly_clear_days"]) == 4
    assert res["worth"] is True
    assert abs(res["planes"][0]["azimuth"] - 250) <= 10


def test_morning_shade_is_left_out() -> None:
    weather = orient.weather_hours(_weather_block(6), LAT, LON)
    actual = _measured(weather, [Plane(azimuth=180, tilt=30, kwp=6)])
    for hours in actual.values():
        for k in hours:
            if k[11:13] in ("05", "06"):  # 08–10 local: a tree in front
                hours[k] *= 0.35
    res = orient.fit(
        [{"azimuth": 180, "tilt": 30, "kwp": 6}], PARAMS, LAT, LON, weather, actual, None
    )
    assert set(res["shaded_hours"]) >= {"05", "06"}
    assert abs(res["planes"][0]["azimuth"] - 180) <= 10
    assert res["worth"] is False


def test_weeks_with_a_wrong_clock_are_left_out() -> None:
    """Weeks recorded with the production hours shifted would turn a west face north."""
    weather = orient.weather_hours(_weather_block(70), LAT, LON)
    actual = _measured(weather, [Plane(azimuth=270, tilt=30, kwp=6)])
    days = sorted(actual)
    wrong = set(days[:21])  # the first three weeks: clock 2.5 h off
    for d in wrong:
        shifted = {}
        for k, v in actual[d].items():
            t = datetime.fromisoformat(k) + timedelta(hours=2, minutes=30)
            shifted[t.isoformat()] = v
        actual[d] = shifted
    bad = orient.shifted_days(actual)
    assert wrong <= bad and len(bad - wrong) <= 7  # at most the week the change falls in
    kept = {d: h for d, h in actual.items() if d not in bad}
    res = orient.fit(
        [{"azimuth": 180, "tilt": 30, "kwp": 6, "name": "Roof"}],
        PARAMS,
        LAT,
        LON,
        weather,
        kept,
        None,
    )
    assert abs(res["planes"][0]["azimuth"] - 270) <= 10


def test_a_normal_year_keeps_every_week() -> None:
    weather = orient.weather_hours(_weather_block(35), LAT, LON)
    actual = _measured(weather, [Plane(azimuth=200, tilt=30, kwp=6)])
    assert orient.shifted_days(actual) == set()
