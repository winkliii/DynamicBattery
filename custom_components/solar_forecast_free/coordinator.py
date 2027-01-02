"""Data update coordinator: API calls, cache, calibration."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta
from statistics import median
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import OpenMeteoClient, OpenMeteoError, OpenMeteoRateLimited
from .const import (
    BATTERY_KEYS,
    CACHE_MAX_AGE,
    CALIBRATION_DAYS,
    CALIBRATION_MAX,
    CALIBRATION_MIN,
    CALIBRATION_MIN_DAYS,
    CONF_ALBEDO,
    CONF_AZIMUTH,
    CONF_CALIBRATION_SENSOR,
    CONF_ENSEMBLE_MODELS,
    CONF_FORECAST_DAYS,
    CONF_INVERTER_KW,
    CONF_KWP,
    CONF_LOSSES,
    CONF_MAX_AC_KW,
    CONF_TEMP_COEFF,
    CONF_TILT,
    CONF_UPDATE_MINUTES,
    DEFAULT_ALBEDO,
    DEFAULT_ENSEMBLE_MODELS,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_LOSSES,
    DEFAULT_TEMP_COEFF,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
    ENSEMBLE_INTERVAL,
    MIN_API_INTERVAL,
    MIN_UPDATE_MINUTES,
    ORIENT_DAYS,
    ORIENT_FALLBACK_DAYS,
    STORAGE_VERSION,
    SUBENTRY_TYPE_PLANE,
)
from .forecast import (
    HOUR,
    Forecast,
    build_forecast,
    deterministic_raw,
    ensemble_percentiles,
)
from .solar import Plane, SystemParams

_LOGGER = logging.getLogger(__name__)

TICK = timedelta(minutes=5)
# A second, independent weather model shown next to the main forecast (display only).
SECOND_MODEL = "ecmwf_ifs025"
SECOND_MODEL_NAME = "Open-Meteo ECMWF"

type SolarForecastConfigEntry = ConfigEntry[SolarForecastCoordinator]


OPTION_KEYS = (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_INVERTER_KW,
    CONF_MAX_AC_KW,
    CONF_LOSSES,
    CONF_TEMP_COEFF,
    CONF_ALBEDO,
    CONF_CALIBRATION_SENSOR,
    CONF_ENSEMBLE_MODELS,
    CONF_UPDATE_MINUTES,
    CONF_FORECAST_DAYS,
    *BATTERY_KEYS,
)


def entry_settings(entry: ConfigEntry) -> dict[str, Any]:
    """Settings of the entry: once options exist they replace the setup values."""
    settings = dict(entry.data)
    if entry.options:
        for key in OPTION_KEYS:
            settings.pop(key, None)
        settings.update(entry.options)
    return settings


class SolarForecastCoordinator(DataUpdateCoordinator[Forecast]):
    """Fetch Open-Meteo data and compute the PV forecast."""

    config_entry: SolarForecastConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SolarForecastConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=TICK,
        )
        cfg = entry_settings(entry)
        self.latitude: float = float(cfg[CONF_LATITUDE])
        self.longitude: float = float(cfg[CONF_LONGITUDE])
        self.params = SystemParams(
            losses_pct=float(cfg.get(CONF_LOSSES, DEFAULT_LOSSES)),
            temp_coeff_pct=float(cfg.get(CONF_TEMP_COEFF, DEFAULT_TEMP_COEFF)),
            albedo=float(cfg.get(CONF_ALBEDO, DEFAULT_ALBEDO)),
        )
        limits = [
            float(v)
            for v in (cfg.get(CONF_INVERTER_KW), cfg.get(CONF_MAX_AC_KW))
            if v not in (None, "", 0)
        ]
        self.limit: float | None = min(limits) if limits else None
        self._inv_kw_set = cfg.get(CONF_INVERTER_KW) not in (None, "", 0)
        self._max_ac = (
            float(cfg[CONF_MAX_AC_KW]) if cfg.get(CONF_MAX_AC_KW) not in (None, "", 0) else None
        )
        self.inverter_auto: dict[str, Any] | None = None
        self.models: list[str] = list(cfg.get(CONF_ENSEMBLE_MODELS, DEFAULT_ENSEMBLE_MODELS))
        self.days: int = int(cfg.get(CONF_FORECAST_DAYS, DEFAULT_FORECAST_DAYS))
        self.api_interval = timedelta(
            minutes=max(
                MIN_UPDATE_MINUTES,
                int(cfg.get(CONF_UPDATE_MINUTES, DEFAULT_UPDATE_MINUTES)),
            )
        )
        self.calibration_sensor: str | None = cfg.get(CONF_CALIBRATION_SENSOR) or None
        self.planes: list[Plane] = [
            Plane(
                azimuth=float(sub.data[CONF_AZIMUTH]),
                tilt=float(sub.data[CONF_TILT]),
                kwp=float(sub.data[CONF_KWP]),
            )
            for sub in entry.subentries.values()
            if sub.subentry_type == SUBENTRY_TYPE_PLANE
        ]
        self.total_kwp = sum(p.kwp for p in self.planes)
        self.client = OpenMeteoClient(async_get_clientsession(hass), self.latitude, self.longitude)
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._cache: dict[str, Any] = {}
        self._loaded = False
        self._force = False
        self.last_api_call: datetime | None = None
        self.optimizer: Any = None
        self.last_error: str | None = None

    # ------------------------------------------------------------------ helpers
    @property
    def model_hash(self) -> str:
        """Identifies everything the ensemble percentiles depend on."""
        raw = json.dumps(
            {
                "lat": round(self.latitude, 4),
                "lon": round(self.longitude, 4),
                "planes": [[p.azimuth, p.tilt, p.kwp] for p in self.planes],
                "params": [
                    self.params.losses_pct,
                    self.params.temp_coeff_pct,
                    self.params.albedo,
                ],
                "models": sorted(self.models),
            },
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    @property
    def factor(self) -> float:
        """Current calibration factor (1.0 without calibration)."""
        if not self.calibration_sensor:
            return 1.0
        return float(self._cache.get("calib", {}).get("factor", 1.0))

    @property
    def calibration_days(self) -> dict[str, float]:
        """Daily ratios used for calibration."""
        return dict(self._cache.get("calib", {}).get("days", {}))

    @property
    def data_age(self) -> datetime | None:
        """When the deterministic forecast was fetched."""
        at = self._cache.get("det_at")
        return dt_util.parse_datetime(at) if at else None

    def _ts(self, key: str) -> datetime | None:
        value = self._cache.get(key)
        return dt_util.parse_datetime(value) if value else None

    async def async_request_api_refresh(self) -> None:
        """Fetch new data now (still respecting the minimum API interval)."""
        self._force = True
        await self.async_refresh()

    # ------------------------------------------------------------------- update
    async def _async_update_data(self) -> Forecast:
        if not self._loaded:
            self._cache = await self._store.async_load() or {}
            self._loaded = True

        now = dt_util.utcnow()
        await self._fetch_if_due(now)

        det = self._cache.get("det")
        if not det:
            raise UpdateFailed(self.last_error or "No forecast data yet")

        self._read_inverter_kw()
        raw = deterministic_raw(det, self.planes, self.params, self.latitude, self.longitude)
        await self._calibrate(now)
        self._maybe_orient(now)
        if not getattr(self, "_strings_checked", False):
            self._strings_checked = True
            from . import strings  # noqa: PLC0415

            self.hass.async_create_background_task(
                strings.async_enable_string_entities(self.hass), f"{DOMAIN} strings"
            )
        ens = self._cache.get("ens", {})
        percentiles = (
            {k: tuple(v) for k, v in ens.get("p", {}).items()}
            if ens.get("hash") == self.model_hash
            else {}
        )
        forecast = build_forecast(
            raw,
            percentiles,  # type: ignore[arg-type]
            self.factor,
            self.limit,
            self.total_kwp,
            issued=self.data_age,
        )
        self._remember_hours(forecast, now)
        self._store.async_delay_save(lambda: self._cache, 5)
        return forecast

    async def _fetch_if_due(self, now: datetime) -> None:
        force, self._force = self._force, False
        backoff = self._ts("backoff_until")
        if backoff and now < backoff:
            self.last_error = f"Rate limited until {backoff.isoformat()}"
            return
        if self.last_api_call and now - self.last_api_call < MIN_API_INTERVAL:
            return

        det_at = self._ts("det_at")
        det_due = (
            force
            or det_at is None
            or not self._cache.get("det")
            or now - det_at >= self.api_interval
            or self._cache.get("det_loc") != [self.latitude, self.longitude, self.days]
        )
        ens = self._cache.get("ens", {})
        ens_at = self._ts("ens_at")
        ens_due = bool(self.models) and (
            ens.get("hash") != self.model_hash
            or ens_at is None
            or now - ens_at >= ENSEMBLE_INTERVAL
        )
        det2_at = self._ts("det2_at")
        second_due = det_due or det2_at is None or now - det2_at >= self.api_interval
        if not det_due and not ens_due and not second_due:
            return

        self.last_api_call = now
        try:
            if det_due:
                det = await self.client.forecast(self.days)
                self._cache["det"] = {"minutely_15": det["minutely_15"]}
                self._cache["det_at"] = now.isoformat()
                self._cache["det_loc"] = [self.latitude, self.longitude, self.days]
            if ens_due:
                await self._fetch_ensemble(now)
            if second_due:
                await self._fetch_second(now)
            self.last_error = None
        except OpenMeteoRateLimited as err:
            self._cache["backoff_until"] = (now + err.retry_after).isoformat()
            self._handle_failure(now, str(err))
        except OpenMeteoError as err:
            self._handle_failure(now, str(err))

    async def _fetch_second(self, now: datetime) -> None:
        """The second weather model; a failure only hides it, the main forecast goes on."""
        try:
            det2 = await self.client.forecast(2, SECOND_MODEL)
        except OpenMeteoRateLimited:
            raise
        except OpenMeteoError as err:
            _LOGGER.debug("Second model %s not available: %s", SECOND_MODEL, err)
            return
        self._cache["det2"] = {"minutely_15": det2["minutely_15"]}
        self._cache["det2_at"] = now.isoformat()

    def second_energy(self, start: datetime, end: datetime) -> float | None:
        """Energy (kWh) the second weather model expects between start and end."""
        det2 = self._cache.get("det2")
        if not det2 or not self.planes:
            return None
        try:
            raw = deterministic_raw(det2, self.planes, self.params, self.latitude, self.longitude)
            fc = build_forecast(raw, {}, self.factor, self.limit, self.total_kwp)
            return fc.energy(start, end)
        except Exception:  # noqa: BLE001 - display only
            return None

    async def _fetch_ensemble(self, now: datetime) -> None:
        answers: list[dict[str, Any]] = []
        for model in self.models:
            try:
                answers.append(await self.client.ensemble(model, min(self.days, 7)))
            except OpenMeteoRateLimited:
                raise
            except OpenMeteoError as err:
                _LOGGER.warning("Ensemble model %s not available: %s", model, err)
        if not answers:
            return
        self._cache["ens"] = {
            "hash": self.model_hash,
            "p": ensemble_percentiles(
                answers, self.planes, self.params, self.latitude, self.longitude
            ),
        }
        self._cache["ens_at"] = now.isoformat()

    def _handle_failure(self, now: datetime, message: str) -> None:
        self.last_error = message
        det_at = self._ts("det_at")
        if det_at and now - det_at < CACHE_MAX_AGE and self._cache.get("det"):
            _LOGGER.warning(
                "Open-Meteo update failed (%s); using data from %s",
                message,
                det_at.isoformat(),
            )
            return
        raise UpdateFailed(f"Open-Meteo update failed: {message}")

    # -------------------------------------------------------------- calibration
    def _remember_hours(self, forecast: Forecast, now: datetime) -> None:
        """Keep the latest raw forecast of each upcoming hour for calibration."""
        if not self.calibration_sensor:
            return
        hist: dict[str, float] = self._cache.setdefault("hist", {})
        start = now.replace(minute=0, second=0, microsecond=0) + HOUR
        for i in range(24):
            h = start + HOUR * i
            raw = sum(p.raw * 0.25 for p in forecast.periods if h <= p.start < h + HOUR)
            hist[h.isoformat()] = round(raw, 4)
        cutoff = now - timedelta(days=CALIBRATION_DAYS + 2)
        for key in [k for k in hist if dt_util.parse_datetime(k) < cutoff]:
            del hist[key]

    async def _calibrate(self, now: datetime) -> None:
        """Once a day, compare yesterday's forecast with the real production."""
        if not self.calibration_sensor:
            return
        today = dt_util.as_local(now).date()
        calib: dict[str, Any] = self._cache.setdefault("calib", {"days": {}, "factor": 1.0})
        if calib.get("checked") == today.isoformat():
            return
        calib["checked"] = today.isoformat()
        day = today - timedelta(days=1)
        try:
            actual = await self._actual_hours(day)
        except Exception as err:  # noqa: BLE001 - recorder problems must not break forecasting
            _LOGGER.debug("Calibration skipped: %s", err)
            return
        ratio = calibration_ratio(
            actual,
            self._cache.get("hist", {}),
            self.factor,
            self.limit,
            self.total_kwp,
        )
        if ratio is not None:
            calib["days"][day.isoformat()] = round(ratio, 4)
        keep = sorted(calib["days"])[-CALIBRATION_DAYS:]
        calib["days"] = {k: calib["days"][k] for k in keep}
        values = list(calib["days"].values())
        calib["factor"] = (
            round(min(CALIBRATION_MAX, max(CALIBRATION_MIN, median(values))), 4)
            if len(values) >= CALIBRATION_MIN_DAYS
            else 1.0
        )
        _LOGGER.debug("Calibration %s: ratio %s, factor %s", day, ratio, calib["factor"])

    def _read_inverter_kw(self) -> None:
        """Without an inverter power typed in, read it from the inverters."""
        if self._inv_kw_set:
            return
        from .inverter_power import read_inverter_kw  # noqa: PLC0415

        self.inverter_auto = read_inverter_kw(self.hass)
        limits = [v for v in ((self.inverter_auto or {}).get("kw"), self._max_ac) if v]
        self.limit = min(limits) if limits else None

    def inverter_kw(self) -> float | None:
        """The inverter power in use: typed in, else read from the inverters."""
        cfg = entry_settings(self.config_entry)
        if cfg.get(CONF_INVERTER_KW) not in (None, "", 0):
            return float(cfg[CONF_INVERTER_KW])
        return (self.inverter_auto or {}).get("kw")

    # -------------------------------------------------------------- orientation
    def orient_sensors(self) -> list[str]:
        """What measures the whole production: the calibration sensor, else the PV power."""
        if self.calibration_sensor:
            return [self.calibration_sensor]
        opt = self.optimizer
        return [i["pv"] for i in opt.inverters()] if opt is not None else []

    def _maybe_orient(self, now: datetime) -> None:
        """Once a day, in the evening, look again at the orientation (in the background)."""
        local = dt_util.as_local(now)
        if not self.planes or not self.orient_sensors():
            return
        # after sunset + 15 min, when the day's production is complete
        from homeassistant.helpers.sun import get_astral_event_date  # noqa: PLC0415

        try:
            sunset = get_astral_event_date(self.hass, "sunset", local.date())
        except Exception:  # noqa: BLE001
            sunset = None
        due = (
            now >= sunset + timedelta(minutes=15)
            if sunset is not None
            else local.hour >= 19  # polar day / night: a fixed evening hour
        )
        if not due:
            return
        if self._cache.get("orient_checked") == local.date().isoformat():
            return
        self._cache["orient_checked"] = local.date().isoformat()
        self.hass.async_create_background_task(
            self.async_orientation(auto=True), f"{DOMAIN} orientation"
        )

    async def async_orientation(self, auto: bool = False) -> dict[str, Any]:
        """Guess the orientation from the last year (today included); keep and return the result."""
        from . import orient, strings  # noqa: PLC0415

        now = dt_util.utcnow()
        sensors = self.orient_sensors()
        if not sensors:
            return {"error": "no_sensor"}
        if auto:
            await strings.async_enable_string_entities(self.hass)
        today = dt_util.as_local(now).date()
        first = today - timedelta(days=ORIENT_DAYS)
        try:  # a whole year of past weather, from the archive
            data = await self.client.past_range(first.isoformat(), today.isoformat())
        except OpenMeteoError as err:
            _LOGGER.debug(
                "Weather archive failed (%s), using the last %s days", err, ORIENT_FALLBACK_DAYS
            )
            try:
                data = await self.client.past_hourly(ORIENT_FALLBACK_DAYS)
            except OpenMeteoError as err2:
                return {"error": str(err2)}
        weather = orient.weather_hours(data, self.latitude, self.longitude)
        start = dt_util.start_of_local_day(first)
        actual: dict[str, dict[str, float]] = {}
        for sensor in sensors:  # one statistics query per sensor for the whole year (today too)
            try:
                per_day = await self._actual_range(sensor, start, now)
            except Exception:  # noqa: BLE001 - recorder problems: without this sensor
                continue
            for day, part in per_day.items():
                hours = actual.setdefault(day, {})
                for k, v in part.items():
                    hours[k] = hours.get(k, 0.0) + v
        # weeks recorded with a wrong clock / time zone (production hours off): left out
        shifted = orient.shifted_days(actual)
        for day in shifted:
            actual.pop(day, None)
        planes = [
            {
                "subentry_id": sub.subentry_id,
                "name": sub.title,
                "azimuth": float(sub.data[CONF_AZIMUTH]),
                "tilt": float(sub.data[CONF_TILT]),
                "kwp": float(sub.data[CONF_KWP]),
            }
            for sub in self.config_entry.subentries.values()
            if sub.subentry_type == SUBENTRY_TYPE_PLANE
        ]
        result = await self.hass.async_add_executor_job(
            orient.fit,
            planes,
            self.params,
            self.latitude,
            self.longitude,
            weather,
            actual,
            self.limit,
        )
        # each string on its own (when the inverter reports PV voltage and current)
        found = strings.string_entities(self.hass)
        string_res = []
        for s in found:
            series: dict[str, dict[str, float]] = {}
            try:
                if s.get("power"):  # kW, from the string's own power sensor
                    per_day = await self._actual_range(s["power"], start, now)
                else:
                    vd = await self._actual_range(s["voltage"], start, now)
                    ad = await self._actual_range(s["current"], start, now)
                    per_day = {
                        d: {k: vd[d][k] * ad[d][k] / 1000 for k in vd[d] if k in ad[d]}
                        for d in vd
                        if d in ad
                    }
            except Exception:  # noqa: BLE001
                per_day = {}
            for day_iso, hrs in per_day.items():
                if hrs and day_iso not in shifted:
                    series[day_iso] = hrs
            one = [{"azimuth": 180, "tilt": 30, "kwp": 1.0, "name": s["name"]}]
            r = await self.hass.async_add_executor_job(
                orient.fit, one, self.params, self.latitude, self.longitude, weather, series, None
            )
            # the share on the same (fully clear) days for every string
            common = set(result.get("clear_days") or []) or set(r["clear_days"])
            energy = sum(sum(h.values()) for d, h in series.items() if d in common)
            string_res.append(
                {
                    **s,
                    "days": len(r["days"]),
                    "azimuth": r["planes"][0]["azimuth"] if r["planes"] else None,
                    "tilt": r["planes"][0]["tilt"] if r["planes"] else None,
                    "energy_clear_kwh": round(energy, 2),
                }
            )
        total = sum(x["energy_clear_kwh"] for x in string_res) or 0.0
        for x in string_res:
            x["share"] = round(x["energy_clear_kwh"] / total, 4) if total else None
        # panels grouped by orientation, when every panel has an optimizer
        from . import optimizers as optmod  # noqa: PLC0415

        opts = optmod.find_optimizers(self.hass)
        if "huawei_solar_plus" in self.hass.config.components:
            # Huawei Solar Plus already finds the roof faces (with the ones marked on the
            # map): the page reads its result, nothing is computed twice.
            result["optimizers"] = {"source": "huawei_solar_plus", "optimizers": len(opts)}
        elif opts:
            lat, lon, par = self.latitude, self.longitude, self.params

            def fit_one(series: dict[str, dict[str, float]]) -> dict[str, Any]:
                one = [{"azimuth": 180, "tilt": 30, "kwp": 1.0}]
                return orient.fit(one, par, lat, lon, weather, series, None)

            try:
                odata = await optmod.async_hourly(self.hass, [o["power"] for o in opts])
                merged: dict[str, dict[str, float]] = {}
                for per in odata.values():
                    for day, hrs in per.items():
                        m = merged.setdefault(day, {})
                        for k, v in hrs.items():
                            m[k] = m.get(k, 0.0) + v
                bad = shifted | orient.shifted_days(merged)
                for per in odata.values():
                    for day in bad:
                        per.pop(day, None)
                result["optimizers"] = await self.hass.async_add_executor_job(
                    optmod.analyse, opts, odata, weather, fit_one, self.limit
                )
            except Exception as err:  # noqa: BLE001 - never lose the rest for it
                _LOGGER.debug("Optimizer grouping failed: %s", err)
                result["optimizers"] = {"error": str(err), "optimizers": len(opts)}
        old = self._cache.get("orient") or {}
        result["strings"] = string_res
        result["skipped_days"] = len(shifted)
        result["at"] = now.isoformat()
        same = [(p["azimuth"], p["tilt"]) for p in result.get("planes", [])] == old.get("sugg")
        result["sugg"] = [(p["azimuth"], p["tilt"]) for p in result.get("planes", [])]
        result["dismissed"] = bool(old.get("dismissed")) and same
        self._cache["orient"] = result
        self._store.async_delay_save(lambda: self._cache, 5)
        if auto and result.get("worth") and not result["dismissed"] and not same:
            self._notify_orientation(result)
        return result

    def orientation(self) -> dict[str, Any] | None:
        return self._cache.get("orient")

    def dismiss_orientation(self) -> None:
        if self._cache.get("orient"):
            self._cache["orient"]["dismissed"] = True
            self._store.async_delay_save(lambda: self._cache, 5)

    def _notify_orientation(self, result: dict[str, Any]) -> None:
        from homeassistant.components import persistent_notification  # noqa: PLC0415

        ro = (self.hass.config.language or "").startswith("ro")
        rows = [
            f"{p['name'] or '-'}: {p['azimuth_now']:.0f}°/{p['tilt_now']:.0f}° → "
            f"{p['azimuth']}°/{p['tilt']}°"
            for p in result["planes"]
        ]
        n = len(result["days"])
        if ro:
            title = "Dynamic Battery: orientarea panourilor"
            msg = (
                f"Din producția a {n} zile senine, panourile par orientate altfel decât în "
                "prognoză:\n\n" + "\n".join(rows) + "\n\nDeschide pagina Dynamic Battery "
                "și apasă „Aplică în prognoză” ca prognoza să le folosească."
            )
        else:
            title = "Dynamic Battery: panel orientation"
            msg = (
                f"From the production of {n} clear days, the panels seem to face another "
                "way than in the forecast:\n\n" + "\n".join(rows) + "\n\nOpen the Dynamic "
                'Battery page and tap "Apply to the forecast".'
            )
        persistent_notification.async_create(
            self.hass,
            msg,
            title=title,
            notification_id=f"{DOMAIN}_orient_{self.config_entry.entry_id}",
        )

    async def _actual_range(
        self, sensor: str, start: datetime, end: datetime
    ) -> dict[str, dict[str, float]]:
        """Production per hour over a whole period, in one statistics query: day → hour → value."""
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
            statistics_during_period,
        )

        state = self.hass.states.get(sensor)
        dc = state.attributes.get("device_class") if state else None
        unit = str(state.attributes.get("unit_of_measurement") or "") if state else ""
        is_power = dc == "power" or unit in ("W", "kW", "MW")
        is_mean = is_power or dc in ("voltage", "current") or unit in ("V", "A")
        types: set[Any] = {"mean"} if is_mean else {"change"}
        units = {"power": "kW"} if is_power else ({} if is_mean else {"energy": "kWh"})
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            dt_util.as_utc(start),
            dt_util.as_utc(end),
            {sensor},
            "hour",
            units,
            types,
        )
        out: dict[str, dict[str, float]] = {}
        for row in stats.get(sensor, []):
            value = row.get("mean" if is_mean else "change")
            if value is None:
                continue
            begin = row["start"]
            when = (
                dt_util.utc_from_timestamp(begin)
                if isinstance(begin, (int, float))
                else dt_util.as_utc(begin)
            )
            day = dt_util.as_local(when).date().isoformat()
            out.setdefault(day, {})[when.isoformat()] = max(0.0, float(value))
        return out

    async def _actual_hours(self, day: Any, sensor: str | None = None) -> dict[str, float]:
        """Real production per hour (kWh) from long-term statistics."""
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
            statistics_during_period,
        )

        start_local = dt_util.start_of_local_day(day)
        start = dt_util.as_utc(start_local)
        end = dt_util.as_utc(start_local + timedelta(days=1))
        sensor = sensor or self.calibration_sensor
        state = self.hass.states.get(sensor) if sensor else None
        dc = state.attributes.get("device_class") if state else None
        unit = str(state.attributes.get("unit_of_measurement") or "") if state else ""
        is_power = dc == "power" or unit in ("W", "kW", "MW")
        is_mean = is_power or dc in ("voltage", "current") or unit in ("V", "A")
        types: set[Any] = {"mean"} if is_mean else {"change"}
        units = {"power": "kW"} if is_power else ({} if is_mean else {"energy": "kWh"})
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            end,
            {sensor},
            "hour",
            units,
            types,
        )
        out: dict[str, float] = {}
        for row in stats.get(sensor, []):
            value = row.get("mean" if is_mean else "change")
            if value is None:
                continue
            begin = row["start"]
            when = (
                dt_util.utc_from_timestamp(begin)
                if isinstance(begin, (int, float))
                else dt_util.as_utc(begin)
            )
            out[when.isoformat()] = max(0.0, float(value))
        return out


def calibration_ratio(
    actual: dict[str, float],
    hist: dict[str, float],
    factor: float,
    limit: float | None,
    total_kwp: float,
) -> float | None:
    """Ratio real / forecast for one day, using only unclipped daylight hours."""
    sum_actual = sum_raw = 0.0
    hours = 0
    for key, real in actual.items():
        raw = hist.get(key)
        if raw is None or raw < 0.05 * total_kwp:
            continue
        expected = raw * factor
        if limit and (expected >= 0.85 * limit or real >= 0.85 * limit):
            continue  # clipping hides the true potential of the hour
        sum_actual += real
        sum_raw += raw
        hours += 1
    if hours < 3 or sum_raw <= 0:
        return None
    ratio = sum_actual / sum_raw
    # A full day of snow / an outage is not a calibration signal.
    if not 0.2 <= ratio <= 3:
        return None
    return ratio
