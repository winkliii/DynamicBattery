"""The battery decision, checked against the original automation's rules."""

from dataclasses import replace

import pytest

from custom_components.solar_forecast_free.battery import (
    REASON_LOW_FORECAST,
    REASON_MISSING_DATA,
    REASON_NIGHT,
    REASON_NOT_ENOUGH,
    REASON_OK,
    REASON_SUNSET,
    REASON_SWITCHED_OFF,
    STATE_CHARGING,
    STATE_DELAYING,
    STATE_NIGHT,
    STATE_OFF,
    BatteryInputs,
    BatteryParams,
    decide,
    gain_power_w,
    round_100,
)

P = BatteryParams()  # 7500 W, 20 kWh, 0.8 kW, x1.5, 2.5 h, 300 W step, 300 W car, 5000 W, 40 kWh
SUNNY = BatteryInputs(
    enabled=True,
    sun_up=True,
    restore_event=False,
    current_limit_w=7500,
    soc=50,
    battery_power_w=1000,
    export_w=6200,
    car_w=0,
    forecast_today_kwh=55,
    forecast_remaining_p10_kwh=30,
    hours_to_sunset=6,
)


def test_delays_with_the_surplus_above_the_threshold() -> None:
    d = decide(SUNNY, P)
    # 1000 + 6200 - 5000 = 2200 W
    assert (d.state, d.reason, d.target_w, d.apply) == (STATE_DELAYING, REASON_OK, 2200, True)
    # needed 10 kWh x 1.5 = 15 <= 30 - 0.8 x 6 = 25.2
    assert d.details["needed_kwh"] == 10
    assert d.details["available_kwh"] == pytest.approx(25.2)


def test_target_clamped_and_rounded() -> None:
    assert decide(replace(SUNNY, export_w=1000, battery_power_w=500), P).target_w == 0
    assert decide(replace(SUNNY, export_w=20000), P).target_w == 7500
    assert decide(replace(SUNNY, export_w=6249), P).target_w == 2200
    assert decide(replace(SUNNY, export_w=6250), P).target_w == 2300
    assert round_100(2250) == 2300 and round_100(2249) == 2200


def test_negative_export_and_discharge_count_as_zero() -> None:
    d = decide(replace(SUNNY, export_w=-300, battery_power_w=-800), P)
    assert d.target_w == 0  # max(0,0) - 5000 -> 0


def test_low_forecast_charges_at_max() -> None:
    d = decide(replace(SUNNY, forecast_today_kwh=39.9, current_limit_w=2000), P)
    assert (d.state, d.reason, d.target_w, d.apply) == (
        STATE_CHARGING,
        REASON_LOW_FORECAST,
        7500,
        True,
    )


def test_close_to_sunset_charges_at_max() -> None:
    d = decide(replace(SUNNY, hours_to_sunset=2.5, current_limit_w=2000), P)
    assert (d.reason, d.target_w) == (REASON_SUNSET, 7500)


def test_not_enough_left_for_the_battery() -> None:
    # needed (100-20)% x 20 = 16 kWh x 1.5 = 24 > 30 - 4.8 = 25.2? no -> use a car
    d = decide(replace(SUNNY, soc=20, car_w=2000, current_limit_w=2000), P)
    # consumption 0.8 + 2.0 = 2.8 kW x 6 h = 16.8 -> available 13.2 < 24
    assert (d.reason, d.target_w) == (REASON_NOT_ENOUGH, 7500)
    assert d.details["car_kw"] == 2.0


def test_small_car_power_is_ignored() -> None:
    d = decide(replace(SUNNY, car_w=300), P)
    assert d.details["car_kw"] == 0


def test_missing_data() -> None:
    for change in (
        {"soc": None},
        {"current_limit_w": None},
        {"export_w": None},
        {"battery_power_w": None},
        {"forecast_today_kwh": None},
        {"forecast_remaining_p10_kwh": None},
    ):
        d = decide(replace(SUNNY, **change), P)
        assert d.reason == REASON_MISSING_DATA, change
        assert d.target_w == 7500


def test_minimum_step() -> None:
    near = replace(SUNNY, current_limit_w=2000)  # target 2200, diff 200 < 300
    assert decide(near, P).apply is False
    far = replace(SUNNY, current_limit_w=1900)  # diff 300
    assert decide(far, P).apply is True
    zero = replace(SUNNY, export_w=0, current_limit_w=100)  # target 0, diff 100
    assert decide(zero, P).apply is True
    same_max = replace(SUNNY, forecast_today_kwh=10, current_limit_w=7500)
    assert decide(same_max, P).apply is False


def test_restore_off_night_and_sunset() -> None:
    off = decide(replace(SUNNY, enabled=False, current_limit_w=2000), P)
    assert (off.state, off.reason, off.target_w) == (STATE_OFF, REASON_SWITCHED_OFF, 7500)
    assert off.apply is False  # while off the inverter is left alone
    switched_off = decide(
        replace(SUNNY, enabled=False, restore_event=True, current_limit_w=2000), P
    )
    assert switched_off.apply is True
    assert decide(replace(SUNNY, restore_event=True, current_limit_w=None), P).apply is False
    night = decide(replace(SUNNY, sun_up=False, current_limit_w=7500), P)
    assert (night.state, night.reason, night.apply) == (STATE_NIGHT, REASON_NIGHT, False)
    sunset = decide(replace(SUNNY, restore_event=True, current_limit_w=3000), P)
    assert (sunset.target_w, sunset.apply) == (7500, True)


def test_custom_parameters() -> None:
    par = replace(P, max_charge_w=5000, export_threshold_w=3000, forecast_threshold_kwh=20)
    d = decide(replace(SUNNY, forecast_today_kwh=25, export_w=9000, current_limit_w=5000), par)
    assert d.target_w == 5000  # clamped to the custom max
    d = decide(replace(SUNNY, forecast_today_kwh=25, current_limit_w=5000), par)
    assert d.target_w == 4200  # 1000 + 6200 - 3000


def test_gain_power() -> None:
    # PV 9.5 kW, inverter 8.8 kW, export limit 7.2 kW + house 0.9 kW = 8.1 kW
    assert gain_power_w(True, 9500, 900, 2000, 8800, 7200) == 1400
    assert gain_power_w(True, 9500, 900, 500, 8800, 7200) == 500
    assert gain_power_w(False, 9500, 900, 2000, 8800, 7200) == 0
    assert gain_power_w(True, 5000, 900, 2000, 8800, 7200) == 0
    assert gain_power_w(True, None, 900, 2000, 8800, 7200) == 0


# ------------------------------------------------------------ recommendation
import math  # noqa: E402

from custom_components.solar_forecast_free.battery import (  # noqa: E402
    MIN_GAIN_KWH,
    REC_NOT_FULL,
    REC_NOT_NEEDED,
    REC_RECOMMENDED,
    REC_UNKNOWN,
    SimPeriod,
    SimResult,
    next_morning_soc,
    recommend,
    simulate_day,
)


def _day(peak_kw: float) -> list[SimPeriod]:
    out = []
    for i in range(96):
        h = i / 4
        pv = peak_kw * math.exp(-(((h - 13) / 3.6) ** 2)) if 5 < h < 21 else 0.0
        out.append(SimPeriod(h, 0.25, pv, pv * 0.75))
    return out


def _total(periods: list[SimPeriod]) -> float:
    return sum(p.pv_kw * p.hours for p in periods)


def test_sunny_day_saves_production_and_fills_the_battery() -> None:
    day = _day(11)  # 14 kWp in June, 70 kWh
    r = simulate_day(day, P, 8.8, 7.2, 20, 20.9, _total(day))
    assert r.lost_normal_kwh > 5
    assert r.gain_kwh > 5
    assert r.soc_end_optimised == pytest.approx(100)
    assert r.delayed_hours > 0
    assert recommend([r]) == REC_RECOMMENDED


def test_no_loss_means_not_needed() -> None:
    day = _day(6)
    r = simulate_day(day, P, 8.8, 7.2, 20, 20.9, _total(day))
    assert r.lost_normal_kwh == 0
    assert recommend([r]) == REC_NOT_NEEDED


def test_below_the_daily_threshold_nothing_is_delayed() -> None:
    day = _day(11)
    r = simulate_day(day, replace(P, forecast_threshold_kwh=200), 8.8, 7.2, 20, 20.9, _total(day))
    assert r.delayed_hours == 0 and r.gain_kwh == 0


def test_no_export_limit_only_inverter_clipping() -> None:
    day = _day(11)
    r = simulate_day(day, P, 8.8, None, 20, 20.9, _total(day))
    assert r.lost_normal_kwh > 0  # above 8.8 kW + house
    assert r.gain_kwh >= 0


def test_battery_would_not_fill() -> None:
    worth = SimResult(60, 6, 1, 100, 80, 5)
    assert worth.gain_kwh == 5
    assert recommend([worth]) == REC_NOT_FULL
    assert recommend([SimResult(60, MIN_GAIN_KWH / 2, 0, 100, 100, 1)]) == REC_NOT_NEEDED
    assert recommend([None]) == REC_UNKNOWN
    assert recommend([]) == REC_UNKNOWN


def test_morning_soc() -> None:
    assert next_morning_soc(100, P, 10) == pytest.approx(60)  # 0.8 kW x 10 h of 20 kWh
    assert next_morning_soc(20, P, 12) == 10


# ------------------------------------------------------------ threshold + full time
from custom_components.solar_forecast_free.battery import (  # noqa: E402
    auto_threshold_kwh,
    time_to_full_h,
)


def test_auto_threshold_is_where_losses_start() -> None:
    shape = [SimPeriod(i / 4, 0.25, math.exp(-(((i / 4 - 12.5) / 3.6) ** 2)), 0) for i in range(96)]
    thr = auto_threshold_kwh(shape, P, 8.8, 7.2)
    assert thr is not None and 40 < thr < 70
    total = sum(p.pv_kw * p.hours for p in shape)
    scale = thr / total
    below = [SimPeriod(p.start_h, p.hours, p.pv_kw * scale * 0.95, 0) for p in shape]
    above = [SimPeriod(p.start_h, p.hours, p.pv_kw * scale * 1.05, 0) for p in shape]
    assert simulate_day(below, P, 8.8, 7.2, 20, 20, 0).lost_normal_kwh < MIN_GAIN_KWH
    assert simulate_day(above, P, 8.8, 7.2, 20, 20, 0).lost_normal_kwh >= MIN_GAIN_KWH
    # a short winter day loses earlier than a long summer one
    winter = [
        SimPeriod(i / 4, 0.25, math.exp(-(((i / 4 - 12.5) / 2.0) ** 2)), 0) for i in range(96)
    ]
    assert auto_threshold_kwh(winter, P, 8.8, 7.2) < thr
    assert auto_threshold_kwh(shape, P, None, None) is None
    assert auto_threshold_kwh([SimPeriod(0, 1, 0, 0)], P, 8.8, 7.2) is None


def test_full_time() -> None:
    assert time_to_full_h(50, 5000, 20) == pytest.approx(2.0)
    assert time_to_full_h(50, 20, 20) is None
    assert time_to_full_h(None, 5000, 20) is None
    day = _day(11)
    r = simulate_day(day, P, 8.8, 7.2, 20, 20.9, _total(day))
    assert r.full_h_normal is not None and r.full_h_optimised is not None
    assert r.full_h_optimised > r.full_h_normal  # the delayed battery fills later


def test_end_of_charge_and_floor() -> None:
    par = replace(P, max_soc=90, min_soc=30)
    d = decide(replace(SUNNY, soc=50), par)
    assert d.details["needed_kwh"] == 8  # up to 90 %, not 100 %
    assert next_morning_soc(35, par, 10) == 30
    assert time_to_full_h(50, 4000, 20, 90) == pytest.approx(2.0)
    day = _day(11)
    r = simulate_day(day, par, 8.8, 7.2, 30, 20.9, _total(day))
    assert r.soc_end_normal == pytest.approx(90)


def test_split_power_by_need_and_maximum() -> None:
    from custom_components.solar_forecast_free.battery import split_power

    # three batteries of 5 kW: what each still needs decides the share
    out = split_power(6000, [5000, 5000, 5000], [10, 5, 5])
    assert [round(x) for x in out] == [3000, 1500, 1500]
    # one would get more than its maximum: the rest goes to the others
    out = split_power(9000, [5000, 5000, 5000], [30, 1, 1])
    assert round(out[0]) == 5000 and round(sum(out)) == 9000
    # a full battery gets nothing while the others can take it all
    assert [round(x) for x in split_power(4000, [5000, 5000], [0, 8])] == [0, 4000]
    # the full charge (restore) reaches every battery, the full one too
    assert [round(x) for x in split_power(10000, [5000, 5000], [0, 8])] == [5000, 5000]
    # nothing needed anywhere: by the maximums
    assert [round(x) for x in split_power(3000, [2000, 4000], [0, 0])] == [1000, 2000]
    assert split_power(0, [5000], [3]) == [0.0]
    assert round(sum(split_power(99999, [5000, 2500], [1, 1]))) == 7500
