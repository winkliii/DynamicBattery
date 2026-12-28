"""Physics and forecast math, without Home Assistant."""

import math
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.solar_forecast_free.coordinator import calibration_ratio
from custom_components.solar_forecast_free.forecast import (
    build_forecast,
    deterministic_raw,
    ensemble_percentiles,
)
from custom_components.solar_forecast_free.solar import (
    Plane,
    SystemParams,
    Weather,
    cell_temperature,
    clip,
    extraterrestrial_normal,
    iam_beam,
    iam_diffuse,
    percentile,
    plane_irradiance,
    solar_position,
    system_power,
)

from .conftest import LAT, LON, NOW, ensemble_answer, forecast_answer


def test_solar_noon_bucharest_summer_solstice() -> None:
    """Zenith at solar noon = latitude - declination, sun in the south."""
    best = min(
        (
            solar_position(
                datetime(2026, 6, 21, 9, 0, tzinfo=UTC) + timedelta(minutes=m), LAT, LON
            ),
            m,
        )
        for m in range(0, 120)
    )
    (zenith, azimuth), minute = best
    assert zenith == pytest.approx(LAT - 23.44, abs=0.2)
    assert azimuth == pytest.approx(180, abs=3)
    # Solar noon in Bucharest ≈ 12:00 - 26.1°/15 h - EoT ≈ 10:17 UTC
    assert 70 <= minute <= 85


def test_sun_rises_in_the_east_and_sets_in_the_west() -> None:
    _, morning = solar_position(datetime(2026, 3, 20, 5, 0, tzinfo=UTC), LAT, LON)
    _, evening = solar_position(datetime(2026, 3, 20, 15, 30, tzinfo=UTC), LAT, LON)
    assert 70 < morning < 110
    assert 250 < evening < 290


def test_flat_plane_gets_the_global_irradiance() -> None:
    when = datetime(2026, 6, 21, 10, 0, tzinfo=UTC)
    zen, az = solar_position(when, LAT, LON)
    w = Weather(ghi=800, dhi=150, dni=0, temp=20, wind=1)
    poa, eff = plane_irradiance(Plane(180, 0, 1), w, zen, az, extraterrestrial_normal(when), 0.2)
    assert poa == pytest.approx(800, rel=1e-6)
    assert eff < poa


def test_south_beats_north_in_winter() -> None:
    when = datetime(2026, 12, 21, 10, 15, tzinfo=UTC)
    zen, az = solar_position(when, LAT, LON)
    w = Weather(ghi=350, dhi=80, dni=0, temp=0, wind=1)
    ext = extraterrestrial_normal(when)
    south, _ = plane_irradiance(Plane(180, 60, 1), w, zen, az, ext, 0.2)
    north, _ = plane_irradiance(Plane(0, 60, 1), w, zen, az, ext, 0.2)
    assert south > 2 * north


def test_iam_and_temperature() -> None:
    assert iam_beam(1.0) == pytest.approx(1.0)
    assert iam_beam(0.0) == 0.0
    assert iam_beam(math.cos(math.radians(80))) < iam_beam(math.cos(math.radians(40))) < 1
    sky, gnd = iam_diffuse(30)
    assert 0.85 < sky < 1 and 0.5 < gnd < sky
    assert cell_temperature(1000, 25, 1) > 50
    assert cell_temperature(1000, 25, 10) < cell_temperature(1000, 25, 1)


def test_hot_panels_produce_less() -> None:
    when = datetime(2026, 6, 21, 10, 0, tzinfo=UTC)
    plane = [Plane(180, 30, 10)]
    p = SystemParams(losses_pct=0)
    cold = system_power(plane, p, Weather(900, 120, 0, 0, 2), when, LAT, LON)
    hot = system_power(plane, p, Weather(900, 120, 0, 35, 2), when, LAT, LON)
    assert 8 < cold < 11
    assert hot < cold * 0.9


def test_losses_and_clipping() -> None:
    when = datetime(2026, 6, 21, 10, 0, tzinfo=UTC)
    plane = [Plane(180, 30, 10)]
    w = Weather(900, 120, 0, 15, 2)
    full = system_power(plane, SystemParams(losses_pct=0), w, when, LAT, LON)
    lossy = system_power(plane, SystemParams(losses_pct=10), w, when, LAT, LON)
    assert lossy == pytest.approx(full * 0.9)
    assert clip(9.5, 8.8) == 8.8
    assert clip(5.0, 8.8) == 5.0
    assert clip(9.5, None) == 9.5
    assert system_power(plane, SystemParams(), Weather(0, 0, 0, 15, 2), when, LAT, LON) == 0


def test_percentile() -> None:
    assert percentile([5], 10) == 5
    assert percentile([0, 10], 50) == 5
    assert percentile(list(range(11)), 10) == pytest.approx(1)
    assert percentile(list(range(11)), 90) == pytest.approx(9)


def test_periods_are_stamped_at_their_start() -> None:
    """Open-Meteo stamps averages at the interval end; we must shift them."""
    data = {
        "minutely_15": {
            "time": ["2026-06-21T10:15"],
            "shortwave_radiation": [800],
            "diffuse_radiation": [120],
            "direct_normal_irradiance": [700],
            "temperature_2m": [20],
            "wind_speed_10m": [2],
        }
    }
    raw = deterministic_raw(data, [Plane(180, 30, 5)], SystemParams(), LAT, LON)
    assert raw[0][0] == datetime(2026, 6, 21, 10, 0, tzinfo=UTC)
    assert raw[0][1] > 0


def test_forecast_spread_and_sums() -> None:
    start = NOW - timedelta(days=1)
    planes = [Plane(180, 30, 6), Plane(270, 20, 4)]
    params = SystemParams()
    raw = deterministic_raw(forecast_answer(start), planes, params, LAT, LON)
    ens = ensemble_percentiles([ensemble_answer(start)], planes, params, LAT, LON)
    fc = build_forecast(raw, ens, 1.0, 6.0, 10.0)
    assert fc.ensemble_hours > 100
    for per in fc.periods:
        assert per.p10 <= per.p50 + 1e-9 <= per.p90 + 2e-9
        assert per.p90 <= 6.0 + 1e-9
    day_start = datetime(2026, 6, 20, 21, 0, tzinfo=UTC)
    day = fc.energy(day_start, day_start + timedelta(days=1))
    assert 45 < day < 90  # 10 kWp on a clear June day
    blocks = fc.blocks(day_start, day_start + timedelta(days=1), timedelta(minutes=30))
    assert len(blocks) == 48
    assert sum(b["pv_estimate"] for b in blocks) / 2 == pytest.approx(day, rel=1e-3)
    peak = fc.peak(day_start, day_start + timedelta(days=1))
    assert peak is not None and peak[1] == pytest.approx(6.0)


def test_fallback_spread_without_ensemble() -> None:
    start = NOW
    raw = [(start, 4.0)]
    fc = build_forecast(raw, {}, 1.0, None, 10.0)
    assert fc.periods[0].p10 == pytest.approx(2.8)
    assert fc.periods[0].p90 == pytest.approx(4.6)
    assert fc.ensemble_hours == 0


def test_calibration_factor_is_applied_before_clipping() -> None:
    fc = build_forecast([(NOW, 8.0)], {}, 1.2, 8.8, 10.0)
    assert fc.periods[0].p50 == pytest.approx(8.8)
    assert fc.periods[0].raw == 8.0


def test_calibration_ratio() -> None:
    hours = [f"2026-06-20T{h:02d}:00:00+00:00" for h in range(5, 15)]
    hist = dict.fromkeys(hours, 4.0)
    actual = dict.fromkeys(hours, 3.6)
    assert calibration_ratio(actual, hist, 1.0, 8.8, 10.0) == pytest.approx(0.9)
    # clipped hours are ignored
    hist2 = {**hist, hours[0]: 8.5}
    actual2 = {**actual, hours[0]: 8.8}
    assert calibration_ratio(actual2, hist2, 1.0, 8.8, 10.0) == pytest.approx(0.9)
    # too few hours / absurd ratio -> no signal
    assert calibration_ratio({hours[0]: 3.0}, hist, 1.0, None, 10.0) is None
    assert calibration_ratio(dict.fromkeys(hours, 0.1), hist, 1.0, None, 10.0) is None
