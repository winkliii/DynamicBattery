"""AC overvoltage guard."""

from __future__ import annotations

import random
from datetime import timedelta
from types import SimpleNamespace

import homeassistant.util.dt as dt_util
import pytest

from custom_components.solar_forecast_free import voltage as V


def test_model_learns_the_rise() -> None:
    m = V.RiseModel()
    random.seed(2)
    for _ in range(300):
        p = random.uniform(0, 7)
        m.add(p, 236 + 1.5 * p + random.gauss(0, 0.3))
    assert abs(m.k - 1.5) < 0.1
    again = V.RiseModel(m.saved())
    assert again.k == m.k


def test_allowed_export() -> None:
    # 250 V at 6 kW with 1.5 V/kW: V0 = 241, to stay at 249 V → 5.33 kW
    assert abs(V.allowed_export_kw(250, 6, 1.5, 249) - 16 / 3) < 0.01
    assert V.allowed_export_kw(251, 3, 1.0, 249) == 1.0
    assert V.allowed_export_kw(255, 1, 1.0, 249) == 0.0


def test_trip_recognition() -> None:
    assert V.is_trip("Grid Overvoltage", "None")
    assert V.is_trip("Shutdown: fault", "On-grid")
    assert not V.is_trip("On-grid", "Standby: detecting irradiation")
    assert V.learned_trip([252.1, 252.7, 251.9]) == 252.1
    assert V.learned_trip([231.0]) is None


async def test_guard_lowers_and_gives_back(hass) -> None:
    calls = []

    async def set_value(call):
        calls.append(call.data["value"])
        hass.states.async_set(
            "number.feed", str(call.data["value"]), {"unit_of_measurement": "W", "min": 0}
        )

    hass.services.async_register("number", "set_value", set_value)
    hass.states.async_set("number.feed", "7200", {"unit_of_measurement": "W", "min": 0})
    hass.states.async_set("sensor.grid_v", "251.5", {"unit_of_measurement": "V"})
    state = {"export": 6000.0}
    opt = SimpleNamespace(
        hass=hass,
        cfg={
            "voltage_guard": "auto",
            "grid_voltage_entities": ["sensor.grid_v"],
            "feed_limit_entity": "number.feed",
        },
        export_w_now=lambda: state["export"],
        _notify=lambda: None,
    )
    g = V.VoltageGuard(opt)
    for _ in range(80):  # learned: 1.5 V / kW
        p = random.uniform(0, 7)
        g.model.add(p, 240.5 + 1.5 * p)
    await g.async_control()
    # 251.5 V at 6 kW, V0 = 242.5; limit 253 − 3 − 0.5 = 249.5 → 4.67 kW → 4700 W
    assert calls == [4700] and g.active and g.applied_w == 4700 and g.avoided == 1
    hass.states.async_set("sensor.grid_v", "244", {"unit_of_measurement": "V"})
    state["export"] = 2500
    g._changed_at = dt_util.utcnow() - timedelta(seconds=200)  # noqa: SLF001
    await g.async_control()
    assert calls[-1] == 5400  # +10 % of 7200, rounded
    g.applied_w = 7000
    g._changed_at = dt_util.utcnow() - timedelta(seconds=200)  # noqa: SLF001
    await g.async_control()
    assert calls[-1] == 7200 and g.applied_w is None and not g.active


async def test_manual_only_suggests(hass) -> None:
    hass.states.async_set("number.feed", "7200", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.grid_v", "252", {"unit_of_measurement": "V"})
    opt = SimpleNamespace(
        hass=hass,
        cfg={
            "voltage_guard": "manual",
            "grid_voltage_entities": ["sensor.grid_v"],
            "feed_limit_entity": "number.feed",
        },
        export_w_now=lambda: 5000.0,
        _notify=lambda: None,
    )
    g = V.VoltageGuard(opt)
    await g.async_control()
    assert g.suggested_w is not None and g.suggested_w < 7200 and g.applied_w is None


async def test_detects_huawei_entities(hass) -> None:
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    for dom, oid, state, unit in (
        ("sensor", "inverter_a_b_line_voltage", "231", "V"),
        ("sensor", "inverter_pv_1_voltage", "500", "V"),
        ("sensor", "batteries_bus_voltage", "400", "V"),
        ("number", "emma_maximum_feed_grid_power_2", "7200", "W"),
        ("number", "emma_maximum_feed_grid_power_percentage", "100", "%"),
        ("sensor", "inverter_device_status", "On-grid", None),
        ("sensor", "inverter_alarms", "None", None),
    ):
        reg.async_get_or_create(
            dom, "huawei_solar", oid, suggested_object_id=oid, config_entry=entry
        )
        hass.states.async_set(f"{dom}.{oid}", state, {"unit_of_measurement": unit} if unit else {})
    found = V.detect(hass, {"huawei_solar"})
    assert found["grid_voltage_entities"] == ["sensor.inverter_a_b_line_voltage"]
    assert found["feed_limit_entity"] == "number.emma_maximum_feed_grid_power_2"
    assert found["inverter_status_entities"] == [
        "sensor.inverter_alarms",
        "sensor.inverter_device_status",
    ]


def _opt(hass, **cfg):
    return SimpleNamespace(
        hass=hass,
        cfg={
            "voltage_guard": "auto",
            "grid_voltage_entities": ["sensor.grid_v"],
            "feed_limit_entity": "number.feed",
            **cfg,
        },
        export_w_now=lambda: 3000.0,
        pv_w=lambda: 5200.0,
        house_w=lambda: 700.0,
        coordinator=SimpleNamespace(data=None),
        _notify=lambda: None,
    )


async def test_learns_the_risky_hours_and_lowers_in_advance(hass) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Bucharest")
    g = V.VoltageGuard(_opt(hass))
    g.normal_w = 7200
    for _ in range(80):
        p = random.uniform(0, 7)
        g.model.add(p, 240 + 1.5 * p)
    for day in range(5):  # 12–14 h the voltage sits near the trip, the rest is fine
        for minute in range(0, 24 * 60, 2):
            when = datetime(2027, 6, 1 + day, minute // 60, minute % 60, tzinfo=tz)
            hot = 12 <= when.hour < 14
            g._learn_hour(when, 249.5 if hot else 236.0, 6.0 if hot else 2.0, 1.5)  # noqa: SLF001
    assert g.risk_hours() == ["12", "13"]
    noon = datetime(2027, 6, 10, 12, 30, tzinfo=tz)
    plan = g.planned_w(noon)
    # V0 there = 249.5 − 1.5·6 = 240.5; limit 249.5 → 6 kW
    assert 5900 <= plan <= 6100
    assert g.planned_w(datetime(2027, 6, 10, 9, tzinfo=tz)) is None


async def test_battery_takes_only_what_is_needed(hass) -> None:
    g = V.VoltageGuard(_opt(hass))
    assert g.charge_needed_w() is None  # nothing limited
    g.applied_w = 3000
    # 5.2 kW production − 0.7 kW house − 3 kW allowed into the grid = 1.5 kW (+10 %)
    assert abs(g.charge_needed_w() - 1650) < 1


async def test_feed_limit_in_percent(hass) -> None:
    calls = []

    async def set_value(call):
        calls.append(call.data["value"])

    hass.services.async_register("number", "set_value", set_value)
    hass.states.async_set(
        "number.export_limit", "100", {"unit_of_measurement": "%", "min": 0, "max": 100}
    )
    opt = _opt(hass, feed_limit_entity="number.export_limit")
    opt._inverter_kw = lambda: 10.0
    g = V.VoltageGuard(opt)
    assert g.feed_limit_w() == 10000
    await g._set(4500)  # noqa: SLF001
    assert calls == [45.0]


@pytest.mark.parametrize(
    ("platform", "ents", "volts", "feed"),
    [
        (
            "goodwe",
            [
                ("sensor", "goodwe_on_grid_l1_voltage", "238", "V"),
                ("sensor", "goodwe_pv1_voltage", "480", "V"),
                ("number", "goodwe_grid_export_limit", "6000", "W"),
                ("sensor", "goodwe_errors", "Normal", None),
            ],
            ["sensor.goodwe_on_grid_l1_voltage"],
            "number.goodwe_grid_export_limit",
        ),
        (
            "solarman",
            [
                ("sensor", "deye_grid_l1_voltage", "236", "V"),
                ("sensor", "deye_grid_l2_voltage", "237", "V"),
                ("number", "deye_grid_voltage_protection_high", "265", "V"),
                ("number", "deye_grid_max_export_power", "8000", "W"),
                ("sensor", "deye_device_alarm", "OK", None),
            ],
            ["sensor.deye_grid_l1_voltage", "sensor.deye_grid_l2_voltage"],
            "number.deye_grid_max_export_power",
        ),
        (
            "solaredge_modbus_multi",
            [
                ("sensor", "solaredge_i1_ac_voltage_an", "239", "V"),
                ("sensor", "solaredge_i1_dc_voltage", "380", "V"),
                ("number", "solaredge_i1_site_limit", "10000", "W"),
                ("sensor", "solaredge_i1_status", "I_STATUS_MPPT", None),
            ],
            ["sensor.solaredge_i1_ac_voltage_an"],
            "number.solaredge_i1_site_limit",
        ),
        (
            "victron",
            [
                ("sensor", "victron_grid_l1_voltage", "233", "V"),
                ("sensor", "victron_solarcharger_pv_voltage", "90", "V"),
                ("number", "victron_settings_ess_maxfeedinpower", "5000", "W"),
                ("sensor", "victron_vebus_error", "ok", None),
            ],
            ["sensor.victron_grid_l1_voltage"],
            "number.victron_settings_ess_maxfeedinpower",
        ),
        (
            "foxess_modbus",
            [
                ("sensor", "rvolt", "240", "V"),
                ("sensor", "pv1_voltage", "400", "V"),
                ("number", "export_power_limit", "6000", "W"),
                ("sensor", "inverter_state", "On Grid", None),
            ],
            ["sensor.rvolt"],
            "number.export_power_limit",
        ),
    ],
)
async def test_detects_other_brands(hass, platform, ents, volts, feed) -> None:
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain=platform)
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    for dom, oid, state, unit in ents:
        reg.async_get_or_create(dom, platform, oid, suggested_object_id=oid, config_entry=entry)
        hass.states.async_set(f"{dom}.{oid}", state, {"unit_of_measurement": unit} if unit else {})
    found = V.detect(hass, {platform})
    assert found["grid_voltage_entities"] == volts
    assert found["feed_limit_entity"] == feed
    assert found.get("inverter_status_entities")


def test_trip_texts_of_other_brands() -> None:
    assert V.is_trip("Grid overvoltage", "Normal")  # Solis
    assert V.is_trip("ID01 Grid Overvoltage Protection", "Normal")  # Sofar
    assert V.is_trip("AC Line U,V over voltage", "OK")  # Sunsynk
    assert V.is_trip("ac_voltage_too_high", "running")  # Fronius
    assert V.is_trip("AC_OVERVOLTAGE_OUT", "ok")  # Victron
    assert not V.is_trip("PV Over Voltage", "Normal")  # DC side, not the grid
    assert not V.is_trip("String Overvoltage", "Normal")


async def test_guard_finds_the_entities_without_settings(hass) -> None:
    """After an update the settings have no voltage entities yet: found anyway."""
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    for dom, oid, state, unit in (
        ("sensor", "inverter_a_b_line_voltage", "231", "V"),
        ("number", "emma_maximum_feed_grid_power_2", "7200", "W"),
    ):
        reg.async_get_or_create(
            dom, "huawei_solar", oid, suggested_object_id=oid, config_entry=entry
        )
        hass.states.async_set(f"{dom}.{oid}", state, {"unit_of_measurement": unit})
    opt = _opt(hass)
    opt.cfg = {}
    g = V.VoltageGuard(opt)
    pub = g.public()
    assert pub["configured"] is True
    assert pub["mode"] == "off"
    assert pub["volt_entities"] == ["sensor.inverter_a_b_line_voltage"]
    assert g.feed_limit_w() == 7200
