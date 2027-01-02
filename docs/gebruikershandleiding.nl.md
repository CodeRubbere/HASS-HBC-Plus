# HBC+ v1.4 — Gebruikershandleiding

*30 december 2026* · 🇬🇧 [English version](user-guide.en.md) · [Installatiehandleiding](installatie.nl.md)

> **HBC+ installeren, bijwerken of overstappen van HBC?** Begin bij de [Installatiehandleiding](installatie.nl.md).

## Wat HBC+ is

HBC+ (Home Battery Control Plus) v1.4 stuurt tot zes thuisbatterijen aan vanuit Home Assistant en Node-RED, en laat twee batterijen één fase delen zonder de hoofdzekering van die fase te overbelasten. Met de phase guard op *Off* of *Monitor* worden de batterijen aangestuurd zonder faseregels; alleen *Enforce* past ze toe.

Naast de fasebewaking brengt HBC+ verbeteringen op drie vlakken:

- **Veiligheid** — bewaking van de hoofdzekering per fase, een strikte regel van één batterij per fase als de fasebewaking op *Enforce* faalt, een HA-automatisering die naar *Full stop* schakelt als de batterijen een fase overbelast houden (op *Enforce*; op *Monitor* alleen een melding), een HA-alarm dat ook zonder Node-RED werkt, en een heartbeat die de batterijen teruggeeft aan hun firmware als de regellus stopt of niet meer werkt, en waarschuwingen en fouten die altijd in het Node-RED-log en `sensor.hbc_health` terechtkomen.
- **Performance** — één snelle leesnode in plaats van ~43 losse reads, PID-stap en Timed-periodekeuze samengevoegd met instellingencaches, en minder Modbus-writes per tick.
- **Stabiliteit** — bugfixes (o.a. totaal-helpers die na een herstart op 0 sprongen, een prijscache die na een bronwissel oude prijzen gebruikte, het debug board), batterijwaarden die nooit NaN worden (één onbeschikbare batterij legt de andere niet meer stil), en één consistente HA-servernode in alle flowbestanden.

Daarnaast voegt het twee functies toe:

- **Charge Deadline-strategie** — laadt vóór een deadline tot een doel (vol, SoC of energiereserve), in de goedkoopste kwartieren, met optionele PV-reserve en een vervolgstrategie zodra de deadline voorbij is. Zie [Charge Deadline](#charge-deadline).
- **Grid Clock-prijzen** — de tariefbron *Grid Clock* leest all-in inkoop- en terugleverprijzen per kwartier voor je eigen leverancier uit de openbare [Grid Clock](https://gridclock.eu)-feed: geen account, token of registratie. De prijzen verversen automatisch na een wijziging van zone of leverancier. Zie [Grid Clock-feed](#grid-clock-feed).

Alle wijzigingen staan uitgewerkt in de sectie [Verbeteringen in HBC+](#verbeteringen-in-hbc) hieronder; [Nieuw in HBC+ v1.1](#nieuw-in-hbc-v11) noemt wat er sinds v1.0 veranderde.

Wat de fasebewaking toevoegt:

- **Een fasekaart.** Elke batterij (M1–M6) hoort bij L1, L2, L3 of *Own circuit* (eigen groep).
- **Eén actieve batterij per fase** (standaard). De partner op die fase wacht op 1 W idle en stopt daarna, zoals HBC+ doet met batterijen die het niet nodig heeft.
- **Twee limieten per fase.** De actieve batterij krijgt alleen de ruimte die overblijft onder zowel de hoofdzekering (net), na de huislast op die fase, als de batterijgroep die de batterijen van die fase delen (standaard 16 A ≈ 3680 W elk), elke tick opnieuw berekend uit de P1-meter.
- **Juist plafond voor planners.** Het maximale vermogen dat HBC+ aan Charge Deadline doorgeeft is de som per fase, niet de som van alle batterijen. Zo plant die genoeg laaduren.
- **Een subweergave Phase guard** in het dashboard en een onafhankelijk overbelastingsalarm in Home Assistant dat ook werkt als Node-RED stilstaat.
- **Een optionele modus *Shared headroom*** waarin beide batterijen op een fase tegelijk mogen draaien, zolang ze samen onder de zekering blijven.

Netto-effect met twee batterijen per fase (6 × Marstek Venus E, elk 5,12 kWh): de bruikbare capaciteit verdubbelt tot ongeveer 30,7 kWh, het piekvermogen blijft 7,5 kW (3 × 2500 W).

Waarom de fasebewaking zo werkt, staat in [Achtergrond en ontwerpkeuzes](#achtergrond-en-ontwerpkeuzes).

### Credits

HBC+ is een zelfstandige versie met een eigen ontwikkeling. Het is begonnen vanuit House Battery Control (HBC) v4.15.1 van **CodeBob** ([gitcodebob](https://github.com/gitcodebob/marstek-venus-rs485-node-red)), de founding father van HBC: de oorspronkelijke regellus, strategieën, het dashboard en de helpers zijn zijn werk, en alle credits voor dat fundament gaan naar hem. HBC+ heeft verder geen link meer met HBC.

Price en Charge Deadline gebruiken de macro [Cheapest Energy Hours](https://github.com/TheFes/cheapest-energy-hours) van **TheFes**.

## Architectuur

HBC+ bestaat uit drie delen: Home Assistant-packages met de instellingen en een onafhankelijk alarm, de Node-RED-regellus die de begrenzing uitvoert, en een dashboard dat per fase laat zien wat er gebeurt.

```mermaid
flowchart LR
  subgraph HA["Home Assistant"]
    M["Netmeter en batterijen<br/>P1 per fase · Marstek M1–M6"]
    P["hbc_battery.yaml<br/>instellingen · fasekaart"]:::new
    T["Template-sensoren, alarm<br/>zekeringruimte per fase · alarm 10 s"]:::new
    Q["MQTT-statussensoren<br/>actieve batterij en reden per fase"]:::new
    D["View Phase guard<br/>HBC+-dashboard"]:::new
    Q --> D
  end
  subgraph NR["Node-RED"]
    R["Read HA states (fast)"] --> B["Batteries (totals)"] --> PL["HBC+ phase planner"]:::new --> S["Strategy selection"] --> G["HBC+ phase guard"]:::new --> W["Set Batteries (Modbus)"]
    S --> ST["Strategieën<br/>Self-consumption · Charge · Sell · Schedule · Price"]
    PM["Phase monitor<br/>alleen-lezen · 5 s"]:::new
  end
  M -- leest --> R
  W -- stuurt --> M
  PM -- "MQTT hbc/phase/*" --> Q
  classDef new stroke-width:3px
```

*Dikke rand = fasebewaking.* De planner en guard draaien in *HBC+ Home Battery Start*, dus de begrenzing hangt nooit van een ander tabblad af. Het Phase monitor-tabblad rapporteert alleen; de template-sensoren en het overbelastingsalarm draaien in Home Assistant en blijven werken als Node-RED stilstaat.

## Functionaliteit

### De regellus

Bij elke update van `sensor.p1_meter_power` (met rate limit: hooguit eens per seconde, bij een stabiel netvermogen, hoge belasting en, sinds v1.4.1, tot 30 s na een time-out van een strategie eens per 3 s) draait *HBC+ Home Battery Start* één tick:

1. **Read HA states (fast)** leest alle batterijen (M1…M*n*, `input_number.house_battery_count`) en instellingen in één node uit de Home Assistant-states in de global context. Ontbreken die, dan valt het terug op de oorspronkelijke keten van current-state-nodes.
2. **Batteries (totals)** berekent totaal batterijvermogen, max laad-/ontlaadvermogen en bruikbare energie, en schrijft die naar de helpers `input_number.house_battery_total_*`. Een waarde die even onbeschikbaar is, wordt maximaal 5 min vastgehouden; ook de strategieën krijgen die waarde. Een batterij die langer geen netto SoC of vermogenslimiet heeft, wordt niet aangestuurd (R7).
3. **Update battery order** roteert de batterijprioriteit.
4. **HBC+ phase planner** (nieuw) bepaalt per fase wie mag draaien en hoeveel ruimte er is.
5. **Strategy selection** roept het strategietabblad aan dat in `input_select.house_battery_strategy` staat. Dat geeft `msg.solutions` terug: één `{id, mode, power}` per batterij.
6. **HBC+ phase guard** (nieuw) controleert de solutions nog één keer.
7. **Write limiter → Set Batteries** schrijft per batterij eerst vermogen, dan modus, alleen als een waarde veranderde (awaited writes, 60 s keep-alive op de modus). Elke solution wordt eerst gecontroleerd: de modus moet stop, charge of discharge zijn en het vermogen een getal tussen 0 en max, anders *stop*; een batterij met RS485 uit krijgt geen writes (R6, R7).
8. **HBC+ heartbeat** publiceert de tijd naar MQTT `hbc/heartbeat`, hooguit eens per minuut en alleen na een goede cyclus: de strategie kwam zonder fout terug en minstens één batterij is zonder fout beschreven. Stopt die, dan geeft Home Assistant de batterijen terug aan hun firmware (zie F4, R5 en R6).

Naast de lus publiceert *HBC+ health* de waarschuwingen en fouten van de laatste 10 minuten naar `hbc/health` → `sensor.hbc_health` (R8).

### Guard-modi

`input_select.house_battery_phase_guard_mode` bepaalt of de faseregels iets doen.

| Modus | Wat HBC+ doet | Gebruik het voor |
| --- | --- | --- |
| Off | Planner en guard laten elk bericht ongemoeid door: geen faseregels, en geen *Full stop* of melding bij een fase-overbelasting. | Eén batterij per fase, of om HBC+ uit te sluiten bij debuggen |
| Monitor (standaard) | Berekent en publiceert wat het *zou* doen; de nodestatus toont `would: …`. Verandert niets: een fase-overbelasting geeft alleen een melding, geen *Full stop*. | In bedrijf nemen; de koppeling testen voordat batterijen een fase delen |
| Enforce | Past de faseregels toe in de planner, de strategieën, de guard en de master switch. Een fase die de batterijen overbelast houden, schakelt naar *Full stop* (R10). | Normaal gebruik met twee batterijen op een fase |

Elke gewijzigde node is getest tegen het origineel met dezelfde invoer: Off en Monitor geven identieke uitvoer.

### Faseregels (Enforce)

1. **Fasekaart.** Elke batterij heeft een fase uit `input_select.marstek_mN_phase`: L1, L2, L3 of *Own circuit* (nooit gedeeld, geen faseregel).
2. **Eén actieve batterij per gedeelde fase.** De andere krijgen het idle-setpoint van 1 W (relais blijft in) en stoppen na de normale idle-tijd. Dit is hetzelfde soft-stop-pad dat HBC+ gebruikt voor batterijen die het niet nodig heeft.
3. **Ruimte per fase.** Huisnetto op een fase = P1-fasevermogen min batterijvermogen op die fase (import positief). Laadruimte = min(hoofdzekering − marge − huisnetto, batterijgroep − marge); ontlaadruimte = min(hoofdzekering − marge + huisnetto, batterijgroep − marge). De hoofdzekering draagt huis en batterijen samen; de batterijgroep alleen de batterijen. Beide ruimtes zijn ook begrensd op het eigen maximum van de batterij en worden elke tick opnieuw berekend. Een batterij met *Eigen automaat* aan (v1.4) heeft de waarde van haar eigen automaat − marge in plaats van de ruimte van de batterijgroep; zie [Shared headroom](#shared-headroom-optie).
4. **Selectie.** Kandidaten zijn de batterijen op die fase met RS485 `enable`, verse waarden, en SoC boven het minimum (ontladen) of onder het maximum (laden).
   - *SoC balance* (standaard): ontladen uit de volste, laden in de leegste. De huidige batterij blijft actief tot het SoC-verschil de wisseldelta (5 %) bereikt **en** hij de minimale verblijftijd (15 min) heeft gedraaid. Bij een richtingswissel mag direct opnieuw gekozen worden.
   - *Fixed order*: laagste M-nummer eerst, de partner alleen als reserve.
   - *Rotate daily*: de primaire batterij wisselt om middernacht.
5. **Break-before-make-overdracht.** De oude batterij gaat eerst naar idle; de nieuwe wordt pas vrijgegeven als de oude onder 100 W meet. Ontbreekt de teruglezing van de oude batterij of is die verouderd, dan blijft de partner geblokkeerd: een Marstek die Modbus kwijt is, kan nog zijn laatste opdracht uitvoeren.
6. **Laatste controle.** Vlak voor het schrijven corrigeert de guard elke fase met meer dan één actieve batterij of een setpoint boven de zekeringruimte, en logt dat. Dit vangt ook toekomstige strategieën op die de regels negeren.

Voorbeeld: met hoofdzekering en batterijgroep allebei op 3680 W en 1800 W huislast op L1 mag de actieve L1-batterij laden met 3680 − 200 − 1800 = 1680 W; met 3000 W PV-teruglevering op L1 mag hij maar 480 W ontladen. Met een hoofdzekering van 7360 W laat dezelfde 1800 W nog 5360 W onder de hoofdzekering over, dus beslist de batterijgroep: 3680 − 200 = 3480 W.

### Shared headroom (optie)

Met `input_select.house_battery_phase_sharing` = *Shared headroom* mogen beide batterijen op een fase tegelijk draaien, zolang ze samen binnen de zekeringruimte blijven. Regels 1, 3 en 6 blijven; regels 2 en 5 worden vervangen door:

- **Vulvolgorde** volgt de selectieregel: de eerste batterij krijgt min(eigen max, ruimte), de partner krijgt wat over is, tot zijn eigen max.
- **Minimaal aandeel:** de partner start pas als er minstens 300 W over is en stopt weer onder 100 W.
- **Onbekend telt als bezig:** een batterij met een verouderde teruglezing telt mee met zijn laatste setpoint.

**Eigen automaat** (*Nieuw in v1.4*, `input_boolean.marstek_mN_separate_breaker`, standaard uit). Zet dit aan voor een batterij met een eigen automaat in de meterkast, op dezelfde fase als een andere batterij. Eronder verschijnt dan het veld *Waarde automaat* (`input_number.marstek_mN_breaker_w`): vul ampère × 230 in (10 A → 2300 W, 16 A → 3680 W, 20 A → 4600 W). HBC+ houdt de batterij onder die waarde min de marge. Bij 0, de standaard, gebruikt het de waarde van *Batterijgroep*. De batterijen met de schakelaar uit delen nog steeds de batterijgroep. De hoofdzekering blijft alle batterijen op de fase plus het huis tellen. Voorbeeld: twee batterijen van 2500 W op L1, elk op een eigen automaat van 16 A, achter een hoofdzekering van 3 × 25 A. Delen ze één automaat, dan krijgen ze 2500 + 980 W; met de schakelaar aan voor allebei 2500 + 2500 W, zolang het huis die ruimte overlaat onder 5750 - 200 W. Bij 1800 W huislast is het 2500 + 1250 W. Kies *Shared headroom* om deze batterijen tegelijk te laten draaien: met één batterij per fase draait er toch maar één, maar de waarde van de automaat begrenst die nog steeds. De waarde werkt alleen met de fasebewaking op *Enforce*. Is de automaat kleiner dan het maximale vermogen van de batterij, verlaag dan ook *Max. laadvermogen* en *Max. ontlaadvermogen*: staat HBC+ stil, dan draait de batterij op haar eigen firmware, en die kent de automaat niet. Andere verbruikers op die automaat worden niet gemeten.

Typische winst: 2500 + 1000 W laden op een fase zonder huislast. De fallback als HBC+ stilstaat geeft nog steeds maar één batterij per fase terug aan de firmware.

### Wat er per strategie verandert

| Tabblad | HBC+-wijziging (alleen Enforce) |
| --- | --- |
| Home Battery Start | Nieuwe *phase planner* en *phase guard*; *Batteries (totals)* telt max vermogen per fase |
| Self-consumption | *Load distribution* soft-stopt standby-batterijen en begrenst elke fase op zijn zekeringruimte; anti-windup gebruikt de begrensde capaciteit |
| Charge, Sell | *Max power solution* laat alleen de actieve batterij per fase draaien, op min(eigen max, zekeringruimte); de partner staat idle op 1 W |
| Master Switch | Bij teruggave aan de firmware krijgt alleen het laagste M-nummer op een gedeelde fase RS485 *disable*; de partner blijft RS485 *enable* + forcible *stop* |
| Charge Deadline | Logica ongewijzigd; plant met het max vermogen per fase uit *Batteries (totals)* |
| Partials, Schedule, Price (prijsophaling: zie hieronder), Full stop, PID presets, Oscillation Guard, Strategy arbiter | Geen wijziging; wat ze uitvoeren gaat via Self-consumption of Max power, die de regels toepassen |
| Phase monitor | **Nieuw**, alleen-lezen: publiceert `hbc/phase/*` voor het dashboard elke 5 s (opnieuw bij wijziging, anders hooguit elke 30 s) |

### Gedeelde prijsophaling

De sectie *API call to Data Source* van *HBC+ Strategy Price* is een link-call-subroutine, zodat elke flow de actuele prijslijst kan ophalen zonder eigen kopie van de databronlogica. Binnen het Price-tabblad roept *Cache check* hem aan bij een cache miss; de prijzen komen terug en gaan door naar *Determine strategy*, net als bij een cache hit.

Gebruik hem vanuit een andere flow met een **link call**-node: kies *Dynamic Fetch from Data Source* en stel een timeout van minstens 30 s in. De eerste node van de sectie, *Prepare request*, vult aan wat de aanroeper weglaat.

| msg-property | In / uit | Betekenis |
| --- | --- | --- |
| `dynamic.data_source` | in, optioneel | Prijsbron; standaard = `input_select.house_battery_strategy_dynamic_data_source` |
| `dynamic_use_cache` | in, optioneel | `true` = geef de gecachte prijzen van het Price-tabblad terug als ze nog geldig zijn (zelfde regel als *Cache check*: na 13:00 moeten ze morgen dekken), anders ophalen |
| `dynamic` | uit | `{data_source, data_all: {list, list_marked, average, min, max, start, …}, no_data?}` |
| `dynamic_from_cache` | uit | `true` als de cache antwoordde |
| `dynamic.stale` | uit | `true` als de bron faalde en de laatste geldige prijzen van die bron terugkwamen |
| `target` | in, optioneel | Alleen voor een link call met een dynamisch doel: `"Dynamic Fetch from Data Source"` |

- Bron *None*, of een bron die Node-RED niet kan lezen, komt direct terug met `dynamic.no_data = true` en een lege lijst, zodat de aanroeper nooit op de timeout wacht.
- Een geslaagde ophaling vanuit elke aanroeper ververst ook de cache van het Price-tabblad.
- De rest van het bericht van de aanroeper komt ongewijzigd terug (`msg.template` wordt gebruikt en verwijderd).
- Levert een ophaling geen prijzen, dan komt de laatste geldige lijst van dezelfde bron terug met `dynamic.stale = true` zolang die het huidige interval nog dekt, anders `dynamic.no_data = true` (zie R3).
- Een fout binnen de sectie (bijvoorbeeld de template-render terwijl HA niet verbonden is, of een macrofout) wordt opgevangen door *Catch fetch errors* en afgehandeld als een ophaling zonder prijzen, zodat de aanroeper direct antwoord krijgt in plaats van een timeout. De node *Fetch error* logt de fout als waarschuwing en toont hem in zijn status.

#### Gebruik vanuit je eigen flow

De repo heeft een kant-en-klaar voorbeeld: `node-red/examples/price-fetch-example.json`. Importeer het (*Import → select a file to import → Import*), deploy, en klik op de knop van *Every 15 min*; de debug-zijbalk toont de actuele prijs.

Zelf bouwen:

1. **Trigger.** Een inject-node, bijvoorbeeld elke 15 minuten.
2. **Verzoek.** Een function- of change-node. Begin met een nieuwe `msg.dynamic` (`msg.dynamic = {}`): de sectie leest een bestaande `msg.dynamic` als verzoek en vervangt hem door het antwoord. Zet `msg.dynamic.data_source` alleen voor een andere bron dan die van het Price-tabblad, en `msg.dynamic_use_cache = true` om de prijzen van het Price-tabblad te hergebruiken in plaats van opnieuw op te halen.
3. **Link call** met een timeout van 30 s, op een van twee manieren:
   - *Statisch:* kies *Dynamic Fetch from Data Source* in de lijst van de node. Kies hem opnieuw na een herimport van het Price-tabblad met nieuwe node-id's.
   - *Dynamisch:* zet het linktype op *Dynamic target* en zet `msg.target = "Dynamic Fetch from Data Source"` in het verzoek. Dit blijft werken na een herimport. Gebruik het niet op een bericht dat HBC+ ook voor de aansturing gebruikt (binnen een strategietabblad), want daar noemt `msg.target` de strategie.
4. **Lees het antwoord** in de volgende node. Controleer eerst `msg.dynamic.no_data`: dan is de lijst leeg. Met `msg.dynamic.stale` is de lijst de laatste geldige van die bron, bewaard zolang de bron faalt.

Velden van `msg.dynamic.data_all`:

| Veld | Betekenis |
| --- | --- |
| `list` | Eén prijs per interval in ct/kWh, vanaf `start` |
| `sell`, `market` | Per interval, in dezelfde volgorde: de terugleverprijs (gelijk aan `list` zonder aparte terugleverprijzen) en de kale marktprijs (v1.3; alleen Grid Clock, anders `null`) |
| `start` | Begintijd van het eerste interval |
| `hours` | Aantal uren dat de lijst dekt |
| `datapoints` | Aantal intervallen in `list` |
| `average`, `weighted_average`, `min`, `max` | In ct/kWh, naar beneden afgerond op hele centen |

Een interval duurt `hours × 60 / datapoints` minuten (15 bij kwartierprijzen). De prijs van nu is:

```js
const a = msg.dynamic.data_all;
const slotMs = (a.hours / a.datapoints) * 3600000;
const priceNow = a.list[Math.floor((Date.now() - new Date(a.start).getTime()) / slotMs)]; // ct/kWh
```

### Effect op planners

Omdat *Batteries (totals)* het effectieve maximum in de bestaande helpers schrijft, hebben Charge Deadline en de PID-anti-windup geen codewijziging nodig.

| Waarde | 3 batterijen (nu) | 6 batterijen, geen faseregel | 6 batterijen, Enforce |
| --- | --- | --- | --- |
| `house_battery_total_max_charge_power` | 7500 W | 15000 W | 7500 W |
| Bruikbare energie | ~15,4 kWh | ~30,7 kWh | ~30,7 kWh |
| Uren om 0→100 % te laden op max | ~2 u | ~2 u (maar zekering springt) | ~4 u |

De plannerwaarde volgt de zekeringruimte. Op *Enforce* trekt *Batteries (totals)* de gemiddelde huislast per fase (exponentieel gemiddelde over ongeveer 15 minuten) af van de zekeringruimte, rondt af op 100 W en past de waarde alleen aan als die 250 W of meer verschuift. Een warmtepomp die een half uur draait verlaagt de plannerwaarde; een waterkoker van een paar seconden niet. Voorbeeld: met een uur lang 2 kW huislast op L1 zakt het laadplafond naar ongeveer 6200 W in plaats van 7500 W, zodat Charge Deadline extra goedkope kwartieren boekt. Stopt de last, dan is de waarde binnen ongeveer 15 minuten terug.

### Strategie-aanvragen vanuit eigen flows en Home Assistant

Andere flows, automatiseringen en projecten (een PV-begrenzer, een laadpaal) kunnen via de *Strategy arbiter* tijdelijk een strategie vasthouden. Voor de installatie heb je dit niet nodig.

**Eigen flows** kunnen een strategie aanvragen via de *Strategy arbiter*: een link call naar *Strategy request* met `msg.arbiter = {requester, action: 'hold' | 'release', strategy, reason}`. Geef de aanvrager een prioriteit in de node *Arbitrate*; de Battery Oscillation Guard heeft 100, de zelftest (`selftest`) 90, de batterijkalibratie (`calibration`) 40, en elke andere naam voor de aanvrager krijgt 50, en bij gelijke prioriteit wint de hold die het eerst kwam. Een handmatige keuze wint altijd en wordt de nieuwe basis.

**Vanuit Home Assistant.** *Nieuw in v1.3.* Automatiseringen en andere projecten (een PV-begrenzer, een laadpaal) kunnen zonder Node-RED een strategie vasthouden:

```yaml
- action: script.hbc_strategy_hold
  data:
    requester: hpvc
    strategy: Charge PV
    reason: Negatieve terugleverprijs
    timeout_min: 60
  response_variable: result
- action: script.hbc_strategy_release
  data:
    requester: hpvc
```

De scripts vuren de HA-gebeurtenis `hbc_arbiter_request`; de groep *Requests from Home Assistant* in het tabblad Strategy arbiter controleert die en antwoordt met `hbc_arbiter_result`, dat het script teruggeeft (`ok`, `result`). Regels: `requester` is 1–32 tekens a–z, 0–9 of _ (`guard` en `manual` zijn gereserveerd; via MQTT ook `selftest` en `calibration`, en de strategie *Self-test* wordt geweigerd); `strategy` moet een optie van de strategiekeuze zijn; elke hold vervalt na `timeout_min` (standaard 120, maximaal 1440), zodat een gecrashte automatisering nooit eindeloos een strategie vasthoudt. Aanvragen vanuit HA krijgen prioriteit 50. Draait HBC+ niet (`binary_sensor.hbc_heartbeat_stale` aan), dan stopt het script met een fout in plaats van stil te falen.

**Via MQTT.** Sinds v1.3.2 standaard uit: zet eerst *MQTT-aanvragen toestaan* aan op de subweergave *Koppelingen* (`input_boolean.hbc_allow_mqtt_requests`); tot dan wordt elke aanvraag geweigerd, met een antwoord dat dat zegt. Publiceer dezelfde aanvraag als JSON op `hbc/arbiter/request` (niet retained), bijvoorbeeld `{"requester": "hpvc", "action": "hold", "strategy": "Charge PV", "reason": "Negatieve terugleverprijs", "timeout_min": 60}`. Elk antwoord van de arbiter verschijnt op `hbc/arbiter/result`. De client heeft schrijfrecht op `hbc/arbiter/request` nodig, en wie dat heeft, kan de batterijen aansturen: geef het alleen aan een client die je vertrouwt (zie *Je installatie beveiligen* voor een ACL-voorbeeld).

**Welke holds actief zijn.** `sensor.hbc_strategy_holds` telt de actieve holds; de attributen tonen je eigen keuze (`base`) en elke hold met aanvrager, strategie, actief en vervaltijd. Zolang een hold actief is, toont het Overzicht *Held by* onder de strategiekeuze.

### Ingebouwde veiligheid

- **Fail-safe op Enforce.** Planner, guard en totalen draaien in try/catch. Op *Off* en *Monitor* geeft een fout het bericht ongewijzigd door. Op *Enforce* past *Set Batteries* dan de strikte regel toe: per gedeelde fase draait alleen het laagste M-nummer, hooguit batterijgroep − marge (R9).
- **Geen afhankelijkheid van andere tabbladen** in de regellus: planner en guard zitten in *Home Battery Start*. Het Phase monitor-tabblad uitschakelen verandert niets.
- **Onafhankelijke alarmen.** `binary_sensor.hbc_phase_limit_exceeded` gaat aan als het netvermogen op een fase 10 s boven de hoofdzekering ligt; `binary_sensor.hbc_phase_circuit_limit_exceeded` als de batterijen op één automaat 10 s meer trekken dan zijn limiet. Beide zijn puur Home Assistant en werken ook als Node-RED stilstaat. Zijn de batterijen meeveroorzaker, dan schakelt HA naar *Full stop* (R10); sinds v1.3.2 bepalen `binary_sensor.hbc_phase_l1_battery_overload` … `l3` dat per fase.
- **Een heartbeat die *werkt* betekent.** De heartbeat volgt alleen op een goede regelcyclus (R6). Raakt hij verouderd, dan zet Home Assistant elke batterij die het aan de firmware teruggeeft eerst stil, en wacht de Master Switch-flow op een verse heartbeat voordat hij RS485 weer aanzet (R5).
- **Geen P1-gegevens, geen vermogen (v1.3.2).** Zonder P1-gegevens gedurende 30 s, of met een waarde die 2 minuten niet verandert, zet *P1 watchdog* op het Start-tabblad elke batterij stil tot P1 terug is. Na 5 minuten volgt de heartbeat-fallback.
- **Geen NaN richting de batterijen.** Eén onbeschikbare batterijwaarde verspreidt zich niet meer naar de andere batterijen, en *Set Batteries* controleert elk setpoint voordat het geschreven wordt (R7).
- **Fouten zijn zichtbaar.** Waarschuwingen en fouten komen altijd in het Node-RED-log en in `sensor.hbc_health`, ook met *Insights mode* uit; HA meldt het als fouten blijven komen (R8).
- **Wijzigingen worden gemeld.** Elke wijziging van een veiligheidsinstelling van de fasebewaking geeft een melding die noemt wie hem deed (S2). Hoe je de Node-RED-editor, MQTT en het dashboard afschermt: zie *Je installatie beveiligen*.

### Meldingen

Alle HBC+-meldingen gaan via `script.hbc_notify` (`packages/hbc_plus/hbc_control.yaml`). Waar ze heen gaan, stel je in op de subweergave *Koppelingen*, onder *Meldingen*, bij *Meldingsdoelen* (bijv. `notify.mobile_app_<telefoon>`; meerdere met komma's gescheiden; leeg = `notify.notify`; een notify-entiteit zoals `notify.<telefoon>` werkt ook sinds v1.3.2); *Stuur een testmelding* controleert het. Een typfout in de naam geeft geen melding, alleen een fout in het HA-log. Deze zeven plekken sturen een melding:

| Waar | Stuurt een melding als |
| --- | --- |
| Node-RED, *HBC+ Battery Oscillation Guard v1.4.2*, node *Notify phone* | De batterijen slingeren en op *Full stop* worden gehouden |
| `packages/hbc_plus/hbc_control.yaml`, automatisering *hand batteries back to firmware when the HBC heartbeat is stale* | De regellus stopte of niet meer werkte, en de batterijen teruggingen naar hun firmware |
| `packages/hbc_plus/hbc_control.yaml`, automatisering *alert when the control loop keeps logging errors* | HBC+ 5 minuten lang 3 of meer fouten in 10 minuten logde |
| `packages/hbc_plus/hbc_control.yaml`, automatisering *alert when the tariff source delivers no prices* | De tariefbron 30 minuten geen geldige prijzen leverde |
| `packages/hbc_plus/hbc_battery.yaml`, automatisering *notify when a phase guard safety setting changes* | Iemand of iets de guard-modus, sharing, een zekeringlimiet, de marge of de fasekaart wijzigde |
| `packages/hbc_plus/hbc_battery.yaml`, automatisering *Full stop when a phase stays overloaded by the batteries* | Een fase 10 s overbelast bleef met de batterijen als meeveroorzaker, en HBC+ naar *Full stop* schakelde (op *Monitor*: wat hij gedaan zou hebben, zonder iets te veranderen) |
| `packages/hbc_plus/hbc_battery.yaml`, script *HBC+: run the setup self-test* | De zelftest klaar is, met de uitslag |

## Strategieën en instellingen

Deze sectie legt uit wat elke strategie doet en met welke instellingen je hem stuurt. De ⓘ-links in het dashboard wijzen hierheen.

### Mastermodus

`input_select.marstek_master_battery_mode` bepaalt wie de Marsteks aanstuurt. HBC+ stuurt de batterijen alleen in **Full control**. Op het dashboard is dit de rij *Controller* op het Overzicht: **HBC+** zet *Full control*, **Batterij** *Marstek control* en **Handmatig** *Manual control*; de laatste twee vragen om bevestiging. De badge *Controller* op elke weergave laat zien wie de batterijen aanstuurt (`sensor.hbc_controller_shown`): *HBC+*, *Battery* (de Marstek-firmware, Marstek control) of *Manual* (de Marstek-firmware, Manual control). Bij control mode *External* blijft hij *HBC+*, omdat HBC+ de batterijen nog steeds aanstuurt; de badge *Control mode* noemt dan de externe controller, *Helios* of *Batterijplan* (zie [Aangestuurd door Batterijplan](#aangestuurd-door-batterijplan)). Kan die controller niet sturen (niet geïnstalleerd, *Live* van Batterijplan uit, of geen HELIOS-plan), dan stoppen de batterijen (*Full stop*) en zegt het dashboard onder *External* waarom (*Batterijplan is niet geïnstalleerd* of *Batterijplan stuurt niet* met een rode rand om de knop, *Geen actieve HELIOS-flow in Node-RED*, of *HELIOS heeft geen plan · batterijen stoppen*).

| Mastermodus | RS485-besturing | Wie stuurt |
| --- | --- | --- |
| Full control | enable | HBC+ (forcible charge / discharge) |
| Marstek control | disable | De Marstek-firmware, in de werkmodus die je in de Marstek-app koos |
| Manual control | disable | De Marstek-firmware, handmatige modus |

### Een strategie kiezen

Kies de strategie in `input_select.house_battery_strategy`. De *Strategy arbiter* is de enige die die helper schrijft: de Battery Oscillation Guard, en eigen flows (bijvoorbeeld een PV-limiter), kunnen tijdelijk een andere strategie vasthouden en geven je keuze daarna terug (zie *Installatie*, stap 3).

**Op het dashboard** kies je in twee stappen (`packages/hbc_plus/hbc_dashboard.yaml`). **Control mode** (`input_select.hbc_control_mode`) zegt wie beslist: *Manual* (je kiest zelf een modus), *Schedule* (= Timed), *Price* (= strategie `Dynamic`) of *External* (een controller van buiten beslist). Bij *External* kies je daaronder de controller (`input_select.hbc_external_controller`): **HELIOS** (= Helios) of **Batterijplan** (= strategie `Dynamic`, waarbij HBC+ *Live* van Batterijplan aanzet; zie [Aangestuurd door Batterijplan](#aangestuurd-door-batterijplan)). De gekozen controller staat ook rechts van de kop *Control mode* (v1.4). Bij *Manual* zeggen de modustegels wat de batterijen doen (`input_select.hbc_manual_mode`): *Self-consumption*, *Solar only* (Charge PV), *Zero import*, *Standby* (Standby / peak shave), *Charge*, *Charge deadline* (Charge Deadline), *Sell* of *Stop* (Full stop). Het dashboard schrijft de bijbehorende strategie naar `input_select.house_battery_strategy` als jouw eigen keuze, en volgt die als de strategie ergens anders verandert (de app, een automatisering, een ouder dashboard). Een hold (kalibratie, zelftest, Oscillation Guard, eigen scripts), de EV-stoptrigger, de prijsbewaking of een fase-overbelasting verandert control mode en modus niet: het Overzicht toont het als *Override* tot het voorbij is. De badge **Strategy** toont wat er nu draait, in dezelfde woorden (`sensor.hbc_control_state`; bij Schedule of Price de strategie van het huidige tijdvak). Bij *Full control* staat dezelfde naam ook rechts van de kop *Strategie* (v1.4).

| Strategie | Wat het doet |
| --- | --- |
| Self-consumption | Houdt het netvermogen op 0 W door te laden uit PV-overschot en te ontladen naar het huisverbruik (PID-regeling) |
| Charge PV | Self-consumption zonder ontladen: laadt alleen uit PV-overschot |
| Zero import | Self-consumption zonder laden: ontlaadt om de netafname op 0 W te houden |
| Standby / peak shave | Batterijen staan stil (geen relaisklikken); met peak shaving aan grijpen ze toch in boven de netgrenzen |
| Charge | Laadt van het net tot een doel, en schakelt dan over |
| Sell | Ontlaadt naar het net tot een doel, en schakelt dan over |
| Charge Deadline | Laadt tot een doel vóór een deadline, in de goedkoopste kwartieren |
| Schedule (`Timed`) | Een andere strategie per tijdvak (A t/m E) |
| Price (`Dynamic`) | Een andere strategie voor goedkope, dure en normale prijsperiodes |
| Full stop | Alle batterijen op stop, 0 W; het relais gaat open, dus geen sluimerverbruik |
| Self-test | Alleen voor de zelftest bij installatie (zie [Zelftest bij installatie](#zelftest-bij-installatie)); het dashboard biedt hem niet aan. Handmatig gekozen zet hij elke batterij stil, net als *Full stop* |
| Helios | Voert het plan van de HELIOS Optimizer uit: het HBC+-tabblad *HBC+ Strategy Helios* (onderdeel van HBC+ sinds v1.3) leest de substrategie en het vermogen die HELIOS schrijft (`input_select.helios_optimizer_hbc_sub_strategy`, `input_number.helios_optimizer_hbc_net_power`) en draait die HBC+-strategie; *Charge* en *Sell* draaien op het vermogen dat HELIOS had gepland (vermogenssetpoint). Zonder bruikbaar HELIOS-plan (`binary_sensor.hbc_helios_plan_ok` uit: HELIOS Optimizer niet geïnstalleerd, geen of een onbekende substrategie, of meer dan 45 minuten niets geschreven) draait het *Full stop*, en de badge *Controller* zegt *HBC+*. Op het dashboard is het control mode *External* met *HELIOS* gekozen: het HELIOS-plan (de HBC+-substrategie per kwartier, uit `input_number.helios_optimizer_energy_plan`) heeft dan een eigen grafiek bij *External*, onder *Prijsmarkeringen die HELIOS gebruikt*; in Dashboard mode toont de grafiek onder *Prijzen* ook dat plan zolang die controller aan staat; anders toont hij de eigen markering van HBC+. De knop *HELIOS* toont de versie van de HELIOS Optimizer |

**EV-stoptrigger.** Zet het entity-id van een "EV laadt"-sensor of -boolean in `input_text.house_battery_strategy_ev_sensor_entity_id`. Zolang die `on` is of zegt dat de auto laadt (`charging`, `true`, `1` en dergelijke, hoofdletters maken niet uit, sinds v1.3.2), draait HBC+ de strategie uit `input_select.house_battery_strategy_ev_stop_trigger_strategy` (*Full stop* of *Standby / peak shave*), zodat de batterijen niet in de auto ontladen. Heeft de sensor even geen waarde, dan blijft een actieve trigger 5 minuten aan. Een status die HBC+ niet kent, telt als niet laden: het EV-vak op de subweergave Koppelingen en de installatiecontrole waarschuwen dan (attribuut `source_status` van `sensor.ev_is_charging`).

### Self-consumption en PID-afstelling

Self-consumption is de PID-regelaar van HBC+, en de meeste andere strategieën laten hem het eigenlijke werk doen. Elke tick neemt hij het verschil tussen netvermogen en doel (standaard 0 W), negeert verschillen onder 15 W, en berekent een batterijvermogen uit drie termen:

- **P (Kp)** reageert op het verschil van nu;
- **I (Ki)** werkt het verschil weg dat over tijd blijft staan;
- **D (Kd)** dempt snelle veranderingen.

*Load distribution* verdeelt dat vermogen daarna over de batterijen in volgorde van prioriteit, elk tot zijn eigen maximum. Bijna vol wordt het laden beperkt tot 1500 W vanaf 95 % en 1000 W vanaf 99 %.

Afstellen gaat het makkelijkst met een preset in `input_select.house_battery_control_pid_presets`:

| Preset | Kp | Ki | Kd | Ingangsdemping | Uitgangsdemping | Wanneer |
| --- | --- | --- | --- | --- | --- | --- |
| Very safe | 0.1 | 0.1 | 0 | 0 % | 10 % | Een systeem dat met elke andere preset gaat slingeren |
| Safe | 0.3 | 0.3 | 0.1 | 20 % | 0 % | Goed startpunt voor de meesten |
| Regular | 0.3 | 0.4 | 0.8 | 50 % | 10 % | Snellere reactie; vraagt een stabiele meter |
| Custom | — | — | — | — | — | Je eigen waarden in de PID-helpers |

Begin met *Safe*. Slingert het netvermogen heen en weer rond 0 W, dan is de regeling te scherp: ga een preset omlaag, of verlaag Kp en Ki. Komt het na een belastingsstap traag terug naar 0 W, dan is hij te zacht: ga een preset omhoog. Verander één ding tegelijk en kijk een paar minuten. De *Battery Oscillation Guard* zet de batterijen stil als ze toch gaan slingeren.

Andere instellingen (demping op de subweergave PID Control, hysterese op de subweergave Batteries):

- **Hysterese** (`input_number.house_battery_control_hysteresis_in_w`, 0–200 W): de PID-uitgang moet dit voorbij voordat de batterijen wisselen tussen laden en ontladen.
- **Fout- en uitgangsdemping** (`…_error_signal_dampening`, `…_pid_output_dampening`, 0–90 %): voortschrijdende gemiddelden op in- en uitgang; meer demping is rustiger maar trager.

### Charge en Sell

**Charge** laadt van het net tot het doel in `input_select.house_battery_strategy_charge_goal` bereikt is:

| Doel | Bereikt als |
| --- | --- |
| batteries are full | Elke batterij op zijn maximale SoC staat |
| state of charge | De netto SoC `input_number.house_battery_strategy_charge_target_soc` bereikt |
| energy reserve | De bruikbare energie `input_number.house_battery_strategy_charge_target_energy` bereikt |
| solar forecast | De bruikbare energie het maximum min het verwachte PV-overschot van vandaag bereikt (de verwachting min `input_number.house_battery_solar_reserved_for_house`) |

**Sell** ontlaadt naar het net tot `input_select.house_battery_strategy_sell_goal` bereikt is: *batteries are empty*, *state of charge* (`…_sell_target_soc`) of *energy reserve* (`…_sell_target_energy`).

**SoC is netto SoC (v1.3).** Elk SoC-veld van Charge, Sell en Charge Deadline gebruikt de netto schaal: 0 % bij de ontlaadgrens van elke batterij (de reserve die hij houdt), 100 % bij zijn laadgrens. *Netto SoC* is wat er na aftrek van die reserve overblijft, net als netto loon; *bruto SoC* is de laadtoestand zoals de batterij hem zelf meldt (de batterijkaarten op het Overzicht tonen standaard bruto SoC). Het is de bruikbare energie gedeeld door de maximale bruikbare energie (`sensor.hbc_battery_fleet_usable_soc`), hetzelfde percentage als op de batterijkaarten en bij *Resterende batterij-energie*. *Sell until SoC* 0 % ontlaadt de batterijen dus tot hun ontlaadgrens; *Charge until SoC* 100 % laadt ze tot hun laadgrens. Kom je van v1.2, waar deze velden de bruto SoC van de batterijen waren: controleer je waarden (met een ontlaadgrens van 11 % is een oude 50 % nu ongeveer 44 % bruikbaar).

Is het doel bereikt, dan draait de strategie bij *Then switch to* (Nederlands dashboard: *Daarna overschakelen naar*) (`…_charge_goal_reached` / `…_sell_goal_reached`, standaard *Charge PV*). Op het Overzicht staan deze instellingen in de derde kolom (badge *Strategieën*): ze verschijnen bij control mode *Schedule* of *Price*, of bij *Manual* met die modus gekozen. Hetzelfde geldt voor Charge Deadline.

**Marge op het laaddoel** (*Nieuw in v1.4.1*). Charge stopt op het doel en begint pas opnieuw als de bruikbare energie van alle batterijen samen 3 % van hun maximum onder het doel zit (bij 10 kWh dus 0,3 kWh). Zo blijven de batterijen niet rond het doel wisselen tussen laden en ontladen als *Then switch to* op *Self-consumption* of *Zero import* staat. Er wordt weer tot het volle doel geladen bij een nieuw laadblok (Charge draaide minstens een minuut niet), na een herstart van Node-RED, en als je een ander doel kiest of het doel verhoogt. Bij *solar forecast* kan het doel bij elk nieuw plan iets verschuiven; een hoger doel telt daar pas als de batterijen er meer dan de marge onder zitten.

**Stoppen als het doel is bereikt** (*Nieuw in v1.4*, `input_boolean.house_battery_strategy_charge_stop_at_goal` / `…_sell_stop_at_goal`, standaard uit). Charge en Sell blijven na het doel gekozen: zakken de batterijen meer dan de marge onder het doel van Charge, of komen ze boven dat van Sell, dan beginnen ze opnieuw. Met de schakelaar aan wordt de strategie bij *Then switch to* je eigen keuze zodra het doel 30 seconden bereikt is met gegevens van elke batterij, dus Charge of Sell start pas weer als je het zelf kiest. Kies je het terwijl het doel al bereikt is, dan schakelt HBC+ na dezelfde 30 seconden over. De schakelaar werkt alleen, en is alleen te zien, bij control mode *Manual*: Price, Schedule en externe regelaars starten Charge en Sell zelf. Zolang een batterij geen gegevens geeft, of iets een strategie vasthoudt (kalibratie, Oscillation Guard), wacht HBC+.

**Vermogen.** Zonder netgrens laadt of ontlaadt elke batterij op zijn maximum. Staat peak shaving voor afname (Charge) of teruglevering (Sell) aan, dan regelt HBC+ in plaats daarvan op die netgrens (zie [Geavanceerde instellingen](#geavanceerde-instellingen); de grenzen staan op de subweergave Peak shaving). Op *Enforce* draait per gedeelde fase alleen de actieve batterij, binnen de zekeringruimte van die fase.

**Vermogenssetpoint (v1.3).** Een flow die *Charge* of *Sell* zelf aanroept, kan om een totaalvermogen vragen in plaats van het maximum, bijvoorbeeld een HELIOS-flow die het vermogen uitvoert dat Helios plande. Hij zet `msg.power_setpoint = { for: "Sell", w: 800, by: "Helios" }` (`for` is *Charge* of *Sell*, `w` het totaal in W, `by` staat alleen in het log). *Max power solution* geeft dan elke draaiende batterij hetzelfde deel van zijn eigen maximum, zodat het totaal `w` is, nooit meer dan het maximum en minstens 1 W per batterij; de faseregels gelden zoals hierboven. Staat peak shaving aan, dan telt de netgrens nog steeds: bij *Sell* blijft de teruglevering (setpoint min huisverbruik) binnen de terugleveringsgrens, bij *Charge* blijft de afname (huisverbruik plus setpoint) binnen de afnamegrens. Het setpoint geldt alleen voor de strategie in `for`, dus de strategie na het bereiken van het doel neemt het nooit over. *Charge* negeert het zolang de prijsbewaking op *On* staat en de inkoopprijs onder nul ligt, en laadt dan op maximum. Zonder `msg.power_setpoint` verandert er niets. *Charge* of *Sell* kiezen op het dashboard zet er nooit een.

**Zonneverwachting.** Voor het doel *solar forecast* zet je de entity-id's van je verwachtingssensoren (kWh vandaag en kWh morgen, bijvoorbeeld van Forecast.Solar of Solcast) in `input_text.house_battery_strategy_solar_forecast_entity_id` en `…_solar_forecast_tomorrow_entity_id`. Zet `input_number.house_battery_solar_reserved_for_house` op wat het huis op een gewone dag zelf van de PV gebruikt.

### Charge Deadline

Laadt tot een doel vóór een deadline (`input_datetime.house_battery_deadline_start` / `_end`). Het doel staat in `input_select.house_battery_deadline_goal`: *batteries are full*, *state of charge* (netto SoC, zie [Charge en Sell](#charge-en-sell)) of *energy reserve*. Draait Price Charge Deadline in zijn goedkope periodes, dan is het venster de goedkope uren: van het eerste goedkope blok van de dag tot het eind van het laatste. Een goedkoop blok dat over middernacht loopt, blijft één blok (23:00–03:00), zodat Charge Deadline over de hele nacht doseert in plaats van vóór middernacht klaar te willen zijn. HBC+ vult *Laden vanaf* en *Klaar om* dan zelf met die tijden en het dashboard verbergt beide velden. Hetzelfde geldt voor Schedule: staat een tijdvak op Charge deadline, dan nemen de velden zijn *Van* en *Tot* over (het tijdvak dat nu draait, anders het volgende van vandaag, anders het eerste van de dag). Een tijdvak dat over middernacht loopt (23:00–06:00), is één slot tot de volgende ochtend, zodat Charge Deadline over het hele tijdvak doseert in plaats van vóór middernacht klaar te willen zijn. Automatisering *HBC+ Charge Deadline: window follows Price or Schedule*. Het kiest bij voorkeur de goedkoopste kwartieren uit de prijslijst van de strategie Price, en doseert het vermogen naar prijs (`input_number.house_battery_deadline_price_ratio`: hoeveel harder het goedkoopste kwartier laadt dan het duurste dat het gebruikt). Het rekent ook op verwachte PV als `input_boolean.house_battery_deadline_reserve_pv` aan staat, en houdt het doel vast tot de deadline als `…_hold_after_target` aan staat. Na de deadline draait de strategie bij *Afterwards* (Nederlands dashboard: *Daarna*) (`input_select.house_battery_deadline_reached`). De planning wordt elke tick opnieuw berekend uit de resterende energie en tijd. Het heeft een werkende prijsbron nodig (zie *Price*).

### Batterijkalibratie

*Nieuw in v1.3.* In de winter haalt een batterij soms wekenlang zijn laadgrens niet, en dan wijkt de laadstand die het BMS meldt steeds verder af. Is een batterij *Calibrate after* dagen (standaard 14) niet vol geweest, dan laadt HBC+ hem één keer tot 100 % (`packages/hbc_plus/hbc_battery.yaml`, subweergave *Batterijen*):

1. **15:05**, zodra de prijzen van morgen er zijn: welke batterijen zijn aan de beurt? Op *Notify* krijg je alleen een melding.
2. **Eerst de zon.** Op *Auto*: dekt het voorspelde PV-overschot van morgen (`sensor.solar_forecast_surplus_tomorrow`) de ontbrekende energie, dan plant HBC+ niets; een zonnige dag kalibreert vanzelf.
3. **Plannen.** Anders kiest HBC+ het goedkoopste blok tussen 00:00 en *Full by* (standaard 07:00), lang genoeg om de ontbrekende energie te laden op 60 % van het laadvermogen. Je krijgt een melding met het blok.
4. **Laden.** Bij het begin van het blok bewaart HBC+ de Charge Deadline-instellingen en de laadgrenzen, zet hij de laadgrens van elke betrokken batterij op 100 %, zet hij het Charge Deadline-venster op het blok met doel *batteries are full*, en houdt hij via de Strategy arbiter *Charge Deadline* vast (aanvrager `calibration`, prioriteit 40).
5. **Afronden.** Staat elke betrokken batterij 5 minuten op 99 % of meer, is het blok 15 minuten voorbij, kies je zelf een andere strategie, of is HA herstart: dan wordt de hold vrijgegeven, gaan de instellingen en laadgrenzen terug en krijg je een melding.
6. **Opgeven.** Na drie nachten zonder succes stopt de kalibratie voor die batterijen, met een melding. Hij begint opnieuw zodra de batterij vol is geweest.

**Nu kalibreren.** De knop *Start* achter *Nu kalibreren*, onder *Instellingen batterijkalibratie* op de subweergave *Batterijen* (verborgen zolang *Mode* op *Off* staat; `script.hbc_calibration_now`) start meteen een kalibratie in plaats van op de nacht te wachten: elke batterij die aan de beurt is, en anders de batterij die het langst niet vol is geweest. Hij laadt van het net tegen de prijzen van vandaag, dus de knop vraagt eerst om bevestiging. Hij plant een blok vanaf nu (minstens een uur, de tijd die de ontbrekende energie nodig heeft op 60 % van het laadvermogen, en uiterlijk tot 23:50), en daarna nemen de gewone stappen 4 tot 6 het over. Hij vervangt een kalibratie die voor vannacht gepland stond, en start niet als *Mode* op *Off* staat, er al een kalibratie loopt, HBC+ de batterijen niet aanstuurt of het na 23:20 is. Vanuit een automatisering kun je zelf de batterijen meegeven: `batteries: [2]`.

Charge Deadline houdt zijn venster binnen de huidige dag, dus een kalibratie loopt altijd tussen 00:00 en *Full by*. *Full stop*, een handmatige keuze en de EV-stoptrigger winnen altijd; fase- en prijsbewaking blijven werken. De status staat in `sensor.hbc_calibration_status`; het aantal dagen sinds vol per batterij in de attributen van `sensor.hbc_calibration_due`. Op de subweergave *Batterijen* begint *Batterijkalibratie* met een statusvak: groen *Geen kalibratie nodig* (met de volgende batterij en wanneer), blauw *M2 kalibreert vannacht* (met het blok) of *wacht op de zon*, amber *M2 wordt gekalibreerd* of *kalibratie nodig*, rood *kalibratie opgegeven*. Daaronder per batterij een balk van de dagen sinds hij vol was tegen *Calibrate after* (groen, amber in de laatste 3 dagen, rood met **due** zodra hij aan de beurt is), met het aantal resterende dagen. De regel *Instellingen* toont de huidige instellingen op één regel (*Auto · na 14 dagen · vol om 07:00*, attribuut `settings` van `sensor.hbc_calibration_due`) en klapt *Mode*, *Calibrate after* en *Full by* uit.

### Besparing en rendement

*Nieuw in v1.3* (`packages/hbc_plus/hbc_savings.yaml`, subweergave *Besparing*). Elk kwartier rekent HBC+ twee rekeningen uit, met de inkoop- en terugleverprijs van dat kwartier: wat je energie kostte **met** de batterijen, en wat hij **zonder** had gekost. Het verschil is je besparing.

Op de subweergave *Besparing* toont één kaart de besparing van vandaag, deze maand en dit jaar naast elkaar, groen als de batterijen geld bespaarden en rood (met een min) als ze meer kostten, met de twee rekeningen van vandaag eronder en, met Grid Clock, de gemiddelde prijs van de energie in de batterijen. Je opent de subweergave met de tegel *Besparing* onder *Instellingen & details* op het Overzicht. Tik op de grijze regel *Hoe de besparing wordt geteld* onder de kop *Besparing* voor deze uitleg en het aantal overgeslagen kwartieren van vandaag; *Besparing per dag* en *Geladen per maand* hebben elk ook zo'n regel met een korte uitleg. De grafiek *Laatste 30 dagen* toont een groene staaf per dag die bespaarde en een rode staaf per dag die geld kostte, met het netto totaal van de 30 dagen in de kop. *Geladen per maand* toont de opgeslagen zon en het laden van het net van deze maand in de kop van de grafiek, en de laatste 12 maanden als staven.

- **Met:** netafname × inkoopprijs − teruglevering × terugleverprijs.
- **Zonder:** hetzelfde, maar voor de netenergie die je zonder batterijen had gehad: (afname − teruglevering) − (laden − ontladen). Verlies in de batterijen telt vanzelf mee.
- **Opgeslagen PV** is energie die werd geladen terwijl het huis anders had teruggeleverd; de rest is **van het net geladen**. In kWh per maand.
- De terugleverprijs komt uit de Grid Clock-feed. Elke andere tariefbron, en een Grid Clock-leverancier zonder terugleverprijs, geeft er geen; de besparing waardeert een teruggeleverde kWh dan tegen de inkoopprijs.
- Vaste kosten (vastrecht, netbeheer per maand, heffingskorting) tellen niet mee: die zijn met en zonder batterijen gelijk. Een kwartier met een gat (HA langer dan 20 minuten uit, geen prijs) wordt overgeslagen en geteld in `quarters_missing`.

De energie komt uit `sensor.p1_meter_power` en `sensor.marstek_mN_battery_power` (per batterij gesplitst, zodat de ene batterij die laadt en de andere die ontlaadt niet tegen elkaar wegvallen), geteld door vier `integration`-sensoren. Dag, maand en jaar komen uit utility meters.

**Gemiddelde prijs van de opgeslagen energie** (`sensor.hbc_battery_energy_price`, nieuw in v1.4, alleen met *Tariefbron* **Grid Clock**). Wat een kWh in de batterijen je heeft gekost, in ct/kWh. **Waar:** tik op het Overzicht op de tegel *Besparing* onder *Instellingen & details*; de regel *In de batterijen* staat in de eerste kaart, onder de twee rekeningen van vandaag. In *Dashboard mode* toont de tegel *Resterende batterij-energie* op het Overzicht hem ook, bijvoorbeeld *Charging (7.36 kWh · 54% · 11.0 ct/kWh)*, zolang er bruikbare energie in de batterijen zit. Hij verschijnt op het eerste hele kwartier (:00, :15, :30 of :45) na een herstart met `hbc_savings.yaml` van v1.4, zodra er prijzen zijn. Elk kwartier wordt de geladen energie gemengd met wat er al was opgeslagen: (opgeslagen × gemiddelde + van het net × inkoopprijs) / (opgeslagen + rendement × geladen). Ontladen verandert het gemiddelde niet. Energie van het net telt tegen de inkoopprijs en PV tegen 0 ct, dus je ziet wat je hebt betaald. De regel toont ook hoeveel van de opgeslagen energie zon is, in kWh en als percentage (`sensor.hbc_battery_solar_energy`, attribuut `share`); dat wordt op dezelfde manier berekend, en wat wordt ontladen heeft dezelfde mix als wat blijft. De verliezen zijn meegeteld (het gemeten rendement, 85 % zolang dat *unknown* is), dus je kunt het gemiddelde vergelijken met de prijs van nu: een opgeslagen kWh gebruiken loont als de inkoopprijs hoger is dan het gemiddelde plus je slijtagekosten. Voorbeeld: 2,4 kWh van het net voor 20,5 ct plus 3 kWh zon wordt, bij 85 % rendement, 4,95 kWh voor 10,0 ct, waarvan 2,55 kWh (52 %) zon. HBC+ weet niet waar de energie vandaan kwam die vóór het eerste kwartier al was opgeslagen en begint daarom met de gemiddelde inkoopprijs van de prijslijst, zonder zon. Een overgeslagen kwartier laat het gemiddelde zoals het was. Met een andere tariefbron zijn beide sensoren niet beschikbaar en is de regel verborgen; terug op Grid Clock beginnen ze opnieuw. Alleen informatie: HBC+ stuurt er niet op.

**Rendement.** Eén keer per dag (00:05) bewaart HBC+ de energietellers van de batterijen en de opgeslagen energie. Over 7 dagen: (energie eruit + verschil in opgeslagen energie) / energie erin, gemeten aan de AC-kant van de batterij. Er zijn 8 dagelijkse metings nodig, dus na de installatie (of na een lange onderbreking van HA) blijft de waarde de eerste 7 dagen *unknown*; het statusvak onder *Batterijrendement* op de subweergave *Batterijen* (tot en met v1.3 op *Besparing*) toont hoeveel metings er zijn (met een balk) en de datum waarop de eerste waarde komt. Een herstart van Home Assistant zet de telling niet terug: de metings staan in `sensor.hbc_round_trip_efficiency_snapshots` en worden hersteld. Is er minder dan 5 kWh geladen, dan blijft de waarde *unknown*; boven 100 % of onder 50 % wijst een waarschuwing op de tekens van de vermogenssensoren.

**Rendement per batterij** (v1.3.2). De kaart van elke batterij op de subweergave *Batterijen* toont haar rendement en de energie erin en eruit over dezelfde 7 dagen; het statusvak toont het totaal van alle batterijen. De meting start bij de eerste 00:05 na het installeren of bijwerken (tot dan zegt de kaart *meting start om 00:05*); de eerste waarde komt 6 dagen later, en de kaart toont die datum. *Te weinig gebruikt*: minder dan 5 kWh geladen in die tijd. ⚠️: de batterij zit 5 punten of meer onder de andere batterijen samen, of de waarde ligt boven 100 % of onder 50 % (controleer dan de vermogenssensoren). Met twee of meer batterijen zegt het statusvak welke batterij het is en waarom. Een batterij die vooral stilstaat scoort ook lager, omdat haar eigen verbruik zwaarder telt. Na het vervangen van een batterij komt de waarde terug zodra de oude metingen weg zijn (een week). Het is alleen informatie: HBC+ past de volgorde of het vermogen van de batterijen er niet op aan.

**Voorgesteld minimaal prijsverschil.** Een laad-/ontlaadcyclus loont als de dure prijs min de goedkope prijs minstens (1 − rendement) × dure prijs + slijtagekosten is. HBC+ vult het gemiddelde in van de kwartieren die Price als *high* markeert (of het duurste kwart van de lijst) en `input_number.house_battery_wear_cost` (standaard 0), naar boven afgerond op hele centen. Het voorstel wordt nooit automatisch toegepast: *Overnemen* achter *Voorgesteld minimaal prijsverschil* op de subweergave *Batterijen* zet *Minimaal prijsverschil*; de regel verschijnt alleen als er een voorstel is dat afwijkt van je instelling. *Slijtagekosten* staat in dezelfde kaart.

**Price gebruikt gemeten rendement** (`input_boolean.house_battery_dynamic_use_efficiency`, standaard uit). Price koppelt normaal een goedkoop en een duur kwartier als het prijsverschil minstens zo groot is als het *Minimaal prijsverschil*. Met deze schakelaar aan haalt hij eerst de verliezen eraf: een paar telt als rendement × dure prijs − goedkope prijs minstens het *Minimaal prijsverschil* is, en dat betekent dan de winst die je per kWh na verliezen wilt. Het verlies groeit met het prijsniveau: bij hetzelfde verschil van 15 ct levert een paar van 10/25 ct bij 85 % rendement nog 11,25 ct per kWh op, een paar van 30/45 ct maar 8,25 ct. *Grid cycle profit today* toont dan ook het resultaat na verliezen. Omdat het verlies al meetelt, is de voorgestelde spread dan alleen de slijtagekosten. Zolang het rendement nog *unknown* is, of met de schakelaar uit, koppelt Price precies zoals in v1.2. Zet hem aan als het rendement een week of twee data heeft.

### Schedule

Draait een andere strategie per tijdvak. Tijdvak A staat altijd aan; B t/m E zet je één voor één aan (`input_boolean.house_battery_strategy_timed_has_period_b` … `_e`). Elk tijdvak heeft een start, een einde (`input_datetime.house_battery_strategy_timed_period_a1` / `_a2` …) en een strategie (`input_select.house_battery_strategy_timed_strat_a` …). Het eerste ingeschakelde tijdvak waar de huidige tijd in valt, wint; een tijdvak met een einde vóór de start loopt door over middernacht. Buiten alle tijdvakken draait de basisstrategie (`…_timed_strat_0`). Het actieve tijdvak staat in `input_text.house_battery_strategy_timed_period_selected`. Op het dashboard: control mode *Schedule* op het Overzicht. In Home Assistant heet deze strategie nog steeds `Timed` (*House Battery Strategy*), zodat automatiseringen blijven werken.

### Price

Kiest een strategie op basis van de energieprijzen van vandaag en morgen. Op het dashboard: control mode *Price* op het Overzicht. In Home Assistant heet deze strategie nog steeds `Dynamic` (*House Battery Strategy*), zodat automatiseringen en Batterijplan blijven werken; vóór v1.3 heette hij overal *Dynamic*.

**Instellen.**

1. Installeer de macro [Cheapest Energy Hours](https://github.com/TheFes/cheapest-energy-hours) (Marketplace).
2. Installeer een prijsintegratie en kies die bij **Tariff data source** (`input_select.house_battery_strategy_dynamic_data_source`).
3. Heb je meer dan één prijsintegratie, leg de sensor dan vast in `input_text.house_battery_strategy_dynamic_price_sensor` (zie R4).
4. Controleer de prijsgrafiek onder *Pricing* op het Overzicht.

**Hoe het beslist.** Per dag koppelt HBC+ de goedkoopste en de duurste intervallen, van de uitersten naar binnen. Een paar telt alleen mee als het prijsverschil minstens zo groot is als het **Minimaal prijsverschil** (`input_number.house_battery_strategy_dynamic_threshold_delta`, in ct). Zet die zo dat hij je laad-/ontlaadverliezen dekt. **Cheapest hours** en **Expensive hours** begrenzen het aantal gemarkeerde uren per dag (0 = geen grens). Het huidige interval bepaalt dan de strategie:

| Interval | Strategie (helper) | Keuzes |
| --- | --- | --- |
| Goedkoop | `…_dynamic_cheapest` | Charge, Charge PV, Charge Deadline, Standby / peak shave |
| Duur | `…_dynamic_expensive` | Self-consumption, Sell, Zero import, Standby / peak shave |
| Normaal | `…_dynamic_default` (*Regular period*) | Charge PV, Self-consumption, Zero import, Standby / peak shave, Full stop |

*Charge PV* in deze keuzelijsten is dezelfde strategie als *Solar only* elders op het dashboard: laden met zonne-overschot, nooit ontladen. Wil je dat de batterijen in de normale periode alleen zonne-overschot opslaan, kies dan *Charge PV*. Bij *Standby / peak shave* gaat dat overschot naar het net.

**Hoeveel goedkope uren?** *Max. # goedkope uren* (`input_number.house_battery_strategy_dynamic_cheapest_hrs`) staat standaard op 0, geen grens. Price laadt dan ook in uren die maar matig goedkoop zijn, en dat bespaart vaak minder. Zijn je batterijen op *Max. charge power* binnen 2 tot 3 uur vol, dan is 3 een goede waarde om mee te beginnen. Laden ze langzamer, begin dan met ongeveer het aantal uren dat een volle lading duurt. Met zonnepanelen kan het minder zijn.

In een simulatie bespaarde 3 uur in plaats van geen grens ongeveer € 40 tot € 100 per jaar extra. Zie dat als een indicatie, niet als een belofte: er is gerekend met Nederlandse uurprijzen van december 2025 tot december 2026, nagebootst huisverbruik (3.500 kWh per jaar) en nagebootste zon, en *Self-consumption* in zowel de normale als de dure periodes.

| Batterijen (vol in ongeveer 2 uur) | Besparing per jaar, geen grens | Besparing per jaar, 3 uur |
| --- | --- | --- |
| 5 kWh, zonder zon | € 80 | € 120 |
| 10 kWh, zonder zon | € 81 | € 180 |
| 5 kWh, met zon | € 125 | € 193 |
| 10 kWh, met zon | € 104 | € 195 |

Een te lage grens kost geld. Met 10 kWh, zonder zon en maar 1,25 kW laadvermogen (een volle lading duurt dan bijna 9 uur) bespaarde 3 uur € 75 en geen grens € 139. Met *Sell* in de dure periodes maakte de grens weinig uit (ongeveer € 6 per jaar). Jouw prijzen, verbruik en batterijen zijn anders, dus vergelijk na een wijziging de resultaten in de subweergave *Besparing*.

**Extra kwartieren toevoegen indien nodig** (*Nieuw in v1.4*, `input_boolean.house_battery_dynamic_add_regular`, standaard uit, onder *Goedkope periodes*). HBC+ zet elk kwartier op volgorde van prijs, dus tussen goedkope kwartieren kan een gewoon kwartier vallen dat bijna evenveel kost. Met de schakelaar aan laadt Price ook in zulke kwartieren, maar alleen als de goedkope kwartieren de batterijen niet vol krijgen.

- **Genoeg of niet.** HBC+ vergelijkt de energie die nog nodig is voor het doel van *Charge* met wat de komende goedkope kwartieren, tot het volgende dure, kunnen laden. Een kwartier laadt op *Max. charge power* (inclusief fasebewaking) of, met *Peak shaving bij afname* aan, op de afnamegrens min het verwachte huisverbruik, met aftrek van laadverlies. Bij *Quarter budget* telt het CAPTAR-doel. Zijn de goedkope kwartieren genoeg, dan komt er niets bij.
- **Welke kwartieren.** Eerst de goedkoopste, en niet meer dan nodig. De prijs beslist: een gewoon kwartier tussen twee goedkope telt mee als het hoogstens 1 ct/kWh meer kost dan het duurste van die twee, hoe lang het gat ook is. Kwartieren tussen twee goedkope met een duur kwartier ertussen tellen niet mee.
- **Goedkope kwartieren blijven.** Er valt er geen weg; toegevoegde kwartieren komen boven op *Max. # goedkope uren*.
- **Definitief zodra het kwartier begint.** Alles wordt elk kwartier opnieuw berekend met de echte batterijstand. Een kwartier dat begonnen is, blijft staan.

Voorbeeld: de afnamegrens is 2500 W en het huis gebruikt 300 W, dus een kwartier laadt ongeveer 0,5 kWh. Tien goedkope kwartieren laden 5,1 kWh. Is er nog 5,4 kWh nodig, dan komt er één gewoon kwartier bij; bij 4,8 kWh geen.

Toegevoegde kwartieren zijn lichtgroen in de prijsgrafiek, en het statusvak van *Price* zegt hoeveel er zijn toegevoegd en hoeveel de goedkope kwartieren tekortkomen. Ze hebben `joined: true` in het attribuut `marks` van `sensor.hbc_energy_prices_data`; het attribuut `regular_added` bevat de berekening. Het wordt niet gebruikt bij een andere goedkope strategie dan *Charge*, bij prijzen per uur, zolang Batterijplan stuurt, of als de verbruiksvoorspelling al goedkope kwartieren liet vallen. Het verwachte huisverbruik komt uit het geleerde profiel (zie [Voorspelling huisverbruik](#voorspelling-huisverbruik)); zolang dat er niet is, gebruikt HBC+ een gemiddelde van het huidige verbruik.

**Energie bewaren voor dure uren** (*Nieuw in v1.4*, `input_boolean.house_battery_dynamic_save_energy`, standaard uit, onder *Dure periodes*). Met *Self-consumption* als *Regular period* kunnen de batterijen leeg zijn voordat de duurste uren beginnen. Met deze schakelaar aan houdt HBC+ achter wat het huis naar verwachting in de duurdere uren gebruikt, en gebruikt het daarvoor alleen wat er overblijft.

- **Hoeveel.** Voor elk komend kwartier telt HBC+ het verwachte verbruik op (zie [Voorspelling huisverbruik](#voorspelling-huisverbruik)) van de latere kwartieren die minstens 1 ct/kWh meer kosten, plus *Margin*. Daar gaat af wat goedkope kwartieren met *Charge* en het verwachte zonne-overschot vóór die tijd opleveren.
- **Tijdens het bewaren.** *Self-consumption* wordt *Solar only* en *Zero import* wordt *Standby*. Bij *Solar only* laadt de zon de batterijen nog, en peak shaving bij afname kan ze nog gebruiken.
- **Sell.** Verkopen gebeurt alleen als er na een heel kwartier verkopen genoeg overblijft voor het huis in uren die meer kosten dan de terugleverprijs nu. Anders leveren de batterijen aan het huis, of bewaren ze.
- **Zon.** Het zonne-overschot van vandaag en morgen is je zonvoorspelling min *Est. daily PV consumption* (`sensor.solar_forecast_surplus_today`, `sensor.solar_forecast_surplus_tomorrow`). Heb je zonnepanelen? Stel dan eerst beide voorspellingen in. Zonder die voorspellingen telt HBC+ geen zon mee en bewaart het soms energie die de zon had aangevuld, wat op zonnige dagen geld kan kosten.
- **Elk kwartier opnieuw.** De berekening gebruikt de echte batterijstand en verandert de strategie hoogstens één keer per kwartier, tenzij je een instelling wijzigt.

Het begint zodra de verbruiksvoorspelling 7 werkdagen en 4 weekenddagen heeft geleerd; *Price gebruikt verbruiksvoorspelling* mag uit blijven. Het doet niets zolang Batterijplan stuurt, of buiten control mode *Price*. Het statusvak van *Price* toont hoeveel het bewaart en tot wanneer, of waarom het niet wordt gebruikt. Kwartieren die iets anders draaien dan hun prijsklasse hebben `save` in het attribuut `marks` van `sensor.hbc_energy_prices_data`; het attribuut `save_energy` bevat de berekening.

De prijzen worden ververst om middernacht, om 13:15 en 15:00, na een bronwissel, en tot de prijzen van morgen binnen zijn. Valt de bron uit, dan houdt Price de laatste geldige prijzen aan of valt terug op *Regular period* (zie R3). Andere flows kunnen dezelfde prijzen ophalen via de link call (zie *Gedeelde prijsophaling*).

### Energieoverzicht

*Nieuw in v1.4.2.* De weergave *Energieoverzicht* laat zien waar je energie vandaan komt en waar die heen gaat, in drie grafieken: het vermogen op een dag, de laatste 30 dagen en de laatste 12 maanden. **Waar:** de tegel *Energieoverzicht* onder *Instellingen & details* op het Overzicht.

Je leest alle drie de grafieken op dezelfde manier:

| Kant | Totalen, van links naar rechts |
| --- | --- |
| Boven de nullijn: energie erin | *Afname van het net* (blauw), *Batterijen ontladen* (groen), zon (geel), *Zon thuis gebruikt* (geel, alleen een totaal) |
| Onder de nullijn: energie eruit | *Teruglevering* (lichtblauw), *Batterijen laden* (lichtgroen), *Zon teruggeleverd* (lichtgeel, alleen een totaal), *Thuisverbruik* (paars) |

- **Totalen.** De totalen in kWh van de dag, de 30 dagen of de 12 maanden staan boven en onder de grafiek, aan de kant waar ze bij horen.
- **Waarden.** Wijs de grafiek aan of tik erop voor de waarden. De pop-up begint met de dag en tijd, de dag of de maand.
- **Waar ging je zonnestroom heen?** *Zon thuis gebruikt* is wat het huis direct gebruikte, *Zon teruggeleverd* is wat naar het net ging. De rest ging naar de batterijen. Het huis telt eerst, daarna de batterijen. *Zon thuis gebruikt* is een deel van het zontotaal ernaast, dus tel die twee niet bij elkaar op.
- **Zon teruggeleverd** is het deel van je zonproductie dat naar het net ging. Het is een deel van *Teruglevering*, dus tel die twee niet bij elkaar op; het heeft geen eigen kleur in de grafiek. Ontladen de batterijen terwijl je teruglevert, dan telt de teruglevering eerst als energie uit de batterijen.
- **Sensor voor zonnevermogen.** Voor zon is je sensor voor zonnevermogen nodig (*Installatie*, stap 3). Zonder die sensor blijft zon leeg en ontbreekt in *Thuisverbruik* de zon die je direct gebruikte; de weergave zegt dat dan.

**Vermogen op een dag, in W** loopt van 00:00 tot 24:00, met één staaf per 5 minuten. *Thuisverbruik* is de paarse lijn.

- **Een dag kiezen.** De grafiek opent op vandaag. De pijlen gaan een dag terug of vooruit, en de kalender opent elke dag: kies dezelfde datum voor begin en einde. De knop voor vandaag gaat terug. Hiervoor is apexcharts-card 3.0 of nieuwer nodig; met een oudere versie toont de grafiek altijd vandaag.
- **Eigen zonverbruik** is je zonproductie min *Zon teruggeleverd*. Zon die naar de batterijen gaat, telt als eigen verbruik, dus dit is meer dan *Zon thuis gebruikt* als de batterijen op zon laden, en verkopen uit de batterijen verlaagt het niet.
- **Staven hoger dan de lijn?** De rest ging naar de batterijen, of van de batterijen of de panelen naar het net. Onder de nullijn zie je hoeveel.

**Laatste 30 dagen, kWh per dag** toont één staaf per dag, en **Laatste 12 maanden, kWh per maand** één staaf per maand. *Zon* is hier je hele zonproductie en *Thuisverbruik* is een deel van de staaf onder de nullijn, dus beide kanten van een staaf zijn ongeveer even hoog. Vandaag en deze maand lopen tot het laatste hele uur. *Zon thuis gebruikt* en *Zon teruggeleverd* worden hier per uur geteld en kunnen daarom een beetje afwijken van de totalen in de daggrafiek.

**Hoe ver kun je terugkijken?** Tot de eerste dag die HBC+ op jouw systeem heeft gemeten. Eerdere dagen en maanden blijven leeg.

- **Detail.** Home Assistant bewaart de waarden per 5 minuten ongeveer 10 dagen. Oudere dagen tonen het gemiddelde per uur. Met *purge_keep_days* in de instellingen van de recorder bewaar je het detail langer, maar dan wordt de database groter.
- **Geschiedenis.** Home Assistant verwijdert de uurstatistieken niet uit zichzelf, dus de 12 maanden vullen zich maand na maand. Ze staan in de database van Home Assistant: neem die mee in je back-ups.

### Voorspelling huisverbruik

*Nieuw in v1.3.* Price laadt in de goedkope kwartieren die het markeert, maar weet niet hoeveel het huis in de dure kwartieren gaat gebruiken. Het laadt dan soms meer dan nodig (de rest gaat met verlies terug) of te weinig. De voorspelling van het huisverbruik (`packages/hbc_plus/hbc_savings.yaml`, subweergave *Besparing*, sectie *Verbruiksvoorspelling*) lost dat op.

**Leren.** Elk kwartier slaat HBC+ op wat het huis van net en batterijen samen gebruikte (afname − teruglevering − laden + ontladen, dus PV is er al af), in een profiel van 96 kwartieren voor werkdagen en één voor weekenddagen (`sensor.hbc_load_profile`). Elk kwartier werkt zijn plek bij met een glijdend gemiddelde (de nieuwe waarde weegt 0,15): stabiel na ongeveer twee weken, en het volgt de seizoenen langzaam. Met de Workday-integratie (`binary_sensor.workday_sensor`) telt een feestdag vandaag als weekenddag. Het gebruikt de energietellers van `hbc_savings.yaml`.

**Voorspelling.** `sensor.hbc_load_forecast` is het verwachte verbruik voor de komende 24 uur (attribuut `forecast`: 96 waarden in W, te zien in de grafiek); `sensor.hbc_load_forecast_expensive` het verwachte verbruik in de komende kwartieren die Price als duur markeerde.

**In Price** (*Price gebruikt verbruiksvoorspelling*, standaard uit). Price loopt de komende kwartieren in tijdvolgorde af en begint met wat nu is opgeslagen. Elk duur kwartier moet zijn verwachte verbruik plus *Margin* (standaard 15 %) gedekt hebben; schiet de opgeslagen energie tekort, dan blijft het goedkoopste goedkope kwartier **daarvóór** staan, dat één kwartier laden op *Max. charge power* toevoegt. Goedkope kwartieren die geen duur kwartier nodig heeft, gaan terug naar de normale strategie. De sectie begint met een statusvak: blauw *Je verbruik wordt nog geleerd* met een balk voor de geleerde werkdagen (van 7) en weekenddagen (van 4), groen *Price laadt alleen wat de dure kwartieren nodig hebben* met wat Price bij de laatste run hield en oversloeg, de energie die nodig en opgeslagen is en de hoeveelheid met de marge, blauw *Voorspelling klaar · niet gebruikt* met de reden (bijvoorbeeld zolang Batterijplan stuurt), of *Voorspelling klaar, maar uitgeschakeld*. Daaronder: een grafiek per kwartier in kW vanaf 0 (dure kwartieren rood, andere blauw, nog niet geleerde kwartieren grijs op het gemiddelde), met het verwachte verbruik voor de komende 24 uur en in de dure kwartieren in de kop, en de schakelaar. *Marge* en *Vergeet het geleerde profiel* (met bevestiging) zitten ingeklapt onder *Instellingen*. Het wordt alleen gebruikt als:
- er minstens 7 werkdagen en 4 weekenddagen geleerd zijn;
- de goedkope strategie *Charge* is (andere strategieën laden niet van het net);
- de dure strategie niet *Sell* is (verkopen maakt de batterijen leeg, los van het huis).

Anders, en met de schakelaar uit, werkt Price precies zoals zonder voorspelling. Een grote verandering in huis (warmtepomp, EV, iemand die erbij komt wonen) maakt het oude profiel onjuist: druk op *Forget the learned profile* en zet de schakelaar uit tot het opnieuw geleerd heeft. Met *Self-consumption* als normale strategie ontladen de batterijen ook buiten de dure kwartieren; een grotere marge vangt dat op.

### Aangestuurd door Batterijplan

*Nieuw in v1.3.* [Batterijplan](https://github.com/satscan1/hbc-batterijplan) is een Home Assistant-integratie die HBC+ kan aansturen. Met HBC+ op **Price** en de schakelaar **Live** van Batterijplan aan, zet Batterijplan elk kwartier de Price-modus van de prijsklasse van het komende kwartier (*Regular period*, de goedkope en de dure strategie), en vervangt het eventueel de zonverwachting van HBC+ door een laaddoel. Je eigen modi komen terug als Live uitgaat of je Price verlaat.

**Aan- en uitzetten.** Je zet Batterijplan aan en uit in HBC+, net als HELIOS: kies control mode **External** en daarna **Batterijplan**. HBC+ zet dan de strategie op Price (`Dynamic`) en zet *Live* van Batterijplan aan (`switch.batterijplan_live`). Elke andere keuze (een andere control mode, of *HELIOS*) zet eerst *Live* uit, zodat Batterijplan je eigen Price-modi terugzet, en zet pas daarna de nieuwe strategie. De knoppen *HELIOS* en *Batterijplan* zijn schakelaars, en er staat er hoogstens één aan: tik op de andere om te wisselen, tik op de knop die aan staat om hem uit te zetten. Staan ze allebei uit, dan blijft *External* gekozen en draait HBC+ zelf Price met je Price-instellingen. Zet je *Live* in Batterijplan zelf om, dan volgt HBC+: aan zet de knop *Batterijplan* aan, uit zet hem uit. Zolang Batterijplan stuurt, blijft de control mode op *External* + *Batterijplan* staan bij zijn eigen korte wissels (*Charge* voor een laadblok, of *Self-consumption* en *Charge* bij een vast contract). De badge *Control mode* zegt dan *Batterijplan*. Kan Batterijplan niet sturen — niet geïnstalleerd, of *Live* een minuut nadat je het koos nog uit (`binary_sensor.hbc_batterijplan_issue`) — dan stopt HBC+ de batterijen (*Full stop*) en blijft *External* + *Batterijplan* gekozen: de knop *Batterijplan* krijgt een rode rand, het Overzicht zegt waarom (*Batterijplan is niet geïnstalleerd* of *Batterijplan stuurt niet*) en de badge *Controller* zegt *HBC+*. Zodra Batterijplan weer kan sturen, zet HBC+ de strategie terug op Price (`Dynamic`) en neemt Batterijplan het over. *Live* uitzetten in Batterijplan zelf is geen probleem: dat zet de knop *Batterijplan* uit (HBC+ draait dan zelf Price).

De eigen markeringen van HBC+ bepalen dan niet meer wat de batterijen doen, dus het dashboard laat zien dat Batterijplan aan het stuur zit (`packages/hbc_plus/hbc_prices.yaml`):

- **Badge Controller**: blijft *HBC+* op elke weergave, omdat HBC+ de batterijen nog steeds aanstuurt; de badge *Control mode* zegt *Batterijplan*.
- **Overzicht**: met control mode *External* + *Batterijplan* staat er geen aparte regel *Managed by Batterijplan (Live)*: de badge *Control mode* (*Batterijplan*) en de gekozen *Batterijplan* zeggen al wie beslist. Een melding onder *External* linkt naar het dashboard van Batterijplan.
- **Grafieken**: de grafiek onder *Prijzen* in de eerste kolom toont de eigen markering van HBC+ (goedkoop, gewoon, duur), behalve in Dashboard mode zolang *Batterijplan* aan staat bij control mode *External*: dan toont hij het plan van Batterijplan. Het plan van Batterijplan heeft een eigen grafiek bij control mode *External*, onder *Prijsmarkeringen die Batterijplan gebruikt*: de komende kwartieren krijgen de kleur van de geplande actie van Batterijplan (blauw laden van het net, groen ontladen, amber vasthouden, roze terugleveren, grijs alleen zon), met een legenda boven de grafiek (de huidige actie vet); tik of beweeg over een staaf voor de actie in de tooltip. De lijst *Vandaag & morgen per interval* (*Prijsmarkeringen*) toont dan het plan van Batterijplan in de kolommen *Plan*; zolang Batterijplan geen plan heeft gedeeld, staat er *Batterijplan — geen plan ontvangen* en blijven die kolommen leeg, in plaats van dat HBC+'s eigen markeringen verschijnen. Ook voorbije kwartieren krijgen kleur, uit de Recorder-historie: de actie van Batterijplan (`sensor.batterijplan`, attribuut `actie`) zolang het op *Live* stond; vaag het schaduwplan als het niet *Live* stond, of, als er nog geen historie van Batterijplan is, de modus die HBC+ zelf draaide (*Standby* als vasthouden, *Self-consumption* als ontladen, enzovoort). Alleen kwartieren zonder historie blijven donkergrijs. Het huidige kwartier blijft lichtblauw.
- **Control mode *External* + *Batterijplan***: een melding linkt naar het dashboard van Batterijplan. *Minimaal prijsverschil* en de goedkope en dure uren staan er ook, want ze tellen nog steeds: HBC+ gebruikt ze om de kwartieren te markeren waarop Batterijplan stuurt. Je eigen modi bij *Price* blijven bewaard en komen terug als je een andere control mode kiest. Zolang Batterijplan stuurt, waardeert HBC+ de dure kant van een paar tegen de inkoopprijs, ook als Batterijplan net *Sell* heeft gezet (zoals Batterijplan zelf ook doet). Zo verdwijnen de markeringen niet als het teruglevert, en *Price gebruikt verbruiksvoorspelling* wordt overgeslagen: Batterijplan plant het laden.

**Instellingen van HBC+ die Batterijplan kan wijzigen** (versie 2.0 en nieuwer; 2.5.0 is van 28 december 2026). Batterijplan onthoudt je eigen waarden en zet ze terug als je de optie uitzet. De namen hieronder zijn de Engelse van Batterijplan.

- *Sell reserve automatic* (standaard uit, alleen zolang *Live* aan staat): de energie die *Sell* overhoudt, als *Verkopen tot* op een energiereserve staat.
- *Auto-adjust HBC settings* (standaard uit): *Max. # goedkope uren*, *Max. # dure uren* en *Zonnestroom voor eigen verbruik*.
- *Flanders* (standaard uit bij een nieuwe installatie, alleen zolang *Live* aan staat): zet peak shaving bij afname aan en wijzigt de afnamegrens binnen elk kwartier. *Maandpiek volgen* en *Quarter budget* van HBC+ doen hetzelfde soort werk met dezelfde grens, dus gebruik een van de twee: staat *Flanders* aan, zet dan *Maandpiek volgen* uit en *Soort grens* op *Instant* op de weergave Peak shaving.

Batterijplan heeft sinds 2.5.0 eigen contractinstellingen (leverancier, btw, energiebelasting). Die veranderen de *Tariefbron* en de prijzen in HBC+ niet.

De aanwijzer is `binary_sensor.hbc_managed_by_batterijplan`: aan als `switch.batterijplan_live` aan staat en `sensor.batterijplan` zijn plan als live meldt (dat doet Batterijplan alleen zolang het stuurt, dus een laadblok zet de aanwijzer niet meer uit). Zonder Batterijplan blijft hij uit en ziet het dashboard eruit zoals voorheen. Het package toont alleen; het verandert niets aan de aansturing.

### Grid Clock-feed

*Tariefbron* **Grid Clock** (de Grid Clock-feed, nieuw in v1.2) leest all-in inkoop- en terugleverprijzen per kwartier voor je eigen leverancier uit de openbare bestanden van [Grid Clock](https://gridclock.eu). Grid Clock rekent ze uit met de formule van de leverancier, btw en de energiebelasting van het land. HBC+ gebruikt zijn terugleverprijs zoals hij is. Klopt de vergoeding van je leverancier niet, of rekent die per uur af? Zie [Uurprijzen en eigen vergoedingen](#uurprijzen-en-eigen-vergoedingen) (v1.4.2).

**Instellen.**

1. Controleer dat **Tariff data source** (tik op het Overzicht op de tegel *Tariff Source*, Nederlands dashboard: *Tariefbron*, onder *Settings & details*; vóór v1.4 op het Overzicht, onder *Pricing*) op *Grid Clock* staat. Dat is de standaard bij een nieuwe installatie; na een update vanaf v1.1 blijft je eerdere keuze staan.
2. Kies je **Zone** (NL of BE) en je **Supplier** (leverancier). Zolang je er geen kiest, gebruikt HBC+ de marktprijs, voor inkoop en voor teruglevering.
3. België: kies je **Grid operator** (netbeheerder). Zijn distributie- en transportkosten per kWh komen alleen bij de inkoopprijs. Vóór v1.4 kwamen ze bij de marktprijs zonder leverancier ook bij de terugleverprijs, die daardoor te hoog was.
4. Kijk naar de regel **Grid Clock feed** onder de bron: `ok` of `not modified` is goed; `error` toont de reden.

**Wat er verstuurd wordt.** Geen account, token of registratie. HBC+ haalt `v1/hbc/<zone>/index.json` en `v1/hbc/<zone>/<leverancier>/latest.json` op van `cdn.gridclock.eu`; de zone en de korte naam van de leverancier (de *slug*, zoals `frank-energie`) staan in het adres, verder niets. Zoals elk webverzoek gaat het via Cloudflare, dat je IP-adres ziet. Grid Clock bewaart niets over HBC+-gebruikers. De gekozen leverancier staat in `input_text.house_battery_gridclock_provider_slug`.

**Wanneer.** Op dezelfde momenten als elke andere bron: na middernacht, om 13:15 en 15:00, elk kwartier tot de prijzen van morgen er zijn, en meteen na het wijzigen van zone of leverancier. Een ongewijzigd bestand kost een `304`. Lukt het ophalen niet, dan houdt Price de laatste geldige prijzen aan, zoals bij elke bron (R3). De leverancierslijst wordt bij de start, na elke herstart van Home Assistant en dagelijks om 00:10 ververst.

**Na een herstart.** Zone, leverancier en netbeheerder blijven onthouden. Vlak na een herstart van Home Assistant kan het dashboard even *Market price (no supplier)* en *None* tonen; zodra Node-RED de leverancierslijst opnieuw heeft geladen (meestal binnen enkele seconden) staat je keuze er weer. De prijzen gebruiken intussen gewoon je leverancier.

Testen tegen de staging-bestanden van Grid Clock: zet de omgevingsvariabele `GRIDCLOCK_FEED_URL` op het tabblad *HBC+ Strategy Price* (standaard `https://cdn.gridclock.eu/v1/hbc`).

#### Uurprijzen en eigen vergoedingen

*Nieuw in v1.4.2.* Twee schakelaars voor de *Tariefbron* **Grid Clock**, allebei standaard uit. **Waar:** tik op het Overzicht op de tegel *Tariefbron* en open *Details*.

- **Uurprijzen** (`input_boolean.house_battery_gridclock_hourly`). De feed heeft een prijs per kwartier. Rekent je leverancier per uur af, zet dit dan aan: elk kwartier krijgt de gemiddelde prijs van zijn uur, voor inkoop, teruglevering en de marktprijs. Anders kiest Price kwartieren op verschillen die je niet betaalt.
- **Eigen vergoedingen** (`input_boolean.house_battery_gridclock_own_fees`). HBC+ rekent dan met de vergoedingen uit je contract in plaats van met de formule van Grid Clock. Vul alle drie de velden in; een veld dat je niet nodig hebt, blijft 0.

| Veld | Wat je invult, in ct/kWh |
| --- | --- |
| *Inkoopvergoeding (incl. btw)* | Wat je leverancier per afgenomen kWh bovenop de marktprijs rekent, **inclusief btw** |
| *Terugleverkosten* | Wat je leverancier per teruggeleverde kWh van de marktprijs aftrekt |
| *Terugleverbonus* | Wat je leverancier per teruggeleverde kWh bovenop de marktprijs betaalt |

- Inkoopprijs = marktprijs × (1 + btw) + energiebelasting + inkoopvergoeding. In België komen de kosten van je netbeheerder er nog bij.
- Terugleverprijs = marktprijs − terugleverkosten + terugleverbonus. Op een dag waarop je nog mag salderen is het de inkoopprijs.
- Btw en energiebelasting komen uit de feed van de gekozen leverancier. Kies dus een leverancier; staat de jouwe er niet bij, kies dan een andere uit je eigen land. Zonder leverancier zegt het statusvak *niet toegepast, kies een leverancier* en blijft HBC+ de marktprijs gebruiken.
- Een wijziging werkt meteen: HBC+ haalt de prijzen opnieuw op.

Voorbeeld: marktprijs 10 ct, btw 21 %, energiebelasting 10,65 ct en een inkoopvergoeding van 2 ct geven een inkoopprijs van 12,10 + 10,65 + 2 = 24,75 ct. Met 1,5 ct terugleverkosten is de terugleverprijs 8,5 ct.

### Inkoop- en terugleverprijs

Vanaf v1.2 heeft elk kwartier een **inkoopprijs** (wat een afgenomen kWh kost) en een **terugleverprijs** (wat een teruggeleverde kWh oplevert). Beide komen uit de Grid Clock-feed, en HBC+ gebruikt de terugleverprijs zoals hij is. Elke andere bron geeft **geen terugleverprijs** (v1.3), en een Grid Clock-leverancier die er geen heeft ook niet (v1.4): `sensor.hbc_energy_export_price_now` is niet beschikbaar, de grafiek toont geen terugleverlijn en Price waardeert *Sell* tegen de inkoopprijs, precies zoals v1.1 een kWh waardeerde. Kies *Grid Clock* voor de juiste terugleverprijzen. Zelf *Sell* kiezen (Manual) werkt met elke bron.

- Price koppelt goedkope en dure kwartieren zoals voorheen. Staat *Strategy during expensive period* op **Sell**, dan telt een duur kwartier met zijn terugleverprijs. Price markeert dus alleen een Sell-periode als de terugleverprijs minstens het *Minimaal prijsverschil* hoger is dan de inkoopprijs van een goedkoop kwartier. Is de terugleverprijs veel lager dan de inkoopprijs, dan gebeurt dat zelden; het dashboard raadt dan *Self-consumption* aan. Met elke andere strategie voor dure periodes verandert er niets.
- `sensor.hbc_energy_price_now` blijft de inkoopprijs; `sensor.hbc_energy_export_price_now` is de terugleverprijs van nu. Elke regel in het attribuut `marks` van `sensor.hbc_energy_prices_data` heeft naast `price` ook `sell` en `neg` (`import`, `export` of leeg). Vanaf v1.3 ook `market`: de kale day-ahead-prijs (zonder btw, belasting, opslag van de leverancier of netbeheerkosten), uit `spot` van de Grid Clock-feed; `null` bij elke andere bron, nooit 0. `sensor.hbc_energy_market_price_now` is de marktprijs van nu (unavailable zonder Grid Clock). Andere flows, zoals HELIOS, lezen alle drie uit `marks`.
- De prijsgrafiek op het Overzicht toont de terugleverprijs als zwarte lijn over de inkoopstaven, en in de tekstkleur van je thema waar geen staaf achter staat (v1.4). Sinds v1.4 staat er een paarse stip onder de staaf van een kwartier waarin terugleveren geld kost, zodat de staaf de kleur van zijn prijsklasse houdt; donkerpaarse staven zijn kwartieren waarin je betaald krijgt voor afnemen. De grafiek bij control mode *External* houdt paarse staven.

### Prijsbewaking (price guard)

De prijsbewaking verandert wat de batterijen doen bij negatieve prijzen. Standaard staat hij **Off**; **Monitor** laat alleen zien wat hij zou doen; **On** grijpt in.

| Toestand (`sensor.hbc_price_state`) | Wanneer | Wat de prijsbewaking doet |
| --- | --- | --- |
| `export_negative` | Terugleverprijs onder *Export threshold* (standaard 0 ct); alleen met een bekende terugleverprijs (Grid Clock) | Sell → Charge PV, Zero import → Self-consumption, Standby / peak shave → Charge PV: overschot van de panelen gaat de batterijen in in plaats van het net op |
| `import_negative` | Inkoopprijs onder *Import threshold* (standaard 0 ct) | Elke strategie behalve Full stop → Charge, tot de batterijen vol zijn |
| `normal` | Anders | Niets |

De prijsbewaking werkt op de strategie die echt draait: de substrategie van Price of Timed, en de vervolgstrategie na een doel van Charge of Sell. Je eigen keuze in `input_select.house_battery_strategy` verandert nooit, en de wissel stopt bij het eerste kwartier met normale prijzen. `sensor.hbc_price_guard` laat zien wat hij deed (`override`, `would` of `none`) en waarom.

**Veiligheid.**

1. **On** grijpt alleen in met *Tariff data source* = *Grid Clock*: alleen de feed heeft de echte all-in prijzen. Bij een andere bron lijkt een marktprijs onder nul negatief terwijl je nog energiebelasting betaalt; dan blijft de prijsbewaking op Monitor.
2. **Full stop** wordt nooit veranderd (Oscillation Guard, overbelastingsalarm, handmatige stop), en er verandert niets zolang de EV-stoptrigger aan staat.
3. **Import** op vol vermogen alleen met de fasebewaking op *Enforce*, of als geen enkele fase twee batterijen heeft (`binary_sensor.hbc_phase_shared`). Anders blijft dat deel op Monitor, zodat twee batterijen op één groep van 16 A nooit samen op vol vermogen laden.
4. Ontbreekt een entiteit van de prijsbewaking, dan is er geen prijsbewaking: de regellus werkt dan zoals in v1.1.

**Voor een PV-begrenzer.** `binary_sensor.hbc_export_price_negative`, `binary_sensor.hbc_import_price_negative` en `binary_sensor.hbc_pv_curtail_advised` (terugleveren kost geld en de batterijen zijn vol). HBC+ zelf knijpt de panelen nooit af. Het zijn gewone Home Assistant-sensoren, die ook werken als Node-RED uit ligt.

**Dashboard.** *Price guard settings* op de subweergave Tariff & price guard (*Tarief & prijsbewaking*; de tegel *Tariff Source*, Nederlands dashboard: *Tariefbron*, op het Overzicht) bevat modus, drempels, toestand en actie; zolang de prijsbewaking een strategie wisselt, toont het Overzicht *⚡ Price guard* en een regel *Override*. Begin een paar dagen met **Monitor**.

### Geavanceerde instellingen

Deze instellingen staan op de subweergave **Batterijen**, onder *Levensduur batterijen*. *Laadvolgorde* begint met de volgorde die nu geldt (*Volgorde nu: M6 → M1 → M2 …*, met wat *Rotatie* doet en in welke volgorde de batterijen ontladen); tik op een batterijknop (M1 … M6, alleen de batterijen die je hebt) om die als eerste te laten laden, en kies daaronder *Rotatie*. *Stoppen na inactiviteit* en *Hysteresis* staan onder *Inactiviteit en omschakelen*. Peak shaving staat op de subweergave **Peak shaving**.

- **Batterijprioriteit** (`input_select.house_battery_control_priority_change_interval`): Self-consumption gebruikt de batterijen in volgorde van prioriteit, te beginnen met `input_number.house_battery_control_prioritize_battery`. De prioriteit schuift door naar de volgende batterij elke 30 minuten (*Auto balance*), dagelijks om 02:00 (*Daily*), op zondag om 02:00 (*Weekly*), of helemaal niet (*Never*). Behalve bij *Auto balance* ontlaadt HBC+ in omgekeerde volgorde, zodat de batterij die als eerste laadt als laatste ontlaadt.
- **Stop na stilstand** (`input_number.house_battery_control_idle_time`, 0–60 min): een batterij die niet nodig is houdt zo lang 1 W (relais dicht) voordat hij *stop* krijgt. Dat scheelt relaisklikken als het verbruik op en neer gaat.
- **Peak shaving** (`input_boolean.house_battery_control_has_power_limit_import` / `_export` met `input_number.house_battery_control_power_limit_import` / `_export`): de batterijen houden netafname of teruglevering onder de grens, bijvoorbeeld voor een capaciteitstarief. Charge en Sell regelen op deze grenzen in plaats van op vol vermogen. Met teruglever-peakshaving aan toont de badge *Injectie 15 min* (elke weergave) hoeveel van de terugleverenergie van het kwartier (*Limit power to grid* × 15 minuten) al is teruggeleverd (`sensor.hbc_export_quarter_used`): amber als het huidige terugleververmogen het kwartier boven 100 % laat eindigen, rood bij 100 %. Alleen weergave.
- **Maandpiek volgen** (`input_boolean.house_battery_control_power_limit_import_follow_peak`, standaard uit, met *Bandbreedte voor verhogen* `input_number.house_battery_control_power_limit_import_follow_band`, 0–2000 W): voor een capaciteitstarief dat de hoogste kwartierpiek van de afname in de maand aanrekent. Ligt de piek van deze maand meer dan de bandbreedte boven de afnamegrens, dan staat die piek al op de rekening en kost afvlakken eronder alleen batterij-energie. HBC+ verhoogt de afnamegrens dan voor de rest van de maand naar die piek. Op de 1e zet hij je eigen grens terug. Voorbeeld: grens 2500 W, bandbreedte 250 W, een maandpiek van 2900 W → de grens wordt 2900 W tot het einde van de maand; een piek van 2700 W verandert niets. Hij leest de maandpiek uit `sensor.p1_meter_peak_demand_current_month` (W of kW): een HomeWizard P1 met de naam *P1 meter* heeft die al; koppel bij een andere meter de jouwe met optie C in `hbc_config.yaml`. Zonder die sensor wordt er niets verhoogd. De schakelaar verschijnt op de subweergave Peak shaving zodra peak shaving bij afname aan staat. Een grens die je met de hand wijzigt terwijl hij verhoogd is, wordt niet de nieuwe oorspronkelijke: wijzig hem na de 1e. De subweergave Peak shaving toont de maandpiek onder *Maandpiek*; zolang hij verhoogd is, zegt het statusvak *Verhoogd naar … W (maandpiek)* (met *Instant*) of zegt de regel *Deze maand* wanneer de grens terugkomt (met *Quarter budget*).
- **Soort grens** (`input_select.hbc_captar_limit_type`, v1.3): *Instant* houdt de afname van het net op elk moment onder *Limit power from grid*, zoals voorheen. *Quarter budget* (CAPTAR) houdt het **gemiddelde van elk kwartier** (:00, :15, :30, :45) eronder, zoals het Vlaamse capaciteitstarief rekent. Elke tick berekent HBC+ wat het kwartier nog mag afnemen: doel = de hoogste van *Limit power from grid* en *Minimaal aangerekende piek* (`input_number.hbc_captar_minimum_peak`, standaard 2500 W), min de *Veiligheidsmarge* (`input_number.hbc_captar_margin`, standaard 5 %); nu toegestaan = (doel × 15 min − afname tot nu) / resterende tijd, met de resterende tijd nooit onder 60 s en, in de laatste 30 s, nooit meer dan het doel. Dat toegestane vermogen wordt de afnamegrens voor *Standby / peak shave*, *Zero import*, *Charge* en *Charge Deadline* (die de komende kwartieren op het doel plant). Voorbeeld: grens 2500 W, marge 5 %: elk kwartier mag 594 Wh afnemen. Na 3 minuten op 400 W en een waterkoker van 3400 W gedurende 2 minuten is om 5:00 133 Wh verbruikt, dus is voor de resterende 10 minuten 2762 W toegestaan: de batterijen blijven stil tijdens de waterkoker, waar *Instant* zo'n 900 W had ontladen. De afname tot nu komt uit het kwartiergemiddelde van de meter zelf (`sensor.p1_meter_average_demand`, een HomeWizard P1 heeft die; andere meters: optie C in `hbc_config.yaml`) of, zonder die, uit HBC+'s eigen optelling van `sensor.p1_meter_power`; de grootste van de twee telt. Zonder P1-gegevens gedurende 60 s valt HBC+ terug op de directe grens op het doel en meldt *HBC+ health* *CAPTAR: no grid power*. Standaard, eenmalig bij de eerste start van v1.3: *Quarter budget* (met peak shaving bij afname aan) als de Grid Clock-netbeheerder Fluvius is (Vlaanderen), anders *Instant* (Wallonië en Brussel hebben nog geen capaciteitstarief voor gezinnen). *Maandpiek volgen* werkt met beide: het doel volgt de verhoogde grens. De subweergave Peak shaving toont het kwartier (*Nu toegestaan*, *Dit kwartier*, *Vorig kwartier*, *Deze maand* met de maandpiek, de bron, en *Instellingen*: *max 25.000 W · min 2.500 W · marge 5 %*), en de badge *Kwartier* toont op elk overzicht het deel van het budget dat verbruikt is.
- **Cutoff-capaciteiten** (`input_number.marstek_mN_charging_cutoff_capacity` 80–100 %, `…_discharging_cutoff_capacity` 0–80 %, sinds v1.4.2; daarvoor vanaf 11 %): de SoC-grenzen die HBC+ per batterij aanhoudt. Voor Marstek is het advies om bij 11 % te stoppen met ontladen, en een nieuwe installatie begint daar; ga alleen lager als de fabrikant van je batterij dat toestaat. Zet de grens niet lager dan het punt waarop de batterij zelf stopt: HBC+ rekent dan op energie die er niet uit komt, en *Sell* haalt zijn doel niet. Onder 11 % waarschuwt het dashboard, onder de instellingen van die batterij, dat ontladen onder de 10 % de batterij kan beschadigen of de levensduur kan verkorten. Het is alleen een waarschuwing; HBC+ houdt je instelling aan. Ze worden niet naar de Marstek geschreven en gelden dus alleen zolang HBC+ de batterijen aanstuurt. HBC+ behandelt een batterij op zijn grens als vol of leeg; sinds v1.3.2 stoppen ook *Sell* en *Charge* op vol vermogen elke batterij op haar eigen grens. Een batterij die daar stopte, mag weer draaien zodra haar SoC 2 % van de grens af is.
- **Fase** (`input_select.marstek_mN_phase`: L1 · L2 · L3 · Own circuit): de fase waarop elke batterij fysiek is aangesloten, gebruikt door de fasebewaking (zie [Stap 5 — Fasekaart en zekering instellen](installatie.nl.md#stap-5--fasekaart-en-zekering-instellen)).

### Zelftest bij installatie

*Nieuw in v1.3; sinds v1.3.1 twee secties.* De zelftest heeft twee delen, elk met een eigen sectie, uitslag en datum (`packages/hbc_plus/hbc_battery.yaml` en het Node-RED-tabblad *HBC+ Self-test v1.4.2*):

- **Installatiecontrole** — subweergave *Installatie*, knop **Installatie controleren**: is alles wat HBC+ nodig heeft er en werkt het (deel 1, zonder laden). Titel: *Alle 13 controles geslaagd* of *2 controles vragen aandacht*, met wat je eraan doet. *Toon details installatie* toont elke controle.
- **Fasetest batterijen** — subweergave *Fasebewaking* (tot en met v1.3 op *Batterijen*), knop **Fasen meten**: draait eerst de installatiecontrole en meet dan op welke fase elke batterij is aangesloten (deel 2). Titel: *Alle batterijen op de verwachte fase*, *M2 op een andere fase*, *Niet gemeten*, *Fasetest gestopt*. *Toon details fasen* opent de fasetabel (*Fasekaart*, *Gemeten*, *Gemeten stijging (W)*). Draai je alleen de installatiecontrole, dan blijft de laatste fase-uitslag staan.

**Deel 1 — controles** (de batterijen bewegen niet). Elke controle toont ✅, ⚠️ of ❌ met wat je moet doen:

| Controle | OK als |
| --- | --- |
| P1 grid power | `sensor.p1_meter_power` heeft een waarde |
| P1 power per phase | `sensor.p1_meter_power_phase_1..3` hebben een waarde. Eenfasige aansluiting (sinds v1.4): ook OK als de sensoren van fase 2 en 3 niet bestaan, L1 gelijk is aan het totaal (binnen 25 W) en elke batterij op *L1* of *Own circuit* staat. Bij een sensor die wel bestaat maar geen waarde heeft blijft de ⚠️, want bij een driefasige aansluiting kan de fasebewaking die fase dan niet beschermen |
| Batteries | voor M1 tot het aantal batterijen: batterijvermogen, SoC, RS485-besturing, forcible charge/discharge en fase bestaan en zijn beschikbaar |
| Master battery mode | *Full control* |
| Node-RED heartbeat | `binary_sensor.hbc_heartbeat_stale` staat uit. Buiten *Full control* stuurt HBC+ geen heartbeat: dan een waarschuwing *not checked yet*, geen fout (sinds v1.4.1) |
| HBC+ health | `sensor.hbc_health` is `ok` |
| Node-RED self-test flow | het tabblad antwoordt binnen 10 s en ziet de HA-states (*Expose to global context* aan) |
| Time zone | Node-RED draait in dezelfde tijdzone als Home Assistant (sinds v1.3.2). ⚠️: stel de tijdzone van Node-RED in, zie [Stap 3](installatie.nl.md#stap-3--node-red-flows) |
| Price sensor | niet vastgelegd, of de vastgelegde sensor heeft een waarde |
| Notification targets | elke invoer ziet eruit als `notify.<naam>` |
| Strategy arbiter | de scripts voor vasthouden en loslaten en `input_text.hbc_strategy_arbiter` bestaan (die laatste mag nog leeg zijn: hij wordt gevuld bij de eerste strategiewissel) |
| Strategy options | `input_select.house_battery_strategy` heeft alle opties van v1.4, ook *Self-test*. Opties als *Charge Dynamic*, of geen *Charge Deadline* en *Self-test*, betekenen dat de oude HBC-definitie nog actief is: zie [Problemen oplossen](#problemen-oplossen) |
| Old HBC files | geen oud HBC-packagebestand in `/config/packages` of een submap daarvan. `house_battery_control.yaml` ❌: verwijder het. `house_battery_control_config.yaml` ⚠️: hernoem het naar `hbc_config.yaml` (je eigen sensoren staan erin, dus niet verwijderen). Bestaat `hbc_config.yaml` ook al, zet je sensoren dan daarin en verwijder het oude bestand. Herstart HA daarna |
| EV stop trigger | niet actief; ook een waarschuwing als de sensor niet bestaat, geen waarde heeft of iets zegt dat HBC+ niet kent |
| Shared phase | geen fase met twee of meer batterijen die samen boven de batterijgroep-limiet kunnen komen terwijl de fasebewaking niet op *Enforce* staat (sinds v1.3.2) |

**Deel 2 — fasedetectie.** De test houdt via de Strategy arbiter de strategie *Self-test* vast (aanvrager `selftest`, prioriteit 90: boven automatiseringen en de batterijkalibratie, onder de Oscillation Guard). Daarna per batterij: alle batterijen stoppen 20 s, het P1-vermogen per fase wordt gemeten, deze batterij laadt 35 s met 800 W, en het P1-vermogen per fase wordt opnieuw gemeten. De fase waarvan de afname het meest stijgt is de fase van de batterij, als die stijging minstens 60 % van het batterijvermogen is en minstens twee keer de op één na grootste. Verandert het huisverbruik tijdens de meting (waterkoker, wasmachine), dan probeert HBC+ het opnieuw, tot drie keer; daarna is de batterij *uncertain*. Een batterij op haar laadgrens wordt overgeslagen. Een batterij die niet laadt is meteen *uncertain*; de opmerking noemt de waarschijnlijke oorzaak (RS485-besturing uit, max. laadvermogen onder 400 W, laadgrens). Met de fasebewaking op *Enforce* is de geteste batterij tijdens haar meting de lader op haar fase, ook als de fasekaart een andere batterij op die fase zet: juist die kaart moet de test misschien corrigeren. Alle andere batterijen staan stil, dus de fase blijft binnen haar grenzen. Ongeveer 1 minuut per batterij, hooguit 3 minuten; elke batterij laadt ongeveer 9 Wh. Daarna neemt je eigen strategie het weer over. Onder de tabel toont *Toon details fasen* ook de modus van de fasebewaking en *Sharing*.

Fasedetectie heeft nodig: P1-vermogen per fase, alle batterij-entiteiten, *Full control*, een verse heartbeat, het Node-RED-tabblad, en geen actieve EV-stoptrigger. Anders wordt ze overgeslagen, met de reden. Bij een eenfasige aansluiting valt er niets te meten: de titel is dan *1-fase-aansluiting* en de batterijen bewegen niet. *Installatie controleren* doet alleen deel 1.

**Nooit automatisch.** De test wijzigt de fasekaart nooit zelf. Wijkt een gemeten fase af van *Phase* (`input_select.marstek_mN_phase`), dan noemt de uitslagregel de batterij en verschijnt de knop **Apply phase map** (`script.hbc_selftest_apply_phase_map`). Batterijen op *Own circuit* worden nooit gewijzigd. *Stop test* (`script.hbc_selftest_abort`) stopt een lopende test; kies je zelf een andere strategie, dan stopt de test ook binnen 30 s. Je krijgt een melding met de uitslag.

De strategie-optie *Self-test* is alleen voor deze test; het dashboard biedt haar daarom niet aan. Kies je haar toch met de hand (bijvoorbeeld in het dialoogvenster van de entiteit), dan stoppen alle batterijen, zoals bij *Full stop*.

## Achtergrond en ontwerpkeuzes

### Waarom fasebewaking nodig is

Zonder fasebewaking kent de regeling geen fasen. Dat ging alleen goed zolang M1, M2 en M3 elk op een eigen fase zaten. *Max power solution* (Charge en Sell) zet elke batterij op zijn maximum, en *Load distribution* (Self-consumption) vult de batterijen in prioriteitsvolgorde, elk tot zijn eigen maximum. Met twee Marsteks op L1 komt er dan 2 × 2500 = 5000 W op die fase, ruim boven een zekering van 16 A (3680 W).

Daarnaast zou het plannerplafond de som van alle batterijen zijn (6 × 2500 = 15000 W) in plaats van wat er per fase echt kan (3 × 2500 = 7500 W). Charge Deadline zou dan maar de helft van de benodigde goedkope kwartieren boeken. En de heartbeat-fallback zou bij een storing elke batterij in firmware-anti-feed zetten, waarna twee batterijen op één fase elk 2500 W kunnen leveren.

### Randgevallen

| Situatie | Gedrag |
| --- | --- |
| HBC+ stilgevallen (heartbeat verouderd) | Per gedeelde fase gaat alleen de batterij met het laagste M-nummer naar firmware-anti-feed. De partner blijft RS485 *enable* + forcible *stop* en doet dus niets, ook niet als Node-RED of HA uitvalt. Elke batterij die teruggaat krijgt eerst forcible *stop*, en de Master Switch-flow zet RS485 pas weer aan als de heartbeat vers is. |
| SoC of vermogenslimiet van een batterij langer dan 5 minuten onbeschikbaar | Die batterij wordt niet aangestuurd (limieten 0 W, `data_ok = false`); de andere batterijen werken gewoon door (R7). |
| Actieve batterij RS485 uit, offline of op zijn SoC-limiet | De partner neemt direct over (zonder verblijftijd), na break-before-make. Sinds v1.3.2: een batterij die offline is voert misschien nog haar laatste opdracht uit, dus telt ze op de batterijgroep mee op haar volle vermogen en krijgt haar partner wat er over is (bijvoorbeeld 3680 - 200 - 2500 = 980 W). Staat *Eigen automaat* aan voor een van de twee, dan begrenst alleen de hoofdzekering de partner, en de P1-meter meet de batterij die offline is al mee. |
| Actieve batterij onbereikbaar terwijl hij draaide | De partner blijft geblokkeerd, want de oude batterij kan nog zijn laatste opdracht uitvoeren. De fase staat stil en er gaat een melding uit. |
| Grote last schakelt in terwijl de fase op vol vermogen laadt | De zekering zit kort boven 16 A tot de volgende tick plus de reactietijd van de Marstek (enkele seconden). Zekeringen verdragen dat; de marge dekt meetfouten, geen grote stappen. Duurt het 10 s, dan gaat het alarm af. |
| Beide batterijen op een fase vol of leeg | De fase staat stil; de andere fasen merken niets. |
| Een strategie geeft twee actieve batterijen op een fase | De phase guard corrigeert het en logt het (regel 6). |
| Iemand wijzigt een batterij in de Marstek-app | De teruglezing wijkt af van het setpoint; *Set Batteries* schrijft opnieuw; het HA-alarm vangt een overbelasting binnen 10 s. |
| Guard-modus *Off* | Geen faseregels; alleen veilig met één batterij per fase. |
| Fout in planner of guard op *Enforce* | *Set Batteries* past de strikte regel toe: per gedeelde fase draait alleen het laagste M-nummer, hooguit batterijgroep − marge (R9). |
| Een fase blijft 10 s overbelast met de batterijen als meeveroorzaker | Op *Enforce* zet HA de strategie op *Full stop* en stuurt een melding; draait HBC niet, dan zet HA de batterijen op die fase zelf stil. Op *Monitor* stuurt hij alleen een melding (R10). |

### Ontwerpkeuzes

- **Limieten:** een hoofdzekering en een batterijgroep per fase, elk gelijk voor L1–L3 (standaard 16 A, 3680 W). De netruimte volgt de huislast op die fase; de batterijgroep telt alleen de batterijen.
- **Eén batterij per fase is de standaard.** *Shared headroom* (beide tegelijk binnen de zekeringruimte) is een optie in de instellingen.
- **Uitbreiding met drie Marsteks (M4–M6).** Standaard fasekaart M1/M4 L1, M2/M5 L2, M3/M6 L3, per batterij aan te passen.
- **Veiligheid boven snelheid.** De overdracht is break-before-make, en een batterij zonder verse teruglezing telt als bezig.
- **Fail-safe op Enforce, elders fail-open.** Op *Off* en *Monitor* verandert een fout in een nieuwe stap niets; op *Enforce* valt hij terug op de strikte regel van één batterij per fase (R9). Het HA-alarm werkt los van Node-RED; houden de batterijen een fase overbelast, dan schakelt het op *Enforce* naar *Full stop* en stuurt het op *Monitor* alleen een melding (R10).
- **Tekens:** batterijvermogen is positief bij laden, P1-fasevermogen is positief bij import.
- **AC-kant.** Het batterijvermogen per fase is wat de batterij uit het huisnet haalt of eraan levert, het vermogen dat de batterijgroep en de hoofdzekering dragen. HBC+ neemt de grootte uit het AC-vermogen (`sensor.marstek_mN_ac_power`) en het teken uit het DC-vermogen naar de cellen (`sensor.marstek_mN_battery_power`, positief bij laden), omdat het AC-vermogen bij laden ook positief is. Het DC-vermogen is bij laden lager door het omvormerverlies en wordt alleen op zichzelf gebruikt als het AC-vermogen niet beschikbaar is.
- **Eerst Monitor.** De fasebewaking kan al draaien met één batterij per fase; dan verandert er niets en test je de koppeling gratis, voordat er een tweede batterij op een fase komt.

## Nieuw in HBC+ v1.4

*Uitgebracht op 30 december 2026*

- **De Node-RED-tabbladen bijwerken met een knop.** Op de weergave *Installatie* laat *Controleer Node-RED-tabbladen* zien wat er verandert, en *Werk Node-RED-tabbladen bij* vervangt elk HBC+-tabblad, ook dubbele kopieën. Je hoeft tabbladen niet meer met de hand te verwijderen en te importeren. HBC+ maakt eerst een back-up, controleert of de nieuwe tabbladen werken en zet anders de vorige terug. Alleen met de Node-RED-app in Home Assistant (zie [De Node-RED-tabbladen bijwerken](#de-node-red-tabbladen-bijwerken)).
- **Extra kwartieren toevoegen indien nodig.** Met deze schakelaar aan laadt Price ook in gewone kwartieren die tussen goedkope vallen, als de goedkope kwartieren de batterijen binnen de afnamegrens niet vol krijgen. Ze kosten hoogstens 1 ct/kWh meer dan de goedkope kwartieren eromheen; eerst de goedkoopste, niet meer dan nodig, standaard uit (zie [Price](#price)).
- **Energie bewaren voor dure uren.** Met deze schakelaar aan leveren de batterijen niet aan het huis zolang HBC+ de opgeslagen energie verwacht nodig te hebben in kwartieren die minstens 1 ct/kWh meer kosten, en *Sell* verkoopt alleen wat er overblijft. Het gebruikt het geleerde verbruiksprofiel, standaard uit (zie [Price](#price)).
- **Stoppen als het doel is bereikt.** Een schakelaar voor *Charge* en *Sell* bij control mode *Manual*, standaard uit: is het doel bereikt, dan blijft de volgende strategie aan, in plaats van opnieuw te beginnen als de batterijen onder of boven het doel komen (zie [Charge en Sell](#charge-en-sell)).
- **Gemiddelde prijs van de energie in de batterijen.** De subweergave *Besparing* toont wat een opgeslagen kWh je heeft gekost, inclusief verliezen en met zon tegen 0 ct, en hoeveel van de opgeslagen energie zon is. Het is de regel *In de batterijen* in de eerste kaart. Alleen met *Tariefbron* Grid Clock (zie [Besparing en rendement](#besparing-en-rendement)).
- **Dubbele Node-RED-tabbladen.** *HBC+ health* waarschuwt als een HBC+-tabblad meer dan één keer in Node-RED staat, noemt het en zegt hoe je het oplost. Een tweede kopie, bijvoorbeeld na een import zonder de oude tabbladen te verwijderen, legt de aansturing van de batterijen stil.
- **Eigen automaat per batterij.** Voor batterijen op dezelfde fase die elk een eigen automaat hebben, standaard uit. De batterij krijgt dan een eigen limiet in *Waarde automaat* in plaats van mee te tellen op *Batterijgroep*; de hoofdzekering telt nog steeds alles (zie [Shared headroom](#shared-headroom-optie)).
- **Prijsgrafiek.** De staven tonen altijd de prijsklasse, zodat je ook ziet welke kwartieren goedkoop zijn als terugleveren geld kost. Zo'n kwartier heeft nu een paarse stip onder de staaf in plaats van een paarse staaf. Extra kwartieren zijn lichtgroen. Waar achter de terugleverlijn geen staaf staat, heeft ze de tekstkleur van je thema, zodat je haar ook op een donker thema kunt lezen.
- **Geen tabbladen meer.** Het dashboard opent op het Overzicht. *Batterijen*, *Fasebewaking*, *Besparing*, *PID-regeling*, *Node-RED log*, *Tarief & prijsbewaking*, *Peak shaving*, *Installatie* en *Koppelingen* zijn nu subweergaven: je opent ze met de tegels onder *Instellingen & details* op het Overzicht, onder de bediening, en met de pijl linksboven ga je daarnaar terug. De kleur van de tegeliconen toont de status. Bestaande links en bladwijzers blijven werken (zie [Dashboard](#dashboard)). *Logging* heet nu *Node-RED log*.
- **Verplaatst en hernoemd.** *Batterijrendement* staat nu op *Batterijen* (was *Besparing*), *Fasetest batterijen* op *Fasebewaking* (was *Batterijen*). *Tariefbron* staat nu op *Tarief & prijsbewaking* (was het Overzicht); de tegel *Tariefbron* opent die. Peak shaving heeft een eigen weergave (stond op *Fasebewaking*). *Instellingen* is opgedeeld in *Tarief & prijsbewaking*, *Installatie* (installatiestappen, installatiecontrole, softwareversies) en *Koppelingen* (EV-stoptrigger, MQTT-aanvragen, meldingen).
- **Node-RED log.** De weergave toont de fouten en waarschuwingen van de laatste 10 minuten, en de tegel zegt binnen 2,5 minuut *draait niet* als Node-RED stopt. Een herstart van Home Assistant telt niet meer als fouten.
- **Eenfasige aansluiting.** De installatiecontrole waarschuwt niet meer over de ontbrekende sensoren van fase 2 en 3 als je huis één fase heeft en elke batterij op *L1* of *Own circuit* staat; *Fasen meten* zegt dan dat er niets te meten valt (zie [Zelftest bij installatie](#zelftest-bij-installatie)).
- **Statusvak van de prijsbewaking.** Het zei altijd dat er geen negatieve prijs aankwam; nu toont het de volgende, en waarom de prijsbewaking op *On* niet ingrijpt.
- **Salderen verwijderd.** HBC+ heeft er geen regel meer voor en gebruikt de terugleverprijs van de Grid Clock-feed zoals hij is. In Nederland blijven de prijzen gelijk. In België komen de kosten van je netbeheerder nu alleen bij de inkoopprijs; zonder leverancier kwamen ze ook bij de terugleverprijs, dus er kunnen minder *Sell*-periodes zijn en terugleveren kan minder besparing geven. Een leverancier zonder terugleverprijs toont er nu geen (zie [Inkoop- en terugleverprijs](#inkoop--en-terugleverprijs)).
- **UI eXtension in plaats van card-mod.** De opmaak van het dashboard komt nu van UI eXtension (UIX), dat vóór de kaarten laadt. Met card-mod miste het dashboard soms zijn kleuren en kaders, tot je een ander dashboard opende. card-mod werkt nog met v1.4, maar wordt niet meer onderhouden (zie [Van card-mod naar UI eXtension](installatie.nl.md#van-card-mod-naar-ui-extension)).

### De Node-RED-tabbladen bijwerken

*Nieuw in v1.4.* De knoppen staan op de weergave *Installatie*, onder *Softwareversies*, zodra de packages en het dashboard van v1.4 erin staan. Ze vervangen ook de tabbladen van v1.3 en ouder. Home Assistant laadt packagebestanden alleen bij het opstarten. Heb je ze gekopieerd maar nog niet herstart, dan staat dat op die plek, met een knop *Herstart Home Assistant*. Vanaf v1.4 zie je er ook de versie van de bestanden in de map als die nog niet geladen is; HBC+ kijkt elke 5 minuten. Ze werken alleen met de Node-RED-app (add-on) in Home Assistant. Draait Node-RED in Docker of op een andere machine, vervang de tabbladen dan [met de hand](installatie.nl.md#de-flows-met-de-hand-installeren). De installatiehandleiding heeft de [stappen met elke melding](installatie.nl.md#de-flows-installeren-met-de-knop).

1. Deploy of sluit open wijzigingen in de Node-RED-editor. HBC+ ziet alleen wat gedeployd is.
2. Druk op **Controleer Node-RED-tabbladen**. Dat leest alleen, en toont de versies, dubbele kopieën en alles wat het bijwerken in de weg staat.
3. Druk op **Werk Node-RED-tabbladen bij** en bevestig. Zonder controle doet deze knop eerst de controle en wijzigt hij niets; druk er nog een keer op als de controle *Klaar* zegt. De knop staat er niet als de tabbladen bij zijn; *Controleer Node-RED-tabbladen* haalt hem terug als er iets bij te werken is. Klopt de versie maar werkt een node anders dan in de release, dan noemt de controle hem en blijft de knop staan. Verschillen die er niet toe doen, zoals de plek van een node of een debug-node die aan staat, tellen niet mee. Het duurt hooguit 5 minuten, meestal ongeveer één. *Update bezig, even wachten* en een bewegende balk blijven staan tot het klaar is; herstart Home Assistant en Node-RED niet voor die tijd.

| Onderdeel | Wat er gebeurt |
| --- | --- |
| Je andere tabbladen | Blijven staan en starten niet opnieuw |
| Tabbladen van de oorspronkelijke HBC (CodeBob) | Verdwijnen, ook als ze uitgeschakeld zijn. Ze staan in de back-up |
| Servernode *HA System*, wachtwoorden en tokens | Blijven. Wachtwoorden en tokens staan niet in de back-up |
| Omgevingsvariabelen van een HBC+-tabblad, een uitgeschakeld tabblad | Blijven zoals je ze hebt ingesteld |
| Wijzigingen die je in HBC+-tabbladen maakte | Worden vervangen. Ze staan in de back-up, en vanaf de tweede keer bijwerken met de knop noemt de controle ze |

- **Batterijen.** Ze houden hun laatste commando terwijl de tabbladen herstarten, net als bij een deploy met de hand.
- **Als het niet lukt.** De nieuwe tabbladen moeten zich binnen 2,5 minuut melden, en de regellus moet draaien als die ervoor ook draaide. Anders stopt HBC+ de batterijen, zet de vorige tabbladen terug en stuurt een melding. Lukt dat ook niet, dan geeft de heartbeat-fallback de batterijen terug aan hun firmware.
- **Overstappen van HBC.** De controle noemt de tabbladen van de oorspronkelijke HBC, en het bijwerken vervangt ze door de HBC+-tabbladen, ook als er nog geen HBC+-tabbladen zijn. HBC+ herkent ze aan hun naam in HBC v4.15.1, met elk versienummer (*Home Battery Master Switch*, *Home Battery PID presets*, *Home Battery Start*, *Strategy Charge*, *Dynamic*, *Full stop*, *Partials*, *Self-consumption*, *Sell* en *Timed*), en aan wat erin staat. Een eigen tabblad met zo'n naam blijft staan. Heb je een HBC-tabblad hernoemd? Dan herkent HBC+ het niet: verwijder het met de hand. Volg [Overstappen van HBC](installatie.nl.md#overstappen-van-hbc) voor de andere stappen.
- **Terug.** *Zet de vorige tabbladen terug* verschijnt zodra er een back-up is. Die knop herstelt de HBC+-tabbladen van de laatste back-up, en de tabbladen van de oorspronkelijke HBC als die erin stonden. Helemaal terug naar HBC? Zie *Terug naar HBC* in [Overstappen van HBC](installatie.nl.md#overstappen-van-hbc). Andere tabbladen blijven zoals ze nu zijn. De packages houden hun nieuwe versie, dus HBC+ meldt dan dat de versies niet bij elkaar passen.
- **Back-ups.** De laatste vijf staan in `/config/hbc_plus_backup`. Ze bevatten al je flows als leesbare tekst, dus deel ze niet zonder ernaar te kijken.

### Nieuw in v1.4.1

*Uitgebracht op 31 december 2026*

- **Charge wisselt niet meer rond het laaddoel.** Het laden stopt op het doel en begint pas opnieuw als alle batterijen samen 3 % van hun maximum eronder zitten (zie [Charge en Sell](#charge-en-sell)).
- **Rustiger na een time-out.** Geeft een strategie niet binnen 1 seconde antwoord, dan draait de regellus 30 seconden lang hooguit eens per 3 seconden (zie [De regellus](#de-regellus)).
- **Geen valse meldingen bij een nieuwe installatie.** De installatiecontrole meldt niet meer dat de Strategy arbiter ontbreekt zolang je nog niet van strategie bent gewisseld, en buiten *Full control* is een ontbrekende heartbeat een waarschuwing in plaats van een fout (zie [Zelftest van de installatie](#zelftest-bij-installatie)). *Softwareversies* zegt niet meer dat Node-RED niet draait zolang Node-RED zijn status nog meldt.
- **Duidelijkere logboekregel.** De regel van *HBC health* in het HA-logboek zegt *in the 10 minutes before this entry* (in de 10 minuten vóór deze regel) in plaats van *in the last 10 minutes*: hij wordt één keer geschreven, als de status verandert, en daarna niet bijgewerkt.
- **HBC+ voor beginners.** *Info en handleidingen* op het Overzicht heeft een link naar deze handleiding in gewone taal, onder *Gebruikershandleiding*.

### Nieuw in v1.4.2

*In ontwikkeling — release gepland op een latere datum*

- **Energieoverzicht.** Een nieuwe weergave die laat zien waar je energie vandaan komt en waar die heen gaat: door een dag die je kiest, per dag voor de laatste 30 dagen en per maand voor de laatste 12 maanden (zie [Energieoverzicht](#energieoverzicht)).
- **Uurprijzen.** Voor leveranciers die per uur afrekenen: elk kwartier krijgt de gemiddelde prijs van zijn uur (zie [Uurprijzen en eigen vergoedingen](#uurprijzen-en-eigen-vergoedingen)).
- **Eigen vergoedingen.** Vul zelf de inkoopvergoeding, terugleverkosten en terugleverbonus van je contract in, als die van Grid Clock niet kloppen.
- **Release notes en changelog.** *Info en handleidingen* op het Overzicht heeft links naar allebei, met hun versie.
- **Ontladen tot 0 %.** *Stoppen met ontladen bij* (weergave Batterijen, bij de instellingen van elke batterij) gaat van 0 tot 80 % in plaats van vanaf 11 %, voor batterijen die je helemaal mag gebruiken. Voor Marstek blijft het advies 11 %. Een nieuwe installatie begint op 11 %. Onder 11 % toont het dashboard een waarschuwing (zie *Cutoff-capaciteiten* in deze handleiding).

### Bijwerken vanaf v1.4.1

1. **Packages:** vervang `hbc_battery.yaml`, `hbc_control.yaml`, `hbc_prices.yaml` en `hbc-plus-all-flows.json` in `packages/hbc_plus/`. Kies *Configuratie controleren* en herstart HA.
2. **Dashboard:** plak `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml` voor Engels) opnieuw in de raw-configuratie-editor.
3. **Flows:** druk op de weergave *Installatie* op *Controleer Node-RED-tabbladen* en daarna op *Werk Node-RED-tabbladen bij*. Zonder de Node-RED-app: verwijder elk tabblad waarvan de naam met *HBC+* begint, importeer `node-red/hbc-plus-all-flows.json` één keer en deploy.
4. **Uurprijzen** (optioneel): rekent je leverancier per uur af, zet dan *Uurprijzen* aan (zie [Uurprijzen en eigen vergoedingen](#uurprijzen-en-eigen-vergoedingen)).
5. **apexcharts-card** (optioneel): werk hem bij naar 3.0 of nieuwer om in *Energieoverzicht* een dag te kiezen.

De andere packages zijn niet veranderd, en je hoeft niets in te stellen. Had je het minimum van de ontlaadgrens in `hbc_control.yaml` zelf verlaagd? Dan gaat een waarde onder 11 % bij de eerste start één keer terug naar 11 %: stel *Stoppen met ontladen bij* opnieuw in op de weergave Batterijen. Kom je van v1.4.0? Volg dan [Bijwerken vanaf v1.4.0](#bijwerken-vanaf-v140) met de bestanden van v1.4.2.

### Bijwerken vanaf v1.4.0

1. **Maak een back-up** zoals in [Stap 1](installatie.nl.md#stap-1--back-up-maken).
2. **Packages:** vervang `hbc_battery.yaml`, `hbc_control.yaml` en `hbc-plus-all-flows.json` in `packages/hbc_plus/`. De andere bestanden zijn niet veranderd. Kies *Configuratie controleren* en herstart HA.
3. **Dashboard:** plak `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml` voor Engels) opnieuw in de raw-configuratie-editor.
4. **Flows:** druk op de weergave *Installatie* op *Controleer Node-RED-tabbladen* en daarna op *Werk Node-RED-tabbladen bij* (zie [De Node-RED-tabbladen bijwerken](#de-node-red-tabbladen-bijwerken)). Zonder de Node-RED-app: verwijder elk tabblad waarvan de naam met *HBC+* begint, importeer `node-red/hbc-plus-all-flows.json` één keer en deploy.
5. **Controle:** *Softwareversies* op de weergave *Installatie* zegt dat alle onderdelen in orde zijn.

Je hoeft niets in te stellen: de wijzigingen werken meteen.

### Bijwerken vanaf v1.3

1. **Maak een back-up** zoals in [Stap 1](installatie.nl.md#stap-1--back-up-maken).
2. **Packages:** vervang de map `packages/hbc_plus/`, zoals in [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken), en houd `hbc_config.yaml`. Kies *Configuratie controleren* en herstart HA.
3. **Dashboard:** plak `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml` voor Engels) opnieuw in de raw-configuratie-editor.
4. **Flows:** druk op de weergave *Installatie* op *Controleer Node-RED-tabbladen* en daarna op *Werk Node-RED-tabbladen bij* (zie [De Node-RED-tabbladen bijwerken](#de-node-red-tabbladen-bijwerken)). Zonder de Node-RED-app, of als de knop niet werkt: verwijder elk tabblad waarvan de naam met *HBC+* begint **vóór** je importeert, en deploy nog niet. Importeer daarna `node-red/hbc-plus-all-flows.json` één keer en deploy. Node-RED kan een tabblad niet vervangen: staan de oude er nog, dan krijg je kopieën, en die leggen de aansturing van de batterijen stil.
5. **Opmaak:** vervang card-mod door UI eXtension, zoals in [Van card-mod naar UI eXtension](installatie.nl.md#van-card-mod-naar-ui-extension).
6. **Controle:** *Softwareversies* op de weergave *Installatie* zegt dat alle onderdelen in orde zijn. Tot het laatste onderdeel erin staat, kan HBC+ melden dat de versies niet bij elkaar passen.
7. **Optioneel:** zet *Extra kwartieren toevoegen indien nodig* aan (Overzicht, control mode *Price*, onder *Goedkope periodes*), *Energie bewaren voor dure uren* (zelfde plek, onder *Dure periodes*; heb je zonnepanelen, stel dan eerst de zonvoorspellingen van vandaag en morgen in) of *Stoppen als het doel is bereikt* (control mode *Manual* met *Charge* of *Sell*, onder *Daarna overschakelen naar*).

Alle drie de schakelaars staan standaard uit: Price maakt dan dezelfde keuzes als in v1.3 (in België zonder leverancier kunnen de *Sell*-periodes anders zijn, zie hierboven), en Charge en Sell beginnen opnieuw zoals voorheen. Kom je van v1.3.0 of v1.3.1? Lees dan ook stap 5 van [Bijwerken vanaf v1.3.1](#bijwerken-vanaf-v131), over strategie-aanvragen via MQTT.

## Nieuw in HBC+ v1.3

*Uitgebracht op 22 december 2026*

- **Zes packagebestanden in plaats van zeven.** De packagebestanden staan nu in een eigen map, `packages/hbc_plus/`: `hbc_control.yaml` (regellus, Strategy arbiter, heartbeat, meldingen), `hbc_prices.yaml` (Grid Clock-feed, prijsbewaking, Batterijplan), `hbc_deadline_charge.yaml`, `hbc_battery.yaml` (fasebewaking, zelftest, kalibratie), `hbc_savings.yaml` (besparing, verbruiksvoorspelling) en `hbc_dashboard.yaml` (dashboardhelpers, uitleg). `hbc_config.yaml` blijft in `packages/` en blijft van jou. Een update vervangt de hele map `hbc_plus/`, zodat er geen oud bestand achterblijft; *HBC+ health* waarschuwt als dat toch gebeurt. De entiteit-id's zijn niet veranderd.
- **F3 — Eén meldingsinstelling.** Elke HBC+-melding gaat via `script.hbc_notify`. Waar ze heen gaan stel je één keer in, bij *Notify targets* op de subweergave *Koppelingen*: één of meer notify-acties, met komma's gescheiden; leeg betekent `notify.notify`. Ernaast staat een knop *Send a test notification*. Eerder stelde je dit op zes plekken in.
- **F5 — Strategie-aanvragen vanuit Home Assistant.** Met `script.hbc_strategy_hold` en `script.hbc_strategy_release` kunnen automatiseringen en andere projecten via de Strategy arbiter een strategie vasthouden, met een time-out, zonder Node-RED (zie [Strategie-aanvragen vanuit Home Assistant](#strategie-aanvragen-vanuit-eigen-flows-en-home-assistant)). Ook via MQTT (`hbc/arbiter/request`); actieve holds staan op het Overzicht (`sensor.hbc_strategy_holds`).
- **F4 — Batterijkalibratie.** Een batterij die 14 dagen niet vol is geweest, laadt HBC+ één keer tot 100 % in het goedkoopste blok na middernacht, met Charge Deadline; de laadgrens gaat die nacht naar 100 % en daarna terug (zie [Batterijkalibratie](#batterijkalibratie)). Standaard aan (*Auto*).
- **F1 — Besparing.** Een nieuw tabblad *Savings*: wat je energie kostte met de batterijen vergeleken met zonder, per dag, maand en jaar, gesplitst in opgeslagen PV en laden van het net (zie [Besparing en rendement](#besparing-en-rendement)).
- **Dashboard.** Een nieuwe indeling (`packages/hbc_plus/hbc_dashboard.yaml`, nieuw): zeven tabbladen (Overview, Batteries, PID Control, Phase guard, Savings, Settings, Logging). Het Overzicht bevat wat de tabbladen *Prices*, *Charge & Sell* en *Timed & Dynamic* deden. Je kiest in twee stappen: **Control mode** (*Manual*, *Schedule*, *Price* of *External*, met *HELIOS* of *Batterijplan*) en, bij *Manual*, de modus (*Self-consumption*, *Solar only*, *Charge*, …). Elk tabblad toont de badges *Health*, *Controller* (wie nu beslist: HBC+, Battery, Manual, Batterijplan of HELIOS), *Control mode*, *Strategy* (wat er nu draait, in gewone woorden) en *Time*. *Dashboard mode*, aan na elke herstart, toont alleen het belangrijkste; staat die uit, dan kiezen de badges *Batterijen*, *Prijzen* en *Strategieën* wat de derde kolom toont. Meldingen zijn één regel; tik erop voor de details. Een regel *Override* zegt wanneer een hold, de EV-stoptrigger, de prijsbewaking of een fase-overbelasting een andere strategie laat draaien dan jouw keuze. *Battery calibration* staat op de subweergave Batteries, *Notifications* op de subweergave Koppelingen, *Held by* op het Overzicht zolang een hold actief is, en de prijsgrafiek onder *Prijzen* heeft een legenda: Cheap, Regular, Expensive (de huidige markering vet), de kleuren voor negatieve prijzen als die voorkomen, het huidige kwartier en, met aparte terugleverprijzen, de lijn van de terugleverprijs. De strategie-optie *Self-test* is alleen voor de zelftest bij installatie, dus het dashboard biedt hem niet aan.
- **Nederlands dashboard.** `dashboards/hbc_plus.nl.yaml` is hetzelfde dashboard in het Nederlands: dezelfde tabbladen, entiteiten en URL. Plak het in plaats van `hbc_plus.yaml` als je liever Nederlands hebt; de namen van modi en strategieën, en entiteitnamen uit de packages, blijven Engels.
- **Managed by HELIOS.** Met control mode *External* (strategie *Helios*) zegt de badge *Control mode* *Helios* (de badge *Controller* blijft *HBC+*), en bij *External* kleurt een grafiek onder *Prijsmarkeringen die HELIOS gebruikt* de komende kwartieren naar de strategie die HELIOS had gepland (`input_number.helios_optimizer_energy_plan`, attribuut `plan`, `strategy`) in de HELIOS-kleuren (NOM-A/B/Z als NOM, NOM-CS/CN/CZ als NOM-C, NOM-DZ als NOM-D; een onbekende strategie is rood), met een legenda en de geplande strategie in de tooltip; voorbije kwartieren tonen de sub-strategie die HELIOS echt draaide (Recorder-historie van `input_select.helios_optimizer_hbc_sub_strategy` zolang de strategie *Helios* was), andere voorbije kwartieren zijn donkergrijs (*Niet gestuurd*). Zonder HELIOS-plan tonen de komende staven de gewone prijsmarkeringen. Alleen weergave.
- **Duidelijker *HBC+ is not steering the batteries*.** Is `sensor.p1_meter_power` niet beschikbaar of kwam er al meer dan 5 minuten geen nieuwe waarde, dan zegt de melding dat en wijst ze naar de P1-meter en zijn integratie (HBC+ draait alleen een regelcyclus bij een P1-update), in plaats van *Check that Node-RED runs*. Zolang HBC+ niet stuurt, zijn *Managed by Batterijplan (Live)* en *Managed by HELIOS Optimizer (Live)* verborgen: die sturen dan ook niet.
- **F2 — Gemeten rendement.** `sensor.hbc_round_trip_efficiency` over 7 dagen, en een voorgesteld *Minimaal prijsverschil* dat je met één knop overneemt. Optioneel koppelt Price op wat een kWh na verliezen echt oplevert (*Price gebruikt gemeten rendement*, standaard uit).
- **F6 — Vermogenssetpoint voor Charge en Sell.** Een flow die *Charge* of *Sell* aanroept, kan een totaalvermogen meegeven in `msg.power_setpoint`; de batterijen draaien dan op dat vermogen in plaats van op hun maximum, binnen de faseregels en de netgrens (zie [Charge en Sell](#charge-en-sell)). Bedoeld voor een HELIOS-flow die het vermogen uitvoert dat Helios plande. Zonder setpoint verandert er niets.
- **F7 — Versiecheck.** Elk HBC+-tabblad meldt nu zijn HBC+-versie, en de packages hebben `sensor.hbc_package_version`. *HBC+ health* vergelijkt die elke 30 s: een tabblad van een andere versie, een ontbrekend tabblad of packages van een andere versie geven de waarschuwing *HBC+ version mismatch* (in `sensor.hbc_health`, dus de dashboardmelding toont hem) en de attributen `version_ok` en `version_issues`. Een mix van oude en nieuwe flows leek eerder in orde en faalde op vreemde manieren, bijvoorbeeld een oud Dynamic-tabblad dat geen prijzen vond.
- **F8 — Zelftest bij installatie.** Eén knop op de subweergave *Fasebewaking* (in v1.3 op *Batteries*) controleert de installatie (P1, batterij-entiteiten, mastermodus, heartbeat, Node-RED, prijssensor, meldingsdoelen) en meet per batterij op welke fase ze is aangesloten. Een gemeten fase die afwijkt van de fasekaart wordt getoond, en pas toegepast als je op *Apply phase map* drukt (zie [Zelftest bij installatie](#zelftest-bij-installatie)).
- **F9 — Voorspelling huisverbruik.** HBC+ leert per kwartier hoeveel het huis gebruikt (werkdagen en weekenddagen apart) en voorspelt de komende 24 uur. Optioneel laadt Price alleen wat de dure kwartieren nodig hebben, in de goedkoopste kwartieren ervóór (*Price gebruikt verbruiksvoorspelling*, standaard uit; zie [Voorspelling huisverbruik](#voorspelling-huisverbruik)).
- **F10 — Aangestuurd door Batterijplan.** Als Batterijplan (Live) Price aanstuurt, laat het dashboard dat zien: de badge *Control mode*, een regel *Managed by Batterijplan (Live)* met zijn actie, en de prijsgrafiek in de kleuren van zijn plan (zie [Aangestuurd door Batterijplan](#aangestuurd-door-batterijplan)). Je zet *Live* van Batterijplan aan en uit in HBC+: control mode *External* (de tegel heette *HELIOS*), daarna *HELIOS* of *Batterijplan*. De aanwijzer zit in `hbc_prices.yaml`; zonder Batterijplan verandert er niets.
- **Updatecheck.** Heeft GitHub een nieuwere HBC+-release dan jouw packages, dan toont het Overzicht onder *Status & control* de melding *HBC+ vX.Y.Z is available*, met jouw versie en een link naar de release notes. Home Assistant vraagt de nieuwste release bij het opstarten en daarna elke 6 uur op bij GitHub (`sensor.hbc_latest_version`); `binary_sensor.hbc_update_available` vergelijkt die met `sensor.hbc_package_version`. Alleen gepubliceerde releases tellen, geen pre-releases. Er gaat niets mee behalve de vraag zelf: geen account, token of persoonlijke gegevens. Zonder internet blijft de melding gewoon weg.
- **Versiecheck per onderdeel.** Elk packagebestand heeft nu een eigen versie (`sensor.hbc_version_<bestand>`), en *HBC+ health* vergelijkt die elk met de flows: één oud of ontbrekend packagebestand geeft *HBC+ version mismatch*, met de naam van het bestand. Het dashboard controleert zichzelf: is het van een andere release dan je packages en flows, dan toont het Overzicht onder *Status & control* de melding *Dashboard vX does not match HBC+ vY*. Het nieuwe statusvak *Softwareversies* op de subweergave Installatie (*Toon details softwareversies*) toont elk onderdeel met zijn versie; een onderdeel van een andere release staat in rood. `sensor.hbc_package_version` is nu de nieuwste geïnstalleerde versie (zie [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken)). De details bij *Softwareversies* tonen ook de vijf Marketplace-onderdelen die HBC+ nodig heeft (Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row, browser_mod) met de geïnstalleerde en de nieuwste versie; een ontbrekend onderdeel staat in het statusvak *Softwareversies* (`sensor.hbc_marketplace`). Onder *Apps* staat ook of MQTT ingesteld en verbonden is en of Node-RED draait, en, met de Supervisor, de versie van de apps Mosquitto broker en Node-RED; het statusvak *Softwareversies* waarschuwt als MQTT of Node-RED niet werkt (`sensor.hbc_apps`).
- **Kop Strategie & bediening.** Onder *Status & bediening* op het Overzicht opent de kop *Strategie & bediening* een popup die zegt dat dit deel waarschuwingen, fouten en informatie toont, en dat je op een item klikt voor meer details.
- **Nieuwere versies van wat HBC+ gebruikt.** Heeft een Marketplace-onderdeel, de app Mosquitto broker of Node-RED, of Batterijplan of HELIOS een nieuwere versie, dan toont *Status & bediening* op het Overzicht een blauwe regel; tik erop voor de lijst (`sensor.hbc_component_updates`).
- **Charge Deadline volgt Price en Schedule.** Draait Price Charge Deadline in zijn goedkope periodes, of staat een Schedule-tijdvak op Charge deadline, dan vullen *Laden vanaf* en *Klaar om* zich vanzelf met de goedkope uren of met *Van* en *Tot* van het tijdvak, en verbergt het dashboard ze. Een goedkoop blok of tijdvak dat over middernacht loopt (23:00–03:00), blijft nu één geheel, zodat het plan over de hele nacht doseert in plaats van vóór 23:59 klaar te willen zijn (zie [Charge Deadline](#charge-deadline)).
- **Duidelijkere probleemmelding.** De melding *HBC+ keeps logging errors* toont hoe lang geleden het laatste bericht was, een regel *Fix* bij bekende problemen (een ontbrekende entiteit, een versieverschil, een mislukte Modbus-write, een batterij die commando's negeert, een verbroken HA-verbinding, een time-out), en wordt blauw met het tijdstip waarop ze verdwijnt zodra er geen nieuwe berichten meer komen. Eerder bleef ze na je oplossing nog 10 minuten rood. De fix staat ook in `sensor.hbc_health` (attribuut `hint`) en in de notificatie.
- **Fix: verbinding met Home Assistant kwijt.** Verliest Node-RED de verbinding met Home Assistant, dan faalt elke node die HA aanroept met `NoConnectionError`. Dat gaf een reeks *Unhandled exception*-fouten, meestal van *HBC+ Strategy Timed >> Render settings*, zodat de melding naar Timed wees. Nu is het één waarschuwing, *No connection to Home Assistant since HH:MM*, zodra de verbinding 3 minuten weg is (korte onderbrekingen, zoals HA dat even te druk is, geven geen waarschuwing), elke 5 minuten herhaald zolang het duurt, met een regel *Fix*: bekijk het log van Home Assistant en van Node-RED rond dat tijdstip. HBC+ pakt het vanzelf weer op zodra de verbinding terug is. Schedule, Charge deadline en de PID-instellingen slaan het verversen van hun instellingen over zolang er geen verbinding is en houden de laatste instellingen.
- **Fix: grafiek PID analysis.** Op het tabblad PID Control kon de grafiek *PID analysis* *Unable to load history: Invalid start_time* tonen. Hij vroeg maar 90 s geschiedenis op, en Home Assistant weigert een starttijd die later ligt dan zijn eigen klok, dus een telefoon of computer waarvan de klok meer dan 90 s voorliep op de HA-server brak de grafiek. Hij toont nu de laatste 6 minuten. Plak het dashboard opnieuw om deze fix te krijgen.
- **Fix: Grid Clock onder een andere naam.** Elke tariefbron waarvan de naam met *Grid Clock* begint (*Grid Clock feed*, *Grid Clock BE*, …) leest nu de Grid Clock-feed. Eerder gaf zo'n oudere naam geen prijzen.
- **Fix: Node-RED-stap bij een nieuwe installatie** (ook in v1.2.1). Het dashboard kon *Step 3 — Setup Node-RED* blijven tonen terwijl de flows gedeployed waren, omdat Node-RED 2 seconden na de eerste deploy nog niet met Home Assistant verbonden was. HBC+ meldt Node-RED nu als klaar telkens wanneer het met Home Assistant verbindt.
- **Fix: fasebewaking op Monitor zet de batterijen niet meer stil** (ook in v1.2.2). Een fase die overbelast bleef met de batterijen als meeveroorzaker, zette de strategie ook op *Monitor* op *Full stop*, terwijl Monitor belooft niets te veranderen. Daardoor stopten de batterijen tijdens het in bedrijf nemen als een limiet te laag stond, bijvoorbeeld als de auto en de batterijen tegelijk laadden. Op *Monitor* meldt HBC+ nu alleen wat hij gedaan zou hebben (*HBC+: phase overload (Monitor)*); *Full stop* volgt alleen op *Enforce*. De melding op de subweergave Phase guard zegt dat nu ook.
- **Updatemelding per onderdeel.** Elke release bevat `versions.json`, met de versie van elk onderdeel. Home Assistant leest die mee met de releasecheck. Is een onderdeel ouder dan de nieuwste release van jouw versielijn, bijvoorbeeld één bestand van een patchrelease dat je niet kopieerde, dan zegt het Overzicht *Not every part of HBC+ vX.Y.Z is installed* en noemt de onderdelen, het dashboard inbegrepen. Nieuw: `sensor.hbc_release_manifest`, `sensor.hbc_outdated_parts`.
- **Marktprijs voor andere flows.** Met de tariefbron *Grid Clock* heeft elke regel in `marks` van `sensor.hbc_energy_prices_data` naast `price` (inkoop) en `sell` ook `market`: de kale day-ahead-prijs, uit `spot` van de feed; `null` bij elke andere bron. Nieuw: `sensor.hbc_energy_market_price_now`; de gedeelde prijsophaling geeft `data_all.market` terug. Voor flows zoals HELIOS; Price gebruikt hem zelf niet (zie [Inkoop- en terugleverprijs](#inkoop--en-terugleverprijs)).
- **Fix: package laadde niet.** Vijf packages hadden elk een eigen `recorder: exclude:`. Home Assistant staat dat maar in één package toe en weigerde `hbc_control.yaml` (*duplicate key 'exclude'*), zodat de helpers en sensors daarvan ontbraken. Alle uitsluitingen staan nu in `hbc_control.yaml`. Heb je een eigen `recorder: exclude:` in `configuration.yaml`? Zie [Problemen oplossen](#problemen-oplossen).
- **Maandpiek volgen.** Voor een capaciteitstarief: ligt de kwartierpiek van de afname deze maand meer dan een ingestelde bandbreedte boven de afnamegrens, dan verhoogt HBC+ de grens voor de rest van de maand naar die piek. Zo besteden de batterijen geen energie meer aan een piek die al aangerekend is; op de 1e komt je eigen grens terug. Standaard uit, op de subweergave Peak shaving onder *Maximale afname* (zie [Geavanceerde instellingen](#geavanceerde-instellingen)). Heeft `sensor.p1_meter_peak_demand_current_month` nodig (een HomeWizard P1 heeft die; andere meters: optie C in `hbc_config.yaml`).
- **Kwartierbudget (CAPTAR).** Voor het Vlaamse capaciteitstarief: *Soort grens* *Quarter budget* houdt de gemiddelde afname van elk kwartier binnen de afnamegrens in plaats van elk moment, zodat korte pieken door mogen als het kwartier ze kan opvangen en Charge gebruikt wat het kwartier nog over heeft. Standaard aan als je Grid Clock-netbeheerder Fluvius is (zie [Geavanceerde instellingen](#geavanceerde-instellingen)).
- **Info-pop-ups met een link naar de handleiding.** Tik op een grijze kop op het dashboard en er opent een pop-up met een korte uitleg; elke pop-up eindigt met een link naar het bijbehorende stuk van deze handleiding. Heeft **browser_mod** uit Marketplace nodig (zie [Voor je begint](installatie.nl.md#marketplace-dashboard-en-prijzen)).
- **Controller-knoppen hernoemd.** De rij *Controller* op het Overzicht zegt nu **HBC+**, **Batterij** (*Marstek control*) en **Handmatig** (*Manual control*), en de badge *Controller* zegt hetzelfde: *Battery* of *Manual* als de firmware beslist (het was *Marstek*). Badge en knop delen een icoon: een stuur voor *HBC+*, een batterij met pijlen voor *Batterij*, een wijzende hand voor *Handmatig*, een batterij met klok voor *Batterijplan* en een robot voor *HELIOS*.
- **Netto SoC.** Elke SoC die HBC+ toont of vraagt, is nu netto SoC: 0 % bij de ontlaadgrens van een batterij (de reserve die hij houdt), 100 % bij zijn laadgrens. Dat geldt voor de batterijkaarten op het Overzicht als ze op *Netto SoC* staan (standaard tonen ze de bruto SoC van de batterij, zie hieronder), *Resterende batterij-energie* (*02:10 hours (2.25 kWh · 50%)*), de statusvakken van *Charge* en *Sell*, en de velden *Charge until SoC*, *Sell until SoC* en *Deadline target SoC*, die Node-RED nu vergelijkt met de netto SoC van alle batterijen samen (`sensor.hbc_battery_fleet_usable_soc`). Onder de ontlaadgrens tonen de batterijkaarten en *Resterende batterij-energie* een negatief percentage. *Sell until SoC* loopt nu van 0 tot 99 % (was 11–80 %), *Charge until SoC* en *Deadline target SoC* van 1 tot 100 % (was 15–100 %). Zie [Charge en Sell](#charge-en-sell); controleer je waarden als je bijwerkt.
- **Bruto SoC op het Overzicht.** De badge naast *Batterijwaarden* (kolom Batterijen) wisselt de batterijkaarten tussen de bruto SoC van de batterij zoals de Marstek die meldt (*Bruto SoC*, standaard) en netto SoC (*Netto SoC*), `input_boolean.hbc_show_usable_soc`. Alleen weergave: HBC+ werkt altijd met netto SoC.
- **Wat nu draait, heeft een blauw kader.** Op het Overzicht heeft de kaart van wat nu draait het blauwe kader van een gekozen knop: de prijsklasse van het huidige kwartier (*Price*), het actieve tijdvak (*Schedule*, waarvan de tijdvakken A–E en *Rest van de dag* nu elk een eigen kaart hebben) en, in de kolom *Strategieën*, de strategie die draait (bij *Price*, *Schedule* of *External*). In *Dashboard mode* toont de kolom *Strategieën* alleen die strategie; Self-consumption, Solar only, Zero import, Standby en Stop, die daar geen instellingen hebben, verschijnen als één blauwe kaart met een korte uitleg. De kolom *Strategieën* verschijnt nu ook bij *External*. In het statusvak van *Schedule* staan de namen van de tijdvakken vet en hun standen grijs.
- **Info en handleidingen.** De links naar de handleiding, *HBC+ voor beginners* (sinds v1.4.1), *Release notes* en *Changelog* (sinds v1.4.2, met hun versie), *Problemen oplossen*, *Probleem melden* en *Nieuwe functie voorstellen* (beide openen een formulier op GitHub, waarvoor je een GitHub-account nodig hebt), de GitHub-ster en de *Ko-fi*-steunknop staan onderaan de derde kolom op het Overzicht, onder *Batterijen*, *Prijzen* of *Strategieën*, welke hij ook toont. Ze staan er alleen zolang de badge *Info en handleidingen*, naast *Strategieën*, aan is (standaard uit); is geen van de drie open, dan staat het blok er los. Het getal tussen haakjes achter *Probleem melden* en *Nieuwe functie voorstellen* is hoeveel er openstaan op GitHub; klik op het getal om die lijst te openen, of op de tekst voor het formulier. Home Assistant vraagt dat op bij het opstarten en elke 6 uur, zonder account of persoonlijke gegevens; zonder antwoord staat er geen getal. De *Ko-fi*-knop toont het aantal supporters; supporters die dat goed vinden, staan er met hun naam onder.
- **Volgend kwartier.** Onder *Nu* op het Overzicht (Dashboard mode, *Controller* op *HBC+*) toont de tegel *Volgend kwartier* de strategie voor het volgende kwartier, vanaf welk tijdstip, en waarom: het Schedule-tijdvak (of *buiten de perioden*), de prijsklasse onder Price met de koopprijs van dat kwartier (*normale prijs (23.4 ct/kWh)*, v1.4), *ongewijzigd (23.4 ct/kWh)* bij een strategie die je zelf kiest (Manual), of *plan van HELIOS* (`sensor.hbc_next_quarter_strategy`). Een hold van de Strategy arbiter en de price guard worden niet voorzien.
- **Overal statusvakken.** Elk onderdeel van het dashboard begint met een gekleurd vak dat in woorden zegt hoe het ervoor staat, met *label:*-regels vet en hun waarden grijs: de control modes (*Nu: Gewoon kwartier · Self-consumption*, het volgende goedkope en dure blok), Charge, Charge Deadline en Sell (doel, wat er nog over is, wat er daarna draait), de tariefbron, PID-regeling, *Instellingen fasebewaking* op de subweergave Fasebewaking, de netgrenzen op de subweergave Peak shaving, *Installatie* en *Softwareversies* op de subweergave Installatie, *Meldingen* en *EV-stoptrigger* op de subweergave Koppelingen, en *Instellingen prijsbewaking* op de subweergave Prijsbewaking. Instellingen die je zelden wijzigt, zijn ingeklapt (*Grenzen*, *Versterking*, *Instellingen* per batterij, …); opengeklapte details klappen na 5 minuten weer dicht.
- **Een ontbrekende controller stopt de batterijen.** Bij control mode *External* noemt de badge *Control mode* de gekozen controller (*Helios* of *Batterijplan*). Is Batterijplan niet geïnstalleerd of blijft zijn *Live* uit, dan draait HBC+ *Full stop* tot Batterijplan kan sturen (`binary_sensor.hbc_batterijplan_issue`); heeft HELIOS geen bruikbaar plan (niet geïnstalleerd, geen of een onbekende substrategie, of meer dan 45 minuten niets geschreven: `binary_sensor.hbc_helios_plan_ok` uit), dan draait het tabblad *HBC+ Strategy Helios* *Full stop* tot HELIOS een nieuw plan schrijft. De flow en het dashboard gebruiken die ene sensor, dus ze zijn het altijd eens. De badge *Controller* zegt dan *HBC+* en de gekozen knop krijgt een rode rand (Batterijplan) of het Overzicht legt het uit (HELIOS). Staan beide knoppen uit, dan draait HBC+ zelf Price en zegt de badge *Control mode* *Price*.
- **HELIOS-strategieflow hoort bij HBC+.** Het tabblad *HBC+ Strategy Helios* (`02 strategy-helios (HBC+).json`) vervangt de HELIOS-placeholder en zit, zoals elk HBC+-tabblad, in `hbc-plus-all-flows.json` en in de versiecontrole.
- **Eenheden.** Prijzen staan in `ct/kWh` en prijsverschillen in `ct` (was `cents/kWh` en `cents`). Home Assistant begint nieuwe langetermijnstatistieken voor de prijssensoren waarvan de eenheid veranderde.
- **Release-zip.** Vanaf v1.3 heeft een release onder *Assets* **hbc-plus-vX.Y.Z.zip**, met alleen wat je installeert (zie [Installatie](#installatie)).

### Bijwerken vanaf v1.3.1

1. **Maak een back-up** zoals in [Stap 1](installatie.nl.md#stap-1--back-up-maken).
2. **Packages:** vervang de map `packages/hbc_plus/`, zoals in [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken), en houd `hbc_config.yaml`. Elk bestand is gewijzigd, behalve `hbc_prices.yaml`. Kies *Configuratie controleren* en herstart HA.
3. **Flows:** elke flow is nieuw. Verwijder elk tabblad waarvan de naam met *HBC+* begint, importeer `node-red/hbc-plus-all-flows.json` en deploy.
4. **Dashboard:** plak `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml` voor Engels) opnieuw in de raw-configuratie-editor.
5. **Gebruik je strategie-aanvragen via MQTT (`hbc/arbiter/request`)?** Die staan sinds v1.3.2 standaard uit: zet *MQTT-aanvragen toestaan* aan op de subweergave *Koppelingen*, anders weigert HBC+ ze. Aanvragen vanuit Home Assistant zelf blijven werken.
6. **Draai de installatiecontrole** op de subweergave *Installatie*. Die heeft twee nieuwe regels: *Time zone* en *Shared phase*.

In de eerste week zakt het batterijrendement stap voor stap een paar procent: het gebruikt nu het AC-vermogen van de batterijen, dus de verliezen van de omvormer tellen mee. Het voorgestelde minimale prijsverschil gaat mee omhoog. Het rendement per batterij verschijnt na 6 dagen.

### Bijwerken vanaf v1.2

1. **Back-up maken** zoals in [Stap 1](installatie.nl.md#stap-1--back-up-maken).
2. **Packages:** v1.3 heeft zes packagebestanden, in een eigen map: `packages/hbc_plus/`. Verwijder elk HBC+-packagebestand van v1.2 uit de map `packages/` van HA (`hbc_control.yaml`, `hbc_deadline_charge.yaml`, `hbc_heartbeat.yaml`, `hbc_phase_guard.yaml`, `hbc_gridclock.yaml`, `hbc_price_guard.yaml`, `hbc_strategy_arbiter.yaml`), maar **houd `hbc_config.yaml`**: dat is van jou. Kopieer daarna de map `hbc_plus/` naar de map `packages/` van HA. Een oud bestand naast de nieuwe geeft dubbele sleutels en *Setup of package … failed* bij het controleren van de configuratie, die het bestand noemt; *HBC+ health* noemt de meeste ook (*old package file: delete it*), maar niet `hbc_strategy_arbiter.yaml`. Nieuw in v1.3: meldingen, batterijkalibratie, besparing, de zelftest, de verbruiksvoorspelling, de Batterijplan-aanwijzer en de dashboardhelpers; elk bestand heeft een eigen versie. *Configuratie controleren* en HA herstarten. Je instellingen blijven: de entiteit-id's zijn niet veranderd.
3. **Flows:** verwijder elk tabblad waarvan de naam met *HBC+* begint, importeer `node-red/hbc-plus-all-flows.json` en deploy, zoals in [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken). Nieuw tabblad *HBC+ Self-test v1.4.2*; de Strategy arbiter kent de aanvrager `selftest` (prioriteit 90).
4. **Dashboard:** maak het *Alleen beheerder* (zie [Stap 4](installatie.nl.md#stap-4--dashboard)), installeer **fold-entity-row** en **browser_mod** via Marketplace (zie [Voor je begint](installatie.nl.md#marketplace-dashboard-en-prijzen); browser_mod heeft ook een herstart en *Integratie toevoegen* → *Browser Mod* nodig) en herlaad de browser, plak dan `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml` voor Engels) opnieuw in de raw-configuratie-editor. De indeling is nieuw (zie [Dashboard](#dashboard)); je strategie komt terug als control mode en modus. *Dashboard mode* staat aan na elke herstart: zet die uit met zijn badge om alle instellingen te zien.
5. **Meldingen:** had je een eigen notify-actie ingesteld (bijvoorbeeld `notify.mobile_app_<telefoon>`)? Zet die bij *Notify targets* op de subweergave *Koppelingen* en druk op *Stuur een testmelding*.
6. **Draai de zelftest** één keer: *Fasebewaking* → *Fasetest batterijen* → *Fasen meten* (die draait eerst de installatiecontrole van de subweergave *Installatie*).
7. **Controleer je SoC-doelen.** *Charge until SoC*, *Sell until SoC* en *Deadline target SoC* zijn nu netto SoC (0 % bij de ontlaadgrens, 100 % bij de laadgrens). Reken een oude waarde om met (oud − ontlaadgrens) ÷ (laadgrens − ontlaadgrens) × 100: met grenzen van 11–100 % wordt een oude 30 % nu 21 %.

## Nieuw in HBC+ v1.2

*20 november 2026*

v1.2 maakt HBC+ klaar voor het einde van salderen in Nederland op 1 januari 2027: vanaf dan levert een teruggeleverde kWh minder op dan een afgenomen kWh kost.

- **F6 — Grid Clock-feed.** De *Tariff data source* *Grid Clock* leest nu all-in inkoop- en terugleverprijzen per kwartier voor je eigen leverancier uit een openbare feed, zonder token (zie [Grid Clock-feed](#grid-clock-feed)).
- **F7 — Inkoop- en terugleverprijs.** Elk kwartier heeft naast de inkoopprijs een terugleverprijs; Dynamic waardeert *Sell* met de terugleverprijs; nieuw zijn `sensor.hbc_energy_export_price_now` en een terugleverlijn in de grafiek (zie [Inkoop- en terugleverprijs](#inkoop--en-terugleverprijs)).
- **Grid Clock-integratie niet meer nodig.** De optie *Grid Clock* leest niet meer uit de Grid Clock-integratie; ze gebruikt nu de Grid Clock-feed.
- **F8 — Prijsbewaking.** Stopt met terugleveren en laadt juist bij negatieve prijzen, met signalen voor een PV-begrenzer (zie [Prijsbewaking (price guard)](#prijsbewaking-price-guard)).
- **Nieuwe indeling van het dashboard.** Negen tabbladen in de volgorde waarin je ze gebruikt: Overview, Prices, Charge & Sell, Timed & Dynamic, Phase guard, PID Control, Batteries, Settings en Logging (zie [Dashboard](#dashboard)). De adressen van de tabbladen blijven gelijk, dus links en bladwijzers blijven werken.
- **Logo.** HBC+ heeft een logo, in de kop van het dashboard en bovenaan de README. Kopieer `www/hbc-plus/` naar de map `www/` van HA (zie [Stap 2](installatie.nl.md#stap-2--home-assistant-packages)); alle logobestanden staan in `assets/logo/`.
- **v1.2.2 — Fasebewaking op Monitor zet de batterijen niet meer stil.** Een fase die overbelast bleef met de batterijen als meeveroorzaker, zette de strategie ook op *Monitor* op *Full stop*, terwijl Monitor belooft niets te veranderen. Op *Monitor* meldt HBC+ nu alleen wat hij gedaan zou hebben (*HBC+: phase overload (Monitor)*); *Full stop* volgt alleen op *Enforce*. Bijwerken vanaf v1.2.1: kopieer `packages/hbc_phase_guard.yaml` opnieuw, herstart HA en plak het dashboard opnieuw; de flows zijn niet veranderd.

Met de standaardinstellingen werkt v1.2 precies als v1.1. Offline gecontroleerd: met terugleverprijs = inkoopprijs geeft Dynamic in 96 prijslijsten dezelfde markeringen, strategie en spreads, en met de prijsbewaking op Off is de strategiekeuze voor elke strategie gelijk.

### Bijwerken vanaf v1.1

1. **Back-up maken** zoals in [Stap 1](installatie.nl.md#stap-1--back-up-maken).
2. **Packages:** kopieer alle bestanden uit `packages/` behalve `hbc_config.yaml` (dat is van jou). Twee zijn nieuw (`hbc_gridclock.yaml`, `hbc_price_guard.yaml`); `hbc_control.yaml` is gewijzigd. Nieuw: kopieer `www/hbc-plus/` naar de map `www/` van HA (het logo in de dashboardkop). *Configuratie controleren* en HA herstarten.
3. **Flows:** verwijder elk tabblad waarvan de naam met *HBC+* begint, importeer `node-red/hbc-plus-all-flows.json` en deploy, zoals in [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken).
4. **Dashboard:** plak `dashboards/hbc_plus.yaml` opnieuw in de raw-configuratie-editor. De tabbladen zijn nieuw (zie [Dashboard](#dashboard)); je instellingen blijven staan.
5. **Gebruikte je *Grid Clock* als tariefbron?** Die blijft gekozen en leest nu de Grid Clock-feed. Kies je leverancier. De Grid Clock-integratie is niet meer nodig.
6. **Optioneel:** kies *Grid Clock* en je leverancier, en laat de prijsbewaking eerst op *Monitor* draaien.

## Nieuw in HBC+ v1.1

*16 november 2026*

v1.1 maakt HBC+ veiliger als er iets misgaat: de heartbeat bewijst nu dat de aansturing werkt, fouten zijn altijd zichtbaar, en Home Assistant grijpt in als de batterijen een fase overbelasten. Daarnaast is de beveiliging aangescherpt, wordt Home Assistant minder belast, zijn de dashboardlinks consistent en klopt de uitleg over het bijwerken van de flows. Er zijn geen instellingen toegevoegd of hernoemd, dus die van jou blijven zoals ze zijn.

**Veiligheid en robuustheid** (volledig beschreven onder [Verbeteringen in HBC+](#verbeteringen-in-hbc)):

- **R5, R6** — de heartbeat-fallback kan niet meer ongedaan worden gemaakt, en de heartbeat volgt alleen op een goede regelcyclus.
- **R7** — één onbeschikbare batterijwaarde legt niet meer alle batterijen stil; elk setpoint wordt gecontroleerd voordat het geschreven wordt.
- **R8** — waarschuwingen en fouten komen altijd in het Node-RED-log en in de nieuwe `sensor.hbc_health`, die alarm slaat.
- **R9** — op *Enforce* valt een fout in de phase guard terug op één batterij per fase in plaats van geen faseregels.
- **R10** — Home Assistant schakelt naar *Full stop* als de batterijen een fase overbelast houden.
- **R11, R12** — een batterij die opdrachten blijft negeren wordt gemeld; fixes voor de drempels van Charge en Sell, de logger en de link-call-timeouts; `node-red-node-smooth` is niet meer nodig.

**Beveiliging.** **S1** — de heartbeat wordt beoordeeld op het moment dat Home Assistant hem ontving. **S2** — een melding als een veiligheidsinstelling van de phase guard verandert. **S3** — testknoppen verwijderd uit de live flows. De nieuwe sectie [Je installatie beveiligen](#je-installatie-beveiligen) legt uit hoe je de Node-RED-editor, MQTT en het dashboard afschermt voor anderen.

**Performance.** **P5** — drukke fasesensoren uit de HA-database. **P6** — de output-failsafe waarschuwt één keer in plaats van elke tick. **P7** — een lichtere regellus. **P8** — Dynamic rekent één keer opnieuw, 3 s na de laatste wijziging van een instelling.

**Dashboard.** Elke knop die een ander tabblad opent linkt nu naar `/home-battery-control-plus/<view>`, en elk tabblad heeft een vast pad (`self-consumption`, `charge-sell`, `timed-dynamic`, `phases`, `problem-solver`, `advanced-settings`). Eerst gebruikten de links tabbladnummers, die verschuiven als er een tabblad bijkomt, en twee verschillende dashboardadressen. De waarschuwingen *No energy prices* en *Dynamic strategy: Full Stop* openden *Self-consumption*; ze openen nu *Timed/Dynamic*, waar je de tariefbron instelt.

**Flows.** Elke tabbladnaam eindigt op v1.1. Een aantal tabbladen is opgeruimd en Charge en Sell zijn een overbodige junction kwijt, zonder verschil in gedrag. De *How this flow works*-teksten van Dynamic, Start, Full stop en Self-consumption zijn bijgewerkt.

**Bijwerken.** Node-RED kan bij een import geen flow-tabblad vervangen: een flow die al bestaat slaat het over, of het importeert een kopie. [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken) verwijdert daarom nu eerst de oude HBC+-tabbladen.

### Bijwerken vanaf v1.0

1. **Maak een back-up** zoals in [stap 1](installatie.nl.md#stap-1--back-up-maken).
2. **Packages:** kopieer alle bestanden uit `packages/` over de oude heen, behalve `hbc_config.yaml` (dat is van jou); `hbc_control.yaml`, `hbc_heartbeat.yaml` en `hbc_phase_guard.yaml` zijn gewijzigd. *Configuratie controleren* en HA herstarten.
3. **Meldingen:** drie nieuwe automatiseringen sturen een melding: fouten in de regellus, een gewijzigde veiligheidsinstelling, en *Full stop* na een fase-overbelasting. Sinds v1.3 gaan ze via `script.hbc_notify` (zie [stap 6](installatie.nl.md#stap-6--eerste-start)).
4. **Flows:** verwijder elk tabblad waarvan de naam met *HBC+* begint, importeer `node-red/hbc-plus-all-flows.json` en deploy, zoals in [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken). De HELIOS-strategieflow is nu een van deze HBC+-tabbladen (*HBC+ Strategy Helios*): draaide je een HELIOS-flow in een eigen tabblad, verwijder dat dan ook, zodat er maar één link-in *Helios* is.
5. **Palette:** `node-red-node-smooth` wordt niet meer gebruikt; je kunt hem verwijderen via *Manage palette*.
6. **Dashboard:** plak `dashboards/hbc_plus.yaml` opnieuw in de ruwe configuratie-editor. De links erin hebben de dashboard-URL `home-battery-control-plus` nodig (zie [stap 4](installatie.nl.md#stap-4--dashboard)). Toont de adresbalk een andere URL voor je dashboard? Een URL kun je achteraf niet wijzigen, dus voeg een nieuw dashboard *Home Battery Control Plus* toe, plak de YAML daarin en verwijder het oude.

## Verbeteringen in HBC+

Naast de fasebewaking bevat HBC+ de wijzigingen hieronder: B1–B8, R1–R4, P1–P4, F1–F5 en E1–E4 kwamen met v1.0, R5–R12, S1–S3 en P5–P8 met v1.1. Acht lossen bugs op, twaalf maken het systeem robuuster, acht maken de regellus sneller of lichter voor Modbus en de HA-database, vijf zijn features en drie verbeteren de beveiliging. Alles draait in de praktijk op een opstelling met drie batterijen (twee via RS485, één via Modbus TCP).

| # | Wijziging | Waar | Type |
| --- | --- | --- | --- |
| B1 | Geen `initial: 0` op de vijf totaal-helpers | `hbc_control.yaml` | Bugfix |
| B2 | Batterijvermogen-template leest het echte entity-id | `hbc_control.yaml` | Bugfix |
| B3 | Dynamic-prijscache gekoppeld aan de databron | Dynamic – *Cache check* | Bugfix |
| B4 | Dynamic-cache haalt opnieuw op tot morgen binnen is | Dynamic – *Cache check* | Bugfix |
| B5 | "Nu"-balk in prijsgrafiek op basis van start/eind | Dashboard | Bugfix |
| B6 | Prijsgrafiek tekent opnieuw bij een bronwissel | Dashboard + template-sensor | Bugfix |
| B7 | Debug board toont weer de trace | Start – *Set Batteries* | Bugfix |
| B8 | Dynamic *User input* luistert naar de sub-strategiekeuzes | Dynamic – *User input* | Bugfix |
| R1 | *Batteries (totals)* stuurt nooit NaN naar HA | Start – *Batteries (totals)* | Robuustheid |
| R2 | Eén consistente HA-servernode in elk bestand | Alle flows | Robuustheid |
| R3 | Mislukte prijsophaling: laatste geldige prijzen blijven, terugval op basisstrategie, melding | Dynamic + `hbc_control.yaml` + dashboard | Robuustheid |
| R4 | Prijssensor vast te leggen | Dynamic – *Data source settings* + helper | Robuustheid |
| R5 | Heartbeat-fallback wordt niet meer ongedaan gemaakt door de Master Switch | Master Switch + `hbc_control.yaml` | Robuustheid |
| R6 | Heartbeat alleen na een goede regelcyclus | Start – *HBC+ heartbeat*, *Set Batteries* | Robuustheid |
| R7 | Eén onbeschikbare batterijwaarde legt niet meer alle batterijen stil | Start – *Batteries (totals)*, *Set Batteries*; Self-consumption – *Load distribution* | Robuustheid |
| R8 | Waarschuwingen en fouten altijd gelogd, `sensor.hbc_health` met melding | Start, arbiter, Oscillation Guard, Phase monitor + `hbc_control.yaml` | Robuustheid |
| R9 | Fail-safe op *Enforce*: strikte regel van één batterij per fase na een fout | Start – planner, guard, *Set Batteries* | Robuustheid |
| R10 | HA schakelt naar *Full stop* als de batterijen een fase overbelast houden | `hbc_battery.yaml` | Robuustheid |
| R11 | Waarschuwing als een batterij opdrachten blijft negeren | Start – *Set Batteries* | Robuustheid |
| R12 | Drempels Charge/Sell, terugval logger, timeouts link calls, geen *smooth*-palet | Charge, Sell, alle tabbladen | Robuustheid |
| S1 | Heartbeat beoordeeld op het moment dat HA hem ontving | `hbc_control.yaml` | Beveiliging |
| S2 | Melding als een veiligheidsinstelling van de fasebewaking verandert | `hbc_battery.yaml` | Beveiliging |
| S3 | Testknoppen uit de live flows verwijderd | Dynamic, Timed, Oscillation Guard | Beveiliging |
| P1 | *Read HA states (fast)*: één node in plaats van ~43 reads | Start | Performance |
| P2 | *PID step*: 13 nodes in één, cache voor PID-instellingen | Self-consumption | Performance |
| P3 | *Pick period*: snel pad voor Timed met instellingencache | Timed | Performance |
| P4 | Minder Modbus-writes, per batterij op volgorde | Start – *Set Batteries* | Performance |
| P5 | Drukke fasesensoren uit de HA-database, PID-termen er weer in | `hbc_battery.yaml`, `hbc_control.yaml` | Performance |
| P6 | Output failsafe waarschuwt één keer in plaats van elke tick | Self-consumption – *PID step* | Performance |
| P7 | *Trace* overal in JavaScript; één node schrijft de totalen | Strategietabbladen; Start – *Totals to HA (on change)* | Performance |
| P8 | Dynamic wacht 3 s na de laatste wijziging van een instelling | Dynamic – *User input* | Performance |
| F1 | Feed-forward-start voor geregeld laden | Charge – *Regulated power* | Feature |
| F2 | Grid Clock als Dynamic-databron | Dynamic + selector | Feature |
| F3 | Charge Deadline-strategie | Eigen tabblad + package | Feature |
| F4 | Heartbeat van de regellus met fallback in HA | Start + package | Feature |
| F5 | Recorder-uitsluitingen voor drukke entiteiten | Packages | Onderhoud |
| E1–E4 | Strategy arbiter, Battery Oscillation Guard, Modbus TCP-batterij, P1-alias | Eigen tabbladen en packages | Uitbreiding |

### Bugfixes

**B1 — Totaal-helpers sprongen na een HA-herstart terug naar 0.**

- *Probleem:* de vijf totaal-helpers (`house_battery_total_available_energy`, `_max_available_energy`, `_battery_power`, `_max_charge_power`, `_max_discharge_power`) hadden `initial: 0`. HA past `initial` bij elke herstart opnieuw toe. De flow schrijft deze waarden via een *on change*-filter, dus statische waarden zoals de maximale energie werden nooit opnieuw geschreven en bleven op 0 staan. Alles wat erdoor deelt ging stuk; *Required average power to deadline* gaf bijvoorbeeld 0 W.
- *Oplossing:* `initial:` is weggehaald uit die vijf helpers, met een commentaar waarom. `house_target_grid_consumption_in_w` houdt zijn `initial: 0`.

**B2 — Batterijvermogen-template las een entiteit die niet bestaat.**

- *Probleem:* een template las `sensor.house_total_battery_power_in_w`, maar het entity-id komt van de `name:` van de sensor (*House total battery power*) en is dus `sensor.house_total_battery_power`. De `unique_id` bepaalt het entity-id niet, dus de template las altijd `unknown`.
- *Oplossing:* de template probeert beide id's en gebruikt de eerste die een waarde heeft.

**B3 — Na een bronwissel bleven de oude prijzen in gebruik.**

- *Probleem:* *Cache check* in Dynamic zag elke gecachte prijslijst als geldig, ongeacht de bron. Na het wisselen van *Tariff data source* werden de prijzen van de oude bron gebruikt tot de volgende geplande leegmaak (00:01, 13:15 of 15:00), terwijl het dashboard al de nieuwe bron toonde.
- *Oplossing:* *Cache data source* slaat `data_source` op bij de gecachte data; *Cache check* vergelijkt die met `msg.dynamic.data_source` en gooit de cache weg als ze verschillen.

**B4 — Geen prijzen voor morgen tot 15:01.**

- *Probleem:* een lijst die om 13:16 was opgehaald, vóór publicatie van de day-ahead-prijzen, werd hergebruikt tot de leegmaak van 15:01 of 00:01. De Timed- en Dynamic-weergaven toonden dan geen prijzen voor morgen, hoewel de bron ze al had.
- *Oplossing:* na 13:00 telt *Cache check* de cache alleen als hit als `data_all.start + data_all.hours` voorbij middernacht reikt. Anders haalt hij bij elke run opnieuw op tot morgen binnen is. De nodestatus toont dan *Waiting for tomorrow (bron)*.

**B5 — De "nu"-balk bleef op een oud interval hangen.**

- *Probleem:* de prijsgrafiek kleurde het huidige interval op basis van de opgeslagen vlag `is_now`, die maar zo vers is als de laatste sensorupdate.
- *Oplossing:* de `data_generator` van de grafiek vergelijkt bij het tekenen `start` en `end` van elk interval met `Date.now()`; de markering volgt de klok.

**B6 — De prijsgrafiek tekende niet opnieuw bij een bronwissel.**

- *Probleem:* met `update_interval` ingesteld stopt apexcharts-card met hertekenen bij statuswijzigingen. De prijzen van een nieuwe bron verschenen pas na een browser-refresh.
- *Oplossing:* `update_interval` is weg uit de kaart *Price intervals*, en de trigger-sensor `update_energy_prices` heeft een attribuut `updated: "{{ now().isoformat() }}"` dat elke keer verandert. De kaart tekent dan opnieuw bij een bronwissel en bij elke Dynamic-run van 15 minuten; de "nu"-balk beweegt mee. De sensor is uitgesloten van de recorder (F5), dus dit geeft geen extra databaseregels.

**B7 — Het debug board toonde een setpoint in plaats van de trace.**

- *Probleem:* het awaited-write-pad stuurt het laatste schrijfbericht door naar het debug board. *Show on debug board* behandelt `msg.payload.data` als override voor zijn eventdata, dus HA kreeg het laatste setpoint (bijvoorbeeld `{value: 1733}`) in plaats van de trace en het log.
- *Oplossing:* de schrijfberichten dragen de `strategy.trace` en `log` van de cyclus mee, en achtergebleven `payload.data` wordt vóór de board-update verwijderd.

**B8 — Een Dynamic-sub-strategie wijzigen duurde tot 15 minuten.**

- *Probleem:* de Dynamic-trigger *User input* luisterde niet naar de drie sub-strategiekeuzes. Een wijziging in *Regular period*, *Cheap periods* of *Expensive periods* werkte pas bij de volgende run van 15 minuten.
- *Oplossing:* `input_select.house_battery_strategy_dynamic_default`, `_cheapest` en `_expensive` staan nu in de entiteitenlijst van die trigger; een wijziging werkt binnen een paar seconden (prijzen komen uit de cache).

### Robuustheid

**R1 — Eén onbeschikbare batterijwaarde brak de totalen.**

- *Probleem:* *Batteries (totals)* telde `Number(battery.x)` op voor elke batterij. Was één entiteit `unavailable` of `unknown` (herverbinden, Modbus-hapering, HA-herstart), dan werd het totaal NaN. Dat kwam bij HA aan als `null` en gaf bij elke cyclus `HomeAssistantError: expected float at 'value'`; strategieën die met deze totalen vergelijken kregen ook NaN, en vergelijkingen met NaN zijn altijd false.
- *Oplossing:* een bewaking per batterij en per waarde. Een geldig getal wordt gebruikt en onthouden; een ontbrekende waarde gebruikt maximaal 5 minuten de laatste goede; daarna telt de batterij als 0, want een offline batterij levert niets. `msg.batteries` zelf bleef ongewijzigd; sinds R7 krijgen ook de strategieën de vastgehouden waarden. De nodestatus is groen als alles OK is, geel zolang een waarde wordt vastgehouden en rood zodra een batterij als 0 telt. Met geldige data geeft dit exact dezelfde totalen als voorheen (14 testgevallen).

**R2 — De HA-servernode verschilde per bestand.**

- *Probleem:* elk flowbestand heeft een eigen kopie van servernode `176d29a.6f648d6`, en het laatst geïmporteerde bestand overschrijft de live node. Zo kon het importeren van één strategiebestand heartbeat en connection delay uitzetten.
- *Oplossing:* elk HBC+-bestand bevat dezelfde servernode (*HA System*) met *Expose to global context* aan (nodig voor P1), heartbeat (30 s) en connection delay aan.

**R3 — Een mislukte prijsophaling bleef onopgemerkt en hield de laatste strategie aan.**

- *Probleem:* leverde de tariefbron geen prijzen, dan gooide *Cache data source* de gecachte lijst weg, kwam *Determine dynamic strategy* zonder nieuwe beslissing terug, en bleef Dynamic draaien wat het het laatst koos, ook *Charge* van het net. Niets meldde dat.
- *Oplossing:* vier lagen.
  - *Laatste geldige prijzen blijven:* mislukt een ophaling terwijl de gecachte lijst van dezelfde bron is en het huidige interval nog dekt, dan geeft *Cache data source* die lijst door (`dynamic.stale = true`) en bewaart hem; de volgende run probeert de bron opnieuw.
  - *Terugval:* zijn er helemaal geen geldige prijzen, dan draait Dynamic zijn basisstrategie (*Regular period*) in plaats van de laatste.
  - *Melding:* `sensor.hbc_energy_prices_data` heeft een attribuut `status` (`ok`, `stale`, `no_data`). `binary_sensor.hbc_price_data_missing` gaat aan bij `no_data` en, vanaf v1.4, als de laatste prijs voorbij is (de eigen `status` is dan `expired`: Node-RED stuurt geen nieuwe prijzen); het dashboard toont een waarschuwing, en na 30 minuten maakt de automatisering *HBC+: alert when the tariff source delivers no prices* een persistente melding en stuurt een melding (`script.hbc_notify`). De melding verdwijnt zodra er weer prijzen zijn.
  - *Fouten opgevangen:* een fout binnen *API call to Data Source* gaat via *Catch fetch errors* en *Fetch error* naar *Cache data source*, zodat hij wordt afgehandeld als een ophaling zonder prijzen en een link call altijd antwoord krijgt.

**R4 — De prijssensor kon verkeerd geraden worden.**

- *Probleem:* voor EasyEnergy/EnergyZero, ENTSO-E, GE-Spot, Tibber en Nordpool (custom), Amber, Octopus, PVPC en Omie noemt *Data source settings* geen sensor, dus raadt de Cheapest Energy Hours-macro hem zelf. Met twee prijsintegraties kan hij de verkeerde kiezen.
- *Oplossing:* de optionele helper `input_text.house_battery_strategy_dynamic_price_sensor` (in te stellen via *Instellingen* → *Apparaten & diensten* → *Helpers*) legt de sensor vast, bijvoorbeeld `sensor.nordpool_kwh_nl_eur_3_10_021`. Hij overschrijft ook de ingebouwde sensor voor Nordpool en Tibber (core) en Frank Energie. Bronnen die hun eigen lijst doorgeven (Zonneplan, Grid Clock) negeren hem. De status van *Data source settings* toont welke sensor gebruikt wordt, *auto-detected*, of *not found* als de entiteit niet bestaat.

**R5 — De heartbeat-fallback werd binnen 5 minuten ongedaan gemaakt.**

- *Probleem:* de fallback in `hbc_control.yaml` zette RS485 uit, maar liet de forcible laad-/ontlaadopdracht in de batterij staan. De Master Switch-flow past elke 5 minuten *Full control* opnieuw toe en zette RS485 weer aan zonder naar de heartbeat te kijken. De batterij hervatte dan de laatste opdracht van HBC (bijvoorbeeld 2500 W ontladen) zonder dat er een regellus draaide. De fallback ging niet opnieuw af, want `binary_sensor.hbc_heartbeat_stale` bleef aan. Een waarschijnlijke aanleiding: de P1-meter valt van de wifi terwijl Node-RED gewoon doordraait.
- *Oplossing:* twee delen. De fallback zet elke batterij die hij teruggeeft eerst op forcible *stop*, dan op anti-feed en dan RS485 uit; gaat RS485 ooit weer aan zonder dat HBC draait, dan blijft de batterij stil. En de periodieke controle van de Master Switch-flow slaat *Full control* over zolang de heartbeat verouderd is (*Skip while HBC heartbeat is stale*); *HBC heartbeat back* past de mastermodus opnieuw toe zodra de heartbeat weer vers is. Een wijziging van de mastermodus zelf wordt altijd toegepast.

**R6 — De heartbeat bewees alleen dat er P1-updates binnenkwamen.**

- *Probleem:* de heartbeat werd gevoed vanuit elke P1-tick, vóór de strategieën en de writes. Faalde een strategie bij elke tick, liep de link call in een timeout of mislukte elke Modbus-write, dan bleef de heartbeat vers en hielden de batterijen hun laatste opdracht.
- *Oplossing:* de heartbeat wordt nu aan het eind van een cyclus gevoed, via de link *HBC+ cycle result*: vanuit *Write latency* als een write-cyclus klaar is en minstens één batterij zonder fout is beschreven, en vanuit *solutions present* als de strategie zonder setpoints (een deadband-stop) en zonder fout terugkwam. Eén onbereikbare batterij alleen stopt de heartbeat niet, want de HA-fallback kan hem ook niet bereiken; zijn fouten verschijnen in `sensor.hbc_health` (R8). *Set Batteries* schrijft niets naar een batterij met RS485 uit (dan regelt zijn firmware); die cyclus telt wel als goed, zodat na een fallback de heartbeat terug kan komen en de Master Switch de batterijen aan HBC kan teruggeven.

**R7 — Eén onbeschikbare batterijwaarde kon alle batterijen stilleggen.**

- *Probleem:* R1 beschermde de totalen, maar niet de waarden per batterij die de strategieën gebruiken. In *Load distribution* maakte één batterij met een onbeschikbaar maximaal vermogen het nog te verdelen vermogen NaN, en daarmee het setpoint van elke batterij erna. HA weigerde al die writes bij elke tick, dus hield de hele vloot zijn vorige opdracht, en de PID verloor zijn integraalterm.
- *Oplossing:* drie lagen. *Batteries (totals)* schrijft de vastgehouden waarde nu ook in `msg.batteries` (maximaal 5 minuten, zoals in R1), en een batterij die daarna nog geen netto SoC of vermogenslimiet heeft, krijgt limieten van 0 W en `data_ok = false`: hij wordt niet aangestuurd, de phase planner kiest hem niet en *Load distribution* zet hem zacht stil. *Load distribution* telt een limiet of PID-output die geen getal is als 0 W. *Set Batteries*, waar elke write doorheen gaat, controleert elke solution: de modus moet *stop*, *charge* of *discharge* zijn en het vermogen een getal, anders krijgt de batterij *stop*; het vermogen wordt begrensd op 0 … het maximum van de batterij. Met geldige data is de uitkomst gelijk aan voorheen (2000 willekeurige gevallen vergeleken).

**R8 — Fouten lieten geen spoor na.**

- *Probleem:* de HBC+-logger deed niets zolang *Insight mode* uit stond (die gaat na 5 minuten vanzelf uit), ook niet bij fouten. Node-RED logt geen fouten die een Catch-node opvangt, en elk HBC+-tabblad heeft er een. Mislukte Modbus-writes en fouten in strategieën waren dus onzichtbaar.
- *Oplossing:* de logger telt waarschuwingen en fouten altijd en schrijft ze naar het Node-RED-log, hetzelfde bericht hooguit eens per minuut (met het aantal herhalingen); *info*-regels hebben nog steeds *Insight mode* nodig. De Catch-nodes van de tabbladen Strategy arbiter, Battery Oscillation Guard en Phase monitor geven hun fouten ook aan de logger. *HBC+ health* in de Start-flow publiceert `hbc/health` (retained JSON) naar `sensor.hbc_health`: `ok`, `warning` (een waarschuwing of 1–2 fouten in 10 minuten) of `error` (3 of meer fouten in 10 minuten), met de aantallen en de laatste fout als attributen. De automatisering *HBC+: alert when the control loop keeps logging errors* in `hbc_control.yaml` maakt een persistente melding en stuurt een melding (`script.hbc_notify`) als de status 5 minuten op `error` blijft, en ruimt die op zodra de status weer `ok` is.

**R9 — Op Enforce haalde een fout in de fasebewaking de faseregels weg.**

- *Probleem:* planner, guard en totalen waren fail-open: bij een fout gaven ze het bericht ongewijzigd door, dus aansturing zonder faseregels. Op *Enforce* met twee batterijen op één fase konden die dan allebei op vol vermogen draaien (2 × 2500 W op een batterijgroep van 3680 W) tot de fout verdween.
- *Oplossing:* op *Off* en *Monitor* verandert een fout nog steeds niets. Op *Enforce* is het nu fail-safe: planner en guard markeren de tick (`msg.phase_plus_failed`, `msg.phase_guard_failed`), en *Set Batteries*, de laatste stap vóór elke write, past de strikte regel toe die ook de heartbeat-fallback gebruikt: per gedeelde fase mag alleen het laagste M-nummer draaien, hooguit batterijgroep − marge; de partner wacht op 1 W. De regel heeft alleen de fasekaart en de limieten nodig, geen P1. Hij geldt ook als er op *Enforce* helemaal geen plan is. Elke correctie wordt als waarschuwing gelogd (Node-RED-log en `sensor.hbc_health`).

**R10 — De overbelastingsalarmen sloegen alleen alarm.**

- *Probleem:* `binary_sensor.hbc_phase_limit_exceeded` en `binary_sensor.hbc_phase_circuit_limit_exceeded` gingen na 10 s overbelasting aan, maar niets deed er iets mee.
- *Oplossing:* de automatisering *HBC+: Full stop when a phase stays overloaded by the batteries* in `hbc_battery.yaml` zet de strategie op *Full stop* als een van beide aangaat en de batterijen op die fase meeveroorzaker zijn: boven de batterijgroep, of de fase boven de hoofdzekering terwijl de batterijen dezelfde kant op duwen (laden bij afname, ontladen bij teruglevering). Een huisbelasting alleen, terwijl de batterijen ontladen, wordt niet gestopt: dan helpen de batterijen juist. De Strategy arbiter ziet de wijziging als een handmatige keuze, dus HBC zet de batterijen zelf stil. Draait HBC niet (heartbeat verouderd), dan zet HA de batterijen op die fase ook zelf op RS485 *enable* + forcible *stop*. Hij schrijft naar het logboek, maakt een persistente melding en stuurt een melding (`script.hbc_notify`). Hij grijpt alleen in bij *Full control* en met de guard op *Enforce*. Op *Monitor* verandert hij niets: hij schrijft naar het logboek en meldt wat hij gedaan zou hebben (titel *HBC+: phase overload (Monitor)*), zodat een te lage limiet tijdens het in bedrijf nemen de batterijen niet stilzet. Op *Off* doet hij niets. Kies je strategie opnieuw zodra de oorzaak duidelijk is. Sinds v1.3.2 krijgt de fasebewaking bij het omzetten naar *Enforce* tijdens een overbelasting eerst 20 seconden om die zelf op te lossen.

**R11 — Een batterij die opdrachten negeerde, viel niet op.**

- *Probleem:* negeerde een batterij steeds zijn opdrachten (bijvoorbeeld omdat RS485 in de Marstek-app is uitgezet), dan schreef *Set Batteries* modus en vermogen elke 20 s opnieuw, eindeloos, zonder iemand te waarschuwen.
- *Oplossing:* na 5 keer achter elkaar opnieuw schrijven door de teruglezing logt *Set Batteries* een waarschuwing met de batterij en zijn teruggelezen waarde; die verschijnt in het Node-RED-log en `sensor.hbc_health`. Een kloppende teruglezing zet de teller terug.

**R12 — Kleinere robuustheidsfixes.**

- *Drempels van Charge en Sell:* de controles `Number(x) === undefined` waren nooit waar, dus een onbeschikbare doelhelper gaf NaN en het doel werd nooit bereikt (laden of verkopen ging door). De terugvalwaarden werken nu (Charge: volle energie of 100 %, Sell: 0 kWh of 11 %), de gemiddelde SoC telt alleen batterijen met geldige data, en zonder enige geldige SoC telt het doel als bereikt. *Check if low* (Sell, SoC) vergeleek met `msg.payload` en gebruikt nu de drempel zelf (dezelfde waarde). *Check if full* negeert een batterij zonder data.
- *Terugval voor de logger:* de 47 plekken die de HBC+-logger gebruiken, vallen terug op een functie die niets doet als hij nog niet klaarstaat, in plaats van een fout te geven (bijvoorbeeld direct na een herstart).
- *Timeouts van link calls:* de regellus wacht 1 s op een strategie; de link calls binnen de strategieën wachtten 3–30 s, wat nooit gebruikt kon worden. Ze staan nu ook op 1 s, zodat een trage strategie in zijn eigen tabblad faalt met een duidelijke fout. De prijsophaling en de aanroepen van de Strategy arbiter, die buiten de regellus draaien, houden 30 s.
- *Palet:* de twee uitgeschakelde *smooth*-nodes en hun helper-writes zijn weg, dus `node-red-node-smooth` is niet meer nodig.

### Beveiliging

**S1 — De heartbeat vertrouwde de tijd in het bericht.**

- *Probleem:* `binary_sensor.hbc_heartbeat_stale` vergeleek de tijd in het `hbc/heartbeat`-bericht met de klok van HA. Eén retained bericht met een tijd in de toekomst, of een Node-RED-klok die voorloopt, hield de fallback voorgoed uit; een Node-RED-klok die achterloopt liet hem zonder reden afgaan.
- *Oplossing:* de sensor gebruikt nu het moment waarop Home Assistant de heartbeat het laatst *ontving* (`last_reported`). Verouderd betekent: meer dan 5 minuten niets ontvangen, of de sensor is onbekend. Wie op `hbc/#` mag publiceren, regel je in je MQTT-broker; zie *Je installatie beveiligen*.

**S2 — Veiligheidsinstellingen konden ongemerkt veranderen.**

- *Probleem:* guard-modus, sharing, hoofdzekering, batterijgroep, marge en de fasekaart zijn gewone helpers. Elke HA-gebruiker, ook een niet-beheerder, en elke automatisering kan ze wijzigen, bijvoorbeeld de guard op *Off* zetten.
- *Oplossing:* de automatisering *HBC+: notify when a phase guard safety setting changes* in `hbc_battery.yaml` maakt na elke wijziging een persistente melding en stuurt een melding (`script.hbc_notify`), met de oude en nieuwe waarde, wie de wijziging deed (de persoon die aan de HA-gebruiker gekoppeld is, of *an automation or script*) en de huidige instellingen. Een reeks wijzigingen, zoals het script met standaardwaarden, geeft één melding.

**S3 — Testknoppen in de live flows.**

- *Probleem:* er stonden nog een paar inject-nodes om te testen in de live tabbladen: *TEST: simulate oscillation* (houdt *Full stop* vast en stuurt een melding), *Test* in Dynamic (zet *Insight mode* aan en wist de prijscache), *Test* en *Fetch* in Dynamic (lezen een vaste Zonneplan-sensor en vuren `update_energy_prices`) en *Test* in Timed. Eén klik in de editor veranderde het live gedrag.
- *Oplossing:* verwijderd, met de nodes die alleen door hen gevoed werden (17 nodes en de twee Dynamic-groepen *Test area* en *All data*). *Restore now (end pause)* in de Oscillation Guard blijft: dat is een echte bedieningsknop.

### Performance

Op een drukke Node-RED gaat elke extra node-hop opnieuw door de berichtenwachtrij, en de Start-flow overschreed regelmatig zijn link-call-timeout van 1 s. Elke wijziging hieronder behoudt de oorspronkelijke logica en uitvoer, en valt terug op de oorspronkelijke nodes als het snelle pad niet kan draaien.

**P1 — Read HA states (fast).** Was: ongeveer 43 *current state*-nodes achter elkaar (10 per batterij + 13 instellingen), daarna *Mapping*. Nu: één functie leest alles uit de HA-states in de global context en bouwt `msg.batteries` precies zoals *Mapping* deed. Ontbreken de globale states (optie uit, HA nog niet verbonden), dan stuurt output 2 het bericht door de oorspronkelijke keten en toont de node geel *fallback to old reads (reden) xN*. Vereist *Expose to global context* aan (R2).

**P2 — PID step in Self-consumption.** Was: 13 nodes achter elkaar plus 7 reads van PID-instellingen. Nu: één *PID step*-functie; zeven van de oorspronkelijke bodies zijn letterlijk overgenomen, *Calculate corrections* verschilt alleen door het feed-forward-blok (F1). Een template leest Kp, Ki, Kd, idle time, hysterese en beide dempingswaarden elke 60 s in de flow-context, bij het starten en zodra een helper wijzigt; is de cache ouder dan 10 minuten, dan leest *PID step* direct uit HA. Verder: vijf *Max 1 per 10 s*-delays vóór de writes naar de PID-helpers, en *Trace* is een functienode in plaats van JSONata.

**P3 — Pick period in Timed.** Was: 20 reads, 5 configfuncties, 5 tijdvak-switches en ~15 change- en switch-nodes. Nu: één *Pick period*-functie met dezelfde logica (periodes A t/m E, het eerste passende venster wint, een venster mag over middernacht lopen, start = eind is een lege periode). Gebruikt de tijd van HA, dus de tijdzone van Node-RED doet er niet toe. *Timed settings cache* rendert alle periode-instellingen elke 30 s en bij elke wijziging; is de snapshot ouder dan 5 minuten, dan draait de oude keten. Zonder verbinding met Home Assistant wordt het verversen overgeslagen (*HA connected?*) en blijft de laatste snapshot in gebruik.

**P4 — Minder Modbus-writes.** Het schrijfontwerp blijft (awaited writes, *Write limiter*, failsafe van 30 s, *Collect completions*, *Write latency*). Daarbovenop: de **modus** wordt alleen geschreven als die verandert, als de teruglezing langer dan 20 s afwijkt, of als keep-alive elke 60 s (voorheen bij elke tick); van het **vermogen** wordt alleen het register van de huidige modus geschreven, en in `stop` niets; *Next write* voert de writes per batterij één voor één uit, eerst vermogen dan modus. Getest met 13 gesimuleerde scenario's.

**P5 — De fasesensoren vulden de HA-database.** De zes sensoren `sensor.hbc_phase_lN_charge/discharge_headroom` volgen de P1-fasesensoren, dus met een meter die elke seconde rapporteert schreven ze tot zo'n 500.000 rijen per dag; de drie sensoren `sensor.hbc_phase_lN_battery_power` kwamen daar nog bij. Het tabblad Phases toont alleen hun huidige waarde, dus alle negen zijn nu uitgesloten van de recorder (daarmee vervallen ook hun langetermijnstatistieken, die niets gebruikte). Ook `input_number.house_battery_total_battery_power` is uitgesloten; `sensor.house_total_battery_power` bewaart de geschiedenis van het totale batterijvermogen. Omgekeerd worden de P-, I- en D-termen (`input_number.house_battery_control_*_term`) weer vastgelegd: de grafiek *PID analysis* op het tabblad Self-consumption tekent ze, en Node-RED schrijft ze hooguit eens per 10 s.

**P6 — De output failsafe overspoelde het log.** *PID step* zag een echte limiet van 0 W (geen ruimte meer op *Enforce*, of alle batterijen langer dan 5 minuten offline) als "onbekend" en schreef bij elke tick *Output Failsafe is INACTIVE*. Nu waarschuwt hij één keer per periode; het gedrag zelf is ongewijzigd.

**P7 — Een lichtere regellus.** De acht overgebleven *Trace*-change-nodes (Charge, Charge Deadline, Dynamic, Full stop, Helios, Partials, Sell, Timed) gebruikten bij elke tick JSONata; het is nu dezelfde JavaScript-functie die Self-consumption al gebruikte (vergeleken met de JSONata-uitkomst in 40 gevallen). In de Start-flow vervangt *Totals to HA (on change)* vijf *On change*-nodes die elk een volledige kopie van het tick-bericht kregen: hij stuurt een klein bericht naar een helper alleen als de waarde veranderde, plus elke 30 minuten ter verversing, zodat een helper na een HA-herstart niet meer op een oude waarde blijft staan (zie B1).

**P8 — Dynamic rekende bij elke stap van een schuifregelaar.** Elke wijziging van een Dynamic-instelling liet de Cheapest Energy Hours-prijsberekening in Home Assistant opnieuw draaien, dus het verslepen van een schuifregelaar deed dat vele keren. *wait 3 s after the last change* laat hem nu één keer draaien, 3 seconden na de laatste wijziging.

### Features

**F1 — Feed-forward-start voor geregeld laden.** Bij de start van geregeld laden bereikte de PID de importlimiet alleen via de integrator, wat met een kleine Ki een minuut of langer duurde. Nu springt het vermogen direct naar huidig batterijvermogen + (importlimiet − netvermogen) − 150 W, begrensd op het max laadvermogen. Die waarde wordt 10 s vastgehouden, daarna neemt de PID het over zonder sprong (de integrator wordt ermee gevuld). Een pauze van meer dan 30 s telt als nieuwe sessie. Uitzetten: `FF_ENABLED = false` in *Regulated power*.

**F2 — Grid Clock als Dynamic-databron.** *Tariff data source* heeft Grid Clock-opties die `sensor.grid_clock_<zone>_prices` van de Grid Clock-integratie (gridclock.eu) lezen; het attribuut `prices` bevat `startsAt` en `total` in ct/kWh. Een `template_prefix` zet de lijst om naar `{start, price}` in EUR/kWh voor de Cheapest Energy Hours-macro. Een HA-automatisering in `hbc_config.yaml` ververst de prijzen zodra de standaardzone van Grid Clock wijzigt. Vereist de Grid Clock-integratie.

**F3 — Charge Deadline-strategie.** Laadt tot een doel-SoC of doelenergie vóór een deadline, met voorkeur voor de goedkoopste vensters uit de Dynamic-prijslijst en bijladen van het net als PV tekortschiet. Bestaat uit het tabblad *HBC+ Strategy Charge Deadline*, het package `hbc_deadline_charge.yaml` en een dashboardsectie (doel, schatting, geplande vensters, vervolgstrategie). *Charge Deadline* is ook kiesbaar als hoofdstrategie, in de Timed-lijst, als Dynamic-*cheapest* en als vervolgstap na *charge/sell goal reached*.

**F4 — Heartbeat met fallback in HA.** *HBC+ heartbeat (max every 60 s)* in de Start-flow publiceert naar MQTT `hbc/heartbeat` (retained), wat `sensor.hbc_last_run` voedt. Is die sensor ouder dan 5 minuten terwijl de mastermodus op *Full control* staat, dan geeft een HA-automatisering elke Marstek terug aan zijn firmware (forcible stop, anti-feed, RS485 uit) en stuurt een melding. Is de heartbeat weer vers, dan zet de master switch RS485 weer aan. Sinds R5 en R6 volgt de heartbeat alleen op een goede regelcyclus, en zet de master switch RS485 niet meer aan zolang de heartbeat verouderd is. Zonder dit blijven batterijen op hun laatste setpoint staan als Node-RED stopt. De fallback kent de fasen: op *Enforce* gaat per gedeelde fase alleen de batterij met het laagste M-nummer terug naar de firmware; zijn partner wordt eerst op RS485 *enable* + forcible *stop* gezet, zodat twee batterijen in firmware-anti-feed nooit samen één fase overbelasten. Batterijen alleen op hun fase of op *Own circuit*, en alle batterijen bij *Off* / *Monitor*, gaan terug zoals voorheen. De automatisering controleert ook opnieuw 5 minuten na een HA-herstart, schrijft naar het logboek en meldt via `script.hbc_notify`. Sinds v1.3.2 leest hij terug wat de batterijen deden, probeert hij het nog één keer bij een batterij die niet volgde, en noemt hij elke batterij als bevestigd of *NOT CONFIRMED*, met de waarschijnlijke oorzaak.

**F5 — Recorder-uitsluitingen.** `sensor.deadline_charged_at`, `sensor.deadline_window`, `sensor.deadline_cheap_blocks`, `sensor.deadline_goal_progress`, `sensor.hbc_energy_prices_data` en `input_number.house_battery_deadline_*_power` worden niet opgeslagen: ze renderen elke minuut opnieuw of dupliceren andere statistieken. Vooral `sensor.hbc_energy_prices_data` scheelt veel, omdat elke update van 15 minuten anders de hele prijslijst opnieuw opslaat.

### Uitbreidingen

| # | Onderdeel | Wat het doet |
| --- | --- | --- |
| E1 | *Strategy arbiter* + `hbc_control.yaml` | Enige schrijver van `input_select.house_battery_strategy`; arbitreert tussen je eigen keuze, eigen flows (zoals een PV-limiter) en de Oscillation Guard (zie *Functionaliteit*) |
| E2 | *Battery Oscillation Guard* | Detecteert laad/ontlaad-golven en houdt via de arbiter *Full stop* vast; drempels via de omgevingsvariabelen van het tabblad, melding via de node *Notify phone* |
| E3 | Marstek via Modbus TCP | Een batterij via Modbus TCP werkt ongewijzigd met HBC+, zolang de entiteiten het patroon `marstek_mN_*` volgen |
| E4 | P1-alias uitgeschakeld in `hbc_config.yaml` | Niet nodig als je meter al `sensor.p1_meter_power` levert (bijv. HomeWizard); zet hem aan bij een andere meter |

### Bekende open punten

1. **`value_conversion` bereikt alleen *Convert price*.** De macro rangschikt prijzen in de eenheid van de bron; Zonneplan converteert daarom in `template_prefix`.

## Installatie

Vereisten, installatie, bijwerken en overstappen van HBC staan in een aparte handleiding: **[Installatiehandleiding](installatie.nl.md)**.

- [Vereisten](installatie.nl.md#vereisten): wat je vooraf nodig hebt en installeert
- [Nieuwe installatie](installatie.nl.md#nieuwe-installatie): stap 1 tot en met 6
- [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken)
- [Overstappen van HBC](installatie.nl.md#overstappen-van-hbc)

Na de installatie: [In bedrijf nemen](#in-bedrijf-nemen-van-monitor-naar-enforce) en [Je installatie beveiligen](#je-installatie-beveiligen).

### Wat er in de repository staat

**Hoofdmap**

| Bestand | Inhoud |
| --- | --- |
| `README.md` | Korte introductie, snelstart en credits (Engels) |
| `README.nl.md` | Hetzelfde in het Nederlands |
| `LICENSE` | GPL-3.0-licentie |
| `.gitattributes` | Git-instelling: normaliseert de regeleinden van tekstbestanden |
| `.gitignore` | Houdt macOS- en editorbestanden buiten de repository |

**packages/** — Home Assistant-packages. Kopieer de map `hbc_plus/` in zijn geheel naar de map `packages/` van HA, en `hbc_config.yaml` ernaast, één keer: dat bestand is van jou en een update vervangt het nooit. Home Assistant leest ook packages in submappen (`!include_dir_named`).

| Bestand | Inhoud |
| --- | --- |
| `hbc_config.yaml` | Configuratie van jouw installatie: P1-aliassen om aan te zetten als je meter andere sensornamen gebruikt (optie A: andere namen, optie B: afname en teruglevering per fase, optie C: de maandpiek voor *Maandpiek volgen*); een update vervangt dit bestand nooit |
| `hbc_plus/hbc_control.yaml` | Kernhelpers en -sensoren: batterijaantal, totalen, PID-instellingen, strategiekeuze, Timed- en Price-instellingen, prijsmelding. Ook de status van de Strategy arbiter (`input_text.hbc_strategy_arbiter`, `script.hbc_strategy_hold` / `_release` voor aanvragen vanuit HA), de fasebewuste fallback als HBC+ stopt (`sensor.hbc_last_run`, `binary_sensor.hbc_heartbeat_stale`, de automatisering die de batterijen teruggeeft aan hun firmware, `sensor.hbc_health` met de foutmelding), en de meldingen (*Meldingsdoelen* en `script.hbc_notify`, gebruikt door elke HBC+-melding) |
| `hbc_plus/hbc_prices.yaml` | Prijzen: de Grid Clock-feed (keuze van zone, leverancier en netbeheerder, status van de feed, terugleverprijs nu), de prijsbewaking (modus, drempels, prijstoestand, signalen voor een PV-begrenzer, controle op gedeelde fase) en de Batterijplan-aanwijzer (`binary_sensor.hbc_managed_by_batterijplan`, alleen weergave) |
| `hbc_plus/hbc_deadline_charge.yaml` | Helpers en sensoren van Charge Deadline: doel, deadline, planning en goedkope vensters |
| `hbc_plus/hbc_battery.yaml` | Batterijen: de fasebewaking (instellingen, fasekaart M1–M6, vermogen en zekeringruimte per fase, overbelastingsalarm, MQTT-statussensoren, het script met standaardwaarden en de melding als een veiligheidsinstelling verandert), de zelftest bij installatie (`script.hbc_selftest_run`, `_abort`, `_apply_phase_map` en de uitslagsensoren) en de batterijkalibratie (instellingen, laatste volle lading per batterij, planning, automatiseringen voor starten en afronden) |
| `hbc_plus/hbc_savings.yaml` | Besparing en rendement (gesplitst vermogen, energietellers, afrekening per kwartier, utility meters, rendement en voorgestelde spread) en de verbruiksvoorspelling (geleerd profiel per kwartier, voorspellingssensoren, schakelaar en marge voor Price, resetscript) |
| `hbc_plus/hbc_dashboard.yaml` | Dashboardhelpers: *Control mode* en modus met hun koppeling aan de strategie, `sensor.hbc_control_state`, `sensor.hbc_steered_by`, *Dashboard mode*, de schakelaars achter de badges *Batterijen*, *Prijzen* en *Strategieën*, en de automatisering die opengeklapte details na 5 minuten weer dichtklapt (de info-pop-ups zelf staan in het dashboard) |
| `hbc_plus/hbc_update_flows.py`, `hbc_plus/hbc-plus-all-flows.json` | v1.4: het script achter *Werk Node-RED-tabbladen bij* en de tabbladen die het plaatst (hetzelfde bestand als in `node-red/`). Geen package: Home Assistant draait het script alleen als je op een knop drukt |

Tot v1.3 waren dit zeven bestanden direct in `packages/` (plus je eigen `hbc_config.yaml`); elk onderdeel heeft nu een sectie in een van de bestanden hierboven, gemarkeerd met `---- <onderdeel> ----`. De entiteit-id's zijn niet veranderd.

**dashboards/**

| Bestand | Inhoud |
| --- | --- |
| `hbc_plus.yaml` | Het dashboard *Home Battery Control Plus* met het Overview en de subweergaven Batteries, Phase guard, Savings, PID Control, Node-RED log, Price guard, Peak shaving, Setup en Connections |
| `hbc_plus.nl.yaml` | Hetzelfde dashboard in het Nederlands (nieuw in v1.3): gebruik een van de twee |

**node-red/** — importeer `hbc-plus-all-flows.json` (alles in één keer) of de losse bestanden.

| Bestand | Tabblad | Wat het doet |
| --- | --- | --- |
| `hbc-plus-all-flows.json` | Alle 16 hieronder | Eén importbestand met alle tabbladen en de HA-servernode |
| `00 master-switch-flow (HBC+).json` | HBC+ Home Battery Master Switch v1.4.2 | Bepaalt wie de Marsteks aanstuurt (RS485, werkmodus); geeft per gedeelde fase maar één batterij terug aan de firmware |
| `00 presets-switch-flow (HBC+).json` | HBC+ Home Battery PID presets v1.4.2 | Zet een PID-preset (Very safe, Safe, Regular) op de PID-helpers |
| `01 start-flow (HBC+).json` | HBC+ Home Battery Start v1.4.2 | De regellus: leest de batterijen, telt de totalen, draait phase planner, strategie en phase guard, schrijft de setpoints, en publiceert de heartbeat |
| `02 strategy-charge (HBC+).json` | HBC+ Strategy Charge v1.4.2 | Laadt van het net tot een doel (vol, SoC, energie of zonneverwachting) |
| `02 strategy-charge-deadline (HBC+).json` | HBC+ Strategy Charge Deadline v1.4.2 | Laadt tot een doel vóór een deadline, in de goedkoopste kwartieren |
| `02 strategy-full-stop (HBC+).json` | HBC+ Strategy Full stop v1.4.2 | Zet alle batterijen op stop |
| `02 strategy-helios (HBC+).json` | HBC+ Strategy Helios v1.4.2 | Voert het plan van de HELIOS Optimizer uit (substrategie, en het geplande vermogen voor Charge en Sell) als *Helios* gekozen is; *Full stop* als `binary_sensor.hbc_helios_plan_ok` uit is |
| `02 strategy-partials (HBC+).json` | HBC+ Strategy Partials v1.4.2 | Charge PV, Zero import en Standby / peak shave |
| `02 strategy-price (HBC+).json` | HBC+ Strategy Price v1.4.2 | Kiest een strategie per prijsperiode (goedkoop, duur, normaal); bevat de gedeelde prijsophaling |
| `02 strategy-schedule (HBC+).json` | HBC+ Strategy Schedule v1.4.2 | Draait een strategie per tijdvak (A t/m E) |
| `02 strategy-self-consumption (HBC+).json` | HBC+ Strategy Self-consumption v1.4.2 | PID-regelaar die het netvermogen op het doel houdt; verdeelt het vermogen over de batterijen |
| `02 strategy-sell (HBC+).json` | HBC+ Strategy Sell v1.4.2 | Ontlaadt naar het net tot een doel |
| `03 battery-oscillation-guard (HBC+).json` | HBC+ Battery Oscillation Guard v1.4.2 | Herkent laad/ontlaad-golven en houdt via de arbiter Full stop vast |
| `03 phase-monitor (HBC+).json` | HBC+ Phase monitor v1.4.2 | Alleen-lezen: publiceert de fasestatus via MQTT voor het dashboard |
| `03 self-test (HBC+).json` | HBC+ Self-test v1.4.2 | Zelftest bij installatie (v1.3): beantwoordt de flowcontrole, meet de fase van elke batterij, voert de strategie *Self-test* uit |
| `03 strategy-arbiter (HBC+).json` | HBC+ Strategy arbiter v1.4.2 | Enige schrijver van de strategiekeuze; kiest tussen je eigen keuze, eigen flows en de Oscillation Guard |
| `README.md` | — | Overzicht van de Node-RED-bestanden en installatie |
| `examples/price-fetch-example.json` | HBC+ Example: price fetch | Voorbeeld van de gedeelde prijsophaling; zit niet in het all-flows-bestand |

**www/hbc-plus/** — kopieer naar de map `www/` van Home Assistant.

| Bestand | Inhoud |
| --- | --- |
| `hbc-plus-dashboard.svg` | Het logo in de kop van het dashboard, als `/local/hbc-plus/hbc-plus-dashboard.svg` |

**assets/logo/** — het HBC+-logo voor de README, GitHub en eigen gebruik (SVG en PNG): op licht, op donker, in één kleur, app-icoon en GitHub-preview.

**docs/**

| Bestand | Inhoud |
| --- | --- |
| `user-guide.en.md` | Deze handleiding in het Engels |
| `gebruikershandleiding.nl.md` | Deze handleiding in het Nederlands |
| `hbc-plus-for-beginners.en.md` | *HBC+ for beginners*: HBC+ installeren, instellen en gebruiken in gewone taal, in het Engels (nieuw in v1.3) |
| `hbc-plus-voor-beginners.nl.md` | *HBC+ voor beginners*: hetzelfde in het Nederlands (nieuw in v1.3) |
| `release-notes/` | Korte release notes per versie, in het Engels (`v1.3.md`) en het Nederlands (`v1.3.nl.md`) |

## Configuratiereferentie

De fasebewakingsentiteiten hieronder komen uit `packages/hbc_plus/hbc_battery.yaml`; hun instellingen en status staan op de subweergave Phase guard (onder *Phase guard settings*), en de standaardwaarden zijn wat *HBC+ phase guard: apply defaults* instelt. De overige HBC+-entiteiten staan onder *Overige HBC+-entiteiten*; de strategie-instellingen staan in *Strategieën en instellingen*.

### Instellingen

| Entiteit | Opties / bereik | Standaard | Wat het doet |
| --- | --- | --- | --- |
| `input_select.house_battery_phase_guard_mode` | Off · Monitor · Enforce | Monitor | Of de faseregels werken |
| `input_select.house_battery_phase_sharing` | One battery per phase · Shared headroom | One battery per phase | Eén batterij per fase, of beide binnen de zekeringruimte |
| `input_select.house_battery_phase_selection` | SoC balance · Fixed order · Rotate daily | SoC balance | Hoe de actieve batterij gekozen wordt |
| `input_number.house_battery_phase_limit_w` | 1000–17250 W | 3680 W | Hoofdzekering per fase: huis en batterijen samen, import en export, gelijk voor L1–L3 |
| `input_number.house_battery_phase_circuit_limit_w` | 500–17250 W | 3680 W | Batterijgroep per fase: de groep die de batterijen van één fase delen; alleen de batterijen tellen |
| `input_number.house_battery_phase_margin_w` | 0–1000 W | 200 W | Phase limit margin: blijft vrij onder zowel de hoofdzekering als de batterijgroep, voor meetfouten en laststappen |
| `input_number.house_battery_phase_switch_soc_delta` | 1–30 % | 5 % | SoC-verschil nodig om de actieve batterij te wisselen |
| `input_number.house_battery_phase_min_dwell` | 1–120 min | 15 min | Minimale tijd dat een batterij actief blijft vóór een SoC-wissel |
| `input_select.marstek_m1_phase` … `m6_phase` | L1 · L2 · L3 · Own circuit | M1/M4 L1, M2/M5 L2, M3/M6 L3 | Op welke fase elke batterij zit |
| `input_boolean.marstek_m1_separate_breaker` … `m6_separate_breaker` | aan · uit | uit | v1.4: deze batterij heeft een eigen automaat en telt niet mee op de batterijgroep |
| `input_number.marstek_m1_breaker_w` … `m6_breaker_w` | 0–17250 W | 0 | v1.4: waarde van die automaat, gebruikt zolang de schakelaar aan staat; 0 = de waarde van de batterijgroep |

Het aantal batterijen komt nog steeds uit `input_number.house_battery_count` (max 6).

### Sensoren

| Entiteit | Bron | Wat het toont |
| --- | --- | --- |
| `sensor.hbc_phase_l1_active` … `l3` | MQTT `hbc/phase/L1` … `L3` | Actieve batterij (M1, M4 of none); attributen standby, mode, room, setpoint, would, reason, since |
| `sensor.hbc_phase_findings` | MQTT `hbc/phase/summary` | Aantal fasen waar HBC+ zou ingrijpen |
| `sensor.hbc_m1_battery_power` … `m6` | Template | Vermogen van die batterij (AC-kant, grootte uit `ac_power`, teken uit DC `battery_power`): positief = ontladen, negatief = laden of eigen verbruik. Getoond op de batterijkaarten; *Batterijvermogen* is de som |
| `sensor.hbc_phase_l1_battery_power` … `l3` | Template | Gemeten som van het batterijvermogen (AC-kant) op die fase |
| `sensor.hbc_phase_l1_charge_headroom` … `l3` | Template | Laadruimte onder de hoofdzekering en de batterijgroep (zelfde formule als Node-RED) |
| `sensor.hbc_phase_l1_discharge_headroom` … `l3` | Template | Ontlaadruimte onder de hoofdzekering en de batterijgroep |
| `sensor.hbc_phase_l1_grid_load` … `l3` | Template | Netvermogen van de fase in % van de hoofdzekering, voor de meter |
| `sensor.hbc_phase_l1_circuit_load` … `l3` | Template | Vermogen op de automaat van de fase die het dichtst bij zijn limiet zit, in % van die limiet, voor de meter |
| `sensor.hbc_phase_l1_circuit_power` … `l3` | Template | v1.4: batterijvermogen op de automaat van de fase die het dichtst bij zijn limiet zit; attributen `limit_w` (waarde van die automaat) en `room_w` (wat de automaten kunnen dragen, min de marge) |
| `sensor.house_battery_installed_max_charge_power` | Template | Gewone som van het max laadvermogen van alle batterijen, ter vergelijking |
| `binary_sensor.hbc_phase_limit_exceeded` | Template | Aan als het netvermogen op een fase 10 s boven de hoofdzekering ligt |
| `binary_sensor.hbc_phase_circuit_limit_exceeded` | Template | Aan als de batterijen op één automaat 10 s meer trekken dan zijn limiet |
| `binary_sensor.hbc_phase_l1_battery_overload` … `l3` | Template | v1.3.2: aan als de batterijen die fase 10 s overbelasten; activeert *Full stop* op Enforce |
| `binary_sensor.hbc_phase_unprotected` | Template | v1.3.2: aan als twee of meer batterijen op één fase samen boven de batterijgroep-limiet (met *Eigen automaat*: de hoofdzekering, of één batterij boven haar eigen automaat) kunnen komen en de fasebewaking niet op *Enforce* staat; attribuut `phases` noemt ze |
| `script.hbc_phase_guard_defaults` | Script | Zet alle HBC+-instellingen en de fasekaart terug op de standaardwaarden |

De template-sensoren en het alarm draaien alleen in Home Assistant en blijven dus werken als Node-RED stilstaat. De MQTT-statussensoren zijn alleen voor weergave en uitgesloten van de recorder, net als de sensoren voor batterijvermogen en ruimte per fase: de subweergave Phase guard toont alleen hun huidige waarde (P5).

### Overige HBC+-entiteiten

| Entiteit | Package | Wat het is |
| --- | --- | --- |
| `sensor.hbc_last_run` | `hbc_control.yaml` | Tijd van de laatste HBC+-heartbeat (MQTT `hbc/heartbeat`) |
| `binary_sensor.hbc_heartbeat_stale` | `hbc_control.yaml` | Aan als er meer dan 5 minuten geen heartbeat (geen goede regelcyclus) was; in *Full control* geeft dit de batterijen terug aan hun firmware |
| `sensor.hbc_health` | `hbc_control.yaml` | Gezondheid van de regellus via MQTT `hbc/health`: `ok`, `warning` of `error` (3+ fouten in 10 minuten); attributen `errors_10m`, `warnings_10m`, totalen, `last_error`, `last_warning`; v1.3: `flows_version`, `packages_version`, `version_ok`, `version_issues`, `flow_versions` (elk tabblad en zijn versie, v1.3); v1.4: `recent` (de verschillende fouten en waarschuwingen van de laatste 10 minuten, hoogstens 8), `duplicate_tabs` (HBC+-tabbladen die meer dan één keer in Node-RED staan). Niet beschikbaar als er 2,5 minuut (v1.4, eerst 15 minuten) niets binnenkwam (v1.3.2) |
| `sensor.hbc_package_version` | `hbc_control.yaml` | v1.3: de nieuwste geïnstalleerde HBC+-versie (packagebestanden en flows); attributen `files` (versie per packagebestand), `flows` en `mixed` (true als major.minor verschilt). De updatecheck vergelijkt GitHub ermee |
| `sensor.hbc_version_<bestand>` | elk packagebestand | v1.3: versie van dat packagebestand, bijvoorbeeld `sensor.hbc_version_hbc_battery`; *HBC+ health* vergelijkt elk met de flows, en het statusvak *Softwareversies* op de subweergave Installatie (*Toon details softwareversies*) toont ze |
| `sensor.hbc_release_number` | `hbc_control.yaml` | v1.3: de geïnstalleerde release als getal (major × 100 + minor: 1.3 = 103), voor de controle van het dashboard op zijn eigen versie |
| `sensor.hbc_latest_version` | `hbc_control.yaml` | v1.3: tag van de nieuwste gepubliceerde HBC+-release op GitHub, opgevraagd bij het opstarten en elke 6 uur; attribuut `html_url` (de release notes) |
| `sensor.hbc_release_manifest` | `hbc_control.yaml` | v1.3: de release in `versions.json` bij die tag; attribuut `parts` (elk onderdeel met zijn versie) |
| `sensor.hbc_open_problem_reports`, `sensor.hbc_open_feature_requests` | `hbc_control.yaml` | v1.4: aantal openstaande probleemmeldingen (label `bug`) en functieverzoeken (label `enhancement`) op GitHub, opgevraagd bij het opstarten en elke 6 uur; staat onder *Info en handleidingen* |
| `sensor.hbc_supporters` | `hbc_control.yaml` | v1.4: aantal supporters op Ko-fi, uit `assets/ko-fi.json` op GitHub; attribuut `names` (supporters die genoemd willen worden) |
| `sensor.hbc_outdated_parts` | `hbc_control.yaml` | v1.3: aantal geïnstalleerde onderdelen ouder dan de nieuwste release van jouw versielijn; attribuut `parts` (`bestand: geïnstalleerd → release`) |
| `sensor.hbc_marketplace` | `hbc_control.yaml` | v1.3: aantal vereiste Marketplace-onderdelen dat niet gevonden is; attribuut `items` (per onderdeel `name`, `type`, `entity`, `installed`, `latest`, `status`: *ok*, *update* of *not found*), gelezen uit de update-entiteit die de Marketplace per onderdeel maakt. v1.4: UI eXtension of card-mod, één van de twee is genoeg |
| `sensor.hbc_component_updates` | `hbc_control.yaml` | v1.3: hoeveel Marketplace-onderdelen, apps (Mosquitto broker, Node-RED) en externe controllers (Batterijplan, HELIOS) een nieuwere versie hebben; attribuut `items` (naam, soort, geïnstalleerd, nieuwste). Verschijnt als blauwe regel onder *Status & bediening* |
| `sensor.hbc_apps` | `hbc_control.yaml` | v1.3: aantal vereiste apps en diensten dat niet werkt (MQTT niet ingesteld of niet verbonden, Node-RED meldt zich niet: 11 minuten geen heartbeat en, sinds v1.4.1, ook geen waarde op `sensor.hbc_health`); attribuut `items` (per onderdeel `name`, `type`, `installed`, `latest`, `status`: *ok*, *update*, *not set up*, *not connected*, *not running*, *unknown*, of voor een app zonder update-entiteit van de Supervisor *not an app* / *standalone*) |
| `sensor.hbc_release_dashboard_number` | `hbc_control.yaml` | v1.3: de dashboardversie van die release als getal, voor de eigen updatemelding van het dashboard |
| `binary_sensor.hbc_update_available` | `hbc_control.yaml` | v1.3: aan als GitHub een nieuwere release heeft of een onderdeel verouderd is; attributen `newer`, `outdated`, `installed`, `latest`, `release_url` |
| `input_boolean.house_battery_control_show_price_list` | `hbc_control.yaml` | De badge *Prijzen* op het Overzicht: toont of verbergt de prijslijst (*Prijsmarkeringen*) in de derde kolom |
| `input_text.house_battery_strategy_active_sub_strategy` | `hbc_control.yaml` | De sub-strategie die HBC+ nu uitvoert, geschreven door Node-RED; `sensor.hbc_control_state` toont haar in gewone woorden |
| `input_select.hbc_control_mode` | `hbc_dashboard.yaml` | *Control mode*: Manual, Schedule (Timed), Price (strategie `Dynamic`) of External; schrijft en volgt `input_select.house_battery_strategy` |
| `input_select.hbc_external_controller` | `hbc_dashboard.yaml` | Controller bij *External*: No controller (beide knoppen uit: Price, HBC+ alleen), HELIOS (strategie Helios) of Batterijplan (Price, en `switch.batterijplan_live` aan); de knoppen schakelen hem met `script.hbc_external_toggle` |
| `input_select.hbc_manual_mode` | `hbc_dashboard.yaml` | De modus bij control mode *Manual*: Self-consumption, Solar only, Zero import, Standby, Charge, Charge deadline, Sell, Stop |
| `sensor.hbc_control_state` | `hbc_dashboard.yaml` | Wat er nu draait, in gewone woorden (badge *Strategy*). Bij Schedule en Price is het altijd de substrategie: wat Node-RED meldt, of, zolang dat nog niet zo is, die welke jouw instellingen voor deze periode of prijsklasse kiezen. Teksten op de badge: *Self-consumption*, *Solar only*, *Zero import*, *Standby*, *Charge*, *Charge deadline*, *Sell*, *Stop*, *Charge only*, *Discharge only*, *Peak shave*, *HELIOS*, *Self-test*; attributen `control_mode`, `mode`, `reason` en `override` (wat jouw keuze nu overstemt) |
| `binary_sensor.hbc_override_active` | `hbc_dashboard.yaml` | Aan zolang een hold, de EV-stoptrigger, de prijsbewaking of een fase-overbelasting een andere strategie laat draaien dan jouw keuze (*Override* op het Overzicht) |
| `sensor.hbc_control_mode_shown` | `hbc_dashboard.yaml` | De control mode zoals de badge *Control mode* hem toont: jouw keuze, maar bij *External* de gekozen controller: *Helios* of *Batterijplan* (ook als die niet kan sturen), of *Price* als beide knoppen uit staan (attribuut `chosen`: jouw keuze) |
| `sensor.hbc_external_version_helios`, `sensor.hbc_external_version_batterijplan` | `hbc_dashboard.yaml` | Versie van de externe controller, onder zijn knop en in de lijst *Softwareversies*: `v<versie>`, *Installed* (geen versie gemeld) of *Not installed*; attribuut `source` zegt waar die vandaan komt. HELIOS: de versie van de HELIOS Optimizer (`input_text.helios_optimizer_version`, anders attribuut `version` van `input_number.helios_optimizer_energy_plan`, anders de versiemarkering van een HELIOS-tabblad buiten HBC+: `sensor.hbc_health`, attribuut `external_versions`; *Not installed* zonder de helpers van de HELIOS Optimizer). Batterijplan: de softwareversie van zijn apparaat, het attribuut `versie` van `sensor.batterijplan`, of zijn HACS-update-entiteit |
| `binary_sensor.hbc_helios_plan_ok` | `hbc_dashboard.yaml` | v1.3: aan als HELIOS een plan heeft dat HBC+ mag uitvoeren: de substrategie in `input_select.helios_optimizer_hbc_sub_strategy` is een HBC+-substrategie en HELIOS schreef zijn helpers minder dan 45 minuten geleden (hij schrijft elke 15 minuten). Gelezen door de flow *HBC+ Strategy Helios* bij elke cyclus en door het dashboard; uit = *Full stop*. Attributen `reason` (`ok`, `not_installed`, `no_plan`, `unknown_strategy`, `stale`) en `age_min` |
| `sensor.hbc_steered_by` | `hbc_dashboard.yaml` | Wie nu beslist: HBC+, Battery (Marstek control), Manual (Manual control), Batterijplan of HELIOS. Een gekozen externe controller die er niet is (niet geïnstalleerd, *Live* uit, geen HELIOS-plan) telt als HBC+ (de batterijen stoppen dan); de prijsgrafiek van wie hij noemt, heeft het blauwe kader |
| `sensor.hbc_controller_shown` | `hbc_dashboard.yaml` | v1.3: de badge *Controller*: *HBC+* zolang HBC+ de batterijen aanstuurt (*Full control*), ook bij *External* + *HELIOS* of *Batterijplan* (die noemt de badge *Control mode*); *Battery* of *Manual* als de Marstek-firmware beslist |
| `binary_sensor.hbc_helios_flow_missing` | `hbc_dashboard.yaml` | Aan als Node-RED zijn tabbladen meldt (`sensor.hbc_health`, attribuut `flow_versions`) maar het tabblad *HBC+ Strategy Helios* daar niet actief bij zit (en ook geen HELIOS-tabblad buiten HBC+ zich meldt). Attribuut `reason`: `no_flow` of `none`. De knop *HELIOS* krijgt dan een rode rand en het Overzicht toont *Geen actieve HELIOS-flow in Node-RED* |
| `sensor.hbc_home_power`, `input_text.hbc_pv_power_entity_id` | `hbc_control.yaml` | *Thuisverbruik* op het Overzicht (W): net (afname positief) + batterijen (ontladen positief) + zon. Vul je sensor voor zonnevermogen (W) in bij *Installatie*, stap 3 op de subweergave Installatie (daar zie je of de sensor gevonden is, met zijn waarde); zonder die sensor telt stroom die direct uit de panelen komt niet mee. Attribuut `solar_included` |
| `input_boolean.hbc_dashboard_mode` | `hbc_dashboard.yaml` | *Dashboard mode*: aan na elke herstart; het Overzicht toont Status & control, Now en de kolom die je kiest met de badge *Batterijen*, *Prijzen* of *Strategieën* (geen na een herstart of bij het aanzetten). De badge *Configure* zet hem uit: de 2e kolom toont dan de instellingen van de actieve control mode; de badge *Dashboard* zet hem weer aan |
| `input_boolean.hbc_show_batteries`, `input_boolean.hbc_show_strategy` | `hbc_dashboard.yaml` | De badges *Batterijen* en *Strategieën*; met *Prijzen* delen ze de derde kolom, één tegelijk |
| `input_boolean.hbc_show_info` | `hbc_dashboard.yaml` | De badge *Info en handleidingen*: toont of verbergt het blok *Info en handleidingen* in de derde kolom, onder de open kolom of los. Uit na elke herstart en bij het aanzetten van Dashboard mode |
| `input_boolean.hbc_show_alert_info`, `input_boolean.hbc_show_steering_info`, `input_boolean.hbc_show_missing_info` | `hbc_dashboard.yaml` | Tik op een melding, of op de regel van Batterijplan of HELIOS, om de details te tonen of te verbergen ; `input_boolean.hbc_show_selftest_details` doet hetzelfde voor de installatiecontrole en de zelftestmelding, `input_boolean.hbc_show_phase_test_details` voor de fasetest (`input_boolean.hbc_show_phase_details` gebruikt het dashboard niet meer: de fasedetails zijn een pop-up op de fasekop) |
| `sensor.hbc_energy_prices_data` | `hbc_control.yaml` | De huidige prijslijst voor het dashboard; attribuut `status` is `ok`, `stale` of `no_data` |
| `binary_sensor.hbc_price_data_missing` | `hbc_control.yaml` | Aan als er een tariefbron gekozen is maar er geen geldige prijzen zijn, of de laatste verlopen zijn (v1.4, `status` = `expired`) |
| `input_text.house_battery_strategy_dynamic_price_sensor` | `hbc_control.yaml` | Optioneel: legt de prijssensor voor Price vast (zie R4) |
| `input_text.hbc_strategy_arbiter` | `hbc_control.yaml` | Status van de Strategy arbiter, teruggezet na een herstart |
| `input_boolean.house_battery_control_has_node_red` | `hbc_control.yaml` | Wordt aangezet door de Start-flow zodra die draait; gebruikt door de checklist *Setup* |
| `sensor.hbc_time` | `hbc_control.yaml` | Lokale tijd (UU:MM) voor de badge *Time* op de dashboardviews |
| `sensor.hbc_self_test_status` | `hbc_battery.yaml` | Zelftest: `running`, `ok`, `warnings`, `errors` of `aborted`; attribuut `checks` (id, label, result, info) |
| `sensor.hbc_self_test_phases` | `hbc_battery.yaml` | Fasedetectie: `ok`, `mismatch`, `uncertain`, `skipped`, `not_started`, `timeout`, `aborted`, `single_phase` (niets te meten); attribuut `batteries` (gemeten en ingestelde fase, stijging per fase, opmerking) |
| `sensor.hbc_self_test_open_errors`, `sensor.hbc_self_test_open_warnings` | `hbc_battery.yaml` | v1.3.1: aantal fouten en waarschuwingen van de laatste zelftest op het Overzicht; attribuut `items` |
| `sensor.hbc_self_test_phase_changes` | `hbc_battery.yaml` | Aantal batterijen waarvan de gemeten fase nu afwijkt van de fasekaart; toont *Apply phase map* |
| `sensor.hbc_load_profile` | `hbc_savings.yaml` | Geleerde dagen; attributen `wd` / `we` (96 kwartiergemiddelden, W), `days_wd`, `days_we` |
| `sensor.hbc_load_forecast` | `hbc_savings.yaml` | Verwacht verbruik, komende 24 uur (kWh); attribuut `forecast` (96 × W vanaf `start`), `learned` |
| `sensor.hbc_load_forecast_expensive` | `hbc_savings.yaml` | Verwacht verbruik in de komende dure kwartieren (kWh) |
| `binary_sensor.hbc_managed_by_batterijplan` | `hbc_prices.yaml` | Aan als Batterijplan (Live) stuurt; attributen `action_now` (L, O, H, V, Z), `solar_override` |
| `binary_sensor.hbc_batterijplan_missing` | `hbc_prices.yaml` | Aan als Batterijplan niet geïnstalleerd is (`switch.batterijplan_live` bestaat niet). De knop *Batterijplan* krijgt dan een rode rand en het Overzicht toont *Batterijplan is niet geïnstalleerd* |
| `binary_sensor.hbc_batterijplan_issue` | `hbc_prices.yaml` | v1.3: aan als *External* + *Batterijplan* gekozen is maar Batterijplan 1 minuut niet kan sturen: niet geïnstalleerd of *Live* uit (attribuut `reason`: `not_installed`, `live_off` of `none`). De automatisering *HBC+ Batterijplan: stop the batteries while Batterijplan cannot steer* (`hbc_dashboard.yaml`) draait dan *Full stop*, en weer Price als hij uitgaat; de knop *Batterijplan* krijgt een rode rand |
| `input_boolean.house_battery_dynamic_use_load_forecast`, `input_number.house_battery_load_forecast_margin`, `script.hbc_load_profile_reset` | `hbc_savings.yaml` | Price gebruikt de voorspelling (standaard uit), marge (standaard 15 %), profiel vergeten |

### Grid Clock-feed en prijsbewaking (v1.2)

| Entiteit | Package | Wat het is |
| --- | --- | --- |
| `input_select.house_battery_gridclock_zone` | `hbc_prices.yaml` | Zone van de Grid Clock-feed (NL, BE) |
| `input_select.house_battery_gridclock_provider` | `hbc_prices.yaml` | Leverancier; de keuzes vult Node-RED uit `index.json` |
| `input_select.house_battery_gridclock_grid_operator` | `hbc_prices.yaml` | Netbeheerder (BE); zijn ct/kWh komt bij de inkoopprijs |
| `input_text.house_battery_gridclock_provider_slug`, `…_grid_operator_name` | `hbc_prices.yaml` | De onthouden keuzes (geschreven door Node-RED) |
| `input_boolean.house_battery_gridclock_hourly` | `hbc_prices.yaml` | v1.4.2: elk kwartier krijgt de gemiddelde prijs van zijn uur (standaard uit) |
| `input_boolean.house_battery_gridclock_own_fees` | `hbc_prices.yaml` | v1.4.2: eigen vergoedingen in plaats van de formule van Grid Clock (standaard uit) |
| `input_number.house_battery_gridclock_own_buy_fee`, `…_own_sell_fee`, `…_own_sell_bonus` | `hbc_prices.yaml` | v1.4.2: inkoopvergoeding incl. btw, terugleverkosten en terugleverbonus (0–30 ct/kWh, standaard 0) |
| `sensor.hbc_grid_clock_feed` | `hbc_prices.yaml` | Laatste ophaalpoging: `ok`, `not modified` of `error`; attributen reden, leverancier, prijzen tot, `own_fees` (`on`, `off`, `not applied`) en `hourly` |
| `sensor.hbc_energy_export_price_now` | `hbc_prices.yaml` | Terugleverprijs van het huidige kwartier |
| `sensor.hbc_energy_market_price_now` | `hbc_prices.yaml` | v1.3: kale marktprijs van het huidige kwartier (Grid Clock `spot`); unavailable bij andere bronnen |
| `binary_sensor.hbc_sell_prices_separate` | `hbc_prices.yaml` | Aan als de prijslijst terugleverprijzen heeft die van de inkoopprijzen verschillen |
| `input_select.house_battery_price_guard_mode` | `hbc_prices.yaml` | Off (standaard) · Monitor · On |
| `input_number.house_battery_price_guard_import_threshold`, `…_export_threshold` | `hbc_prices.yaml` | Drempels in ct/kWh (0–20, standaard 0) |
| `sensor.hbc_price_state` | `hbc_prices.yaml` | `normal`, `export_negative` of `import_negative`; attributen `until`, `next_negative`, `buy`, `sell` |
| `sensor.hbc_price_guard` | `hbc_prices.yaml` | Wat de prijsbewaking de laatste cyclus deed: `override`, `would` of `none`; attributen `action`, `reason` |
| `binary_sensor.hbc_export_price_negative`, `binary_sensor.hbc_import_price_negative` | `hbc_prices.yaml` | Prijstoestand als aan/uit, voor automatiseringen en PV-begrenzers |
| `binary_sensor.hbc_pv_curtail_advised` | `hbc_prices.yaml` | Terugleveren kost geld en de batterijen zijn vol |
| `binary_sensor.hbc_phase_shared` | `hbc_prices.yaml` | Een fase heeft twee batterijen in de fasekaart |
### Meldingen, strategie-holds, kalibratie en besparing (v1.3)

| Entiteit | Package | Wat het is |
| --- | --- | --- |
| `input_text.house_battery_notify_targets` | `hbc_control.yaml` | Waar HBC+-meldingen heen gaan: notify-acties of notify-entiteiten, met komma's gescheiden; leeg = `notify.notify` (v1.3) |
| `script.hbc_flows_check`, `script.hbc_flows_update`, `script.hbc_flows_restore` | `hbc_control.yaml` | De HBC+-tabbladen in Node-RED controleren, bijwerken en terugzetten (v1.4); ze draaien `hbc_update_flows.py` via `shell_command.hbc_flows` |
| `sensor.hbc_package_files`, `binary_sensor.hbc_restart_needed` | `hbc_control.yaml` | Versies van de bestanden in de map `packages/hbc_plus` (attributen `files` en `flows`), en of Home Assistant ze nog moet laden met een herstart; het attribuut `parts` noemt de bestanden die verschillen (v1.4) |
| `sensor.hbc_node_red_tabs_update`, `sensor.hbc_node_red_tabs_previous` | `hbc_control.yaml` | Uitkomst van de laatste controle of het laatste bijwerken, en de versie van de back-up waar je naar terug kunt (v1.4) |
| `script.hbc_notify` | `hbc_control.yaml` | Stuurt een HBC+-melding (`title`, `message`) naar elk doel; gebruikt door alle HBC+-automatiseringen en de Oscillation Guard (v1.3) |
| `script.hbc_notify_send` | `hbc_control.yaml` | Eén doel van `script.hbc_notify`, zodat een fout doel geen andere melding tegenhoudt (v1.3.2) |
| `script.hbc_strategy_hold`, `script.hbc_strategy_release` | `hbc_control.yaml` | Een strategie vasthouden of vrijgeven via de Strategy arbiter vanuit HA (v1.3); hetzelfde via MQTT `hbc/arbiter/request`, antwoord op `hbc/arbiter/result` (MQTT alleen met `input_boolean.hbc_allow_mqtt_requests` aan) |
| `input_boolean.hbc_allow_mqtt_requests` | `hbc_control.yaml` | Strategie-aanvragen via MQTT toestaan; standaard uit (v1.3.2) |
| `sensor.hbc_strategy_holds` | `hbc_control.yaml` | Aantal actieve holds; attributen `base` en `holds` (aanvrager, strategie, actief, vervaltijd) (v1.3) |
| `input_select.house_battery_calibration_mode` | `hbc_battery.yaml` | Off · Notify · Auto (standaard) |
| `input_number.house_battery_calibration_days`, `input_datetime.house_battery_calibration_deadline` | `hbc_battery.yaml` | Kalibreren na (standaard 14 dagen), vol om (standaard 07:00) |
| `sensor.hbc_m1_last_full` … `_m6_` | `hbc_battery.yaml` | Wanneer de batterij voor het laatst zijn laadgrens haalde |
| `input_boolean.hbc_discharging_cutoff_defaults_set` | `hbc_control.yaml` | v1.4.2: aan zodra automatisering `hbc_discharging_cutoff_defaults` de ontlaadgrenzen van een nieuwe installatie op 11 % heeft gezet; niet wijzigen |
| `sensor.hbc_m1_usable_soc` … `_m6_` | `hbc_battery.yaml` | Netto laadtoestand, als *Netto SoC* op de batterijkaarten van het Overzicht (badge naast *Batterijwaarden*; standaard staat de bruto SoC van de batterij, `input_boolean.hbc_show_usable_soc`): 0 % bij de ontlaadgrens, 100 % bij de laadgrens, negatief onder de ontlaadgrens (attributen `soc`, `cutoff`) |
| `sensor.hbc_battery_fleet_usable_soc` | `hbc_battery.yaml` | Netto SoC van alle batterijen samen (bruikbare energie / maximale bruikbare energie); de schaal van de SoC-velden van Charge, Sell en Charge Deadline |
| `sensor.hbc_calibration_due`, `sensor.hbc_calibration_status` | `hbc_battery.yaml` | Aantal batterijen aan de beurt (attributen `batteries`, `days`); leesbare status |
| `input_text.hbc_calibration_state`, `…_saved` | `hbc_battery.yaml` | Planning en bewaarde instellingen, geschreven door de automatiseringen |
| `sensor.hbc_savings_total` | `hbc_savings.yaml` | Besparing sinds installatie (EUR); attributen `cost_with`, `cost_without`, `pv_stored_kwh`, `grid_charged_kwh`, `last_quarter`, `quarters_missing` |
| `sensor.hbc_battery_energy_price`, `sensor.hbc_battery_solar_energy` | `hbc_savings.yaml` | v1.4: gemiddelde prijs van de energie in de batterijen (ct/kWh; net tegen de inkoopprijs, PV tegen 0 ct), en hoeveel ervan zon is (kWh, attribuut `share` in %). Alleen met Grid Clock |
| `sensor.hbc_savings_today`, `_month`, `_year` | `hbc_savings.yaml` | Besparing per dag, maand, jaar (utility meters) |
| `sensor.hbc_cost_with_battery_today` / `_month`, `sensor.hbc_cost_without_battery_today` / `_month` | `hbc_savings.yaml` | Energiekosten met en zonder batterijen |
| `sensor.hbc_pv_stored_energy_month`, `sensor.hbc_grid_charged_energy_month` | `hbc_savings.yaml` | Opgeslagen PV en laden van het net per maand (kWh) |
| `sensor.hbc_grid_import_energy`, `…_grid_export_energy`, `sensor.hbc_battery_charge_energy`, `…_discharge_energy` | `hbc_savings.yaml` | Energietellers (kWh) |
| `sensor.hbc_round_trip_efficiency` | `hbc_savings.yaml` | Rendement over 7 dagen (%), met `warning` |
| `sensor.hbc_m1_round_trip_efficiency` … `m6` | `hbc_savings.yaml` | v1.3.2: rendement van één batterij (%), met `status` (`ok`, `low`, `check`, `little`, `collecting`, `changed`) |
| `sensor.hbc_m1_charge_energy`, `…_discharge_energy` … `m6` | `hbc_savings.yaml` | v1.3.2: energietellers per batterij (kWh, AC-kant) |
| `sensor.hbc_suggested_minimum_spread`, `input_number.house_battery_wear_cost`, `script.hbc_apply_suggested_spread` | `hbc_savings.yaml` | Voorgesteld *Minimaal prijsverschil* (attribuut `basis`: `loss_in_spread` of `wear_only`), slijtagekosten en het script dat het voorstel toepast |
| `input_boolean.house_battery_dynamic_add_regular` | `hbc_control.yaml` | v1.4: ook laden in gewone kwartieren tussen goedkope als die de batterijen niet vol krijgen (standaard uit) |
| `input_boolean.house_battery_dynamic_save_energy` | `hbc_control.yaml` | v1.4: Price bewaart de opgeslagen energie voor de duurste uren (standaard uit, heeft het geleerde verbruiksprofiel nodig) |
| `input_boolean.house_battery_strategy_charge_stop_at_goal`, `…_sell_stop_at_goal` | `hbc_control.yaml` | v1.4: is het doel van Charge of Sell bereikt, dan wordt de strategie bij *Then switch to* je eigen keuze (standaard uit, alleen bij control mode *Manual*) |
| `input_boolean.house_battery_dynamic_use_efficiency` | `hbc_savings.yaml` | Price koppelt op rendement × hoog − laag (standaard uit) |
| `input_boolean.house_battery_control_power_limit_import_follow_peak`, `input_number.house_battery_control_power_limit_import_follow_band` | `hbc_control.yaml` | *Maandpiek volgen* (standaard uit) en *Bandbreedte voor verhogen* (0–2000 W, stap 50) |
| `input_number.house_battery_control_power_limit_import_base`, `input_text.house_battery_control_power_limit_import_raised_month` | `hbc_control.yaml` | Je eigen afnamegrens, bewaard bij de eerste verhoging van de maand, en de maand (`YYYY-MM`) zolang de grens verhoogd is; geschreven door de automatiseringen *HBC import limit: raise to month peak* en *restore at new month* |
| `sensor.p1_meter_peak_demand_current_month` | je P1-integratie of `hbc_config.yaml` (optie C) | Hoogste kwartiergemiddelde van de afname deze maand (W of kW), gelezen door *Maandpiek volgen* |
| `input_select.hbc_captar_limit_type`, `input_number.hbc_captar_minimum_peak`, `input_number.hbc_captar_margin` | `hbc_control.yaml` | *Soort grens* (Instant of Quarter budget; standaard eenmalig per regio: Quarter budget voor Fluvius), *Minimaal aangerekende piek* (0–5000 W, standaard 2500 W) en *Veiligheidsmarge* (0–20 %, standaard 5 %) |
| `sensor.hbc_captar_allowed_power`, `sensor.hbc_captar_quarter_used`, `sensor.hbc_captar_target`, `sensor.hbc_captar_last_quarter` | `hbc_control.yaml` (MQTT `hbc/captar`, `hbc/captar/last_quarter`) | Kwartierbudget nu: toegestaan afnamevermogen (alle cijfers als attributen: `target_w`, `budget_wh`, `used_wh`, `used_pct`, `forecast_w`, `quarter_end`, `source`, `status`), verbruikt deel, doel, en het gemiddelde van het kwartier dat net eindigde |
| `input_text.house_battery_captar_default_for` | `hbc_control.yaml` | De regio waarvoor de standaard van *Soort grens* is toegepast; geschreven door automatisering `hbc_captar_default`, niet aanpassen |
| `sensor.p1_meter_average_demand` | je P1-integratie of `hbc_config.yaml` (optie C) | Gemiddelde afname van het lopende kwartier tot nu (W), gelezen door het kwartierbudget; optioneel |

### Waarden kiezen

- **Hoofdzekering:** de waarde per fase in A × 230 V (3 × 16 A → 3680 W, de standaardwaarde; 3 × 25 A → 5750 W; 3 × 32 A → 7360 W). Een aansluiting heeft op elke fase dezelfde zekering, dus één waarde geldt voor L1–L3.
- **Batterijgroep:** de automaat van de groep die de batterijen van één fase delen (16 A → 3680 W). Andere verbruikers op die groep worden niet gemeten; verhoog dan de marge. Geen aparte batterijgroep? Gebruik de waarde van de hoofdzekering. Heeft een batterij een eigen automaat? Zet dan *Eigen automaat* aan bij haar instellingen op de subweergave Batterijen, vul *Waarde automaat* in en kies *Shared headroom* (v1.4).
- **Marge:** 200 W dekt meetfouten en kleine stappen; hij geldt voor beide limieten. Verhoog hem als een van de alarmen afgaat terwijl batterijen op vol vermogen draaien.
- **Wisseldelta en verblijftijd:** lagere waarden houden de SoC strakker in balans, maar geven meer wissels (relaisklikken). De standaardwaarden geven hooguit één wissel per 15 min per fase.
- **Own circuit:** gebruik dit voor een batterij op een eigen groep die zijn fase niet met een partner deelt achter de hoofdzekering. Hij wordt nooit door de faseregels begrensd, ook niet door de hoofdzekering. Gebruik *Eigen automaat* voor een batterij op een eigen automaat achter dezelfde hoofdzekering.

## In bedrijf nemen: van Monitor naar Enforce

Laat HBC+ een paar dagen op *Monitor* draaien voordat twee batterijen een fase delen. Met één batterij per fase verandert ook Enforce niets, dus je kunt de koppeling kosteloos testen.

1. **Controleer de metingen.** Op de subweergave Phase guard moet het vermogen van elke batterij in de lijst onder zijn fase overeenkomen met de eigen vermogenssensor van die batterij, en *Grid vs fuse* × de zekering moet kloppen met je meter (bijvoorbeeld 10 % van 7360 W = 736 W). Controleer de tekens: op het dashboard geeft ontladen positief batterijvermogen (laden negatief), import geeft positief netvermogen.
2. **Kijk een paar dagen naar Monitor.** In Node-RED toont de status van *HBC+ phase planner* en *HBC+ phase guard* `would: …`. Met één batterij per fase moet de actieve batterij altijd die batterij zijn en hoort `sensor.hbc_phase_findings` op 0 te blijven, behalve als de zekeringruimte begrenst. Een melding *HBC+: phase overload (Monitor)* betekent dat een fase boven zijn limiet bleef met de batterijen als meeveroorzaker: controleer eerst de hoofdzekering en de batterijgroep, want op *Enforce* schakelt dat naar *Full stop*.
3. **Zet op Enforce** onder *Phase guard settings* op de subweergave Phase guard. Zolang elke fase één batterij heeft, hoort er niets te veranderen.
4. **Voeg de tweede batterij op een fase toe** (bijvoorbeeld Marstek M4 op L1): maak zijn entiteiten `marstek_m4_*` aan, verhoog `input_number.house_battery_count` en zet `input_select.marstek_m4_phase` = L1.
5. **Test in deze volgorde**, terwijl je de subweergave Phase guard bekijkt:
   - [ ] Charge op max vermogen: één batterij per fase laadt, de partner staat op 1 W idle en stopt daarna
   - [ ] Sell op max vermogen: de volste batterij ontlaadt
   - [ ] Self-consumption met 4 kW last op één fase
   - [ ] Laden met 2 kW last op L1: de grens moet zakken naar ongeveer 1480 W
   - [ ] Full stop
   - [ ] RS485 uit op de actieve batterij: de partner neemt over na break-before-make
   - [ ] Netwerk van de actieve batterij loskoppelen: de partner moet geblokkeerd blijven en de fase staat stil
6. **Na batterij 5 en 6**: controleer 's nachts of Charge Deadline genoeg goedkope slots boekt voor het max vermogen per fase.

Houd tijdens het testen altijd het dashboard en de HA-alarmen in de gaten: `binary_sensor.hbc_phase_limit_exceeded` en `binary_sensor.hbc_phase_circuit_limit_exceeded` tonen na 10 s boven hun limiet een rode melding op de subweergave Phase guard en het Overzicht.

## Je installatie beveiligen

HBC+ stuurt batterijen die per fase kilowatts kunnen trekken of leveren. Behandel alles wat HBC+ kan aansturen dus als een veiligheidszaak.

**Node-RED-editor.** Wie de Node-RED-editor kan openen, bestuurt Home Assistant en de batterijen: hij kan elke flow wijzigen of opnieuw deployen, en het HA-toegangstoken zit in de servernode *HA System*. De Node-RED-add-on is beschermd door de Home Assistant-login; zet zijn directe poort niet open zonder login. Met Node-RED in Docker of los geïnstalleerd: zet `adminAuth` aan in `settings.js`, stel een `credentialSecret` in (die versleutelt het opgeslagen token), en stel poort 1880 niet open buiten je thuisnetwerk (gebruik een VPN of een reverse proxy met HTTPS en een login).

**Dashboard.** Maak het dashboard *Home Battery Control Plus* *Alleen beheerder* (zie [Stap 4](installatie.nl.md#stap-4--dashboard)). Iedere gebruiker die het kan openen, kan de batterijen aansturen. HBC+-sturing verlaten (*Batterij*, *Handmatig*) vraagt om bevestiging.

**MQTT.** Laat *MQTT-aanvragen toestaan* (subweergave Koppelingen, sinds v1.3.2 standaard uit) uit, tenzij een ander apparaat of programma HBC+ om strategieën vraagt: zolang het aan staat, kan elke client die naar `hbc/arbiter/request` mag schrijven een strategie vasthouden. De HA-fallback vertrouwt de heartbeat op `hbc/heartbeat`. Sinds S1 telt het moment waarop Home Assistant hem *ontving*, dus één nepbericht zet de fallback niet meer voorgoed uit, maar een apparaat dat blijft publiceren op `hbc/heartbeat` kan dat nog wel. Laat alleen de eigen MQTT-gebruiker van Home Assistant naar `hbc/#` schrijven: HBC+ publiceert via HA (`mqtt.publish`), dus niets anders hoeft dat. Met de Mosquitto-add-on: zet *customize* in de configuratie op `active: true, folder: mosquitto` en zet twee bestanden in `/share/mosquitto/` (zie de [add-on-documentatie](https://github.com/home-assistant/addons/blob/master/mosquitto/DOCS.md)). Voorbeeld, pas de gebruikersnamen aan:

```text
# /share/mosquitto/acl.conf
acl_file /share/mosquitto/accesscontrollist
```

```text
# /share/mosquitto/accesscontrollist
# Home Assistant's own MQTT user: HBC+ publishes hbc/* through HA (mqtt.publish)
user homeassistant
topic readwrite #

# every other MQTT user gets only what it needs, and can only READ hbc/
user zigbee2mqtt
topic readwrite zigbee2mqtt/#
topic readwrite homeassistant/#
topic read hbc/#

# only a client you trust to request strategies (for example a PV limiter) may write the request topic
user pvlimiter
topic read hbc/#
topic write hbc/arbiter/request
```

Een ACL-bestand geldt voor **elke** MQTT-gebruiker: geef elke gebruiker die inlogt (Zigbee2MQTT, Tasmota-apparaten, andere add-ons) eigen regels, anders verliest die zijn toegang. Herstart de add-on en controleer of je apparaten nog rapporteren. Een gebruiker met `topic write hbc/arbiter/request` kan elke strategie (*Sell*, *Full stop*) tot 24 uur vasthouden; HBC+ weigert via MQTT alleen de interne aanvragers `guard`, `manual`, `selftest` en `calibration`, en de strategie *Self-test*.

**Home Assistant-gebruikers.** Home Assistant kent geen rechten per entiteit: elke gebruiker, ook een niet-beheerder, kan de guard-modus, de zekeringlimieten en de fasekaart wijzigen. Zet *Alleen beheerder* aan voor het HBC+-dashboard (*Instellingen* → *Dashboards* → het HBC+-dashboard). Dat verbergt het voor niet-beheerders, maar beschermt de helpers niet. Wat elke wijziging wel zichtbaar maakt, is de automatisering *HBC+: notify when a phase guard safety setting changes* (S2), die noemt wie de wijziging deed.

## Dashboard

Het dashboard *Home Battery Control Plus* opent op het Overzicht, voor dagelijks gebruik. De andere weergaven, *Batteries*, *Phase guard*, *Savings*, *PID Control*, *Node-RED log*, *Tariff & price guard* (*Tarief & prijsbewaking*), *Peak shaving*, *Setup* (*Installatie*) en *Connections* (*Koppelingen*), zijn subweergaven: open ze met de tegels onder *Settings & details* (Nederlands dashboard: *Instellingen & details*) op het Overzicht, onder de bediening, en ga terug met de pijl linksboven. De pijl brengt je naar de pagina waar je vandaan kwam, op dezelfde scrollpositie; opende je een subweergave rechtstreeks, via een bladwijzer of melding, dan opent hij het Overzicht bovenaan. Het dashboard is er in het Engels (`hbc_plus.yaml`) en in het Nederlands (`hbc_plus.nl.yaml`); deze sectie gebruikt de Engelse namen. Elke weergave toont de badges *Health* (`sensor.hbc_health`: groene rand bij *ok*, anders rood; tik erop voor de geschiedenis. De status komt binnen via MQTT, dat geen oorzaak meestuurt, dus *What happened* van Home Assistant zegt altijd *No cause was recorded*; de automatisering *HBC+: explain health changes in the logbook* zet daarom bij elke wijziging een regel in *Activity*, met de aantallen, de laatste waarschuwing of fout, een versieprobleem en de oplossingstip), *Controller* (wie de batterijen aanstuurt: *HBC+*, *Battery* of *Manual*, `sensor.hbc_controller_shown`; ook *HBC+* bij control mode *External*, waarvan de badge *Control mode* de controller noemt. Tik erop, zoals op de badge *Control mode*, voor het detailvenster van Home Assistant: de geschiedenis en activiteit tonen wie wanneer stuurde), *Control mode* (*External* alleen zolang HELIOS of Batterijplan echt stuurt; anders draait HBC+ Price en zegt de badge *Price*, `sensor.hbc_control_mode_shown`), *Strategy* (wat er nu draait, in gewone woorden) en *Time*. De subweergaven tonen dezelfde badges, en Node-RED log heeft *Live* op een tweede rij. Het Overzicht heeft ook *Dashboard mode* en, als die uit staat, *Batteries*, *Prices* en *Strategies*. In het Nederlandse dashboard heten de badges *Gezondheid*, *Controller*, *Control mode*, *Strategie*, *Tijd*, *Batterijen*, *Prijzen* en *Strategieën*.

**Info-pop-ups.** Een kop met een ⓘ of een grijze regel eronder opent een pop-up als je erop tikt (browser_mod): waarvoor de instelling of kaart dient, en aan het eind *Meer in de gebruikershandleiding*, een link naar het bijbehorende stuk van deze handleiding. Koppen die een andere weergave of een link openen, blijven dat doen.

| Weergave | Waarvoor |
| --- | --- |
| Overview · Status & control | Bovenaan de meldingen, alleen als die er zijn; de kop *Strategie & bediening* (ⓘ: wat de meldingen betekenen), *Controller* (*HBC+* = Full control, *Battery* = Marstek control, *Manual* = Manual control), *Control mode* (Manual, Schedule, Price, External), *Override* en *Held by*, de regel *Managed by Batterijplan* of *HELIOS*, en de prijsgrafiek onder *Pricing* met legenda |
| Overview · Settings & details | *About these tiles* (Nederlands dashboard: *Over deze tegels*; ⓘ: wat elke tegel opent en toont) en vier rijen tegels die de subweergaven openen (de laatste opent *Energieoverzicht*): *Batteries* (de bruto SoC over alle batterijen), *Phase guard* (de guard-modus) en *Peak shaving* (*Import*, *Export*, *Import + export* of *Uit*); *Savings* (het bedrag van deze maand), *Tariff Source* (Nederlands dashboard: *Tariefbron*; opent de subweergave Tariff & price guard en toont de gekozen bron, zoals *Grid Clock*) en *Connections*; *PID Control* (de gekozen preset), *Node-RED log* (*ok*, of het aantal fouten van de laatste 10 minuten, of het aantal waarschuwingen als er geen fouten zijn; *draait niet* binnen 2,5 minuut nadat Node-RED of het tabblad *HBC+ Home Battery Start* stopt, of als de verbinding met MQTT of Home Assistant weg is) en *Setup* (de uitslag van de laatste installatiecontrole). De iconen tonen de status in kleur: *Batteries* groen vanaf 70 %, geel vanaf 30 %, daaronder rood; *Savings* groen als het bedrag positief is, rood als het negatief is; *Phase guard* geel op *Monitor*, groen op *Enforce*; *Tariff Source* volgt de prijsbewaking: geel op *Monitor*, groen op *On*; *Peak shaving* groen als de grens voor afname, die voor teruglevering of allebei aan staan; *PID Control* groen zolang de PID draait, dat wil zeggen: hij schreef de laatste 3 minuten zijn foutsignaal (`input_number.house_battery_control_error_signal`) terwijl HBC+ stuurt; *Node-RED log* groen bij *ok*, geel bij waarschuwingen, rood bij fouten of *draait niet*; *Setup* groen als elke installatiestap klaar is en de controle ok is, geel bij waarschuwingen, rood bij fouten. In alle andere gevallen, en bij *Connections*, houdt het icoon zijn gewone kleur |
| Overview · control mode | De instellingen van de gekozen control mode: de modustegels (*Manual*); de tijdvakken A–E (*Schedule*), met een statusvak voor het tijdvak nu en de andere tijdvakken; de strategieën voor gewone, goedkope en dure periodes (*Price*), met een statusvak voor het kwartier nu en het volgende goedkope en dure blok (*Now: Regular quarter · Self-consumption*, *Next cheap: tomorrow 02:00–05:00 (Charge)*); of de keuze *HELIOS* of *Batterijplan* met zijn status (*External*). *Charge*, *Charge Deadline* en *Sell* beginnen elk met een statusvak: het doel en wat er nog te gaan is (*Charging to 90 % · 3.2 kWh to go*), het venster, de planning en de verwachte tijd (*Ready by 07:00*), en wat er daarna draait. De kaart van wat nu draait, heeft een blauw kader: de prijsklasse van het huidige kwartier (*Price*) of het actieve tijdvak (*Schedule*, één kaart per tijdvak en één voor *Rest van de dag*) |
| Overview · Now | Alleen in *Dashboard mode*: batterij-energie (resterende tijd, bruikbare kWh en netto SoC, negatief onder de ontlaadgrens, en met Grid Clock de gemiddelde prijs), net- en batterijvermogen nu, control mode en strategie over 12 uur, de PID-uitgang, de laatste 24 uur en, met *Controller* op *HBC+*, de tegel *Volgend kwartier* (de strategie voor het volgende kwartier en waarom) |
| Overview · derde kolom | Eén van drie, gekozen met de badges: *Batteries* (bruto of netto SoC, vermogen, maximaal vermogen en fase per batterij, en de handleidingen), *Prices* (de prijslijst, *Price marks*) of *Strategies* (doelen en vervolgstrategie voor Charge, Charge Deadline en Sell, voor zover de control mode ze gebruikt; de strategie die nu draait, heeft een blauw kader, en in *Dashboard mode* is dat de enige die verschijnt, met Self-consumption, Solar only, Zero import, Standby en Stop als één blauwe kaart). Er staat er maar één: de badge van de open kolom is gemarkeerd. Eén aanzetten zet de andere twee uit, en HBC+ controleert dit opnieuw als Home Assistant start. Met HELIOS is er geen kolom *Strategies* |
| Batteries (subweergave) | *Batterijrendement* (statusvak, *Price gebruikt gemeten rendement*, *Slijtagekosten* en het voorgestelde *Minimaal prijsverschil*), *Battery calibration* (plan en dagen sinds vol per batterij, *Instellingen batterijkalibratie* ingeklapt, met *Nu kalibreren*), *Battery life* (laadvolgorde, inactiviteit en omschakelen), en per batterij een kaart: wat hij nu doet (*M1 · L1 · discharging 739 W*), een balk van zijn bruikbare bereik (ontlaadgrens tot laadgrens, met de bruikbare kWh) en hoe vol hij daarbinnen is (*84 % · 3.7 kWh left*), het maximale vermogen uit en in (*Max power: out 2.5 kW, in 2.5 kW*), het rendement over 7 dagen met de energie erin en eruit, en een ingeklapte regel *Instellingen Marstek M1* (M2, M3 …) met de fase, *Stoppen met ontladen bij* (0–80 %, voor Marstek is 11 % het advies), *Stoppen met laden bij*, het maximale ontlaad- en laadvermogen en *Eigen automaat* met de *Waarde automaat* (v1.4) |
| PID Control (subweergave) | Een statusvak met de preset en zijn waarden (groen binnen het veilige bereik, amber erboven), *PID preset* met *Gains* (Kp, Ki, Kd) en *Smoothing and target* ingeklapt eronder, en de PID-geschiedenis |
| Phase guard (subweergave) | De kaarten L1 · L2 · L3, *Phase guard settings* (overbelastingsalarmen, één statusvak met de guard-modus, batterijen per fase, aandachtspunten, hoofdzekering, batterijzekering en marge, dan de instellingen) en de *Battery phase test* (één uitslagregel, details op een tik). Op het Nederlandse dashboard: *Instellingen fasebewaking* en *Fasetest batterijen* |
| Peak shaving (subweergave) | De netvermogensgrenzen voor afname en teruglevering, elk met een statusvak (*Import limit 2.500 W*, *Raised to 2.900 W (month peak)*, *Export peak shaving is off*). De afnamekaart heeft bovenaan *Import peak shaving* en *Limit type* en de getallen ingeklapt onder *Limits* en *Month peak* (met *Month peak (15 min)*); met *Quarter budget* eindigt het statusvak met *This month* en *Settings* (*max 25.000 W · min 2.500 W · margin 5 %*). W- en Wh-waarden in de statusvakken hebben een punt als duizendtalscheiding. Op het Nederlandse dashboard: *Peak shaving bij afname*, *Soort grens*, *Grenzen*, *Maandpiek*, *Deze maand* en *Instellingen* |
| Savings (subweergave) | Drie kolommen. Geld: één kaart met de besparing van vandaag, deze maand en dit jaar en de energiekosten van vandaag met en zonder batterijen, met Grid Clock ook de energie in de batterijen, de gemiddelde prijs daarvan en hoeveel ervan zon is, dan *Laatste 30 dagen* (besparing per dag, netto totaal in de kop). Energie: *Geladen per maand* (deze maand in de kop van de grafiek, de laatste 12 maanden als staven). De verbruiksvoorspelling: statusvak, grafiek per kwartier in kW (komende 24 uur en dure kwartieren in de kop) en de schakelaar. Getallen hebben een punt voor duizendtallen en een komma voor decimalen |
| Energy overview (subweergave; Nederlands dashboard: *Energieoverzicht*) | *Hoe je de grafieken leest* (ⓘ) en drie grafieken: *Vermogen op een dag, in W* voor een dag die je kiest, *Laatste 30 dagen, kWh per dag* en *Laatste 12 maanden, kWh per maand*. Elke grafiek toont afname, batterijen ontladen en zon boven de nullijn, en teruglevering en batterijen laden eronder, met thuisverbruik als lijn (dag) of onder de nullijn (30 dagen, 12 maanden), en de totalen in kWh boven en onder de grafiek, ook van de zon die je teruglevert (zie [Energieoverzicht](#energieoverzicht)) |
| Setup (subweergave, Nederlands dashboard: *Installatie*) | De checklist *Setup* (na afronden: een statusvak met de negen installatiestappen en *Show onboarding details*), de *Installatiecontrole* ([Zelftest bij installatie](#zelftest-bij-installatie)), dan *Softwareversies* (een statusvak, groen *HBC+ v1.4.1 · all parts in order* met het dashboard, de flows, de packagebestanden, de Marketplace-onderdelen en de apps, amber met wat je moet nakijken, blauw als er een nieuwe release is; *Show software version details* opent de volledige lijst: de HBC+-release, dan het dashboard, elk Node-RED-tabblad, elk packagebestand, elk Marketplace-onderdeel en elke app met zijn versie, gegroepeerd onder *Node-RED flows*, *Package files*, *Marketplace* en *Apps*; een onderdeel van een andere release of dat ontbreekt in rood, een nieuwere Marketplace-versie in oranje), met daaronder de volgende stap van een update en de knoppen *Controleer Node-RED-tabbladen*, *Werk Node-RED-tabbladen bij* en *Zet de vorige tabbladen terug* (v1.4, zie [De Node-RED-tabbladen bijwerken](#de-node-red-tabbladen-bijwerken)) |
| Connections (subweergave, Nederlands dashboard: *Koppelingen*) | *EV stop trigger*, *MQTT requests* en *Notifications*. Net als de prijsbewaking begint elk met een statusvak dat in woorden zegt hoe het ervoor staat (bijvoorbeeld *Sending to notify.notify (default)*, *Car not charging · Full stop when it starts*, *Price guard is off · Next negative price: …*), met een waarschuwing als er iets nagekeken moet worden (een invoer die geen notify-actie is, een EV-sensor zonder waarde, prijsbewaking *On* zonder Grid Clock). |
| Tariff & price guard (subweergave, Nederlands dashboard: *Tarief & prijsbewaking*; je opent hem met de tegel *Tariff Source*; vóór v1.4 *Settings*) | 1e kolom: *Tariff data source* (vóór v1.4 op het Overzicht) met een statusvak (*Grid Clock · Zonneplan*, de zone, in België de netbeheerder en tot wanneer er prijzen zijn; amber als de feed een fout meldt, rood zonder bron), de bron, en *Details* ingeklapt eronder. 2e kolom: *Price guard settings*: een statusvak (de volgende negatieve prijs, of wat de prijsbewaking nu doet en, op *On*, waarom die niet ingrijpt), de modus, met *Thresholds* ingeklapt eronder (verborgen zolang die op *Off* staat). De instellingen van de fasebewaking staan op de subweergave Phase guard. |
| Node-RED log (subweergave, vóór v1.4 *Logging*; elders in deze handleiding is *het Node-RED-log* het eigen log van Node-RED) | *Fouten en waarschuwingen*: de verschillende berichten achter het aantal op de tegel, met hoe vaak en wanneer elk het laatst kwam, ook zonder *Live* (v1.4); dan *Flow trace* en *Insights*: de route van de laatste tick en de uitleg van elke node; druk op de badge *Live* (*Insights mode*, gaat na 5 min vanzelf uit) |

**Dashboard mode** (`input_boolean.hbc_dashboard_mode`) staat aan na elke herstart van Home Assistant: het Overzicht toont dan *Status & control* en *Now*, en als 3e kolom wat je opent met *Batteries*, *Prices* of *Strategies* (één tegelijk; de badge van de open kolom is gemarkeerd, en na een herstart of bij het aanzetten van Dashboard mode is er geen open). Met control mode *External* en *HELIOS* of *Batterijplan* aan is de grafiek onder *Pricing* dan de plangrafiek van die controller in plaats van de HBC+-grafiek. De badges staan in twee rijen: bovenaan *Health*, *Controller*, *Control mode*, *Strategy*, *Quarter* en *Time* (blauw), eronder de schakelaars *Dashboard*/*Configure*, *Batteries*, *Prices*, *Strategies* en *Info & guides* (grijs; amber zolang open). Zet Dashboard mode uit met de badge *Configure* om bij elke instelling te kunnen; een knop onder *Controller* of *Control mode* zet hem ook uit (`script.hbc_dashboard_select`), zodat de instellingen van je keuze meteen verschijnen: *Now* maakt dan plaats voor de instellingen van je control mode (Manual, Schedule, Price of External), en de 3e kolom houdt wat je open had; terug naar Dashboard mode maakt hem leeg. De badge *Info & guides* toont of verbergt de links naar de handleidingen onderaan die kolom, in beide modi; standaard staat hij uit. De badge *Dashboard* zet hem weer aan.

Onder de titel *Status & bediening* opent de kop **Strategie & bediening** (ⓘ) een popup die dit deel van het Overzicht uitlegt: hier staan waarschuwingen (oranje), fouten (rood) en informatie (blauw), en je klikt op een item voor meer details. Op het Overzicht verschijnen meldingen alleen als er iets aandacht nodig heeft, elk als één regel. Tik erop om de details te tonen of te verbergen (de volledige tekst en, bij bekende problemen, een regel *Fix*). Elke weergave opent met alles ingeklapt: de ingeklapte instellingsregels beginnen dicht bij elke paginalading, en details die je openklapte (meldingen, de regel van Batterijplan of HELIOS, de details van de zelftest) klappen 5 minuten na je laatste tik en na een herstart van Home Assistant weer dicht:

- **Setup: N of 6 steps done** — tot je de checklist *Setup* afrondt; de link opent de subweergave Installatie.
- **HBC+ is not steering the batteries** — geen goede regelcyclus terwijl *Controller* op *HBC+* (*Full control*) staat: Home Assistant heeft de batterijen teruggegeven aan hun eigen firmware. HBC+ draait een regelcyclus bij elke update van `sensor.p1_meter_power`; is de P1-meter niet beschikbaar of kwam er al meer dan 5 minuten geen nieuwe waarde, dan zegt de melding dat: controleer de P1-meter en zijn integratie in Home Assistant (herlaad die). Anders: controleer of Node-RED draait. Zolang deze melding staat, zijn de regels van Batterijplan en HELIOS verborgen.
- **HBC+ logged a problem** of **HBC+ keeps logging errors** — `sensor.hbc_health` staat op *warning* of *error*; de melding toont de aantallen van de laatste 10 minuten, het laatste bericht met zijn tijd (*Latest at 10:53 (58 seconds ago)*; Nederlands dashboard: *Laatste om 10:53*), en bij bekende problemen een regel *Fix*. De aantallen gaan over 10 minuten: heb je de oorzaak opgelost, dan wordt de melding zo'n 90 s na het laatste bericht blauw (*No new HBC+ errors since …*) en verdwijnt ze 10 minuten erna, met het tijdstip waarop dat gebeurt.
- **Phase fuse overloaded** en **Battery circuit overloaded** — dezelfde alarmen als op de subweergave Phase guard. De tweede noemt de fase, het vermogen en de limiet van de automaat die erboven zit (v1.4).
- **EV is charging** — de EV-stoptrigger is actief en gaat boven de strategie.
- **Gedeelde fase zonder bescherming** — oranje, onder *Status & bediening*: twee of meer batterijen delen een fase en kunnen samen boven de batterijgroep-limiet komen, terwijl de fasebewaking op *Off* of *Monitor* staat (`binary_sensor.hbc_phase_unprotected`). Met *Eigen automaat* aan (v1.4) verschijnt de melding ook als de batterijen op die fase boven de hoofdzekering kunnen komen, of één batterij boven haar eigen automaat. Zet de fasebewaking op *Enforce*, of verlaag het maximale vermogen van die batterijen. Nieuw in v1.3.2.
- **No energy prices** — `binary_sensor.hbc_price_data_missing` staat aan; Price draait zijn stand voor de *gewone periode* (zie R3). Tik erop voor wat je moet nakijken.
- **No tariff source · Full stop** — Price is gekozen terwijl *Tariff data source* op *None* staat, dus elke batterij stopt.
- **Price guard** — de prijsbewaking overschrijft een strategie; de melding noemt de actie.
- **Override** en **Held by** — er draait iets anders dan je control mode en modus: een fase-overbelasting, de Oscillation Guard, de EV-stoptrigger, de prijsbewaking, of een hold in de Strategy arbiter (wie welke strategie vasthoudt, en tot wanneer). Je keuze komt terug als het voorbij is.
- **Managed by HELIOS Optimizer (Live)** en **Managed by Batterijplan (Live)** — HELIOS of Batterijplan beslist wat de batterijen doen (zie [Aangestuurd door Batterijplan](#aangestuurd-door-batterijplan)). Verborgen zolang HBC+ niet stuurt, en bij control mode *External*, waar de gekozen controller het al zegt.
- **No active HELIOS flow in Node-RED** (Nederlands dashboard: *Geen actieve HELIOS-flow in Node-RED*) — control mode *External* + *HELIOS*, maar het tabblad *HBC+ Strategy Helios* is niet actief in Node-RED. *Home Battery Start* heeft dan geen flow om aan te roepen en de batterijen houden hun laatste instelpunt: importeer `node-red/hbc-plus-all-flows.json` opnieuw (verwijder eerst elk HBC+-tabblad), of kies een andere control mode. De knop *HELIOS* heeft een rode rand.
- **HELIOS has no plan · batteries stop** (Nederlands dashboard: *HELIOS heeft geen plan · batterijen stoppen*) — control mode *External* + *HELIOS*, maar HELIOS heeft geen bruikbaar plan (`binary_sensor.hbc_helios_plan_ok` uit; het attribuut `reason` zegt waarom: `not_installed`, `no_plan`, `unknown_strategy` of `stale`, meer dan 45 minuten niets geschreven): de HELIOS-flow draait *Full stop* tot HELIOS een nieuw plan schrijft, en de badge *Controller* zegt *HBC+*. Vlak na een herstart van Home Assistant is dit even normaal, tot HELIOS zijn eerste plan heeft berekend; de waarschuwing in het Node-RED-log komt pas na 3 minuten (v1.4.2). Controleer HELIOS op zijn eigen dashboard, of kies een andere control mode. Tik op de kop om de uitleg eronder open te klappen, in dezelfde kaart.
- **Batterijplan is not installed** — control mode *External* + *Batterijplan*, maar Batterijplan is niet geïnstalleerd, dus stoppen de batterijen (*Full stop*). De knop *Batterijplan* heeft een rode rand.
- **Batterijplan is not steering** — control mode *External* + *Batterijplan*, maar Batterijplan stuurt niet: *Live* staat uit, of HBC+ staat niet op Price omdat er een hold of override loopt. Tik erop om te zien welke van de twee. Staat *Live* een minuut uit, dan stoppen de batterijen (*Full stop*) en krijgt de knop *Batterijplan* een rode rand: zet *Live* aan in Batterijplan, of tik twee keer op *Batterijplan* (uit en aan) zodat HBC+ het opnieuw probeert.
- **HBC+ vX.Y.Z is available** — onder *Status & control*: GitHub heeft een nieuwere HBC+-release dan je geïnstalleerd hebt (`binary_sensor.hbc_update_available`), met een link naar de release notes.
- **Not every part of HBC+ vX.Y.Z is installed** — een packagebestand, de flows of het dashboard is ouder dan de nieuwste release van jouw versielijn; de melding noemt ze (`sensor.hbc_outdated_parts`).
- **Dashboard vX does not match HBC+ vY** — het dashboard is van een andere release dan je packages en flows. Is het dashboard ouder, plak dan `dashboards/hbc_plus.nl.yaml` (Engels: `hbc_plus.yaml`) van dezelfde release opnieuw. Is het nieuwer, vervang dan de map `packages/hbc_plus/`, herstart Home Assistant en installeer de Node-RED-flows; de weergave Installatie toont de volgende stap (v1.4).
- **Zelftest: fouten gevonden** (rood) of **Zelftest: waarschuwingen** (oranje) — onder *Status & bediening*: de laatste zelftest heeft iets gevonden dat je moet oplossen, zoals een oud HBC-packagebestand, een ontbrekende strategie-optie, een verkeerd meldingsdoel of een batterij op een andere fase dan ingesteld (`sensor.hbc_self_test_open_errors`, `sensor.hbc_self_test_open_warnings`). Het is één regel: rood zodra er een fout is; tik erop voor alle fouten (❌) en waarschuwingen (⚠️). De regel blijft tot je de installatiecontrole opnieuw draait (subweergave *Installatie*). Niet erbij staat wat het Overzicht al live bewaakt (P1-meter, heartbeat, *Controller*, prijzen, *HBC+ health*, EV-stoptrigger, gedeelde fase), en de controle *P1 power per phase* zolang de fasebewaking op *Off* staat (eenfasig). Nieuw in v1.3.1.
- **Marketplace-onderdelen niet gevonden** — oranje, onder *Status & bediening*: HBC+ vindt een of meer van de Marketplace-onderdelen die het nodig heeft niet (Cheapest Energy Hours, UI eXtension, apexcharts-card, fold-entity-row, browser_mod; `sensor.hbc_marketplace`; card-mod telt ook, in plaats van UI eXtension). Tik erop om te zien welke, installeer ze via de Marketplace en herlaad de browser. Nieuw in v1.3.1.
- **Nieuwere versies van Marketplace-onderdelen, apps of controllers** — blauw, onder *Status & bediening*: een Marketplace-onderdeel dat HBC+ gebruikt (Cheapest Energy Hours, UI eXtension of card-mod, apexcharts-card, fold-entity-row, browser_mod), de app Mosquitto broker of Node-RED, of Batterijplan of HELIOS heeft een nieuwere versie (`sensor.hbc_component_updates`). Tik erop voor de lijst, met de geïnstalleerde en de nieuwste versie. HBC+ installeert zelf niets: werk bij onder *Instellingen* → *Updates* of in de Marketplace.

De subweergave **Phase guard** beantwoordt drie vragen in één oogopslag: welke batterij werkt er op elke fase, hoe dicht zit elke fase bij zijn zekering, en waarom. Van boven naar beneden:

- **Badges** — *Health*, *Controller*, *Control mode*, *Strategy*, *Afname 15 min* (bij *Quarter budget*), *Injectie 15 min* (met teruglever-peakshaving aan) en *Time*.
- **L1 · L2 · L3** — één kaart per fase: wat er op de fase gebeurt (*Charging · M1*, *Handing over · M5 → M2* terwijl de ene batterij het werk aan de andere overdraagt (de nieuwe toont *taking over* tot hij draait), *No battery on this phase*, of *Standby* met de reden: *L2 covers the current demand* als een andere fase het werk doet, of *Self-consumption asks no battery power at the moment* als de strategie geen batterijvermogen nodig heeft); een oranje regel alleen als HBC+ iets corrigeert of zou corrigeren (*limit L1 to 2200 W*, *move L1 from M1 to M4*); twee balken, *Grid vs fuse* en *Batteries vs circuit*, met het vermogen in W en het % van de grens; en elke batterij op de fase met een kleine SoC-balk (rood naar groen naarmate hij voller is), zijn SoC en wat hij doet (*charging* of *discharging* met zijn vermogen, *active*, *waiting* of *idle*). Tik op de fasekop (**L1**) voor de details: waarom deze batterij, sinds wanneer, het setpoint zolang een batterij werkt, de resterende ruimte, de guard-modus, en hoe je de balken leest.
- **Phase guard settings** — rode alarmen, alleen zichtbaar zolang `binary_sensor.hbc_phase_limit_exceeded` (hoofdzekering) of `binary_sensor.hbc_phase_circuit_limit_exceeded` (batterijgroep) aan staat; anders één statusvak: groen *All phases within limits* (met de guard-modus, batterijen per fase, het aantal *phase findings*: fasen waar de batterijen afwijken van de faseregels, en de hoofdzekering, batterijzekering en marge), amber *HBC+ is keeping a phase within its limits* of, in *Monitor*, *N findings Enforce would correct* (met wat hij zou veranderen), of *Phase guard is off*; eronder amber *Margin is 0 W* als de marge 0 is. Dan de instellingen: *Guard mode*, en ingeklapt *Limits*, *Battery choice* en *Planners*.
- **Grid power limits & peak shaving** (sinds v1.4 op de subweergave **Peak shaving**) — de netvermogensgrens bij afname (capaciteitstarief, met *Follow month peak*, de bandbreedte en de maandpiek) en bij teruglevering. Wil je peak shaving houden terwijl de auto laadt, zet de EV-stoptrigger dan op *Standby / peak shave* (subweergave Koppelingen).

De instellingen van de fasebewaking zelf staan op deze subweergave, onder *Phase guard settings*: guard-modus, sharing, hoofdzekering, batterijgroep, limietmarge, batterijkeuze, SoC-verschil, verblijftijd, het geïnstalleerde maximale laadvermogen en het maximale laadvermogen dat HBC+ aan planners meldt. De fase van elke batterij stel je in op de subweergave Batteries, onder *Marstek M1…M6* (alleen de batterijen die meetellen in *Number of batteries* zijn zichtbaar).

De twee balken per fase volgen vanzelf de instellingen van de fasebewaking, in % van de grens, met 0 W in het midden: **Grid vs fuse** toont het netvermogen van de fase tegen *Grid fuse per phase* (`sensor.hbc_phase_lN_grid_load`; afname naar rechts, teruglevering naar links), en **Batteries vs circuit** toont de batterijen op de fase tegen *Battery circuit per phase* (`sensor.hbc_phase_lN_circuit_load`; laden naar rechts, ontladen naar links). Met *Eigen automaat* aan (v1.4) toont deze balk de automaat op die fase die het dichtst bij zijn limiet zit. Afname en laden (rechts van het midden) zijn altijd rood; teruglevering en ontladen (links) zijn groen tot 95 %, oranje vanaf 95 % en rood vanaf 100 %. Het percentage zegt hoe dicht de zekering of de batterijgroep bij zijn grens zit; bij 100 % of meer is hij overbelast. De fasebewaking grijpt zelf al in bij de grens min *Phase limit margin*.

## Problemen oplossen

| Symptoom | Waarschijnlijke oorzaak | Oplossing |
| --- | --- | --- |
| *External* + *HELIOS* gekozen, maar de batterijen stoppen (*HELIOS heeft geen plan*) | HELIOS schreef geen plan, een onbekende substrategie, of meer dan 45 minuten niets | Controleer `binary_sensor.hbc_helios_plan_ok`, attribuut `reason`; bij `stale`: controleer of de HELIOS Optimizer draait (elke 15 minuten) |
| Subweergave Phase guard toont *unknown* bij de actieve batterij | MQTT niet ingesteld, of Phase monitor-tabblad uitgeschakeld | Controleer de MQTT-integratie; schakel *HBC+ Phase monitor v1.4.2* in |
| *Read HA states (fast)* geel: `fallback to old reads` | *Expose to global context* staat uit op de servernode | Zet het aan in *HA System*, Deploy |
| Plannerstatus toont niets of `guard off` | Guard-modus staat op Off | Zet Monitor of Enforce |
| Laadruimte altijd 0 of veel te laag | Verkeerd teken op de P1-fasesensoren of het batterijvermogen | Maak import en laden positief (Vereisten) |
| Beide batterijen op een fase draaien tegelijk bij *One battery per phase* | Guard op Off of Monitor, of de fasekaart klopt niet | Zet Enforce; controleer `input_select.marstek_mN_phase` |
| Partner neemt nooit over | Teruglezing van de oude batterij verouderd (break-before-make blokkeert bewust) | Herstel de Modbus-verbinding van de oude batterij |
| Overbelastingsalarm gaat kort af bij het inschakelen van een grote last | Laststap vóór de volgende tick | Normaal voor enkele seconden; verhoog de marge als het 10 s duurt |
| Health toont *No P1 data* en de batterijen staan stil | De P1-meter is offline of hangt | Controleer voeding, netwerk en integratie van de meter; HBC+ start vanzelf weer |
| Nieuwe instellingen staan na installatie op hun minimum | Standaardwaarden nooit toegepast | Voer *HBC+ phase guard: apply defaults* uit |
| Charge Deadline boekt te weinig uren | Guard niet op Enforce met 6 batterijen, dus het telt 15000 W | Zet Enforce |
| Na een update zijn de HBC+-tabbladen nog de oude versie, of staan ze er dubbel | De oude tabbladen zijn niet vóór de import verwijderd: Node-RED slaat een bestaande flow over, of importeert een kopie | Met de Node-RED-app: *Controleer Node-RED-tabbladen* en daarna *Werk Node-RED-tabbladen bij* op de weergave Installatie (v1.4). Met de hand: verwijder elk HBC+-tabblad, importeer `hbc-plus-all-flows.json` opnieuw en deploy ([HBC+ bijwerken](installatie.nl.md#hbc-bijwerken)) |
| Melding met *Duplicate HBC+ tabs in Node-RED*, vaak met link-call-fouten en batterijen die niet meer reageren (v1.4) | Een HBC+-tabblad staat meer dan één keer in Node-RED, dus de Start-flow kan het niet aanroepen | Met de Node-RED-app: *Controleer Node-RED-tabbladen* en daarna *Werk Node-RED-tabbladen bij* op de weergave Installatie (v1.4). Met de hand: verwijder elk HBC+-tabblad, alle kopieën, importeer `hbc-plus-all-flows.json` één keer en deploy; de waarschuwing verdwijnt na 10 minuten |
| Een dashboardknop opent niet de juiste weergave | Dashboard van vóór v1.4: de links werken alleen met de URL `home-battery-control-plus` | Plak `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml`) van deze release opnieuw; sinds v1.4 werken de links met elke URL |
| De dashboardkop toont een kapotte afbeelding in plaats van het logo | `www/hbc-plus/` staat niet in de map `www/` van HA, of die map is na de laatste herstart aangemaakt | Kopieer `www/hbc-plus/` naar de map `www/` van HA en herstart Home Assistant (stap 2) |
| *PID analysis* (tabblad PID Control) toont *Unable to load history: Invalid start_time* | Dashboard van voor v1.3: de grafiek vraagt maar 90 s geschiedenis op, en de klok van je telefoon of computer loopt meer dan 90 s voor op de HA-server | Plak het dashboard van deze release opnieuw (die toont 6 minuten); synchroniseer ook de klokken van het apparaat en de HA-server (NTP) |
| Link call naar *Dynamic Fetch from Data Source* loopt in een timeout | Timeout korter dan de ophaling, of de link call wijst niet meer naar de sectie (bijvoorbeeld na een herimport) | Zet de timeout op minstens 30 s; open de link call en kies opnieuw *Dynamic Fetch from Data Source* |
| Tariefkaart: *Prijzen verlopen* | Node-RED draait niet of heeft geen verbinding met Home Assistant, dus er komen geen nieuwe prijzen | Herstart Node-RED en wacht een paar minuten; de prijzen en de leverancierslijst komen vanzelf terug. Zo niet, kijk in het Node-RED-log |
| Dashboard: *No energy prices*, of `binary_sensor.hbc_price_data_missing` aan | De tariefbron levert geen prijzen (integratie offline, sensor hernoemd, verkeerde sensor geraden) | Controleer de prijsintegratie; zet `input_text.house_battery_strategy_dynamic_price_sensor` op de juiste sensor; de status van *Data source settings* in het Price-tabblad toont welke sensor gebruikt wordt |
| Price-status geel: *(last prices)* | De laatste ophaling mislukte; de vorige prijzen van dezelfde bron zijn nog in gebruik | Niets doen als het bij de volgende run verdwijnt; anders als hierboven |
| Melding *HBC+ logged a problem* met *HBC+ Node-RED flow version mismatch*, *HBC+ Package file version mismatch* of *HBC+ version mismatch* (meer dan één soort) | Tabbladen van verschillende HBC+-versies draaien samen, een tabblad ontbreekt, of een packagebestand is van een andere release of ontbreekt (`version_issues` op `sensor.hbc_health` noemt elk tabblad en bestand; het statusvak *Softwareversies* op de subweergave Installatie (*Toon details softwareversies*) toont elk onderdeel) | Een packagebestand: kopieer dat bestand uit de release waarop je flows draaien (of alle packages van die release) en herstart HA. Een tabblad: verwijder elk tabblad waarvan de naam met *HBC+* begint, importeer `node-red/hbc-plus-all-flows.json` van dezelfde release en deploy |
| Batterijen draaien ineens op hun eigen firmware; melding *HBC stopped - batteries on firmware* | Er was 5 minuten geen goede regelcyclus (Node-RED offline, deployfout, HA-verbinding kwijt, P1-meter offline, een strategie die elke tick faalt, of elke batterij-write die mislukt), dus zette de heartbeat-fallback de batterijen stil en gaf ze terug | Zoek de oorzaak in het Node-RED-log en `sensor.hbc_health` en herstel die; zodra de heartbeat weer vers is, neemt de Master Switch-flow het in *Full control* weer over |
| Melding *HBC stopped - not every battery confirmed* | De heartbeat-fallback liep, maar een batterij bevestigde dat niet, ook niet na een tweede poging: ze voert misschien nog haar laatste opdracht uit | Controleer de batterij die achter *NOT CONFIRMED* staat (voeding, Modbus of netwerk, app), en de waarschijnlijke oorzaak in dezelfde melding |
| Melding *HBC+ keeps logging errors* met *Entity could not be found in cache for entityId: …* | Home Assistant kent die entiteit niet (een package ontbreekt of is niet geladen), of Node-RED heeft een nieuwe entiteit nog niet opgepikt | Kopieer alle packages van de release, controleer de configuratie en herstart HA; bestaat de entiteit wel, herstart dan Node-RED. De melding wordt blauw als er geen nieuwe fouten volgen en verdwijnt 10 minuten later |
| Melding *HBC+: errors in the control loop*, of `sensor.hbc_health` op `error` | HBC+ logde 5 minuten lang 3 of meer fouten in 10 minuten | Het attribuut `last_error` en het Node-RED-log noemen flow en node; een herhaalde *Modbus write failed* wijst op de verbinding met de batterij |
| *Batteries (totals)* rood: `not driven: M2` | SoC of een vermogenslimiet van die batterij is langer dan 5 minuten onbeschikbaar | Herstel de Modbus-verbinding van de batterij; HBC+ stuurt hem weer aan zodra de waarden terug zijn. Sinds v1.3.2 toont *Health* zolang *Battery not driven: M2* als waarschuwing |
| De checklist *Setup* toont *Setup Node-RED* | De Start-flow heeft nog niet gedraaid | Importeer en deploy de flows (stap 3); controleer de servernode *HA System* |
| De gekozen strategie blijft niet staan, of verandert vanzelf | Een hold in de Strategy arbiter (Oscillation Guard of een eigen flow) | Bekijk `input_text.hbc_strategy_arbiter` en het HA-logboek; een handmatige keuze wordt de nieuwe basis, de hold eindigt als de aanvrager hem loslaat |
| Strategie ineens *Full stop*; melding *HBC+: phase overload - Full stop* | Een fase bleef 10 s overbelast met de batterijen als meeveroorzaker (R10) | Controleer de subweergave Phase guard en de limieten; kies daarna je strategie opnieuw |
| Melding *HBC+: phase overload (Monitor)* | Een fase bleef 10 s overbelast met de batterijen als meeveroorzaker terwijl de fasebewaking op *Monitor* staat; er is niets veranderd | Controleer de hoofdzekering en de batterijgroep onder *Phase guard settings*: een te lage limiet geeft dit, bijvoorbeeld als de auto en de batterijen tegelijk laden. Op *Enforce* zou dit naar *Full stop* schakelen |
| Waarschuwing *… keeps ignoring commands* | De batterij volgt HBC+ niet (RS485 uitgezet in de Marstek-app, firmwaremodus, Modbus-probleem) | Controleer RS485-besturing en de werkmodus van die batterij |
| *Grid Clock feed* toont `error`, reden `HTTP 404` | Geen feedbestand voor deze zone of leverancier (nog niet), of de leverancier is verwijderd | Kies een andere leverancier; de lijst ververst bij de start en dagelijks om 00:10 |
| Waarschuwing *Grid Clock feed …: impossible price* | Een prijs in de feed ligt onder -200 of boven 500 ct/kWh, dus het is een fout en geen echte prijs (v1.3.2) | Niets doen: HBC+ gebruikt de prijzen tot dat moment, of houdt de vorige, en probeert het opnieuw. Blijft het, kies dan een andere leverancier of tariefbron |
| De leverancierslijst toont alleen *Market price (no supplier)* | De leveranciersindex kon niet geladen worden (geen internet, of het Price-tabblad is niet gedeployd), of Home Assistant heeft zijn YAML herladen | Wacht een paar minuten: *Supplier list empty?* in de groep *Grid Clock suppliers* van het Price-tabblad haalt de index elke 2 minuten opnieuw op zolang de lijst leeg is (na mislukte pogingen minder vaak, hooguit elke 30 minuten). Zijn status laat zien wat er gebeurde |
| Prijsbewaking op *On*, maar hij toont alleen *would* | De tariefbron is niet *Grid Clock*, of import bij een gedeelde fase terwijl de fasebewaking niet op *Enforce* staat | Zie de waarschuwingen in de sectie *Price guard* |
| Batterijkalibratie wordt nooit gepland | Modus *Off*/*Notify*, nog geen batterij aan de beurt, of het voorspelde PV-overschot van morgen is genoeg | Kijk naar `sensor.hbc_calibration_due` en de melding van 15:05 |
| Batterijkalibratie niet gestart: *HBC+ not running* | Heartbeat verouderd, of het tabblad Strategy arbiter niet gedeployd | Kijk naar `binary_sensor.hbc_heartbeat_stale` en de groep *Requests from Home Assistant* |
| Laadgrens blijft op 100 % | HA stopte tijdens een kalibratie en `input_text.hbc_calibration_saved` is leeg | Zet de laadgrens met de hand terug; een volgende afronding herstelt uit de bewaarde kopie |
| Geen regel *In de batterijen* op de subweergave *Besparing* | *Tariefbron* staat niet op *Grid Clock*, er zijn nog geen prijzen, een batterij gaf bij de start geen gegevens, of `hbc_savings.yaml` of het dashboard is ouder dan v1.4 | Kies *Grid Clock* en kijk of `sensor.hbc_energy_price_now` een waarde heeft; kopieer `hbc_savings.yaml` en herstart HA, plak het dashboard opnieuw en wacht op het volgende hele kwartier |
| Besparing blijft 0 | Geen prijzen (`marks` leeg) of een energieteller onbeschikbaar | Kijk naar de tariefbron en `sensor.hbc_grid_import_energy` / `sensor.hbc_battery_charge_energy`; `last_quarter` op `sensor.hbc_savings_total` toont waarom een kwartier werd overgeslagen |
| Rendement boven 100 % of onder 50 % | Verkeerd teken op `sensor.p1_meter_power` of de batterijvermogens | Maak afname en laden positief (Vereisten) |
| Zelftest: fasedetectie *skipped* | Een controle die ze nodig heeft is niet OK (zie de reden) | Los die controle op. Bij een eenfasige aansluiting zegt de ⚠️ bij *P1 power per phase* wat er nog nodig is |
| Zelftest: *not_started* | De Oscillation Guard houdt de strategie vast, of de optie *Self-test* ontbreekt | Wacht op de guard; voor de ontbrekende optie zie de volgende regel |
| Zelftest: *Strategy options* ❌ terwijl de versiecheck `hbc_control.yaml` 1.3.0 toont | Er staat nog een tweede definitie van `input_select.house_battery_strategy` in `/config`, meestal het oude HBC-package `house_battery_control.yaml` (opties *Timed*, *Dynamic*, *Charge Dynamic*, …). Home Assistant weigert de dubbele sleutel en houdt de oude; de versiesensor uit `hbc_control.yaml` laadt wel | Zoek in `/config` naar `house_battery_strategy` (ook in `configuration.yaml`), verwijder elke definitie buiten `packages/hbc_plus/hbc_control.yaml`, *Configuratie controleren* en herstart HA. Tot dan toont *Instellingen* → *Systeem* → *Reparaties* / *Logboeken* de fout *duplicate key*. Ook andere HBC-entiteiten kunnen dubbel staan, dus ook de strategieknoppen kunnen falen |
| Zelftest: een batterij *uncertain* | Het huisverbruik veranderde bij elke poging, de batterij laadde niet, of ze was vol | Draai de test opnieuw als het rustig is in huis; zie de opmerking in de tabel: bij *did not charge* staat de oorzaak erbij (RS485-besturing uit, max. laadvermogen onder 400 W, laadgrens) |
| Voorspelling: *Not used now: load profile still learning* | Minder dan 7 werkdagen of 4 weekenddagen geleerd | Wachten; `days_wd` / `days_we` op `sensor.hbc_load_profile` tonen de voortgang |
| Voorspelling blijft 0 / het profiel groeit niet | Een energieteller van `hbc_savings.yaml` is niet beschikbaar, of HA lag eruit tijdens het kwartier | Controleer `sensor.hbc_grid_import_energy` en `sensor.hbc_battery_charge_energy`; attribuut `last` op `sensor.hbc_load_profile` toont het laatste kwartier (`w` = −1: overgeslagen) |
| De batterijen zijn leeg voor het einde van de dure uren | Voorspelling te laag (nieuw apparaat, koudegolf) of normale strategie Self-consumption | Verhoog *Margin*, of *Forget the learned profile* na een grote verandering |
| Geen melding *HBC+ vX.Y.Z is available*, terwijl er een nieuwere release is | Home Assistant vraagt GitHub alleen bij het opstarten en elke 6 uur, en heeft daarvoor internet nodig | Wacht op de volgende check of herstart HA; `sensor.hbc_latest_version` toont wat GitHub antwoordde (`unknown`: geen antwoord) |
| Rode kaarten *Configuratiefout* op de plek van *Instellingen* of *Details* (bijvoorbeeld onder *Marstek M1* op de subweergave Batterijen) | **fold-entity-row** is niet geïnstalleerd, of wel gedownload maar niet door de browser geladen; in dat laatste geval toont het Overzicht geen melding | Installeer **fold-entity-row** via de Marketplace. Is het er al, controleer dan of `fold-entity-row.js` onder *Instellingen* → *Dashboards* → ⋮ → *Bronnen* staat, en herlaad de browser zonder cache (Ctrl+F5, op een Mac Cmd+Shift+R) |
| *N Marketplace-onderdelen niet gevonden* op het Overzicht of onder *Softwareversies* op de subweergave Installatie, terwijl het onderdeel geïnstalleerd is | HBC+ vindt elk onderdeel via de update-entiteit die de Marketplace ervoor maakt. Een onderdeel dat je met de hand installeerde heeft die niet, en een uitgeschakelde update-entiteit wordt niet gezien | Download het onderdeel via de Marketplace, of schakel zijn update-entiteit in (*Instellingen* → *Apparaten & diensten* → *Entiteiten*, zoek op de naam van het onderdeel); de check volgt binnen enkele seconden |
| *MQTT of Node-RED werkt niet* onder *Softwareversies* op de subweergave Installatie | *Apps* zegt wat: MQTT *not set up* (geen MQTT-integratie), MQTT *not connected* (broker gestopt of onbereikbaar), of Node-RED *not running* (11 minuten geen HBC+-heartbeat en ook geen bericht van *HBC+ health*) | Stel de MQTT-integratie in, of start de broker; start Node-RED en controleer dat de HBC+-tabbladen gedeployed zijn. *Not an app here* of *standalone* is geen probleem: je broker of Node-RED draait buiten Home Assistant |
| Configuratiewaarschuwing *Setup of package 'hbc_…' failed: integration 'recorder' has duplicate key 'exclude'*; dat package laadt niet | Home Assistant staat `recorder: exclude:` maar op één plek toe. HBC+ houdt al zijn uitsluitingen in `hbc_control.yaml`, dus een tweede komt van een ouder HBC+-packagebestand of van je eigen `configuration.yaml` | Kopieer alle HBC+-packages van dezelfde release opnieuw. Heb je een eigen `recorder: exclude:` in `configuration.yaml`? Zet de HBC+-lijst uit `hbc_control.yaml` daarin en verwijder de sectie `recorder:` uit `hbc_control.yaml`; doe dat na elke update opnieuw |
| Configuratiewaarschuwing *Setup of package 'hbc_…' failed: integration '…' has duplicate key '…'* na het bijwerken naar v1.3, of *HBC+ health*: *hbc_….yaml is an old package file: delete it* | Er staat nog een packagebestand van v1.2 of ouder in de map `packages/` van HA. Sinds v1.3 staat de inhoud daarvan in een van de zes bestanden in `packages/hbc_plus/`, dus beide definiëren dezelfde helpers | Verwijder de oude HBC+-bestanden uit `packages/` (elke `hbc_*.yaml` daar behalve `hbc_config.yaml`), controleer de configuratie en herstart HA. Je instellingen blijven: de entiteit-id's zijn dezelfde |
| *Not every part of HBC+ vX.Y.Z is installed* | Niet elk bestand van een (patch)release is gekopieerd, of het dashboard is niet opnieuw geplakt | Kopieer de onderdelen die de melding noemt (het statusvak *Softwareversies* op de subweergave Installatie (*Toon details softwareversies*) toont ze allemaal) en herstart HA; plak voor het dashboard `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml`) opnieuw |
| Tikken op een grijze kop opent geen pop-up | browser_mod is niet geïnstalleerd, niet als integratie toegevoegd, of de browser heeft hem nog niet geladen | Installeer **browser_mod** via Marketplace, herstart Home Assistant, voeg hem toe via *Instellingen* → *Apparaten & diensten* → *Integratie toevoegen* → *Browser Mod*, en herlaad de browser (in de app: sluit en open hem opnieuw) |
| *Maandpiek volgen* staat aan, maar de afnamegrens wordt nooit verhoogd | `sensor.p1_meter_peak_demand_current_month` bestaat niet of is niet beschikbaar, de piek ligt niet meer dan de bandbreedte boven de grens, of het is het eerste kwartier van de maand (de meter zet zijn piek dan terug) | Controleer de maandpiek op de subweergave Peak shaving; stel bij een andere meter dan een HomeWizard *P1 meter* optie C in `hbc_config.yaml` in. De verhoging staat in het logboek (*HBC import limit*) |
| *Stuur een testmelding* verstuurt niets | Een verkeerde naam in *Meldingsdoelen*, of `hbc_control.yaml` ontbreekt | Gebruik de naam van een notify-actie zoals in *Ontwikkelhulpmiddelen* → *Acties* (bijvoorbeeld `notify.mobile_app_<telefoon>`) of de notify-entiteit van je telefoon, met komma's gescheiden; kopieer `hbc_control.yaml` en herstart HA. De zelftest controleert de doelen ook |

Wil je zien wat HBC+ besliste en waarom, open dan **Node-RED log** (de tegel onder *Instellingen & details* op het Overzicht) en druk op *Live* (*Insights mode*). Voor waarschuwingen en fouten is *Insights mode* niet nodig: die staan altijd in het eigen log van Node-RED, buiten deze weergave (hetzelfde bericht hooguit eens per minuut) en in `sensor.hbc_health`.

Elk tabblad heeft een commentaar **📖 How this flow works - HBC+ v1.4.1**: open het en lees de Info-zijbalk. Het laatste guard-resultaat staat in de Node-RED global context als `hbcplus_guard_last`; correcties gaan ook naar het HBC+-debugboard.

## Hulp en feedback

Bugs: [meld een probleem](https://github.com/CodeRubbere/HASS-HBC-Plus/issues/new?template=bug_report.yml) met het formulier. Ideeën: [stel een nieuwe functie voor](https://github.com/CodeRubbere/HASS-HBC-Plus/issues/new?template=feature_request.yml). Vragen: stel ze op [Discord](https://discord.com/channels/1422227123925680228/1422227124391252080). Noem bij een bug de HBC+-versie, wat je verwachtte en wat er in plaats daarvan gebeurde. Voeg als het kan de status van de betrokken Node-RED-nodes toe en het HA-logboek rond dat moment.

## Gerelateerd

- [HASS-HBC-Plus op GitHub](https://github.com/CodeRubbere/HASS-HBC-Plus) — de repository.
- [Releases](https://github.com/CodeRubbere/HASS-HBC-Plus/releases) — elke versie met de release notes.
- [English user guide](user-guide.en.md) — de Engelse versie van deze handleiding.
- [node-red/README.md](../node-red/README.md) — overzicht per tabblad van de HBC+-wijzigingen.

