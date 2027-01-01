"""Find the entities the battery optimisation needs, from what Home Assistant has.

Only suggestions: the user checks them in the settings before saving.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_BACKUP_SOC_ENTITY,
    CONF_BAT_LIMIT_ENTITY,
    CONF_BAT_POWER_ENTITY,
    CONF_BAT_POWER_INVERT,
    CONF_BAT_SOC_ENTITY,
    CONF_BAT_VOLTAGE_ENTITY,
    CONF_CAPACITY_KWH,
    CONF_CAR_ENTITY,
    CONF_DISCHARGE_LIMIT_ENTITY,
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_INVERT,
    CONF_EXTRA_BATTERIES,
    CONF_EXTRA_INVERTERS,
    CONF_EXTRA_LOADS,
    CONF_MAX_SOC_ENTITY,
    CONF_MIN_SOC_ENTITY,
    CONF_PV_ENERGY_ENTITY,
    CONF_PV_LIMIT_ENTITY,
    CONF_PV_POWER_ENTITY,
    DOMAIN,
)

POWER_UNITS = {"w", "kw", "mw"}
# Most inverters other than Huawei limit the charge in amperes.
MAX_CHARGE_WORDS = ("maximum_charging_power", "max_charging_power", "max_charge_power")
MAX_CHARGE_CURRENT = (
    "max_charge_current",
    "max_charging_current",
    "maximum_charge_current",
    "maximum_charging_current",
    "charge_max_current",
    "maxchargecurrent",
    "battery_charge_current",
    "charge_current_limit",
)
MAX_DISCHARGE_CURRENT = (
    "max_discharge_current",
    "max_discharging_current",
    "maximum_discharge_current",
    "maximum_discharging_current",
    "discharge_max_current",
    "maxdischargecurrent",
    "discharge_current_limit",
)
CURRENT_BAD = ("timed", "time_", "bms", "force", "grid", "charger", "ev_", "car", "pv_")


def _is_limit_unit(c: _Candidate, words: tuple[str, ...]) -> bool:
    """A power limit (W), or a current limit (A) with the right name."""
    return c.unit in POWER_UNITS or (
        c.unit == "a" and _has(c, *words) and not _has(c, *CURRENT_BAD)
    )


# Integrations whose sign conventions are known.
# battery: True = the sensor is negative while charging.
# grid: True = the grid power sensor is negative while exporting.
SIGNS: dict[str, dict[str, bool]] = {
    "huawei_solar": {"battery": False, "grid": False},
    "huawei_solar_plus": {"battery": False, "grid": False},
    "solarman": {"battery": True, "grid": True},
    "solarman_modbus": {"battery": True, "grid": True},
    "deye": {"battery": True, "grid": True},
    "sunsynk": {"battery": True, "grid": True},
    "goodwe": {"battery": True, "grid": False},
    "solax_modbus": {"battery": False, "grid": False},
    "solis_modbus": {"battery": True, "grid": True},
    "victron": {"battery": False, "grid": True},
}
INVERTER_PLATFORMS = set(SIGNS) | {
    "solarman",
    "sunsynk",
    "solis",
    "fronius",
    "sma",
    "enphase_envoy",
    "growatt_server",
    "solaredge",
    "solaredge_modbus_multi",
    "foxess_modbus",
    "sungrow_modbus",
    "sungrow",
    "sofar",
    "saj",
    "growatt_local",
    "solax",
    "opendtu",
    "hoymiles",
    "apsystems",
    "modbus",  # inverters read with Home Assistant's own Modbus (e.g. Sungrow yaml)
}


@dataclass(slots=True)
class _Candidate:
    entity_id: str
    text: str
    platform: str
    config_entry: str | None
    device_class: str | None
    unit: str
    device: str | None = None


def _norm(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower())


def _candidates(hass: HomeAssistant) -> list[_Candidate]:
    reg = er.async_get(hass)
    out: list[_Candidate] = []
    for state in hass.states.async_all(("sensor", "number")):
        entry = reg.async_get(state.entity_id)
        platform = entry.platform if entry else ""
        if platform == DOMAIN:
            continue
        names = [state.entity_id, state.attributes.get("friendly_name")]
        if entry is not None:
            names += [entry.original_name, entry.name]
        out.append(
            _Candidate(
                entity_id=state.entity_id,
                text=_norm(" ".join(str(n) for n in names if n)),
                platform=platform,
                config_entry=entry.config_entry_id if entry else None,
                device_class=state.attributes.get("device_class"),
                unit=str(state.attributes.get("unit_of_measurement") or "").lower(),
                device=entry.device_id if entry else None,
            )
        )
    return out


def _has(c: _Candidate, *words: str) -> bool:
    return any(w in c.text for w in words)


def _ranked(
    items: list[tuple[float, _Candidate, str]], minimum: float
) -> list[tuple[_Candidate, str]]:
    items = [i for i in items if i[0] >= minimum]
    items.sort(key=lambda i: (-i[0], len(i[1].entity_id), i[1].entity_id))
    return [(c, w) for _, c, w in items]


def _best(
    items: list[tuple[float, _Candidate, str]], minimum: float
) -> tuple[_Candidate, str] | None:
    ranked = _ranked(items, minimum)
    return ranked[0] if ranked else None


def _bonus(c: _Candidate, inverter_entry: str | None) -> tuple[float, list[str]]:
    score, why = 0.0, []
    if c.platform in INVERTER_PLATFORMS:
        score += 2
        why.append(f"integration {c.platform}")
    if inverter_entry and c.config_entry == inverter_entry:
        score += 2
        why.append("same integration as the charge limit")
    return score, why


def _limit(cands: list[_Candidate]) -> tuple[_Candidate, str] | None:
    scored = []
    for c in cands:
        if not c.entity_id.startswith("number.") or not _is_limit_unit(c, MAX_CHARGE_CURRENT):
            continue
        if not _has(c, "charg"):
            continue
        s, why = _bonus(c, None)
        if _has(c, *MAX_CHARGE_WORDS):
            s += 5
            why.insert(0, "maximum charging power")
        elif c.unit == "a":
            s += 5
            why.insert(0, "maximum charging current (A)")
        elif _has(c, "charge_power", "charging_power", "charge_limit"):
            s += 3
            why.insert(0, "charging power limit")
        if _has(c, "batter", "inverter"):
            s += 1
        if _has(c, "discharg", "grid", "charger", "ev_", "car", "scheduled", "feed"):
            s -= 8
        if _has(c, *HUB_WORDS):
            s -= 2  # an energy manager in front of the inverters
        scored.append((s, c, ", ".join(why)))
    return _best(scored, 3)


def _limits(cands: list[_Candidate]) -> list[tuple[float, _Candidate, str]]:
    """Every battery charge-limit number, best first (one per inverter)."""
    first = _limit(cands)
    if first is None:
        return []
    scored = []
    for c in cands:
        if not c.entity_id.startswith("number.") or not _is_limit_unit(c, MAX_CHARGE_CURRENT):
            continue
        if c.platform != first[0].platform:
            continue
        if not _has(c, *MAX_CHARGE_WORDS, *MAX_CHARGE_CURRENT):
            continue
        if c.unit != first[0].unit and "a" in (c.unit, first[0].unit):
            continue
        if _has(c, "discharg", "grid", "charger", "ev_", "car", "scheduled", "feed"):
            continue
        if _has(c, *HUB_WORDS):
            continue  # an energy manager in front of the inverters, not one battery
        scored.append((0.0 if c is first[0] else 1.0, c, first[1]))
    seen: set[str] = set()
    one_each = []
    for item in sorted(scored, key=lambda i: (i[0], len(i[1].entity_id), i[1].entity_id)):
        if item[1].device and item[1].device in seen:
            continue  # one charge limit per inverter
        if item[1].device:
            seen.add(item[1].device)
        one_each.append(item)
    scored = one_each
    scored.sort(key=lambda i: (i[0], len(i[1].entity_id), i[1].entity_id))
    if not scored or scored[0][1] is not first[0]:
        scored.insert(0, (0.0, first[0], first[1]))
    return scored


HUB_WORDS = ("emma", "smartguard", "smart_guard", "sdongle", "dongle", "smartlogger")


def _suffix(entity_id: str) -> str:
    m = re.search(r"_(\d+)$", entity_id.split(".", 1)[1])
    return m.group(1) if m else ""


def _groups(
    hass: HomeAssistant, cands: list[_Candidate], limits: list[_Candidate]
) -> list[list[_Candidate]]:
    """The entities of each inverter + its battery, one list per charge limit.

    An entity belongs to the inverter whose device it is on, or whose device is
    above it (a battery device hangs from its inverter). With no devices, the
    number at the end of the entity id tells them apart (`_2`, `_3`).
    """
    devices = dr.async_get(hass)
    owners = {c.device: i for i, c in enumerate(limits) if c.device}
    use_devices = len(owners) == len(limits)
    groups: list[list[_Candidate]] = [[] for _ in limits]
    suffixes = [_suffix(c.entity_id) for c in limits]
    for c in cands:
        if _has(c, *HUB_WORDS):
            continue
        if use_devices:
            dev, seen = c.device, set()
            while dev and dev not in owners and dev not in seen:
                seen.add(dev)
                d = devices.async_get(dev)
                dev = d.via_device_id if d else None
            if dev in owners:
                groups[owners[dev]].append(c)
        elif c.platform == limits[0].platform:
            suf = _suffix(c.entity_id)
            if suf in suffixes:
                groups[suffixes.index(suf)].append(c)
    return groups


def _capacity(cands: list[_Candidate]) -> str | None:
    """Rated battery capacity in kWh, if a sensor says it."""
    for c in sorted(cands, key=lambda c: len(c.entity_id)):
        if not c.entity_id.startswith("sensor.") or c.unit not in ("wh", "kwh"):
            continue
        if not _has(c, "rated_capacity", "battery_capacity", "nominal_capacity", "usable_capacity"):
            continue
        if re.search(r"battery_\d|pack_\d", c.text):
            continue
        return c.entity_id
    return None


def _number_power(
    cands: list[_Candidate],
    inv: str | None,
    words: tuple[str, ...],
    bad: tuple[str, ...],
    label: str,
) -> tuple[_Candidate, str] | None:
    scored = []
    for c in cands:
        if not c.entity_id.startswith("number.") or not _is_limit_unit(c, MAX_DISCHARGE_CURRENT):
            continue
        if not _has(c, *words):
            continue
        s, why = _bonus(c, inv)
        s += 4
        why.insert(0, label)
        if _has(c, *bad):
            s -= 8
        scored.append((s, c, ", ".join(why)))
    return _best(scored, 4)


def _soc(cands: list[_Candidate], inv: str | None) -> tuple[_Candidate, str] | None:
    scored = []
    for c in cands:
        if not c.entity_id.startswith("sensor.") or c.unit != "%":
            continue
        s, why = _bonus(c, inv)
        if _has(c, "state_of_capacity", "state_of_charge", "_soc", "statement_of_charge"):
            s += 5
            why.insert(0, "state of charge")
        elif _has(c, "battery_capacity") and not _has(c, "rated", "nominal", "remaining"):
            s += 4
            why.insert(0, "state of charge")
        elif c.device_class == "battery" and _has(c, "batter"):
            s += 3  # e.g. Deye (solarman): "Battery" in %
        else:
            continue
        if _has(c, "end_of", "cutoff", "backup", "min_", "max_", "target"):
            s -= 6
        if _has(c, "batteries", "battery_soc"):
            s += 1
        if re.search(r"battery_\d|pack_\d", c.text):
            s -= 3
        if _has(c, "phone", "iphone", "tab_", "tablet", "watch", "car", "ev_", "vehicle"):
            s -= 8
        scored.append((s, c, ", ".join(why)))
    return _best(scored, 5)


def _battery_power(cands: list[_Candidate], inv: str | None) -> tuple[_Candidate, str] | None:
    scored = []
    for c in cands:
        if not c.entity_id.startswith("sensor.") or c.unit not in POWER_UNITS:
            continue
        if not _has(c, "batter"):
            continue
        s, why = _bonus(c, inv)
        if _has(c, "charge_discharge", "charge_and_discharge"):
            s += 5
            why.insert(0, "charge / discharge power")
        elif _has(c, "battery_power", "batteries_power"):
            s += 4
            why.insert(0, "battery power")
        else:
            continue
        if _has(c, "maximum", "minimum", "rated", "max_", "limit"):
            s -= 8
        if _has(c, "batteries"):
            s += 1
        if _has(c, "_net", "signed"):
            s += 2  # Solis: "Battery Power Net" has the sign, "Battery Power" not
        if re.search(r"battery_\d|pack_\d", c.text):
            s -= 3
        scored.append((s, c, ", ".join(why)))
    return _best(scored, 4)


def _export(cands: list[_Candidate], inv: str | None) -> tuple[_Candidate, str, bool] | None:
    scored = []
    for c in cands:
        if not c.entity_id.startswith("sensor.") or c.unit not in POWER_UNITS:
            continue
        s, why = _bonus(c, inv)
        direct = False
        if _has(c, "feed_in", "feedin", "grid_export", "export_power", "exported_power"):
            s += 6
            why.insert(0, "power sent to the grid")
            direct = True
        elif _has(
            c,
            "power_meter_active_power",
            "meter_active_power",
            "meteractivepower",
            "grid_power",
            "meter_power",
            "grid_active_power",
            "smart_meter",
            "smartmeter",
        ):
            s += 4
            why.insert(0, "grid meter power")
        else:
            continue
        if _has(
            c, "phase", "_l1", "_l2", "_l3", "limit", "maximum", "peak", "pv_", "load", "batter"
        ):
            s -= 6
        if _has(c, "garaj", "garage", "charger", "wallbox", "pompa", "piscin", "clima"):
            s -= 8
        scored.append((s, c, ", ".join(why), direct))
    best = _best([(s, c, w) for s, c, w, _ in scored], 5)
    if best is None:
        return None
    direct = next(d for _, c, _, d in scored if c is best[0])
    return best[0], best[1], direct


def _car(cands: list[_Candidate]) -> list[tuple[_Candidate, str]]:
    scored = []
    for c in cands:
        if not c.entity_id.startswith("sensor.") or c.unit not in POWER_UNITS:
            continue
        s, why = 0.0, []
        if _has(
            c,
            "wallbox",
            "charger",
            "charging_station",
            "statie",
            "garage",
            "garaj",
            "evse",
            "lektrico",
        ):
            s += 4
            why.append("charger / garage")
        elif _has(c, "ev_charging", "car_charging"):
            s += 3
            why.append("car charging power")
        else:
            continue
        if _has(c, "meter", "contor"):
            s += 1
            why.append("meter")
        if _has(
            c, "rated", "minimum", "maximum", "max_", "limit", "light", "lumina", "phase", "batter"
        ):
            s -= 8
        scored.append((s, c, ", ".join(why)))
    return _ranked(scored, 3)


SOC_SETTINGS = {
    CONF_BACKUP_SOC_ENTITY: (
        "backup power SOC",
        (
            "backup_power_soc",
            "backup_soc",
            "reserve_soc",
            "soc_reserve",
            "backup_reserve",
            "battery_reserve",
            "reserve_capacity",
        ),
        (),
    ),
    CONF_MIN_SOC_ENTITY: (
        "end of discharge SOC",
        (
            "end_of_discharge_soc",
            "discharge_cutoff_soc",
            "discharge_cut_off_soc",
            "min_soc",
            "minimum_soc",
            "battery_shutdown_soc",
            "shutdown_soc",
            "low_soc",
            "discharge_limit_soc",
            "over_discharge_soc",
        ),
        ("grid", "restart", "warning", "alarm"),
    ),
    CONF_MAX_SOC_ENTITY: (
        "end of charge SOC",
        (
            "end_of_charge_soc",
            "charge_cutoff_soc",
            "charge_cut_off_soc",
            "max_soc",
            "maximum_soc",
            "charge_limit_soc",
            "max_charge_soc",
        ),
        ("grid", "discharg"),
    ),
}


def _soc_setting(
    cands: list[_Candidate], inv: str | None, words: tuple[str, ...], bad: tuple[str, ...]
) -> tuple[_Candidate, str] | None:
    scored = []
    for c in cands:
        if c.unit != "%" or c.entity_id.split(".")[0] not in ("number", "sensor", "input_number"):
            continue
        if not _has(c, *words):
            continue
        s, why = _bonus(c, inv)
        s += 4
        if c.entity_id.startswith("number."):
            s += 2  # an adjustable setting, not a reading
        if _has(c, *bad) or _has(c, "car", "ev_", "vehicle", "phone"):
            s -= 8
        scored.append((s, c, ", ".join(why)))
    return _best(scored, 4)


EXTRA_WORDS = {
    "heat pump": ("heat_pump", "pompa_caldura", "pompa_de_caldura", "heatpump"),
    "pool": ("piscin", "pool"),
    "water heater": ("boiler", "apa_calda", "apacalda", "hot_water", "water_heater"),
    "air conditioning": ("clima", "air_condition", "aircon", "_ac_power"),
    "heater": ("incalzitor", "heater", "calorifer"),
    "dryer / washer": ("uscator", "dryer", "masina_de_spalat", "washer"),
}


def _extras(cands: list[_Candidate], skip: set[str]) -> list[tuple[_Candidate, str]]:
    """Big loads that can run for hours in the afternoon."""
    out = []
    for c in cands:
        if c.entity_id in skip or not c.entity_id.startswith("sensor."):
            continue
        if c.unit not in POWER_UNITS or c.device_class not in (None, "power"):
            continue
        if _has(
            c, "rated", "minimum", "maximum", "max_", "limit", "modulat", "tur_retur", "supply"
        ):
            continue
        for label, words in EXTRA_WORDS.items():
            if _has(c, *words):
                out.append((c, label))
                break
    out.sort(key=lambda i: i[0].entity_id)
    return out[:10]


def _value_w(hass: HomeAssistant, entity_id: str | None) -> float | None:
    state = hass.states.get(entity_id) if entity_id else None
    if state is None:
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
    return value * {"kw": 1000.0, "mw": 1_000_000.0}.get(unit, 1.0)


def _export_sign_now(
    hass: HomeAssistant, export_id: str, battery_id: str | None, battery_invert: bool
) -> bool | None:
    """Invert flag for the export sensor, if the current readings prove it."""
    sun = hass.states.get("sun.sun")
    if sun is None or (sun.attributes.get("elevation") or 0) >= -3:
        return None
    export = _value_w(hass, export_id)
    battery = _value_w(hass, battery_id)
    if export is None or battery is None:
        return None
    if battery_invert:
        battery = -battery
    if battery < -50 or abs(export) < 150:
        return None
    return export > 0


def _voltage(cands: list[_Candidate], inv: str | None) -> tuple[_Candidate, str] | None:
    """The battery voltage, needed to turn a limit in A into W."""
    scored = []
    for c in cands:
        if not c.entity_id.startswith("sensor.") or c.unit not in ("v", "kv"):
            continue
        if not _has(
            c, "battery_voltage", "batteries_voltage", "batteries_bus_voltage", "bat_voltage"
        ):
            continue
        s, why = _bonus(c, inv)
        s += 4
        why.insert(0, "battery voltage")
        if _has(c, "cell", "max", "min", "bms", "pv", "pack_", "charge_voltage", "rated"):
            s -= 6
        scored.append((s, c, ", ".join(why)))
    return _best(scored, 4)


DISCHARGE_WORDS = (
    "maximum_discharging_power",
    "max_discharging_power",
    "max_discharge_power",
    "discharge_power_limit",
    "discharge_limit",
    "maxdischargepower",
    *MAX_DISCHARGE_CURRENT,
)


def _kwh(hass: HomeAssistant, entity_id: str | None) -> float | None:
    state = hass.states.get(entity_id) if entity_id else None
    if state is None:
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    if str(state.attributes.get("unit_of_measurement") or "").lower() == "wh":
        value /= 1000
    return round(value, 2) if 0.5 <= value <= 2000 else None


PV_POWER_WORDS = (
    "input_power",
    "pv_power",
    "pv_input_power",
    "pv_total_power",
    "total_pv_power",
    "pv_power_total",
    "total_dc_power",
    "dc_power",
    "solar_power",
    "photovoltaic_power",
)
PV_ENERGY_WORDS = (
    "daily_yield",
    "yield_today",
    "today_yield",
    "daily_pv",
    "pv_today",
    "today_pv",
    "pv_energy_today",
    "energy_today",
    "today_energy",
    "daily_energy",
    "daily_production",
    "production_today",
)
PV_BAD = (
    "batter",
    "grid",
    "load",
    "export",
    "import",
    "meter",
    "limit",
    "derating",
    "rated",
    "max",
    "peak",
    "forecast",
    "string",
    "mppt",
    "consum",
    "feed",
    "charg",
    "_ac_",
)


def _pv_ranked(
    cands: list[_Candidate], inv: str | None, energy: bool
) -> list[tuple[_Candidate, str]]:
    scored = []
    words = PV_ENERGY_WORDS if energy else PV_POWER_WORDS
    for c in cands:
        if not c.entity_id.startswith("sensor."):
            continue
        if energy and c.unit not in ("wh", "kwh"):
            continue
        if not energy and c.unit not in POWER_UNITS:
            continue
        if not _has(c, *words):
            continue
        if _has(c, *PV_BAD) or re.search(r"pv_?\d", c.text):
            continue
        if energy and _has(c, "total", "month", "year", "lifetime"):
            continue
        s, why = _bonus(c, inv)
        s += 4
        why.insert(0, "solar yield today" if energy else "solar (PV) power")
        if _has(c, "pv", "solar", "yield", "input"):
            s += 1
        if _has(c, *HUB_WORDS):
            s -= 3
        scored.append((s, c, ", ".join(why)))
    return _ranked(scored, 4)


def _inverters(
    hass: HomeAssistant, cands: list[_Candidate], inv: str | None, main_device: str | None
) -> list[dict[str, str]]:
    """One {pv, energy, name, device} per inverter that reports its solar power.

    The main inverter (the one with the charge limit) first. Meters and hubs that
    sum all inverters (EMMA, SmartLogger) are left out when there are inverters.
    """
    devices = dr.async_get(hass)
    power = _pv_ranked(cands, inv, False)
    energy = _pv_ranked(cands, inv, True)
    if not power:
        return []
    # each inverter = the device that holds a solar power sensor (inverters may hang
    # from each other, so the device itself, not the top one)
    pv_devs = {c.device for c, _ in power if c.device}

    def up(dev: str | None) -> str | None:
        seen: set[str] = set()
        while dev and dev not in pv_devs and dev not in seen:
            seen.add(dev)
            d = devices.async_get(dev)
            dev = d.via_device_id if d else None
        return dev if dev in pv_devs else None

    def key(c: _Candidate) -> str:
        return up(c.device) or ("#" + _suffix(c.entity_id))

    def name(k: str) -> str:
        d = devices.async_get(k) if not k.startswith("#") else None
        return (d.name_by_user or d.name or "") if d else ""

    out: dict[str, dict[str, Any]] = {}
    for c, why in power:
        k = key(c)
        if k not in out:
            out[k] = {
                "pv": c.entity_id,
                "energy": "",
                "name": name(k),
                "why": why,
                "hub": _has(c, *HUB_WORDS),
                "k": k,
            }
    for c, _ in energy:
        k = key(c)
        if k in out and not out[k]["energy"]:
            out[k]["energy"] = c.entity_id
    items = list(out.values())
    if len(items) > 1:
        items = [i for i in items if not i["hub"]] or items
    main_k = up(main_device) if main_device else None
    items.sort(key=lambda i: 0 if main_k and i["k"] == main_k else 1)
    return [{k: v for k, v in i.items() if k not in ("hub", "k")} for i in items]


def _multi(
    hass: HomeAssistant, cands: list[_Candidate], found: dict[str, Any], why: dict[str, str]
) -> None:
    """More inverters with a battery each: one entry per battery after the first."""
    limits = [c for _, c, _ in _limits(cands)]
    if len(limits) < 2:
        return
    groups = _groups(hass, cands, limits)
    # only the inverters that really have a battery (a SOC of their own)
    pairs = [(lim, g) for lim, g in zip(limits, groups, strict=True) if _soc(g, lim.config_entry)]
    if not pairs:
        return
    if pairs[0][0] is not limits[0]:
        # the best charge limit is on an inverter without a battery: use the one with it
        found[CONF_BAT_LIMIT_ENTITY] = pairs[0][0].entity_id
        why[CONF_BAT_LIMIT_ENTITY] += ", the inverter that has the battery"
    extras: list[dict[str, Any]] = []
    for n, (lim, group) in enumerate(pairs):
        inv = lim.config_entry
        soc = _soc(group, inv)
        power = _battery_power(group, inv)
        discharge = _number_power(
            group, inv, DISCHARGE_WORDS, ("grid", "charger", "ev_", "car"), ""
        )
        cap = _kwh(hass, _capacity(group))
        volt = _voltage(group, inv) if lim.unit == "a" else None
        sign = SIGNS.get(power[0].platform) if power else None
        if n == 0:
            # the first battery: its own sensors, not another inverter's
            if soc:
                found[CONF_BAT_SOC_ENTITY] = soc[0].entity_id
                why[CONF_BAT_SOC_ENTITY] = soc[1] + ", same inverter as the charge limit"
            if power:
                found[CONF_BAT_POWER_ENTITY] = power[0].entity_id
                why[CONF_BAT_POWER_ENTITY] = power[1] + ", same inverter as the charge limit"
            if discharge:
                found[CONF_DISCHARGE_LIMIT_ENTITY] = discharge[0].entity_id
            if cap:
                found[CONF_CAPACITY_KWH] = cap
            if volt:
                found[CONF_BAT_VOLTAGE_ENTITY] = volt[0].entity_id
                why[CONF_BAT_VOLTAGE_ENTITY] = volt[1]
            continue
        extras.append(
            {
                "limit": lim.entity_id,
                "soc": soc[0].entity_id,
                "power": power[0].entity_id if power else "",
                "invert": bool(sign and sign["battery"]),
                "capacity_kwh": cap or "",
                "discharge": discharge[0].entity_id if discharge else "",
                "voltage": volt[0].entity_id if volt else "",
            }
        )
    if extras:
        found[CONF_EXTRA_BATTERIES] = extras
        why[CONF_EXTRA_BATTERIES] = f"{len(extras) + 1} inverters with a battery each"
    if len(limits) > len(pairs):
        why[CONF_BAT_LIMIT_ENTITY] += (
            f", {len(limits) - len(pairs)} inverter(s) without a battery left out"
        )


def detect_entities(hass: HomeAssistant) -> dict[str, Any]:
    """Suggested battery settings: {key: entity_id}, the reasons and the signs."""
    cands = _candidates(hass)
    found: dict[str, Any] = {}
    why: dict[str, str] = {}
    limit = _limit(cands)
    inv = limit[0].config_entry if limit else None
    if limit:
        found[CONF_BAT_LIMIT_ENTITY] = limit[0].entity_id
        why[CONF_BAT_LIMIT_ENTITY] = limit[1]
    for key, res in (
        (CONF_BAT_SOC_ENTITY, _soc(cands, inv)),
        (CONF_BAT_POWER_ENTITY, _battery_power(cands, inv)),
    ):
        if res:
            found[key] = res[0].entity_id
            why[key] = res[1]
    for key, res in (
        (
            CONF_DISCHARGE_LIMIT_ENTITY,
            _number_power(
                cands,
                inv,
                DISCHARGE_WORDS,
                ("grid", "charger", "ev_", "car"),
                "maximum discharging power",
            ),
        ),
        (
            CONF_PV_LIMIT_ENTITY,
            _number_power(
                cands,
                inv,
                (
                    "power_derating",
                    "active_power_control",
                    "active_power_limit",
                    "output_power_limit",
                    "max_output_power",
                    "pv_power_limit",
                    "inverter_power_limit",
                ),
                ("batter", "charg", "feed", "grid", "export"),
                "inverter output limit",
            ),
        ),
    ):
        if res:
            found[key] = res[0].entity_id
            why[key] = res[1]
    if limit and limit[0].unit == "a" and (volt := _voltage(cands, inv)):
        found[CONF_BAT_VOLTAGE_ENTITY] = volt[0].entity_id
        why[CONF_BAT_VOLTAGE_ENTITY] = volt[1]
    _multi(hass, cands, found, why)
    main_lim = next((c for c in cands if c.entity_id == found.get(CONF_BAT_LIMIT_ENTITY)), None)
    invs = _inverters(hass, cands, inv, main_lim.device if main_lim else None)
    if invs:
        found[CONF_PV_POWER_ENTITY] = invs[0]["pv"]
        why[CONF_PV_POWER_ENTITY] = invs[0]["why"]
        if invs[0]["energy"]:
            found[CONF_PV_ENERGY_ENTITY] = invs[0]["energy"]
        if len(invs) > 1:
            found[CONF_EXTRA_INVERTERS] = [
                {"pv": i["pv"], "energy": i["energy"], "name": i["name"]} for i in invs[1:]
            ]
            why[CONF_EXTRA_INVERTERS] = f"{len(invs)} inverters with their own solar power"
    for key, (label, words, bad) in SOC_SETTINGS.items():
        if res := _soc_setting(cands, inv, words, bad):
            found[key] = res[0].entity_id
            why[key] = ", ".join(x for x in (label, res[1]) if x)
    alternatives: dict[str, list[dict[str, str]]] = {}
    cars = _car(cands)
    if cars:
        found[CONF_CAR_ENTITY] = cars[0][0].entity_id
        why[CONF_CAR_ENTITY] = cars[0][1]
        alternatives[CONF_CAR_ENTITY] = [{"entity_id": c.entity_id, "why": w} for c, w in cars[:5]]
    signs_known = False
    if (bp := _battery_power(cands, inv)) is not None:
        sign = SIGNS.get(bp[0].platform)
        found[CONF_BAT_POWER_INVERT] = bool(sign and sign["battery"])
        signs_known = sign is not None
    exp = _export(cands, inv)
    if exp is not None:
        found[CONF_EXPORT_ENTITY] = exp[0].entity_id
        why[CONF_EXPORT_ENTITY] = exp[1]
        sign = SIGNS.get(exp[0].platform)
        found[CONF_EXPORT_INVERT] = False if exp[2] else bool(sign and sign["grid"])
        signs_known = signs_known and (exp[2] or sign is not None)
        # Check against reality when possible: with no sun and the battery not
        # discharging, a positive "export" is really import.
        checked = _export_sign_now(
            hass,
            exp[0].entity_id,
            found.get(CONF_BAT_POWER_ENTITY),
            found.get(CONF_BAT_POWER_INVERT, False),
        )
        if checked is not None:
            found[CONF_EXPORT_INVERT] = checked
            why[CONF_EXPORT_ENTITY] += ", sign checked now (no production)"
            signs_known = True
    skip = {v for v in found.values() if isinstance(v, str)}
    skip |= {c.entity_id for c, _ in cars}
    extras = _extras(cands, skip)
    if extras:
        found[CONF_EXTRA_LOADS] = [c.entity_id for c, _ in extras]
        why[CONF_EXTRA_LOADS] = ", ".join(sorted({w for _, w in extras}))
    from .voltage import detect as detect_voltage  # noqa: PLC0415

    for key, value in detect_voltage(hass, INVERTER_PLATFORMS).items():
        found.setdefault(key, value)
        why.setdefault(key, "grid voltage / feed-in limit")
    return {
        "found": found,
        "why": why,
        "alternatives": alternatives,
        "signs_known": signs_known,
    }


def merge_new(current: dict[str, Any], found: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """What a new detection adds to saved settings, without changing what is set.

    Empty settings are filled; batteries whose charge limit is not used yet are
    added to the other batteries. Returns the new values and what was added.
    """
    out: dict[str, Any] = {}
    added: list[str] = []
    for key, value in found.items():
        if key in (CONF_EXTRA_BATTERIES, CONF_EXTRA_INVERTERS) or key.endswith("_invert"):
            continue
        if current.get(key) in (None, "", []) and value not in (None, "", []):
            out[key] = value
            added.append(key)
    used = {current.get(CONF_BAT_LIMIT_ENTITY)}
    extras = [dict(b) for b in current.get(CONF_EXTRA_BATTERIES) or [] if isinstance(b, dict)]
    used |= {b.get("limit") for b in extras}
    new = [b for b in found.get(CONF_EXTRA_BATTERIES) or [] if b.get("limit") not in used]
    main = found.get(CONF_BAT_LIMIT_ENTITY)
    if main and main not in used and current.get(CONF_BAT_LIMIT_ENTITY):
        # the first battery found is another inverter than the one set: add it too
        new.insert(
            0,
            {
                "limit": main,
                "soc": found.get(CONF_BAT_SOC_ENTITY, ""),
                "power": found.get(CONF_BAT_POWER_ENTITY, ""),
                "invert": bool(found.get(CONF_BAT_POWER_INVERT)),
                "capacity_kwh": found.get(CONF_CAPACITY_KWH, ""),
                "discharge": found.get(CONF_DISCHARGE_LIMIT_ENTITY, ""),
                "voltage": found.get(CONF_BAT_VOLTAGE_ENTITY, ""),
            },
        )
        for key in (
            CONF_BAT_SOC_ENTITY,
            CONF_BAT_POWER_ENTITY,
            CONF_CAPACITY_KWH,
            CONF_DISCHARGE_LIMIT_ENTITY,
            CONF_BAT_VOLTAGE_ENTITY,
        ):
            out.pop(key, None)
            if key in added:
                added.remove(key)
    if new:
        out[CONF_EXTRA_BATTERIES] = extras + new
        added += [f"battery {b['limit']}" for b in new]
    invs = [dict(i) for i in current.get(CONF_EXTRA_INVERTERS) or [] if isinstance(i, dict)]
    pv_used = {current.get(CONF_PV_POWER_ENTITY), out.get(CONF_PV_POWER_ENTITY)} | {
        i.get("pv") for i in invs
    }
    found_invs = list(found.get(CONF_EXTRA_INVERTERS) or [])
    main_pv = found.get(CONF_PV_POWER_ENTITY)
    if main_pv and main_pv not in pv_used and current.get(CONF_PV_POWER_ENTITY):
        found_invs.insert(
            0, {"pv": main_pv, "energy": found.get(CONF_PV_ENERGY_ENTITY, ""), "name": ""}
        )
        out.pop(CONF_PV_ENERGY_ENTITY, None)
        if CONF_PV_ENERGY_ENTITY in added:
            added.remove(CONF_PV_ENERGY_ENTITY)
    new_invs = [i for i in found_invs if i.get("pv") and i["pv"] not in pv_used]
    if new_invs:
        out[CONF_EXTRA_INVERTERS] = invs + new_invs
        added += [f"inverter {i.get('name') or i['pv']}" for i in new_invs]
    return out, added
