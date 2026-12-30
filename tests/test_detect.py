"""Finding the battery entities in Home Assistant."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.solar_forecast_free.detect import detect_entities

# A Huawei installation (names as the huawei_solar integration makes them),
# with phones, room sensors, plugs, the car and a garage meter around it.
HUAWEI = {
    "number.inverter_maximum_charging_power": ("number", None, "W"),
    "number.inverter_maximum_discharging_power": ("number", None, "W"),
    "number.inverter_power_derating": ("number", None, "W"),
    "number.emma_maximum_feed_grid_power": ("number", None, "W"),
    "number.inverter_grid_charge_maximum_power": ("number", None, "W"),
    "number.emma_maximum_power_for_charging_batteries_from_grid": ("number", None, "W"),
    "number.charger_scheduled_charging_power": ("number", None, "kW"),
    "number.inverter_end_of_charge_soc": ("number", None, "%"),
    "number.inverter_backup_power_soc": ("number", None, "%"),
    "number.batteries_end_of_discharge_soc": ("number", None, "%"),
    "number.inverter_grid_charge_cutoff_soc": ("number", None, "%"),
    "sensor.batteries_state_of_capacity": ("sensor", "battery", "%"),
    "sensor.batteries_charge_discharge_power": ("sensor", "power", "W"),
    "sensor.battery_1_charge_discharge_power": ("sensor", "power", "W"),
    "sensor.battery_1_pack_1_charge_discharge_power": ("sensor", "power", "W"),
    "sensor.batteries_maximum_charge_power": ("sensor", "power", "W"),
    "sensor.emma_battery_charge_discharge_power": ("sensor", "power", "W"),
    "sensor.emma_feed_in_power": ("sensor", "power", "W"),
    "sensor.emma_load_power": ("sensor", "power", "W"),
    "sensor.inverter_input_power": ("sensor", "power", "W"),
    "sensor.charger_maximum_charging_power": ("sensor", "power", "kW"),
    "sensor.charger_rated_power": ("sensor", "power", "kW"),
}
OTHERS = {
    "sensor.phone_battery_level": ("sensor", "battery", "%"),
    "sensor.bedroom_sensor_battery": ("sensor", "battery", "%"),
    "sensor.car_battery_level": ("sensor", "battery", "%"),
    "sensor.car_ev_charging_power": ("sensor", "power", "kW"),
    "sensor.garage_meter_power": ("sensor", "power", "W"),
    "sensor.garage_meter_phase_a_power": ("sensor", "power", "kW"),
    "sensor.garage_light_power": ("sensor", "power", "W"),
    "sensor.hot_water_pump_power": ("sensor", "power", "W"),
    "sensor.pool_heater_power": ("sensor", "power", "W"),
    "sensor.clima_power": ("sensor", "power", "W"),
    "sensor.boiler_modulation_power": ("sensor", "power", "kW"),
    "sensor.computer_power": ("sensor", "power", "W"),
    "sensor.meteractivepower": ("sensor", "power", "W"),
}


def _add(hass: HomeAssistant, entities: dict, platform: str, entry_id: str | None) -> None:
    reg = er.async_get(hass)
    for entity_id, (domain, dc, unit) in entities.items():
        reg.async_get_or_create(
            domain,
            platform,
            entity_id,
            suggested_object_id=entity_id.split(".", 1)[1],
            config_entry=None
            if entry_id is None
            else hass.config_entries.async_get_entry(entry_id),
        )
        attrs = {"unit_of_measurement": unit}
        if dc:
            attrs["device_class"] = dc
        hass.states.async_set(entity_id, "1", attrs)


async def test_detects_a_huawei_installation(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _add(hass, HUAWEI, "huawei_solar", entry.entry_id)
    _add(hass, OTHERS, "other", None)
    res = detect_entities(hass)
    f = res["found"]
    assert f["charge_limit_entity"] == "number.inverter_maximum_charging_power"
    assert f["battery_soc_entity"] == "sensor.batteries_state_of_capacity"
    assert f["battery_power_entity"] == "sensor.batteries_charge_discharge_power"
    assert f["battery_power_invert"] is False
    assert f["grid_export_entity"] == "sensor.emma_feed_in_power"
    assert f["grid_export_invert"] is False
    assert f["car_charger_entity"] == "sensor.garage_meter_power"
    alts = [a["entity_id"] for a in res["alternatives"]["car_charger_entity"]]
    assert "sensor.car_ev_charging_power" in alts
    assert "sensor.charger_rated_power" not in alts
    assert "sensor.garage_light_power" not in alts
    extras = f["extra_load_entities"]
    assert {
        "sensor.hot_water_pump_power",
        "sensor.pool_heater_power",
        "sensor.clima_power",
    } <= set(extras)
    assert "sensor.boiler_modulation_power" not in extras
    assert "sensor.computer_power" not in extras
    assert f["discharge_limit_entity"] == "number.inverter_maximum_discharging_power"
    assert f["pv_limit_entity"] == "number.inverter_power_derating"
    assert f["backup_soc_entity"] == "number.inverter_backup_power_soc"
    assert f["min_soc_entity"] == "number.batteries_end_of_discharge_soc"
    assert f["max_soc_entity"] == "number.inverter_end_of_charge_soc"
    assert res["signs_known"] is True


async def test_deye_signs_and_grid_meter(hass: HomeAssistant) -> None:
    _add(
        hass,
        {
            "number.deye_battery_max_charging_power": ("number", None, "W"),
            "sensor.deye_battery_soc": ("sensor", "battery", "%"),
            "sensor.deye_battery_power": ("sensor", "power", "W"),
            "sensor.deye_grid_power": ("sensor", "power", "W"),
            "sensor.deye_grid_power_l1": ("sensor", "power", "W"),
            "number.deye_battery_shutdown_soc": ("number", None, "%"),
            "number.deye_battery_restart_soc": ("number", None, "%"),
        },
        "solarman",
        None,
    )
    f = detect_entities(hass)["found"]
    assert f["charge_limit_entity"] == "number.deye_battery_max_charging_power"
    assert f["battery_soc_entity"] == "sensor.deye_battery_soc"
    assert f["battery_power_entity"] == "sensor.deye_battery_power"
    assert f["battery_power_invert"] is True
    assert f["grid_export_entity"] == "sensor.deye_grid_power"
    assert f["grid_export_invert"] is True
    assert f["min_soc_entity"] == "number.deye_battery_shutdown_soc"


async def test_nothing_to_find(hass: HomeAssistant) -> None:
    _add(hass, {"sensor.phone_battery_level": ("sensor", "battery", "%")}, "mobile_app", None)
    res = detect_entities(hass)
    assert res["found"] == {}


async def test_export_sign_checked_at_night(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _add(hass, HUAWEI, "huawei_solar", entry.entry_id)
    hass.states.async_set("sun.sun", "below_horizon", {"elevation": -20})
    hass.states.async_set(
        "sensor.batteries_charge_discharge_power",
        "8",
        {"unit_of_measurement": "W", "device_class": "power"},
    )
    hass.states.async_set(
        "sensor.emma_feed_in_power", "637", {"unit_of_measurement": "W", "device_class": "power"}
    )
    res = detect_entities(hass)
    assert res["found"]["grid_export_entity"] == "sensor.emma_feed_in_power"
    assert res["found"]["grid_export_invert"] is True
    assert "sign checked" in res["why"]["grid_export_entity"]


def _huawei_three(
    hass: HomeAssistant,
    entry,
    devices: bool,
    inverters=(1, 2, 3),
    batteries=(1, 2, 3),
    bare_limit=False,
) -> None:
    """Huawei inverters behind a SmartGuard; `batteries` = the ones with a battery."""
    from homeassistant.helpers import device_registry as dr

    reg = er.async_get(hass)
    dev = dr.async_get(hass)
    guard = dev.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("huawei_solar", "guard")}, name="SmartGuard"
    )
    made: dict = {}
    for n in inverters:
        suf = "" if n == 1 else f"_{n}"
        inv = dev.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("huawei_solar", f"inv{n}")},
            name="Inverter",
            via_device_id=made["inv1"].id if n > 1 else guard.id,
        )
        made[f"inv{n}"] = inv
        bat = dev.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("huawei_solar", f"bat{n}")},
            name="Batteries",
            via_device_id=inv.id,
        )
        pack = dev.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("huawei_solar", f"pack{n}")},
            name="Battery 1",
            via_device_id=bat.id,
        )
        rows = {
            f"number.inverter_maximum_charging_power{suf}": ("W", None, inv, "5000"),
            f"number.inverter_maximum_discharging_power{suf}": ("W", None, inv, "5000"),
            f"number.inverter_power_derating{suf}": ("W", None, inv, "10000"),
            f"number.inverter_grid_charge_maximum_power{suf}": ("W", None, inv, "5000"),
            f"number.inverter_end_of_charge_soc{suf}": ("%", None, inv, "100"),
            f"sensor.batteries_state_of_capacity{suf}": ("%", "battery", bat, str(20 * n)),
            f"sensor.batteries_charge_discharge_power{suf}": ("W", "power", bat, "100"),
            f"sensor.batteries_rated_capacity{suf}": ("Wh", "energy", bat, str(5000 * n)),
            f"sensor.battery_1_state_of_capacity{suf}": ("%", "battery", pack, "50"),
            f"sensor.battery_1_charge_discharge_power{suf}": ("W", "power", pack, "100"),
            f"sensor.inverter_input_power{suf}": ("W", "power", inv, str(1000 * n)),
            f"sensor.inverter_daily_yield{suf}": ("kWh", "energy", inv, str(2 * n)),
            f"sensor.inverter_pv_1_power{suf}": ("W", "power", inv, "500"),
        }
        if n not in batteries:
            keep = ("power_derating", "input_power", "daily_yield") + (
                ("maximum_charging_power",) if bare_limit else ()
            )
            rows = {k: v for k, v in rows.items() if any(w in k for w in keep)}
        for eid, (unit, dc, device, value) in rows.items():
            reg.async_get_or_create(
                eid.split(".")[0],
                "huawei_solar",
                eid,
                suggested_object_id=eid.split(".", 1)[1],
                config_entry=entry,
                device_id=device.id if devices else None,
            )
            attrs = {"unit_of_measurement": unit}
            if dc:
                attrs["device_class"] = dc
            hass.states.async_set(eid, value, attrs)
    for eid, unit in (
        ("sensor.smartguard_battery_charge_discharge_power", "W"),
        ("number.smartguard_maximum_charging_power", "W"),
        ("sensor.smartguard_state_of_capacity", "%"),
    ):
        reg.async_get_or_create(
            eid.split(".")[0],
            "huawei_solar",
            eid,
            suggested_object_id=eid.split(".", 1)[1],
            config_entry=entry,
            device_id=guard.id if devices else None,
        )
        hass.states.async_set(eid, "1", {"unit_of_measurement": unit})


@pytest.mark.parametrize("devices", [True, False])
async def test_detects_three_inverters_with_batteries(hass: HomeAssistant, devices: bool) -> None:
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _huawei_three(hass, entry, devices)
    _add(hass, OTHERS, "other", None)
    f = detect_entities(hass)["found"]
    assert f["charge_limit_entity"] == "number.inverter_maximum_charging_power"
    assert f["battery_soc_entity"] == "sensor.batteries_state_of_capacity"
    assert f["battery_power_entity"] == "sensor.batteries_charge_discharge_power"
    assert f["discharge_limit_entity"] == "number.inverter_maximum_discharging_power"
    assert f["capacity_kwh"] == 5
    assert f["extra_batteries"] == [
        {
            "limit": f"number.inverter_maximum_charging_power_{n}",
            "soc": f"sensor.batteries_state_of_capacity_{n}",
            "power": f"sensor.batteries_charge_discharge_power_{n}",
            "invert": False,
            "capacity_kwh": 5 * n,
            "discharge": f"number.inverter_maximum_discharging_power_{n}",
            "voltage": "",
        }
        for n in (2, 3)
    ]


async def test_one_inverter_has_no_extra_batteries(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _add(hass, HUAWEI, "huawei_solar", entry.entry_id)
    assert "extra_batteries" not in detect_entities(hass)["found"]


@pytest.mark.parametrize("devices", [True, False])
async def test_two_inverters_two_batteries(hass: HomeAssistant, devices: bool) -> None:
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _huawei_three(hass, entry, devices, inverters=(1, 2), batteries=(1, 2))
    f = detect_entities(hass)["found"]
    assert f["charge_limit_entity"] == "number.inverter_maximum_charging_power"
    assert [b["limit"] for b in f["extra_batteries"]] == [
        "number.inverter_maximum_charging_power_2"
    ]
    assert f["extra_batteries"][0]["soc"] == "sensor.batteries_state_of_capacity_2"


@pytest.mark.parametrize("devices", [True, False])
@pytest.mark.parametrize("battery_on", [1, 2])
@pytest.mark.parametrize("bare_limit", [False, True])
async def test_two_inverters_one_battery(
    hass: HomeAssistant, devices: bool, battery_on: int, bare_limit: bool
) -> None:
    """Only one inverter has a battery: it is the one controlled, no extra batteries."""
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _huawei_three(
        hass, entry, devices, inverters=(1, 2), batteries=(battery_on,), bare_limit=bare_limit
    )
    f = detect_entities(hass)["found"]
    suf = "" if battery_on == 1 else "_2"
    assert "extra_batteries" not in f
    assert f["battery_soc_entity"] == f"sensor.batteries_state_of_capacity{suf}"
    assert f["battery_power_entity"] == f"sensor.batteries_charge_discharge_power{suf}"
    assert f["charge_limit_entity"] == f"number.inverter_maximum_charging_power{suf}"


# Names as the integrations make them (from their source code, December 2026).
BRANDS = {
    "solis_modbus": (
        {
            "number.solis_s6_eh1p6k_max_charge_current": ("number", None, "A"),
            "number.solis_s6_eh1p6k_max_discharge_current": ("number", None, "A"),
            "number.solis_s6_eh1p6k_backup_mode_soc": ("number", None, "%"),
            "sensor.solis_s6_eh1p6k_battery_soc": ("sensor", "battery", "%"),
            "sensor.solis_s6_eh1p6k_battery_voltage": ("sensor", "voltage", "V"),
            "sensor.solis_s6_eh1p6k_battery_power": ("sensor", "power", "W"),
            "sensor.solis_s6_eh1p6k_battery_power_net": ("sensor", "power", "W"),
            "sensor.solis_s6_eh1p6k_grid_power_net": ("sensor", "power", "W"),
            "sensor.solis_s6_eh1p6k_grid_export_power": ("sensor", "power", "W"),
        },
        "number.solis_s6_eh1p6k_max_charge_current",
        "sensor.solis_s6_eh1p6k_battery_soc",
        "sensor.solis_s6_eh1p6k_battery_power_net",
        "sensor.solis_s6_eh1p6k_battery_voltage",
        True,
        "number.solis_s6_eh1p6k_max_discharge_current",
    ),
    "solarman": (
        {
            "number.deye_battery_max_charging_current": ("number", None, "A"),
            "number.deye_battery_max_discharging_current": ("number", None, "A"),
            "sensor.deye_battery": ("sensor", "battery", "%"),
            "sensor.deye_battery_voltage": ("sensor", "voltage", "V"),
            "sensor.deye_battery_power": ("sensor", "power", "W"),
            "sensor.deye_grid_power": ("sensor", "power", "W"),
        },
        "number.deye_battery_max_charging_current",
        "sensor.deye_battery",
        "sensor.deye_battery_power",
        "sensor.deye_battery_voltage",
        True,
        "number.deye_battery_max_discharging_current",
    ),
    "goodwe": (
        {
            "number.goodwe_battery_charge_current_limit": ("number", None, "A"),
            "number.goodwe_battery_discharge_depth": ("number", None, "%"),
            "sensor.goodwe_battery_state_of_charge": ("sensor", "battery", "%"),
            "sensor.goodwe_battery_voltage": ("sensor", "voltage", "V"),
            "sensor.goodwe_battery_power": ("sensor", "power", "W"),
        },
        "number.goodwe_battery_charge_current_limit",
        "sensor.goodwe_battery_state_of_charge",
        "sensor.goodwe_battery_power",
        "sensor.goodwe_battery_voltage",
        True,
        None,
    ),
    "solax_modbus": (
        {
            "number.solax_battery_charge_max_current": ("number", None, "A"),
            "number.solax_battery_discharge_max_current": ("number", None, "A"),
            "sensor.solax_battery_capacity": ("sensor", "battery", "%"),
            "sensor.solax_battery_voltage_charge": ("sensor", "voltage", "V"),
            "sensor.solax_battery_power_charge": ("sensor", "power", "W"),
            "sensor.solax_grid_feed_in_power": ("sensor", "power", "W"),
        },
        "number.solax_battery_charge_max_current",
        "sensor.solax_battery_capacity",
        "sensor.solax_battery_power_charge",
        "sensor.solax_battery_voltage_charge",
        False,
        "number.solax_battery_discharge_max_current",
    ),
    "victron": (
        {
            "number.victron_settings_ess_maxchargecurrent": ("number", None, "A"),
            "number.victron_settings_ess_maxdischargepower": ("number", None, "W"),
            "sensor.victron_system_battery_soc": ("sensor", "battery", "%"),
            "sensor.victron_system_battery_voltage": ("sensor", "voltage", "V"),
            "sensor.victron_system_battery_power": ("sensor", "power", "W"),
        },
        "number.victron_settings_ess_maxchargecurrent",
        "sensor.victron_system_battery_soc",
        "sensor.victron_system_battery_power",
        "sensor.victron_system_battery_voltage",
        False,
        "number.victron_settings_ess_maxdischargepower",
    ),
}


@pytest.mark.parametrize("platform", list(BRANDS))
async def test_detects_other_brands(hass: HomeAssistant, platform: str) -> None:
    ents, limit, soc, power, volt, invert, discharge = BRANDS[platform]
    entry = MockConfigEntry(domain=platform)
    entry.add_to_hass(hass)
    _add(hass, ents, platform, entry.entry_id)
    _add(hass, OTHERS, "other", None)
    f = detect_entities(hass)["found"]
    assert f["charge_limit_entity"] == limit
    assert f["battery_soc_entity"] == soc
    assert f["battery_power_entity"] == power
    assert f["battery_voltage_entity"] == volt
    assert f["battery_power_invert"] is invert
    assert f.get("discharge_limit_entity") == discharge


async def test_two_solis_inverters(hass: HomeAssistant) -> None:
    """Two Solis of the same model: the second one's entities end in _2."""
    entry = MockConfigEntry(domain="solis_modbus")
    entry.add_to_hass(hass)
    ents = BRANDS["solis_modbus"][0]
    _add(hass, ents, "solis_modbus", entry.entry_id)
    _add(hass, {k + "_2": v for k, v in ents.items()}, "solis_modbus", entry.entry_id)
    f = detect_entities(hass)["found"]
    assert f["charge_limit_entity"] == "number.solis_s6_eh1p6k_max_charge_current"
    (extra,) = f["extra_batteries"]
    assert extra["limit"] == "number.solis_s6_eh1p6k_max_charge_current_2"
    assert extra["soc"] == "sensor.solis_s6_eh1p6k_battery_soc_2"
    assert extra["power"] == "sensor.solis_s6_eh1p6k_battery_power_net_2"
    assert extra["voltage"] == "sensor.solis_s6_eh1p6k_battery_voltage_2"
    assert extra["discharge"] == "number.solis_s6_eh1p6k_max_discharge_current_2"
    assert extra["invert"] is True


async def test_detect_again_adds_only_what_is_new(hass: HomeAssistant) -> None:
    """A second inverter added after setup: its battery is added, the rest stays."""
    from custom_components.solar_forecast_free.detect import merge_new

    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _huawei_three(hass, entry, True, inverters=(1, 2), batteries=(1, 2))
    current = {
        "charge_limit_entity": "number.inverter_maximum_charging_power",
        "battery_soc_entity": "sensor.my_soc",  # chosen by hand: stays
        "battery_power_entity": "sensor.batteries_charge_discharge_power",
    }
    new, added = merge_new(current, detect_entities(hass)["found"])
    assert "battery_soc_entity" not in new
    assert new["discharge_limit_entity"] == "number.inverter_maximum_discharging_power"
    assert [b["limit"] for b in new["extra_batteries"]] == [
        "number.inverter_maximum_charging_power_2"
    ]
    assert "battery number.inverter_maximum_charging_power_2" in added
    # run again with the result saved: nothing more
    again, more = merge_new({**current, **new}, detect_entities(hass)["found"])
    assert "extra_batteries" not in again and not any(a.startswith("battery") for a in more)
    # set up on inverter 2 alone, inverter 1 appears: inverter 1 is added as another battery
    solo = {"charge_limit_entity": "number.inverter_maximum_charging_power_2"}
    new, _ = merge_new(solo, detect_entities(hass)["found"])
    assert [b["limit"] for b in new["extra_batteries"]] == [
        "number.inverter_maximum_charging_power"
    ]
    assert "battery_soc_entity" not in new  # it belongs to inverter 1, not to the one set


@pytest.mark.parametrize("devices", [True, False])
async def test_detects_every_inverters_solar_power(hass: HomeAssistant, devices) -> None:
    """Three inverters (one without a battery): one solar power + yield each, hub left out."""
    from custom_components.solar_forecast_free.detect import detect_entities

    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    _huawei_three(hass, entry, devices, batteries=(1, 2))
    reg = er.async_get(hass)
    reg.async_get_or_create(
        "sensor", "huawei_solar", "emma_pv", suggested_object_id="emma_pv_power", config_entry=entry
    )
    hass.states.async_set(
        "sensor.emma_pv_power", "6000", {"unit_of_measurement": "W", "device_class": "power"}
    )
    await hass.async_block_till_done()
    found = detect_entities(hass)["found"]
    assert found["pv_power_entity"] == "sensor.inverter_input_power"
    assert found["pv_energy_entity"] == "sensor.inverter_daily_yield"
    assert [i["pv"] for i in found["extra_inverters"]] == [
        "sensor.inverter_input_power_2",
        "sensor.inverter_input_power_3",
    ]
    assert found["extra_inverters"][1]["energy"] == "sensor.inverter_daily_yield_3"


async def test_merge_adds_new_inverters_only() -> None:
    from custom_components.solar_forecast_free.detect import merge_new

    current = {
        "pv_power_entity": "sensor.a",
        "extra_inverters": [{"pv": "sensor.b", "energy": "", "name": ""}],
    }
    found = {
        "pv_power_entity": "sensor.a",
        "pv_energy_entity": "sensor.a_yield",
        "extra_inverters": [
            {"pv": "sensor.b", "energy": "x", "name": ""},
            {"pv": "sensor.c", "energy": "", "name": "Inv 3"},
        ],
    }
    new, added = merge_new(current, found)
    assert [i["pv"] for i in new["extra_inverters"]] == ["sensor.b", "sensor.c"]
    assert new["pv_energy_entity"] == "sensor.a_yield"
    assert "inverter Inv 3" in added
