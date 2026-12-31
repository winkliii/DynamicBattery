"""House consumption learned from Home Assistant's own history.

A small model, no external service: the expected power for every hour of the
day, separately for working days and weekends, from the recorder's long-term
hourly statistics of the house consumption sensor (recent days count more).
The statistics are kept by Home Assistant for months, so on a fresh install
the model learns at once from the weeks before.

It is used only when, on the last days left out of the learning, it predicts
the consumption better than the fixed "house consumption" setting.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

LEARN_DAYS = 35
TEST_DAYS = 7
MIN_TRAIN_DAYS = 7
MIN_TEST_DAYS = 3
HALF_LIFE_DAYS = 14.0
BETTER = 0.95  # the model must be at least 5 % better than the fixed value


def _kind(local: datetime) -> int:
    return 1 if local.weekday() >= 5 else 0


def build(samples: dict[datetime, float], now: datetime) -> dict[str, Any]:
    """Hourly profile (24 values per day kind) from local-time samples in kW."""
    acc = [[[0.0, 0.0] for _ in range(24)] for _ in range(2)]
    hour_acc = [[0.0, 0.0] for _ in range(24)]
    days: set[Any] = set()
    for when, kw in samples.items():
        age = max((now - when).total_seconds() / 86400, 0.0)
        w = 0.5 ** (age / HALF_LIFE_DAYS)
        cell = acc[_kind(when)][when.hour]
        cell[0] += kw * w
        cell[1] += w
        hour_acc[when.hour][0] += kw * w
        hour_acc[when.hour][1] += w
        days.add(when.date())
    hourly = [s / n if n else None for s, n in hour_acc]
    known = [v for v in hourly if v is not None]
    mean = sum(known) / len(known) if known else None
    profile = [
        [
            (c[0] / c[1]) if c[1] else (hourly[h] if hourly[h] is not None else mean)
            for h, c in enumerate(acc[k])
        ]
        for k in range(2)
    ]
    return {"profile": profile, "days": len(days)}


def predict(model: dict[str, Any] | None, local: datetime) -> float | None:
    """Expected house power (kW) in the hour of `local`."""
    if not model:
        return None
    return model["profile"][_kind(local)][local.hour]


def average(model: dict[str, Any] | None, start: datetime, end: datetime) -> float | None:
    """Mean expected power (kW) between two times."""
    if not model or end <= start:
        return None
    total = hours = 0.0
    t = start
    while t < end:
        nxt = min(t.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1), end)
        h = (nxt - t).total_seconds() / 3600
        v = predict(model, dt_util.as_local(t))
        if v is None:
            return None
        total += v * h
        hours += h
        t = nxt
    return total / hours if hours else None


def fit(samples: dict[datetime, float], now: datetime, fixed_kw: float) -> dict[str, Any]:
    """Learn, then test on the last days left out; `usable` only when better."""
    cut = now - timedelta(days=TEST_DAYS)
    train = {t: v for t, v in samples.items() if t < cut}
    test = {t: v for t, v in samples.items() if t >= cut}
    out: dict[str, Any] = {
        "usable": False,
        "days": len({t.date() for t in samples}),
        "fixed_kw": fixed_kw,
    }
    tr = build(train, cut)
    test_days = len({t.date() for t in test})
    if tr["days"] < MIN_TRAIN_DAYS or test_days < MIN_TEST_DAYS:
        out["reason"] = "few_days"
        return out
    err_m = sum(abs(v - (predict(tr, t) or 0.0)) for t, v in test.items()) / len(test)
    err_f = sum(abs(v - fixed_kw) for v in test.values()) / len(test)
    final = build(samples, now)
    out.update(
        profile=final["profile"],
        mae_model=round(err_m, 3),
        mae_fixed=round(err_f, 3),
        usable=err_m < err_f * BETTER,
    )
    if not out["usable"]:
        out["reason"] = "not_better"
    return out


async def async_hourly_kw(
    hass: HomeAssistant, entity: str, minus: str | None, days: int = LEARN_DAYS
) -> dict[datetime, float]:
    """Hourly mean power (kW, local time) of `entity`, minus `minus` (e.g. the car)."""
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
        statistics_during_period,
    )

    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    ids = {entity} | ({minus} if minus else set())
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, start, end, ids, "hour", {"power": "kW"}, {"mean"}
    )

    def rows(eid: str) -> dict[datetime, float]:
        out: dict[datetime, float] = {}
        for row in stats.get(eid, []):
            if row.get("mean") is None:
                continue
            b = row["start"]
            t = dt_util.utc_from_timestamp(b) if isinstance(b, (int, float)) else dt_util.as_utc(b)
            out[dt_util.as_local(t)] = float(row["mean"])
        return out

    main = rows(entity)
    if minus:
        car = rows(minus)
        main = {t: v - car.get(t, 0.0) for t, v in main.items()}
    return {t: max(v, 0.0) for t, v in main.items()}
