"""Discharging the battery into the grid at night before a day that would be cut."""

from __future__ import annotations

import math
from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util

from custom_components.solar_forecast_free.battery import (
    BatteryParams,
    SimPeriod,
    night_morning_target,
)

PAR = BatteryParams(max_charge_w=5000, capacity_kwh=15, house_kw=0.5, min_soc=10)


def _day(peak_kw: float) -> list[SimPeriod]:
    """A summer day: 5–21 h, bell-shaped production."""
    out = []
    for h in range(24):
        x = (h + 0.5 - 13) / 4.5
        pv = peak_kw * math.exp(-x * x) if 5 <= h < 21 else 0.0
        out.append(SimPeriod(start_h=h, hours=1.0, pv_kw=pv, p10_kw=pv * 0.7))
    return out


def test_sunny_day_with_export_limit_asks_for_discharge() -> None:
    plan = night_morning_target(_day(9.0), PAR, 8.0, 3.0, 55, 20, optimised=False)
    assert plan is not None
    assert 20 <= plan["morning_target_soc"] < 55
    assert plan["lost_after_kwh"] < plan["lost_before_kwh"] - 0.5
    assert plan["export_kwh"] > 0


def test_nothing_cut_means_no_discharge() -> None:
    assert night_morning_target(_day(3.0), PAR, 8.0, None, 55, 20, optimised=False) is None


def test_never_below_the_reserve() -> None:
    plan = night_morning_target(_day(20.0), PAR, 8.0, 2.0, 60, 35, optimised=False)
    assert plan is not None and plan["morning_target_soc"] >= 35
    assert night_morning_target(_day(20.0), PAR, 8.0, 2.0, 35.5, 35, optimised=False) is None


@pytest.mark.parametrize("domain", ["huawei_solar", "huawei_solar_plus"])
async def test_controller_starts_and_stops_huawei(hass, domain) -> None:
    from datetime import timedelta
    from types import SimpleNamespace

    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.solar_forecast_free.night import NightDischarge

    entry = MockConfigEntry(domain=domain)
    entry.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(domain, "bat")}, model="Batteries"
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        domain,
        "soc",
        suggested_object_id="batteries_state_of_capacity",
        config_entry=entry,
        device_id=dev.id,
    )
    calls: list = []

    async def svc(call):
        calls.append((call.service, dict(call.data)))

    hass.services.async_register(domain, "forcible_discharge_soc", svc)
    hass.services.async_register(domain, "stop_forcible_charge", svc)
    state = {"soc": 70.0}
    opt = SimpleNamespace(
        hass=hass,
        cfg={
            "battery_soc_entity": "sensor.batteries_state_of_capacity",
            "night_discharge": True,
            "export_limit_kw": 3,
        },
        soc_now=lambda: state["soc"],
        params=PAR,
        _notify=lambda: None,
    )
    nd = NightDischarge(opt)
    now = dt_util.utcnow()
    plan = {
        "needed": True,
        "day": "2027-06-21",
        "target_soc": 30.0,
        "start": (now - timedelta(minutes=5)).isoformat(),
        "sunrise": (now + timedelta(hours=6)).isoformat(),
    }
    nd.compute = lambda: plan
    assert nd.method() == "huawei"
    await nd.tick()
    assert calls == [
        ("forcible_discharge_soc", {"device_id": dev.id, "target_soc": 30, "power": 3000})
    ]
    assert nd.running and nd.running["target_soc"] == 30
    state["soc"] = 30.2
    await nd.tick()
    assert nd.running is None and calls[-1][0] == "stop_forcible_charge"
    assert nd.last["exported_kwh"] == round((70 - 30.2) / 100 * PAR.capacity_kwh, 2)
    await nd.tick()  # not twice the same night
    assert len(calls) == 2


async def test_controller_does_nothing_when_off(hass) -> None:
    from types import SimpleNamespace

    from custom_components.solar_forecast_free.night import NightDischarge

    opt = SimpleNamespace(hass=hass, cfg={}, soc_now=lambda: 80, params=PAR, _notify=lambda: None)
    nd = NightDischarge(opt)
    nd.compute = lambda: {"needed": True}
    await nd.tick()
    assert nd.running is None
    assert nd.public()["method"] is None


async def test_night_discharge_with_other_brands(hass) -> None:
    """Sungrow and Victron: the brand's own entities, and put back afterwards."""
    from types import SimpleNamespace

    from custom_components.solar_forecast_free import night as N

    calls = []

    async def sel(call):
        calls.append(("select", call.data["entity_id"], call.data["option"]))
        hass.states.async_set(
            call.data["entity_id"],
            call.data["option"],
            hass.states.get(call.data["entity_id"]).attributes,
        )

    async def num(call):
        calls.append(("number", call.data["entity_id"], call.data["value"]))

    hass.services.async_register("select", "select_option", sel)
    hass.services.async_register("number", "set_value", num)
    hass.states.async_set(
        "select.ems_mode",
        "Self-consumption mode (default)",
        {"options": ["Self-consumption mode (default)", "Forced mode", "External EMS"]},
    )
    hass.states.async_set(
        "select.battery_forced_charge_discharge",
        "Stop (default)",
        {"options": ["Stop (default)", "Forced charge", "Forced discharge"]},
    )
    hass.states.async_set(
        "number.battery_forced_charge_discharge_power",
        "0",
        {"unit_of_measurement": "W", "max": 5000},
    )
    opt = SimpleNamespace(
        hass=hass,
        cfg={"night_discharge_power_w": 6000},
        soc_now=lambda: 80,
        _notify=lambda: None,
        params=SimpleNamespace(capacity_kwh=10),
    )
    nd = N.NightDischarge(opt)
    assert nd.method() == "sungrow"
    await nd.start(30, dt_util.utcnow() + timedelta(hours=5), "2027-06-01")
    assert calls == [
        ("select", "select.ems_mode", "Forced mode"),
        ("select", "select.battery_forced_charge_discharge", "Forced discharge"),
        ("number", "number.battery_forced_charge_discharge_power", 5000.0),  # kept under its max
    ]
    assert nd.running["power_w"] == 5000
    calls.clear()
    await nd.stop("done")
    assert calls == [
        ("number", "number.battery_forced_charge_discharge_power", 0.0),
        ("select", "select.battery_forced_charge_discharge", "Stop (default)"),
        ("select", "select.ems_mode", "Self-consumption mode (default)"),
    ]
    for e in (
        "select.ems_mode",
        "select.battery_forced_charge_discharge",
        "number.battery_forced_charge_discharge_power",
    ):
        hass.states.async_remove(e)
    hass.states.async_set(
        "number.victron_settings_ess_acpowersetpoint",
        "50",
        {"unit_of_measurement": "W", "min": -15000, "max": 15000},
    )
    calls.clear()
    assert nd.method() == "victron"
    await nd.start(30, dt_util.utcnow() + timedelta(hours=5), "2027-06-02")
    assert calls == [("number", "number.victron_settings_ess_acpowersetpoint", -6000.0)]
