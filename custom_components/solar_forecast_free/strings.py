"""The PV strings of the inverters: their voltage and current sensors.

Inverter integrations (Huawei Solar and others) create a voltage and a current
sensor for each PV input but often leave them disabled. With them the power of
each string can be shown and its orientation guessed, so the integration turns
them on (once) and says which ones it enabled.
"""

from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

STRING_RE = re.compile(r"(?:^|_)pv_?(\d{1,2})_(?:input_)?(voltage|current)$")


def _platforms() -> set[str]:
    from .detect import INVERTER_PLATFORMS  # noqa: PLC0415

    return set(INVERTER_PLATFORMS)


def _string_entries(hass: HomeAssistant) -> list[tuple[er.RegistryEntry, int, str]]:
    reg = er.async_get(hass)
    plats = _platforms()
    out = []
    for entry in reg.entities.values():
        if entry.domain != "sensor" or entry.platform not in plats:
            continue
        m = STRING_RE.search(re.sub(r"_\d+$", "", entry.entity_id.split(".", 1)[1]))
        if m and "batter" not in entry.entity_id:
            out.append((entry, int(m.group(1)), m.group(2)))
    return out


def string_entities(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Every PV string with both sensors enabled: {name, voltage, current, ...}."""
    devices = dr.async_get(hass)
    pairs: dict[tuple[str, int], dict[str, Any]] = {}
    for entry, n, kind in _string_entries(hass):
        if entry.disabled_by is not None or hass.states.get(entry.entity_id) is None:
            continue
        dev_key = entry.device_id or re.sub(r"_pv_?\d+_.*$", "", entry.entity_id)
        item = pairs.setdefault((dev_key, n), {"index": n})
        item[kind] = entry.entity_id
        if entry.device_id and (d := devices.async_get(entry.device_id)):
            item["inverter"] = d.name_by_user or d.name or ""
    out = [p for p in pairs.values() if "voltage" in p and "current" in p]
    for p in out:
        p["name"] = f"{p.get('inverter') or 'Inverter'} PV{p['index']}"
    out.sort(key=lambda p: (p.get("inverter") or "", p["index"]))
    return out


async def async_enable_string_entities(hass: HomeAssistant) -> list[str]:
    """Turn on the string sensors the inverter integration left disabled (once each)."""
    from homeassistant.components import persistent_notification  # noqa: PLC0415

    reg = er.async_get(hass)
    done: list[str] = []
    for entry, _n, _kind in _string_entries(hass):
        if entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION:
            reg.async_update_entity(entry.entity_id, disabled_by=None)
            done.append(entry.entity_id)
    if done:
        ro = (hass.config.language or "").startswith("ro")
        if ro:
            title = "Dynamic Battery: entități PV pe stringuri activate"
            msg = (
                f"Am activat {len(done)} senzori de tensiune / curent pe stringuri, ca să arăt "
                "puterea fiecărui string și să-i ghicesc orientarea:\n\n- " + "\n- ".join(done)
            )
        else:
            title = "Dynamic Battery: PV string sensors enabled"
            msg = (
                f"Enabled {len(done)} string voltage / current sensors, to show each string's "
                "power and guess its orientation:\n\n- " + "\n- ".join(done)
            )
        persistent_notification.async_create(
            hass, msg, title=title, notification_id=f"{DOMAIN}_strings_enabled"
        )
    return done
