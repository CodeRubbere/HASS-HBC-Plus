# HBC+ voor dummies

*HBC+ v2.0 — Home Battery Control Plus installeren, instellen en gebruiken, in gewone taal.*

Dit is de korte, vriendelijke versie. Elk hoofdstuk eindigt met een link naar de volledige [gebruikershandleiding](gebruikershandleiding.nl.md), voor als je de details wilt.

> 🇬🇧 English: [HBC+ for dummies](hbc-plus-for-dummies.en.md)

HBC+ bouwt voort op HBC (House Battery Control) van CodeBob — alle eer voor de basis gaat naar hem.

---

## 1. Wat HBC+ doet

Je hebt een of meer thuisbatterijen (tot zes: Marstek Venus E, of een ander merk dat Home Assistant kan aansturen) en een slimme meter. HBC+ bepaalt elke paar seconden of elke batterij laadt, ontlaadt of rust, zodat:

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
| ☐ | **Batterijen** in Home Assistant: Marstek Venus E (met namen als `marstek_m1_…`, `marstek_m2_…`), of een ander merk dat je vanuit Home Assistant kunt aansturen | De batterijen die HBC+ aanstuurt |
| ☐ | **Een P1-meter** in Home Assistant met het totale vermogen en het vermogen per fase (een HomeWizard P1 werkt zo) | HBC+ meet wat je huis doet |
| ☐ | **Vijf onderdelen uit de Marketplace** (zie stap 1 hieronder) | Voor prijzen en het dashboard |
| ☐ | **Ongeveer een uur** | Installeren plus een eerste controle |

Twijfel je over de fases of zekeringen in je huis? Vraag het een elektricien. HBC+ beschermt je zekeringen, maar heeft daarvoor de juiste getallen nodig.

---

## 3. Installeren in zes stappen

### Stap 1 — Marketplace

Open in Home Assistant de **Marketplace**, zoek elk van deze onderdelen en kies **Download**:

1. **Cheapest Energy Hours** — vindt de goedkope en dure uren
2. **card-mod** — de opmaak van het dashboard
3. **apexcharts-card** — de prijs- en geschiedenisgrafieken (versie 2.3 of nieuwer)
4. **fold-entity-row** — klapt instellingen in
5. **browser_mod** — de info-pop-ups

Herstart Home Assistant. Ga daarna naar *Instellingen* → *Apparaten & diensten* → *Integratie toevoegen* → **Browser Mod**. Herlaad je browser (in de app op je telefoon: sluiten en opnieuw openen).

### Stap 2 — Back-up maken

- Node-RED: menu → *Export* → *All flows* → *Download*.
- Home Assistant: *Instellingen* → *Systeem* → *Back-ups* → maak een volledige back-up.

Daarmee kun je altijd terug als er iets misgaat.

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

Heeft je meter andere namen dan `sensor.p1_meter_power` en `sensor.p1_meter_power_phase_1` … `_3`? Open `hbc_config.yaml`: daarin staat hoe je HBC+ naar je eigen sensors laat wijzen (optie A of B).

Daarna: *Ontwikkelhulpmiddelen* → **Configuratie controleren** → **Herstarten**. Ga na de herstart naar *Instellingen* → *Automatiseringen & scènes* → *Scripts* en start één keer **HBC+ phase guard: apply defaults**.

### Stap 4 — Node-RED

1. In Node-RED: menu → **Import** → kies `node-red/hbc-plus-all-flows.json` → *Import*.
2. Meldt Node-RED dat de servernode *HA System* al bestaat? Vink die dan niet aan, zodat je eigen verbinding blijft.
3. Dubbelklik op de servernode *HA System* en zet **Expose to global context** aan.
4. Druk op **Deploy**.

Je hebt nu 16 tabbladen waarvan de naam begint met *HBC+*.

### Stap 5 — Het dashboard

1. *Instellingen* → *Dashboards* → *Dashboard toevoegen* → *Nieuw dashboard vanaf nul*.
2. Naam: **Home Battery Control Plus**. Het adres (URL) moet precies **`home-battery-control-plus`** zijn. Controleer dat vóór je opslaat: je kunt het later niet meer wijzigen.
3. Open het dashboard → ⋮ → *Dashboard bewerken* → ⋮ → *Ruwe configuratie-editor* → plak de hele inhoud van `dashboards/hbc_plus.nl.yaml` (Engels: `hbc_plus.yaml`) → *Opslaan*.
4. Zet in *Instellingen* → *Dashboards* bij dit dashboard **Alleen beheerder** aan: wie het kan openen, kan je batterijen aansturen.

### Stap 6 — Vertel HBC+ hoe je huis eruitziet

Open het dashboard en ga naar het tabblad **Instellingen** (tandwiel). Loop de checklist **Installatie** van boven naar beneden door:

1. **Batterijtypes** — kies per batterijslot, B1 tot B6, wat er zit: *Marstek Venus E (Modbus)*, *Marstek Venus E (RS-485)*, een van zo'n 40 batterijen met naam (via HomePower), *Generic* (een ander merk), *Measure only* (HBC+ telt hem mee maar stuurt hem nooit) of *Not used*. Druk op **Toepassen**; dat werkt alleen als de strategie op *Full stop* staat. HBC+ telt de batterijen zelf.
2. **Netvermogenssensor** — hoort *Ingesteld* te tonen. Zo niet, ga terug naar stap 3 en kijk naar `hbc_config.yaml`.
3. **Zonnepanelensensor** — optioneel: de sensor van je zonnepanelen in W, zodat het thuisverbruik klopt.
4. **Node-RED** — hoort *Ingesteld, de flows zijn actief* te tonen.
5. … en de rest van de lijst.

Daarna:

- **Fase van elke batterij** — open op het tabblad **Batterijen** *Instellingen B1* (B2, B3 …) onder elke batterij en kies de fase waarop hij is aangesloten (L1, L2 of L3). Weet je het niet? De zelftest hieronder meet het.
- **Zekeringen** — open op het tabblad **Fasebewaking**, onder *Instellingen fasebewaking*, de *grenzen*: *Hoofdzekering per fase* is de hoofdzekering in je meterkast, *Batterijgroep* is de groep waarop je batterijen zitten. Ampère × 230 = watt: 25 A → 5750 W, 16 A → 3680 W.
- **Meldingen** — typ onder *Meldingen* de notify-actie van je telefoon (bijvoorbeeld `notify.mobile_app_mijn_telefoon`; de notify-entiteit `notify.mijn_telefoon` werkt ook) en druk op **Test**. Je hoort een bericht te krijgen.
- **Zelftest** — open op het tabblad **Batterijen** *Kalibratie en fasetest* en druk op **Fasen meten**. HBC+ controleert eerst alles, daarna laadt elke batterij kort met 800 W, één voor één, om de fases te meten. Je wilt twee keer groen zien: *Alle batterijen op de verwachte fase* hier, en *Alle … controles geslaagd* onder *Installatiecontrole* op het tabblad **Instellingen**.

### Starten!

Druk op het **Overzicht**, onder *Controller*, op **HBC+**. Kies onder *Control mode* **Manual** en daarna **Self-consumption**. HBC+ stuurt nu aan.

Laat de fasebewaking een paar dagen op **Monitor** staan (dan kijkt hij alleen en vertelt wat hij zou doen). Ziet alles er goed uit? Zet hem dan op het tabblad Fasebewaking op **Enforce**.

Alle details: [Installatie](gebruikershandleiding.nl.md#installatie).

---

## 4. Kom je van HBC?

Gebruik je al HBC van CodeBob? Dan begin je niet opnieuw: je instellingen gaan mee. In het kort:

1. **Maak een back-up**, schrijf je PID-waarden op en zet *Master Battery Mode* op *Marstek control*, zodat de batterijen zelfstandig draaien terwijl je overstapt.
2. In `packages/`: **verwijder** `house_battery_control.yaml`, **hernoem** je eigen `house_battery_control_config.yaml` naar `hbc_config.yaml` en zet de drie sensors per fase erin (kopieer ze uit optie A van de `hbc_config.yaml` in de zip). Kopieer de `hbc_config.yaml` uit de zip *niet* over de jouwe heen.
3. Kopieer de map `hbc_plus/` naar `packages/` en `www/hbc-plus/` naar `www/`, zoals in stap 3 hierboven.
4. **Verwijder in Node-RED elk HBC-tabblad** en importeer daarna de HBC+-flows zoals in stap 4. Laat HBC en HBC+ nooit tegelijk draaien.
5. Maak het nieuwe dashboard zoals in stap 5 (het oude HBC-dashboard heeft een ander adres en is niet opnieuw te gebruiken).
6. Doe stap 6 en druk dan op **HBC+**.

```text
Voor                                    Na
packages/                               packages/
├── house_battery_control.yaml  ✗      ├── hbc_config.yaml   (je oude config, hernoemd)
└── house_battery_control_config.yaml   └── hbc_plus/         (nieuw)
                                        www/hbc-plus/         (nieuw)
```

Alle details: [Overstappen van HBC](gebruikershandleiding.nl.md#overstappen-van-hbc).

---

## 5. HBC+ elke dag gebruiken

### Twee vragen: wie beslist, en hoe?

**Controller — wie beslist?**

| Knop | Betekent |
| --- | --- |
| **HBC+** | HBC+ stuurt de batterijen aan |
| **Batterij** | De batterijen sturen zichzelf (hun eigen firmware; bij een Marstek zoals ingesteld in de Marstek-app) |
| **Handmatig** | De eigen firmware van de batterij in zijn handmatige stand |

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

**De badges bovenaan** staan op elk tabblad:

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

**De grijze regels met ⓘ** openen een korte uitleg met een voorbeeld. **Regels met ⌄** klappen instellingen uit die je zelden wijzigt. Wat je openklapt, klapt na 5 minuten vanzelf weer dicht.

**Dashboard mode** (staat na elke herstart aan) houdt het Overzicht rustig: alleen wat je moet zien. De badges staan in twee rijen: bovenaan wat HBC+ doet, eronder de schakelaars. Druk op *Configure* om alle instellingen te zien en op *Dashboard* om terug te gaan; met de badges *Batterijen*, *Prijzen* en *Strategieën* zie je een extra kolom (amber zolang hij open is). Met *Info en handleidingen* open je de links naar de handleidingen.

**Blauw kader = wat er nu draait.** De kaart met een blauw kader is wat HBC+ nu doet: het actieve tijdvak (*Schedule*), de prijsklasse van dit kwartier (*Price*) en de strategie in de kolom *Strategieën*. In Dashboard mode toont die kolom alleen de strategie die draait.

### De tabbladen

| Tabblad | Wat je er vindt |
| --- | --- |
| **Overzicht** | Wie beslist, de control mode en zijn instellingen, prijzen, meldingen, wat er nu gebeurt |
| **Batterijen** | Elke batterij (laadtoestand, vermogen, fase), met *Kalibratie en fasetest* één tik ver |
| **PID-regeling** (onder *Instellingen*, *Geavanceerd*) | Hoe soepel Self-consumption regelt (laat het op preset *Safe*) |
| **Fasebewaking** | Elke fase tegenover zijn zekering, en de netgrenzen voor een capaciteitstarief |
| **Besparing** | Wat de batterijen je opleverden: vandaag, deze maand, dit jaar; onderaan *Historie en replay* |
| **Instellingen** | Installatie, versies, meldingen, EV-stoptrigger, fasebewaking en prijsbewaking |
| **Logging** (onder *Instellingen*, *Geavanceerd*) | Om problemen op te lossen: wat HBC+ besliste en waarom |

---

## 6. Goed om te weten

- **Prijzen.** Standaard haalt HBC+ je echte inkoop- en terugleverprijzen per kwartier gratis op bij **Grid Clock**, zonder account. Kies op het Overzicht onder *Tariefbron* je land (zone) en je leverancier.
- **Batterijkalibratie.** Een batterij die 14 dagen niet vol is geweest, wordt één keer tot 100 % geladen in de goedkoopste nachturen, zodat zijn laadtoestand klopt. Gaat vanzelf; je krijgt een melding.
- **Negatieve prijzen.** De *prijsbewaking* kan je zonnestroom opslaan in plaats van te betalen om hem terug te leveren. Staat standaard uit; zet hem aan onder *Instellingen prijsbewaking*.
- **Elektrische auto.** Stel op het tabblad Instellingen de *EV-stoptrigger* in, zodat de batterijen zich niet in je auto leegladen.
- **Capaciteitstarief (België).** Op het tabblad *Fasebewaking* kun je begrenzen wat je van het net haalt, en die grens de *maandpiek laten volgen* zodra die piek toch al op je factuur staat.
- **Besparing.** Het tabblad *Besparing* vergelijkt je energierekening met en zonder batterijen. Vaste kosten tellen niet mee, want die zijn in beide gevallen gelijk.
- **Zendure, Anker Solix, Sessy, Hoymiles.** Kies de batterij met naam in de lijst (HomePower, geen package nodig). Of gebruik het kant-en-klare package in `examples/batteries/`: kopieer het, vul het adres in zoals de eerste regels uitleggen, en kies type *Generic*. Nog niet op echte batterijen getest, dus probeer het eerst zoals de README daar beschrijft.
- **Andere merken.** Elke andere batterij kan meedoen als *Generic*: je geeft HBC+ vijf sensors (vermogen, laadniveau, capaciteit, max. laad- en ontlaadvermogen) en één script dat de batterij instelt. In `hbc_config.yaml` staat een kant-en-klaar voorbeeld (optie D). Een batterij die HBC+ niet mag sturen, kan meedoen als *Measure only*. Zie [Nieuw in HBC+ v2.0](gebruikershandleiding.nl.md#nieuw-in-hbc-v20).

---

## 7. Gaat er iets mis?

| Je ziet | Doe dit |
| --- | --- |
| *HBC+ stuurt de batterijen niet aan* | Controleer of Node-RED draait en of je P1-meter nog waarden stuurt. De batterijen zijn voor de veiligheid terug op hun eigen firmware |
| *HBC+ heeft een probleem gelogd* | Tik erop: je ziet wat er misging en, bij bekende problemen, hoe je het oplost |
| *Geen energieprijzen* | Kijk op het Overzicht bij *Tariefbron*; met Grid Clock vertelt het vak waarom |
| Tikken op een grijze ⓘ-regel doet niets | browser_mod ontbreekt: installeer hem, herstart, voeg de integratie *Browser Mod* toe, herlaad de browser |
| Onder *Softwareversies* staat *… te controleren* | Een deel van HBC+ is van een andere versie: kopieer alle bestanden van dezelfde release opnieuw |
| Er komt geen testmelding | Controleer de naam onder *Meldingsdoelen*: die moet precies je notify-actie of notify-entiteit zijn |

Kom je er niet uit? Open **Logging** (onder *Instellingen*, *Geavanceerd*) en druk op *Live* om te zien wat HBC+ beslist, of kijk in [Problemen oplossen](gebruikershandleiding.nl.md#problemen-oplossen). Vragen of fouten: [maak een issue aan](https://github.com/CodeRubbere/HASS-HBC-Plus/issues).

---

## 8. Bijwerken naar een nieuwe versie

1. Maak een back-up (stap 2).
2. Vervang de map `packages/hbc_plus/` in zijn geheel door de nieuwe. **Houd je `hbc_config.yaml`.** Controleer de configuratie en herstart.
3. Verwijder in Node-RED elk tabblad waarvan de naam begint met *HBC+*, importeer `hbc-plus-all-flows.json` opnieuw en druk op Deploy.
4. Plak de nieuwe `dashboards/hbc_plus.nl.yaml` in de ruwe configuratie-editor.

Je instellingen blijven bewaard. In de release notes staat wat er nieuw is en of er iets extra's nodig is. Komt er een nieuwe versie uit, dan meldt het Overzicht dat. Een blauwe regel onder *Status & bediening* meldt ook wanneer een Marketplace-onderdeel, de app Mosquitto broker of Node-RED, of Batterijplan of HELIOS een nieuwere versie heeft; werk die bij onder *Instellingen → Updates* of in de Marketplace.

**Kom je van v1.3?** v2.0 is een grote stap: helpers kregen nieuwe namen en de batterijen heten nu B1–B6 (was M1–M6). Zet HBC+ eerst op *Full stop*. Na de herstart toont HBC+ een *proefrun van de migratie* als melding: controleer die, draai dan *HBC+ v2.0 migration* met *apply* aan, en vervang pas daarna de flows en het dashboard. Stap voor stap: [Bijwerken vanaf v1.3](gebruikershandleiding.nl.md#bijwerken-vanaf-v13).

Alle details: [HBC+ bijwerken](gebruikershandleiding.nl.md#hbc-bijwerken).

---

## 9. Woorden die je tegenkomt

| Woord | Betekent |
| --- | --- |
| **Fase (L1, L2, L3)** | De meeste huizen hebben drie "lijnen" stroom, elk met een eigen zekering |
| **Fasebewaking** | Het deel van HBC+ dat elke fase onder zijn zekering houdt |
| **B1 … B6** | De zes batterijslots. Elk heeft een *batterijtype*: Marstek, een batterij met naam (HomePower), Generic, Measure only of Not used |
| **Firmware control** | De batterij stuurt zichzelf (heette *Marstek control*); *Full control* betekent dat HBC+ stuurt |
| **Monitor / Enforce** | De fasebewaking kijkt alleen / grijpt echt in |
| **Strategie** | Wat de batterijen doen: Self-consumption, Charge, Sell, … |
| **Goedkoop / duur kwartier** | Een blok van 15 minuten dat HBC+ als goedkoop of duur heeft gemarkeerd |
| **Minimaal prijsverschil** | Hoeveel goedkoper de goedkope prijs moet zijn dan de dure, voordat inkopen en later gebruiken loont |
| **SoC** | State of charge: hoe vol een batterij is, in %. Bij zijn instellingen bedoelt HBC+ de *netto SoC*, het bruikbare deel (zoals netto loon: na aftrek van de reserve): 0 % als de batterij bij de reserve komt die hij houdt (zijn ontlaadgrens, bijvoorbeeld 11 %), 100 % bij zijn laadgrens. Onder de ontlaadgrens zie je een negatief %. Dat bedoelen *Charge until SoC* en *Sell until SoC*. De batterijkaarten op het Overzicht tonen de *bruto SoC*, zoals de batterij hem zelf meldt; tik op de badge *Bruto SoC* naast *Batterijwaarden* voor de netto SoC |
| **PID** | De rekenmethode die soepel naar 0 W regelt; laat hem op *Safe* |
| **P1-meter** | De datapoort van je slimme meter; de sensor die HBC+ leest |
| **Node-RED-tabblad** | Eén flow in Node-RED; HBC+ heeft er 16 |
