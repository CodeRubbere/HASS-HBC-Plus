# HBC+ v1.5 — Installatiehandleiding

*30 december 2026* · 🇬🇧 [English version](installation.en.md) · [Gebruikershandleiding](gebruikershandleiding.nl.md)

Deze handleiding zet HBC+ op je Home Assistant en Node-RED. Regel eerst alles uit [Vereisten](#vereisten); daarna duurt de installatie ongeveer 30 minuten. HBC+ stuurt je batterijen pas als je in [Stap 6](#stap-6--eerste-start) op **HBC+** drukt (*Full control*); tot dan blijven ze op hun eigen firmware.

Nieuw met Home Assistant of Node-RED? [HBC+ voor beginners](hbc-plus-voor-beginners.nl.md) loopt dezelfde stappen door in gewone taal. Wat HBC+ doet en hoe je het instelt, staat in de [gebruikershandleiding](gebruikershandleiding.nl.md).

**Kies je route**

- **Nieuwe installatie** (nog geen HBC of HBC+): [Vereisten](#vereisten), [De release downloaden](#de-release-downloaden), dan [Nieuwe installatie](#nieuwe-installatie) en [Na de installatie](#na-de-installatie).
- **Overstappen van HBC** (House Battery Control van CodeBob): [Overstappen van HBC](#overstappen-van-hbc); je instellingen gaan mee.
- **HBC+ bijwerken** (bijvoorbeeld v1.3 → v1.4): [HBC+ bijwerken](#hbc-bijwerken) en de release notes van de nieuwe versie. Met de Node-RED-app installeert een knop nu de flows: [De flows installeren met de knop](#de-flows-installeren-met-de-knop).

Loop je vast? Zie [Problemen bij de installatie](#problemen-bij-de-installatie). Wil je HBC+ weer weghalen? Zie [HBC+ verwijderen](#hbc-verwijderen).

## Vereisten

Regel alles hieronder vóór [Stap 1](#stap-1--back-up-maken). Bij elk onderdeel staat hoe je het installeert; heb je het al, controleer dan alleen de versie.

### Batterijen en netmeter

- **Batterijen**: Marstek Venus E, maximaal 6, met entiteiten `marstek_mN_*` (RS485 of Modbus TCP). HBC+ leest per batterij SoC (laadtoestand), vermogen, limieten en RS485-modus. Die entiteiten komen van een batterijpackage, bijvoorbeeld die van Fonske: [Modbus TCP-IP](https://github.com/fonske/MarstekVenusV3-modbus-TCP-IP), RS485 via [Lilygo](https://github.com/fonske/MarstekVenus-LilygoRS485) of [M5Stack](https://github.com/fonske/MarstekVenus-M5stackRS485). Nummer je batterijen M1, M2, … zodat de entiteiten precies `marstek_m1_*`, `marstek_m2_*` heten; HBC+ zoekt op die namen. Heeft je package `sensor.marstek_mN_ac_power` (vermogen aan de netkant), dan gebruikt HBC+ die voor de grootte van het vermogen; zonder valt hij terug op `battery_power`.
- **Netmeter**: totaalvermogen `sensor.p1_meter_power` **en** vermogen per fase `sensor.p1_meter_power_phase_1` … `_3`, in W, positief bij afname. Een HomeWizard P1 levert die namen al; andere namen stel je in [Stap 2](#stap-2--home-assistant-packages) in. **Eenfasige aansluiting:** je hebt alleen het totaal en fase 1 nodig; laat de sensoren van fase 2 en 3 weg.
- **Tekens**: `sensor.marstek_mN_battery_power` is positief tijdens **laden**, `sensor.p1_meter_power_phase_N` positief bij **import**. Gebruikt je meter het omgekeerde teken, maak dan eerst een template-sensor die het omdraait; anders rekent HBC+ de zekeringruimte verkeerd uit. Let op: op het dashboard is batterijvermogen juist **positief bij ontladen** (+ = ontladen, − = laden); HBC+ draait het teken zelf om.
- **Zekeringen**: zoek de waarde op van je hoofdzekering per fase en van de groep die de batterijen van één fase delen. Je stelt ze in [Stap 5](#stap-5--fasekaart-en-zekering-instellen) in (standaard 16 A per fase = 3680 W; bijvoorbeeld een aansluiting van 3 × 32 A ≈ 7360 W met de batterijen op een groep van 16 A per fase ≈ 3680 W).

### Home Assistant en MQTT

- **Home Assistant** met packages aan; dat regel je in [Stap 2](#stap-2--home-assistant-packages). Je hebt een editor voor de configuratiemap nodig, bijvoorbeeld de app *File editor* of *Studio Code Server*. (Apps heetten in oudere versies van Home Assistant *add-ons*.)
- **MQTT**: een MQTT-broker en de MQTT-integratie. De HBC+-packages bevatten MQTT-sensoren, en HBC+ publiceert er de status van de fasebewaking (`hbc/phase/*`), de heartbeat (`hbc/heartbeat`) en HBC+ health (`hbc/health`). Zonder MQTT meldt Home Assistant na Stap 2 onder *Instellingen* → *Reparaties*: *MQTT is not set up correctly*.

Nog geen MQTT? Installeer de app **Mosquitto broker** (*Instellingen* → *Apps*, zoek *Mosquitto broker*) en start hem. Voeg daarna de integratie **MQTT** toe onder *Instellingen* → *Apparaten & diensten*; meestal stelt Home Assistant hem zelf voor.

### Node-RED

- **Node-RED**: de app **Node-RED** (*Instellingen* → *Apps*; zet *Toon in zijbalk* aan) of een eigen Node-RED-installatie. Alleen met de app kan HBC+ [zijn flows met een knop bijwerken](#de-flows-installeren-met-de-knop).
- **Home Assistant-nodes**: het palet `node-red-contrib-home-assistant-websocket`, versie 0.80 of nieuwer. In de app zit het al; werk het bij als het ouder is.
- **Palet `node-red-contrib-time-range-switch`**: gebruikt door het tabblad Schedule. Ontbreekt het, dan meldt Node-RED bij de import een onbekend nodetype.

Een palet installeren of bijwerken: Node-RED-menu ☰ → *Manage palette* → tab *Install* → zoek de naam → *Install*. Bijwerken doe je in de tab *Nodes* met *update*.

### Marketplace (dashboard en prijzen)

Installeer deze vijf via Marketplace (*Instellingen* → *Marketplace* → zoeken → *Download*). Marketplace zit standaard in Home Assistant; je hoeft het niet apart te installeren (vroeger was dit HACS). Zonder deze krijgen Price en Charge Deadline geen prijsperiodes, blijven de grafieken leeg en openen de infopopups niet.

1. **Cheapest Energy Hours** ([TheFes/cheapest-energy-hours](https://github.com/TheFes/cheapest-energy-hours)), type *Template*: de macro waarmee Price en Charge Deadline de goedkope en dure periodes bepalen. Herstart daarna Home Assistant, zodat de macro geladen wordt.
2. **UI eXtension** (UIX, [Lint-Free-Technology/uix](https://github.com/Lint-Free-Technology/uix)), type *Integration*: geeft het dashboard zijn opmaak, zoals de kaders rond de grafieken en de groene of rode rand van de badge *Health*. Controleer daarna of *UI eXtension* bij *Instellingen* → *Apparaten & diensten* staat; zo niet, herstart Home Assistant en voeg het daar toe met *Integratie toevoegen*. Het vervangt **card-mod** sinds v1.4 en werkt er niet naast: heb je card-mod, zie [Van card-mod naar UI eXtension](#van-card-mod-naar-ui-extension). UI eXtension 9.2 en nieuwer heeft Home Assistant 2026.12 nodig.
3. **apexcharts-card** ([RomRider/apexcharts-card](https://github.com/RomRider/apexcharts-card)), type *Dashboard*: tekent de prijs- en historiegrafieken. Versie 2.3 of nieuwer is nodig: met 2.2.x blijven de prijsgrafieken leeg.
4. **fold-entity-row** ([thomasloven/lovelace-fold-entity-row](https://github.com/thomasloven/lovelace-fold-entity-row)), type *Dashboard*: klapt de *Details* onder *Tariff data source* op de subweergave Tariff & price guard (de tegel *Tariefbron* op het Overzicht) in en uit; daar kies je de zone, leverancier en netbeheerder van Grid Clock.
5. **browser_mod** ([thomasloven/hass-browser_mod](https://github.com/thomasloven/hass-browser_mod)), type *Integration*: opent de upgrade-popup (v1.5) en de infopopup als je op een grijs kopje in het dashboard tikt (kopjes die een andere weergave of een link openen, blijven dat doen). Versie 2.7 of nieuwer is nodig. Herstart na het downloaden Home Assistant en voeg hem toe via *Instellingen* → *Apparaten & diensten* → *Integratie toevoegen* → *Browser Mod*.

Herlaad na het installeren de browser (in de Home Assistant-app: sluit en open hem opnieuw), zodat het dashboard de kaarten vindt.

Prijzen haalt HBC+ standaard uit [Grid Clock](https://gridclock.eu), zonder extra integratie (zie [Grid Clock-feed](gebruikershandleiding.nl.md#grid-clock-feed)).

### Optioneel

- Een zonneverwachting (bijvoorbeeld Forecast.Solar of Solcast) voor het Charge-doel *solar forecast* en de zoncontrole van de [batterijkalibratie](gebruikershandleiding.nl.md#batterijkalibratie)
- De integratie Workday (`binary_sensor.workday_sensor`), zodat de [voorspelling van het huisverbruik](gebruikershandleiding.nl.md#voorspelling-huisverbruik) een feestdag als weekenddag telt
- Een maandpieksensor `sensor.p1_meter_peak_demand_current_month` voor *Maandpiek volgen* (zie [Geavanceerde instellingen](gebruikershandleiding.nl.md#geavanceerde-instellingen)).

### Controle vooraf

Twee minuten die een halve installatie voorkomen. Open in Home Assistant *Ontwikkelhulpmiddelen* → *Toestanden*:

1. Zoek `p1_meter_power`: je ziet het totaal en per fase een waarde in W (andere namen mogen; die stel je in Stap 2 in). Eenfasig: alleen het totaal en je ene fase.
2. Zoek `marstek_m1_` (en `m2`, … voor elke batterij): SoC en `battery_power` hebben een waarde.
3. Controleer de tekens: laat een batterij laden (bijvoorbeeld met de app van de batterij); `sensor.marstek_m1_battery_power` hoort dan positief te zijn. Zet een waterkoker aan; het vermogen van zijn fase hoort te stijgen.
4. Kijk onder *Instellingen* → *Apparaten & diensten* of de integratie **MQTT** er staat.

## De release downloaden

Download de nieuwste release van de [Releases-pagina](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest): kies onder *Assets* voor **hbc-plus-vX.Y.Z.zip** en pak het uit. Daarin staat alleen wat je installeert; *Source code (zip)* bevat de hele repository, met de onderhoudstools (releases vóór v1.3 hebben alleen *Source code*). Elke release is een geteste versie; de bestanden op de hoofdpagina van de repository (*Code* → *Download ZIP*) kunnen werk bevatten dat nog niet is uitgebracht.

## Waar de bestanden komen

Elke route eindigt met dezelfde indeling in Home Assistant. Alleen `hbc_config.yaml` is van jou; alles in `hbc_plus/` hoort bij HBC+ en wordt bij een update in zijn geheel vervangen, zodat er geen bestand van een oudere release kan achterblijven.

```text
<HA-config>/                          de map met configuration.yaml
├── configuration.yaml                homeassistant: packages: !include_dir_named packages
├── packages/
│   ├── hbc_config.yaml               VAN JOU: P1-aliassen (opties A, B, C). Eén keer gekopieerd, nooit vervangen
│   └── hbc_plus/                     HBC+: bij elke update in zijn geheel vervangen
│       ├── hbc_battery.yaml          fasebewaking, zelftest, kalibratie
│       ├── hbc_control.yaml          kernhelpers, arbiter, heartbeat, meldingen, versiecheck
│       ├── hbc_dashboard.yaml        control mode, badges, dashboardhelpers
│       ├── hbc_deadline_charge.yaml  Charge Deadline
│       ├── hbc_prices.yaml           Grid Clock-feed, prijsbewaking, Batterijplan
│       ├── hbc_savings.yaml          besparing, rendement, verbruiksvoorspelling
│       ├── hbc_update_flows.py       vervangt de HBC+-tabbladen in Node-RED (v1.4)
│       └── hbc-plus-all-flows.json   de tabbladen die het plaatst
└── www/
    └── hbc-plus/
        └── hbc-plus-dashboard.svg    dashboardlogo, aangeboden als /local/hbc-plus/…

Node-RED    importeer node-red/hbc-plus-all-flows.json (16 tabbladen, allemaal "HBC+ … v1.5.0")
Dashboard   plak dashboards/hbc_plus.nl.yaml (Engels: hbc_plus.yaml), URL home-battery-control-plus
```

Home Assistant leest ook packages in submappen (`!include_dir_named` kijkt in elke map onder `packages/`), dus de zes bestanden werken vanuit `packages/hbc_plus/`. Zet nergens anders onder `packages/` een tweede kopie van een HBC+-bestand: twee bestanden met dezelfde naam of dezelfde id's worden geweigerd.

## Nieuwe installatie

Heb je alles uit [Vereisten](#vereisten)? De stappen in het kort; elke stap linkt naar de details hieronder.

1. **Back-up** van Home Assistant en Node-RED ([Stap 1](#stap-1--back-up-maken)).
2. **Packages:** packages aanzetten, de bestanden kopiëren, je P1-sensornamen controleren, herstarten en *HBC+ phase guard: apply defaults* uitvoeren ([Stap 2](#stap-2--home-assistant-packages)).
3. **Node-RED:** flows importeren, de servernode controleren (*Expose to global context*), deployen ([Stap 3](#stap-3--node-red-flows)).
4. **Dashboard:** nieuw dashboard met URL `home-battery-control-plus`, `dashboards/hbc_plus.nl.yaml` plakken, *Alleen beheerder* ([Stap 4](#stap-4--dashboard)).
5. **Fasekaart en zekeringen** ([Stap 5](#stap-5--fasekaart-en-zekering-instellen)).
6. **Eerste start:** de checklist *Installatie*, *Full control*, meldingen en de zelftest ([Stap 6](#stap-6--eerste-start)).

### Stap 1 — Back-up maken

1. Node-RED: menu ☰ → *Export* → *All flows* → *Download*.
2. Home Assistant: maak een volledige back-up (*Instellingen* → *Systeem* → *Back-ups*), of kopieer minstens je map `packages/` en de YAML van je dashboards.

**Klaar als** je de geëxporteerde flows hebt gedownload en de back-up in Home Assistant onder *Back-ups* staat.

### Stap 2 — Home Assistant-packages

1. **Packages aan?** Open `configuration.yaml` (in de map die *File editor* of *Studio Code Server* opent) en controleer of daarin staat:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

   Staat `homeassistant:` er al, voeg dan alleen de regel `packages:` eronder toe. Maak de map `packages/` naast `configuration.yaml` aan als die er nog niet is.
2. **Kopieer de bestanden** zoals in [Waar de bestanden komen](#waar-de-bestanden-komen):
   - de map `packages/hbc_plus/` (zes bestanden) naar de map `packages/` van HA;
   - `packages/hbc_config.yaml` naar de map `packages/` van HA, naast `hbc_plus/`;
   - de map `www/hbc-plus/` naar de map `www/` van HA (maak `www/` naast `packages/` aan als die er nog niet is). Daarin staat het logo voor de dashboardkop.

   Hoe kopieer je? Met de app *Studio Code Server* sleep je de mappen uit de uitgepakte zip naar de verkenner links. Met de app *Samba share* open je de configuratiemap als netwerkmap (Windows: `\\homeassistant.local\config`, Mac: *Ga* → *Verbind met server* → `smb://homeassistant.local/config`) en kopieer je zoals gewoonlijk.

   Kom je van HBC van CodeBob? Volg dan [Overstappen van HBC](#overstappen-van-hbc): je houdt je eigen configbestand. HBC+ bijwerken? Zie [HBC+ bijwerken](#hbc-bijwerken).
3. Controleer of de namen van je P1-sensoren kloppen (`sensor.p1_meter_power`, `sensor.p1_meter_power_phase_1` … `_3`). Zo niet, haal dan het commentaar weg bij optie A of B in `hbc_config.yaml` en vervang de sensoren met `<< YOUR` (de uitleg staat in het bestand). Eenfasige aansluiting: haal bij optie A alleen het commentaar weg bij het totaal en fase 1, laat fase 2 en 3 weg, en zet in Stap 5 elke batterij op fase L1. Wil je *Maandpiek volgen* en heeft je meter geen `sensor.p1_meter_peak_demand_current_month`? Haal dan het commentaar weg bij optie C en laat die naar je maandpieksensor wijzen.
4. *Ontwikkelhulpmiddelen* → *Configuratie controleren*, en herstart Home Assistant. Een melding *Setup of package … failed* noemt het bestand; zie [Problemen oplossen](gebruikershandleiding.nl.md#problemen-oplossen). Een melding onder *Reparaties* dat MQTT niet goed is ingesteld betekent dat de MQTT-integratie ontbreekt; zie [Home Assistant en MQTT](#home-assistant-en-mqtt).
5. Voer het script **HBC+ phase guard: apply defaults** één keer uit (*Instellingen* → *Automatiseringen & scènes* → *Scripts* → het script → *Uitvoeren*). Het zet veilige startwaarden; zonder dit script doet onder meer Self-consumption niets.

<details><summary>Wat het script instelt</summary>

Nieuwe helpers zonder `initial:` starten op hun minimum of eerste optie. Het script zet:

- guard-modus *Monitor*, *One battery per phase* en *SoC balance*;
- hoofdzekering en batterijgroep 3680 W (16 A), marge 200 W;
- wisseldelta 5 %, verblijftijd 15 min;
- de fasekaart M1/M4 = L1, M2/M5 = L2, M3/M6 = L3;
- de PID-preset *Safe* (Kp 0.3, Ki 0.3, Kd 0.1).

Home Assistant zet deze waarden na elke volgende herstart terug; je eigen wijzigingen blijven dus staan. Het script later nog eens uitvoeren zet de fasekaart en de zekeringen weer op deze standaard.

</details>

**Klaar als** *Configuratie controleren* geen fouten geeft, *Reparaties* geen melding over HBC+ of MQTT toont, en `input_select.house_battery_phase_guard_mode` in *Ontwikkelhulpmiddelen* → *Toestanden* op *Monitor* staat.

### Stap 3 — Node-RED-flows

1. **Oude tabbladen eerst weg.** Nieuwe installatie zonder HBC of HBC+? Sla deze stap over. Heb je al tabbladen van HBC+ of HBC, volg dan niet deze stap, maar [HBC+ bijwerken](#hbc-bijwerken) of [Overstappen van HBC](#overstappen-van-hbc). Met de hand moeten de oude tabbladen eerst weg: Node-RED kan bij een import geen tabblad vervangen, het slaat het over of importeert een kopie, en dan schrijven twee regellussen naar dezelfde batterijen.
2. **Importeren.** Menu ☰ → *Import* → *select a file to import* → kies `node-red/hbc-plus-all-flows.json` → *Import*. Meldt Node-RED dat de servernode *HA System* al bestaat, laat die dan uitgevinkt, zodat je eigen servernode met zijn toegangstoken blijft.
3. **Servernode controleren.** Menu ☰ → *Configuration nodes* → dubbelklik onder *server* op *HA System* (of op je eigen servernode als je die hield):
   - Node-RED-app: *Using the Home Assistant Add-on* staat aan; adres en token hoef je niet in te vullen.
   - Eigen Node-RED-installatie: vul het adres van Home Assistant (*Base URL*) en een *long-lived access token* in (aan te maken in Home Assistant via je profiel → *Beveiliging*).
   - Eigen Node-RED-installatie (bijvoorbeeld Docker): geef Node-RED de tijdzone van Home Assistant, in Docker met de omgevingsvariabele `TZ` (`TZ=Europe/Amsterdam`), en herstart Node-RED. Price gebruikt voor dagen en uren de klok van Node-RED. De Node-RED-app volgt Home Assistant vanzelf; *Installatie controleren* kijkt het na (*Time zone*).
   - Zet **Expose to global context** aan. *Read HA states (fast)*, de planner en guard van HBC+ en *Prepare request* in Price lezen daaruit de toestanden van Home Assistant. Na een verse import staat het al aan; bij een servernode die je hield vaak niet.

   <!-- screenshot: servernode HA System met het vinkje Expose to global context -->
   Klik op *Update*.
4. **Deployen.** Klik rechtsboven op *Deploy*. De flows draaien nu, maar HBC+ stuurt de batterijen nog niet: dat begint pas in [Stap 6](#stap-6--eerste-start).

**Klaar als** de 16 tabbladen *HBC+ … v1.5.0* er staan, geen node een rood driehoekje heeft (ontbrekende instelling) en de deploy zonder foutmelding lukte.

### Stap 4 — Dashboard

1. *Instellingen* → *Dashboards* → *Dashboard toevoegen* → *Nieuw dashboard vanaf nul*, noem het *Home Battery Control Plus*. **Gebruik de URL `home-battery-control-plus`**, net als deze handleidingen. Home Assistant vult hem in op basis van de naam; kies je een andere naam, verander het URL-veld dan in `home-battery-control-plus` voordat je opslaat. <!-- screenshot: dialoog Nieuw dashboard met het URL-veld --> Sinds v1.4 werken de knoppen die een andere weergave openen ook met een andere URL. De naam kun je later wijzigen, de URL niet.
2. Open het → ⋮ → *Dashboard bewerken* → ⋮ → *Ruwe configuratie-editor*, plak de inhoud van `dashboards/hbc_plus.nl.yaml` (of `dashboards/hbc_plus.yaml` voor het Engelse dashboard) en sla op. Deze handleiding gebruikt de namen van het Nederlandse dashboard.
3. Open de subweergave **Fasebewaking** en controleer of de kaarten van het net en je batterijen waarden tonen. Batterijen die je nog niet hebt ingesteld (Stap 5) mogen leeg zijn.
4. **Alleen voor beheerders.** *Instellingen* → *Dashboards* → kies *Home Battery Control Plus* → zet *Alleen beheerder* aan. Met dit dashboard kun je de batterijen aan hun firmware teruggeven, de control mode wijzigen, de zelftest starten (die laadt met 800 W) en de fasekaart wijzigen; andere gebruikers van je Home Assistant (gezinsleden, een wandtablet) horen dat niet te kunnen.

**Klaar als** het dashboard opent op `/home-battery-control-plus`, de subweergave **Fasebewaking** waarden toont, en een tik op een grijs kopje een infopopup opent.

### Stap 5 — Fasekaart en zekering instellen

Zet eerst op de subweergave **Installatie** (open die met de tegel onder *Instellingen & details* op het Overzicht), in de checklist *Installatie*, **Aantal batterijen** (1–6). Open daarna op de subweergave **Batterijen** *Instellingen Marstek M1* (M2, M3 … tot het aantal) onder elke batterij die je hebt en zet *Aangesloten op fase* op de fase waarop de batterij fysiek is aangesloten. Eenfasige aansluiting: kies *L1* voor elke batterij (M2 begint op *L2*, M3 op *L3*). Open op de subweergave **Fasebewaking**, onder *Instellingen fasebewaking*, *Grenzen* en zet *Hoofdzekering per fase* op de waarde van je hoofdzekering en *Batterijgroep* op de groep die de batterijen van één fase delen (A × 230 V; 16 A → 3680 W, voor beide de standaardwaarde). Geen aparte batterijgroep? Zet beide op de hoofdzekering. Weet je niet zeker op welke fase een batterij zit? Zodra HBC+ draait (Stap 6) meet de [zelftest](gebruikershandleiding.nl.md#zelftest-bij-installatie) het voor je. Ga daarna verder met [Stap 6](#stap-6--eerste-start).

**Klaar als** de subweergave **Fasebewaking** elke batterij onder de juiste fase toont, met jouw waarden bij *Hoofdzekering per fase* en *Batterijgroep*.

### Stap 6 — Eerste start

1. **Installatie.** <!-- screenshot: checklist Installatie op de view Installatie --> Op de subweergave **Installatie** staat de checklist *Installatie*; zolang je die niet afrondt, toont het Overzicht hoeveel stappen klaar zijn, met een link ernaartoe. Controleer **Aantal batterijen** (`input_number.house_battery_count`, ingesteld in Stap 5). Controleer dat *Netvermogenssensor* op *Ingesteld* staat en *Node-RED* op *Ingesteld, de flows zijn actief* (de Start-flow zet `input_boolean.house_battery_control_has_node_red` aan). Vul eventueel je zonnepanelensensor in (stap 3 van de checklist) voor *Thuisverbruik*. Is alles klaar, dan klapt *Verberg details onboarding* de checklist weg; *Installatie is klaar* toont dan de stappen, en dezelfde knop haalt de checklist terug.
2. **Batterij-entiteiten.** Elke batterij heeft zijn entiteiten `marstek_mN_*` nodig, van M1 tot het aantal dat je instelde. Controleer op het Overzicht, onder *Batterijen*, dat elke batterij SoC en vermogen toont.
3. **PID-preset.** Tik op het Overzicht op *PID-regeling* (onder *Instellingen & details*) en kies *Safe* (zie [Self-consumption en PID-afstelling](gebruikershandleiding.nl.md#self-consumption-en-pid-afstelling)).
4. **Control mode.** Kies op het Overzicht *Control mode* **Manual** en de modus **Self-consumption** of **Solar only**: een veilige start. *Schedule*, *Price* en *External* komen later.
5. **Mastermodus.** Druk op **HBC+** onder *Controller* op het Overzicht (*Master Battery Mode* = **Full control**). Pas nu stuurt HBC+ de batterijen. Wil je ze teruggeven aan hun eigen firmware, druk dan op *Batterij* (*Marstek control*).
6. **Meldingen.** Zet op de subweergave *Koppelingen*, onder *Meldingen*, je notify-actie bij *Meldingsdoelen* (bijv. `notify.mobile_app_<telefoon>`; meerdere met komma's gescheiden; leeg = `notify.notify`; de notify-entiteit van je telefoon werkt ook) en druk op *Stuur een testmelding*. Een typfout in de naam geeft geen melding, alleen een fout in het HA-log. Wanneer HBC+ een melding stuurt, staat in [Meldingen](gebruikershandleiding.nl.md#meldingen).
7. **Zelftest.** Druk op de subweergave *Fasebewaking*, sectie *Fasetest batterijen*, op **Fasen meten**. De test draait eerst de installatiecontrole (uitslag op de subweergave *Installatie*, sectie *Installatiecontrole*) en meet dan op welke fase elke batterij zit; elke batterij laadt daarvoor kort met 800 W. Zie [Zelftest bij installatie](gebruikershandleiding.nl.md#zelftest-bij-installatie).

**Klaar als** de checklist *Installatie* helemaal af is, onder *Controller* **HBC+** actief is, de testmelding binnenkwam en de zelftest *Alle controles geslaagd* toont.

## Na de installatie

- **In bedrijf nemen:** laat de fasebewaking een paar dagen op *Monitor* staan en zet hem daarna op *Enforce*; zie [In bedrijf nemen](gebruikershandleiding.nl.md#in-bedrijf-nemen-van-monitor-naar-enforce).
- **Beveiligen:** scherm de Node-RED-editor, MQTT en het dashboard af; zie [Je installatie beveiligen](gebruikershandleiding.nl.md#je-installatie-beveiligen). Beperk met een ACL in je broker wie naar `hbc/#` mag schrijven, en laat *MQTT-aanvragen toestaan* op de subweergave *Koppelingen* uit, tenzij een ander apparaat HBC+ om strategieën vraagt.
- **Een strategie kiezen:** *Schedule*, *Price* en *External*; zie [Een strategie kiezen](gebruikershandleiding.nl.md#een-strategie-kiezen).
- **Eigen flows of automatiseringen** die een strategie willen aanvragen: zie [Strategie-aanvragen](gebruikershandleiding.nl.md#strategie-aanvragen-vanuit-eigen-flows-en-home-assistant).

## HBC+ bijwerken

Een nieuwe HBC+-versie komt als nieuwe release op de [Releases-pagina](https://github.com/CodeRubbere/HASS-HBC-Plus/releases); download die zoals bij [De release downloaden](#de-release-downloaden). Je instellingen blijven behouden: ze staan in de helpers, en Home Assistant zet ze na een herstart terug.

**Minor- en patchreleases.** Een minorrelease (1.3 → 1.4) vervangt elk onderdeel: alle packages, alle flows en het dashboard. Een patchrelease (1.3.0 → 1.3.1) vervangt alleen de onderdelen die veranderd zijn; de release notes noemen de bestanden, en je kopieert alleen die. HBC+ controleert of elk onderdeel van dezelfde release is: *HBC+ version mismatch* op het Overzicht en het statusvak *Softwareversies* op de subweergave Installatie zeggen welk onderdeel ouder is (*Toon details softwareversies* toont elk onderdeel). Patchnummers mogen per onderdeel verschillen. De updatemelding vergelijkt GitHub met de nieuwste versie die je geïnstalleerd hebt, en noemt na een patchrelease elk onderdeel dat je nog moet kopiëren.

1. **Maak een back-up** zoals in stap 1.
2. **Lees de release notes** op hernoemde of verwijderde bestanden, en verwijder die uit de map `packages/` van HA (v1.4: geen; in v1.3: de zeven packagebestanden werden er zes in `packages/hbc_plus/`, zie [Bijwerken vanaf v1.2](gebruikershandleiding.nl.md#bijwerken-vanaf-v12); in v1.0: `house_battery_control.yaml`, `house_battery_control_config.yaml`, `house_battery_deadline_charge.yaml` en `nodered_heartbeat.yaml` werden `hbc_control.yaml`, `hbc_config.yaml`, `hbc_deadline_charge.yaml` en `hbc_heartbeat.yaml`).
3. **Packages:** verwijder de map `hbc_plus/` in de map `packages/` van HA en kopieer de nieuwe op zijn plaats. Laat `hbc_config.yaml` staan: dat bestand is van jou en wordt nooit vervangen. Door de hele map te vervangen blijft er zeker geen bestand van een oudere release achter. Heb je zelf een package aangepast, neem die wijziging dan over in het nieuwe bestand. Daarna *Configuratie controleren* en HA herstarten: het laadt nieuwe packagebestanden alleen bij het opstarten.
4. **Dashboard:** heeft de release `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml`) gewijzigd, plak hem dan opnieuw in de ruwe configuratie-editor. Kopieer ook `www/hbc-plus/` opnieuw als de release die map heeft gewijzigd. Vanaf v1.5 toont een popup daarna de stappen die nog over zijn ([Upgrade-popup](gebruikershandleiding.nl.md#upgrade-popup)).
5. **Flows:** gebruik met de Node-RED-app de knop op de weergave *Installatie*: [De flows installeren met de knop](#de-flows-installeren-met-de-knop). Anders: [De flows met de hand installeren](#de-flows-met-de-hand-installeren).
6. **Nieuwe instellingen:** een helper die nieuw is in een release start op zijn minimum. Stel hem direct na het bijwerken in; de release notes noemen hem (bijvoorbeeld *Batterijgroep*). *HBC+ phase guard: apply defaults* zet hem ook, maar zet ook de fasekaart terug.

### De flows installeren met de knop

*Nieuw in v1.4.* HBC+ vervangt zijn eigen tabbladen in Node-RED: je hoeft ze niet meer te verwijderen en te importeren. Werkt het op jouw installatie?

| Jouw installatie | De knop |
| --- | --- |
| Home Assistant OS of Supervised, met de **Node-RED-app** (add-on) | Werkt |
| Node-RED in Docker of op een andere machine, ook naast Home Assistant OS | Werkt niet: [met de hand](#de-flows-met-de-hand-installeren) |
| Home Assistant Container of Core (die hebben geen apps) | Werkt niet: [met de hand](#de-flows-met-de-hand-installeren) |
| Nog geen tabblad van HBC of HBC+ in Node-RED | Werkt de eerste keer niet: importeer één keer, zoals in [Stap 3](#stap-3--node-red-flows) |

Drukken waar het niet werkt kan geen kwaad: HBC+ zegt dan dat er niets is gewijzigd.

**Voor je begint:** de nieuwe packagebestanden staan erin en Home Assistant is herstart, het nieuwe dashboard staat erin, en open wijzigingen in de Node-RED-editor zijn gedeployd of gesloten.

1. Open de weergave **Installatie** (de tegel onder *Instellingen & details* op het Overzicht) en kijk onder *Softwareversies*. De melding daar noemt de volgende stap:

   | Melding | Wat je doet |
   | --- | --- |
   | *Stap 1 van 2: laad de packagebestanden van …* | Kopieer de map `packages/hbc_plus/` als je dat nog niet deed, en druk op *Herstart Home Assistant* |
   | *De nieuwe packagebestanden … staan in de map* | Druk op *Herstart Home Assistant* |
   | *Installeer nu de Node-RED-flows van …* | Ga door met stap 2 hieronder |
   | *Node-RED-tabbladen … zijn actueel* | Niets: je bent klaar |
   | *Node-RED-tabbladen … wijken af van de release* | Zelf gewijzigd? Laat het zo. Ga anders door met stap 3 hieronder |

2. Druk op **Controleer Node-RED-tabbladen**. Dat leest alleen. Even later zie je *Klaar om de Node-RED-tabbladen bij te werken*, met de oude en de nieuwe versie, wat blijft en wat verdwijnt. Regels met ⚠️ vragen je aandacht.
3. Druk op **Werk Node-RED-tabbladen bij** en bevestig. HBC+ maakt eerst een back-up, vervangt dan zijn tabbladen en controleert of ze werken. Dat duurt meestal ongeveer 1 minuut, hooguit 5. Herstart Home Assistant en Node-RED niet zolang je *Update bezig, even wachten* ziet.
4. Wacht op *Node-RED-tabbladen bijgewerkt naar v1.5.0*. Kijk daarna bij *Controller* op het Overzicht: staat daar niet **HBC+**, druk er dan op om HBC+ de batterijen weer te laten sturen. Stap je over van HBC, doe dat dan pas in stap 10 van [Overstappen van HBC](#overstappen-van-hbc).

**Goed om te weten**

- **Wat blijft:** je eigen tabbladen, de servernode met zijn token, en de omgevingsvariabelen van de HBC+-tabbladen. **Wat verdwijnt:** dubbele kopieën van HBC+-tabbladen, de tabbladen van de oorspronkelijke HBC, en wijzigingen die je in HBC+-tabbladen maakte. Ze staan in de back-up.
- **Werken de nieuwe tabbladen niet,** dan zet HBC+ de vorige vanzelf terug en stuurt het een melding.
- **Zelf teruggaan:** druk op dezelfde plek op *Zet de vorige tabbladen terug*. Dat herstelt de laatste back-up van de HBC+- en HBC-tabbladen. De packagebestanden houden hun nieuwe versie, dus HBC+ meldt dan dat de versies niet bij elkaar passen.
- **Back-ups** staan in `/config/hbc_plus_backup`, de laatste vijf. Ze bevatten al je flows als leesbare tekst: deel ze niet zonder ernaar te kijken.

Alle details staan bij [De Node-RED-tabbladen bijwerken](gebruikershandleiding.nl.md#de-node-red-tabbladen-bijwerken) in de gebruikershandleiding.

**Klaar als** *Softwareversies* op de weergave Installatie geen oude tabbladen en geen versieverschil meldt.

### De flows met de hand installeren

Voor een Node-RED die geen app in Home Assistant is, of als de knop niet werkt. Node-RED kan bij een import geen flow-tabblad vervangen (het slaat het over of importeert een kopie), dus de oude tabbladen gaan eerst weg.

1. **Verwijder de oude tabbladen.** Dubbelklik in de Node-RED-editor op elk tabblad waarvan de naam met *HBC+* begint en kies *Delete*, ook dubbele kopieën. Laat je eigen flows staan en deploy nog niet.
2. **Importeer** `node-red/hbc-plus-all-flows.json` één keer. Meldt Node-RED dat de servernode *HA System* al bestaat, laat die dan uitgevinkt.
3. **Deploy.** HBC+ zet daarna één keer de modus en het vermogen van elke batterij opnieuw, dat is normaal.
4. **Controleer je eigen flows.** De tabbladen komen terug met dezelfde node-id's; linkt een eigen flow naar een HBC+-tabblad, open dan de link-node en controleer of die nog naar het juiste doel wijst.

Wijzigingen die je in HBC+-tabbladen maakte zijn weg. Vanaf v1.3 staan de meldingsdoelen in *Meldingsdoelen* op de subweergave Koppelingen, buiten de flows, dus die blijven staan (bijwerken vanaf v1.2 of ouder: zie [Bijwerken vanaf v1.2](gebruikershandleiding.nl.md#bijwerken-vanaf-v12), stap 5).

**Klaar als** Node-RED 16 tabbladen *HBC+ … v1.5.0* heeft, elk maar één keer.

### Van card-mod naar UI eXtension

Sinds v1.4 gebruikt HBC+ **UI eXtension** (UIX) voor de opmaak van het dashboard, in plaats van card-mod. card-mod laadt soms pas nadat de kaarten getekend zijn; het dashboard mist dan zijn kleuren en kaders, en toont een lege ronde badge naast de klok. UI eXtension laadt vóór de kaarten. Het leest dezelfde `card_mod:`-instellingen, dus het HBC+-dashboard en je andere dashboards houden hun opmaak.

1. Werk HBC+ eerst bij naar v1.4. Vóór v1.4 meldt HBC+ card-mod als *niet gevonden* zodra je het verwijdert.
2. Verwijder *card-mod* in **Marketplace**. Open daarna `configuration.yaml` (*File editor* of *Studio Code Server*) en zoek op `extra_module_url`. Staat daaronder een regel met `card-mod.js`, haal die regel dan weg, en ook `extra_module_url:` als er verder niets onder staat; laat de rest van `frontend:` staan. Staat het er niet? Dan heb je het nooit toegevoegd, of staat het in een package of een ander ingevoegd bestand: zoek in alle bestanden op `card-mod.js`. Herstart Home Assistant.
3. Download *UI eXtension* in **Marketplace**. Controleer of het bij *Instellingen* → *Apparaten & diensten* staat; zo niet, herstart Home Assistant en voeg het toe met *Integratie toevoegen*. Zegt het dat card-mod er nog is, verwijder dan `card-mod.js` bij *Instellingen* → *Dashboards* → ⋮ → *Bronnen*.
4. Herlaad de browser; in de Home Assistant-app: sluit en open hem opnieuw.

Is je Home Assistant ouder dan 2026.12? Kies bij het downloaden een oudere versie van UI eXtension (9.0 heeft 2026.11 nodig), of houd card-mod voorlopig: HBC+ v1.4 werkt met allebei.

## Overstappen van HBC

Kom je van House Battery Control (HBC) van CodeBob? HBC+ is gestart vanaf HBC v4.15.1 en houdt de namen van de helpers aan, dus je hoeft niet opnieuw te beginnen. Deze stappen gelden voor HBC v4.x; met een oudere HBC werk je eerst bij naar v4.15.1, of installeer je HBC+ als nieuw.

**Je bestanden voor en na**

```text
Voor (HBC)                                     Na (HBC+)
packages/                                      packages/
├── house_battery_control.yaml     → verwijder ├── hbc_config.yaml       ← je house_battery_control_config.yaml, hernoemd
└── house_battery_control_config.yaml          └── hbc_plus/             ← gekopieerd uit de release (zes bestanden)
                                               www/hbc-plus/             ← gekopieerd uit de release (dashboardlogo)
Node-RED: tabbladen "Home Battery …", "Strategy … v4.x"  → verwijderd, vervangen door de 16 tabbladen "HBC+ … v1.5.0"
Dashboard: URL home-battery                              → nieuw dashboard, URL home-battery-control-plus
```

**Wat blijft en wat verandert**

| | HBC | HBC+ |
| --- | --- | --- |
| Instellingen (strategie, Timed, Price, Charge, Sell, PID, aantal batterijen) | `input_*.house_battery_*` | Dezelfde entiteiten: je waarden blijven |
| Packages | `house_battery_control.yaml`, `house_battery_control_config.yaml` | De map `hbc_plus/` (zes bestanden) uit de release, plus je eigen `house_battery_control_config.yaml`, hernoemd naar `hbc_config.yaml` |
| Netmeter | `sensor.p1_meter_power` | Dezelfde, **plus** per fase `sensor.p1_meter_power_phase_1` … `_3` |
| Batterijen | `marstek_mN_*` | Dezelfde, tot 6, plus een fase per batterij (fasekaart) |
| Node-RED | Tabbladen *Home Battery …* en *Strategy … v4.x* | Tabbladen *HBC+ …*; de HBC-tabbladen worden verwijderd |
| Palette | `time-range-switch`, `node-red-node-smooth` | Alleen `time-range-switch` |
| Vereisten | apexcharts-card, Cheapest Energy Hours | Ook **MQTT**, apexcharts-card **2.3 of nieuwer**, **UI eXtension**, **fold-entity-row** en **browser_mod** |
| Dashboard | URL `home-battery` | Nieuw dashboard, URL `home-battery-control-plus` |
| Strategie wisselen vanuit eigen flows | `input_select.house_battery_strategy` schrijven | Via de *Strategy arbiter* (link call *Strategy request*) |

**Stap voor stap**

1. **Back-up maken.** Node-RED: *Export* → *All flows* → *Download*. Home Assistant: een volledige back-up. Bewaar beide tot HBC+ een week goed draait: ze zijn je weg terug.
2. **Noteer je PID-waarden.** Op het HBC-dashboard: Kp, Ki, Kd en output dampening. Stap 5 zet de preset *Safe*, en die overschrijft ze.
3. **Geef de batterijen aan hun firmware.** Zet *Master Battery Mode* op *Marstek control*. De batterijen draaien tijdens de overstap op hun eigen firmware, en niets schrijft dubbel naar ze.
4. **Controleer de vereisten** (zie [Vereisten](#vereisten)):
   - MQTT: de MQTT-integratie met een broker (bijvoorbeeld de app Mosquitto broker).
   - Netmeter per fase: HBC had alleen `sensor.p1_meter_power` nodig; HBC+ leest ook `sensor.p1_meter_power_phase_1` … `_3`, in W, positief bij afname. Een HomeWizard P1 levert die namen al.
   - Via Marketplace: **UI eXtension** (in plaats van card-mod), **fold-entity-row** en **browser_mod** (nieuw; browser_mod heeft ook een herstart en *Integratie toevoegen* → *Browser Mod* nodig). apexcharts-card en Cheapest Energy Hours heb je al van HBC. Herlaad daarna de browser.
5. **Packages.**
   1. **Hernoem** je eigen `house_battery_control_config.yaml` naar `hbc_config.yaml`, in de map `packages/` van HA. Daarin blijft je P1-alias met zijn `unique_id: p1_meter_power`, dus de entity-id blijft `sensor.p1_meter_power`. De `hbc_config.yaml` in deze repository is voor nieuwe HBC+-installaties: kopieer die niet over je hernoemde bestand heen.
   2. **Voeg de fasesensoren toe** aan je hernoemde `hbc_config.yaml`. Neem de drie *phase*-aliassen (`P1 meter power phase 1` … `3`) uit optie A (of optie B) van de `hbc_config.yaml` uit de repository, zet ze onder de `- sensor:`-lijst van je bestaande `template:`-blok en vul je eigen sensoren in. Eenfasige aansluiting: neem alleen fase 1. Neem de eerste alias van optie A (`P1 meter power`) níet over: die heb je al, en een tweede zou `sensor.p1_meter_power_2` worden.
   3. **Verwijder** `house_battery_control.yaml` uit de map `packages/` van HA. Met HBC- én HBC+-packages ziet Home Assistant dubbele id's en weigert ze. Haal ook HBC-entiteiten weg die je ooit in `configuration.yaml` of een ander bestand hebt gezet (zoek in `/config` naar `house_battery_strategy`). Controleer na de herstart: `input_select.house_battery_strategy` (*Ontwikkelaarshulpmiddelen* → *Statussen*) moet *Self-test* en *Charge Deadline* bieden; toont hij nog *Charge Dynamic*, dan is de oude definitie nog actief. De installatiecontrole (subweergave *Installatie*) zoekt ook naar de oude bestanden: *Old HBC files*.
   4. **Kopieer** de map `packages/hbc_plus/` (niet `hbc_config.yaml`) en de map `www/hbc-plus/` zoals in [Stap 2](#stap-2--home-assistant-packages). *Configuratie controleren* en Home Assistant herstarten.
   5. Voer het script **HBC+ phase guard: apply defaults** één keer uit. Zet daarna de PID-waarden uit stap 2 terug (*PID-regeling* op het Overzicht, preset *Custom*).
6. **Node-RED.** Met de Node-RED-app en v1.4 of nieuwer doet een knop stap 1 tot en met 3 hieronder: doe eerst stap 8 (*Dashboard*) en druk dan op de weergave *Installatie* op *Controleer Node-RED-tabbladen* en *Werk Node-RED-tabbladen bij*. Dat verwijdert de HBC-tabbladen en zet de HBC+-tabbladen ervoor in de plaats, met een back-up (zie [De flows installeren met de knop](#de-flows-installeren-met-de-knop)). Laat *Master Battery Mode* op *Marstek control* staan. Ga verder met stap 4 hieronder. Met de hand:
   1. Verwijder **alle HBC-tabbladen**: *Home Battery Master Switch*, *Home Battery PID presets*, *Home Battery Start v4.x* (en *Home Battery Start - deprecated*, als die er is), en *Strategy Charge / Dynamic / Full stop / Partials / Self-consumption / Sell / Timed v4.x*. Dubbelklik op elk tabblad → *Delete*; nog niet deployen. Uitschakelen is niet genoeg: de Start-tabbladen van HBC en HBC+ delen node-id's, dus Node-RED importeert kopieën, en twee regellussen schrijven dan naar dezelfde batterijen.
   2. *Import* `node-red/hbc-plus-all-flows.json` zoals in [Stap 3](#stap-3--node-red-flows). Node-RED meldt dat de HA-servernode al bestaat (HBC gebruikt hetzelfde id): laat hem uitgevinkt, zodat je eigen servernode en zijn access token blijven. Controleer dat **Expose to global context** aan staat.
   3. *Deploy*. Daarna kun je onder *Manage palette* `node-red-node-smooth` verwijderen.
   4. Stel je notify-doel één keer in, op de subweergave *Koppelingen* onder *Meldingen*, en stuur een testmelding (zie [Stap 6](#stap-6--eerste-start)).
7. **Eigen flows.** Linkte een eigen flow naar een HBC-tabblad, of zette hij zelf `input_select.house_battery_strategy` (bijvoorbeeld de HBC-voorbeelden *super-strategy* of *custom strategy*)? Koppel hem opnieuw aan het HBC+-tabblad, en laat hem strategieën aanvragen via de *Strategy arbiter* (zie [Strategie-aanvragen](gebruikershandleiding.nl.md#strategie-aanvragen-vanuit-eigen-flows-en-home-assistant)). De arbiter is de enige die de strategiekeuze schrijft; een flow die hem direct schrijft, wordt overruled.
8. **Dashboard.** Maak een nieuw dashboard *Home Battery Control Plus* met **URL `home-battery-control-plus`** en plak `dashboards/hbc_plus.nl.yaml` (of `hbc_plus.yaml`), zoals in [Stap 4](#stap-4--dashboard). Houd het oude HBC-dashboard tot het nieuwe werkt en verwijder het daarna.
9. **Fasekaart en zekeringen.** Stel per batterij de fase in op de subweergave **Batterijen**, en de hoofdzekering en de batterijgroep op de subweergave **Fasebewaking** (*Instellingen fasebewaking* → *Grenzen*), zoals in [Stap 5](#stap-5--fasekaart-en-zekering-instellen).
10. **Terug naar Full control.** Loop de checklist *Installatie* op de subweergave Installatie door, controleer op het Overzicht dat elke batterij SoC en vermogen toont, en druk op **HBC+** onder *Controller* (*Full control*). Je strategie is die je in HBC had.
11. **In bedrijf nemen.** Laat de fasebewaking een paar dagen op *Monitor* staan en schakel dan naar *Enforce* (zie [In bedrijf nemen](gebruikershandleiding.nl.md#in-bedrijf-nemen-van-monitor-naar-enforce)).

**Goed om te weten**

- **Tariefbron.** Je databron voor Price blijft zoals hij was. *Grid Clock* (inkoop- en terugleverprijzen voor je eigen leverancier, zonder extra integratie) is optioneel; zie [Grid Clock-feed](gebruikershandleiding.nl.md#grid-clock-feed).
- **Nieuwe strategieën.** *Charge Deadline* komt erbij in de strategielijsten; niets gebruikt hem tot je hem kiest.
- **Terug naar HBC.** Zet *Marstek control*, verwijder de HBC+-tabbladen, de map `packages/hbc_plus/` en het HBC+-dashboard, hernoem `hbc_config.yaml` terug naar `house_battery_control_config.yaml` (de fasesensoren mogen blijven staan), zet `house_battery_control.yaml` terug en importeer je geëxporteerde HBC-flows. Heeft de knop de HBC-tabbladen verwijderd, en heb je er daarna niet meer mee bijgewerkt? Dan doet *Zet de vorige tabbladen terug* op de weergave *Installatie* het Node-RED-deel; druk erop voordat je de map en het dashboard verwijdert. Je instellingen overleven het in beide richtingen.

## HBC+ verwijderen

Wil je stoppen met HBC+? Je batterijen gaan terug naar hun eigen firmware en Home Assistant is daarna weer zoals vóór de installatie.

1. **Batterijen terug naar de firmware.** Druk op het Overzicht, onder *Controller*, op *Batterij* (*Marstek control*).
2. **Node-RED.** Verwijder elk tabblad waarvan de naam met *HBC+* begint (dubbelklik → *Delete*) en deploy. De servernode *HA System* mag blijven als andere flows hem gebruiken.
3. **Packages.** Verwijder de map `packages/hbc_plus/`, `packages/hbc_config.yaml` en `www/hbc-plus/`. Gebruik je verder geen packages, haal dan ook de regel `packages:` uit `configuration.yaml`. *Configuratie controleren* en herstarten.
4. **Dashboard.** Verwijder het dashboard *Home Battery Control Plus* (*Instellingen* → *Dashboards*).
5. **Achtergebleven entiteiten.** Staan er nog HBC+-entiteiten als *Niet beschikbaar*, verwijder die dan onder *Instellingen* → *Apparaten & diensten* → *Entiteiten*.
6. **Optioneel.** Verwijder de Marketplace-onderdelen en het palet `node-red-contrib-time-range-switch` als niets anders ze gebruikt.

## Problemen bij de installatie

- **Reparaties: *MQTT is not set up correctly*.** De MQTT-integratie ontbreekt. Installeer hem zoals in [Home Assistant en MQTT](#home-assistant-en-mqtt) en herstart Home Assistant; *apply defaults* hoef je niet opnieuw uit te voeren.
- **Node-RED meldt een onbekend nodetype `time-range-switch`.** Installeer het palet `node-red-contrib-time-range-switch` (zie [Node-RED](#node-red)) en deploy opnieuw.
- **Geen *Controleer Node-RED-tabbladen* op de weergave Installatie.** De packagebestanden van v1.4 zijn niet geladen, of het dashboard is ouder. Volg de melding onder *Softwareversies*; noemt die na een herstart nog de oude versie, dan staan de bestanden in een andere map dan die Home Assistant leest.
- ***Controleer Node-RED-tabbladen* zegt dat Home Assistant de Node-RED-app niet kan bereiken.** Start de app bij *Instellingen* → *Apps*. Is jouw Node-RED geen app in Home Assistant, dan kan de knop niet werken: [installeer de flows met de hand](#de-flows-met-de-hand-installeren).
- ***Controleer Node-RED-tabbladen* noemt ontbrekende nodetypes.** Installeer dat palet (zie [Node-RED](#node-red)) en controleer opnieuw.
- ***Setup of package … failed* na de herstart.** De melding noemt het bestand. Vaak staat er een tweede kopie van een HBC+-bestand onder `packages/`; zie [Waar de bestanden komen](#waar-de-bestanden-komen).
- **Dashboard zonder kleuren of kaders, of met een lege ronde badge naast de klok.** De opmaak is niet geladen. Met card-mod: stap over op UI eXtension, zie [Van card-mod naar UI eXtension](#van-card-mod-naar-ui-extension). Met UI eXtension: controleer of het bij *Instellingen* → *Apparaten & diensten* staat en herlaad de browser.
- **Lege prijsgrafiek of geen infopopups.** Controleer de vijf onderdelen uit [Marketplace](#marketplace-dashboard-en-prijzen) en herlaad de browser.

Meer: [Problemen oplossen](gebruikershandleiding.nl.md#problemen-oplossen) in de gebruikershandleiding. Kom je er niet uit, stel je vraag dan op [Discord](https://discord.com/channels/1422227123925680228/1422227124391252080) of open een issue op [GitHub](https://github.com/CodeRubbere/HASS-HBC-Plus/issues), en noem wat je zag en bij welke stap.
