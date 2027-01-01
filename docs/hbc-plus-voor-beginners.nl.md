# HBC+ voor beginners

*HBC+ v1.4 — Home Battery Control Plus installeren, instellen en gebruiken, in gewone taal.*

Dit is de korte, vriendelijke versie. Elk hoofdstuk eindigt met een link naar de volledige [gebruikershandleiding](gebruikershandleiding.nl.md), voor als je de details wilt.

> 🇬🇧 English: [HBC+ for beginners](hbc-plus-for-beginners.en.md)

HBC+ bouwt voort op HBC (House Battery Control) van CodeBob — alle eer voor de basis gaat naar hem.

---

## 1. Wat HBC+ doet

Je hebt een of meer thuisbatterijen (Marstek Venus E, tot zes) en een slimme meter. HBC+ bepaalt elke paar seconden of elke batterij laadt, ontlaadt of rust, zodat:

- wat je van het net haalt dicht bij 0 W blijft (eerst je eigen zonnestroom en batterij gebruiken);
- de batterijen laden als stroom goedkoop is en ontladen als hij duur is, als je dat wilt;
- geen enkele fase in je huis ooit overbelast raakt (de **fasebewaking**);
- je ziet wat de batterijen je opleveren, in euro's.

HBC+ draait in **Home Assistant** (de schermen en instellingen) en **Node-RED** (het brein dat aanstuurt). Je bedient alles via één dashboard: *Home Battery Control Plus*.

**Er gebeurt niets tot jij het zegt.** Na de installatie blijven de batterijen op hun eigen firmware draaien, tot je op het dashboard op **HBC+** drukt.

---

## 2. Wat je nodig hebt

Vink dit af voor je begint.

| ✔ | Wat | Waarom |
| --- | --- | --- |
| ☐ | **Home Assistant** | Daar woont HBC+ |
| ☐ | **Node-RED** (de Home Assistant-app/add-on is prima) | Doet het aansturen |
| ☐ | **MQTT** (bijvoorbeeld de Mosquitto-app) | HBC+ meldt daarmee dat het werkt |
| ☐ | **Marstek Venus E**-batterijen in Home Assistant, met namen als `marstek_m1_…`, `marstek_m2_…` | De batterijen die HBC+ aanstuurt |
| ☐ | **Een P1-meter** in Home Assistant met het totale vermogen en het vermogen per fase (een HomeWizard P1 werkt zo) | HBC+ meet wat je huis doet |
| ☐ | **Vijf onderdelen uit de Marketplace** (zie stap 1 hieronder) | Voor prijzen en het dashboard |
| ☐ | **Ongeveer een uur** | Installeren plus een eerste controle |

Twijfel je over de fases of zekeringen in je huis? Vraag het een elektricien. HBC+ beschermt je zekeringen, maar heeft daarvoor de juiste getallen nodig.

---

## 3. Installeren in zes stappen

### Stap 1 — Marketplace

Open in Home Assistant de **Marketplace**, zoek elk van deze onderdelen en kies **Download**:

1. **Cheapest Energy Hours** — vindt de goedkope en dure uren
2. **UI eXtension** — de opmaak van het dashboard. Heb je card-mod? [Verwijder dat eerst](installatie.nl.md#van-card-mod-naar-ui-extension)
3. **apexcharts-card** (2.3 of nieuwer) — de prijs- en geschiedenisgrafieken
4. **fold-entity-row** — klapt instellingen in
5. **browser_mod** — de info-pop-ups

Herstart Home Assistant. Ga daarna naar *Instellingen* → *Apparaten & diensten* → *Integratie toevoegen* → **Browser Mod**. Herlaad je browser (in de app op je telefoon: sluiten en opnieuw openen).

*Precies hoe: [Marketplace in de installatiehandleiding](installatie.nl.md#marketplace-dashboard-en-prijzen).*

### Stap 2 — Back-up maken

- Node-RED: menu → *Export* → *All flows* → *Download*.
- Home Assistant: *Instellingen* → *Systeem* → *Back-ups* → maak een volledige back-up.

Daarmee kun je altijd terug als er iets misgaat.

*Precies hoe: [Stap 1 in de installatiehandleiding](installatie.nl.md#stap-1--back-up-maken).*

### Stap 3 — De bestanden kopiëren

Download de nieuwste release van de [Releases-pagina](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest): kies onder *Assets* het bestand **hbc-plus-vX.Y.Z.zip** en pak het uit.

Open je Home Assistant-configuratiemap (de map met `configuration.yaml`; de app *File editor* of *Studio Code Server* laat die zien). Controleer dat in `configuration.yaml` dit staat:

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Kopieer de bestanden zo, dat het er zo uitziet:

```text
configuration.yaml
packages/
├── hbc_config.yaml      ← uit de zip: JOUW bestand, je mag het aanpassen
└── hbc_plus/            ← uit de zip: de hele map, niet aanpassen
www/
└── hbc-plus/            ← uit de zip: het logo van het dashboard
```

Heeft je meter andere namen dan `sensor.p1_meter_power` en `sensor.p1_meter_power_phase_1` … `_3`? Open `hbc_config.yaml`: daarin staat hoe je HBC+ naar je eigen sensors laat wijzen (optie A of B). Heeft je huis één fase? Dan heb je alleen het totaal en fase 1 nodig; laat fase 2 en 3 weg.

Daarna: *Ontwikkelhulpmiddelen* → **Configuratie controleren** → **Herstarten**. Ga na de herstart naar *Instellingen* → *Automatiseringen & scènes* → *Scripts* en start één keer **HBC+ phase guard: apply defaults**.

*Precies hoe: [Stap 2 in de installatiehandleiding](installatie.nl.md#stap-2--home-assistant-packages).*

### Stap 4 — Node-RED

1. In Node-RED: menu → **Import** → kies `node-red/hbc-plus-all-flows.json` → *Import*.
2. Meldt Node-RED dat de servernode *HA System* al bestaat? Vink die dan niet aan, zodat je eigen verbinding blijft.
3. Dubbelklik op de servernode *HA System* en zet **Expose to global context** aan.
4. Druk op **Deploy**.

Je hebt nu 16 tabbladen waarvan de naam begint met *HBC+*.

*Precies hoe: [Stap 3 in de installatiehandleiding](installatie.nl.md#stap-3--node-red-flows).*

### Stap 5 — Het dashboard

1. *Instellingen* → *Dashboards* → *Dashboard toevoegen* → *Nieuw dashboard vanaf nul*.
2. Naam: **Home Battery Control Plus**. Gebruik als adres (URL) **`home-battery-control-plus`**. Controleer dat vóór je opslaat: je kunt het later niet meer wijzigen.
3. Open het dashboard → ⋮ → *Dashboard bewerken* → ⋮ → *Ruwe configuratie-editor* → plak de hele inhoud van `dashboards/hbc_plus.nl.yaml` (Engels: `hbc_plus.yaml`) → *Opslaan*.
4. Zet in *Instellingen* → *Dashboards* bij dit dashboard **Alleen beheerder** aan: wie het kan openen, kan je batterijen aansturen.

*Precies hoe: [Stap 4 in de installatiehandleiding](installatie.nl.md#stap-4--dashboard).*

### Stap 6 — Vertel HBC+ hoe je huis eruitziet

Open het dashboard en tik op de tegel **Installatie** (klembord) onder *Instellingen & details* op het Overzicht. Loop de checklist **Installatie** van boven naar beneden door:

1. **Aantal batterijen** — hoeveel je er hebt (1–6).
2. **Netvermogenssensor** — hoort *Ingesteld* te tonen. Zo niet, ga terug naar stap 3 en kijk naar `hbc_config.yaml`.
3. **Zonnepanelensensor** — optioneel: de sensor van je zonnepanelen in W, zodat het thuisverbruik klopt.
4. **Node-RED** — hoort *Ingesteld, de flows zijn actief* te tonen.
5. … en de rest van de lijst.

Daarna:

- **Fase van elke batterij** — open op de subweergave **Batterijen** *Instellingen Marstek M1* (M2, M3 …) onder elke batterij en kies de fase waarop hij is aangesloten (L1, L2 of L3). Weet je het niet? De zelftest hieronder meet het. Eén fase in huis? Kies dan L1 voor elke batterij.
- **Zekeringen** — open op de subweergave **Fasebewaking**, onder *Instellingen fasebewaking*, de *grenzen*: *Hoofdzekering per fase* is de hoofdzekering in je meterkast, *Batterijgroep* is de groep waarop je batterijen zitten. Ampère × 230 = watt: 25 A → 5750 W, 16 A → 3680 W.
- **Meldingen** — typ onder *Meldingen* de notify-actie van je telefoon (bijvoorbeeld `notify.mobile_app_mijn_telefoon`; de notify-entiteit `notify.mijn_telefoon` werkt ook) en druk op **Test**. Je hoort een bericht te krijgen.
- **Zelftest** — druk op de subweergave **Fasebewaking**, onder *Fasetest batterijen*, op **Fasen meten**. HBC+ controleert eerst alles, daarna laadt elke batterij kort met 800 W, één voor één, om de fases te meten. Je wilt twee keer groen zien: *Alle batterijen op de verwachte fase* hier, en *Alle 13 controles geslaagd* onder *Installatiecontrole* op de subweergave **Installatie**. Met één fase valt er niets te meten: je ziet hier dan *1-fase-aansluiting*, ook groen.

*Precies hoe: [Stap 5 en 6 in de installatiehandleiding](installatie.nl.md#stap-5--fasekaart-en-zekering-instellen).*

### Starten!

Druk op het **Overzicht**, onder *Controller*, op **HBC+**. Kies onder *Control mode* **Manual** en daarna **Self-consumption**. HBC+ stuurt nu aan.

Laat de fasebewaking een paar dagen op **Monitor** staan (dan kijkt hij alleen en vertelt wat hij zou doen). Ziet alles er goed uit? Zet hem dan op de subweergave Fasebewaking op **Enforce**.

Alle details: [Installatie](installatie.nl.md).

---

## 4. Kom je van HBC?

Gebruik je al HBC van CodeBob? Dan begin je niet opnieuw: je instellingen gaan mee. In het kort:

1. **Maak een back-up**, schrijf je PID-waarden op en zet *Master Battery Mode* op *Marstek control*, zodat de batterijen zelfstandig draaien terwijl je overstapt.
2. In `packages/`: **verwijder** `house_battery_control.yaml`, **hernoem** je eigen `house_battery_control_config.yaml` naar `hbc_config.yaml` en zet de drie sensors per fase erin (kopieer ze uit optie A van de `hbc_config.yaml` in de zip; heeft je huis één fase, dan alleen fase 1). Kopieer de `hbc_config.yaml` uit de zip *niet* over de jouwe heen.
3. Kopieer de map `hbc_plus/` naar `packages/` en `www/hbc-plus/` naar `www/`, zoals in stap 3 hierboven.
4. **Verwijder in Node-RED elk HBC-tabblad** en importeer daarna de HBC+-flows zoals in stap 4. Met de Node-RED-app doet een knop allebei: maak eerst het dashboard (stap 5) en druk dan op de weergave *Installatie* op *Controleer Node-RED-tabbladen* en *Werk Node-RED-tabbladen bij*. Laat HBC en HBC+ nooit tegelijk draaien.
5. Maak het nieuwe dashboard zoals in stap 5 (houd het oude HBC-dashboard tot het nieuwe werkt).
6. Doe stap 6 en druk dan op **HBC+**.

```text
Voor                                    Na
packages/                               packages/
├── house_battery_control.yaml  ✗      ├── hbc_config.yaml   (je oude config, hernoemd)
└── house_battery_control_config.yaml   └── hbc_plus/         (nieuw)
                                        www/hbc-plus/         (nieuw)
```

Alle details: [Overstappen van HBC](installatie.nl.md#overstappen-van-hbc).

---

## 5. HBC+ elke dag gebruiken

### Twee vragen: wie beslist, en hoe?

**Controller — wie beslist?**

| Knop | Betekent |
| --- | --- |
| **HBC+** | HBC+ stuurt de batterijen aan |
| **Batterij** | De batterijen sturen zichzelf (Marstek-firmware, zoals ingesteld in de Marstek-app) |
| **Handmatig** | De Marstek-firmware in zijn handmatige stand |

**Control mode — hoe beslist HBC+?** (alleen met Controller *HBC+*)

| Control mode | In gewone taal | Voorbeeld |
| --- | --- | --- |
| **Manual** | Je kiest één ding dat de batterijen de hele dag doen | *Self-consumption*: je eigen zonnestroom en batterij gebruiken, het net op 0 W houden |
| **Schedule** | Per tijdstip een andere stand | 23:00–07:00 *Charge*, 17:00–21:00 *Sell*, de rest *Self-consumption* |
| **Price** | Per prijs een stand: goedkoop, normaal of duur | Laden in de goedkoopste nachturen, de batterij gebruiken in de avondpiek |
| **External** | Een ander programma beslist (HELIOS of Batterijplan) | Alleen als je een van die twee hebt geïnstalleerd; kan het niet sturen, dan stoppen de batterijen |

**De standen onder Manual**

| Stand | Wat de batterijen doen |
| --- | --- |
| Self-consumption | Het net op 0 W houden: zonne-overschot opslaan, je huisverbruik dekken |
| Solar only | Alleen zonne-overschot opslaan, nooit ontladen |
| Zero import | Alleen ontladen, zodat je niets van het net koopt |
| Standby | Rusten (en toch helpen als je boven een netgrens komt) |
| Charge | Van het net laden tot een doel: vol, een %, een reserve in kWh, of ruimte laten voor de zon van vandaag |
| Charge deadline | Tot een doel laden vóór een vast tijdstip, in de goedkoopste kwartieren. Gekozen voor de goedkope periodes van Price of voor een Schedule-tijdvak, dan vult het tijdvenster zich vanzelf (ook over middernacht) |
| Sell | Ontladen naar het net tot een doel |
| Stop | Alles uit, 0 W |

### Het dashboard lezen

**De badges bovenaan** staan op elke weergave:

- **Gezondheid** — groene rand: alles goed; rood: HBC+ heeft een probleem gelogd (tik op de melding op het Overzicht).
- **Controller** — wie de batterijen aanstuurt: *HBC+*, *Battery* of *Manual*. Het icoon is hetzelfde als op de knop.
- **Control mode** — Manual, Schedule, Price, of bij *External* het programma dat je koos: *Helios* of *Batterijplan*.
- **Strategie** — wat de batterijen nu echt doen, bijvoorbeeld *Self-consumption*.

**De gekleurde vakken** bovenaan elk onderdeel vertellen in woorden hoe het ervoor staat:

| Kleur | Betekent |
| --- | --- |
| 🟩 Groen | Alles in orde |
| 🟦 Blauw | Informatie: iets staat gepland of staat bewust uit |
| 🟧 Oranje | Even kijken: iets vraagt je aandacht |
| 🟥 Rood | Er is iets mis of onveilig |

**De tegels onder *Instellingen & details*** gebruiken ook kleuren: een groen icoon is goed, geel vraagt om een blik, rood is een probleem of een lage waarde, zoals bijna lege batterijen.

**De grijze regels met ⓘ** openen een korte uitleg met een voorbeeld. **Regels met ⌄** klappen instellingen uit die je zelden wijzigt. Wat je openklapt, klapt na 5 minuten vanzelf weer dicht.

**Dashboard mode** (staat na elke herstart aan) houdt het Overzicht rustig: alleen wat je moet zien. De badges staan in twee rijen: bovenaan wat HBC+ doet, eronder de schakelaars. Druk op *Configure* om alle instellingen te zien en op *Dashboard* om terug te gaan; met de badges *Batterijen*, *Prijzen* en *Strategieën* zie je een extra kolom (amber zolang hij open is). Met *Info en handleidingen* toon of verberg je de links naar de handleidingen.

**Blauw kader = wat er nu draait.** De kaart met een blauw kader is wat HBC+ nu doet: het actieve tijdvak (*Schedule*), de prijsklasse van dit kwartier (*Price*) en de strategie in de kolom *Strategieën*. In Dashboard mode toont die kolom alleen de strategie die draait.

### De weergaven

| Weergave | Wat je er vindt |
| --- | --- |
| **Overzicht** | Wie beslist, de control mode en zijn instellingen, prijzen, meldingen, wat er nu gebeurt |
| **Batterijen** | Elke batterij (laadtoestand, vermogen, fase), het batterijrendement, de batterijkalibratie en de laadvolgorde |
| **PID-regeling** (op het Overzicht, onder *Instellingen & details*) | Hoe soepel Self-consumption regelt (laat het op preset *Safe*) |
| **Fasebewaking** | Elke fase tegenover zijn zekering, en de zelftest |
| **Peak shaving** | De netgrenzen, bijvoorbeeld voor een capaciteitstarief |
| **Besparing** | Wat de batterijen je opleverden: vandaag, deze maand, dit jaar, en wat de energie erin heeft gekost |
| **Energieoverzicht** (op het Overzicht, onder *Instellingen & details*) | Waar je energie vandaan komt en waar die heen gaat: net, batterijen, zon en thuisverbruik, door een dag heen, per dag en per maand |
| **Installatie** | De installatiechecklist, versies en de installatiecontrole |
| **Koppelingen** | EV-stoptrigger, MQTT-aanvragen en meldingen |
| **Tarief & prijsbewaking** (de tegel *Tariefbron*) | Waar HBC+ zijn prijzen vandaan haalt, en wat de batterijen doen bij negatieve prijzen |
| **Node-RED log** (op het Overzicht, onder *Instellingen & details*) | Om problemen op te lossen: wat HBC+ besliste en waarom |

---

## 6. Goed om te weten

- **Prijzen.** Standaard haalt HBC+ je echte inkoop- en terugleverprijzen per kwartier gratis op bij **Grid Clock**, zonder account. Tik op het Overzicht op de tegel *Tariefbron* en kies daar onder *Tariefbron* je land (zone) en je leverancier. Een andere prijsbron (Frank Energie, Nordpool, Tibber, …) geeft geen terugleverprijs; HBC+ rekent bij terugleveren dan met de inkoopprijs. Kies Grid Clock voor de juiste terugleverprijzen.
- **Extra kwartieren toevoegen indien nodig.** Zijn er te weinig goedkope kwartieren om de batterijen vol te krijgen? Dan laadt Price ook in de gewone kwartieren ertussen die hoogstens 1 ct meer kosten. Standaard uit; de schakelaar staat onder *Goedkope periodes*.
- **Energie bewaren voor dure uren.** Zijn je batterijen leeg voordat de duurste uren beginnen? Met deze schakelaar houdt HBC+ de energie achter die het huis dan nodig heeft. HBC+ moet eerst 7 werkdagen en 4 weekenddagen je verbruik leren. Heb je zonnepanelen, stel dan eerst de zonvoorspellingen in. Standaard uit; de schakelaar staat onder *Dure periodes*.
- **Stoppen als het doel is bereikt.** Bij *Manual* beginnen Charge en Sell opnieuw als de batterijen onder of boven het doel komen. Wil je dat ze maar één keer draaien? Zet dan deze schakelaar aan onder *Daarna overschakelen naar*. Standaard uit.
- **Batterijkalibratie.** Een batterij die 14 dagen niet vol is geweest, wordt één keer tot 100 % geladen in de goedkoopste nachturen, zodat zijn laadtoestand klopt. Gaat vanzelf; je krijgt een melding.
- **Negatieve prijzen.** De *prijsbewaking* kan je zonnestroom opslaan in plaats van te betalen om hem terug te leveren. Staat standaard uit; zet hem aan onder *Instellingen prijsbewaking* (de tegel *Tariefbron*).
- **Elektrische auto.** Stel op de subweergave Koppelingen de *EV-stoptrigger* in, zodat de batterijen zich niet in je auto leegladen.
- **Capaciteitstarief (België).** Op de subweergave *Peak shaving* kun je begrenzen wat je van het net haalt, en die grens de *maandpiek laten volgen* zodra die piek toch al op je factuur staat.
- **Besparing.** De subweergave *Besparing* vergelijkt je energierekening met en zonder batterijen. Vaste kosten tellen niet mee, want die zijn in beide gevallen gelijk.
- **Wat zit er in je batterijen?** Dezelfde subweergave toont hoeveel energie er is opgeslagen, wat een kWh daarvan je gemiddeld heeft gekost en hoeveel ervan zon is, bijvoorbeeld *6,7 kWh voor 11,0 ct/kWh, zon 2,6 kWh (38%)*. Is de prijs nu hoger? Dan loont het om die energie te gebruiken. Zon telt als gratis, energie van het net voor de prijs die je betaalde. Alleen met Grid Clock.

---

## 7. Gaat er iets mis?

| Je ziet | Doe dit |
| --- | --- |
| *HBC+ stuurt de batterijen niet aan* | Controleer of Node-RED draait en of je P1-meter nog waarden stuurt. De batterijen zijn voor de veiligheid terug op hun eigen firmware |
| *HBC+ heeft een probleem gelogd* | Tik erop: je ziet wat er misging en, bij bekende problemen, hoe je het oplost |
| *Geen energieprijzen* | Tik op het Overzicht op de tegel *Tariefbron*; met Grid Clock vertelt het vak waarom |
| De leverancierslijst toont alleen *Market price (no supplier)* | Wacht een paar minuten: HBC+ laadt de lijst vanzelf opnieuw. Nog steeds leeg? Controleer of Home Assistant internet heeft |
| *No connection to Home Assistant* | Meestal wordt Home Assistant herstart of bijgewerkt: wacht een paar minuten. Duurt het langer? Herstart de Node-RED-app en controleer in Node-RED of de Home Assistant-nodes *connected* tonen |
| Tikken op een grijze ⓘ-regel doet niets | browser_mod ontbreekt: installeer hem, herstart, voeg de integratie *Browser Mod* toe, herlaad de browser |
| Onder *Softwareversies* staat *… te controleren* | Een deel van HBC+ is van een andere versie: kopieer alle bestanden van dezelfde release opnieuw |
| Er komt geen testmelding | Controleer de naam onder *Meldingsdoelen*: die moet precies je notify-actie of notify-entiteit zijn |

Kom je er niet uit? Tik op *Gebruikershandleiding* onder *Info en handleidingen* onderaan het Overzicht, open **Node-RED log** (op het Overzicht, onder *Instellingen & details*) en druk op *Live* om te zien wat HBC+ beslist, of kijk in [Problemen oplossen](gebruikershandleiding.nl.md#problemen-oplossen). Fouten: [meld een probleem](https://github.com/CodeRubbere/HASS-HBC-Plus/issues/new?template=bug_report.yml). Vragen: stel ze op [Discord](https://discord.com/channels/1422227123925680228/1422227124391252080).

---

## 8. Bijwerken naar een nieuwe versie

1. Maak een back-up (stap 2).
2. Vervang de map `packages/hbc_plus/` in zijn geheel door de nieuwe. **Houd je `hbc_config.yaml`.** Controleer de configuratie en herstart.
3. Plak de nieuwe `dashboards/hbc_plus.nl.yaml` in de ruwe configuratie-editor.
4. Druk op de weergave *Installatie* op *Controleer Node-RED-tabbladen* en daarna op *Werk Node-RED-tabbladen bij*. Is Node-RED geen app in Home Assistant, doe het dan met de hand: verwijder in Node-RED **eerst** elk tabblad waarvan de naam begint met *HBC+*, importeer daarna `hbc-plus-all-flows.json` één keer en druk op Deploy. Sla het verwijderen niet over: twee kopieën van een tabblad leggen de aansturing van de batterijen stil.

Je instellingen blijven bewaard. In de release notes staat wat er nieuw is en of er iets extra's nodig is. Komt er een nieuwe versie uit, dan meldt het Overzicht dat. Een blauwe regel onder *Status & bediening* meldt ook wanneer een Marketplace-onderdeel, de app Mosquitto broker of Node-RED, of Batterijplan of HELIOS een nieuwere versie heeft; werk die bij onder *Instellingen → Updates* of in de Marketplace.

Alle details: [HBC+ bijwerken](installatie.nl.md#hbc-bijwerken).

---

## 9. Woorden die je tegenkomt

| Woord | Betekent |
| --- | --- |
| **Fase (L1, L2, L3)** | De meeste huizen hebben drie "lijnen" stroom, elk met een eigen zekering |
| **Fasebewaking** | Het deel van HBC+ dat elke fase onder zijn zekering houdt |
| **Monitor / Enforce** | De fasebewaking kijkt alleen / grijpt echt in |
| **Strategie** | Wat de batterijen doen: Self-consumption, Charge, Sell, … |
| **Goedkoop / duur kwartier** | Een blok van 15 minuten dat HBC+ als goedkoop of duur heeft gemarkeerd |
| **Minimaal prijsverschil** | Hoeveel goedkoper de goedkope prijs moet zijn dan de dure, voordat inkopen en later gebruiken loont |
| **SoC** | State of charge: hoe vol een batterij is, in %. Bij zijn instellingen bedoelt HBC+ de *netto SoC*, het bruikbare deel (zoals netto loon: na aftrek van de reserve): 0 % als de batterij bij de reserve komt die hij houdt (zijn ontlaadgrens, bijvoorbeeld 11 %), 100 % bij zijn laadgrens. Onder de ontlaadgrens zie je een negatief %. Dat bedoelen *Charge until SoC* en *Sell until SoC*. De batterijkaarten op het Overzicht tonen de *bruto SoC*, zoals de batterij hem zelf meldt; tik op de badge *Bruto SoC* naast *Batterijwaarden* voor de netto SoC |
| **PID** | De rekenmethode die soepel naar 0 W regelt; laat hem op *Safe* |
| **P1-meter** | De datapoort van je slimme meter; de sensor die HBC+ leest |
| **Node-RED-tabblad** | Eén flow in Node-RED; HBC+ heeft er 16 |
