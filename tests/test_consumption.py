"""The house consumption learned from history."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.solar_forecast_free import consumption

TZ = ZoneInfo("Europe/Bucharest")
NOW = datetime(2026, 12, 30, 12, tzinfo=TZ)


def _pattern(t: datetime) -> float:
    """Low at night, peak in the evening, more at the weekend."""
    base = 0.3 if t.hour < 6 else 2.5 if 18 <= t.hour < 22 else 0.8
    return base + (0.5 if t.weekday() >= 5 else 0.0)


def _samples(days: int, f=_pattern) -> dict[datetime, float]:
    start = NOW - timedelta(days=days)
    return {start + timedelta(hours=h): f(start + timedelta(hours=h)) for h in range(days * 24)}


def test_learns_the_daily_pattern_and_is_used() -> None:
    m = consumption.fit(_samples(35), NOW, 0.8)
    assert m["usable"] is True
    assert m["mae_model"] < 0.05 < m["mae_fixed"]
    evening = datetime(2026, 12, 29, 19, tzinfo=TZ)  # Tuesday
    sat_night = datetime(2026, 12, 26, 3, tzinfo=TZ)
    assert abs(consumption.predict(m, evening) - 2.5) < 0.01
    assert abs(consumption.predict(m, sat_night) - 0.8) < 0.01
    avg = consumption.average(m, evening.replace(hour=18), evening.replace(hour=22))
    assert abs(avg - 2.5) < 0.01


def test_flat_consumption_keeps_the_fixed_value() -> None:
    m = consumption.fit(_samples(35, lambda t: 0.8), NOW, 0.8)
    assert m["usable"] is False and m["reason"] == "not_better"


def test_too_little_history() -> None:
    m = consumption.fit(_samples(5), NOW, 0.8)
    assert m["usable"] is False and m["reason"] == "few_days"


def test_optimizer_uses_the_model_only_when_usable() -> None:
    from types import SimpleNamespace

    from custom_components.solar_forecast_free.optimizer import BatteryOptimizer

    opt = SimpleNamespace(cfg={"house_kw": 0.8}, house_model=None)
    opt.house_kw_fixed = lambda: BatteryOptimizer.house_kw_fixed(opt)
    start = datetime(2026, 12, 29, 18, tzinfo=TZ)
    end = start.replace(hour=22)
    assert BatteryOptimizer.house_kw_between(opt, start, end) == 0.8
    opt.house_model = consumption.fit(_samples(35), NOW, 0.8)
    assert abs(BatteryOptimizer.house_kw_between(opt, start, end) - 2.5) < 0.01
    opt.house_model["usable"] = False
    assert BatteryOptimizer.house_kw_between(opt, start, end) == 0.8
