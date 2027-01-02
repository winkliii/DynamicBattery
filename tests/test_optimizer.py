"""The battery optimisation running in Home Assistant."""

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.solar_forecast_free.const import DOMAIN

from .conftest import NOW, entry_kwargs

LIMIT = "number.inverter_maximum_charging_power"
BATTERY = {
    "charge_limit_entity": LIMIT,
    "battery_soc_entity": "sensor.soc",
    "battery_power_entity": "sensor.battery_power",
    "grid_export_entity": "sensor.feed_in",
    "car_charger_entity": "sensor.car",
    "pv_power_entity": "sensor.pv",
    "house_load_entity": "sensor.load",
    "export_limit_kw": 7.2,
    "price": 0.745,
    "capacity_kwh": 20,
}


@pytest.fixture(autouse=True)
def _frozen(freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOW)


@pytest.fixture
def calls(hass: HomeAssistant) -> list[ServiceCall]:
    """A fake inverter number entity that remembers what it was set to."""
    seen: list[ServiceCall] = []

    async def set_value(call: ServiceCall) -> None:
        seen.append(call)
        attrs = dict(hass.states.get(LIMIT).attributes)
        hass.states.async_set(LIMIT, str(call.data["value"]), attrs)

    hass.data["test_set_value"] = set_value
    hass.states.async_set(
        LIMIT, "7500", {"min": 0, "max": 7500, "step": 1, "unit_of_measurement": "W"}
    )
    hass.states.async_set("sensor.soc", "50", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.battery_power", "1.0", {"unit_of_measurement": "kW"})
    hass.states.async_set("sensor.feed_in", "6200", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.car", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.pv", "9500", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.load", "900", {"unit_of_measurement": "W"})
    return seen


def _eid(hass: HomeAssistant, entry, domain: str, key: str) -> str:
    eid = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
    assert eid, key
    return eid


async def _setup(hass: HomeAssistant, **extra) -> MockConfigEntry:
    kwargs = entry_kwargs()
    kwargs["options"] = {**kwargs["data"], **BATTERY, **extra}
    entry = MockConfigEntry(**kwargs)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    _fake_inverter(hass)
    return entry


def _fake_inverter(hass: HomeAssistant) -> None:
    """The real number component registers number.set_value; replace it for the inverter."""
    real = hass.services._services["number"]["set_value"]  # noqa: SLF001
    fake = hass.data["test_set_value"]

    async def route(call: ServiceCall) -> None:
        ids = call.data.get("entity_id")
        ids = [ids] if isinstance(ids, str) else list(ids or [])
        if LIMIT in ids:
            await fake(call)
        else:
            await hass.services.async_call(
                "number", "set_value_real", dict(call.data), blocking=True
            )

    hass.services.async_register("number", "set_value_real", real.job.target, schema=real.schema)
    hass.services.async_register("number", "set_value", route)


async def test_switch_starts_and_stops_optimisation(hass: HomeAssistant, mock_api, calls) -> None:
    entry = await _setup(hass, forecast_days=7)
    switch = _eid(hass, entry, "switch", "battery_optimization")
    status = _eid(hass, entry, "sensor", "battery_optimization_status")
    assert hass.states.get(switch).state == "off"  # off after install
    assert calls == []  # nothing changed while off (already at max)

    # A clear June day with 10 kWp is far above the 40 kWh threshold? Lower it.
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, entry, "number", "forecast_threshold_kwh"), "value": 20},
        blocking=True,
    )
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(switch).state == "on"
    st = hass.states.get(status)
    assert st.state == "delaying", st.attributes
    assert hass.states.get(LIMIT).state == "2200"  # 1 kW + 6.2 kW - 5 kW

    # export drops: the next tick lowers the limit to 0
    hass.states.async_set("sensor.feed_in", "3000", {"unit_of_measurement": "W"})
    async_fire_time_changed(hass, NOW + timedelta(minutes=2, seconds=1))
    await hass.async_block_till_done()
    assert hass.states.get(LIMIT).state == "0"

    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(LIMIT).state == "7500"
    assert hass.states.get(status).state == "off"


async def test_low_forecast_keeps_full_charge(hass: HomeAssistant, mock_api, calls) -> None:
    entry = await _setup(hass)
    switch = _eid(hass, entry, "switch", "battery_optimization")
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, entry, "number", "forecast_threshold_kwh"), "value": 400},
        blocking=True,
    )
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    await hass.async_block_till_done()
    reason = hass.states.get(_eid(hass, entry, "sensor", "battery_optimization_reason"))
    assert reason.state == "forecast_below_threshold"
    assert hass.states.get(LIMIT).state == "7500"


async def test_gain_is_integrated(
    hass: HomeAssistant, mock_api, calls, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _setup(hass)
    switch = _eid(hass, entry, "switch", "battery_optimization")
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    for _ in range(121):  # one hour in 30 s steps
        freezer.tick(timedelta(seconds=30))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    power = hass.states.get(_eid(hass, entry, "sensor", "optimization_gain_power"))
    assert float(power.state) == 1000  # min(1000 W charging, 9500 - 8100)
    energy = float(hass.states.get(_eid(hass, entry, "sensor", "optimization_gain_energy")).state)
    assert energy == pytest.approx(1.0, abs=0.02)
    money = float(
        hass.states.get(_eid(hass, entry, "sensor", "optimization_gain_money_today")).state
    )
    assert money == pytest.approx(0.745, abs=0.02)


async def test_unload_restores_full_charge(hass: HomeAssistant, mock_api, calls) -> None:
    entry = await _setup(hass)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, entry, "number", "forecast_threshold_kwh"), "value": 20},
        blocking=True,
    )
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _eid(hass, entry, "switch", "battery_optimization")},
        blocking=True,
    )
    assert hass.states.get(LIMIT).state == "2200"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert hass.states.get(LIMIT).state == "7500"


async def test_kw_number_entity(hass: HomeAssistant, mock_api, calls) -> None:
    hass.states.async_set(
        LIMIT, "5.0", {"min": 0, "max": 5.0, "step": 0.1, "unit_of_measurement": "kW"}
    )
    entry = await _setup(hass)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": _eid(hass, entry, "number", "forecast_threshold_kwh"), "value": 20},
        blocking=True,
    )
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _eid(hass, entry, "switch", "battery_optimization")},
        blocking=True,
    )
    assert calls[-1].data["value"] == pytest.approx(2.2)  # W -> kW


async def test_websocket_info_and_save(
    hass: HomeAssistant, hass_ws_client, mock_api, calls
) -> None:
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/info"})
    res = await client.receive_json()
    assert res["success"]
    info = res["result"]["entries"][0]
    assert info["battery"]["limit_entity"] == LIMIT
    assert info["entities"]["battery_optimization"].startswith("switch.")
    assert info["settings"]["capacity_kwh"] == 20

    await client.send_json(
        {
            "id": 2,
            "type": f"{DOMAIN}/save_battery",
            "entry_id": entry.entry_id,
            "settings": {**BATTERY, "capacity_kwh": 15},
        }
    )
    res = await client.receive_json()
    assert res["success"]
    await hass.async_block_till_done()
    assert entry.options["capacity_kwh"] == 15
    assert entry.options["losses"] == 10.0  # forecast settings kept


async def test_options_battery_step(hass: HomeAssistant, mock_api, calls) -> None:
    entry = MockConfigEntry(**entry_kwargs())
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.optimizer is None
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "battery"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(result["flow_id"], BATTERY)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.optimizer is not None
    assert entry.runtime_data.limit == 8.8  # forecast settings kept


assert config_entries  # imported for type hints in older HA


async def test_recommendation(hass: HomeAssistant, mock_api, calls) -> None:
    # 10 kWp, inverter / export capacity 2 kW + house -> production would be cut
    entry = await _setup(hass, export_limit_kw=2.0)
    rec = hass.states.get(_eid(hass, entry, "sensor", "optimization_recommendation"))
    assert rec.state == "recommended", rec.attributes
    assert rec.attributes["expected_gain_kwh"] > 1
    assert (
        rec.attributes["days"][0]["lost_without_kwh"] > rec.attributes["days"][0]["lost_with_kwh"]
    )
    gain = hass.states.get(_eid(hass, entry, "sensor", "optimization_expected_gain"))
    assert float(gain.state) == rec.attributes["expected_gain_kwh"]
    from homeassistant.components import persistent_notification as pn

    notes = pn._async_get_or_create_notifications(hass)  # noqa: SLF001
    nid = f"solar_forecast_free_{entry.entry_id}_recommendation"
    assert nid in notes
    assert "kWh" in notes[nid]["message"]

    # turning it on removes the notification
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _eid(hass, entry, "switch", "battery_optimization")},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert nid not in pn._async_get_or_create_notifications(hass)  # noqa: SLF001


async def test_no_recommendation_when_nothing_is_cut(hass: HomeAssistant, mock_api, calls) -> None:
    entry = await _setup(hass, export_limit_kw=20.0, inverter_kw=20.0)
    rec = hass.states.get(_eid(hass, entry, "sensor", "optimization_recommendation"))
    assert rec.state == "not_needed", rec.attributes


async def test_websocket_detect(hass: HomeAssistant, hass_ws_client, mock_api, calls) -> None:
    await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "solar_forecast_free/detect"})
    res = await client.receive_json()
    assert res["success"]
    assert "found" in res["result"] and "alternatives" in res["result"]


async def test_threshold_auto_and_manual(hass: HomeAssistant, mock_api, calls) -> None:
    entry = await _setup(hass)
    number = _eid(hass, entry, "number", "forecast_threshold_kwh")
    auto = _eid(hass, entry, "switch", "auto_forecast_threshold")
    assert hass.states.get(auto).state == "on"
    st = hass.states.get(number)
    rec = st.attributes["recommended_kwh"]
    assert rec is not None and st.attributes["mode"] == "auto"
    assert float(st.state) == rec
    # typing a value switches to manual
    await hass.services.async_call(
        "number", "set_value", {"entity_id": number, "value": 33}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(auto).state == "off"
    assert float(hass.states.get(number).state) == 33
    assert hass.states.get(number).attributes["recommended_kwh"] == rec
    await hass.services.async_call("switch", "turn_on", {"entity_id": auto}, blocking=True)
    await hass.async_block_till_done()
    assert float(hass.states.get(number).state) == rec


async def test_time_to_full(hass: HomeAssistant, mock_api, calls) -> None:
    entry = await _setup(hass)
    ttf = hass.states.get(_eid(hass, entry, "sensor", "battery_time_to_full"))
    assert float(ttf.state) == 600  # 50 % of 20 kWh at 1 kW


async def test_soc_settings_from_the_inverter(hass: HomeAssistant, mock_api, calls) -> None:
    hass.states.async_set(
        "number.max_soc", "90", {"unit_of_measurement": "%", "min": 50, "max": 100}
    )
    hass.states.async_set("number.backup_soc", "30", {"unit_of_measurement": "%"})
    hass.states.async_set("number.end_of_discharge", "5", {"unit_of_measurement": "%"})
    entry = await _setup(
        hass,
        max_soc_entity="number.max_soc",
        backup_soc_entity="number.backup_soc",
        min_soc_entity="number.end_of_discharge",
    )
    opt = entry.runtime_data.optimizer
    assert opt.params.max_soc == 90 and opt.params.min_soc == 30
    ttf = hass.states.get(_eid(hass, entry, "sensor", "battery_time_to_full"))
    assert float(ttf.state) == 480  # 40 % of 20 kWh at 1 kW
    assert opt.card_info()["soc_settings"]["backup"]["value"] == 30


async def test_websocket_forecast_settings(
    hass: HomeAssistant, hass_ws_client, mock_api, calls
) -> None:
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "solar_forecast_free/info"})
    fc = (await client.receive_json())["result"]["entries"][0]["forecast"]
    assert len(fc["planes"]) == 2 and fc["losses"] == 10.0
    planes = fc["planes"]
    planes[0]["kwp"] = 7.5  # change one
    planes = [
        planes[0],
        {"name": "East", "azimuth": 90, "tilt": 15, "kwp": 3},
    ]  # remove one, add one
    await client.send_json(
        {
            "id": 2,
            "type": "solar_forecast_free/save_forecast",
            "entry_id": entry.entry_id,
            "settings": {**fc, "losses": 12, "calibration_sensor": ""},
            "planes": planes,
        }
    )
    res = await client.receive_json()
    assert res["success"], res
    await hass.async_block_till_done()
    subs = {s.data["name"]: s.data for s in entry.subentries.values()}
    assert set(subs) == {"South", "East"}
    assert subs["South"]["kwp"] == 7.5 and subs["East"]["azimuth"] == 90
    assert entry.options["losses"] == 12
    assert entry.options["charge_limit_entity"] == LIMIT  # battery settings kept
    # invalid plane refused
    await client.send_json(
        {
            "id": 3,
            "type": "solar_forecast_free/save_forecast",
            "entry_id": entry.entry_id,
            "settings": fc,
            "planes": [{"name": "x", "azimuth": 400, "tilt": 10, "kwp": 1}],
        }
    )
    assert not (await client.receive_json())["success"]


async def test_export_sign_is_corrected(
    hass: HomeAssistant, mock_api, calls, freezer: FrozenDateTimeFactory
) -> None:
    """Export with no production and no battery discharge is really import."""
    entry = await _setup(hass)
    hass.states.async_set("sensor.pv", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.battery_power", "8", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.feed_in", "637", {"unit_of_measurement": "W"})
    for _ in range(7):
        freezer.tick(timedelta(seconds=30))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert entry.options["grid_export_invert"] is True
    from homeassistant.components import persistent_notification as pn

    assert (
        f"solar_forecast_free_{entry.entry_id}_export_sign"
        in pn._async_get_or_create_notifications(hass)
    )  # noqa: SLF001


async def test_export_sign_kept_when_plausible(
    hass: HomeAssistant, mock_api, calls, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _setup(hass)
    hass.states.async_set("sensor.pv", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.battery_power", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.feed_in", "-637", {"unit_of_measurement": "W"})  # importing
    for _ in range(7):
        freezer.tick(timedelta(seconds=30))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert not entry.options.get("grid_export_invert")


async def test_sign_check(hass: HomeAssistant, mock_api, calls, monkeypatch) -> None:
    """The inverter is put in known states and the readings tell the signs."""
    from custom_components.solar_forecast_free import calibrate

    monkeypatch.setattr(calibrate, "SETTLE_S", 0)
    monkeypatch.setattr(calibrate, "SAMPLE_GAP_S", 0)
    for eid, val in (("number.discharge", "5000"), ("number.derating", "8800")):
        hass.states.async_set(
            eid, val, {"min": 0, "max": float(val), "step": 1, "unit_of_measurement": "W"}
        )
    entry = await _setup(
        hass, discharge_limit_entity="number.discharge", pv_limit_entity="number.derating"
    )
    real = hass.data["test_set_value"]

    async def inverter(call: ServiceCall) -> None:
        """Simulate a house of 600 W whose grid sensor is positive while importing."""
        eid = call.data["entity_id"]
        if eid == LIMIT:
            await real(call)
            return
        hass.states.async_set(eid, str(call.data["value"]), dict(hass.states.get(eid).attributes))
        discharge = float(hass.states.get("number.discharge").state)
        pv = float(hass.states.get("number.derating").state)
        bat = -min(600, discharge) if pv == 0 else 0
        hass.states.async_set(
            "sensor.battery_power", str(bat / 1000), {"unit_of_measurement": "kW"}
        )
        hass.states.async_set(
            "sensor.feed_in", str(600 + bat), {"unit_of_measurement": "W"}
        )  # +import
        hass.states.async_set("sensor.pv", "0" if pv == 0 else "4000", {"unit_of_measurement": "W"})

    hass.services.async_register("number", "set_value", inverter)
    result = await calibrate.async_check_signs(hass, entry.runtime_data.optimizer)
    assert result["step1"]["grid"] == 600 and result["step1"]["pv"] == 0
    assert result["grid_export_invert"] is True and result["grid_status"] == "inverted"
    assert result["battery_power_invert"] is False and result["battery_status"] == "ok"
    # everything put back
    assert hass.states.get("number.discharge").state == "5000"
    assert hass.states.get("number.derating").state == "8800"
    assert hass.states.get(LIMIT).state == "7500"
    assert entry.runtime_data.optimizer.checking is False


async def test_sign_check_needs_the_limits(hass: HomeAssistant, mock_api, calls) -> None:
    from custom_components.solar_forecast_free import calibrate

    entry = await _setup(hass)
    with pytest.raises(calibrate.CheckError):
        await calibrate.async_check_signs(hass, entry.runtime_data.optimizer)


async def test_battery_house_only(
    hass: HomeAssistant, mock_api, calls, freezer: FrozenDateTimeFactory
) -> None:
    """While the car charges, the discharge limit follows the house; after, it goes back."""
    hass.states.async_set(
        "number.discharge", "5000", {"min": 0, "max": 5000, "step": 1, "unit_of_measurement": "W"}
    )
    entry = await _setup(
        hass,
        discharge_limit_entity="number.discharge",
        house_meter_separate=True,
        house_meter_entity="sensor.house",
    )
    opt = entry.runtime_data.optimizer
    real = hass.data["test_set_value"]

    async def route(call: ServiceCall) -> None:
        if call.data["entity_id"] == LIMIT:
            await real(call)
            return
        eid = call.data["entity_id"]
        hass.states.async_set(eid, str(call.data["value"]), dict(hass.states.get(eid).attributes))

    hass.services.async_register("number", "set_value", route)
    hass.states.async_set("sensor.house", "640", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.car", "7200", {"unit_of_measurement": "W"})
    await opt.async_set_house_only(True)
    assert hass.states.get("number.discharge").state == "800"
    assert opt.house_only_active and opt.discharge_normal_w == 5000
    hass.states.async_set("sensor.house", "1900", {"unit_of_measurement": "W"})
    await opt.async_house_tick()
    assert hass.states.get("number.discharge").state == "2100"
    hass.states.async_set("sensor.car", "0", {"unit_of_measurement": "W"})
    await opt.async_house_tick()
    assert hass.states.get("number.discharge").state == "5000"
    assert not opt.house_only_active and opt.discharge_normal_w is None
    # switched off while the car charges: back to normal
    hass.states.async_set("sensor.car", "7200", {"unit_of_measurement": "W"})
    await opt.async_house_tick()
    assert hass.states.get("number.discharge").state == "2100"
    await opt.async_set_house_only(False)
    assert hass.states.get("number.discharge").state == "5000"


async def test_house_without_separate_meter(hass: HomeAssistant, mock_api, calls) -> None:
    """Unticked: house = total consumption minus the car (the meter is ignored)."""
    entry = await _setup(hass, house_meter_separate=False, house_meter_entity="sensor.house")
    opt = entry.runtime_data.optimizer
    hass.states.async_set("sensor.house", "123", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.load", "7800", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.car", "7200", {"unit_of_measurement": "W"})
    assert opt.house_w() == 600


async def test_car_smart_meter(hass: HomeAssistant, mock_api, calls) -> None:
    """Ticked: the car's power comes from the separate smart meter."""
    entry = await _setup(hass, car_meter_separate=True, car_meter_entity="sensor.car_meter")
    opt = entry.runtime_data.optimizer
    hass.states.async_set("sensor.car", "0", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.car_meter", "7100", {"unit_of_measurement": "W"})
    assert opt.car_entity() == "sensor.car_meter" and opt.car_w() == 7100
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "car_meter_separate": False}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.optimizer.car_entity() == "sensor.car"


async def test_forecast_from_other_integration(hass: HomeAssistant, mock_api, calls) -> None:
    """Forecast.Solar entries (one per plane) are added; Solcast gives P10."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.solar_forecast_free import forecast_sources

    reg = er.async_get(hass)
    for uid, eid, val in (
        ("a_today", "energy_production_today", "20"),
        ("a_rem", "energy_production_today_remaining", "12"),
        ("b_today", "energy_production_today_2", "8"),
        ("b_rem", "energy_production_today_remaining_2", "5"),
    ):
        reg.async_get_or_create("sensor", "forecast_solar", uid, suggested_object_id=eid)
        hass.states.async_set(f"sensor.{eid}", val, {"unit_of_measurement": "kWh"})
    reg.async_get_or_create(
        "sensor", "solcast_solar", "t", suggested_object_id="solcast_pv_forecast_forecast_today"
    )
    reg.async_get_or_create(
        "sensor",
        "solcast_solar",
        "r",
        suggested_object_id="solcast_pv_forecast_forecast_remaining_today",
    )
    hass.states.async_set(
        "sensor.solcast_pv_forecast_forecast_today", "30", {"unit_of_measurement": "kWh"}
    )
    hass.states.async_set(
        "sensor.solcast_pv_forecast_forecast_remaining_today",
        "18",
        {"unit_of_measurement": "kWh", "estimate10": 11},
    )
    assert forecast_sources.read(hass, "forecast_solar") == (28.0, 17.0, False)
    assert forecast_sources.read(hass, "solcast_solar") == (30.0, 11.0, True)
    keys = [s["key"] for s in forecast_sources.available(hass)]
    assert keys == ["solcast_solar", "forecast_solar"]
    entry = await _setup(hass, forecast_source="solcast_solar")
    assert entry.runtime_data.optimizer._forecast() == (30.0, 11.0)  # noqa: SLF001


async def test_forecast_source_skips_peak_power(hass: HomeAssistant) -> None:
    """Solcast's 'peak forecast today' (W) must not be added to the energy."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.solar_forecast_free import forecast_sources

    reg = er.async_get(hass)
    for uid, eid, val, unit in (
        ("t", "solcast_pv_forecast_forecast_today", "8.7", "kWh"),
        ("p", "solcast_pv_forecast_peak_forecast_today", "1757", "W"),
        ("r", "solcast_pv_forecast_forecast_remaining_today", "8.7", "kWh"),
    ):
        reg.async_get_or_create("sensor", "solcast_solar", uid, suggested_object_id=eid)
        hass.states.async_set(
            f"sensor.{eid}", val, {"unit_of_measurement": unit, "estimate10": 2.7}
        )
    assert forecast_sources.read(hass, "solcast_solar") == (8.7, 2.7, True)


async def test_phone_approval(hass: HomeAssistant, mock_api, calls) -> None:
    """Recommended + phone ticked: one request a day; the answers switch it on / for today."""
    from unittest.mock import patch

    from homeassistant.util import dt as dt_util

    from custom_components.solar_forecast_free.battery import REC_RECOMMENDED

    sent: list[dict] = []

    async def phone(call: ServiceCall) -> None:
        sent.append(dict(call.data))

    hass.services.async_register("notify", "mobile_app_test_phone", phone)
    entry = await _setup(hass, approve_notify=["mobile_app_test_phone", "mobile_app_missing"])
    opt = entry.runtime_data.optimizer
    assert opt.approve_services() == ["mobile_app_test_phone"]
    opt.recommendation = {
        "state": REC_RECOMMENDED,
        "expected_gain_kwh": 3.2,
        "expected_gain_money": 2.4,
    }
    with patch("custom_components.solar_forecast_free.optimizer.is_up", return_value=True):
        await opt._recommend_notification()  # noqa: SLF001
        await opt._recommend_notification()  # noqa: SLF001 - not twice the same day
    await hass.async_block_till_done()
    asks = [s for s in sent if "actions" in s.get("data", {})]
    assert len(asks) == 1
    actions = [a["action"] for a in asks[0]["data"]["actions"]]
    assert actions == [f"DYNBAT_{w}_{entry.entry_id}" for w in ("ON", "TODAY", "NO")]
    assert not opt.enabled

    hass.bus.async_fire("mobile_app_notification_action", {"action": f"DYNBAT_NO_{entry.entry_id}"})
    await hass.async_block_till_done()
    assert not opt.enabled
    hass.bus.async_fire("mobile_app_notification_action", {"action": "DYNBAT_ON_other"})
    await hass.async_block_till_done()
    assert not opt.enabled

    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": f"DYNBAT_TODAY_{entry.entry_id}"}
    )
    await hass.async_block_till_done()
    assert opt.enabled
    assert opt.only_today == dt_util.now().date().isoformat()
    await opt._sunset()  # noqa: SLF001 - "only today" ends at sunset
    assert not opt.enabled
    assert opt.only_today is None

    hass.bus.async_fire("mobile_app_notification_action", {"action": f"DYNBAT_ON_{entry.entry_id}"})
    await hass.async_block_till_done()
    assert opt.enabled
    assert opt.only_today is None
    assert await opt.async_ask_approval(test=True) == 1


async def test_three_inverters_share_the_charge(hass: HomeAssistant, mock_api, calls) -> None:
    """Three inverters with a battery each: totals, and one global power split by need."""
    lims = ["number.inv2_max_charge", "number.inv3_max_charge"]
    for eid in lims:
        hass.states.async_set(
            eid, "5000", {"min": 0, "max": 5000, "step": 1, "unit_of_measurement": "W"}
        )
    hass.states.async_set(
        LIMIT, "5000", {"min": 0, "max": 5000, "step": 1, "unit_of_measurement": "W"}
    )
    hass.states.async_set("sensor.soc", "20", {"unit_of_measurement": "%"})  # needs 8 kWh
    hass.states.async_set("sensor.soc2", "60", {"unit_of_measurement": "%"})  # needs 4 kWh
    hass.states.async_set("sensor.soc3", "100", {"unit_of_measurement": "%"})  # full
    hass.states.async_set("sensor.bp2", "500", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.bp3", "-200", {"unit_of_measurement": "W"})
    entry = await _setup(
        hass,
        capacity_kwh=10,
        extra_batteries=[
            {"limit": lims[0], "soc": "sensor.soc2", "power": "sensor.bp2", "capacity_kwh": 10},
            {"limit": lims[1], "soc": "sensor.soc3", "power": "sensor.bp3", "invert": True},
        ],
    )
    opt = entry.runtime_data.optimizer
    assert opt.max_charge_w == 15000
    assert opt.capacity_kwh == 30
    assert opt.soc_now() == pytest.approx(60)
    assert opt.battery_power_now() == pytest.approx(1000 + 500 + 200)
    assert opt.limit_now_w() == 15000

    written: dict[str, float] = {}

    async def route(call: ServiceCall) -> None:
        eid = call.data["entity_id"]
        written[eid] = call.data["value"]
        hass.states.async_set(eid, str(call.data["value"]), dict(hass.states.get(eid).attributes))

    hass.services.async_register("number", "set_value", route)
    await opt._set_limit(6000)  # noqa: SLF001
    assert written == {LIMIT: 4000, lims[0]: 2000, lims[1]: 0}
    assert opt.limit_now_w() == 6000
    assert opt.last_set[1] == 6000
    # one inverter offline: the others take its part, the error is shown
    hass.states.async_set(lims[0], "unavailable")
    written.clear()
    await opt._set_limit(6000)  # noqa: SLF001
    assert written == {LIMIT: 5000, lims[1]: 1000}
    assert "unavailable" in opt.last_error
    # back to full charge everywhere
    hass.states.async_set(
        lims[0], "0", {"min": 0, "max": 5000, "step": 1, "unit_of_measurement": "W"}
    )
    await opt._set_limit(opt.max_charge_w)  # noqa: SLF001
    assert {e: hass.states.get(e).state for e in (LIMIT, *lims)} == dict.fromkeys(
        (LIMIT, *lims), "5000"
    )
    batteries = opt.card_info()["batteries"]
    assert [b["limit"] for b in batteries] == [LIMIT, *lims]


async def test_house_only_with_three_batteries(hass: HomeAssistant, mock_api, calls) -> None:
    """The house's discharge is shared by what each battery still holds, then restored."""
    ds = ["number.d1", "number.d2", "number.d3"]
    for eid in ds:
        hass.states.async_set(
            eid, "5000", {"min": 0, "max": 5000, "step": 1, "unit_of_measurement": "W"}
        )
    for eid in ("number.l2", "number.l3"):
        hass.states.async_set(
            eid, "5000", {"min": 0, "max": 5000, "step": 1, "unit_of_measurement": "W"}
        )
    hass.states.async_set("sensor.soc", "60", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.soc2", "60", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.soc3", "10", {"unit_of_measurement": "%"})  # empty
    entry = await _setup(
        hass,
        capacity_kwh=10,
        discharge_limit_entity=ds[0],
        house_meter_separate=True,
        house_meter_entity="sensor.house",
        extra_batteries=[
            {"limit": "number.l2", "soc": "sensor.soc2", "discharge": ds[1]},
            {"limit": "number.l3", "soc": "sensor.soc3", "discharge": ds[2]},
        ],
    )
    opt = entry.runtime_data.optimizer

    async def route(call: ServiceCall) -> None:
        eid = call.data["entity_id"]
        hass.states.async_set(eid, str(call.data["value"]), dict(hass.states.get(eid).attributes))

    hass.services.async_register("number", "set_value", route)
    hass.states.async_set("sensor.house", "1850", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.car", "7200", {"unit_of_measurement": "W"})
    await opt.async_set_house_only(True)
    assert [hass.states.get(e).state for e in ds] == ["1000", "1000", "0"]
    assert opt.discharge_normal == dict.fromkeys(ds, 5000)
    hass.states.async_set("sensor.car", "0", {"unit_of_measurement": "W"})
    await opt.async_house_tick()
    assert [hass.states.get(e).state for e in ds] == ["5000"] * 3
    assert not opt.house_only_active


async def test_charge_limit_in_amperes(hass: HomeAssistant, mock_api, calls) -> None:
    """Solis / Deye / GoodWe: the limit is in A, turned into W with the battery voltage."""
    amp = "number.solis_max_charge_current"
    hass.states.async_set(amp, "100", {"min": 0, "max": 100, "step": 1, "unit_of_measurement": "A"})
    hass.states.async_set("sensor.bat_v", "52.0", {"unit_of_measurement": "V"})
    entry = await _setup(hass, charge_limit_entity=amp, battery_voltage_entity="sensor.bat_v")
    opt = entry.runtime_data.optimizer
    assert opt.max_charge_w == 5200
    assert opt.limit_now_w() == 5200
    seen: list = []

    async def route(call: ServiceCall) -> None:
        seen.append(call.data["value"])
        eid = call.data["entity_id"]
        hass.states.async_set(eid, str(call.data["value"]), dict(hass.states.get(eid).attributes))

    hass.services.async_register("number", "set_value", route)
    await opt._set_limit(2200)  # noqa: SLF001
    assert seen == [42]  # 2200 W / 52 V
    await opt._set_limit(2210)  # noqa: SLF001
    assert seen == [42]  # the same amperes: not written again
    # no voltage: nothing is written and the reason is shown
    hass.states.async_set("sensor.bat_v", "unavailable")
    await opt._set_limit(1000)  # noqa: SLF001
    assert seen == [42]
    assert "voltage" in opt.last_error


async def test_options_detect_again(hass: HomeAssistant, mock_api, calls) -> None:
    """In the options, "Detect again" brings the form back with only the new things filled."""
    hass.states.async_set("number.l2", "5000", {"unit_of_measurement": "W", "max": 5000})
    entry = await _setup(hass)
    found = {
        "charge_limit_entity": LIMIT,
        "battery_soc_entity": "sensor.other_soc",
        "discharge_limit_entity": "number.discharge",
        "extra_batteries": [{"limit": "number.l2", "soc": "sensor.soc2"}],
    }
    from unittest.mock import patch

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "battery"}
    )
    with patch(
        "custom_components.solar_forecast_free.detect.detect_entities",
        return_value={"found": found},
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {**BATTERY, "detect_again": True}
        )
    assert result["type"] is FlowResultType.FORM
    assert "discharge_limit_entity" in result["description_placeholders"]["found"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], BATTERY)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    opts = entry.options
    assert opts["battery_soc_entity"] == "sensor.soc"  # kept
    assert opts["extra_batteries"] == [{"limit": "number.l2", "soc": "sensor.soc2"}]
    assert "detect_again" not in opts


async def test_night_plan_runs_on_the_real_optimizer(hass: HomeAssistant, mock_api, calls) -> None:
    from freezegun.api import freeze_time
    from homeassistant.util import dt as dt_util

    entry = await _setup(hass, night_discharge=True, night_discharge_reserve_soc=25)
    opt = entry.runtime_data.optimizer
    with freeze_time(dt_util.utcnow().replace(hour=20, minute=0)):
        plan = opt.night.compute()
    info = opt.card_info()["night"]
    assert info["on"] is True and info["reserve_soc"] == 25
    assert plan is not None and plan["soc_now"] == 50 and plan["morning_soc"] < 50
    assert plan["needed"] is False  # the test forecast cuts nothing


async def test_night_discharge_switched_from_the_page(
    hass: HomeAssistant, mock_api, calls, hass_ws_client
) -> None:
    entry = await _setup(hass)
    capacity = entry.runtime_data.optimizer.cfg.get("capacity_kwh")
    client = await hass_ws_client(hass)
    await client.send_json(
        {"id": 1, "type": "solar_forecast_free/night", "entry_id": entry.entry_id, "action": "on"}
    )
    res = await client.receive_json()
    assert res["success"] and res["result"]["on"] is True
    await hass.async_block_till_done()
    opt = entry.runtime_data.optimizer
    assert opt.night.on is True
    assert opt.cfg.get("capacity_kwh") == capacity  # the other settings are kept
    await client.send_json(
        {"id": 2, "type": "solar_forecast_free/night", "entry_id": entry.entry_id, "action": "off"}
    )
    assert (await client.receive_json())["result"]["on"] is False
    await hass.async_block_till_done()
    assert entry.runtime_data.optimizer.night.on is False


async def test_voltage_guard_on_the_real_optimizer(hass: HomeAssistant, mock_api, calls) -> None:
    hass.states.async_set("sensor.grid_v", "238", {"unit_of_measurement": "V"})
    hass.states.async_set("number.feed", "7200", {"unit_of_measurement": "W"})
    entry = await _setup(
        hass,
        voltage_guard="manual",
        grid_voltage_entities=["sensor.grid_v"],
        feed_limit_entity="number.feed",
    )
    info = entry.runtime_data.optimizer.card_info()["voltage"]
    assert info["configured"] and info["mode"] == "manual"
    assert info["voltage"] == 238 and info["trip_v"] == 253 and info["feed_limit_w"] == 7200
    hass.states.async_set("sensor.grid_v", "239", {"unit_of_measurement": "V"})
    await hass.async_block_till_done()


async def test_voltage_mode_from_the_page(
    hass: HomeAssistant, mock_api, calls, hass_ws_client
) -> None:
    hass.states.async_set("sensor.grid_v", "238", {"unit_of_measurement": "V"})
    hass.states.async_set("number.feed", "7200", {"unit_of_measurement": "W"})
    entry = await _setup(
        hass, grid_voltage_entities=["sensor.grid_v"], feed_limit_entity="number.feed"
    )
    client = await hass_ws_client(hass)
    await client.send_json(
        {"id": 1, "type": "solar_forecast_free/voltage", "entry_id": entry.entry_id, "mode": "auto"}
    )
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    assert entry.runtime_data.optimizer.voltage.mode() == "auto"


async def test_orientation_uses_a_year_and_the_weather_archive(
    hass: HomeAssistant, mock_api, calls, monkeypatch
) -> None:
    """One statistics query per sensor for the whole year; archive weather, 92 days if it fails."""
    from datetime import date

    from homeassistant.util import dt as dt_util

    from custom_components.solar_forecast_free.api import OpenMeteoError
    from custom_components.solar_forecast_free.const import ORIENT_DAYS

    entry = await _setup(hass)
    coord = entry.runtime_data
    monkeypatch.setattr(coord, "orient_sensors", lambda: ["sensor.pv_energy"])
    ranges, asked = [], {}

    async def actual_range(sensor, start, end):
        ranges.append((sensor, start, end))
        return {}

    async def past_range(a, b):
        asked["range"] = (a, b)
        return {"hourly": {"time": []}}

    async def past_hourly(days):
        asked["fallback"] = days
        return {"hourly": {"time": []}}

    monkeypatch.setattr(coord, "_actual_range", actual_range)
    monkeypatch.setattr(coord.client, "past_range", past_range)
    monkeypatch.setattr(coord.client, "past_hourly", past_hourly)
    await coord.async_orientation()
    a, b = (date.fromisoformat(x) for x in asked["range"])
    assert (b - a).days == ORIENT_DAYS and "fallback" not in asked
    assert [r[0] for r in ranges] == ["sensor.pv_energy"]  # one query for the whole year
    assert ranges[0][2] > dt_util.start_of_local_day()  # today's production included

    async def archive_down(a, b):
        raise OpenMeteoError("archive down")

    monkeypatch.setattr(coord.client, "past_range", archive_down)
    await coord.async_orientation()
    assert asked["fallback"] == 92
