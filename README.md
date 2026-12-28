# Solar Forecast Free

[Română](README.ro.md)

A free PV production forecast for Home Assistant. No account, no API key, no
subscription. Weather comes from [Open-Meteo](https://open-meteo.com/), and the
PV model runs locally inside Home Assistant.

* **P10 / P50 / P90**, like Solcast: P50 comes from the best 15-minute model for
  your location. The spread comes from up to four weather ensembles (DWD ICON,
  ECMWF, NOAA GFS, Canada GEM), with all their members pooled together.
* **Solcast-compatible sensors and attributes** (`estimate`, `estimate10`,
  `estimate90`, `detailedForecast` every 30 minutes, `detailedHourly`), so
  automations written for Solcast keep working once you change the entity ids.
* **Energy dashboard** solar forecast.
* **A physical model**: sun position, Hay-Davies transposition for every plane,
  incidence-angle losses (Martin & Ruiz), cell temperature (Faiman) with your
  panels' temperature coefficient, system losses, and clipping at the inverter /
  AC limit.
* **Optional automatic calibration** against your real production sensor.
* **Robust updates**: everything is cached on disk and the last good data is
  used when the API fails (up to 36 h). Retries use exponential backoff,
  `429 / Retry-After` is respected, and calls are kept well below the
  Open-Meteo limits.
* Up to **8 planes** (orientation, tilt, kWp), added and edited from the UI.

> [!IMPORTANT]
> **Open-Meteo's free API is for non-commercial use only** (fewer than 10,000
> calls a day, 5,000 an hour and 600 a minute; data under CC BY 4.0). Using it
> at home is fine. For commercial use (for example, installers who run it for
> their customers) you need an
> [Open-Meteo API subscription](https://open-meteo.com/en/pricing). See the
> [terms](https://open-meteo.com/en/terms). This project is not affiliated with
> Open-Meteo.

## Installation (HACS)

1. In HACS, open **⋮ → Custom repositories**, add
   `https://github.com/DinamicBattery/ha-solar-forecast-free` with the type
   **Integration**, then click **Download**.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Solar Forecast Free**.

Manual installation: copy `custom_components/solar_forecast_free` into
`config/custom_components/` and restart.

Requires Home Assistant 2025.9 or newer. Tested with 2026.10.

## Configuration

**Setup step**

| Field | Meaning |
|---|---|
| Location | Defaults to the Home Assistant location. Move the pin or type the coordinates. |
| Inverter AC limit | Rated AC power of the inverter(s). The forecast is clipped at this value. |
| Maximum AC power | Optional extra limit (e.g. a hard grid limit). Leave it empty if a battery or the house absorbs the excess, since the forecast should show the real production. |
| System losses | Wiring, inverter, soiling, mismatch. Temperature and angle losses are computed separately. 8–14 % is typical. |
| First plane | Name, azimuth (0 = N, 90 = E, 180 = S, 270 = W), tilt (0 = flat), kWp. |

**More planes**: on the integration page, click **Add plane of panels**. Each
plane has a **⋮ → Reconfigure** menu.

**Options** (the gear icon / **Configure**): location, limits, losses,
temperature coefficient, albedo, calibration sensor, ensemble models, update
interval (≥ 15 min) and forecast days (2–14).

## Sensors

Energy is in kWh (Wh for the hour sensors) and power is in W, as in Solcast.

| Sensor | State | Attributes |
|---|---|---|
| Forecast today / tomorrow / day 3…7 | kWh for the day | `estimate`, `estimate10`, `estimate90`, `dayname`, `detailedForecast` (30 min), `detailedHourly` |
| Forecast remaining today | kWh from now to midnight | `estimate`, `estimate10`, `estimate90` |
| Forecast this hour / next hour | Wh | `estimate`, `estimate10`, `estimate90` |
| Power now / in 30 minutes / in 1 hour | W | `estimate`, `estimate10`, `estimate90` |
| Peak forecast today / tomorrow | W | |
| Peak time today / tomorrow | timestamp | |
| API last polled (diagnostic) | timestamp | `last_error`, `ensemble_hours`, `ensemble_models`, `limit_kw`, `total_kwp` |
| Calibration factor (diagnostic) | factor | `sensor`, `daily_ratios` |

Days 3–7 are created disabled. Enable them in the entity settings if you need
them. Each `detailedForecast` item looks like this:
`{"period_start": <local datetime>, "pv_estimate": kW, "pv_estimate10": kW, "pv_estimate90": kW}`.

The `solar_forecast_free.update_forecast` action downloads a new forecast now.
It still runs at most once every 10 minutes.

### Moving from Solcast

Only the entity ids change. For example:

```yaml
# before
{{ states('sensor.solcast_pv_forecast_forecast_today') }}
{{ state_attr('sensor.solcast_pv_forecast_forecast_remaining_today', 'estimate10') }}
# after (default device name "Solar Forecast Free")
{{ states('sensor.solar_forecast_free_forecast_today') }}
{{ state_attr('sensor.solar_forecast_free_forecast_remaining_today', 'estimate10') }}
```

You can run both integrations side by side and compare them before you switch.

## Calibration (optional)

In the options, choose a sensor with your **real production**. It can be an
energy sensor (kWh/Wh, `total_increasing`) or a power sensor, as long as it has
long-term statistics. Once a day, the integration compares yesterday's hourly
forecast (the last forecast issued before each hour) with the recorder
statistics:

* It only uses daylight hours that were not clipped (below 85 % of the limit).
* Days with a ratio outside 0.2–3 are skipped (snow, outages).
* The factor is the **median of the last 14 daily ratios**, kept between 0.5
  and 1.5. It applies only after 3 valid days.

The factor is applied before clipping, so it corrects the panels and their
losses, not the inverter limit.

## How the forecast is made

1. One forecast request (15-minute data: GHI, DHI, DNI, temperature, wind) for
   all planes together. Open-Meteo stamps values at the end of each interval;
   the integration moves them to the start of the period, as Solcast does.
2. For every period and plane: the sun position at the middle of the period,
   then the Hay-Davies plane-of-array irradiance and the incidence-angle
   losses, the Faiman cell temperature, the temperature coefficient and the
   system losses. The planes are summed and the total is clipped.
3. Every 2 hours, one ensemble request per selected model. Each member goes
   through the same model, and P10 / P50 / P90 are taken per hour. The P50 of
   the 15-minute forecast is then scaled by the ensemble ratios P10/P50 and
   P90/P50. Past the ensemble horizon (or with no model selected), a fixed
   spread of 70 % / 115 % is used.

Typical API usage for one entry with the defaults: about 48 forecast calls and
24 ensemble calls a day.

**Limitations**: no horizon or shading profile, snow on panels is not modelled
(calibration skips those days), and accuracy depends on the weather models in
your area. In Europe the DWD ICON and ECMWF models are very good.

## Development

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pip install -r requirements_test.txt -c "$(python -c 'import homeassistant,os;print(os.path.dirname(homeassistant.__file__))')/package_constraints.txt"
pytest -q
```

CI runs hassfest, the HACS validation and the tests (`.github/workflows/validate.yml`).

## License

MIT. Weather data © Open-Meteo.com, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
