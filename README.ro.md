# Solar Forecast Free

[English](README.md)

Prognoză gratuită a producției fotovoltaice pentru Home Assistant, fără cont,
fără cheie API și fără abonament. Datele meteo vin de la
[Open-Meteo](https://open-meteo.com/), iar modelul PV rulează local, în
Home Assistant.

* **P10 / P50 / P90**, ca la Solcast. P50 vine din cel mai bun model pe 15 minute
  pentru locația ta. Marja vine din până la patru ensemble-uri meteo (DWD ICON,
  ECMWF, NOAA GFS, Canada GEM), cu toți membrii lor la un loc.
* **Senzori și atribute compatibile cu Solcast** (`estimate`, `estimate10`,
  `estimate90`, `detailedForecast` la 30 de minute, `detailedHourly`), deci
  automatizările făcute pentru Solcast merg mai departe după ce schimbi
  entitățile.
* **Prognoza solară în panoul Energie** (Energy dashboard).
* **Model fizic**: poziția soarelui, transpunerea Hay-Davies pe fiecare plan,
  pierderile la unghi (Martin & Ruiz), temperatura celulei (Faiman) cu
  coeficientul panourilor tale, pierderile sistemului și tăierea (clipping) la
  limita invertorului / AC.
* **Calibrare automată** opțională după senzorul tău de producție reală.
* **Actualizare sigură**. Totul se ține pe disc, iar când API-ul cade se
  folosesc ultimele date bune, până la 36 de ore. Reîncercările se fac la
  intervale tot mai mari. `429 / Retry-After` e respectat, iar apelurile rămân
  mult sub limitele Open-Meteo.
* Până la **8 planuri** (orientare, înclinare, kWp), adăugate și modificate din
  interfață.

> [!IMPORTANT]
> **API-ul gratuit Open-Meteo e doar pentru uz necomercial**: sub 10.000 de
> apeluri pe zi, 5.000 pe oră și 600 pe minut, iar datele sunt sub licența
> CC BY 4.0. Folosirea acasă e în regulă. Pentru uz comercial (de exemplu, un
> instalator care o folosește pentru clienții lui) e nevoie de un
> [abonament Open-Meteo](https://open-meteo.com/en/pricing). Vezi
> [termenii](https://open-meteo.com/en/terms). Proiectul nu are legătură cu
> Open-Meteo.

## Instalare (HACS)

1. În HACS: **⋮ → Custom repositories**. Adaugă
   `https://github.com/DinamicBattery/ha-solar-forecast-free`, alege tipul
   **Integration**, apoi apasă **Download**.
2. Repornește Home Assistant.
3. Mergi la **Setări → Dispozitive și servicii → Adaugă integrare → Solar Forecast Free**.

Instalare manuală: copiază `custom_components/solar_forecast_free` în
`config/custom_components/` și repornește.

E nevoie de Home Assistant 2025.9 sau mai nou. Testat cu 2026.10.

## Configurare

**Pasul de instalare**

| Câmp | Ce înseamnă |
|---|---|
| Locație | Implicit locația din Home Assistant. Mută acul pe hartă sau scrie coordonatele. |
| Limita AC a invertorului | Puterea AC nominală. Prognoza e tăiată la această valoare. |
| Putere AC maximă | O limită în plus, opțională (de ex. o limită fixă de rețea). Las-o goală dacă surplusul merge în baterie sau în casă, ca prognoza să arate producția reală. |
| Pierderi în sistem | Cabluri, invertor, murdărie, nepotriviri. Pierderile la temperatură și la unghi se calculează separat. De obicei 8–14 %. |
| Primul plan | Nume, azimut (0 = N, 90 = E, 180 = S, 270 = V), înclinare (0 = orizontal), kWp. |

**Alte planuri**: în pagina integrării, apasă **Adaugă un plan de panouri**.
Fiecare plan are meniul **⋮ → Reconfigurează**.

**Opțiuni** (rotița / **Configurează**): locația, limitele, pierderile,
coeficientul de temperatură, albedo-ul, senzorul de calibrare, modelele
ensemble, intervalul de actualizare (≥ 15 min) și numărul de zile (2–14).

## Senzori

Energia e în kWh (Wh la senzorii pe oră), iar puterea în W, ca la Solcast.

| Senzor | Stare | Atribute |
|---|---|---|
| Prognoză azi / mâine / ziua 3…7 | kWh pe zi | `estimate`, `estimate10`, `estimate90`, `dayname`, `detailedForecast` (30 min), `detailedHourly` |
| Prognoză rămasă azi | kWh de acum până la miezul nopții | `estimate`, `estimate10`, `estimate90` |
| Prognoză ora asta / ora următoare | Wh | `estimate`, `estimate10`, `estimate90` |
| Putere acum / peste 30 de minute / peste o oră | W | `estimate`, `estimate10`, `estimate90` |
| Vârf de putere azi / mâine | W | |
| Ora vârfului azi / mâine | marcaj de timp | |
| Ultima descărcare API (diagnostic) | marcaj de timp | `last_error`, `ensemble_hours`, `ensemble_models`, `limit_kw`, `total_kwp` |
| Factor de calibrare (diagnostic) | factor | `sensor`, `daily_ratios` |

Zilele 3–7 sunt create dezactivate. Le pornești din setările entității, dacă
ai nevoie de ele.

Acțiunea `solar_forecast_free.update_forecast` descarcă imediat o prognoză
nouă. Nici ea nu rulează mai des de o dată la 10 minute.

### Trecerea de la Solcast

Se schimbă doar entitățile. De exemplu:

```yaml
# înainte
{{ states('sensor.solcast_pv_forecast_forecast_today') }}
{{ state_attr('sensor.solcast_pv_forecast_forecast_remaining_today', 'estimate10') }}
# după (numele implicit al dispozitivului: „Solar Forecast Free”)
{{ states('sensor.solar_forecast_free_forecast_today') }}
{{ state_attr('sensor.solar_forecast_free_forecast_remaining_today', 'estimate10') }}
```

Poți ține ambele integrări pornite o vreme, ca să le compari înainte să treci
pe cea nouă.

## Calibrare (opțional)

În opțiuni alege senzorul cu **producția reală**. Poate fi un senzor de energie
(kWh/Wh, `total_increasing`) sau unul de putere, dacă are statistici pe termen
lung. O dată pe zi, prognoza orară de ieri (ultima făcută înainte de fiecare
oră) se compară cu statisticile din recorder:

* Se folosesc doar orele cu soare care nu au fost tăiate (sub 85 % din limită).
* Zilele cu raport în afara intervalului 0,2–3 se sar (zăpadă, pene).
* Factorul e **mediana ultimelor 14 rapoarte zilnice**, ținut între 0,5 și 1,5.
  Se aplică abia după 3 zile valide.

Factorul se aplică înainte de tăiere, deci corectează panourile și pierderile,
nu limita invertorului.

## Cum se face prognoza

1. O singură cerere de prognoză (date pe 15 minute: GHI, DHI, DNI, temperatură,
   vânt) pentru toate planurile. Open-Meteo pune ora la capătul fiecărui
   interval; integrarea o mută la începutul perioadei, ca la Solcast.
2. Pe fiecare perioadă și fiecare plan: poziția soarelui la mijlocul perioadei,
   iradierea pe plan (Hay-Davies) și pierderile la unghi, temperatura celulei
   (Faiman), coeficientul de temperatură și pierderile sistemului. Planurile se
   adună, apoi totalul se taie la limită.
3. La 2 ore, câte o cerere ensemble pentru fiecare model ales. Fiecare membru
   trece prin același model, iar P10 / P50 / P90 se calculează pe oră. P50-ul
   prognozei pe 15 minute se înmulțește apoi cu rapoartele P10/P50 și P90/P50
   din ensemble. După orizontul ensemble-ului (sau fără niciun model ales) se
   folosește o marjă fixă de 70 % / 115 %.

Cu setările implicite, o integrare face pe zi cam 48 de apeluri de prognoză și
24 de apeluri ensemble.

**Limite**: nu ține cont de profilul orizontului sau de umbre, zăpada de pe
panouri nu e modelată (calibrarea sare acele zile), iar precizia depinde de
modelele meteo din zona ta. În Europa, modelele DWD ICON și ECMWF sunt foarte
bune.

## Licență

MIT. Datele meteo sunt © Open-Meteo.com, sub licența [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
