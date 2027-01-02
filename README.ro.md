# Dynamic Battery

*Prognoză solară + încărcare dinamică a bateriei pentru Home Assistant (fostă Solar Forecast Free).*

[English](README.md)

[![Deschide în HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=winkliii&repository=DynamicBattery&category=integration)
[![Ultima versiune](https://img.shields.io/github/v/release/winkliii/DynamicBattery?label=ultima%20versiune)](https://github.com/winkliii/DynamicBattery/releases/latest)

**Linkuri care duc mereu la ultima versiune:** instalare / actualizare din HACS cu butonul de mai sus
(deschide integrarea în Home Assistant-ul tău), sau descărcare de la
<https://github.com/winkliii/DynamicBattery/releases/latest>.

Prognoză gratuită a producției fotovoltaice și optimizarea încărcării bateriei pentru Home Assistant, fără cont,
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
* **Limita de încărcare în W sau în A**: Huawei limitează încărcarea în W; Solis
  (solis_modbus), Deye / Sunsynk (solarman), GoodWe, SolaX și Victron în amperi —
  puterea se transformă în A cu senzorul de tensiune a bateriei (găsit automat).
  Growatt (limita în %) și SolisCloud (fără limită de încărcare) nu sunt încă suportate.
* **Producție solară**: un rând deasupra bateriei cu puterea tuturor invertoarelor adunată,
  producția de azi și prognoza de acum; cu mai multe invertoare, îl apeși și vezi fiecare
  invertor (putere, produs azi, cât din total). Invertoarele sunt găsite automat.
* **Consum casă** lângă Producția solară: puterea casei (fără mașină, când e măsurată separat)
  și cât din ea acoperă panourile acum.
* **Sursele de prognoză una sub alta**: valoarea de azi a fiecărei prognoze, cea folosită
  evidențiată. Pe lângă prognoza principală apare mereu un al doilea model meteo (Open-Meteo
  ECMWF), pentru comparație, plus Solcast / Forecast.Solar dacă le ai.
* **Orientarea din producție**: în fiecare seară, la 15 minute după apus (cu producția de azi),
  integrarea compară forma producției din zilele senine din ultimul an (vremea fiecărei ore din
  arhiva Open-Meteo; 92 de zile dacă arhiva nu răspunde) cu cea calculată pentru multe orientări. Când
  panourile par clar orientate altfel decât în prognoză, te anunță (notificare + o căsuță în
  pagină), iar „Aplică în prognoză” actualizează câmpurile. Și din ⚙ Setări → ☀ Prognoză →
  „Calculează acum”. Contează și zilele parțial înnorate, prin orele lor senine, iar orele mereu
  mai slabe în zilele senine (un copac, un horn) sunt recunoscute ca umbră și lăsate deoparte,
  ca o umbră de dimineață să nu tragă rezultatul spre vest.
* **Nu doar Huawei.** Entitățile se găsesc după numele lor în integrările Huawei, Solis, GoodWe,
  Deye / Sofar (Solarman), Sunsynk, Growatt, Sungrow, SolarEdge, Victron, FoxESS, Fronius și SMA:
  tensiunea rețelei, limita de injecție (în W sau în % din puterea invertorului), erorile
  invertorului, puterea nominală și stringurile PV (PV1 / MPPT1 / DC1 / Input 1 …, cu senzorul
  lor de putere când există). Date pe panou de la optimizatoare și microinvertoare de orice marcă
  (Huawei, Tigo, SolarEdge, Enphase, Hoymiles / OpenDTU, APsystems, Deye micro…; câte un panou pe
  fiecare canal la microinvertoarele cu mai multe panouri). Descărcarea de noapte pornește fără
  scripturi la Huawei, Victron (setpoint ESS negativ), Sungrow (forced mode), FoxESS (force
  discharge), SolarEdge (remote control), GoodWe (eco discharge) și Solis (RC force) și pune
  dimineața înapoi setările de dinainte.
* **Cu Huawei Solar Plus:** fețele acoperișului găsite de el (din istoricul optimizatoarelor și din
  fețele marcate pe harta din satelit) apar în ⚙ Setări → ☀ Prognoză cu **Folosește în prognoză**,
  în loc să fie calculate a doua oară; cardul lui **🏠 Casa 3D** (fețe, panouri, marcarea pe hartă)
  stă restrâns jos pe pagina bateriei.
* **Protecție la supratensiune AC** (oprită implicit, ⚙ Setări → 🔋 Baterie → ⚡): la capătul unei
  rețele slabe invertorul ridică tensiunea când injectează și se deconectează pe la 253 V.
  Protecția învață tensiunea la care iese invertorul tău (din starea / alarmele lui), cât ridică
  injecția tensiunea (V = V0 + k·P) și orele din zi cu tensiune mare; în acele ore scade din timp
  puterea maximă injectată, iar aproape de prag oricând, apoi o dă înapoi treptat. Ce nu mai intră
  în rețea intră în baterie: limita de încărcare urcă doar cât e nevoie, nu la maxim. Automat sau
  manual (doar arată ce ar face, cu „Aplică”); pagina arată tensiunea, pragul și orele învățate,
  creșterea pe kW și deconectările evitate.
  **Curba Q-U:** învață și cât mută tensiunea puterea reactivă a invertorului (V = V0 + kP·P +
  kQ·Q, din senzorul de putere reactivă) și reglează curba Q-U a invertorului (6 puncte, U/Un %
  și Q/S) ca să folosească cât mai puțină energie reactivă, dar tensiunea să rămână sub prag la
  injecție maximă; până învață arată o curbă care merge pe un Huawei SUN2000. Curba se pune în
  FusionSolar → Reactive power curve adjustment (invertorul o aplică singur, în timp real); cu
  **Huawei Solar Plus** v0.6.0 sau mai nou pagina citește și curba din invertor și modul puterii
  reactive și le arată lângă cea recomandată. Nu se scrie nimic în invertor. Curbele trebuie să
  respecte cerințele operatorului de distribuție.
* **Descărcare noaptea în rețea** (oprită implicit, ⚙ Setări → 🔋 Baterie): vara bateria are
  adesea încă jumătate la răsărit și se umple până la prânz, după care invertorul / limita de
  injecție taie din panouri. Doar înaintea acestor zile, bateria se descarcă noaptea în rețea
  (implicit de la 22:00) până la cât mai trebuie pentru consumul de noapte plus rezerva de
  dimineață, ca a doua zi panourile s-o umple în loc să fie tăiate. Încărcarea dinamică de zi
  rămâne. Huawei Solar e comandat direct (descărcare forțată până la un procent); alte invertoare
  prin două scripturi alese de tine (primesc `target_soc` și `power_w`). Pagina arată planul de
  la noapte, descărcarea în curs (cu „Oprește acum”) și rezultatul de azi-noapte.
* **Consumul casei învățat din istoric**: un model mic, local, învață consumul așteptat pe
  fiecare oră din zi (separat zile lucrătoare / weekend) din statisticile pe termen lung ale
  senzorului de consum din Home Assistant — fără mașină. Statisticile se păstrează luni de zile,
  deci merge imediat după o instalare nouă. E verificat pe ultimele 7 zile și folosit în locul
  valorii fixe „consum casă” doar când prezice mai bine; căsuța Consum casă arată următoarele
  24 de ore și cu cât e mai precis.
* **Puterea invertorului citită automat**: când „Puterea invertorului” e goală, o citește din
  invertoare (senzorii de putere nominală, adunați, altfel din model, de ex. SUN2000-10KTL →
  10 kW) și o folosește la tăierea prognozei și la optimizarea bateriei.
* **Panourile grupate după optimizatoare**: cu câte un optimizator pe panou (Huawei
  SUN2000-xxxW-P, MERC) integrarea grupează panourile care produc la fel pe parcursul zilei, le
  numără și află orientarea și înclinarea fiecărui grup — ex. „Grupul 1: 22 panouri × 450 W =
  9,9 kWp, 200° / 30°”. „Pune grupurile în câmpurile de panouri” completează câmpurile prognozei
  (verifici și Salvezi). Panourile care produc clar mai puțin decât restul grupului sunt listate
  (umbră, murdărie sau optimizator defect). În ⚙ Setări → ☀ Prognoză, lângă orientare.
* **Stringuri PV**: senzorii de tensiune / curent pe stringuri lăsați dezactivați de integrarea
  invertorului sunt activați (primești o notificare cu lista). Apeși Producție solară și vezi
  pentru fiecare string puterea, partea din total, estimarea de acum și orientarea ghicită.
* **Fiecare baterie în parte**: cu mai multe baterii, apeși cartela Baterie („3 baterii ›”)
  și vezi pentru fiecare baterie încărcarea, puterea de încărcare / descărcare și timpul
  rămas până la plin sau până la descărcare. Apar doar valorile pe care le dă sistemul tău.
* **Detectează din nou după ce adaugi dispozitive**: ⚙ Setări → 🔋 Baterie →
  „Detectează din nou (dispozitive noi)” (și în opțiunile integrării) completează doar
  ce e gol și adaugă bateriile invertoarelor noi; ce ai setat rămâne.
* **Mai multe invertoare, fiecare cu bateria lui**: de ex. trei invertoare cu trei
  baterii, două cu două sau două cu o singură baterie — găsite automat (după
  aparat). Optimizarea lucrează pe totaluri (capacitate, SOC cântărit cu
  capacitatea, puterea de încărcare) și împarte o putere de încărcare globală
  între baterii după cât mai are fiecare de umplut; bateria plină sau
  indisponibilă primește 0, iar celelalte îi preiau partea. Managerii de energie
  din fața invertoarelor (SmartGuard, EMMA, dongle) sunt lăsați deoparte.
* **Aprobare de pe telefon**: când pornirea optimizării e recomandată, telefoanele
  bifate (aplicația Home Assistant) primesc o notificare cu **Pornește** /
  **Doar azi** (se oprește la apus) / **Nu**. Pornește doar dacă aprobi.
* **Alegi prognoza folosită de baterie**: cea integrată (cu P10) sau altă prognoză
  solară deja instalată în Home Assistant — Solcast (cu P10-ul ei), Forecast.Solar
  sau Open-Meteo Solar Forecast. Se găsesc singure (⚙ Setări → ☀ Prognoză); mai
  multe intrări ale aceleiași integrări se adună.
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
   `https://github.com/winkliii/DynamicBattery`, alege tipul
   **Integration**, apoi apasă **Download**.
2. Repornește Home Assistant.
3. Mergi la **Setări → Dispozitive și servicii → Adaugă integrare → Dynamic Battery**.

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
# după (numele implicit al dispozitivului: „Dynamic Battery”)
{{ states('sensor.dynamic_battery_forecast_today') }}
{{ state_attr('sensor.dynamic_battery_forecast_remaining_today', 'estimate10') }}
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

## Optimizarea încărcării bateriei (opțional)

În zilele cu soare, o baterie lăsată singură se umple până la mijlocul
dimineții, iar la prânz invertorul sau limita de injecție taie producția.
Partea asta a integrării amână încărcarea: bateria se încarcă doar cu
surplusul de peste un prag de injecție și doar cât prognoza spune că mai e
destulă producție ca s-o umple până la apus. Merge cu orice invertor care are
în Home Assistant o **entitate `number` pentru puterea maximă de încărcare a
bateriei** (W sau kW; minimul și maximul se citesc din entitate).

### Configurare

**Setări → Dispozitive și servicii → Dynamic Battery → Configurează →
Optimizarea încărcării bateriei** (sau butonul **⚙ Setări** de pe pagină) și
alegi:

| Câmp | Ce alegi |
|---|---|
| Limita de încărcare | Entitatea `number` cu **puterea** maximă de încărcare a bateriei |
| Starea de încărcare | Senzorul în % al bateriei |
| Puterea bateriei | Puterea de încărcare / descărcare, pozitivă la încărcare (altfel bifezi *inversează*) |
| Puterea injectată în rețea | Pozitivă când trimiți în rețea (altfel bifezi *inversează*) |
| Stația de încărcare auto (opțional) | Puterea stației / a contorului ei; peste pragul mașinii intră la consum |
| Alți consumatori mari (opțional) | Pompa de căldură, piscina, boilerul…; puterea lor de acum intră la consum până la apus, ca mașina |
| Puterea PV, consumul casei, limita de injecție, prețul (opțional) | Doar pentru senzorii de câștig |

**Toate setările pe pagină.** ⚙ Setări are două file: **☀ Prognoză** (locația, orientările / înclinările / kWp — adaugi, modifici, ștergi —, invertorul și limita AC, pierderile, coeficientul de temperatură, albedo, senzorul de calibrare, modelele meteo, intervalul de actualizare, zilele) și **🔋 Baterie**. Aceleași setări sunt și în *Setări → Dispozitive și servicii → Dynamic Battery → Configurează*.

**Detectare automată.** La prima configurare și cu butonul **🔍 Detectează
automat** din ⚙ Setări, integrarea caută prin entitățile tale și completează
câmpurile: `number`-ul cu limita de încărcare, starea de încărcare, puterea
bateriei, injecția (senzorul de feed-in sau smart meter-ul), stația de
încărcare auto / contorul din garaj (cu ceilalți candidați arătați sub câmp)
și consumatorii mari (pompa de căldură, piscina, boilerul, aerul condiționat).
Semnele sunt cunoscute la Huawei, Solarman / Deye, Sunsynk, GoodWe, SolaX,
Solis și Victron; la alte integrări verifică-le. Nu se salvează nimic până nu
apeși Salvează.

Apoi pornești **comutatorul „Optimizare baterie”** (după instalare e oprit).

> [!WARNING]
> Nu o rula împreună cu altă automatizare care schimbă aceeași limită. La
> oprirea comutatorului, iar cât e pornit și la apus, noaptea și la oprirea
> integrării, limita revine la maxim. Cât e oprit, integrarea nu atinge
> invertorul.

### Verificarea sensurilor la instalare (o singură dată)

Senzorii de putere nu au toți același semn, iar un semn greșit strică
optimizarea. În ⚙ Setări → 🔋 Baterie → **🧪 Verificarea sensurilor** →
**Pornește verificarea (~2 min)**:

1. limitele de încărcare și descărcare a bateriei = 0, producția invertorului
   = 0 → casa ia tot din rețea: senzorul de rețea trebuie să arate **consum din
   rețea**;
2. descărcarea revine, producția și încărcarea tot 0 → bateria acoperă casa:
   senzorul bateriei trebuie să arate **descărcare**.

Valorile inițiale se pun mereu înapoi. Rezultatul bifează căsuțele
*inversează*; apoi apeși Salvează. Are nevoie de `number`-ele cu limita de
descărcare și limita de producție (Huawei: *Maximum discharging power*,
*Power derating*; detectate automat). Fără ele, faci același lucru de mână
(sau noaptea), cum scrie pe pagină.

În plus, integrarea verifică mereu: fără producție (sau cu soarele apus) și cu
bateria care nu se descarcă, injecția e imposibilă — dacă senzorul de rețea
arată injecție 3 minute, semnul lui se întoarce și primești o notificare.

### Încărcare mașină: ziua din surplus, noaptea din rețea (opțional)

Meniul **Încărcare mașină** pe pagină (sau în ⚙ Setări → 🔋 Baterie): *Bateria poate încărca mașina* (normal) sau
*Ziua din surplus solar, noaptea din rețea*. Cu a doua, cât se încarcă mașina (contorul
mașinii peste pragul mașinii), limita de descărcare a bateriei urmărește
consumul casei (+150 W, în pași de 100 W, la 30 s), deci bateria dă casei, iar
mașina se încarcă din rețea — de ex. noaptea, pe tarif ieftin. Când mașina se
oprește, limita de descărcare revine la cea dinainte (și la oprire, repornire
sau dezinstalare). Are nevoie de `number`-ul cu limita de descărcare și de
contorul mașinii; dacă ai în tablou contor separat pentru casă, bifezi *Am contor separat
pentru consumul casei în tablou* și îl alegi (⚙ Setări), altfel casa =
consum total − mașina.

### O pornesc? — recomandarea

Integrarea simulează ziua de azi (de acum încolo) și zilele următoare, cu
prognoza, orientările tale, limita invertorului, limita de injecție, consumul
casei și bateria: o dată **normal** (bateria se încarcă imediat ce e surplus) și
o dată **cu optimizarea**. Producția pe care invertorul / rețeaua n-o mai pot
prelua după ce bateria e plină se pierde; diferența dintre cele două este
câștigul.

* „Recomandare optimizare”: **recomandată** (o zi salvează cel puțin 0,5 kWh și
  bateria se umple tot până la apus), **nu e necesară**, **bateria nu s-ar
  umple**, necunoscut. Detaliile pe zile sunt în atribute.
* „Câștig estimat (următoarele zile)” în kWh.
* Cât comutatorul e oprit și pornirea e recomandată, apare o notificare o dată
  pe zi (se poate opri din setări), iar pe pagină o bandă verde cu butonul
  **Pornește**.

Doar recomandă; nu pornește singură optimizarea.

### Pragul zilnic: automat sau manual

Pe pagină, **Pragul zilnic → Automat / Manual** (comutatorul „Prag zilnic
calculat automat”). Automat: în fiecare zi pragul este producția prognozată de
la care încărcarea normală ar începe să piardă energie la limita invertorului
/ de injecție pe sistemul *tău* (forma prognozei zilei, mărită până când s-ar
tăia cel puțin 0,5 kWh, cu bateria pornind de la 20 %). Manual: valoarea pusă
de tine (când scrii o valoare, trece singur pe manual). Lângă el se vede mereu
valoarea recomandată, cu **Folosește recomandarea**.

### Puterea de încărcare și timpul până la plin

Limita de încărcare se recalculează la fiecare *interval de recalculare* (30 s
… 15 min, în ⚙ Setări). Cartonașul bateriei arată timpul până la 100 % la
puterea de încărcare de acum, actualizat în timp real, iar altfel ora la care
bateria va fi plină după prognoză. Senzori: „Timp până la baterie plină” (min)
și „Baterie plină la (prognoză)”.

### Setările bateriei din invertor

Rezerva pentru backup, descărcarea minimă și încărcarea maximă (în %) se iau din
setările invertorului (detectate automat, ex. Huawei *Backup power SOC*,
*End-of-discharge SOC*, *End-of-charge SOC*; Deye *shutdown SOC*…). Se văd pe
pagină și se pot schimba de acolo (− / +, scris direct în invertor). Bateria se
socotește plină la încărcarea maximă; peste noapte nu se socotește sub cea mai
mare dintre rezervă și descărcarea minimă.

### Regulile

La fiecare 2 minute (se poate schimba):

1. ținta = încărcarea de acum + injecția în rețea − pragul de injecție, între
   0 și maxim, rotunjită la 100 W;
2. ținta se aplică doar dacă toate datele sunt valide, **prognoza de azi ≥
   pragul zilnic**, **până la apus sunt mai mult decât orele de rezervă** și
   **prognoza P10 rămasă − consumul (casa + mașina) până la apus ≥ ce lipsește
   bateriei × factorul de siguranță**;
3. altfel limita e maximă;
4. limita se schimbă doar când diferența e de cel puțin pasul minim, sau când
   ținta e 0 ori maximul.

| Parametru | Implicit |
|---|---|
| Limita maximă de încărcare | maximul entității |
| Capacitatea bateriei | 20 kWh |
| Consumul mediu al casei | 0,8 kW |
| Factor de siguranță | 1,5 |
| Ore de rezervă până la apus | 2,5 h |
| Pasul minim | 300 W |
| Prag mașină | 300 W |
| Prag injecție (entitate number) | 5000 W |
| Prag prognoză zilnică (entitate number) | automat (manual: 40 kWh) |

### Entități și pagină

* comutatorul „Optimizare baterie”, numerele „Prag injecție” și „Prag
  prognoză zilnică”;
* „Stare optimizare baterie” (oprită / noapte / amână / încarcă la maxim), cu
  detaliile în atribute, „Motiv …”, „Limita țintă de încărcare”;
* câștigul: putere, energie (total, azi, luna) și bani (azi, luna, total).
  Câștig = min(puterea de încărcare, PV − min(limita invertorului, limita de
  injecție + consumul casei)), cât optimizarea e pornită: producția care
  altfel ar fi fost tăiată.

În bara laterală apare pagina **„Optimizare baterie”** (o poți ascunde din
setări). Același card îl poți pune pe orice dashboard: `type:
custom:solar-forecast-free-card`.

### Exemple

| Invertor (integrare) | Limita de încărcare | Puterea bateriei | Injecția în rețea |
|---|---|---|---|
| Huawei SUN2000 (huawei_solar) | `number.inverter_maximum_charging_power` (sau `number.batteries_maximum_charging_power`) | `sensor.batteries_charge_discharge_power` | `sensor.power_meter_active_power` (pozitiv = injecție) sau la EMMA `sensor.emma_feed_in_power` |
| Solis (solis_modbus / solax) | numărul cu puterea maximă de încărcare, dacă integrarea îl dă în W | senzorul puterii bateriei | puterea contorului; bifezi *inversează* dacă importul e pozitiv |
| Deye / Sunsynk (Solarman) | `number.*_battery_max_charging_power`, dacă există (unele dau doar curent în A — nu merge) | `sensor.*_battery_power` (des negativ la încărcare → bifezi inversarea) | `sensor.*_grid_power` (des negativ la injecție → bifezi inversarea) |
| GoodWe (goodwe) | numărul de limită de putere, dacă există | `sensor.battery_power` | `sensor.active_power` |
| Victron (Modbus / MQTT) | puterea maximă de încărcare ESS | puterea bateriei | suma L1–L3 / puterea rețelei |

Numele entităților diferă de la o integrare și versiune la alta: verifică
înainte de pornire că numărul e chiar o limită de **putere** și că semnele se
potrivesc.

## Licență

MIT. Datele meteo sunt © Open-Meteo.com, sub licența [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
