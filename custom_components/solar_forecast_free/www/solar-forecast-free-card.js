// Dynamic Battery: battery optimisation card + sidebar page.
// The entities come from the integration (websocket solar_forecast_free/info),
// so nothing is hard-coded; the ⚙ button changes them.
const SFF_VERSION = "0.2.0";
const C = { bat: "#1D9E75", pv: "#EF9F27", grid: "#378ADD", imp: "#E24B4A", car: "#7F77DD" };

const TXT = {
  ro: {
    title: "Optimizare încărcare baterie", opt: "Optimizare", settings: "Setări",
    on: "Pornită.", off: "Oprită.", offText: "Bateria se încarcă normal.",
    onText: (inj, fc) => `Bateria se încarcă din ce trece de ${inj} trimiși în rețea, cât prognoza zilei e de cel puțin ${fc} kWh și ajunge s-o umple până seara.`,
    state: { delaying: "Amână încărcarea", charging_max: "Încarcă la maxim", night: "Noapte: încărcare la maxim", off: "Oprită" },
    reason: {
      ok: "e destulă producție până la apus", forecast_below_threshold: "prognoza zilei e sub prag",
      sunset_soon: "e prea aproape de apus", forecast_insufficient: "producția rămasă nu ajunge să umple bateria",
      missing_data: "lipsesc date de la senzori sau prognoză", night: "soarele e sub orizont", switched_off: "optimizarea e oprită",
    },
    battery: "Baterie", bpower: "Putere baterie", grid: "Rețea", limit: "Limită încărcare", car: "Încărcare mașină", gainNow: "Câștig acum",
    idle: "în repaus", charging: "▲ se încarcă", discharging: "▼ se descarcă", exported: "trimisă în rețea", imported: "luată din rețea", noExchange: "fără schimb",
    noLimit: "fără limită", limited: "limitată", carOn: "se încarcă", carOff: "nu se încarcă", noCar: "fără stație",
    fcToday: "Prognoză azi", above: "peste pragul de ", below: "sub pragul de ", remaining: "Rămas azi", p10: "P10",
    gainTitle: "Câștig din optimizare", estimated: "estimat", today: "Azi", month: "Luna aceasta", total: "Total",
    chart: "câștig zilnic, kWh · ultimele 30 de zile", now: "azi",
    setTitle: "Setări optimizare", expThr: "Prag injecție (când optimizarea e pornită)", expThrD: "cât lași să plece în rețea; ce trece peste merge în baterie. Pune-l sub limita de injecție a invertorului (rezervă ~2 kW). Nu e încărcarea din rețea.",
    live: (e, b, p, tgt) => `<br><span class="m">Acum: trimiți în rețea ${e}, bateria ia ${b}. Ce trece de ${p} merge în baterie → limita de încărcare ${tgt}. Se recalculează mereu după producție și prognoză; dacă prognoza nu mai ajunge să umple bateria, trece pe încărcare la maxim.</span>`,
    fcThr: "Prag prognoză zilnică", fcThrD: "sub această prognoză nu intervine",
    pv: { title: "Producție solară", today: "azi", fcNow: "prognoză acum", more: (n) => `${n} invertoare ›`, page: (n) => `Invertoarele (${n})`, all: "Toate invertoarele", n: (i) => `Invertorul ${i}`, power: "Putere acum", yield: "Produs azi", share: "Din total", of: (k) => `din ${k} kW`, none: "nu produce acum", hint: "Arăt doar ce dă fiecare invertor; o valoare lipsă înseamnă că invertorul n-o trimite." },
    hs: { title: "Consum casă", total: (w) => `total cu mașina ${w}`, fromPv: (p) => `${p}% acoperit de panouri`, noCar: "fără mașină", model: (kw, d) => `prognoză acum ${kw} kW · învățat din ${d} zile`, better: (p) => `cu ${p}% mai precis decât valoarea fixă`, fixed: (kw) => `se folosește valoarea fixă ${kw} kW`, few: "prea puțin istoric pentru învățare", notBetter: "istoricul nu prezice mai bine decât valoarea fixă", next: "Consumul așteptat în următoarele 24 de ore" },
    vg: { title: "⚡ Tensiunea rețelei", now: (v, t) => `${v} V acum · prag ${t} V`, active: (v, kw) => `Tensiunea e aproape de prag: injecția e limitată la <b>${kw} kW</b>.`, would: (kw) => `Aș limita injecția la <b>${kw} kW</b>.`, apply: "Aplică", ok: "Tensiunea e departe de prag — injecția nu e limitată.", learned: (t, n) => `Prag învățat ${t} V (din ${n} deconectări)`, def: "Prag 253 V (implicit, încă n-a văzut o deconectare)", manualT: "Prag scris de mână", rise: (k, n) => `Injecția ridică tensiunea cu ${k} V la fiecare kW (din ${n} măsurători).`, riseNo: (n) => `Învăț cât ridică injecția tensiunea (${n} măsurători până acum).`, avoided: (n) => `Deconectări evitate: ${n}.`, modes: { off: "Oprit", auto: "Automat", manual: "Manual" }, feed: (kw) => `Limita de injecție acum: ${kw} kW`, setup: "Alege senzorul de tensiune și limita de injecție în ⚙ Setări → 🔋 Baterie.", risk: (h) => `Ore cu tensiune mare, învățate: ${h} — injecția scade din timp.`, charge: (kw) => `Bateria ia ${kw} kW din ce nu mai intră în rețea.`,
      curveT: "📈 Curba Q-U din invertor — recomandat",
      curveWhy: "Invertorul reacționează la tensiune în câteva milisecunde, mult mai repede decât integrarea: când tensiunea urcă, absoarbe energie reactivă (Q/S negativ) și o coboară puțin. Punctele de sus se mută după pragul de deconectare învățat.",
      curveSet: (n, m, pf) => `Reactive power curve adjustment: <b>Q-U characteristic curve</b> · Number of Q-U characteristic curve points: <b>${n}</b> · Q-U characteristic curve mode: <b>${m}</b> · Minimum PF: <b>${pf}</b>`, cPt: "Punct",
      curveHuawei: "Curba se pune în FusionSolar → <b>Reactive power curve adjustment</b> → Q-U characteristic curve, cu punctele de mai sus, apoi Save; invertorul o aplică singur. Cu integrarea <b>Huawei Solar Plus</b> (v0.6.0 sau mai nouă) văd aici și curba din invertor, ca s-o compar.",
      tunedT: (kq, v0, vf, q, dv, g) => `🧠 Reglată din datele tale: 1 kvar mută tensiunea cu ${kq} V; tensiunea rețelei ajunge la ${v0} V în ora cea mai rea, iar la injecție maximă ar urca la ${vf} V. Curba absoarbe cel mult ${q} kvar (coboară tensiunea cu ~${dv} V)${g ? ` — cam ${g} kW de injecție în plus fără deconectare` : ""}.`,
      notTuned: (n, has) => has ? `Curba implicită (cea care merge la tine). O reglez singur după ce văd cum se schimbă puterea reactivă (${n} măsurători până acum).` : "Curba implicită (cea care merge la tine). Ca s-o reglez singur am nevoie de senzorul de putere reactivă al invertorului (⚙ Setări → 🔋 Baterie → ⚡).",
      notNeeded: "La injecție maximă tensiunea rămâne sub prag: e nevoie de foarte puțină energie reactivă.",
      autoCurve: "Actualizează singur curba din invertor când o reglez mai bine din date (pe Automat, cel mult o dată pe săptămână)", writeNow: "Scrie curba acum", sameC: "✓ Invertorul are deja această curbă — o aplică singur, în timp real.", invCol: "În invertor", diffC: "Curba din invertor diferă de cea recomandată: dacă vrei s-o schimbi, pune valorile în FusionSolar → Reactive power curve adjustment (invertorul o aplică singur).", modeOff: (m) => `⚠ Invertorul nu folosește acum curba Q-U (mod: ${m}); curba se alege în FusionSolar → Reactive power curve adjustment → Q-U characteristic curve.`, written: (t) => `✓ Curba scrisă în invertor la ${t}.`, writeErr: (e) => `Curba n-a putut fi scrisă: ${e}`,
      curveOther: "⚠ Aceste setări nu se pot scrie din Home Assistant: se pun din aplicația de punere în funcțiune a producătorului invertorului (meniul de putere reactivă Q(U)).",
      curveNote: "Valori de pornire: curbele trebuie să respecte cerințele operatorului de distribuție (avizul de racordare); verifică-le cu instalatorul." },
    ng: { running: (t, s0, u) => `🌙 Descarc bateria în rețea până la <b>${t}%</b> (pornit de la ${s0}%), se oprește cel târziu la ${u}.`, stop: "Oprește acum", plan: (h, t, e) => `🌙 La noapte, de la ${h}: descarc în rețea până la <b>${t}%</b> (~${e} kWh).`, why: (a, b) => `Mâine s-ar tăia ${a} kWh din panouri; așa doar ${b} kWh.`, suggest: (a) => `🌙 Mâine s-ar tăia ${a} kWh din panouri pentru că bateria e încă plină de azi. Descărcarea noaptea în rețea ar elibera locul.`, enable: "Activează descărcarea de noapte", saving: "Se salvează…", last: (e) => `Azi-noapte am dat în rețea ${e} kWh din baterie.`, noMethod: "Descărcarea de noapte e pornită, dar nu știu cum s-o comand: integrarea Huawei Solar nu e găsită pentru bateria asta și nu e ales un script de pornire.", err: "Descărcarea de noapte n-a pornit: " },
    hsp: { title: "🏠 Fețele acoperișului — din Huawei Solar Plus", help: "Orientările găsite de Huawei Solar Plus din istoricul optimizatoarelor și din fețele marcate pe hartă (Dynamic Battery nu le mai calculează a doua oară).", face: (n, az, t, kw, c) => `${n}: <b>${az}° / ${t}°</b> · ${kw} kWp${c ? ` · ${c} panouri` : ""}`, none: "Huawei Solar Plus n-a găsit încă fețele (are nevoie de câteva zile senine, sau marchează-le pe hartă în cardul casei).", use: "Folosește în prognoză", used: "✓ Fețele au trecut în tabelul de mai sus — apasă Salvează.", err: "Nu pot citi Huawei Solar Plus: ", card: "🏠 Casa 3D", cardSub: "Huawei Solar Plus · fețele acoperișului, panourile și marcarea pe hartă" },
    op: { title: (n) => `🔲 Panourile după optimizatoare (${n} optimizatoare)`, group: (i, n, wp, kwp) => `Grupul ${i}: ${n} panouri × ${wp} W = ${kwp} kWp`, weak: "De verificat (produc mai puțin decât restul grupului — umbră, murdărie sau optimizator):", use: "Pune grupurile în câmpurile de panouri", used: "Grupurile sunt puse în câmpurile de mai jos — verifică-le și apasă Salvează.", few: "Încă prea puține ore cu soare în ultimele 2 săptămâni.", nodata: "Optimizatoarele n-au încă istoric în Home Assistant.", err: "Gruparea n-a mers: ", plane: (i, n) => `Grupul ${i} (${n} panouri)`, shade: "umbră" },
    or: { title: "🧭 Orientarea din producție", skipped: (n) => `${n} zile lăsate deoparte: ora producției era decalată (ceasul sau fusul orar al Home Assistant era greșit atunci).`, found: (n) => `Din producția a ${n} zile cu soare, panourile par orientate altfel decât în prognoză:`, apply: "Aplică în prognoză", dismiss: "Ignoră", run: "Calculează acum", running: "Calculez (câteva secunde)…", applied: "Aplicat — prognoza se reface.", none: "Încă nu am calculat. Am nevoie de cel puțin 3 zile senine din ultimele 2 săptămâni (o fac singur în fiecare seară).", few: (n) => `Doar ${n} zile senine din ultimele 2 săptămâni; am nevoie de cel puțin 3.`, good: (n) => `Orientarea din prognoză se potrivește cu producția (${n} zile senine).`, small: (n) => `Diferență mică față de prognoză (${n} zile senine) — nu merită schimbat.`, help: "Compar forma producției din zilele senine cu cea calculată pentru multe orientări; sar orele în care invertorul e la limită.", better: (p) => `potrivire cu ${p}% mai bună`, days: (a, b) => `${a} zile senine${b ? ` + ${b} parțial senine (doar orele senine)` : ""}`, shade: (h) => `Ore cu umbră recunoscute și lăsate deoparte: ${h}.`, err: "Nu am putut calcula: ", noSensor: "Lipsește senzorul de producție (puterea PV sau senzorul de calibrare)." },
    st: { title: "Stringuri", power: "Putere", share: "Parte", est: "Estimat acum", orient: "Orientare", none: "Senzorii de tensiune / curent pe stringuri nu sunt activi.", hint: "Puterea = tensiune × curent. Estimarea împarte prognoza de acum după cât a produs fiecare string în zilele senine." },
    invAuto: (kw, src) => `Gol = citită automat: ${kw} kW (${src}).`, invModel: "din modelul invertorului", invSensor: "din senzorul invertorului",
    srcActive: "folosită", srcTitle: "Surse de prognoză",
    bl: { title: (n) => `Bateriile (${n})`, n: (i) => `Baterie ${i}`, soc: "Încărcare", power: "Putere", left: "Timp rămas", toFull: (d, h) => `${d} până la plin (~${h})`, toEmpty: (d, h) => `${d} până la descărcare (~${h})`, idle: "în repaus — nu se schimbă", full: "plină", empty: "descărcată", reserve: (p) => `la rezervă (${p}%) — nu se mai descarcă`, cap: "Capacitate", limit: "Limită încărcare", total: "Toate bateriile", more: (n) => `${n} baterii ›`, close: "Închide", hint: "Arăt doar ce dă sistemul tău: o valoare lipsă înseamnă că invertorul n-o trimite.", noCap: "fără capacitate setată — nu pot socoti timpul", noPow: "fără senzor de putere" },
    full: "plină", fullIn: (d, h) => `plină în ${d} (~${h})`, fullFc: (h) => `plină ~${h} (prognoză)`,
    socBackup: "Rezervă pentru backup", socBackupD: "nu se descarcă sub ea cât e rețea (invertor)",
    socMin: "Descărcare minimă", socMinD: "pragul de jos al bateriei (invertor)",
    socMax: "Încărcare maximă", socMaxD: "până unde se încarcă (invertor)",
    hso: "Încărcare mașină", on1: "Da", off1: "Nu",
    carHelp: "Se aplică imediat. „Ziua din surplus, noaptea din rețea”: când se încarcă mașina, bateria dă doar cât consumă casa — ziua mașina ia surplusul solar, noaptea din rețea. Are nevoie de limita de descărcare și de contorul mașinii (mai jos).",
    carBat: "Bateria poate încărca mașina", carSur: "Ziua din surplus solar, noaptea din rețea",
    hsoOff: "bateria se descarcă și pentru mașină",
    hsoWait: "bateria nu dă mașinii: ziua mașina ia surplusul solar, noaptea curentul din rețea; bateria dă doar casei",
    hsoDay: "acum (zi): mașina ia surplusul solar · bateria dă doar casei ({h})",
    hsoNight: "acum (fără producție): mașina se încarcă din rețea · bateria dă doar casei ({h})",
    hsoNeed: "trebuie alese în ⚙ Setări limita de descărcare și contorul mașinii",
    thrMode: "Pragul zilnic", thrAuto: "Automat", thrManual: "Manual",
    thrRec: (v) => `recomandat azi: <b>${v} kWh</b> (de aici încărcarea normală ar începe să piardă producție)`,
    thrRecNone: "recomandarea apare când e prognoza pe toată ziua",
    thrUse: "Folosește recomandarea",
    thrIsAuto: "calculat automat din prognoză și sistemul tău", price: "Preț energie", priceD: "tarif injecție",
    lastSet: "Ultima schimbare a limitei", never: "niciodată", notConfigured: "Optimizarea bateriei nu e configurată încă. Apasă ⚙ Setări și alege entitățile invertorului și ale bateriei.",
    save: "Salvează", cancel: "Renunță", saving: "Se salvează…", saved: "Salvat. Integrarea se reîncarcă.", adminOnly: "Doar un administrator poate schimba setările.",
    noForecast: "Nu găsesc integrarea Dynamic Battery.",
    rec: {
      recommended: (g, m, d) => `<b>Recomandat: pornește optimizarea.</b> În următoarele zile s-ar pierde producție la limita invertorului / de injecție; amânând încărcarea salvezi aproximativ <b>${g} kWh</b>${m} în ${d} zile, iar bateria se umple tot până la apus.`,
      not_needed: "Optimizarea nu e necesară în următoarele zile: prognoza nu arată producție care s-ar pierde.",
      battery_not_full: (g) => `S-ar salva ${g} kWh, dar bateria n-ar mai apuca să se umple până la apus. Mai bine lași încărcarea normală.`,
      on: (g) => `Câștig estimat în următoarele zile: <b>${g} kWh</b>.`,
      start: "Pornește",
      days: "Pe zile",
    },
    detect: "🔍 Detectează automat",
    detecting: "Caut entitățile…",
    detected: (n) => `Am găsit ${n} entități. Verifică-le (mai ales semnele) și apasă Salvează.`,
    detectedNone: "N-am găsit entitățile. Alege-le de mână.",
    signsUnknown: "Integrare necunoscută: verifică semnele (încărcare pozitivă, injecție pozitivă).",
    redetect: "🔍 Detectează din nou (dispozitive noi)",
    newFound: (list) => `Am găsit ce e nou: ${list}. Ce aveai setat a rămas. Verifică și apasă Salvează.`,
    newNone: "N-am găsit nimic nou. Ce aveai setat a rămas.",
    replaceAll: "Înlocuiește tot cu ce am găsit",
    batteryOf: "bateria de pe",
    other: "Altele găsite:",
    detail: (n, a, h) => ` · bateriei îi lipsesc ${n} kWh, disponibil ${a} kWh, apus în ${h} h`,
    sections: { ent: "Entități", par: "Parametri", night: "🌙 Descărcare noaptea în rețea", volt: "⚡ Protecție la supratensiune (AC)", gain: "Câștig (opțional)" },
    tabF: "☀ Prognoză", tabB: "🔋 Baterie",
    chk: {
      title: "🧪 Verificarea sensurilor (la instalare)",
      text: "Senzorii de putere nu au toți același semn. Ca optimizarea să funcționeze corect, verifică o dată în ce sens citesc. Procedura durează cam 2 minute: <b>1.</b> încărcarea și descărcarea bateriei = 0, producția invertorului = 0 → casa ia tot din rețea, deci senzorul de rețea trebuie să arate <b>consum din rețea</b>; <b>2.</b> descărcarea revine, producția și încărcarea tot 0 → bateria trebuie să arate <b>descărcare</b>. La final se pun înapoi valorile inițiale. Rezultatul completează bifele de semn de mai jos; apoi apeși Salvează. Ziua, cât durează, nu se produce.",
      manual: "Lipsesc limita de descărcare sau limita de producție a invertorului, așa că verificarea nu se poate face automat. De mână: pune din aplicația invertorului încărcarea și descărcarea bateriei pe 0 și oprește producția (sau fă verificarea noaptea). Senzorul de rețea trebuie să arate consum din rețea; dacă arată injecție, bifează „Inversează semnul” la rețea. Apoi lasă bateria să se descarce: senzorul bateriei trebuie să fie negativ; dacă e pozitiv, bifează inversarea la baterie.",
      run: "Pornește verificarea (~2 min)", running: "Verificare în curs… nu închide fereastra.",
      confirm: "Pentru ~2 minute bateria nu se încarcă și nu se descarcă, iar invertorul nu produce. Apoi totul revine. Pornesc?",
      grid: "Rețea", bat: "Baterie", pv: "Producție",
      ok: "corect", inverted: "invers → am bifat inversarea", unclear: "neclar (putere prea mică), verifică de mână",
      done: "Gata. Valorile inițiale au fost puse înapoi. Verifică bifele și apasă Salvează.",
    },
    fc: {
      useHome: "Folosește locația casei din Home Assistant", isHome: "✓ e locația casei din Home Assistant", notHome: "altă locație decât casa din Home Assistant",
      location: "Locația panourilor", inverter_kw: ["Puterea invertorului (kW)", "Limita de ieșire a invertorului; producția peste ea se taie."],
      max_ac_kw: ["Putere maximă AC (kW, opțional)", "Dacă e mai mică decât a invertorului (limitare)."],
      losses: ["Pierderi sistem (%)", "Cabluri, murdărie, umbre, invertor: de obicei 10–14 %."],
      temp_coeff: ["Coeficient temperatură (%/°C)", "Din fișa panoului, ex. −0,35."],
      albedo: ["Albedo (0–1)", "Reflexia solului: 0,2 normal, 0,6–0,8 zăpadă."],
      calibration_sensor: ["Senzor producție reală (calibrare)", "Producția zilnică (kWh) sau puterea (W) a invertorului; corectează prognoza după 3 zile."],
      ensemble_models: ["Modele meteo pentru P10 / P90", "P10 = producția atinsă sigur în 9 zile din 10 (pesimistă, folosită pentru baterie), P90 = cea optimistă. Mai multe modele = marjă mai realistă. Pentru România: ICON + ECMWF."],
      update_minutes: ["Actualizare prognoză (minute)", "Minimum 15."],
      forecast_days: ["Zile de prognoză", "2–14."],
      count: "Câte orientări ai:",
      srcTitle: "Prognoza folosită de optimizarea bateriei", srcToday: "azi", srcNoP10: "fără P10 (se folosește P50)",
      srcHelp: "Pe lângă prognoza integrării (Open-Meteo, cu P10), poți alege o altă prognoză solară instalată în Home Assistant. Optimizarea ia de acolo producția de azi și cea rămasă. Se aplică după Salvează.",
      srcNone: "N-am găsit alte prognoze solare în Home Assistant (Solcast, Forecast.Solar, Open-Meteo Solar Forecast). Se folosește prognoza integrării.",
      mdl: { icon_seamless: "DWD ICON, Germania · 40 de variante, 7 zile · foarte bun în Europa", ecmwf_ifs025: "ECMWF, centrul european · 51 de variante, 15 zile · cel mai bun global", gfs_seamless: "NOAA GFS, SUA · 31 de variante, 16 zile", gem_global: "GEM, Canada · 21 de variante, 16 zile" },
      planes: "Orientări (câmpuri de panouri)", name: "Nume", azimuth: "Orientare °", tilt: "Înclinare °", kwp: "kWp",
      azHelp: "Orientare: 0° nord, 90° est, 180° sud, 270° vest.", add: "＋ Adaugă orientare", total: "Total",
    },
    f: {
      charge_limit_entity: ["Limita de încărcare (number)", "Entitatea number a invertorului cu puterea maximă de încărcare a bateriei."],
      battery_soc_entity: ["Starea de încărcare (SOC)", "Senzorul în % al bateriei."],
      battery_power_entity: ["Puterea bateriei", "Pozitivă la încărcare."],
      battery_power_invert: ["Inversează semnul puterii bateriei", "Bifează dacă senzorul e negativ la încărcare."],
      battery_voltage_entity: ["Tensiunea bateriei (pentru limita în A)", "Doar dacă limita de încărcare e în amperi (Solis, Deye, Sunsynk, GoodWe, SolaX, Victron): puterea = curentul × tensiunea bateriei."],
      extra_batteries: ["🔋 Alte invertoare cu baterie", "Bateria 1 = câmpurile de mai sus. Cu mai multe invertoare, fiecare cu bateria lui, adaugă-le aici (butonul „Detectează automat” le găsește). Optimizarea socotește pe totaluri și împarte puterea de încărcare după cât mai are fiecare baterie de umplut."],
      xb: { n: "Bateria {n}", limit: "Limita de încărcare", soc: "Starea de încărcare (SOC)", power: "Puterea bateriei", invert: "Inversează semnul", cap: "Capacitate (kWh, gol = ca bateria 1)", discharge: "Limita de descărcare (opțional)", voltage: "Tensiunea bateriei (dacă limita e în A)", del: "✕ Scoate", add: "＋ Adaugă un invertor cu baterie", total: "Împreună: {n} baterii" },
      grid_export_entity: ["Puterea injectată în rețea", "Pozitivă când trimiți în rețea."],
      grid_export_invert: ["Inversează semnul rețelei", "Bifează dacă senzorul e negativ la injecție (ex. contor cu import pozitiv)."],
      car_meter_separate: ["Am smartmeter separat la stația de încărcare", "Bifează dacă puterea mașinii o măsoară un smartmeter pus separat pe stație. Nebifat: se folosește puterea dată de integrarea stației."],
      car_meter_entity: ["Smartmeter stație de încărcare", "Puterea măsurată de smartmeterul stației."],
      car_charger_entity: ["Stația de încărcare auto (opțional)", "Puterea dată de integrarea stației."],
      backup_soc_entity: ["Rezervă pentru backup (opțional)", "Setarea invertorului, în %: ex. Huawei Backup power SOC."],
      min_soc_entity: ["Descărcare minimă (opțional)", "Setarea invertorului, în %: ex. Huawei End-of-discharge SOC."],
      max_soc_entity: ["Încărcare maximă (opțional)", "Setarea invertorului, în %: ex. Huawei End-of-charge SOC. Bateria se socotește plină aici."],
      voltage_guard: ["Mod", "Oprit · Automat (scade singur limita de injecție când tensiunea se apropie de prag) · Manual (doar arată ce ar face)."],
      grid_voltage_entities: ["Tensiunea rețelei", "Senzorii de tensiune AC ai invertorului (la trifazat toate fazele; se ia cea mai mare)."],
      feed_limit_entity: ["Limita de injecție", "Number-ul cu puterea maximă injectată în rețea, ex. Huawei EMMA Maximum feed grid power."],
      inverter_status_entities: ["Starea / alarmele invertorului", "Din ele învăț tensiunea la care invertorul iese din rețea."],
      voltage_trip_v: ["Prag de deconectare (V)", "Gol = învățat singur (253 V până vede o deconectare)."],
      voltage_margin_v: ["Rezervă sub prag (V)", "Cât sub prag începe să scadă injecția."],
      reactive_power_entity: ["Putere reactivă a invertorului", "Senzorul de putere reactivă (var / kvar): din el se învață cât coboară tensiunea energia reactivă, ca să fie reglată curba Q-U."],
      voltage_curve_auto: ["Actualizează singur curba Q-U din invertor", "Pe modul Automat: când curba reglată din date diferă de cea din invertor, o scrie prin Huawei Solar Plus (cu scrierea puterii reactive permisă acolo), cel mult o dată pe săptămână."],
      night_discharge: ["Descarcă bateria în rețea noaptea, înaintea zilelor cu producție tăiată", "Seara calculează cât trebuie să-ți rămână până la răsărit (consumul de noapte + rezerva) și dă restul în rețea, doar dacă mâine bateria s-ar umple și invertorul / limita de injecție ar tăia din panouri. Încărcarea dinamică de zi rămâne."],
      night_discharge_reserve_soc: ["Rezervă minimă dimineața (%)", "Bateria nu coboară sub atât la răsărit (pentru pene de curent / dimineață noroasă)."],
      night_discharge_start_hour: ["Începe de la ora", "După vârful de consum de seară. Se oprește cu 30 min înainte de răsărit."],
      night_discharge_power_w: ["Putere de descărcare (W)", "Gol = limita de injecție (sau 3000 W). Peste maximul bateriei se folosește maximul."],
      night_discharge_method: ["Cum se pornește", "Automat: Huawei Solar (descărcare forțată până la %); Victron (ESS cu setpoint negativ), Sungrow, FoxESS, SolarEdge, GoodWe (eco discharge), Solis (RC force) prin entitățile lor — setările de dinainte se pun înapoi dimineața; altfel scripturile de mai jos."],
      night_discharge_script_start: ["Script pornire (alte invertoare)", "Primește variabilele target_soc (%) și power_w (W)."],
      night_discharge_script_stop: ["Script oprire", "Readuce invertorul la funcționarea normală."],
      discharge_limit_entity: ["Limita de descărcare (pentru verificare)", "Number-ul cu puterea maximă de descărcare, ex. Huawei Maximum discharging power."],
      house_meter_separate: ["Am contor separat pentru consumul casei în tablou", "Bifează dacă ai în tablou un contor doar pentru casă, separat de stația mașinii. Nebifat: consumul casei = consumul total minus mașina."],
      house_meter_entity: ["Contorul casei", "Puterea măsurată doar pe casă (fără mașină). Folosit de „Bateria acoperă doar consumul casei”."],
      pv_limit_entity: ["Limita de producție (pentru verificare)", "Number-ul cu limita de putere a invertorului, ex. Huawei Power derating."],
      extra_load_entities: ["Alți consumatori mari (opțional)", "Pompa de căldură, piscina, boilerul…: puterea lor de acum intră la consum până la apus, ca mașina."],
      pv_power_entity: ["Puterea PV (pentru câștig)", "Puterea panourilor (invertorul 1)."],
      pv_energy_entity: ["Producția de azi (invertorul 1)", "Energia produsă azi, kWh — pentru rubrica Producție solară (opțional)."],
      extra_inverters: ["☀ Alte invertoare", "Invertorul 1 = câmpurile de mai sus. Cu mai multe invertoare, adaugă aici puterea PV a fiecăruia („Detectează” le găsește); producția se adună, iar pe pagină apasă Producție solară ca să le vezi pe fiecare."],
      xi: { n: "Invertorul {n}", pv: "Puterea PV", energy: "Producția de azi (opțional)", name: "Nume (opțional)", del: "✕ Scoate", add: "＋ Adaugă un invertor" },
      house_load_entity: ["Consumul casei (pentru câștig)", "Puterea consumată de casă."],
      price_entity: ["Prețul energiei injectate (entitate)", "Opțional, ex. input_number cu lei/kWh."],
      price: ["Prețul energiei injectate", "Folosit dacă nu alegi o entitate."],
      export_limit_kw: ["Limita de injecție în rețea (kW)", "Pentru calculul câștigului."],
      max_charge_w: ["Limita maximă de încărcare (W)", "Gol = maximul entității."],
      capacity_kwh: ["Capacitatea bateriei (kWh)", ""], house_kw: ["Consumul mediu al casei (kW)", ""],
      safety_factor: ["Factor de siguranță", ""], reserve_hours: ["Ore de rezervă până la apus", ""],
      min_step_w: ["Pasul minim (W)", "Limita se schimbă doar cu cel puțin atât."], car_threshold_w: ["Prag mașină (W)", "Peste această putere se consideră că mașina se încarcă."],
      battery_interval_s: ["Interval de recalculare (secunde)", "Cât de des se recalculează limita de încărcare: 30 s … 900 s (15 min)."], show_panel: ["Arată pagina în bara laterală", ""], notify_recommendation: ["Notificare când e recomandată pornirea", "O dată pe zi, cât optimizarea e oprită."], approve_notify: ["📱 Cere aprobarea pe telefon", "Când pornirea e recomandată, telefoanele bifate primesc o notificare cu „Pornește” / „Doar azi” (se oprește la apus) / „Nu”. Optimizarea pornește doar dacă aprobi. Trebuie aplicația Home Assistant pe telefon."], apTest: "📱 Trimite o probă acum", apSent: "Trimisă la {n} telefon(oare). Dacă apeși „Pornește” sau „Doar azi”, optimizarea chiar pornește.", apNone: "Bifează întâi un telefon.", apNoPhones: "N-am găsit telefoane cu aplicația Home Assistant (notify.mobile_app_…).",
    },
  },
  en: {
    title: "Battery charge optimisation", opt: "Optimisation", settings: "Settings",
    on: "On.", off: "Off.", offText: "The battery charges normally.",
    onText: (inj, fc) => `The battery charges from whatever exceeds ${inj} sent to the grid, while the day's forecast is at least ${fc} kWh and is enough to fill it by evening.`,
    state: { delaying: "Delaying the charge", charging_max: "Charging at full power", night: "Night: full power", off: "Off" },
    reason: {
      ok: "enough production left until sunset", forecast_below_threshold: "the day's forecast is below the threshold",
      sunset_soon: "too close to sunset", forecast_insufficient: "remaining production would not fill the battery",
      missing_data: "sensor or forecast data missing", night: "the sun is below the horizon", switched_off: "optimisation is off",
    },
    battery: "Battery", bpower: "Battery power", grid: "Grid", limit: "Charge limit", car: "Car charging", gainNow: "Gain now",
    idle: "idle", charging: "▲ charging", discharging: "▼ discharging", exported: "to the grid", imported: "from the grid", noExchange: "no exchange",
    noLimit: "no limit", limited: "limited", carOn: "charging", carOff: "not charging", noCar: "no charger",
    fcToday: "Forecast today", above: "above the threshold of ", below: "below the threshold of ", remaining: "Remaining today", p10: "P10",
    gainTitle: "Gain from optimisation", estimated: "estimated", today: "Today", month: "This month", total: "Total",
    chart: "daily gain, kWh · last 30 days", now: "today",
    setTitle: "Optimisation settings", expThr: "Export threshold (when the optimisation is on)", expThrD: "how much you let go to the grid; anything above goes into the battery. Keep it below the inverter's export limit (~2 kW margin). Not grid charging.",
    live: (e, b, p, tgt) => `<br><span class="m">Now: exporting ${e}, the battery takes ${b}. Anything above ${p} goes into the battery → charge limit ${tgt}. Recalculated all the time from production and the forecast; if the forecast can no longer fill the battery, it charges at full power.</span>`,
    fcThr: "Daily forecast threshold", fcThrD: "does nothing below this forecast",
    pv: { title: "Solar production", today: "today", fcNow: "forecast now", more: (n) => `${n} inverters ›`, page: (n) => `Inverters (${n})`, all: "All inverters", n: (i) => `Inverter ${i}`, power: "Power now", yield: "Produced today", share: "Of the total", of: (k) => `of ${k} kW`, none: "not producing now", hint: "Only what each inverter reports is shown; a missing value means the inverter does not send it." },
    hs: { title: "House consumption", total: (w) => `total with the car ${w}`, fromPv: (p) => `${p}% covered by the panels`, noCar: "without the car", model: (kw, d) => `expected now ${kw} kW · learned from ${d} days`, better: (p) => `${p}% more accurate than the fixed value`, fixed: (kw) => `the fixed value ${kw} kW is used`, few: "too little history to learn from", notBetter: "the history does not predict better than the fixed value", next: "Expected consumption in the next 24 hours" },
    vg: { title: "⚡ Grid voltage", now: (v, t) => `${v} V now · trip ${t} V`, active: (v, kw) => `The voltage is near the trip: the feed-in is limited to <b>${kw} kW</b>.`, would: (kw) => `I would limit the feed-in to <b>${kw} kW</b>.`, apply: "Apply", ok: "The voltage is far from the trip — the feed-in is not limited.", learned: (t, n) => `Learned trip ${t} V (from ${n} trips)`, def: "Trip 253 V (default, no trip seen yet)", manualT: "Trip typed in", rise: (k, n) => `The feed-in raises the voltage by ${k} V per kW (from ${n} samples).`, riseNo: (n) => `Learning how much the feed-in raises the voltage (${n} samples so far).`, avoided: (n) => `Trips avoided: ${n}.`, modes: { off: "Off", auto: "Automatic", manual: "Manual" }, feed: (kw) => `Feed-in limit now: ${kw} kW`, setup: "Choose the voltage sensor and the feed-in limit in ⚙ Settings → 🔋 Battery.", risk: (h) => `High-voltage hours, learned: ${h} — the feed-in goes down in advance.`, charge: (kw) => `The battery takes ${kw} kW of what no longer goes into the grid.`,
      curveT: "📈 The inverter's Q-U curve — recommended",
      curveWhy: "The inverter reacts to the voltage within milliseconds, much faster than this integration: when the voltage rises it absorbs reactive power (negative Q/S) and lowers it a little. The upper points move with the learned trip voltage.",
      curveSet: (n, m, pf) => `Reactive power curve adjustment: <b>Q-U characteristic curve</b> · Number of Q-U characteristic curve points: <b>${n}</b> · Q-U characteristic curve mode: <b>${m}</b> · Minimum PF: <b>${pf}</b>`, cPt: "Point",
      curveHuawei: "The curve is set in FusionSolar → <b>Reactive power curve adjustment</b> → Q-U characteristic curve, with the points above, then Save; the inverter applies it by itself. With the <b>Huawei Solar Plus</b> integration (v0.6.0 or newer) I also show the inverter's curve here, to compare.",
      tunedT: (kq, v0, vf, q, dv, g) => `🧠 Tuned from your data: 1 kvar moves the voltage by ${kq} V; the grid reaches ${v0} V in its worst hour, and at full feed-in it would rise to ${vf} V. The curve absorbs at most ${q} kvar (lowers the voltage by ~${dv} V)${g ? ` — about ${g} kW more feed-in without a trip` : ""}.`,
      notTuned: (n, has) => has ? `The default curve (the one that works for you). I tune it once I see the reactive power change (${n} samples so far).` : "The default curve (the one that works for you). To tune it I need the inverter's reactive power sensor (⚙ Settings → 🔋 Battery → ⚡).",
      notNeeded: "At full feed-in the voltage stays under the trip: very little reactive power is needed.",
      autoCurve: "Update the inverter's curve by itself when the data tunes it better (Automatic, at most once a week)", writeNow: "Write the curve now", sameC: "✓ The inverter already has this curve — it applies it by itself, in real time.", invCol: "In the inverter", diffC: "The inverter's curve differs from the recommended one: to change it, put the values in FusionSolar → Reactive power curve adjustment (the inverter applies it by itself).", modeOff: (m) => `⚠ The inverter is not using the Q-U curve now (mode: ${m}); choose it in FusionSolar → Reactive power curve adjustment → Q-U characteristic curve.`, written: (t) => `✓ Curve written to the inverter at ${t}.`, writeErr: (e) => `The curve could not be written: ${e}`,
      curveOther: "⚠ These settings cannot be written from Home Assistant: they are set in the inverter maker's commissioning app (reactive power Q(U) menu).",
      curveNote: "Starting values: the curves must follow the grid operator's requirements (connection approval); check them with the installer." },
    ng: { running: (t, s0, u) => `🌙 Discharging the battery into the grid down to <b>${t}%</b> (started at ${s0}%), stops at the latest at ${u}.`, stop: "Stop now", plan: (h, t, e) => `🌙 Tonight, from ${h}: discharge into the grid down to <b>${t}%</b> (~${e} kWh).`, why: (a, b) => `Tomorrow ${a} kWh of the panels would be cut; this way only ${b} kWh.`, suggest: (a) => `🌙 Tomorrow ${a} kWh of the panels would be cut because the battery is still full from today. Discharging into the grid at night would free the room.`, enable: "Turn on the night discharge", saving: "Saving…", last: (e) => `Last night ${e} kWh went from the battery into the grid.`, noMethod: "The night discharge is on, but I don't know how to command it: the Huawei Solar integration is not found for this battery and no start script is chosen.", err: "The night discharge did not start: " },
    hsp: { title: "🏠 Roof faces — from Huawei Solar Plus", help: "The orientations Huawei Solar Plus found from the optimizers' history and from the faces marked on the map (Dynamic Battery does not compute them a second time).", face: (n, az, t, kw, c) => `${n}: <b>${az}° / ${t}°</b> · ${kw} kWp${c ? ` · ${c} panels` : ""}`, none: "Huawei Solar Plus has not found the faces yet (it needs a few clear days, or mark them on the map in the house card).", use: "Use in the forecast", used: "✓ The faces went into the table above — press Save.", err: "Cannot read Huawei Solar Plus: ", card: "🏠 House in 3D", cardSub: "Huawei Solar Plus · roof faces, panels and map marking" },
    op: { title: (n) => `🔲 Panels from the optimizers (${n} optimizers)`, group: (i, n, wp, kwp) => `Group ${i}: ${n} panels × ${wp} W = ${kwp} kWp`, weak: "To check (they produce less than the rest of their group — shade, dirt or the optimizer):", use: "Put the groups into the panel planes", used: "The groups are in the planes below — check them and press Save.", few: "Still too few sunny hours in the last 2 weeks.", nodata: "The optimizers have no history in Home Assistant yet.", err: "Grouping failed: ", plane: (i, n) => `Group ${i} (${n} panels)`, shade: "shade" },
    or: { title: "🧭 Orientation from production", skipped: (n) => `${n} days left out: the production hours were shifted (Home Assistant\'s clock or time zone was wrong then).`, found: (n) => `From the production of ${n} sunny days, the panels seem to face another way than in the forecast:`, apply: "Apply to the forecast", dismiss: "Dismiss", run: "Calculate now", running: "Calculating (a few seconds)…", applied: "Applied — the forecast is rebuilt.", none: "Not calculated yet. I need at least 3 clear days in the last 2 weeks (I do it on my own every evening).", few: (n) => `Only ${n} clear days in the last 2 weeks; I need at least 3.`, good: (n) => `The forecast's orientation matches the production (${n} clear days).`, small: (n) => `Small difference from the forecast (${n} clear days) — not worth changing.`, help: "The shape of the production on clear days is compared with the one calculated for many orientations; hours at the inverter limit are skipped.", better: (p) => `${p}% better fit`, days: (a, b) => `${a} clear days${b ? ` + ${b} partly clear (only their clear hours)` : ""}`, shade: (h) => `Shaded hours recognised and left out: ${h}.`, err: "Could not calculate: ", noSensor: "No production sensor (PV power or calibration sensor)." },
    st: { title: "Strings", power: "Power", share: "Share", est: "Expected now", orient: "Orientation", none: "The string voltage / current sensors are not enabled.", hint: "Power = voltage × current. The estimate splits the forecast of now by what each string produced on the clear days." },
    invAuto: (kw, src) => `Empty = read automatically: ${kw} kW (${src}).`, invModel: "from the inverter model", invSensor: "from the inverter sensor",
    srcActive: "in use", srcTitle: "Forecast sources",
    bl: { title: (n) => `Batteries (${n})`, n: (i) => `Battery ${i}`, soc: "Charge", power: "Power", left: "Time left", toFull: (d, h) => `${d} until full (~${h})`, toEmpty: (d, h) => `${d} until empty (~${h})`, idle: "idle — not changing", full: "full", empty: "empty", reserve: (p) => `at the reserve (${p}%) — no more discharging`, cap: "Capacity", limit: "Charge limit", total: "All batteries", more: (n) => `${n} batteries ›`, close: "Close", hint: "Only what your system provides is shown: a missing value means the inverter does not report it.", noCap: "no capacity set — cannot work out the time", noPow: "no power sensor" },
    full: "full", fullIn: (d, h) => `full in ${d} (~${h})`, fullFc: (h) => `full ~${h} (forecast)`,
    socBackup: "Backup reserve", socBackupD: "not discharged below this while the grid is up (inverter)",
    socMin: "Minimum discharge", socMinD: "lowest battery level (inverter)",
    socMax: "Maximum charge", socMaxD: "charged up to this (inverter)",
    hso: "Car charging", on1: "Yes", off1: "No",
    carHelp: "Applies at once. \"Solar surplus by day, grid at night\": while the car charges, the battery gives only what the house uses — by day the car takes the solar surplus, at night the grid. Needs the discharge limit and the car meter (below).",
    carBat: "The battery may charge the car", carSur: "Solar surplus by day, grid at night",
    hsoOff: "the battery also discharges into the car",
    hsoWait: "the battery never feeds the car: by day the car takes the solar surplus, at night the grid; the battery feeds only the house",
    hsoDay: "now (day): the car takes the solar surplus · the battery feeds only the house ({h})",
    hsoNight: "now (no production): the car charges from the grid · the battery feeds only the house ({h})",
    hsoNeed: "choose the discharge limit and the car meter in ⚙ Settings",
    thrMode: "Daily threshold", thrAuto: "Automatic", thrManual: "Manual",
    thrRec: (v) => `recommended today: <b>${v} kWh</b> (from here normal charging would start to lose production)`,
    thrRecNone: "the recommendation shows when the whole day is forecast",
    thrUse: "Use the recommendation",
    thrIsAuto: "calculated from the forecast and your system", price: "Energy price", priceD: "export tariff",
    lastSet: "Last limit change", never: "never", notConfigured: "Battery optimisation is not configured yet. Press ⚙ Settings and choose the inverter and battery entities.",
    save: "Save", cancel: "Cancel", saving: "Saving…", saved: "Saved. The integration reloads.", adminOnly: "Only an administrator can change the settings.",
    noForecast: "Dynamic Battery integration not found.",
    rec: {
      recommended: (g, m, d) => `<b>Recommended: turn the optimisation on.</b> In the next days production would be cut at the inverter / export limit; delaying the charge saves about <b>${g} kWh</b>${m} over ${d} days, and the battery still fills before sunset.`,
      not_needed: "The optimisation is not needed in the next days: the forecast shows no production that would be cut.",
      battery_not_full: (g) => `It would save ${g} kWh, but the battery would not fill before sunset. Better keep the normal charging.`,
      on: (g) => `Expected gain in the next days: <b>${g} kWh</b>.`,
      start: "Turn on",
      days: "Per day",
    },
    detect: "🔍 Detect automatically",
    detecting: "Looking for the entities…",
    detected: (n) => `Found ${n} entities. Check them (especially the signs) and press Save.`,
    detectedNone: "No entities found. Choose them by hand.",
    signsUnknown: "Unknown integration: check the signs (charging positive, export positive).",
    redetect: "🔍 Detect again (new devices)",
    newFound: (list) => `Found what is new: ${list}. What you had set stays. Check it and press Save.`,
    newNone: "Nothing new found. What you had set stays.",
    replaceAll: "Replace everything with what was found",
    batteryOf: "the battery on",
    other: "Also found:",
    detail: (n, a, h) => ` · battery missing ${n} kWh, available ${a} kWh, sunset in ${h} h`,
    sections: { ent: "Entities", par: "Parameters", night: "🌙 Night discharge into the grid", volt: "⚡ AC overvoltage guard", gain: "Gain (optional)" },
    tabF: "☀ Forecast", tabB: "🔋 Battery",
    chk: {
      title: "🧪 Sign check (at installation)",
      text: "Power sensors do not all use the same sign. For the optimisation to work, check once which way they read. It takes about 2 minutes: <b>1.</b> battery charge and discharge = 0, inverter production = 0 → the house takes everything from the grid, so the grid sensor must show <b>import</b>; <b>2.</b> discharge back on, production and charge still 0 → the battery must show <b>discharging</b>. The original values are put back at the end. The result fills the sign checkboxes below; then press Save. During the day nothing is produced while it runs.",
      manual: "The inverter's discharge limit or production limit is missing, so the check cannot run automatically. By hand: in the inverter app set battery charge and discharge to 0 and stop production (or check at night). The grid sensor must show import; if it shows export, tick \"Invert grid sign\". Then let the battery discharge: the battery sensor must be negative; if it is positive, tick the battery invert.",
      run: "Run the check (~2 min)", running: "Check running… do not close this window.",
      confirm: "For about 2 minutes the battery will not charge or discharge and the inverter will not produce. Then everything goes back. Start?",
      grid: "Grid", bat: "Battery", pv: "Production",
      ok: "correct", inverted: "inverted → invert ticked", unclear: "unclear (power too low), check by hand",
      done: "Done. The original values were put back. Check the boxes and press Save.",
    },
    fc: {
      useHome: "Use the home location from Home Assistant", isHome: "✓ this is the Home Assistant home location", notHome: "a different location than the Home Assistant home",
      location: "Location of the panels", inverter_kw: ["Inverter power (kW)", "Inverter output limit; production above it is cut."],
      max_ac_kw: ["Maximum AC power (kW, optional)", "If lower than the inverter's (limitation)."],
      losses: ["System losses (%)", "Cables, dirt, shading, inverter: usually 10–14 %."],
      temp_coeff: ["Temperature coefficient (%/°C)", "From the panel datasheet, e.g. −0.35."],
      albedo: ["Albedo (0–1)", "Ground reflection: 0.2 normal, 0.6–0.8 snow."],
      calibration_sensor: ["Real production sensor (calibration)", "Daily yield (kWh) or power (W) of the inverter; corrects the forecast after 3 days."],
      ensemble_models: ["Weather models for P10 / P90", "P10 = production reached in 9 days out of 10 (pessimistic, used for the battery), P90 = the optimistic one. More models = a more realistic spread. For Europe: ICON + ECMWF."],
      update_minutes: ["Forecast update (minutes)", "At least 15."],
      forecast_days: ["Forecast days", "2–14."],
      count: "How many orientations:",
      srcTitle: "Forecast used by the battery optimisation", srcToday: "today", srcNoP10: "no P10 (P50 is used)",
      srcHelp: "Besides this integration's forecast (Open-Meteo, with P10) you can pick another solar forecast installed in Home Assistant. The optimisation takes today's and the remaining production from it. Applies after Save.",
      srcNone: "No other solar forecast found in Home Assistant (Solcast, Forecast.Solar, Open-Meteo Solar Forecast). This integration's forecast is used.",
      mdl: { icon_seamless: "DWD ICON, Germany · 40 members, 7 days · very good in Europe", ecmwf_ifs025: "ECMWF, European centre · 51 members, 15 days · best global model", gfs_seamless: "NOAA GFS, USA · 31 members, 16 days", gem_global: "GEM, Canada · 21 members, 16 days" },
      planes: "Orientations (panel planes)", name: "Name", azimuth: "Azimuth °", tilt: "Tilt °", kwp: "kWp",
      azHelp: "Azimuth: 0° north, 90° east, 180° south, 270° west.", add: "＋ Add orientation", total: "Total",
    },
    f: {
      charge_limit_entity: ["Charge limit (number)", "The inverter's number entity with the maximum battery charging power."],
      battery_soc_entity: ["State of charge (SOC)", "Battery % sensor."],
      battery_power_entity: ["Battery power", "Positive while charging."],
      battery_power_invert: ["Invert battery power sign", "Tick if the sensor is negative while charging."],
      battery_voltage_entity: ["Battery voltage (for a limit in A)", "Only if the charge limit is in amperes (Solis, Deye, Sunsynk, GoodWe, SolaX, Victron): power = current × battery voltage."],
      extra_batteries: ["🔋 Other inverters with a battery", "Battery 1 = the fields above. With more inverters, each with its own battery, add them here (\"Detect automatically\" finds them). The optimisation works on the totals and shares the charging power by what each battery still needs to fill."],
      xb: { n: "Battery {n}", limit: "Charge limit", soc: "State of charge (SOC)", power: "Battery power", invert: "Invert the sign", cap: "Capacity (kWh, empty = as battery 1)", discharge: "Discharge limit (optional)", voltage: "Battery voltage (if the limit is in A)", del: "✕ Remove", add: "＋ Add an inverter with a battery", total: "Together: {n} batteries" },
      grid_export_entity: ["Grid export power", "Positive when sending to the grid."],
      grid_export_invert: ["Invert grid sign", "Tick if the sensor is negative while exporting."],
      car_meter_separate: ["I have a separate smart meter on the EV charger", "Tick if a smart meter installed on the charger measures the car's power. Unticked: the power from the charger's integration is used."],
      car_meter_entity: ["EV charger smart meter", "Power measured by the charger's smart meter."],
      car_charger_entity: ["EV charger (optional)", "Power reported by the charger's integration."],
      backup_soc_entity: ["Backup reserve (optional)", "Inverter setting in %: e.g. Huawei Backup power SOC."],
      min_soc_entity: ["Minimum discharge (optional)", "Inverter setting in %: e.g. Huawei End-of-discharge SOC."],
      max_soc_entity: ["Maximum charge (optional)", "Inverter setting in %: e.g. Huawei End-of-charge SOC. The battery counts as full here."],
      voltage_guard: ["Mode", "Off · Automatic (lowers the feed-in limit by itself when the voltage nears the trip) · Manual (only shows what it would do)."],
      grid_voltage_entities: ["Grid voltage", "The inverter's AC voltage sensors (all phases on three-phase; the highest is used)."],
      feed_limit_entity: ["Feed-in limit", "The number with the maximum power fed into the grid, e.g. Huawei EMMA Maximum feed grid power."],
      inverter_status_entities: ["Inverter state / alarms", "From them the voltage at which the inverter leaves the grid is learned."],
      voltage_trip_v: ["Trip voltage (V)", "Empty = learned (253 V until a trip is seen)."],
      voltage_margin_v: ["Margin below the trip (V)", "How far below the trip the feed-in starts going down."],
      reactive_power_entity: ["Inverter reactive power", "The reactive power sensor (var / kvar): from it the integration learns how much reactive power lowers the voltage, to tune the Q-U curve."],
      voltage_curve_auto: ["Update the inverter's Q-U curve by itself", "In Automatic mode: when the curve tuned from the data differs from the inverter's, writes it through Huawei Solar Plus (with reactive power writing allowed there), at most once a week."],
      night_discharge: ["Discharge the battery into the grid at night, before days whose production would be cut", "In the evening it works out how much must be left until sunrise (night consumption + reserve) and exports the rest, only if tomorrow the battery would fill and the inverter / export limit would cut the panels. The day's dynamic charging stays."],
      night_discharge_reserve_soc: ["Minimum reserve in the morning (%)", "The battery does not go below this at sunrise (for power cuts / a cloudy morning)."],
      night_discharge_start_hour: ["Start from", "After the evening consumption peak. Stops 30 min before sunrise."],
      night_discharge_power_w: ["Discharge power (W)", "Empty = the export limit (or 3000 W). Above the battery's maximum, the maximum is used."],
      night_discharge_method: ["How it is started", "Automatic: Huawei Solar (forcible discharge to %); Victron (ESS negative setpoint), Sungrow, FoxESS, SolarEdge, GoodWe (eco discharge), Solis (RC force) through their own entities — the previous settings are put back in the morning; else the scripts below."],
      night_discharge_script_start: ["Start script (other inverters)", "Gets the variables target_soc (%) and power_w (W)."],
      night_discharge_script_stop: ["Stop script", "Puts the inverter back to normal."],
      discharge_limit_entity: ["Discharge limit (for the check)", "The number with the maximum discharging power, e.g. Huawei Maximum discharging power."],
      house_meter_separate: ["I have a separate meter for the house in the panel", "Tick if a meter in the panel measures only the house, without the car charger. Unticked: house = total consumption minus the car."],
      house_meter_entity: ["House meter", "Power measured on the house alone (without the car). Used by \"Battery covers only the house\"."],
      pv_limit_entity: ["Production limit (for the check)", "The number with the inverter power limit, e.g. Huawei Power derating."],
      extra_load_entities: ["Other big loads (optional)", "Heat pump, pool, water heater…: their power now counts as consumption until sunset, like the car."],
      pv_power_entity: ["PV power (for the gain)", "Power of the panels (inverter 1)."],
      pv_energy_entity: ["Yield today (inverter 1)", "Energy produced today, kWh — for the Solar production row (optional)."],
      extra_inverters: ["☀ Other inverters", "Inverter 1 = the fields above. With more inverters, add each one's PV power here (\"Detect\" finds them); production is summed, and on the page tap Solar production to see each one."],
      xi: { n: "Inverter {n}", pv: "PV power", energy: "Yield today (optional)", name: "Name (optional)", del: "✕ Remove", add: "＋ Add an inverter" },
      house_load_entity: ["House consumption (for the gain)", "Power used by the house."],
      price_entity: ["Export price (entity)", "Optional, e.g. an input_number per kWh."],
      price: ["Export price", "Used when no entity is chosen."],
      export_limit_kw: ["Grid export limit (kW)", "For the gain calculation."],
      max_charge_w: ["Maximum charge limit (W)", "Empty = the entity's max."],
      capacity_kwh: ["Battery capacity (kWh)", ""], house_kw: ["Average house load (kW)", ""],
      safety_factor: ["Safety factor", ""], reserve_hours: ["Reserve hours before sunset", ""],
      min_step_w: ["Minimum step (W)", "The limit only changes by at least this."], car_threshold_w: ["Car threshold (W)", "Above this the car counts as charging."],
      battery_interval_s: ["Recalculation interval (seconds)", "How often the charge limit is recalculated: 30 s … 900 s (15 min)."], show_panel: ["Show the page in the sidebar", ""], notify_recommendation: ["Notify when turning it on is recommended", "Once a day, while the optimisation is off."], approve_notify: ["📱 Ask for approval on the phone", "When turning it on is recommended, the ticked phones get a notification with \"Turn on\" / \"Only today\" (off at sunset) / \"No\". The optimisation starts only if you approve. Needs the Home Assistant app on the phone."], apTest: "📱 Send a test now", apSent: "Sent to {n} phone(s). Pressing \"Turn on\" or \"Only today\" really turns the optimisation on.", apNone: "Tick a phone first.", apNoPhones: "No phone with the Home Assistant app found (notify.mobile_app_…).",
    },
  },
};

const FIELDS = [
  ["ent", "charge_limit_entity", { entity: { domain: "number" } }],
  ["ent", "battery_soc_entity", { entity: { domain: "sensor", device_class: "battery" } }],
  ["ent", "battery_power_entity", { entity: { domain: "sensor", device_class: "power" } }],
  ["ent", "battery_power_invert", { boolean: {} }],
  ["ent", "battery_voltage_entity", { entity: { domain: "sensor", device_class: "voltage" } }],
  ["ent", "extra_batteries", { custom: "batteries" }],
  ["ent", "grid_export_entity", { entity: { domain: "sensor", device_class: "power" } }],
  ["ent", "grid_export_invert", { boolean: {} }],
  ["ent", "car_meter_separate", { boolean: {} }],
  ["ent", "car_meter_entity", { entity: { domain: "sensor", device_class: "power" } }],
  ["ent", "car_charger_entity", { entity: { domain: "sensor", device_class: "power" } }],
  ["ent", "backup_soc_entity", { entity: { domain: ["number", "sensor", "input_number"] } }],
  ["ent", "min_soc_entity", { entity: { domain: ["number", "sensor", "input_number"] } }],
  ["ent", "max_soc_entity", { entity: { domain: ["number", "sensor", "input_number"] } }],
  ["ent", "discharge_limit_entity", { entity: { domain: "number" } }],
  ["ent", "pv_limit_entity", { entity: { domain: "number" } }],
  ["ent", "house_meter_separate", { boolean: {} }],
  ["ent", "house_meter_entity", { entity: { domain: "sensor", device_class: "power" } }],
  ["ent", "extra_load_entities", { entity: { domain: "sensor", device_class: "power", multiple: true } }],
  ["par", "max_charge_w", { number: { min: 0, max: 100000, step: 100, mode: "box", unit_of_measurement: "W" } }, ""],
  ["par", "capacity_kwh", { number: { min: 0.5, max: 2000, step: 0.1, mode: "box", unit_of_measurement: "kWh" } }, 20],
  ["par", "house_kw", { number: { min: 0, max: 100, step: 0.1, mode: "box", unit_of_measurement: "kW" } }, 0.8],
  ["par", "safety_factor", { number: { min: 1, max: 5, step: 0.1, mode: "box" } }, 1.5],
  ["par", "reserve_hours", { number: { min: 0, max: 12, step: 0.5, mode: "box", unit_of_measurement: "h" } }, 2.5],
  ["par", "min_step_w", { number: { min: 0, max: 5000, step: 50, mode: "box", unit_of_measurement: "W" } }, 300],
  ["par", "car_threshold_w", { number: { min: 0, max: 22000, step: 50, mode: "box", unit_of_measurement: "W" } }, 300],
  ["par", "battery_interval_s", { number: { min: 30, max: 900, step: 10, mode: "box", unit_of_measurement: "s" } }, 120],
  ["par", "show_panel", { boolean: {} }, true],
  ["par", "notify_recommendation", { boolean: {} }, true],
  ["par", "approve_notify", { select: { multiple: true, mode: "list", options: [] } }, []],
  ["night", "night_discharge", { boolean: {} }, false],
  ["night", "night_discharge_reserve_soc", { number: { min: 0, max: 90, step: 1, mode: "box", unit_of_measurement: "%" } }, 20],
  ["night", "night_discharge_start_hour", { number: { min: 0, max: 23, step: 1, mode: "box", unit_of_measurement: "h" } }, 22],
  ["night", "night_discharge_power_w", { number: { min: 100, max: 100000, step: 100, mode: "box", unit_of_measurement: "W" } }],
  ["night", "night_discharge_method", { select: { mode: "dropdown", options: ["auto", "huawei", "brand", "script"] } }, "auto"],
  ["night", "night_discharge_script_start", { entity: { domain: "script" } }],
  ["night", "night_discharge_script_stop", { entity: { domain: "script" } }],
  ["volt", "voltage_guard", { select: { mode: "dropdown", options: ["off", "auto", "manual"] } }, "off"],
  ["volt", "grid_voltage_entities", { entity: { domain: "sensor", device_class: "voltage", multiple: true } }],
  ["volt", "feed_limit_entity", { entity: { domain: "number" } }],
  ["volt", "inverter_status_entities", { entity: { domain: "sensor", multiple: true } }],
  ["volt", "voltage_trip_v", { number: { min: 230, max: 270, step: 0.1, mode: "box", unit_of_measurement: "V" } }],
  ["volt", "voltage_margin_v", { number: { min: 0.5, max: 15, step: 0.5, mode: "box", unit_of_measurement: "V" } }, 3],
  ["volt", "reactive_power_entity", { entity: { domain: "sensor" } }],
  ["volt", "voltage_curve_auto", { boolean: {} }],
  ["gain", "pv_power_entity", { entity: { domain: "sensor", device_class: "power" } }],
  ["gain", "pv_energy_entity", { entity: { domain: "sensor", device_class: "energy" } }],
  ["gain", "extra_inverters", { custom: "inverters" }],
  ["gain", "house_load_entity", { entity: { domain: "sensor", device_class: "power" } }],
  ["gain", "export_limit_kw", { number: { min: 0, max: 10000, step: 0.1, mode: "box", unit_of_measurement: "kW" } }],
  ["gain", "price_entity", { entity: { domain: ["input_number", "sensor", "number"] } }],
  ["gain", "price", { number: { min: 0, max: 100, step: 0.001, mode: "box" } }],
];

let LOC = "en";
const fmtN = (x, d = 1) => (x === null || x === undefined || isNaN(x) ? "–" : x.toLocaleString(LOC, { minimumFractionDigits: d, maximumFractionDigits: d }));
const fmtW = (w) => (w === null || isNaN(w) ? "–" : Math.abs(w) >= 1000 ? fmtN(Math.abs(w) / 1000, 2) + " kW" : Math.round(Math.abs(w)) + " W");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

async function sffLoadHaElements() {
  if (customElements.get("ha-selector")) return true;
  try {
    const helpers = await window.loadCardHelpers();
    const card = await helpers.createCardElement({ type: "entities", entities: [] });
    if (card?.constructor?.getConfigElement) await card.constructor.getConfigElement();
  } catch (e) { /* fallback below */ }
  await Promise.race([customElements.whenDefined("ha-selector"), new Promise((r) => setTimeout(r, 4000))]);
  return !!customElements.get("ha-selector");
}

const CSS = `.sel{padding:6px 10px;border-radius:8px;border:1px solid var(--divider-color);background:var(--secondary-background-color);color:var(--primary-text-color);font-size:14px}
.chkbox{border:1px solid var(--divider-color);border-radius:12px;padding:10px 12px;margin:10px 0;background:var(--secondary-background-color)}
.tabs{display:flex;gap:6px;margin:6px 0 8px;border-bottom:1px solid var(--divider-color)}.tab{border:0;background:none;color:var(--secondary-text-color);font:inherit;font-size:14px;padding:8px 12px;cursor:pointer;border-bottom:2px solid transparent}.tab.on{color:var(--primary-color);border-bottom-color:var(--primary-color);font-weight:500}
.pl{display:grid;grid-template-columns:2fr 1fr 1fr 1fr 34px;gap:6px;margin:4px 0;align-items:center}.pl.ph{font-size:12px;color:var(--secondary-text-color)}.pl input{width:100%;box-sizing:border-box;padding:8px;border-radius:8px;border:1px solid var(--divider-color);background:var(--secondary-background-color);color:var(--primary-text-color);font-size:14px}
.seg{display:inline-flex;border:1px solid var(--divider-color);border-radius:999px;overflow:hidden}.sg{border:0;background:none;color:var(--secondary-text-color);font:inherit;font-size:12.5px;padding:5px 11px;cursor:pointer}.sg.on{background:var(--primary-color);color:var(--text-primary-color,#fff)}
.rec{margin:10px 0 2px;padding:10px 12px;border-radius:10px;font-size:13.5px;line-height:1.45;cursor:pointer}.rec .btn{margin-left:6px;vertical-align:middle}.rec.go{background:rgba(52,168,83,.14);border:1px solid rgba(52,168,83,.45)}.rec.ok{background:rgba(52,168,83,.08)}.rec.wa{background:rgba(232,113,10,.12);border:1px solid rgba(232,113,10,.4)}.rec.no{background:var(--secondary-background-color,rgba(127,127,127,.1));color:var(--secondary-text-color)}
:host{display:block}.w{display:flex;flex-direction:column;gap:12px}ha-card{padding:18px}
.m{font-size:12px;color:var(--secondary-text-color)}.h{font-size:16px;font-weight:500;display:flex;align-items:center;gap:8px}
.hd{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:6px}
.btn{border:1px solid var(--divider-color);background:none;color:var(--primary-text-color);border-radius:18px;padding:6px 12px;font-size:14px;cursor:pointer;display:flex;align-items:center;gap:6px}
.btn.p{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color)}
.sw{width:48px;height:28px;border-radius:14px;background:var(--divider-color);position:relative;cursor:pointer;flex:none;transition:background .2s}
.sw::after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#fff;transition:left .2s;box-shadow:0 1px 2px rgba(0,0,0,.3)}
.sw.on{background:${C.bat}}.sw.on::after{left:23px}
.tg{display:flex;gap:10px;flex-wrap:wrap;margin:8px 0 12px}.tgi{display:flex;align-items:center;gap:10px;padding:8px 12px;border:1px solid var(--divider-color);border-radius:12px;font-size:14px;flex:1;min-width:170px;justify-content:space-between}
.st{font-size:14px;line-height:1.45;margin-bottom:14px}
.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
.t{border:1px solid var(--divider-color);border-radius:14px;padding:12px 14px;cursor:pointer;min-width:0;display:flex;flex-direction:column;gap:3px}
.t .top{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--secondary-text-color)}.t .top ha-icon{--mdc-icon-size:18px}
.t b{font-size:22px;font-weight:500;line-height:1.2;white-space:nowrap}.t .s{font-size:12px;color:var(--secondary-text-color);min-height:16px}
.bar{position:relative;height:6px;border-radius:3px;background:var(--divider-color);margin-top:5px}.bar span{display:block;height:100%;border-radius:3px;transition:width .6s}
.mk{position:absolute;top:-4px;width:2px;height:14px;background:var(--primary-text-color);opacity:.6}
.fc{margin-top:14px}.fc .r{display:flex;justify-content:space-between;align-items:baseline;gap:10px;font-size:14px}
.gain{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.gc{background:var(--secondary-background-color);border-radius:14px;padding:12px 14px;cursor:pointer;min-width:0}
.gc b{display:block;font-size:24px;font-weight:500;margin-top:2px;color:${C.bat};white-space:nowrap}.gc .k{font-size:13px;color:var(--secondary-text-color)}
.ch{display:grid;grid-template-columns:repeat(30,minmax(0,1fr));gap:3px;align-items:end;height:110px;margin-top:14px}
.ch div{border-radius:3px 3px 1px 1px;background:${C.bat};min-height:2px;transition:height .6s}.ch div.z{background:var(--divider-color)}
.ax{display:flex;justify-content:space-between;margin-top:4px}
.sr{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:10px 0;border-top:1px solid var(--divider-color)}.sr:first-child{border-top:none}
.sr .l{cursor:pointer;min-width:0}.sr .l div:first-child{font-size:14px}
.stp{display:flex;align-items:center;gap:8px;flex:none}.stp b{min-width:92px;text-align:center;font-size:16px;font-weight:500}
.rb{width:34px;height:34px;border-radius:50%;border:1px solid var(--divider-color);background:none;color:var(--primary-text-color);font-size:18px;cursor:pointer;display:flex;align-items:center;justify-content:center}.rb:active{transform:scale(.94)}
.warn{padding:12px;border-radius:12px;background:rgba(239,159,39,.15);font-size:14px}
.dlg{position:fixed;inset:0;background:rgba(0,0,0,.45);display:flex;align-items:flex-start;justify-content:center;z-index:10;overflow:auto;padding:24px 12px}
.dlg .in{background:var(--card-background-color,#fff);color:var(--primary-text-color);border-radius:16px;max-width:640px;width:100%;padding:20px;box-shadow:0 8px 30px rgba(0,0,0,.3)}
.bl{display:flex;flex-direction:column;gap:10px;margin-top:12px}.bc{border:1px solid var(--divider-color);border-radius:14px;padding:12px 14px}.bc.tot{background:var(--secondary-background-color)}
.bc .bh{display:flex;justify-content:space-between;align-items:baseline;gap:8px}.bc .bh b{font-size:15px;font-weight:500}.bc .bh .m{font-size:12px;color:var(--secondary-text-color);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bc .bv{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-top:8px}.bc .bv>div{cursor:pointer;min-width:0}.bc .bv .k{font-size:12px;color:var(--secondary-text-color)}.bc .bv .v{font-size:20px;font-weight:500;white-space:nowrap}
.bc .bar{margin-top:8px}.bc .tl{font-size:13px;margin-top:8px;color:var(--secondary-text-color)}.bhd{display:flex;justify-content:space-between;align-items:center}.bhd b{font-size:17px;font-weight:500}.nb{margin-left:auto;font-size:12px;color:var(--secondary-text-color);white-space:nowrap}
.hdc .hd{margin:0}.hsm{font-size:11px;color:var(--secondary-text-color);margin-top:6px}.hsm svg{display:block;width:100%;height:26px;margin-top:3px}.orb{border:1px solid ${C.pv};background:rgba(239,159,39,.10);border-radius:12px;padding:10px 12px;margin:8px 0;font-size:13px}.orb table{border-collapse:collapse;margin:6px 0;font-size:13px}.orb td{padding:2px 10px 2px 0}.ngt{border-color:#7b8cde;background:rgba(123,140,222,.10)}.vgt{border-color:var(--divider-color);background:transparent}.vgt.hot{border-color:#e24b4a;background:rgba(226,75,74,.10)}.vgt .vb{height:6px;border-radius:3px;background:var(--divider-color);margin:6px 0;position:relative;overflow:hidden}.vgt .vb span{position:absolute;left:0;top:0;bottom:0;border-radius:3px}.vgt{margin-top:12px}#h3dIn{margin-top:8px}.vhd{display:flex;justify-content:space-between;align-items:center;gap:8px;cursor:pointer;user-select:none}.vcurve{margin-top:6px}.vcurve summary{cursor:pointer;font-weight:500}.vcurve>div{margin-top:4px}.vcurve table{border-collapse:collapse;margin:6px 0}.vcurve td,.vcurve th{padding:2px 12px 2px 0;text-align:left}.vwarn{padding:6px 8px;border-radius:6px;background:rgba(232,113,10,.15)}.vseg{display:inline-flex;border:1px solid var(--divider-color);border-radius:8px;overflow:hidden;margin-top:6px}.vseg button{border:0;background:transparent;color:inherit;padding:5px 12px;font:inherit;cursor:pointer}.vseg button.on{background:var(--primary-color);color:#fff}.ngchk{display:flex;align-items:center;gap:8px;margin-top:8px;cursor:pointer;font-weight:500}.ngchk input{width:18px;height:18px;margin:0;cursor:pointer}.orb .acts{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}
.strs{margin-top:12px}.strs table{width:100%;border-collapse:collapse;font-size:13px}.strs th{font-weight:400;color:var(--secondary-text-color);text-align:left;padding:4px 6px}.strs td{padding:5px 6px;border-top:1px solid var(--divider-color)}.strs td.n{text-align:right;white-space:nowrap}.strs .grp td{font-weight:500;padding-top:10px;border-top:none}
.g2{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin-bottom:10px}.g2:empty,.g2.none{display:none}.srcs{display:flex;flex-direction:column;gap:4px;margin-top:8px}.srcs:empty{display:none}.src{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 10px;border:1px solid var(--divider-color);border-radius:10px;font-size:13px;color:var(--secondary-text-color)}.src b{font-weight:500;color:var(--primary-text-color);white-space:nowrap}.src.on{border-color:${C.pv};background:rgba(239,159,39,.12);color:var(--primary-text-color)}.src .tag{font-size:11px;color:${C.pv};margin-left:6px}
.dlg h3{margin:18px 0 6px;font-size:15px;font-weight:500}.dlg h3:first-of-type{margin-top:4px}
.xb{border:1px solid var(--divider-color);border-radius:10px;padding:4px 10px;margin:8px 0}.xbh{display:flex;justify-content:space-between;align-items:center;margin-top:6px}.fld{margin:10px 0}.fld .m{margin-top:2px}.fld input[type=text],.fld input[type=number]{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid var(--divider-color);background:var(--secondary-background-color);color:var(--primary-text-color);font-size:15px}
.act{display:flex;justify-content:flex-end;gap:10px;margin-top:18px;position:sticky;bottom:0;background:var(--card-background-color,#fff);padding-top:10px}
@media(max-width:520px){.gain{grid-template-columns:1fr}.stp b{min-width:76px}}`;

class SolarForecastFreeCard extends HTMLElement {
  setConfig(config) { this._config = config || {}; }
  getCardSize() { return 14; }
  static getStubConfig() { return {}; }

  set hass(hass) {
    this._hass = hass;
    const lang = (hass.locale?.language || hass.language || "en").startsWith("ro") ? "ro" : "en";
    LOC = hass.locale?.language || hass.language || "en";
    if (this._lang && this._lang !== lang && this._built) {
      // the user changed the Home Assistant language: draw everything again
      this._built = false; this._dlgOpen = false;
    }
    this._lang = lang;
    this._t = TXT[lang];
    if (!this._built) this._build();
    if (!this._info && !this._loading) this._loadInfo();
    this._update();
    if (this._E && (!this._statsAt || Date.now() - this._statsAt > 1800000)) this._stats();
  }

  async _loadInfo() {
    this._loading = true;
    try {
      const msg = { type: "solar_forecast_free/info" };
      const id = this._config?.entry_id;
      if (id) msg.entry_id = id;
      const res = await this._hass.callWS(msg);
      this._admin = res.is_admin;
      this._entry = res.entries.find((e) => e.battery) || res.entries[0] || null;
      this._info = res;
      this._mapEntities();
      this._render();
      this._update();
      this._stats();
    } catch (e) {
      this._info = { entries: [], error: String(e) };
      this._render();
    }
    this._loading = false;
    clearTimeout(this._infoT);
    this._infoT = setTimeout(() => { this._info = null; this._loadInfo(); }, 300000);
  }

  _mapEntities() {
    const e = this._entry;
    if (!e) { this._E = null; return; }
    const ent = e.entities || {}, b = e.battery || {};
    this._E = {
      en: ent.battery_optimization, status: ent.battery_optimization_status, reason: ent.battery_optimization_reason,
      lim: b.limit_entity, soc: b.soc_entity, bp: b.battery_power_entity, inj: b.export_entity, car: b.car_entity,
      fc: ent.forecast_today, fcr: ent.forecast_remaining_today, gp: ent.optimization_gain_power,
      gd: ent.optimization_gain_today, gdl: ent.optimization_gain_money_today, gm: ent.optimization_gain_month,
      gml: ent.optimization_gain_money_month, gt: ent.optimization_gain_energy, gtl: ent.optimization_gain_money_total,
      rec: ent.optimization_recommendation,
      pinj: ent.export_threshold_w, pfc: ent.forecast_threshold_kwh, thra: ent.auto_forecast_threshold, hso: ent.battery_house_only, price: b.price_entity,
    };
    this._binv = !!b.battery_power_invert;
    this._einv = !!b.export_invert;
    this._max = b.max_charge_w || 7500;
    this._cap = +b.capacity_kwh || +(e.settings?.capacity_kwh) || 20;
    this._bats = Array.isArray(b.batteries) ? b.batteries : [];
    this._invs = (Array.isArray(b.inverters) ? b.inverters : []).filter((i) => i && i.pv);
    this._strs = Array.isArray(e.strings) ? e.strings : [];
    this._invKw = +(e.forecast?.inverter_kw) || +(e.forecast?.inverter_auto?.kw) || 0;
    this._E.full = ent.battery_full_at;
    const ss = b.soc_settings || {};
    this._E.sbk = ss.backup?.entity_id; this._E.smn = ss.min?.entity_id; this._E.smx = ss.max?.entity_id;
  }

  _build() {
    this._built = true;
    const first = !this.shadowRoot;
    if (first) this.attachShadow({ mode: "open" });
    this._pend = {};
    if (first) this.shadowRoot.addEventListener("click", (ev) => this._click(ev));
    this._render();
  }

  _render() {
    const t = this._t, r = this.shadowRoot;
    if (!r) return;
    const tile = (id, icon, col, name, bar) => `<div class="t" data-k="${id}"><div class="top"><ha-icon icon="${icon}" style="color:${col}"></ha-icon>${name}</div><b id="${id}"></b><span class="s" id="${id}s"></span>${bar ? `<div class="bar"><span id="${id}b"></span>${bar === "mk" ? `<i class="mk" id="${id}m"></i>` : ""}</div>` : ""}</div>`;
    const gc = (id, kE, lE, name) => `<div class="gc" data-k="${lE}"><div class="k">${name}</div><b id="${id}l"></b><div class="m" id="${id}k"></div></div>`;
    const sr = (id, name, desc) => `<div class="sr"><div class="l" data-k="${id}"><div>${name}</div><div class="m">${desc}</div></div><div class="stp"><button class="rb" data-step="${id}" data-d="-1">−</button><b id="${id}"></b><button class="rb" data-step="${id}" data-d="1">+</button></div></div>`;
    const head = `<div class="hd"><span class="h"><ha-icon icon="mdi:battery-sync"></ha-icon>${t.title}</span><button class="btn" id="setb"><ha-icon icon="mdi:cog" style="--mdc-icon-size:18px"></ha-icon>${t.settings}</button></div>`;
    if (this._info && !this._entry) { r.innerHTML = `<style>${CSS}</style><ha-card><div class="warn">${t.noForecast}</div></ha-card>`; return; }
    const configured = this._entry && this._entry.battery;
    if (this._info && !configured) {
      r.innerHTML = `<style>${CSS}</style><div class="w"><ha-card>${head}<div class="warn">${t.notConfigured}</div></ha-card></div>${this._dlgHtml()}`;
      this._wireDialog();
      return;
    }
    r.innerHTML = `<style>${CSS}</style><div class="w">
<ha-card>
<div class="tg"><div class="tgi"><span>${t.opt}</span><span class="sw" id="en" role="switch"></span></div></div>
<div class="st" id="st"></div><div class="rec" id="rec" style="display:none"></div><div class="orb" id="orb" style="display:none"></div><div class="orb ngt" id="ngt" style="display:none"></div>
<div class="g2" id="g2"><div class="t pvt" data-k="pvrow"><div class="top"><ha-icon icon="mdi:solar-power" style="color:${C.pv}"></ha-icon>${t.pv.title}<span class="nb" id="pvn"></span></div><b id="pvv"></b><span class="s" id="pvs"></span><div class="bar"><span id="pvb"></span></div></div><div class="t hst" data-k="hsrow"><div class="top"><ha-icon icon="mdi:home-lightning-bolt" style="color:${C.grid}"></ha-icon>${t.hs.title}</div><b id="hsv"></b><span class="s" id="hss"></span><div class="bar"><span id="hsb"></span></div><div class="hsm" id="hsm"></div></div></div>
<div class="g">${tile("soc", "mdi:home-battery", C.bat, t.battery, 1)}${tile("bp", "mdi:battery-charging", C.bat, t.bpower)}${tile("inj", "mdi:transmission-tower", C.grid, t.grid, "mk")}${tile("lim", "mdi:speedometer", C.pv, t.limit, 1)}${tile("car", "mdi:car-electric", C.car, t.car)}${tile("gp", "mdi:cash-plus", C.bat, t.gainNow)}</div>
<div class="fc" data-k="fc" style="cursor:pointer"><div class="r"><span>${t.fcToday} <b style="font-weight:500" id="fcv"></b></span><span class="m" id="fcs"></span></div><div class="bar"><span id="fcb"></span><i class="mk" id="fcm"></i></div><div class="m" id="fcr" style="margin-top:5px"></div><div class="srcs" id="fcsrc"></div></div></ha-card>
<ha-card><div class="hd" style="margin-bottom:12px"><span class="h"><ha-icon icon="mdi:cash-plus"></ha-icon>${t.gainTitle}</span><span class="m">${t.estimated}</span></div>
<div class="gain">${gc("ga", "gd", "gdl", t.today)}${gc("gm", "gm", "gml", t.month)}${gc("gt", "gt", "gtl", t.total)}</div>
<div class="ch" id="ch"></div><div class="ax m"><span id="ax0"></span><span>${t.chart}</span><span>${t.now}</span></div></ha-card>
<ha-card class="hdc">${head}</ha-card>
<ha-card><div class="hd" id="setH" style="margin-bottom:4px;cursor:pointer"><span class="h"><ha-icon icon="mdi:tune-variant"></ha-icon>${t.setTitle}</span><span class="m" id="setS" style="display:flex;align-items:center;gap:6px"><span id="setSum"></span><ha-icon id="setChev" icon="mdi:chevron-down"></ha-icon></span></div><div id="setB">
${this._E?.sbk ? this._socRow("sbk", t.socBackup, t.socBackupD) : ""}${this._E?.smn ? this._socRow("smn", t.socMin, t.socMinD) : ""}${this._E?.smx ? this._socRow("smx", t.socMax, t.socMaxD) : ""}${sr("pinj", t.expThr, t.expThrD)}<div class="sr"><div class="l" data-k="thra"><div>${t.thrMode}</div><div class="m" id="thrr"></div></div><div class="stp"><span class="seg"><button class="sg" id="thrA">${t.thrAuto}</button><button class="sg" id="thrM">${t.thrManual}</button></span></div></div>${sr("pfc", t.fcThr, t.fcThrD)}${this._E?.hso ? `<div class="sr"><div class="l" data-k="hso"><div>${t.hso}</div><div class="m" id="hsod"></div></div><div class="stp"><select id="hsoSel" class="sel"><option value="off">${t.carBat}</option><option value="on">${t.carSur}</option></select></div></div>` : ""}<div class="sr"><div class="l" data-k="price"><div>${t.price}</div><div class="m">${t.priceD}</div></div><div class="stp"><b id="pret"></b></div></div>
<div class="sr"><div class="l" data-k="lim"><div>${t.lastSet}</div><div class="m" id="lsd"></div></div><div class="stp"><b id="ls"></b></div></div></div></ha-card><div class="orb vgt" id="vgt" style="display:none"></div><div class="orb vgt" id="h3d" style="display:none"></div></div>${this._dlgHtml()}`;
    this._wireDialog();
  }

  _socRow(id, name, desc) {
    const editable = String(this._E[id] || "").split(".")[0] !== "sensor";
    return `<div class="sr"><div class="l" data-k="${id}"><div>${name}</div><div class="m">${desc}</div></div><div class="stp">${editable ? `<button class="rb" data-step="${id}" data-d="-1">−</button>` : ""}<b id="${id}"></b>${editable ? `<button class="rb" data-step="${id}" data-d="1">+</button>` : ""}</div></div>`;
  }

  _dlgHtml() { return `<div class="dlg" id="dlg" style="display:none"><div class="in" id="dlgin"></div></div><div class="dlg" id="bdlg" style="display:none"><div class="in" id="bdlgin"></div></div>`; }
  _wireDialog() { /* events handled in _click */ }

  _s(k) { const id = this._E?.[k]; return id ? this._hass.states[id] : undefined; }
  _v(k) { return parseFloat(this._s(k)?.state); }
  _pw(k, inv) {
    const s = this._s(k); if (!s) return NaN;
    let v = parseFloat(s.state); if (isNaN(v)) return NaN;
    const u = String(s.attributes.unit_of_measurement || "W").toLowerCase();
    if (u === "kw") v *= 1000; else if (u === "mw") v *= 1e6;
    return inv ? -v : v;
  }

  _wOf(id, inv, vid) {
    const s = id ? this._hass.states[id] : undefined; if (!s) return NaN;
    let v = parseFloat(s.state); if (isNaN(v)) return NaN;
    const u = String(s.attributes.unit_of_measurement || "W").toLowerCase();
    if (u === "kw") v *= 1000; else if (u === "mw") v *= 1e6;
    else if (u === "a") { const vv = parseFloat(this._hass.states[vid]?.state); if (isNaN(vv)) return NaN; v *= vv; }
    return inv ? -v : v;
  }
  _multi() { return (this._bats || []).length > 1; }
  _socAll() {
    if (!this._multi()) return this._v("soc");
    let a = 0, w = 0;
    this._bats.forEach((b) => { const v = parseFloat(this._hass.states[b.soc]?.state); if (!isNaN(v)) { a += v * (+b.capacity_kwh || 1); w += +b.capacity_kwh || 1; } });
    return w ? a / w : NaN;
  }
  _sumAll(key, inv) {
    let a = 0, seen = false;
    this._bats.forEach((b) => { const v = this._wOf(b[key], inv && b.invert, b.voltage); if (!isNaN(v)) { a += v; seen = true; } });
    return seen ? a : NaN;
  }

  _more(k) {
    const id = this._E?.[k];
    if (id) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true }));
  }

  _click(ev) {
    const p = ev.composedPath();
    if (this._roof && p.includes(this._roof)) return; // the house card handles its own clicks
    const has = (id) => p.find((n) => n.id === id);
    if (has("setb")) { this._openSettings(); return; }
    if (has("dcancel") || (p[0] && p[0].id === "dlg")) { this._closeSettings(); return; }
    if (has("dsave")) { this._saveSettings(); return; }
    if (has("ddetect")) { this._detect(); return; }
    if (has("dcar")) return;
    if (has("dcheck")) { this._check(); return; }
    if (has("tabF")) { this._tab("F"); return; }
    if (has("tabB")) { this._tab("B"); return; }
    if (has("fsrc")) return;
    if (has("phome") && this._fc) { const hc = this._hass.config || {}; this._fc.latitude = hc.latitude; this._fc.longitude = hc.longitude; this._fcDirty = true; this._renderForecast(); return; }
    if (has("padd")) { this._fc.planes.push({ name: `${this._t.fc.name} ${this._fc.planes.length + 1}`, azimuth: 180, tilt: 30, kwp: 5 }); this._fcDirty = true; this._renderPlanes(); return; }
    const pdel = p.find((n) => n.dataset && n.dataset.pdel !== undefined);
    if (pdel) { this._fc.planes.splice(+pdel.dataset.pdel, 1); this._fcDirty = true; this._renderPlanes(); return; }
    if (ev.target.closest && ev.target.closest("#setH")) { this._setOpen = !this._setOpen; localStorage.setItem("dynbat_set_open", this._setOpen ? "1" : "0"); this._update(); return; }
    if (has("thrA") && this._E?.thra) { this._hass.callService("switch", "turn_on", { entity_id: this._E.thra }); return; }
    if (has("thrM") && this._E?.thra) { this._hass.callService("switch", "turn_off", { entity_id: this._E.thra }); return; }
    if (has("thrU") && this._E?.pfc) {
      const v = this._s("pfc")?.attributes?.recommended_kwh;
      if (v !== undefined && v !== null) this._hass.callService("number", "set_value", { entity_id: this._E.pfc, value: Math.round(v) });
      return;
    }
    if (has("bclose") || (p[0] && p[0].id === "bdlg")) { this._closeBats(); return; }
    const vm = p.find((el) => el.dataset && el.dataset.vmode);
    if (vm) {
      const mode = vm.dataset.vmode, g = this._entry?.battery?.voltage;
      this._hass.callWS({ type: "solar_forecast_free/voltage", entry_id: this._entry.entry_id, mode })
        .then(() => { if (g) g.mode = mode; this._update(); setTimeout(() => { this._info = null; this._loadInfo(); }, 2500); });
      return;
    }
    if (has("vgApply")) {
      const g = this._entry?.battery?.voltage;
      if (g && g.suggested_w !== null) this._hass.callWS({ type: "solar_forecast_free/voltage", entry_id: this._entry.entry_id, feed_w: g.suggested_w }).then((r) => { this._entry.battery.voltage = r; this._update(); });
      return;
    }
    if (has("h3dHd")) {
      this._h3dOpen = !this._h3dOpen;
      try { localStorage.setItem("sff_h3d_open", this._h3dOpen ? "1" : "0"); } catch (e) { /* private mode */ }
      this._update();
      return;
    }
    if (has("vgHd")) {
      this._vgOpen = !this._vgOpen;
      try { localStorage.setItem("sff_vg_open", this._vgOpen ? "1" : "0"); } catch (e) { /* private mode */ }
      this._update();
      return;
    }
    if (has("vcAuto")) {
      const cb = this.shadowRoot.getElementById("vcAuto"), on = !!cb?.checked;
      this._hass.callWS({ type: "solar_forecast_free/voltage", entry_id: this._entry.entry_id, curve_auto: on })
        .then(() => { setTimeout(() => { this._info = null; this._loadInfo(); }, 2500); });
      return;
    }
    if (has("vcWrite")) {
      const b = this.shadowRoot.getElementById("vcWrite"); if (b) b.disabled = true;
      this._hass.callWS({ type: "solar_forecast_free/voltage", entry_id: this._entry.entry_id, curve_write: true })
        .then((r) => { this._entry.battery.voltage = r; this._update(); })
        .catch((e) => { const g = this._entry?.battery?.voltage; if (g?.curve) g.curve.error = e.message || String(e); this._update(); });
      return;
    }
    if (has("ngOn")) {
      const cb = this.shadowRoot.getElementById("ngOn"), on = !!cb?.checked, n = this._entry?.battery?.night;
      if (cb) { cb.disabled = true; cb.parentElement.querySelector("span").textContent = this._t.ng.saving; }
      this._hass.callWS({ type: "solar_forecast_free/night", entry_id: this._entry.entry_id, action: on ? "on" : "off" })
        .then(() => { if (n) n.on = on; setTimeout(() => { this._info = null; this._loadInfo(); }, 2500); })
        .catch((e) => { if (cb) { cb.disabled = false; cb.checked = !on; cb.parentElement.querySelector("span").textContent = String(e.message || e); } });
      return;
    }
    if (has("ngStop")) { this._hass.callWS({ type: "solar_forecast_free/night", entry_id: this._entry.entry_id, action: "stop" }).then((r) => { if (this._entry.battery) this._entry.battery.night = r; this._update(); }); return; }
    if (has("orApply") || has("orApply2")) { this._orient("apply"); return; }
    if (has("hspUse")) {
      const ps = this._hspPlanes();
      if (ps.length && this._fc) {
        this._fc.planes = ps.slice(0, this._fc.max_planes || 8).map((p) => ({ name: p.name || "", azimuth: Math.round(p.azimuth), tilt: Math.round(p.tilt ?? 30), kwp: Math.round(p.kwp * 1000) / 1000 }));
        this._fcDirty = true; this._renderForecast();
        const m = this.shadowRoot.getElementById("hspMsg"); if (m) m.textContent = this._t.hsp.used;
      }
      return;
    }
    if (has("optUse")) {
      const q = this._entry?.forecast?.orient?.optimizers, L = this._t.op;
      if (q && this._fc) {
        this._fc.planes = q.groups.filter((g) => g.azimuth !== null && g.azimuth !== undefined).slice(0, this._fc.max_planes || 8)
          .map((g) => ({ name: L.plane(g.index, g.panels), azimuth: g.azimuth, tilt: g.tilt, kwp: g.kwp }));
        this._fcDirty = true; this._renderForecast();
        const m = this.shadowRoot.getElementById("optMsg"); if (m) m.textContent = L.used;
      }
      return;
    }
    if (has("orDismiss")) { this._orient("dismiss"); return; }
    if (has("orRun")) { this._orient("run"); return; }
    const ent = p.find((n) => n.dataset && n.dataset.ent);
    if (ent) { this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: ent.dataset.ent }, bubbles: true, composed: true })); return; }
    if (has("bdlgin")) return;
    if (this._multi() && p.find((n) => n.dataset && (n.dataset.k === "soc" || n.dataset.k === "bp"))) { this._openBats(); return; }
    if (p.find((n) => n.dataset && n.dataset.k === "hsrow")) {
      const id = this._entry?.battery?.house_entity;
      if (id) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true }));
      return;
    }
    if (p.find((n) => n.dataset && n.dataset.k === "pvrow")) {
      if (this._invs.length > 1 || this._strs.length) this._openBats("inv");
      else if (this._invs[0]) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: this._invs[0].pv }, bubbles: true, composed: true }));
      return;
    }
    if (p.find((n) => n.id === "dlgin")) return;
    const stp = p.find((n) => n.dataset && n.dataset.step);
    if (stp) { this._step(stp.dataset.step, +stp.dataset.d); return; }
    if (has("recon") && this._E?.en) { this._hass.callService("switch", "turn_on", { entity_id: this._E.en }); return; }
    if (p.find((n) => n.id === "rec")) { this._more("rec"); return; }
    if (has("en") && this._E?.en) { this._hass.callService("switch", "toggle", { entity_id: this._E.en }); return; }
    const k = p.find((n) => n.dataset && n.dataset.k);
    if (k) this._more(k.dataset.k);
  }

  _step(k, d) {
    const s = this._s(k); if (!s) return;
    const a = s.attributes, st = ["sbk", "smn", "smx"].includes(k) ? 1 : a.step || 1, cur = this._pend[k] ?? parseFloat(s.state);
    const nv = Math.round(Math.min(a.max ?? 1e9, Math.max(a.min ?? -1e9, cur + d * st)) / st) * st;
    this._pend[k] = +nv.toFixed(4); this._update(); clearTimeout(this["_t" + k]);
    this["_t" + k] = setTimeout(() => {
      this._hass.callService("number", "set_value", { entity_id: this._E[k], value: this._pend[k] });
      setTimeout(() => { delete this._pend[k]; this._update(); }, 2500);
    }, 800);
  }

  _updRec(en) {
    const box = this.shadowRoot.getElementById("rec"), t = this._t.rec, s = this._s("rec");
    if (!box) return;
    const v = s?.state, a = s?.attributes || {};
    if (!s || !v || v === "unknown") { box.style.display = "none"; return; }
    const g = fmtN(a.expected_gain_kwh ?? 0, 1);
    const cur = this._hass.config?.currency || "";
    const m = a.expected_gain_money ? ` (${fmtN(a.expected_gain_money, 2)} ${cur})` : "";
    let html, cls;
    if (en) { html = t.on(g); cls = "ok"; }
    else if (v === "recommended") { html = t.recommended(g, m, a.days_worth_it ?? 0) + ` <button class="btn p" id="recon">${t.start}</button>`; cls = "go"; }
    else if (v === "battery_not_full") { html = t.battery_not_full(g); cls = "wa"; }
    else { html = t.not_needed; cls = "no"; }
    const days = (a.days || []).filter((d) => d.gain_kwh > 0).map((d) => `${new Date(d.date).toLocaleDateString(LOC, { weekday: "short", day: "numeric" })}: ${fmtN(d.gain_kwh, 1)} kWh`).join(" · ");
    box.className = "rec " + cls;
    box.innerHTML = html + (days ? `<div class="m" style="margin-top:4px">${t.days}: ${esc(days)}</div>` : "");
    box.style.display = "";
  }

  _update() {
    const r = this.shadowRoot, t = this._t;
    if (!r || !this._E || !r.getElementById("st")) return;
    const $ = (i) => r.getElementById(i), z = (x) => (isNaN(x) ? 0 : x);
    const en = this._s("en")?.state === "on";
    const pinj = this._pend.pinj ?? this._v("pinj"), pfc = this._pend.pfc ?? this._v("pfc");
    $("en").classList.toggle("on", en);
    const status = this._s("status"), reason = this._s("reason")?.state;
    const sv = status?.state, at = status?.attributes || {};
    let st = en ? `<b style="font-weight:500;color:${C.bat}">${t.on}</b> ${t.onText(fmtW(pinj), fmtN(pfc, 0))}` : `<b style="font-weight:500">${t.off}</b> ${t.offText}`;
    if (en && sv && t.state[sv]) {
      st += `<br><span class="m">${esc(t.state[sv])}${reason && t.reason[reason] ? " – " + esc(t.reason[reason]) : ""}`;
      if (at.needed_kwh !== undefined && at.available_kwh !== undefined && sv !== "night") st += t.detail(fmtN(at.needed_kwh), fmtN(at.available_kwh), fmtN(at.hours_to_sunset));
      st += "</span>";
      if (sv === "delaying" && at.export_w !== undefined) st += t.live(fmtW(at.export_w), fmtW(at.battery_charge_w), fmtW(at.export_threshold_w ?? pinj), fmtW(at.target_w));
    }
    if (at.last_error) st += `<br><span class="m" style="color:${C.imp}">${esc(at.last_error)}</span>`;
    $("st").innerHTML = st;
    this._updRec(en);

    const socTop = r.querySelector('[data-k="soc"] .top');
    if (socTop) {
      let nb = $("socn");
      if (this._multi()) { if (!nb) { nb = document.createElement("span"); nb.id = "socn"; nb.className = "nb"; socTop.appendChild(nb); } nb.textContent = t.bl.more(this._bats.length); }
      else if (nb) nb.remove();
    }
    if (this._bopen) this._renderBats();
    this._updPv($);
    this._updOrient($);
    this._updNight($);
    this._updVolt($);
    this._upd3d($);
    const soc = this._socAll();
    $("soc").title = this._multi() ? this._bats.map((b, i) => `${i + 1}: ${this._hass.states[b.soc]?.state ?? "–"}%`).join(" · ") : "";
    $("soc").textContent = isNaN(soc) ? "–" : Math.round(soc) + "%";
    $("socb").style.width = Math.max(0, Math.min(100, z(soc))) + "%";
    $("socb").style.background = soc >= 60 ? C.bat : soc >= 30 ? C.pv : C.imp;
    const bp = this._multi() ? this._sumAll("power", true) : this._pw("bp", this._binv);
    const hm = (d) => d.toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" });
    let socTxt = "";
    const top = this._E.smx ? this._v("smx") : 100;
    const topSoc = isNaN(top) ? 100 : top;
    if (!isNaN(soc) && soc >= topSoc - 0.5) socTxt = t.full;
    else if (!isNaN(soc) && bp > 50) {
      const min = Math.round(((topSoc - soc) / 100) * this._cap / (bp / 1000) * 60);
      socTxt = t.fullIn(min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")} min`, hm(new Date(Date.now() + min * 60000)));
    } else {
      const fa = this._s("full")?.state;
      if (fa && fa !== "unknown" && fa !== "unavailable") socTxt = t.fullFc(hm(new Date(fa)));
    }
    $("socs").textContent = socTxt;
    $("bp").textContent = fmtW(bp);
    $("bps").innerHTML = isNaN(bp) ? "" : Math.abs(bp) < 20 ? t.idle : bp > 0 ? `<span style="color:${C.bat}">${t.charging}</span>` : `<span style="color:#E8710A">${t.discharging}</span>`;
    const inj = this._pw("inj", this._einv), mx = this._max;
    $("inj").textContent = isNaN(inj) ? "–" : Math.abs(inj) < 20 ? "0 W" : fmtW(inj);
    $("inj").style.color = inj >= 20 ? C.grid : inj <= -20 ? C.imp : "";
    $("injs").textContent = isNaN(inj) ? "" : inj >= 20 ? t.exported : inj <= -20 ? t.imported : t.noExchange;
    $("injb").style.width = Math.max(0, Math.min(100, (z(inj) / mx) * 100)) + "%";
    $("injb").style.background = z(inj) >= z(pinj) ? C.pv : C.grid;
    $("injm").style.left = Math.min(100, (z(pinj) / mx) * 100) + "%";
    let lim = (this._bats || []).length ? this._sumAll("limit", false) : this._pw("lim");
    $("lim").textContent = fmtW(lim);
    $("lims").textContent = isNaN(lim) ? "" : lim >= mx ? t.noLimit : t.limited;
    $("limb").style.width = Math.max(0, Math.min(100, (z(lim) / mx) * 100)) + "%";
    $("limb").style.background = lim >= mx ? "var(--secondary-text-color)" : C.pv;
    if (this._E.car) { const car = this._pw("car"); $("car").textContent = fmtW(car); $("cars").textContent = car > 50 ? t.carOn : t.carOff; }
    else { $("car").textContent = "–"; $("cars").textContent = t.noCar; }
    const price = this._E.price ? parseFloat(this._s("price")?.state) : this._entry?.battery?.price;
    const gp = this._v("gp");
    $("gp").textContent = fmtW(gp);
    $("gps").textContent = price ? fmtN(price, 2) + "/kWh" : "";
    const fc = this._v("fc"), fcr = this._v("fcr"), fcr10 = this._s("fcr")?.attributes?.estimate10;
    const fmax = Math.max(z(fc), z(pfc), 1) * 1.15;
    $("fcv").textContent = fmtN(fc) + " kWh";
    $("fcs").textContent = isNaN(pfc) ? "" : (z(fc) >= pfc ? t.above : t.below) + fmtN(pfc, 0) + " kWh";
    $("fcb").style.width = Math.min(100, (z(fc) / fmax) * 100) + "%";
    $("fcb").style.background = z(fc) >= pfc ? C.pv : "var(--secondary-text-color)";
    $("fcm").style.left = Math.min(100, (z(pfc) / fmax) * 100) + "%";
    $("fcr").textContent = `${t.remaining}: ${fmtN(fcr)} kWh · ${t.p10} ${fmtN(fcr10)} kWh`;
    const cur = this._s("gtl")?.attributes?.unit_of_measurement || "";
    [["ga", "gd", "gdl"], ["gm", "gm", "gml"], ["gt", "gt", "gtl"]].forEach(([id, k, l]) => {
      $(id + "l").textContent = fmtN(this._v(l), 2) + " " + cur;
      $(id + "k").textContent = fmtN(this._v(k), 2) + " kWh";
    });
    $("pinj").textContent = fmtW(pinj);
    $("pfc").textContent = fmtN(pfc, 0) + " kWh";
    ["sbk", "smn", "smx"].forEach((k) => { const el = $(k); if (el) { const v = this._pend[k] ?? this._v(k); el.textContent = isNaN(v) ? "–" : fmtN(v, 0) + " %"; } });
    const auto = this._s("thra")?.state === "on", pa = this._s("pfc")?.attributes || {};
    $("thrA").classList.toggle("on", auto); $("thrM").classList.toggle("on", !auto);
    if (this._setOpen === undefined) this._setOpen = localStorage.getItem("dynbat_set_open") === "1";
    if ($("setB")) {
      $("setB").style.display = this._setOpen ? "" : "none";
      $("setChev").setAttribute("icon", this._setOpen ? "mdi:chevron-up" : "mdi:chevron-down");
      $("setSum").textContent = this._setOpen ? "" : [`${t.expThr} ${fmtW(pinj)}`, `${t.thrMode} ${fmtN(pfc, 0)} kWh${auto ? " (" + t.thrAuto.toLowerCase() + ")" : ""}`].join(" · ");
    }
    if (this._E?.hso && $("hsoSel")) {
      const sel = $("hsoSel");
      if (!sel._b) { sel._b = 1; sel.addEventListener("change", () => this._hass.callService("switch", sel.value === "on" ? "turn_on" : "turn_off", { entity_id: this._E.hso })); }
      const hs = this._hass.states[this._E.hso], on = hs?.state === "on", act = hs?.attributes?.active, bi = this._entry?.battery || {};
      if (document.activeElement !== this && this.shadowRoot.activeElement !== sel) sel.value = on ? "on" : "off";
      const sun = (hs?.attributes?.pv_w ?? 0) > 50;
      $("hsod").textContent = !bi.can_house_only ? t.hsoNeed : !on ? t.hsoOff : act ? (sun ? t.hsoDay : t.hsoNight).replace("{h}", fmtW(hs.attributes.house_w)) : t.hsoWait;
    }
    const recV = pa.recommended_kwh;
    let rt = recV === null || recV === undefined ? t.thrRecNone : t.thrRec(fmtN(recV, 0));
    if (!auto && recV !== null && recV !== undefined && Math.round(recV) !== Math.round(pfc)) rt += ` <button class="btn" id="thrU" style="padding:2px 8px;font-size:12px">${t.thrUse}</button>`;
    $("thrr").innerHTML = rt;
    const pd = this.shadowRoot.querySelector('[data-k="pfc"] .m');
    if (pd) pd.textContent = auto ? t.thrIsAuto : t.fcThrD;
    $("pret").textContent = price ? fmtN(price, 5) : "–";
    const ls = at.last_set;
    $("ls").textContent = ls ? fmtW(ls.value_w) : "–";
    $("lsd").textContent = ls ? new Date(ls.at).toLocaleString(LOC, { weekday: "short", hour: "2-digit", minute: "2-digit" }) : t.never;
  }

  async _stats() {
    const id = this._E?.gt;
    if (!id || !this.shadowRoot?.getElementById("ch")) return;
    this._statsAt = Date.now();
    const end = new Date(), start = new Date(end.getFullYear(), end.getMonth(), end.getDate() - 29);
    try {
      const res = await this._hass.callWS({ type: "recorder/statistics_during_period", start_time: start.toISOString(), period: "day", statistic_ids: [id], types: ["change"] });
      const pts = res[id] || [], d = [];
      for (let i = 0; i < 30; i++) {
        const day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
        const p = pts.find((x) => { const s = new Date(x.start); return s.getFullYear() === day.getFullYear() && s.getMonth() === day.getMonth() && s.getDate() === day.getDate(); });
        d.push([day, p && p.change > 0 ? p.change : 0]);
      }
      const mx = Math.max(...d.map((x) => x[1]), 0.01), r = this.shadowRoot;
      r.getElementById("ch").innerHTML = d.map(([day, v]) => `<div class="${v > 0 ? "" : "z"}" style="height:${v > 0 ? Math.max(4, (v / mx) * 100) : 2}%" title="${day.toLocaleDateString(LOC, { day: "numeric", month: "short" })}: ${fmtN(v, 2)} kWh"></div>`).join("");
      r.getElementById("ax0").textContent = start.toLocaleDateString(LOC, { day: "numeric", month: "short" });
    } catch (e) { this._statsAt = Date.now() - 1500000; }
  }

  // ------------------------------------------------------------- settings
  async _openSettings() {
    const t = this._t, r = this.shadowRoot, dlg = r.getElementById("dlg"), inner = r.getElementById("dlgin");
    if (!dlg || !this._entry) return;
    if (!this._admin) { inner.innerHTML = `<p>${t.adminOnly}</p><div class="act"><button class="btn" id="dcancel">OK</button></div>`; dlg.style.display = "flex"; return; }
    this._haOk = await sffLoadHaElements();
    const cur = { ...(this._entry.settings || {}) };
    this._form = {};
    this._why = {}; this._alt = {};
    FIELDS.forEach(([, key, , def]) => { this._form[key] = cur[key] ?? (def === undefined ? "" : def); });
    this._form.forecast_source = cur.forecast_source || "internal";
    let html = "", sec = "";
    FIELDS.forEach(([s, key]) => {
      if (s !== sec) { html += `<h3>${t.sections[s]}</h3>`; sec = s; }
      html += `<div class="fld" data-f="${key}"></div>`;
    });
    const f = this._entry.forecast || {};
    this._fc = JSON.parse(JSON.stringify(f)); this._fcDirty = false;
    inner.innerHTML = `<div class="h" style="margin-bottom:6px"><ha-icon icon="mdi:cog"></ha-icon>${t.settings} · ${esc(this._entry.title)}</div>
<div class="tabs"><button class="tab" id="tabF">${t.tabF}</button><button class="tab" id="tabB">${t.tabB}</button></div>
<div id="paneF"></div>
<div id="paneB" style="display:none"><div style="margin:6px 0 2px"><button class="btn" id="ddetect">${cur.charge_limit_entity ? t.redetect : t.detect}</button> <span class="m" id="ddmsg"></span></div>
<div class="chkbox"><b>${t.chk.title}</b><div class="m" style="margin:4px 0 6px">${this._entry.battery?.can_check ? t.chk.text : t.chk.manual}</div>${this._entry.battery?.can_check ? `<button class="btn" id="dcheck">${t.chk.run}</button>` : ""}<div class="m" id="chkres"></div></div>${this._E?.hso ? `<div class="chkbox"><b>🚗 ${t.hso}</b><div style="margin:6px 0"><select id="dcar" class="sel"><option value="off">${t.carBat}</option><option value="on" ${this._hass.states[this._E.hso]?.state === "on" ? "selected" : ""}>${t.carSur}</option></select></div><div class="m">${t.carHelp}</div></div>` : ""}${html}</div>
<div class="m" id="dmsg"></div><div class="act"><button class="btn" id="dcancel">${t.cancel}</button><button class="btn p" id="dsave">${t.save}</button></div>`;
    this._renderFields();
    this._renderForecast();
    dlg.style.display = "flex";
    this._tab(this._entry.forecast ? "F" : "B");
    if (!cur.charge_limit_entity) this._detect();
  }

  _tab(which) {
    const r = this.shadowRoot;
    r.getElementById("paneF").style.display = which === "F" ? "" : "none";
    r.getElementById("paneB").style.display = which === "B" ? "" : "none";
    r.getElementById("tabF").classList.toggle("on", which === "F");
    r.getElementById("tabB").classList.toggle("on", which === "B");
  }

  _renderForecast() {
    const t = this._t, T = t.fc, pane = this.shadowRoot.getElementById("paneF"), f = this._fc;
    if (!pane || !f.planes) { if (pane) pane.innerHTML = ""; return; }
    const hc = this._hass.config || {}, atHome = Math.abs((+f.latitude || 0) - (hc.latitude || 0)) < 1e-4 && Math.abs((+f.longitude || 0) - (hc.longitude || 0)) < 1e-4;
    const srcs = (f.sources || []).filter((s) => !s.info), fs = this._form.forecast_source || "internal";
    const srcOpt = (s) => `<option value="${esc(s.key)}" ${s.key === fs ? "selected" : ""}>${esc(s.name)}${s.today_kwh !== null && s.today_kwh !== undefined ? ` · ${T.srcToday} ${fmtN(s.today_kwh, 1)} kWh` : ""}${s.key !== "internal" && s.p10 === false ? ` · ${T.srcNoP10}` : ""}</option>`;
    const OR = this._t.or, oo = this._entry?.forecast?.orient;
    const orBox = `<div class="chkbox"><b>${OR.title}</b><div class="m" style="margin:4px 0 6px">${OR.help}</div><div id="orRes">${this._orientText(oo)}${oo && oo.worth && !oo.dismissed ? `<div class="acts" style="margin-top:6px"><button class="btn" id="orApply2">${OR.apply}</button></div>` : ""}${this._optHtml(oo)}</div><div style="margin-top:8px"><button class="btn" id="orRun">${OR.run}</button></div></div>`;
    pane.innerHTML = orBox + `<div class="chkbox"><b>📡 ${T.srcTitle}</b><div style="margin:6px 0"><select id="fsrc" class="sel" style="max-width:100%">${srcs.map(srcOpt).join("")}</select></div><div class="m">${srcs.length > 1 ? T.srcHelp : T.srcNone}</div></div><h3>${T.location}</h3><div style="margin:4px 0 8px;display:flex;align-items:center;gap:8px;flex-wrap:wrap"><button class="btn" id="phome">🏠 ${T.useHome}</button><span class="m">${atHome ? T.isHome : T.notHome}</span></div><div class="fld" data-fc="location"></div>
<h3>${T.planes}</h3><div class="m">${T.azHelp}</div><div style="margin:8px 0;display:flex;align-items:center;gap:8px"><label for="pcount">${T.count}</label><select id="pcount" class="sel"></select></div><div id="planes"></div><button class="btn" id="padd" style="margin-top:6px">${T.add}</button> <span class="m" id="ptot"></span>
<h3>${t.sections.par}</h3>${["inverter_kw", "max_ac_kw", "losses", "temp_coeff", "albedo", "calibration_sensor", "ensemble_models", "update_minutes", "forecast_days"].map((k) => `<div class="fld" data-fc="${k}"></div>`).join("")}`;
    const SEL = {
      location: { location: { radius: false } },
      inverter_kw: { number: { min: 0.1, max: 10000, step: 0.1, mode: "box", unit_of_measurement: "kW" } },
      max_ac_kw: { number: { min: 0.1, max: 10000, step: 0.1, mode: "box", unit_of_measurement: "kW" } },
      losses: { number: { min: 0, max: 50, step: 0.5, mode: "box", unit_of_measurement: "%" } },
      temp_coeff: { number: { min: -1, max: 0, step: 0.01, mode: "box", unit_of_measurement: "%/°C" } },
      albedo: { number: { min: 0, max: 1, step: 0.01, mode: "box" } },
      calibration_sensor: { entity: { domain: "sensor", device_class: ["energy", "power"] } },
      ensemble_models: { select: { multiple: true, mode: "list", options: (f.models || []).map((m) => ({ value: m, label: T.mdl[m] ? `${m} — ${T.mdl[m]}` : m })) } },
      update_minutes: { number: { min: 15, max: 240, step: 5, mode: "box", unit_of_measurement: "min" } },
      forecast_days: { number: { min: 2, max: 14, step: 1, mode: "box" } },
    };
    Object.entries(SEL).forEach(([k, selector]) => {
      const host = pane.querySelector(`[data-fc="${k}"]`);
      let [label, help] = k === "location" ? ["", ""] : T[k];
      const ia = this._entry?.forecast?.inverter_auto;
      if (k === "inverter_kw" && ia && ia.kw) help += " " + this._t.invAuto(fmtN(ia.kw, 1), ia.source === "model" ? this._t.invModel : this._t.invSensor);
      const val = k === "location" ? { latitude: f.latitude, longitude: f.longitude } : f[k];
      const set = (v) => {
        if (k === "location") { if (v) { f.latitude = v.latitude; f.longitude = v.longitude; } }
        else f[k] = v === undefined ? "" : v;
        this._fcDirty = true;
      };
      if (this._haOk) {
        const el = document.createElement("ha-selector");
        el.hass = this._hass; el.selector = selector; el.label = label; el.helper = help;
        el.value = val === "" || val === null ? undefined : val;
        el.addEventListener("value-changed", (e) => set(e.detail.value));
        host.appendChild(el);
      } else if (k === "location") {
        host.innerHTML = `<label>lat / lon</label> <input type="text" value="${esc(f.latitude)}, ${esc(f.longitude)}">`;
        host.querySelector("input").addEventListener("change", (e) => { const [a, b] = e.target.value.split(",").map(Number); set({ latitude: a, longitude: b }); });
      } else {
        host.innerHTML = `<label>${esc(label)}</label> <input type="text" value="${esc(Array.isArray(val) ? val.join(",") : val ?? "")}"><div class="m">${esc(help)}</div>`;
        host.querySelector("input").addEventListener("change", (e) => {
          const v = e.target.value.trim();
          set(k === "ensemble_models" ? v.split(",").map((x) => x.trim()).filter(Boolean) : k === "calibration_sensor" ? v : v === "" ? "" : +v);
        });
      }
    });
    this._renderPlanes();
  }

  _renderPlanes() {
    const T = this._t.fc, box = this.shadowRoot.getElementById("planes"), f = this._fc;
    if (!box) return;
    box.innerHTML = `<div class="pl ph"><span>${T.name}</span><span>${T.azimuth}</span><span>${T.tilt}</span><span>${T.kwp}</span><span></span></div>` +
      f.planes.map((p, i) => `<div class="pl" data-i="${i}"><input data-p="name" value="${esc(p.name ?? "")}"><input data-p="azimuth" type="number" min="0" max="360" step="1" value="${esc(p.azimuth ?? 180)}"><input data-p="tilt" type="number" min="0" max="90" step="1" value="${esc(p.tilt ?? 30)}"><input data-p="kwp" type="number" min="0.1" step="0.01" value="${esc(p.kwp ?? 5)}"><button class="rb" data-pdel="${i}" ${f.planes.length < 2 ? "disabled" : ""}>✕</button></div>`).join("");
    box.querySelectorAll("input[data-p]").forEach((inp) => inp.addEventListener("change", () => {
      const i = +inp.closest(".pl").dataset.i, k = inp.dataset.p;
      f.planes[i][k] = k === "name" ? inp.value : +inp.value; this._fcDirty = true; this._planeTotal();
    }));
    this.shadowRoot.getElementById("padd").disabled = f.planes.length >= (f.max_planes || 8);
    const fsrc = this.shadowRoot.getElementById("fsrc");
    if (fsrc) fsrc.onchange = () => { this._form.forecast_source = fsrc.value; };
    const cnt = this.shadowRoot.getElementById("pcount");
    if (cnt) {
      const max = f.max_planes || 8;
      cnt.innerHTML = Array.from({ length: max }, (_, i) => `<option value="${i + 1}" ${i + 1 === f.planes.length ? "selected" : ""}>${i + 1}</option>`).join("");
      cnt.onchange = () => {
        const n = +cnt.value;
        while (f.planes.length < n) f.planes.push({ name: `${this._t.fc.name} ${f.planes.length + 1}`, azimuth: 180, tilt: 30, kwp: 5 });
        if (f.planes.length > n) f.planes.splice(n);
        this._fcDirty = true; this._renderPlanes();
      };
    }
    this._planeTotal();
  }

  _planeTotal() {
    const tot = (this._fc.planes || []).reduce((a, p) => a + (+p.kwp || 0), 0);
    const el = this.shadowRoot.getElementById("ptot"); if (el) el.textContent = `${this._t.fc.total}: ${fmtN(tot, 2)} kWp`;
  }

  async _check() {
    const t = this._t.chk, out = this.shadowRoot.getElementById("chkres"), btn = this.shadowRoot.getElementById("dcheck");
    if (!out || !confirm(t.confirm)) return;
    btn.disabled = true; out.textContent = t.running;
    try {
      const r = await this._hass.callWS({ type: "solar_forecast_free/check_signs", entry_id: this._entry.entry_id });
      const line = (name, raw, status) => `${name}: ${raw === null || raw === undefined ? "–" : (raw < 0 ? "−" : "+") + fmtW(raw)} · ${status === "ok" ? t.ok : status === "inverted" ? t.inverted : t.unclear}`;
      if (r.grid_export_invert !== null) this._form.grid_export_invert = r.grid_export_invert;
      if (r.battery_power_invert !== null) this._form.battery_power_invert = r.battery_power_invert;
      out.innerHTML = [line(t.grid, r.step1.grid, r.grid_status), line(t.bat, r.step2.battery, r.battery_status), `${t.pv}: ${fmtW(r.step1.pv)}`].map(esc).join("<br>") + `<br><b>${esc(t.done)}</b>`;
      this._renderFields();
    } catch (e) { out.textContent = String(e.message || e); }
    btn.disabled = false;
  }

  async _detect() {
    const t = this._t, m = this.shadowRoot.getElementById("ddmsg");
    if (!m) return;
    m.textContent = t.detecting;
    if (this._entry?.settings?.charge_limit_entity) { await this._redetect(m); return; }
    try {
      const res = await this._hass.callWS({ type: "solar_forecast_free/detect" });
      const found = res.found || {};
      Object.entries(found).forEach(([k, v]) => { this._form[k] = v; });
      this._why = res.why || {}; this._alt = res.alternatives || {};
      const n = Object.keys(found).filter((k) => !k.endsWith("_invert")).length;
      m.textContent = n ? t.detected(n) + (res.signs_known ? "" : " " + t.signsUnknown) : t.detectedNone;
      this._renderFields();
    } catch (e) { m.textContent = String(e.message || e); }
  }

  async _redetect(m) {
    // Already set up: fill only what is empty, add new inverters' batteries, keep the rest.
    const t = this._t, F = this._form, empty = (v) => v === "" || v === null || v === undefined || (Array.isArray(v) && !v.length);
    const name = (id) => this._hass.states[id]?.attributes?.friendly_name || id;
    try {
      const res = await this._hass.callWS({ type: "solar_forecast_free/detect" });
      const found = res.found || {}, added = [];
      Object.entries(found).forEach(([k, v]) => {
        if (k === "extra_batteries" || k === "extra_inverters" || k.endsWith("_invert") || !t.f[k]) return;
        if (empty(F[k]) && !empty(v)) { F[k] = v; added.push(t.f[k][0]); if (res.why?.[k]) this._why[k] = res.why[k]; }
      });
      if (!Array.isArray(F.extra_batteries)) F.extra_batteries = [];
      const used = new Set([F.charge_limit_entity, ...F.extra_batteries.map((b) => b.limit)]);
      const news = (found.extra_batteries || []).filter((b) => !used.has(b.limit));
      if (found.charge_limit_entity && !used.has(found.charge_limit_entity)) {
        news.unshift({ limit: found.charge_limit_entity, soc: found.battery_soc_entity || "", power: found.battery_power_entity || "", invert: !!found.battery_power_invert, capacity_kwh: found.capacity_kwh || "", discharge: found.discharge_limit_entity || "", voltage: found.battery_voltage_entity || "" });
      }
      news.forEach((b) => { F.extra_batteries.push({ ...b }); added.push(`${t.batteryOf} ${name(b.limit)}`); });
      if (!Array.isArray(F.extra_inverters)) F.extra_inverters = [];
      const pvUsed = new Set([F.pv_power_entity, ...F.extra_inverters.map((i) => i.pv)]);
      const invNew = (found.extra_inverters || []).filter((i) => i.pv && !pvUsed.has(i.pv));
      if (found.pv_power_entity && F.pv_power_entity && !pvUsed.has(found.pv_power_entity)) invNew.unshift({ pv: found.pv_power_entity, energy: found.pv_energy_entity || "", name: "" });
      invNew.forEach((i) => { F.extra_inverters.push({ ...i }); added.push(i.name || name(i.pv)); });
      this._alt = res.alternatives || {};
      m.innerHTML = esc(added.length ? t.newFound(added.join(", ")) : t.newNone) + ` <a href="#" id="dreplace">${esc(t.replaceAll)}</a>`;
      m.querySelector("#dreplace").addEventListener("click", (ev) => {
        ev.preventDefault();
        Object.entries(found).forEach(([k, v]) => { F[k] = v; });
        this._why = res.why || {};
        const n = Object.keys(found).filter((k) => !k.endsWith("_invert")).length;
        m.textContent = t.detected(n) + (res.signs_known ? "" : " " + t.signsUnknown);
        this._renderFields();
      });
      this._renderFields();
    } catch (e) { m.textContent = String(e.message || e); }
  }

  _renderFields() {
    const t = this._t, inner = this.shadowRoot.getElementById("dlgin"), haOk = this._haOk;
    if (!inner) return;
    const dcar = this.shadowRoot.getElementById("dcar");
    if (dcar && !dcar._b) { dcar._b = 1; dcar.addEventListener("change", () => this._hass.callService("switch", dcar.value === "on" ? "turn_on" : "turn_off", { entity_id: this._E.hso })); }
    FIELDS.forEach(([, key, selector0]) => {
      let selector = selector0;
      const host = inner.querySelector(`[data-f="${key}"]`);
      if (!host) return;
      host.innerHTML = "";
      if (key === "house_meter_entity") host.style.display = this._form.house_meter_separate ? "" : "none";
      if (key === "car_meter_entity") host.style.display = this._form.car_meter_separate ? "" : "none";
      if (key === "car_charger_entity") host.style.display = this._form.car_meter_separate ? "none" : "";
      if (key === "approve_notify") {
        const svc = Object.keys(this._hass.services?.notify || {}).filter((s) => s.startsWith("mobile_app_")).sort();
        selector = { select: { multiple: true, mode: "list", options: svc.map((s) => ({ value: s, label: this._hass.states[`notify.${s.slice(11)}`]?.attributes?.friendly_name || s.slice(11) })) } };
        if (!Array.isArray(this._form[key])) this._form[key] = this._form[key] ? [String(this._form[key])] : [];
        if (!svc.length) { host.innerHTML = `<div class="m">${esc(t.f[key][0])}: ${esc(t.f.apNoPhones)}</div>`; return; }
      }
      if (selector.custom === "batteries") { this._renderBatteries(host); return; }
      if (selector.custom === "inverters") { this._renderInverters(host); return; }
      const [label, help0] = t.f[key] || [key, ""];
      const help = help0 + (this._why[key] ? ` 🔍 ${this._why[key]}` : "");
      if (haOk) {
        const el = document.createElement("ha-selector");
        el.hass = this._hass; el.selector = selector; el.label = label; el.helper = help;
        el.value = this._form[key] === "" ? undefined : this._form[key];
        el.required = false;
        el.addEventListener("value-changed", (e) => { this._form[key] = e.detail.value ?? ""; if (key === "house_meter_separate" || key === "car_meter_separate") this._renderFields(); });
        host.appendChild(el);
      } else {
        const isBool = !!selector.boolean, isNum = !!selector.number;
        host.innerHTML = `<label>${esc(label)}</label> ${isBool ? `<input type="checkbox" ${this._form[key] ? "checked" : ""}>` : `<input type="${isNum ? "number" : "text"}" value="${esc(this._form[key])}" placeholder="${selector.entity ? "sensor.…" : ""}">`}<div class="m">${esc(help)}</div>`;
        const inp = host.querySelector("input");
        inp.addEventListener("change", () => { this._form[key] = isBool ? inp.checked : isNum ? (inp.value === "" ? "" : +inp.value) : inp.value.trim(); });
      }
      if (key === "approve_notify") {
        const b = document.createElement("div");
        b.innerHTML = `<button class="btn" type="button">${esc(t.f.apTest)}</button> <span class="m"></span>`;
        const btn = b.querySelector("button"), m = b.querySelector("span");
        btn.addEventListener("click", async () => {
          const list = this._form.approve_notify || [];
          if (!list.length) { m.textContent = t.f.apNone; return; }
          btn.disabled = true;
          try {
            const r = await this._hass.callWS({ type: "solar_forecast_free/approve_test", entry_id: this._entry.entry_id, services: list });
            m.textContent = t.f.apSent.replace("{n}", r.sent);
          } catch (e) { m.textContent = String(e.message || e); }
          btn.disabled = false;
        });
        host.appendChild(b);
      }
      const alt = (this._alt[key] || []).filter((a) => a.entity_id !== this._form[key]);
      if (alt.length) {
        const d = document.createElement("div");
        d.className = "m";
        d.innerHTML = `${t.other} ` + alt.map((a) => `<a href="#" data-alt="${esc(a.entity_id)}" title="${esc(a.why)}">${esc(this._hass.states[a.entity_id]?.attributes?.friendly_name || a.entity_id)}</a>`).join(" · ");
        d.addEventListener("click", (ev) => {
          const a = ev.target.closest("[data-alt]"); if (!a) return;
          ev.preventDefault(); this._form[key] = a.dataset.alt; this._renderFields();
        });
        host.appendChild(d);
      }
    });
  }

  _renderInverters(host) {
    const t = this._t, X = t.f.xi, haOk = this._haOk;
    if (!Array.isArray(this._form.extra_inverters)) this._form.extra_inverters = [];
    const list = this._form.extra_inverters;
    const [label, help0] = t.f.extra_inverters;
    const help = help0 + (this._why.extra_inverters ? ` 🔍 ${this._why.extra_inverters}` : "");
    host.innerHTML = `<div class="chkbox"><b>${esc(label)}</b><div class="m" style="margin:4px 0 6px">${esc(help)}</div><div class="xbl"></div><button class="btn" type="button" data-iadd>${esc(X.add)}</button></div>`;
    const box = host.querySelector(".xbl");
    const SEL = { pv: { entity: { domain: "sensor", device_class: "power" } }, energy: { entity: { domain: "sensor", device_class: "energy" } }, name: { text: {} } };
    list.forEach((item, i) => {
      const row = document.createElement("div");
      row.className = "xb";
      row.innerHTML = `<div class="xbh"><b>${esc(X.n.replace("{n}", i + 2))}</b><button class="btn" type="button">${esc(X.del)}</button></div>`;
      row.querySelector("button").addEventListener("click", () => { list.splice(i, 1); this._renderInverters(host); });
      Object.keys(SEL).forEach((k) => {
        const f = document.createElement("div");
        f.className = "fld";
        if (haOk) {
          const el = document.createElement("ha-selector");
          el.hass = this._hass; el.selector = SEL[k]; el.label = X[k]; el.required = false;
          el.value = item[k] === "" || item[k] === undefined ? undefined : item[k];
          el.addEventListener("value-changed", (e) => { item[k] = e.detail.value ?? ""; });
          f.appendChild(el);
        } else {
          f.innerHTML = `<label>${esc(X[k])}</label> <input type="text" value="${esc(item[k] ?? "")}">`;
          const inp = f.querySelector("input");
          inp.addEventListener("change", () => { item[k] = inp.value.trim(); });
        }
        row.appendChild(f);
      });
      box.appendChild(row);
    });
    host.querySelector("[data-iadd]").addEventListener("click", () => { list.push({ pv: "", energy: "", name: "" }); this._renderInverters(host); });
  }

  _renderBatteries(host) {
    const t = this._t, X = t.f.xb, haOk = this._haOk;
    if (!Array.isArray(this._form.extra_batteries)) this._form.extra_batteries = [];
    const list = this._form.extra_batteries;
    const [label, help0] = t.f.extra_batteries;
    const help = help0 + (this._why.extra_batteries ? ` 🔍 ${this._why.extra_batteries}` : "");
    host.innerHTML = `<div class="chkbox"><b>${esc(label)}</b><div class="m" style="margin:4px 0 6px">${esc(help)}</div><div class="xbl"></div><button class="btn" type="button" data-xadd>${esc(X.add)}</button>${list.length ? ` <span class="m">${esc(X.total.replace("{n}", list.length + 1))}</span>` : ""}</div>`;
    const box = host.querySelector(".xbl");
    const SEL = {
      limit: { entity: { domain: "number" } },
      soc: { entity: { domain: "sensor", device_class: "battery" } },
      power: { entity: { domain: "sensor", device_class: "power" } },
      invert: { boolean: {} },
      capacity_kwh: { number: { min: 0.5, max: 2000, step: 0.1, mode: "box", unit_of_measurement: "kWh" } },
      discharge: { entity: { domain: "number" } },
      voltage: { entity: { domain: "sensor", device_class: "voltage" } },
    };
    const NAMES = { limit: X.limit, soc: X.soc, power: X.power, invert: X.invert, capacity_kwh: X.cap, discharge: X.discharge, voltage: X.voltage };
    list.forEach((item, i) => {
      const row = document.createElement("div");
      row.className = "xb";
      row.innerHTML = `<div class="xbh"><b>${esc(X.n.replace("{n}", i + 2))}</b><button class="btn" type="button">${esc(X.del)}</button></div>`;
      row.querySelector("button").addEventListener("click", () => { list.splice(i, 1); this._renderBatteries(host); });
      Object.keys(SEL).forEach((k) => {
        const f = document.createElement("div");
        f.className = "fld";
        if (haOk) {
          const el = document.createElement("ha-selector");
          el.hass = this._hass; el.selector = SEL[k]; el.label = NAMES[k]; el.required = false;
          el.value = item[k] === "" || item[k] === undefined ? undefined : item[k];
          el.addEventListener("value-changed", (e) => { item[k] = e.detail.value ?? ""; });
          f.appendChild(el);
        } else {
          const isBool = !!SEL[k].boolean, isNum = !!SEL[k].number;
          f.innerHTML = `<label>${esc(NAMES[k])}</label> ${isBool ? `<input type="checkbox" ${item[k] ? "checked" : ""}>` : `<input type="${isNum ? "number" : "text"}" value="${esc(item[k] ?? "")}">`}`;
          const inp = f.querySelector("input");
          inp.addEventListener("change", () => { item[k] = isBool ? inp.checked : isNum ? (inp.value === "" ? "" : +inp.value) : inp.value.trim(); });
        }
        row.appendChild(f);
      });
      box.appendChild(row);
    });
    host.querySelector("[data-xadd]").addEventListener("click", () => { list.push({ limit: "", soc: "", power: "", invert: !!this._form.battery_power_invert, capacity_kwh: "", discharge: "", voltage: "" }); this._renderBatteries(host); });
  }

  _pvOf(i) { return this._wOf(i.pv, false, null); }
  _kwhOf(id) {
    const s = id ? this._hass.states[id] : undefined; if (!s) return NaN;
    let v = parseFloat(s.state); if (isNaN(v)) return NaN;
    const u = String(s.attributes.unit_of_measurement || "kWh").toLowerCase();
    return u === "wh" ? v / 1000 : u === "mwh" ? v * 1000 : v;
  }
  _updVolt($) {
    const box = $("vgt"); if (!box) return;
    const g = this._entry?.battery?.voltage, L = this._t.vg;
    if (!g) { box.style.display = "none"; return; }
    const st = this._hass.states, ent = g.volt_entities || this._entry.settings?.grid_voltage_entities || [];
    const vs = (Array.isArray(ent) ? ent : [ent]).map((e) => parseFloat(st[e]?.state)).filter((x) => !isNaN(x));
    const v = vs.length ? Math.max(...vs) : g.voltage;
    const fe = g.feed_entity && st[g.feed_entity], fw = fe ? parseFloat(fe.state) * (fe.attributes.unit_of_measurement === "kW" ? 1000 : 1) : g.feed_limit_w;
    const trip = g.trip_v, hot = v !== null && v !== undefined && v >= trip - g.margin - 1;
    if (this._vgOpen === undefined) { try { this._vgOpen = localStorage.getItem("sff_vg_open") === "1"; } catch (e) { this._vgOpen = false; } }
    const open = this._vgOpen || (!!hot && g.configured) || g.applied_w !== null && g.applied_w !== undefined;
    const sum = !g.configured ? "" : `${fmtN(v, 1)} V · ${L.modes[g.mode] || g.mode}`;
    const parts = [`<div class="vhd" id="vgHd"><b>${open ? "▾" : "▸"} ${L.title}</b><span class="m">${sum}</span></div>`];
    if (!open) {
      box.style.display = ""; box.classList.toggle("hot", false);
      const html = parts.join("");
      if (box.dataset.h !== html) { box.dataset.h = html; box.innerHTML = html; }
      return;
    }
    if (!g.configured) parts.push(`<div>${L.setup}</div>`);
    else {
      const pct = Math.max(0, Math.min(100, ((v - 220) / (trip - 220)) * 100));
      parts.push(`<div>${L.now(fmtN(v, 1), fmtN(trip, 1))}</div><div class="vb"><span style="width:${pct}%;background:${hot ? "#e24b4a" : C.pv}"></span></div>`);
      if (g.applied_w !== null && g.applied_w !== undefined) parts.push(`<div>${L.active(v, fmtN(g.applied_w / 1000, 1))}</div>`);
      else if (g.mode === "manual" && hot && g.suggested_w !== null && g.suggested_w !== undefined) parts.push(`<div>${L.would(fmtN(g.suggested_w / 1000, 1))}${this._admin ? ` <button class="btn" id="vgApply">${L.apply}</button>` : ""}</div>`);
      else if (!hot) parts.push(`<div class="m">${L.ok}</div>`);
      if (g.charge_w) parts.push(`<div>${L.charge(fmtN(g.charge_w / 1000, 1))}</div>`);
      if (!isNaN(fw)) parts.push(`<div class="m">${L.feed(fmtN(fw / 1000, 1))}</div>`);
      if ((g.risk_hours || []).length) {
        const hs = g.risk_hours.map(Number), rg = [];
        hs.forEach((h, i) => { if (i && h === hs[i - 1] + 1) rg[rg.length - 1][1] = h + 1; else rg.push([h, h + 1]); });
        parts.push(`<div class="m">${L.risk(rg.map(([a, b]) => `${String(a).padStart(2, "0")}:00–${String(b % 24).padStart(2, "0")}:00`).join(", "))}</div>`);
      }
      const tl = this._entry.settings?.voltage_trip_v ? L.manualT : g.trip_learned ? L.learned(fmtN(g.trip_learned, 1), (g.trips || []).length) : L.def;
      parts.push(`<div class="m">${tl}. ${g.k_v_per_kw ? L.rise(fmtN(g.k_v_per_kw, 2), g.samples) : L.riseNo(g.samples)}${g.avoided ? " " + L.avoided(g.avoided) : ""}</div>`);
    }
    const cv = g.curve;
    if (cv && g.configured && (cv.q_u || []).length) {
      const inv = cv.in_inverter, hasInv = Array.isArray(inv) && inv.length;
      const n = Math.max(cv.q_u.length, hasInv ? inv.length : 0);
      const cell = (p, k, d) => (p && p[k] !== undefined && p[k] !== null ? fmtN(p[k], d) : "–");
      const rows = Array.from({ length: n }, (_, i) => { const p = cv.q_u[i], x = hasInv ? inv[i] : null; return `<tr><td>${i + 1}</td><td>${cell(p, "pu_pct", 1)}</td><td>${cell(p, "qs", 3)}</td>${hasInv ? `<td class="m">${cell(x, "pu_pct", 1)}</td><td class="m">${cell(x, "qs", 3)}</td>` : ""}<td class="m">${p ? `≈ ${fmtN(p.v, 0)} V` : ""}</td></tr>`; }).join("");
      parts.push(`<details class="vcurve"${this._vcOpen ? " open" : ""}><summary>${L.curveT}</summary>
        <div class="m">${L.curveWhy}</div>
        <div>${L.curveSet(cv.q_u.length, cv.mode, fmtN(cv.min_pf, 3))}</div>
        <table><tr><th>${L.cPt}</th><th>U/Un (%)</th><th>Q/S</th>${hasInv ? `<th class="m">${L.invCol} U/Un</th><th class="m">Q/S</th>` : ""}<th></th></tr>${rows}</table>
        ${cv.readable ? `<div>${cv.inverter_mode && cv.inverter_mode !== "q_u_curve" && !/q.?u/i.test(cv.inverter_mode) ? L.modeOff(esc(cv.inverter_mode)) : cv.same ? L.sameC : L.diffC}</div>` : ""}
        <div class="m">${cv.tuned ? L.tunedT(fmtN(Math.abs(cv.kq), 2), fmtN(cv.v0_high, 1), fmtN(cv.v_full, 1), fmtN(cv.q_kvar, 2), fmtN(cv.lower_v, 1), cv.gain_kw ? fmtN(cv.gain_kw, 1) : "") + (cv.needed ? "" : " " + L.notNeeded) : L.notTuned(cv.q_samples || 0, cv.has_reactive)}</div>
        ${cv.writable || cv.readable ? (!cv.writable ? "" : `${this._admin ? `<label class="ngchk"><input type="checkbox" id="vcAuto"${cv.auto ? " checked" : ""}> ${L.autoCurve}</label>${cv.same ? "" : `<div class="acts" style="margin-top:6px"><button class="btn" id="vcWrite">${L.writeNow}</button></div>`}` : ""}${cv.same && !cv.readable ? `<div>${L.sameC}</div>` : ""}${cv.written ? `<div>${L.written(new Date(cv.written.at).toLocaleString(LOC, { dateStyle: "short", timeStyle: "short" }))}</div>` : ""}${cv.error && cv.error !== "no_entities" ? `<div class="vwarn">${L.writeErr(esc(cv.error))}</div>` : ""}`) : `<div class="vwarn">${String(cv.brand || "").startsWith("huawei_solar") ? L.curveHuawei : L.curveOther}</div>`}
        <div class="m">${L.curveNote}</div></details>`);
    }
    if (this._admin) parts.push(`<div class="vseg">${["off", "auto", "manual"].map((m) => `<button data-vmode="${m}" class="${g.mode === m ? "on" : ""}">${L.modes[m]}</button>`).join("")}</div>`);
    box.style.display = ""; box.classList.toggle("hot", !!hot && g.configured);
    const html = parts.join("");
    if (box.dataset.h !== html) {
      box.dataset.h = html; box.innerHTML = html;
      box.querySelector(".vcurve")?.addEventListener("toggle", (e) => { this._vcOpen = e.target.open; });
    }
  }

  _upd3d($) {
    const box = $("h3d"); if (!box) return;
    if (!customElements.get("huawei-solar-plus-roof-card")) { box.style.display = "none"; return; }
    const L = this._t.hsp;
    if (this._h3dOpen === undefined) { try { this._h3dOpen = localStorage.getItem("sff_h3d_open") === "1"; } catch (e) { this._h3dOpen = false; } }
    box.style.display = "";
    const key = this._h3dOpen ? "o" : "c";
    if (box.dataset.k !== key) {
      box.dataset.k = key;
      box.innerHTML = `<div class="vhd" id="h3dHd"><b>${this._h3dOpen ? "▾" : "▸"} ${L.card}</b><span class="m">${L.cardSub}</span></div><div id="h3dIn"></div>`;
      if (this._h3dOpen) {
        if (!this._roof) { this._roof = document.createElement("huawei-solar-plus-roof-card"); try { this._roof.setConfig({}); } catch (e) { /* older card */ } }
        box.querySelector("#h3dIn").appendChild(this._roof);
      }
    }
    if (this._h3dOpen && this._roof) this._roof.hass = this._hass;
  }

  _updNight($) {
    const box = $("ngt"); if (!box) return;
    const n = this._entry?.battery?.night, L = this._t.ng;
    if (!n) { box.style.display = "none"; return; }
    const hm = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" }); };
    const p = n.plan || {}, parts = [];
    if (n.running) {
      parts.push(L.running(Math.round(n.running.target_soc), Math.round(n.running.soc_start ?? 0), hm(n.running.until)));
      if (this._admin) parts.push(`<div class="acts"><button class="btn" id="ngStop">${L.stop}</button></div>`);
    } else if (n.on && p.needed) {
      parts.push(L.plan(hm(p.start), Math.round(p.target_soc), fmtN(p.export_kwh, 1)), `<div class="m">${L.why(fmtN(p.lost_before_kwh, 1), fmtN(p.lost_after_kwh, 1))}</div>`);
    } else if (!n.on && p.needed && this._admin) {
      parts.push(L.suggest(fmtN(p.lost_before_kwh, 1)));
    }
    if (this._admin && (p.needed || n.on || n.running)) parts.push(`<label class="ngchk"><input type="checkbox" id="ngOn"${n.on ? " checked" : ""}><span>${L.enable}</span></label>`);
    if (n.on && !n.method) parts.push(`<div>${L.noMethod}</div>`);
    else if (n.error) parts.push(`<div>${esc(L.err + n.error)}</div>`);
    if (!n.running && n.last && n.last.exported_kwh) parts.push(`<div class="m">${L.last(fmtN(n.last.exported_kwh, 1))}</div>`);
    box.style.display = parts.length ? "" : "none";
    const html = parts.join("");
    if (box.dataset.h !== html) { box.dataset.h = html; box.innerHTML = html; }
  }

  _orientRows(o) {
    return `<table>${(o.planes || []).map((p) => `<tr><td>${esc(p.name || "—")}</td><td>${Math.round(p.azimuth_now)}° / ${Math.round(p.tilt_now)}°</td><td>→</td><td><b>${p.azimuth}° / ${p.tilt}°</b>${p.azimuth_pm ? ` <span class="m">±${p.azimuth_pm}°</span>` : ""}</td></tr>`).join("")}</table>`;
  }
  _updOrient($) {
    const box = $("orb"); if (!box) return;
    const o = this._entry?.forecast?.orient, L = this._t.or;
    if (!o || !o.worth || o.dismissed) { box.style.display = "none"; return; }
    const key = JSON.stringify([o.at, o.dismissed]);
    box.style.display = "";
    if (box.dataset.k === key) return;
    box.dataset.k = key;
    box.innerHTML = `<b>${L.title}</b><div>${L.found(o.days.length)}</div>${this._orientRows(o)}<div class="m">${L.better(Math.round((o.improvement || 0) * 100))}</div>${this._orientExtra(o)}${this._admin ? `<div class="acts"><button class="btn" id="orApply">${L.apply}</button><button class="btn" id="orDismiss">${L.dismiss}</button></div>` : ""}`;
  }
  _orientExtra(o) {
    const L = this._t.or, out = [];
    if (o.clear_days || o.partly_clear_days) out.push(L.days((o.clear_days || []).length, (o.partly_clear_days || []).length));
    if (o.skipped_days) out.push(L.skipped(o.skipped_days));
    const t = (h) => new Date(Date.UTC(2026, 5, 15, h)).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" });
    const hs = (o.shaded_hours || []).map(Number).sort((a, b) => a - b), sh = [];
    hs.forEach((h, i) => { if (i && h === hs[i - 1] + 1) sh[sh.length - 1][1] = h + 1; else sh.push([h, h + 1]); });
    for (let i = 0; i < sh.length; i++) sh[i] = t(sh[i][0]) + "–" + t(sh[i][1]);
    if (sh.length) out.push(L.shade(sh.join(", ")));
    return out.length ? `<div class="m" style="margin-top:4px">${out.join("<br>")}</div>` : "";
  }

  _hspPlanes() {
    const d = this._hsp;
    return ((d && d.roof && d.roof.planes) || []).filter((p) => p.azimuth !== null && p.azimuth !== undefined && (p.kwp || 0) > 0);
  }

  _loadHsp(force) {
    if (!this._hass || (this._hspLoading && !force)) return;
    if (this._hsp && !force) return;
    this._hspLoading = true;
    this._hass.callWS({ type: "huawei_solar_plus/layout" })
      .then((d) => { this._hsp = d; this._hspErr = null; })
      .catch((e) => { this._hspErr = e.message || String(e); })
      .finally(() => { this._hspLoading = false; const box = this.shadowRoot && this.shadowRoot.getElementById("hspRes"); if (box) box.innerHTML = this._hspBody(); });
  }

  _hspBody() {
    const L = this._t.hsp;
    if (this._hspErr) return esc(L.err + this._hspErr);
    if (!this._hsp) return "…";
    const ps = this._hspPlanes();
    if (!ps.length) return L.none;
    const d = this._hsp, onFace = {};
    Object.values((d.layout && d.layout.panels) || {}).forEach((fid) => { onFace[fid] = (onFace[fid] || 0) + 1; });
    const count = (p) => p.count || onFace[p.id] || (d.panel_wp ? Math.round((p.kwp * 1000) / d.panel_wp) : 0);
    let b = `<table>${ps.map((p) => `<tr><td>${L.face(esc(p.name || ""), Math.round(p.azimuth), Math.round(p.tilt ?? 30), fmtN(p.kwp, 2), count(p))}</td></tr>`).join("")}</table>`;
    if (this._fc) b += `<div class="acts" style="margin-top:6px"><button class="btn" id="hspUse">${L.use}</button></div><div class="m" id="hspMsg"></div>`;
    return b;
  }

  _optHtml(o) {
    const q = o && o.optimizers, L = this._t.op;
    if (!q) return "";
    if (q.source === "huawei_solar_plus") {
      this._loadHsp();
      const H = this._t.hsp;
      return `<div style="margin-top:10px"><b>${H.title}</b><div class="m" style="margin:4px 0">${H.help}</div><div id="hspRes">${this._hspBody()}</div></div>`;
    }
    let body = "";
    if (q.error) body = esc(L.err + q.error);
    else if (q.reason === "few_clear_days") body = L.few;
    else if (q.reason) body = L.nodata;
    else {
      body = `<table>${(q.groups || []).map((g) => `<tr><td>${L.group(g.index, g.panels, g.wp, fmtN(g.kwp, 2))}</td><td><b>${g.azimuth ?? "–"}° / ${g.tilt ?? "–"}°</b>${g.azimuth_pm ? ` <span class="m">±${g.azimuth_pm}°</span>` : ""}${(g.shaded_hours || []).length ? ` <span class="m">· ${L.shade}</span>` : ""}</td></tr>`).join("")}</table>`;
      if ((q.weak || []).length) body += `<div class="m" style="margin-top:4px">${L.weak} ${q.weak.map((w) => `${esc(w.name)} (${Math.round(w.share * 100)}%)`).join(", ")}</div>`;
      if (this._fc && (q.groups || []).length) body += `<div class="acts" style="margin-top:6px"><button class="btn" id="optUse">${L.use}</button></div><div class="m" id="optMsg"></div>`;
    }
    return `<div style="margin-top:10px"><b>${L.title(q.optimizers)}</b><div style="margin-top:4px">${body}</div></div>`;
  }

  _orientText(o) {
    const L = this._t.or;
    if (!o) return L.none;
    if (o.error) return L.err + (o.error === "no_sensor" ? L.noSensor : o.error);
    const n = (o.days || []).length;
    if (o.worth) return `${L.found(n)}${this._orientRows(o)}<div class="m">${L.better(Math.round((o.improvement || 0) * 100))}</div>${this._orientExtra(o)}`;
    if (o.reason === "few_clear_days") return L.few(n);
    if (o.reason === "already_good") return L.good(n) + this._orientExtra(o);
    return L.small(n) + this._orientRows(o) + this._orientExtra(o);
  }
  async _orient(action) {
    const L = this._t.or, box = this.shadowRoot.getElementById("orRes");
    if (action === "run" && box) box.innerHTML = esc(L.running);
    try {
      const r = await this._hass.callWS({ type: "solar_forecast_free/orientation", entry_id: this._entry.entry_id, action });
      if (action === "run") { this._entry.forecast.orient = r; if (box) box.innerHTML = this._orientText(r) + (r && r.worth ? `<div class="acts" style="margin-top:6px"><button class="btn" id="orApply2">${L.apply}</button></div>` : "") + this._optHtml(r); }
      else if (action === "apply") { if (box) box.innerHTML = esc(L.applied); if (this._entry.forecast.orient) this._entry.forecast.orient.dismissed = true; }
      else if (this._entry.forecast.orient) this._entry.forecast.orient.dismissed = true;
      this._update();
    } catch (e) { if (box) box.innerHTML = esc(L.err + (e.message || e)); }
  }

  _updHouse($, invs) {
    const t = this._t, L = t.hs, b = this._entry?.battery || {}, tile = $("hsv")?.closest(".hst");
    if (!tile) return;
    let h = this._wOf(b.house_entity, false, null);
    const car = Math.max(0, this._wOf(this._E?.car, false, null) || 0);
    const total = b.house_minus_car ? h : this._wOf(b.load_entity, false, null);
    if (!isNaN(h) && b.house_minus_car) h = Math.max(0, h - car);
    tile.style.display = isNaN(h) ? "none" : "";
    $("g2").classList.toggle("none", isNaN(h) && !invs.length);
    if (isNaN(h)) return;
    $("hsv").textContent = fmtW(h);
    let pv = 0, seen = false;
    invs.forEach((i) => { const a = this._pvOf(i); if (!isNaN(a)) { pv += Math.max(a, 0); seen = true; } });
    const cov = seen && h > 0 ? Math.min(100, (pv / h) * 100) : NaN;
    $("hss").textContent = [!isNaN(cov) ? L.fromPv(Math.round(cov)) : "", car > 20 && !isNaN(total) && total > h ? L.total(fmtW(total)) : ""].filter(Boolean).join(" · ");
    $("hsb").style.width = isNaN(cov) ? "0%" : cov + "%";
    $("hsb").style.background = C.pv;
    const m = b.house_model, box = $("hsm");
    if (!box) return;
    if (!m) { box.innerHTML = ""; return; }
    const key = JSON.stringify([m.at, m.kw_now, this._lang]);
    if (box.dataset.k === key) return;
    box.dataset.k = key;
    if (m.usable && Array.isArray(m.next)) {
      const mx = Math.max(...m.next, 0.1), w = 100 / 24;
      const bars = m.next.map((v, i) => `<rect x="${(i * w + 0.4).toFixed(2)}" y="${(26 - (v / mx) * 24).toFixed(1)}" width="${(w - 0.8).toFixed(2)}" height="${((v / mx) * 24).toFixed(1)}" rx="0.6" fill="${C.pv}" opacity="${i ? 0.55 : 1}"/>`).join("");
      const p = m.mae_fixed > 0 ? Math.round((1 - m.mae_model / m.mae_fixed) * 100) : 0;
      box.innerHTML = `${L.model(fmtN(m.kw_now, 2), m.days)}<br>${L.better(p)}<svg viewBox="0 0 100 26" preserveAspectRatio="none" aria-label="${L.next}"><title>${L.next}: ${m.next.map((v) => fmtN(v, 1)).join(" · ")} kW</title>${bars}</svg>`;
    } else {
      box.textContent = `${L.fixed(fmtN(m.fixed_kw, 1))} (${m.reason === "few_days" ? L.few : m.reason === "not_better" ? L.notBetter : m.reason || ""})`;
    }
  }

  _updPv($) {
    const t = this._t, L = t.pv, row = $("pvv")?.closest(".pvt");
    if (!row) return;
    const invs = this._invs || [];
    row.style.display = invs.length ? "" : "none";
    this._updHouse($, invs);
    if (!invs.length) return;
    let w = 0, ws = false, e = 0, es = false;
    invs.forEach((i) => { const a = this._pvOf(i); if (!isNaN(a)) { w += Math.max(a, 0); ws = true; } const b = this._kwhOf(i.energy); if (!isNaN(b)) { e += b; es = true; } });
    $("pvv").textContent = ws ? fmtW(w) : "–";
    const fnow = this._wOf(this._entry?.entities?.power_now, false, null);
    $("pvs").textContent = [es ? `${L.today} ${fmtN(e, 1)} kWh` : "", !isNaN(fnow) ? `${L.fcNow} ${fmtW(fnow)}` : "", this._invKw ? L.of(fmtN(this._invKw, 1)) : ""].filter(Boolean).join(" · ");
    $("pvb").style.width = this._invKw && ws ? Math.max(0, Math.min(100, w / (this._invKw * 10))) + "%" : "0%";
    $("pvb").style.background = C.pv;
    $("pvn").textContent = invs.length > 1 ? L.more(invs.length) : "";
    // forecast sources: one under the other, the one in use marked
    const box = $("fcsrc");
    if (box) {
      const srcs = (this._entry?.forecast?.sources || []).filter((x) => x && x.today_kwh !== undefined && x.today_kwh !== null);
      const act = this._entry?.settings?.forecast_source || "internal";
      box.innerHTML = srcs.length > 1 ? srcs.map((x) => `<div class="src${x.key === act ? " on" : ""}"><span>${esc(x.name)}${x.key === act ? `<span class="tag">● ${t.srcActive}</span>` : ""}</span><b>${fmtN(+x.today_kwh, 1)} kWh</b></div>`).join("") : "";
    }
  }

  _openBats(mode) { this._bmode = mode === "inv" ? "inv" : "bat"; this._bopen = true; const d = this.shadowRoot.getElementById("bdlg"); if (d) d.style.display = ""; this._renderBats(); }
  _closeBats() { this._bopen = false; const d = this.shadowRoot.getElementById("bdlg"); if (d) d.style.display = "none"; }

  _stringsHtml() {
    const t = this._t, S = t.st, st = this._hass.states, strs = this._strs || [];
    if (!strs.length) return `<div class="strs m" style="font-size:12px;color:var(--secondary-text-color)">${S.none}</div>`;
    const fnow = this._wOf(this._entry?.entities?.power_now, false, null);
    const vals = strs.map((x) => {
      const v = parseFloat(st[x.voltage]?.state), a = parseFloat(st[x.current]?.state);
      let w = !isNaN(v) && !isNaN(a) ? v * a : NaN;
      if (x.power) { const ps = st[x.power]; const pw = parseFloat(ps?.state); if (!isNaN(pw)) w = pw * (ps.attributes.unit_of_measurement === "kW" ? 1000 : 1); }
      return { x, v, a, w };
    });
    const tot = vals.reduce((s, r) => s + (isNaN(r.w) ? 0 : r.w), 0);
    let grp = null, rows = "";
    vals.forEach((r) => {
      const g = r.x.inverter || "";
      if (g !== grp) { grp = g; rows += `<tr class="grp"><td colspan="5">${esc(g || "—")}</td></tr>`; }
      const share = r.x.share !== null && r.x.share !== undefined ? r.x.share : tot > 0 && !isNaN(r.w) ? r.w / tot : NaN;
      const est = !isNaN(fnow) && !isNaN(share) ? fnow * share : NaN;
      rows += `<tr><td data-ent="${esc(r.x.power || r.x.voltage)}" style="cursor:pointer">PV${r.x.index}<div class="m" style="font-size:11px">${isNaN(r.v) ? "" : Math.round(r.v) + " V · "}${isNaN(r.a) ? "" : fmtN(r.a, 2) + " A"}</div></td><td class="n"><b>${isNaN(r.w) ? "–" : fmtW(r.w)}</b></td><td class="n">${isNaN(share) ? "–" : Math.round(share * 100) + "%"}</td><td class="n">${isNaN(est) ? "–" : fmtW(est)}</td><td class="n">${r.x.azimuth !== null && r.x.azimuth !== undefined ? `${r.x.azimuth}° / ${r.x.tilt}°` : "–"}</td></tr>`;
    });
    return `<div class="strs"><b>${S.title}</b><table><tr><th></th><th class="n">${S.power}</th><th class="n">${S.share}</th><th class="n">${S.est}</th><th class="n">${S.orient}</th></tr>${rows}</table><div class="m" style="font-size:12px;color:var(--secondary-text-color);margin-top:6px">${S.hint}</div></div>`;
  }

  _renderInvs(host) {
    const t = this._t, L = t.pv, st = this._hass.states, invs = this._invs || [];
    const vals = invs.map((i) => ({ i, w: this._pvOf(i), e: this._kwhOf(i.energy) }));
    const tw = vals.reduce((a, v) => a + (isNaN(v.w) ? 0 : Math.max(v.w, 0)), 0);
    const te = vals.some((v) => !isNaN(v.e)) ? vals.reduce((a, v) => a + (isNaN(v.e) ? 0 : v.e), 0) : NaN;
    const cell = (k, v, id) => `<div${id ? ` data-ent="${esc(id)}"` : ""}><div class="k">${k}</div><div class="v">${v}</div></div>`;
    const card = (cls, name, sub, w, e, share, ids) => {
      const cells = [cell(L.power, isNaN(w) ? "–" : `<span style="color:${w > 20 ? C.pv : "inherit"}">${fmtW(Math.max(w, 0))}</span>`, ids.pv)];
      if (!isNaN(e)) cells.push(cell(L.yield, fmtN(e, 1) + " kWh", ids.energy));
      if (share !== null) cells.push(cell(L.share, isNaN(share) ? "–" : Math.round(share) + "%", null));
      return `<div class="bc ${cls}"><div class="bh"><b>${esc(name)}</b><span class="m">${esc(sub)}</span></div><div class="bv">${cells.join("")}</div>${share !== null && !isNaN(share) ? `<div class="bar"><span style="width:${Math.max(0, Math.min(100, share))}%;background:${C.pv}"></span></div>` : ""}${!isNaN(w) && w <= 20 ? `<div class="tl">${L.none}</div>` : ""}</div>`;
    };
    const rows = vals.map((v, n) => card("", v.i.name || L.n(n + 1), st[v.i.pv]?.attributes?.friendly_name || "", v.w, v.e, tw > 0 && !isNaN(v.w) ? (Math.max(v.w, 0) / tw) * 100 : NaN, { pv: v.i.pv, energy: v.i.energy }));
    host.innerHTML = `<div class="bhd"><b>${L.page(invs.length)}</b><button class="btn" id="bclose">✕ ${t.bl.close}</button></div><div class="bl">${invs.length > 1 ? card("tot", L.all, "", tw, te, null, {}) : ""}${rows.join("")}</div>${this._stringsHtml()}<div class="m" style="margin-top:12px;font-size:12px;color:var(--secondary-text-color)">${L.hint}</div>`;
  }

  _renderBats() {
    const host = this.shadowRoot.getElementById("bdlgin"); if (!host || !this._hass) return;
    if (this._bmode === "inv") { this._renderInvs(host); return; }
    const t = this._t, L = t.bl, st = this._hass.states, bats = this._bats || [];
    const num = (id) => { const v = parseFloat(st[id]?.state); return isNaN(v) ? NaN : v; };
    const top = this._E?.smx && !isNaN(this._v("smx")) ? this._v("smx") : 100;
    const floor = Math.max(0, ...["smn", "sbk"].map((k) => (this._E?.[k] ? this._v(k) : NaN)).filter((x) => !isNaN(x)));
    const hm = (min) => new Date(Date.now() + min * 60000).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" });
    const dur = (min) => (min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")} min`);
    const low = () => (floor > 0 ? L.reserve(Math.round(floor)) : L.empty);
    const timeLeft = (soc, w, cap) => {
      if (isNaN(w)) return L.noPow;
      if (Math.abs(w) < 20) return isNaN(soc) ? L.idle : soc >= top - 0.5 ? L.full : soc <= floor + 0.5 ? low() : L.idle;
      if (isNaN(soc)) return "";
      if (!(cap > 0)) return L.noCap;
      if (w > 0) { if (soc >= top - 0.5) return L.full; const m = Math.round(((top - soc) / 100) * cap / (w / 1000) * 60); return L.toFull(dur(m), hm(m)); }
      if (soc <= floor + 0.5) return low();
      const m = Math.round(((soc - floor) / 100) * cap / (-w / 1000) * 60); return L.toEmpty(dur(m), hm(m));
    };
    const powHtml = (w) => (isNaN(w) ? "–" : `<span style="color:${Math.abs(w) < 20 ? "inherit" : w > 0 ? C.bat : "#E8710A"}">${fmtW(w)}</span>`);
    const powSub = (w) => (isNaN(w) ? "" : Math.abs(w) < 20 ? t.idle : w > 0 ? t.charging : t.discharging);
    const socCol = (v) => (v >= 60 ? C.bat : v >= 30 ? C.pv : C.imp);
    const cell = (k, v, sub, id) => `<div${id ? ` data-ent="${esc(id)}"` : ""}><div class="k">${k}</div><div class="v">${v}</div>${sub ? `<div class="k">${sub}</div>` : ""}</div>`;
    const card = (cls, name, sub, soc, w, cap, lim, ids) => {
      const cells = [];
      if (ids.soc !== null) cells.push(cell(L.soc, isNaN(soc) ? "–" : Math.round(soc) + "%", "", ids.soc));
      if (ids.power !== null) cells.push(cell(L.power, powHtml(w), powSub(w), ids.power));
      if (cap > 0) cells.push(cell(L.cap, fmtN(cap, 1) + " kWh", "", null));
      if (!isNaN(lim)) cells.push(cell(L.limit, fmtW(lim), "", ids.limit));
      const tl = ids.power !== null ? timeLeft(soc, w, cap) : "";
      return `<div class="bc ${cls}"><div class="bh"><b>${esc(name)}</b><span class="m">${esc(sub)}</span></div><div class="bv">${cells.join("")}</div>${isNaN(soc) ? "" : `<div class="bar"><span style="width:${Math.max(0, Math.min(100, soc))}%;background:${socCol(soc)}"></span></div>`}${tl ? `<div class="tl">${L.left}: ${esc(tl)}</div>` : ""}</div>`;
    };
    const rows = bats.map((b, i) => {
      const fn = st[b.soc]?.attributes?.friendly_name || st[b.limit]?.attributes?.friendly_name || "";
      const ids = { soc: b.soc && st[b.soc] ? b.soc : null, power: b.power && st[b.power] ? b.power : null, limit: b.limit || null };
      return card("", L.n(i + 1), fn, num(b.soc), this._wOf(b.power, b.invert, b.voltage), +b.capacity_kwh || 0, this._wOf(b.limit, false, b.voltage), ids);
    });
    const capT = bats.reduce((a, b) => a + (+b.capacity_kwh || 0), 0);
    const allCap = bats.every((b) => +b.capacity_kwh > 0);
    const anyPow = bats.some((b) => b.power && st[b.power]), anySoc = bats.some((b) => b.soc && st[b.soc]);
    const total = card("tot", L.total, "", this._socAll(), this._sumAll("power", true), allCap ? capT : 0, this._sumAll("limit", false), { soc: anySoc ? "" : null, power: anyPow ? "" : null, limit: null });
    host.innerHTML = `<div class="bhd"><b>${L.title(bats.length)}</b><button class="btn" id="bclose">✕ ${L.close}</button></div><div class="bl">${total}${rows.join("")}</div><div class="m" style="margin-top:12px;font-size:12px;color:var(--secondary-text-color)">${L.hint}</div>`;
  }

  _closeSettings() { const d = this.shadowRoot.getElementById("dlg"); if (d) d.style.display = "none"; }

  async _saveSettings() {
    const t = this._t, msgEl = this.shadowRoot.getElementById("dmsg");
    msgEl.textContent = t.saving;
    const settings = {};
    Object.entries(this._form || {}).forEach(([k, v]) => { if (v !== "" && v !== null && v !== undefined) settings[k] = v; });
    if (Array.isArray(settings.extra_inverters)) settings.extra_inverters = settings.extra_inverters.filter((i) => i && i.pv).map((i) => Object.fromEntries(Object.entries(i).filter(([, v]) => v !== "" && v !== null && v !== undefined)));
    if (Array.isArray(settings.extra_batteries)) settings.extra_batteries = settings.extra_batteries.filter((b) => b && b.limit).map((b) => Object.fromEntries(Object.entries(b).filter(([, v]) => v !== "" && v !== null && v !== undefined)));
    try {
      if (this._fcDirty && this._fc?.planes) {
        const f = this._fc, fs = {};
        ["latitude", "longitude", "inverter_kw", "max_ac_kw", "losses", "temp_coeff", "albedo", "calibration_sensor", "ensemble_models", "update_minutes", "forecast_days"].forEach((k) => { fs[k] = f[k] ?? ""; });
        await this._hass.callWS({ type: "solar_forecast_free/save_forecast", entry_id: this._entry.entry_id, settings: fs, planes: f.planes });
      }
      if (!settings.charge_limit_entity) { msgEl.textContent = t.saved; setTimeout(() => { this._closeSettings(); this._info = null; this._loadInfo(); }, 4000); return; }
      await this._hass.callWS({ type: "solar_forecast_free/save_battery", entry_id: this._entry.entry_id, settings });
      msgEl.textContent = t.saved;
      setTimeout(() => { this._closeSettings(); this._info = null; this._loadInfo(); }, 4000);
    } catch (e) { msgEl.textContent = String(e.message || e); }
  }
}

class SolarForecastFreePanel extends HTMLElement {
  set hass(h) { this._hass = h; this._ensure(); this._card.hass = h; }
  set panel(p) { this._panel = p; this._ensure(); }
  set narrow(n) { this._narrow = n; this._ensure(); if (this._menu) this._menu.style.display = n ? "" : "none"; }
  _ensure() {
    if (this._card) return;
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `<style>:host{display:block;min-height:100vh;background:var(--primary-background-color)}
.top{display:flex;align-items:center;gap:8px;height:56px;padding:0 12px;background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff);font-size:20px}
.top button{background:none;border:none;color:inherit;font-size:22px;cursor:pointer;width:44px;height:44px}
.body{max-width:1000px;margin:0 auto;padding:16px}</style><div class="top"><button id="m">☰</button><span id="tt"></span></div><div class="body"></div>`;
    this._menu = root.getElementById("m");
    this._menu.addEventListener("click", () => this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })));
    this._menu.style.display = this._narrow ? "" : "none";
    this._card = document.createElement("solar-forecast-free-card");
    this._card.setConfig({ entry_id: this._panel?.config?.entry_id });
    root.querySelector(".body").appendChild(this._card);
    root.getElementById("tt").textContent = this._panel?.title || "Dynamic Battery";
  }
}

if (!customElements.get("solar-forecast-free-card")) customElements.define("solar-forecast-free-card", SolarForecastFreeCard);
if (!customElements.get("solar-forecast-free-panel")) customElements.define("solar-forecast-free-panel", SolarForecastFreePanel);
window.customCards = window.customCards || [];
if (!window.customCards.find((c) => c.type === "solar-forecast-free-card")) {
  window.customCards.push({ type: "solar-forecast-free-card", name: "Dynamic Battery – battery optimisation", description: "Forecast + battery charge optimisation" });
}
console.info(`%c SOLAR-FORECAST-FREE %c ${SFF_VERSION} `, "background:#1D9E75;color:#fff", "");
