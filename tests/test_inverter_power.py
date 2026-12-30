"""The inverter power read from Home Assistant."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.solar_forecast_free.inverter_power import read_inverter_kw


async def test_from_rated_power_sensors(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    reg, devs = er.async_get(hass), dr.async_get(hass)
    for n, watts in ((1, 10000), (2, 8000)):
        dev = devs.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={("huawei_solar", f"i{n}")}, name="Inverter"
        )
        eid = f"sensor.inverter_rated_power_{n}"
        reg.async_get_or_create(
            "sensor",
            "huawei_solar",
            f"r{n}",
            suggested_object_id=eid[7:],
            config_entry=entry,
            device_id=dev.id,
        )
        hass.states.async_set(eid, str(watts), {"unit_of_measurement": "W"})
    res = read_inverter_kw(hass)
    assert res == {"kw": 18.0, "source": "sensors", "items": res["items"]}
    assert len(res["items"]) == 2


async def test_from_the_model_name(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    devs = dr.async_get(hass)
    devs.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("huawei_solar", "a")},
        name="Inverter",
        model="SUN2000-10KTL-M1",
    )
    devs.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("huawei_solar", "b")},
        name="Batteries",
        model="LUNA2000-5-S0",
    )
    devs.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("huawei_solar", "c")},
        name="EMMA",
        model="EMMA-A02",
    )
    res = read_inverter_kw(hass)
    assert res is not None and res["kw"] == 10.0 and res["source"] == "model"


async def test_nothing_known(hass: HomeAssistant) -> None:
    assert read_inverter_kw(hass) is None
