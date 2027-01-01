"""Panels grouped by orientation from their optimizers."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_orient as T  # noqa: E402

from custom_components.solar_forecast_free import optimizers, orient  # noqa: E402
from custom_components.solar_forecast_free.solar import Plane  # noqa: E402


def _panels(weather, layout, noise=0.0):
    import random

    random.seed(1)
    data, opts = {}, []
    n = 0
    for az, tilt, count, factor in layout:
        one = T._measured(weather, [Plane(azimuth=az, tilt=tilt, kwp=0.45)])
        for _ in range(count):
            n += 1
            eid = f"sensor.opt{n}_output_power"
            data[eid] = {
                d: {k: v * factor * (1 + random.gauss(0, noise)) for k, v in h.items()}
                for d, h in one.items()
            }
            opts.append(
                {"device": f"d{n}", "name": f"OPT{n}", "power": eid, "energy": None, "wp": 450}
            )
    return opts, data


def _fit(weather):
    return lambda actual: orient.fit(
        [{"azimuth": 180, "tilt": 30, "kwp": 1.0}], T.PARAMS, T.LAT, T.LON, weather, actual, None
    )


def test_two_roofs_and_a_weak_panel() -> None:
    weather = orient.weather_hours(T._weather_block(5), T.LAT, T.LON)
    opts, data = _panels(
        weather, [(100, 30, 10, 1.0), (260, 20, 5, 1.0), (260, 20, 1, 0.6)], noise=0.04
    )
    res = optimizers.analyse(opts, data, weather, _fit(weather), None)
    g = res["groups"]
    assert [x["panels"] for x in g] == [10, 6]
    assert abs(g[0]["azimuth"] - 100) <= 10 and abs(g[1]["azimuth"] - 260) <= 10
    assert g[0]["kwp"] == 4.5 and g[1]["kwp"] == 2.7
    assert [w["name"] for w in res["weak"]] == ["OPT16"]


def test_one_roof_is_one_group() -> None:
    weather = orient.weather_hours(T._weather_block(5), T.LAT, T.LON)
    opts, data = _panels(weather, [(180, 35, 12, 1.0)], noise=0.05)
    res = optimizers.analyse(opts, data, weather, _fit(weather), None)
    assert [x["panels"] for x in res["groups"]] == [12] and res["weak"] == []


def test_no_optimizers() -> None:
    assert optimizers.analyse([], {}, {}, None, None)["reason"] == "no_optimizers"


async def test_finds_huawei_optimizers(hass) -> None:
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="huawei_solar")
    entry.add_to_hass(hass)
    devs, reg = dr.async_get(hass), er.async_get(hass)
    for name, model in (
        ("NS1", "SUN2000-450W-P2"),
        ("NS2", "SUN2000-600W-P"),
        ("INV", "SUN2000-8K-LC0"),
    ):
        d = devs.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("huawei_solar", name)},
            name=name,
            model=model,
        )
        for kind in ("output_power", "total_energy"):
            reg.async_get_or_create(
                "sensor",
                "huawei_solar",
                f"{name}{kind}",
                suggested_object_id=f"{name.lower()}_{kind}",
                config_entry=entry,
                device_id=d.id,
            )
    found = optimizers.find_optimizers(hass)
    assert [(o["name"], o["wp"], o["power"], o["energy"]) for o in found] == [
        ("NS1", 450, "sensor.ns1_output_power", "sensor.ns1_total_energy"),
        ("NS2", 600, "sensor.ns2_output_power", "sensor.ns2_total_energy"),
    ]


async def test_finds_microinverters_of_other_brands(hass) -> None:
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    devs, reg = dr.async_get(hass), er.async_get(hass)
    env = MockConfigEntry(domain="enphase_envoy")
    env.add_to_hass(hass)
    for n in range(3):  # Enphase: one microinverter per panel, no Wp in the model
        d = devs.async_get_or_create(
            config_entry_id=env.entry_id,
            identifiers={("enphase_envoy", f"m{n}")},
            name=f"Inverter 12200{n}",
            model="IQ7PLUS-72-2-INT",
        )
        reg.async_get_or_create(
            "sensor",
            "enphase_envoy",
            f"m{n}",
            suggested_object_id=f"inverter_12200{n}_power",
            config_entry=env,
            device_id=d.id,
        )
        hass.states.async_set(
            f"sensor.inverter_12200{n}_power", "210", {"unit_of_measurement": "W"}
        )
    dtu = MockConfigEntry(domain="opendtu")
    dtu.add_to_hass(hass)
    for n in range(2):  # Hoymiles HM-1500: four panels on one microinverter
        d = devs.async_get_or_create(
            config_entry_id=dtu.entry_id,
            identifiers={("opendtu", f"h{n}")},
            name=f"HM{n}",
            model="HM-1500",
        )
        for ch in range(1, 5):
            oid = f"hm{n}_ch{ch}_power"
            reg.async_get_or_create(
                "sensor", "opendtu", oid, suggested_object_id=oid, config_entry=dtu, device_id=d.id
            )
        reg.async_get_or_create(
            "sensor",
            "opendtu",
            f"hm{n}ac",
            suggested_object_id=f"hm{n}_power",
            config_entry=dtu,
            device_id=d.id,
        )
    plug = MockConfigEntry(domain="shelly")
    plug.add_to_hass(hass)
    d = devs.async_get_or_create(
        config_entry_id=plug.entry_id,
        identifiers={("shelly", "p")},
        name="Plug",
        model="Plus Plug S",
    )
    reg.async_get_or_create(
        "sensor",
        "shelly",
        "pp",
        suggested_object_id="plug_power",
        config_entry=plug,
        device_id=d.id,
    )
    found = optimizers.find_optimizers(hass)
    names = [o["name"] for o in found]
    assert len([n for n in names if n.startswith("Inverter 12200")]) == 3
    assert len([n for n in names if n.startswith("HM")]) == 8  # 2 × 4 channels
    assert all(o["wp"] is None for o in found)
    assert "Plug" not in names
