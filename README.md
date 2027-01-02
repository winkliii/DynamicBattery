# Dynamic Battery

*Solar forecast + dynamic battery charging for Home Assistant (formerly Solar Forecast Free).*

[Română](README.ro.md)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=winkliii&repository=DynamicBattery&category=integration)
[![Latest release](https://img.shields.io/github/v/release/winkliii/DynamicBattery?label=latest)](https://github.com/winkliii/DynamicBattery/releases/latest)

**Links that always point to the newest version:** install / update from HACS with the button above
(it opens the integration in your own Home Assistant), or download it from
<https://github.com/winkliii/DynamicBattery/releases/latest>.

A free PV production forecast and battery charge optimisation for Home Assistant. No account, no API key, no
subscription. Weather comes from [Open-Meteo](https://open-meteo.com/), and the
PV model runs locally inside Home Assistant.

* **P10 / P50 / P90**, like Solcast: P50 comes from the best 15-minute model for
  your location. The spread comes from up to four weather ensembles (DWD ICON,
  ECMWF, NOAA GFS, Canada GEM), with all their members pooled together.
* **Solcast-compatible sensors and attributes** (`estimate`, `estimate10`,
  `estimate90`, `detailedForecast` every 30 minutes, `detailedHourly`), so
  automations written for Solcast keep working once you change the entity ids.
* **Energy dashboard** solar forecast.
* **Charge limit in W or in A**: Huawei limits the charge in W; Solis
  (solis_modbus), Deye / Sunsynk (solarman), GoodWe, SolaX and Victron in amperes —
  the power is turned into A with the battery voltage sensor (found automatically).
  Growatt (limit in %) and SolisCloud (no charge-limit number) are not supported yet.
* **Solar production**: a row above the battery with the power of all inverters added up,
  today's yield and the forecast now; with more inverters, tap it to see each one
  (power, yield today, share of the total). The inverters are detected automatically.
* **House consumption** next to Solar production: the house power (without the car when
  it is measured apart) and how much of it the panels cover right now.
* **Forecast sources side by side**: today's value of each forecast is listed under the
  forecast bar and the one in use is marked. Besides the main forecast, a second weather
  model (Open-Meteo ECMWF) is always shown for comparison, plus Solcast / Forecast.Solar
  if you have them.
* **Orientation from production**: every evening, 15 minutes after sunset (today's production
  included), the integration compares the shape of the production on the clear days of the
  last year (the weather of each past hour from the Open-Meteo archive; 92 days if the archive
  does not answer) with the one calculated for many
  orientations. When the panels clearly face another way than in the forecast, it says so
  (notification + a box on the page) and "Apply to the forecast" updates the planes. Also
  in ⚙ Settings → ☀ Forecast → "Calculate now". Partly cloudy days count too, through their
  clear hours, and hours that are always weaker on clear days (a tree, a chimney) are
  recognised as shade and left out, so a morning shade does not pull the result west.
* **Not only Huawei.** The entities are found by their names in the integrations of Huawei,
  Solis, GoodWe, Deye / Sofar (Solarman), Sunsynk, Growatt, Sungrow, SolarEdge, Victron, FoxESS,
  Fronius and SMA: grid voltage, feed-in limit (in W or in % of the inverter power), inverter
  faults, rated power and the PV strings (PV1 / MPPT1 / DC1 / Input 1 …, with their power
  sensor when there is one). Panel-level data from optimizers and microinverters of any brand
  (Huawei, Tigo, SolarEdge, Enphase, Hoymiles / OpenDTU, APsystems, Deye micro…; one entry per
  channel on multi-panel microinverters). Night discharge starts without scripts on Huawei,
  Victron (negative ESS setpoint), Sungrow (forced mode), FoxESS (force discharge), SolarEdge
  (remote control), GoodWe (eco discharge) and Solis (RC force), and puts the previous settings
  back in the morning.
* **With Huawei Solar Plus:** its roof faces (found from the optimizers' history and the faces
  marked on the satellite map) are shown in ⚙ Settings → ☀ Forecast with **Use in the forecast**,
  instead of computing them a second time; its **🏠 House in 3D** card (faces, panels, map
  marking) sits collapsed at the bottom of the battery page.
* **AC overvoltage guard** (off by default, ⚙ Settings → 🔋 Battery → ⚡): at the end of a weak
  grid the inverter raises the voltage while it exports and disconnects at about 253 V. The guard
  learns the trip voltage of your inverter (from its state / alarms), how much the export raises
  the voltage (V = V0 + k·P) and the hours of the day when the voltage gets high; in those hours
  it lowers the inverter's maximum feed-in power in advance, and near the trip at any time, then
  gives it back slowly. What no longer goes into the grid goes into the battery: the charge limit
  is raised only as much as needed, not to the maximum. Automatic or manual (it only shows what
  it would do, with "Apply"); the page shows the voltage, the learned trip and hours, the rise per
  kW and the trips avoided.
  **Q-U curve:** it also learns how much the inverter's reactive power moves the voltage
  (V = V0 + kP·P + kQ·Q, from the reactive power sensor) and tunes the inverter's own Q-U
  curve (6 points, U/Un % and Q/S) to use as little reactive power as possible while keeping
  the voltage under the trip at full feed-in; until it has learned, it shows a curve known to
  work on a Huawei SUN2000. The curve is set in FusionSolar → Reactive power curve adjustment
  (the inverter applies it by itself, in real time); with **Huawei Solar Plus** v0.6.0 or newer
  the page also reads the inverter's curve and its reactive power mode and shows them next to
  the recommended one. Nothing is written to the inverter. Curves must follow the grid
  operator's requirements.
* **Night discharge into the grid** (off by default, ⚙ Settings → 🔋 Battery): in summer the
  battery often still holds half its charge at sunrise and fills by noon, after which the
  inverter / export limit cuts the panels. Before such days only, the battery is discharged
  into the grid at night (from 22:00 by default) down to what the night consumption still needs
  plus the morning reserve, so tomorrow's panels fill it instead of being cut. The day's dynamic
  charging stays. Huawei Solar is commanded directly (forcible discharge to a SOC); other
  inverters through two scripts you choose (they get `target_soc` and `power_w`). The page shows
  tonight's plan, the discharge while it runs (with "Stop now") and last night's result.
* **House consumption learned from history**: a small local model learns the expected
  consumption for every hour of the day (working days and weekends apart) from Home
  Assistant's long-term statistics of the house consumption sensor — the car is taken out.
  Those statistics are kept for months, so it works right after a fresh install. It is
  tested on the last 7 days and used instead of the fixed "house consumption" only when it
  predicts better; the House consumption tile shows the next 24 hours and how much better it is.
* **Inverter power read automatically**: when "Inverter power" is left empty, it is read
  from the inverters (their rated power sensors, added up, else the model name, e.g.
  SUN2000-10KTL → 10 kW) and used to cut the forecast and in the battery optimisation.
* **Panels grouped from the optimizers**: with one optimizer per panel (Huawei SUN2000-xxxW-P,
  MERC) the integration groups the panels that produce the same daily shape on the sunny hours,
  counts them, and finds each group's orientation and tilt — e.g. "Group 1: 22 panels × 450 W =
  9.9 kWp, 200° / 30°". "Put the groups into the panel planes" fills the forecast planes (check
  and Save). Panels producing clearly less than the rest of their group are listed (shade, dirt
  or a faulty optimizer). In ⚙ Settings → ☀ Forecast, next to the orientation.
* **PV strings**: the string voltage / current sensors the inverter integration leaves
  disabled are turned on (you get a notification with the list). Tap Solar production to
  see each string's power, share, expected power now and guessed orientation.
* **Each battery on its own**: with more batteries, tap the Battery tile ("3 batteries ›")
  for a page with every battery's charge, charging / discharging power and time left
  until full or empty. Only values your system reports are shown.
* **Detect again after adding devices**: ⚙ Settings → 🔋 Battery → "Detect again
  (new devices)" (also in the integration's options) fills only what is empty and
  adds the batteries of new inverters; what you set stays.
* **More inverters, each with its battery**: e.g. three inverters with three
  batteries, two with two, or two with only one battery — found automatically
  (by device). The optimisation works on the totals (capacity, SOC weighted by
  capacity, charging power) and shares one global charging power between the
  batteries by what each still needs to fill; a full or offline battery gets
  nothing and the others take its part. Energy managers in front of the
  inverters (SmartGuard, EMMA, dongle) are left out.
* **Approve from the phone**: when turning the optimisation on is recommended, the
  phones you tick (Home Assistant app) get a notification with **Turn on** /
  **Only today** (off at sunset) / **No**. It starts only if you approve.
* **Pick the forecast the battery uses**: the built-in one (with P10), or another
  solar forecast already installed in Home Assistant — Solcast (uses its P10),
  Forecast.Solar or Open-Meteo Solar Forecast. They are found automatically
  (⚙ Settings → ☀ Forecast); several entries of the same integration are added up.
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
   `https://github.com/winkliii/DynamicBattery` with the type
   **Integration**, then click **Download**.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Dynamic Battery**.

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
# after (default device name "Dynamic Battery")
{{ states('sensor.dynamic_battery_forecast_today') }}
{{ state_attr('sensor.dynamic_battery_forecast_remaining_today', 'estimate10') }}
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

## Battery charge optimisation (optional)

On sunny days a battery left alone fills up by mid-morning, and at noon the
inverter or the export limit cuts the production. This part of the
integration delays the charge: the battery is charged only with the surplus
above an export threshold, and only while the forecast says there is enough
production left to fill it before sunset. It works with any inverter that has
a **`number` entity for the maximum battery charging power** in Home Assistant
(W or kW; the min / max are read from the entity).

### Setup

**Settings → Devices & services → Dynamic Battery → Configure → Battery
charge optimisation** (or the **⚙ Settings** button on the page) and choose:

| Field | What to choose |
|---|---|
| Charge limit | The `number` entity with the maximum battery charging **power** |
| State of charge | Battery % sensor |
| Battery power | Charge / discharge power, positive while charging (tick *invert* otherwise) |
| Grid export power | Power sent to the grid, positive while exporting (tick *invert* otherwise) |
| EV charger (optional) | Power of the charger / its meter; counted as consumption above the car threshold |
| Other big loads (optional) | Heat pump, pool, water heater…; their power now counts as consumption until sunset, like the car |
| PV power, house load, export limit, price (optional) | Only for the "gain" sensors |

**All settings on the page.** ⚙ Settings has two tabs: **☀ Forecast** (location, orientations / tilts / kWp — add, change, remove —, inverter and AC limit, losses, temperature coefficient, albedo, calibration sensor, weather models, update interval, days) and **🔋 Battery**. The same settings are also in *Settings → Devices & services → Dynamic Battery → Configure*.

**Automatic detection.** The first time, and with the **🔍 Detect
automatically** button in ⚙ Settings, the integration looks through your
entities and fills the fields: the charge-limit `number`, state of charge,
battery power, grid export (feed-in sensor or the smart meter), the EV
charger / garage meter (with the other candidates listed below the field) and
big loads (heat pump, pool, water heater, air conditioning). The signs are
known for Huawei, Solarman / Deye, Sunsynk, GoodWe, SolaX, Solis and Victron;
for other integrations check them. Nothing is saved until you press Save.

Then turn on **switch "Battery optimisation"** (it starts off).

> [!WARNING]
> Do not run it together with another automation that changes the same
> charge limit. When the switch is turned off, and at sunset, at night and when
> the integration is unloaded while it is on, the limit is put back to the
> maximum. While it is off, the integration does not touch the inverter.

### Sign check at installation (do it once)

Power sensors do not all use the same sign, and a wrong sign makes the
optimisation wrong. In ⚙ Settings → 🔋 Battery → **🧪 Sign check** →
**Run the check (~2 min)**:

1. battery charge and discharge limits = 0, inverter production = 0 → the house
   takes everything from the grid: the grid sensor must show **import**;
2. discharge back on, production and charge still 0 → the battery covers the
   house: the battery sensor must show **discharging**.

The original values are always put back. The result ticks the *invert*
boxes; press Save. It needs the discharge-limit and production-limit `number`
entities (Huawei: *Maximum discharging power*, *Power derating*; detected
automatically). Without them, do the same by hand (or at night) as explained
on the page.

On top of that the integration keeps checking: with no production (or the
sun down) and the battery not discharging, export is impossible — if the grid
sensor shows export for 3 minutes, its sign is flipped and you get a
notification.

### Car charging: solar surplus by day, grid at night (optional)

Drop-down **Car charging** on the page (or in ⚙ Settings → 🔋 Battery): *The battery may charge the car* (normal) or
*Solar surplus by day, grid at night*. With the second one, while the car charges (car meter
above the car threshold), the battery's discharge limit follows the house
consumption (+150 W, in 100 W steps, every 30 s), so the battery feeds the
house and the car charges from the grid — e.g. night charging on a cheap
tariff. When the car stops, the original discharge limit is put back (also on
switch-off, restart or removal). Needs the discharge limit `number` and the
car meter; tick *I have a separate meter for the house in the panel* and choose
it (⚙ Settings) if you have one, otherwise house = total load − car.

### Should I turn it on? — the recommendation

The integration simulates today (from now) and the next days, with the
forecast, your planes, inverter limit, export limit, house consumption and
battery: once **normally** (the battery charges as soon as there is surplus)
and once **with the optimisation**. Production that the inverter / grid cannot
take after the battery is full is lost; the difference between the two runs is
the gain.

* `sensor.*_optimisation_recommendation`: **recommended** (a day saves at
  least 0.5 kWh and the battery still fills before sunset), **not needed**,
  **battery would not fill**, unknown. Per-day details in its attributes.
* `sensor.*_expected_gain_next_days` (kWh).
* While the switch is off and it is recommended, a notification is shown once
  a day (can be turned off in the settings) and the page shows a green box with
  a **Turn on** button.

It only recommends; it never turns the optimisation on by itself.

### Daily threshold: automatic or manual

On the page, **Daily threshold → Automatic / Manual**
(`switch.*_calculate_daily_threshold_automatically`). Automatic: every day the
threshold is the forecast production from which normal charging would start
to lose energy at the inverter / export limit on *your* system (the day's
forecast shape scaled until at least 0.5 kWh would be cut, with the battery
starting at 20 %). Manual: the value you set (typing a value switches to
manual). The recommended value is always shown next to it, with **Use the
recommendation**.

### Charging power and time to full

The charge limit is recalculated every *recalculation interval* (30 s …
15 min, in ⚙ Settings). The battery tile shows the time until 100 % at the
current charging power, updated live, and otherwise the time the battery will
be full from the forecast. Sensors: *Time until battery full* (min) and
*Battery full at (forecast)*.

### Battery settings of the inverter

Backup reserve, minimum discharge and maximum charge (all in %) are taken from
the inverter's own settings (detected automatically, e.g. Huawei *Backup power
SOC*, *End-of-discharge SOC*, *End-of-charge SOC*; Deye *shutdown SOC*…). They
are shown on the page and can be changed there (− / +, written to the
inverter). The battery counts as full at the maximum charge; overnight it is
not counted below the higher of the backup reserve and the minimum discharge.

### The rules

Every 2 minutes (configurable):

1. target = current charging power + grid export − export threshold, between
   0 and the maximum, rounded to 100 W;
2. the target is used only if all values are valid, **today's forecast ≥ the
   daily threshold**, **sunset is more than the reserve hours away**, and the
   **remaining P10 forecast − (house + car) consumption until sunset ≥ energy
   missing in the battery × safety factor**;
3. otherwise the limit is the maximum;
4. the limit changes only when the difference is at least the minimum step, or
   when the target is 0 or the maximum.

| Parameter | Default |
|---|---|
| Maximum charge limit | the entity's max |
| Battery capacity | 20 kWh |
| Average house consumption | 0.8 kW |
| Safety factor | 1.5 |
| Reserve hours before sunset | 2.5 h |
| Minimum step | 300 W |
| Car threshold | 300 W |
| Export threshold (number entity) | 5000 W |
| Daily forecast threshold (number entity) | automatic (manual: 40 kWh) |

### Entities and page

* `switch.*_battery_optimisation`, `number.*_export_threshold`,
  `number.*_daily_forecast_threshold`;
* `sensor.*_battery_optimisation_status` (off / night / delaying /
  charging at full power) with the details in its attributes, `…_reason`,
  `…_charge_limit_target`;
* gain: power, energy (total, today, month) and money (today, month, total).
  Gain = min(charging power, PV − min(inverter limit, export limit + house
  load)), while the optimisation is on: production that would otherwise be
  cut.

A page **"Battery optimisation"** is added to the sidebar (hide it in the
settings). The same card can be put on any dashboard: `type:
custom:solar-forecast-free-card`.

### Examples

| Inverter (integration) | Charge limit | Battery power | Grid export |
|---|---|---|---|
| Huawei SUN2000 (huawei_solar) | `number.inverter_maximum_charging_power` (or `number.batteries_maximum_charging_power`) | `sensor.batteries_charge_discharge_power` | `sensor.power_meter_active_power` (positive = export) or EMMA `sensor.emma_feed_in_power` |
| Solis (solis_modbus / solax) | the battery max charge power number, if your integration exposes it in W | battery power sensor | meter power, tick *invert* if import is positive |
| Deye / Sunsynk (Solarman) | `number.*_battery_max_charging_power` if present (some only expose current in A — not suitable) | `sensor.*_battery_power` (often negative = charging → tick invert) | `sensor.*_grid_power` (often negative = export → tick invert) |
| GoodWe (goodwe) | power limit number, if available | `sensor.battery_power` | `sensor.active_power` |
| Victron (Modbus / MQTT) | ESS max charge power number | battery power | grid L1–L3 sum / grid power |

Entity names differ between integrations and versions: check that the number
really is a **power** limit and that the signs match before you turn it on.

## Development

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pip install -r requirements_test.txt home-assistant-frontend -c "$(python -c 'import homeassistant,os;print(os.path.dirname(homeassistant.__file__))')/package_constraints.txt"
pytest -q
```

CI runs hassfest, the HACS validation and the tests (`.github/workflows/validate.yml`).

## License

MIT. Weather data © Open-Meteo.com, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
