"""AC overvoltage guard: lower the grid feed-in before the inverter trips.

At the end of a weak grid the inverter itself raises the voltage while it
exports; at about 253 V (EN 50160 / the Romanian rule) it disconnects and the
production is lost. The guard learns, from Home Assistant's own data:

- the trip voltage of this inverter: the voltage just before the inverter went
  off grid / raised an overvoltage alarm (253 V until it has seen one);
- how much the export raises the voltage: a small local model
  V = V0 + k·P (least squares, recent samples count more), so it knows what
  export keeps the voltage under the limit.

- the hours of the day when the voltage gets near the trip, and the grid's own
  voltage (without this export) in each hour; in those hours the feed-in is
  lowered in advance, to what keeps the voltage under the limit.

Near the limit it lowers the inverter's maximum feed-in power step by step,
and raises it back slowly once the voltage has gone down. What no longer
goes into the grid goes into the battery: the charge limit is raised only as
much as needed to keep that production (forecast now − house − feed-in limit),
not to the maximum. In manual mode it only shows what it would do.
"""

from __future__ import annotations

import logging
import re
import statistics
from datetime import timedelta
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    CONF_FEED_LIMIT_ENTITY,
    CONF_GRID_VOLTAGE_ENTITIES,
    CONF_INVERTER_STATUS_ENTITIES,
    CONF_VOLT_MARGIN,
    CONF_VOLT_MODE,
    CONF_VOLT_TRIP,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_TRIP_V = 253.0
DEFAULT_MARGIN_V = 3.0
MIN_TRIP_V, MAX_TRIP_V = 240.0, 265.0
DECAY = 0.999  # per sample (one a minute ≈ half-life of 11 h of export)
MIN_LEARN_W = 300.0
MIN_SAMPLES = 60
K_MIN, K_MAX = 0.05, 6.0  # volts per kW
RAISE_STEP = 0.10  # share of the normal limit given back per step
RAISE_AFTER_S = 120
LOW_FOR_RESTORE_S = 600
HOUR_DECAY = 0.995  # per sample in that hour (≈ 2 weeks of the same hour)
RISK_SHARE = 0.15  # an hour with the voltage near the trip this often = risky
MIN_HOUR_SAMPLES = 90  # ≈ 3 days of one sample a minute in that hour
TRIP_WORDS = (
    "overvolt",
    "over voltage",
    "over-voltage",
    "supratens",
    "grid voltage",
    "u>",
    "ov-g-v",
    "voltage too high",
    "voltage_too_high",
    "outside permissible",
    "outside_permissible",
)
DC_WORDS = ("pv ", "pv_", "string", "dc ", "dc_", "bus")  # DC overvoltage is not the grid
OFF_WORDS = ("shutdown", "standby", "fault", "grid", "off", "disconnect", "detecting")

VOLT_GOOD = re.compile(
    r"(grid|phase|line|a_b|b_c|c_a|ac_?voltage|voltage_ac|l[123]_voltage|voltage_l[123]"
    r"|u_?[abc]\b|\b[rst]volt|inverter_voltage|meter_(?:ac_)?voltage|\bvac)"
)
VOLT_BAD = (
    "pv_",
    "batter",
    "dc_",
    "bus",
    "cell",
    "string",
    "mppt",
    "protection",
    "tracker",
    "solarcharger",
)
FEED_GOOD = (
    "feed_grid_power",
    "feed_in_limit",
    "export_limit",
    "export_power_limit",
    "grid_export_limit",
    "max_export",
    "max_sell_power",
    "maxfeedinpower",
    "site_limit",
)
STATUS_GOOD = (
    "device_status",
    "running_status",
    "inverter_state",
    "inverter_status",
    "alarms",
    "alarm",
    "fault",
    "error",
    "status",
    "_state",
)


# ---------------------------------------------------------------------- find
def detect(hass: HomeAssistant, platforms: set[str]) -> dict[str, Any]:
    """Grid voltage sensors, the feed-in limit number and the status / alarm sensors."""
    reg = er.async_get(hass)
    volts, feeds, feeds_pct, status = [], [], [], []
    for e in reg.entities.values():
        if e.disabled_by or e.platform not in platforms:
            continue
        eid = e.entity_id
        text = f"{eid} {(e.original_name or '').lower()}"
        st = hass.states.get(eid)
        unit = (st.attributes.get("unit_of_measurement") if st else None) or ""
        if e.domain == "sensor" and unit == "V" and VOLT_GOOD.search(text):
            if not any(b in text for b in VOLT_BAD) and not re.search(r"sensor\.(ns|jv)\d", eid):
                volts.append(eid)
        elif e.domain == "number" and any(w in text for w in FEED_GOOD):
            if unit in ("W", "kW"):
                feeds.append(eid)
            elif unit == "%":
                feeds_pct.append(eid)
        elif e.domain == "sensor" and any(w in eid for w in STATUS_GOOD):
            if re.search(r"sensor\.(ns|jv)\d", eid) or "batter" in eid or "charger" in eid:
                continue
            status.append(eid)
    out: dict[str, Any] = {}
    if volts:
        out[CONF_GRID_VOLTAGE_ENTITIES] = sorted(volts)[:3]
    feeds = feeds or feeds_pct  # in W preferred; a percentage of the rated power otherwise
    if feeds:
        with_state = [
            f
            for f in feeds
            if (s := hass.states.get(f)) and s.state not in ("unavailable", "unknown")
        ]
        out[CONF_FEED_LIMIT_ENTITY] = sorted(with_state or feeds)[0]
    if status:
        out[CONF_INVERTER_STATUS_ENTITIES] = sorted(status)[:6]
    return out


# ---------------------------------------------------------------------- model
class RiseModel:
    """V = V0 + k·P, fitted on recent samples (exponential forgetting)."""

    def __init__(self, saved: dict[str, Any] | None = None) -> None:
        s = saved or {}
        self.n = float(s.get("n", 0.0))
        self.sx = float(s.get("sx", 0.0))
        self.sy = float(s.get("sy", 0.0))
        self.sxx = float(s.get("sxx", 0.0))
        self.sxy = float(s.get("sxy", 0.0))
        self.count = int(s.get("count", 0))

    def add(self, export_kw: float, volt: float) -> None:
        for name in ("n", "sx", "sy", "sxx", "sxy"):
            setattr(self, name, getattr(self, name) * DECAY)
        self.n += 1
        self.sx += export_kw
        self.sy += volt
        self.sxx += export_kw * export_kw
        self.sxy += export_kw * volt
        self.count += 1

    @property
    def k(self) -> float | None:
        """Volts of rise per kW exported (None until it has learned enough)."""
        if self.count < MIN_SAMPLES or self.n <= 0:
            return None
        den = self.n * self.sxx - self.sx * self.sx
        if den <= 1e-9 * max(self.n, 1) ** 2:
            return None  # the export has not changed enough yet
        k = (self.n * self.sxy - self.sx * self.sy) / den
        return min(max(k, K_MIN), K_MAX)

    def saved(self) -> dict[str, Any]:
        return {
            "n": self.n,
            "sx": self.sx,
            "sy": self.sy,
            "sxx": self.sxx,
            "sxy": self.sxy,
            "count": self.count,
        }


def allowed_export_kw(volt: float, export_kw: float, k: float, v_max: float) -> float:
    """The export that brings the voltage to `v_max` (V0 = V − k·P stays)."""
    v0 = volt - k * export_kw
    return max((v_max - v0) / k, 0.0)


def is_trip(state: str | None, old: str | None) -> bool:
    """A status / alarm change that means the inverter left the grid for the voltage."""
    s = (state or "").lower()
    if any(w in s for w in TRIP_WORDS) and not any(w in s for w in DC_WORDS):
        return True
    was_on = "on-grid" in (old or "").lower() or "running" in (old or "").lower()
    return was_on and "on-grid" not in s and any(w in s for w in OFF_WORDS)


def learned_trip(trips: list[float]) -> float | None:
    """The trip voltage from the voltages seen just before the trips."""
    good = [t for t in trips if MIN_TRIP_V <= t <= MAX_TRIP_V]
    if not good:
        return None
    return round(statistics.median(good[-5:]), 1)


# ---------------------------------------------------------------------- guard
class VoltageGuard:
    """Watches the grid voltage and lowers the feed-in limit near the trip voltage."""

    def __init__(self, opt: Any) -> None:
        self.opt = opt
        self.model = RiseModel()
        self.trips: list[dict[str, Any]] = []
        self.normal_w: float | None = None  # the feed-in limit before the guard
        self.applied_w: float | None = None
        self.suggested_w: float | None = None
        self.active = False
        self.avoided = 0
        self._recent: list[tuple[Any, float]] = []
        self._changed_at = None
        self._low_since = None
        self._last_sample = None
        self._unsub: list[Any] = []
        self.hours: dict[str, list[float]] = {}
        self._auto: dict[str, Any] | None = (
            None  # entities found automatically  # "HH" → [weight, near-trip weight, Σw·V0]
        )

    # ----------------------------------------------------------- hours
    def _learn_hour(self, when: Any, volt: float, export_kw: float, k: float | None) -> None:
        hh = f"{dt_util.as_local(when).hour:02d}"
        w, near, sv0 = self.hours.get(hh, [0.0, 0.0, 0.0])
        w, near, sv0 = w * HOUR_DECAY, near * HOUR_DECAY, sv0 * HOUR_DECAY
        v0 = volt - (k if k is not None else 1.0) * export_kw
        self.hours[hh] = [
            w + 1,
            near + (1.0 if volt >= self.trip_v() - self.margin() - 1.0 else 0.0),
            sv0 + v0,
        ]

    def risk_hours(self) -> list[str]:
        """Local hours in which the voltage often gets near the trip."""
        return sorted(
            hh
            for hh, (w, near, _) in self.hours.items()
            if w >= MIN_HOUR_SAMPLES * 0.5 and near / w >= RISK_SHARE
        )

    def planned_w(self, when: Any) -> float | None:
        """The feed-in to allow in advance in this hour (None = not a risky hour)."""
        hh = f"{dt_util.as_local(when).hour:02d}"
        if hh not in self.risk_hours() or self.normal_w is None:
            return None
        w, _, sv0 = self.hours[hh]
        k = self.model.k or 1.0
        v_max = self.trip_v() - self.margin() - 0.5
        return max(min((v_max - sv0 / w) / k * 1000, self.normal_w), 0.0)

    def charge_needed_w(self) -> float | None:
        """Charge power that keeps the production the grid cannot take now."""
        if self.applied_w is None:
            return None
        pv = self.opt.pv_w()
        data = getattr(self.opt.coordinator, "data", None)
        fc = data.power_at(dt_util.utcnow()) if data is not None else None
        potential = max(pv or 0.0, (fc or 0.0) * 1000)
        house = self.opt.house_w() or 0.0
        return max(potential - house - self.applied_w, 0.0) * 1.1

    # ----------------------------------------------------------- settings
    @property
    def cfg(self) -> dict[str, Any]:
        return self.opt.cfg

    def mode(self) -> str:
        return str(self.cfg.get(CONF_VOLT_MODE) or "off")

    def _get(self, key: str) -> Any:
        """The chosen entity, else the one found automatically (chosen wins)."""
        v = self.cfg.get(key)
        if v:
            return v
        if self._auto is None:
            try:
                from .detect import INVERTER_PLATFORMS  # noqa: PLC0415

                self._auto = detect(self.opt.hass, INVERTER_PLATFORMS)
            except Exception:  # noqa: BLE001
                self._auto = {}
        return self._auto.get(key)

    def volt_entities(self) -> list[str]:
        v = self._get(CONF_GRID_VOLTAGE_ENTITIES) or []
        return [v] if isinstance(v, str) else list(v)

    def status_entities(self) -> list[str]:
        v = self._get(CONF_INVERTER_STATUS_ENTITIES) or []
        return [v] if isinstance(v, str) else list(v)

    def trip_v(self) -> float:
        manual = self.cfg.get(CONF_VOLT_TRIP)
        if manual not in (None, "", 0):
            return float(manual)
        return learned_trip([t["v"] for t in self.trips]) or DEFAULT_TRIP_V

    def margin(self) -> float:
        v = self.cfg.get(CONF_VOLT_MARGIN)
        return float(v) if v not in (None, "") else DEFAULT_MARGIN_V

    def voltage(self) -> float | None:
        vals = []
        for eid in self.volt_entities():
            st = self.opt.hass.states.get(eid)
            try:
                vals.append(float(st.state))
            except (AttributeError, TypeError, ValueError):
                continue
        return max(vals) if vals else None

    def export_kw(self) -> float | None:
        w = self.opt.export_w_now()
        return None if w is None else max(w, 0.0) / 1000

    def _rated_w(self) -> float | None:
        get = getattr(self.opt, "_inverter_kw", None)
        kw = get() if callable(get) else None
        return float(kw) * 1000 if kw else None

    def feed_limit_w(self) -> float | None:
        eid = self._get(CONF_FEED_LIMIT_ENTITY)
        st = self.opt.hass.states.get(eid or "")
        try:
            v = float(st.state)
        except (AttributeError, TypeError, ValueError):
            return None
        unit = st.attributes.get("unit_of_measurement")
        if unit == "%":
            rated = self._rated_w()
            return v / 100 * rated if rated else None
        return v * 1000 if unit == "kW" else v

    # ----------------------------------------------------------- lifecycle
    async def async_start(self, saved: dict[str, Any]) -> None:
        g = saved.get("voltage") or {}
        self.model = RiseModel(g.get("model"))
        self.trips = list(g.get("trips") or [])
        self.normal_w = g.get("normal_w")
        self.applied_w = g.get("applied_w")
        self.avoided = int(g.get("avoided", 0))
        self.hours = {h: list(v) for h, v in (g.get("hours") or {}).items()}
        watch = self.volt_entities() + self.status_entities()
        if watch:
            self._unsub.append(async_track_state_change_event(self.opt.hass, watch, self._changed))

    async def async_stop(self) -> None:
        for u in self._unsub:
            u()
        self._unsub.clear()

    def saved(self) -> dict[str, Any]:
        return {
            "voltage": {
                "model": self.model.saved(),
                "trips": self.trips[-20:],
                "normal_w": self.normal_w,
                "applied_w": self.applied_w,
                "avoided": self.avoided,
                "hours": self.hours,
            }
        }

    # ----------------------------------------------------------- events
    @callback
    def _changed(self, event: Event) -> None:
        eid = event.data.get("entity_id")
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        now = dt_util.utcnow()
        if eid in self.status_entities():
            if new is not None and is_trip(new.state, old.state if old else None):
                v = max(
                    (x for t, x in self._recent if now - t < timedelta(minutes=3)), default=None
                )
                if v is not None and v >= MIN_TRIP_V:  # evening standby at a low voltage is no trip
                    self.trips.append({"v": v, "at": now.isoformat(), "state": new.state})
                    _LOGGER.info("Inverter left the grid at %.1f V (%s)", v, new.state)
                    self.opt._notify()  # noqa: SLF001
            return
        volt = self.voltage()
        if volt is None:
            return
        self._recent = [(t, x) for t, x in self._recent if now - t < timedelta(minutes=5)]
        self._recent.append((now, volt))
        exp = self.export_kw()
        if exp is not None and (
            self._last_sample is None or now - self._last_sample >= timedelta(seconds=60)
        ):
            if exp * 1000 >= MIN_LEARN_W or volt < self.trip_v() - 8:
                self.model.add(exp, volt)
            self._learn_hour(now, volt, exp, self.model.k)
            self._last_sample = now
        self.opt.hass.async_create_task(self.async_control())

    # ----------------------------------------------------------- control
    async def async_control(self) -> None:
        mode = self.mode()
        if mode == "off":
            if self.applied_w is not None:
                await self._restore()
            return
        volt, exp, k = self.voltage(), self.export_kw(), self.model.k
        limit_now = self.feed_limit_w()
        if volt is None or exp is None or limit_now is None:
            return
        if self.normal_w is None or (self.applied_w is None and limit_now > (self.normal_w or 0)):
            self.normal_w = limit_now
        v_max = self.trip_v() - self.margin()
        now = dt_util.utcnow()
        k_use = k if k is not None else 1.0  # before it has learned: 1 V / kW, careful
        target = None
        planned = self.planned_w(now)
        if volt >= v_max - 1.0:
            # near the trip: the export that brings the voltage just under the limit
            allowed = allowed_export_kw(volt, exp, k_use, v_max - 0.5) * 1000
            target = max(min(allowed, self.normal_w, planned or self.normal_w), 0.0)
            self._low_since = None
        elif planned is not None and planned < self.normal_w - 50:
            # a risky hour: lower in advance, then keep it while the voltage is fine
            if self.applied_w is None or self.applied_w > planned + 50:
                target = planned
        elif volt < v_max - 2.0 and self.applied_w is not None:
            self._low_since = self._low_since or now
            if (now - (self._changed_at or now)).total_seconds() >= RAISE_AFTER_S:
                target = min(self.applied_w + RAISE_STEP * self.normal_w, self.normal_w)
        self.active = self.applied_w is not None or target is not None
        if target is None:
            return
        target = round(target / 100) * 100
        self.suggested_w = target
        if mode != "auto":
            return
        if self.applied_w is not None and target >= self.normal_w - 1:
            await self._restore()
            return
        if abs(target - limit_now) < 100:
            return
        if self.applied_w is None:
            self.avoided += 1
        await self._set(target)

    async def _set(self, watts: float) -> None:
        eid = self._get(CONF_FEED_LIMIT_ENTITY)
        st = self.opt.hass.states.get(eid or "")
        if not eid or st is None:
            return
        unit = st.attributes.get("unit_of_measurement")
        if unit == "%":
            rated = self._rated_w()
            if not rated:
                raise ValueError("inverter power unknown: needed for a feed-in limit in %")
            value = round(watts / rated * 100, 1)
        else:
            value = watts / 1000 if unit == "kW" else watts
        hi = st.attributes.get("max")
        if hi is not None:
            value = min(value, float(hi))
        lo = st.attributes.get("min")
        if lo is not None:
            value = max(value, float(lo))
        await self.opt.hass.services.async_call(
            "number", "set_value", {"entity_id": eid, "value": value}, blocking=True
        )
        self.applied_w = watts
        self._changed_at = dt_util.utcnow()
        self.active = True
        _LOGGER.info("Grid voltage guard: feed-in limit set to %s W", round(watts))
        self.opt._notify()  # noqa: SLF001

    async def async_restore(self) -> None:
        """Give back the normal feed-in limit (when the guard is switched off)."""
        if self.applied_w is not None:
            await self._restore()

    async def set_by_hand(self, watts: float) -> None:
        """Manual mode: the user sets the feed-in limit from the page."""
        if self.normal_w is None:
            self.normal_w = self.feed_limit_w()
        await self._set(watts)
        if self.normal_w is not None and watts >= self.normal_w - 1:
            self.applied_w = None
            self.active = False

    async def _restore(self) -> None:
        if self.normal_w is not None:
            try:
                await self._set(self.normal_w)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Feed-in limit could not be restored: %s", err)
        self.applied_w = None
        self.active = False
        self._changed_at = dt_util.utcnow()
        self.opt._notify()  # noqa: SLF001

    # ----------------------------------------------------------- history
    async def async_learn_history(self, days: int = 30) -> None:
        """Past trips from the recorder: status changes and the voltage just before."""
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.history import (  # noqa: PLC0415
            get_significant_states,
        )

        status, volts = self.status_entities(), self.volt_entities()
        if not status or not volts:
            return
        start = dt_util.utcnow() - timedelta(days=days)
        try:
            hist = await get_instance(self.opt.hass).async_add_executor_job(
                get_significant_states,
                self.opt.hass,
                start,
                None,
                status + volts,
                None,
                True,
                False,
            )
        except Exception as err:  # noqa: BLE001 - no recorder / no history: learn live
            _LOGGER.debug("Voltage history not read: %s", err)
            return
        vseries = sorted(
            (s.last_changed, float(s.state))
            for eid in volts
            for s in hist.get(eid, [])
            if _num(s.state)
        )
        seen = {t["at"] for t in self.trips}
        for eid in status:
            prev = None
            for s in hist.get(eid, []):
                if prev is not None and is_trip(s.state, prev):
                    t = s.last_changed
                    near = [
                        v for when, v in vseries if timedelta(0) <= t - when <= timedelta(minutes=3)
                    ]
                    if near and max(near) >= MIN_TRIP_V and t.isoformat() not in seen:
                        self.trips.append({"v": max(near), "at": t.isoformat(), "state": s.state})
                prev = s.state
        self.trips.sort(key=lambda x: x["at"])

    # ----------------------------------------------------------- page
    def public(self) -> dict[str, Any]:
        k = self.model.k
        return {
            "mode": self.mode(),
            "configured": bool(self.volt_entities() and self._get(CONF_FEED_LIMIT_ENTITY)),
            "voltage": self.voltage(),
            "trip_v": self.trip_v(),
            "trip_learned": learned_trip([t["v"] for t in self.trips]),
            "trips": self.trips[-5:],
            "margin": self.margin(),
            "k_v_per_kw": round(k, 2) if k is not None else None,
            "samples": self.model.count,
            "feed_limit_w": self.feed_limit_w(),
            "normal_w": self.normal_w,
            "applied_w": self.applied_w,
            "suggested_w": self.suggested_w,
            "active": self.active,
            "avoided": self.avoided,
            "feed_entity": self._get(CONF_FEED_LIMIT_ENTITY),
            "risk_hours": self.risk_hours(),
            "volt_entities": self.volt_entities(),
            "charge_w": self._safe_charge(),
        }

    def _safe_charge(self) -> float | None:
        try:
            return self.charge_needed_w()
        except Exception:  # noqa: BLE001
            return None


def _num(v: Any) -> bool:
    try:
        float(v)
    except (TypeError, ValueError):
        return False
    return True
