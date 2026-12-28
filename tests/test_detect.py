"""Finding the battery entities in Home Assistant."""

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
