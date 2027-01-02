# Changelog

Alle noemenswaardige wijzigingen in HBC+ (Home Battery Control Plus). De gebruikershandleiding heeft de details:
*Nieuw in …* en *Bijwerken vanaf …* per versie ([Nederlands](docs/gebruikershandleiding.nl.md),
[English](docs/user-guide.en.md)). Engelse versie: [CHANGELOG.md](CHANGELOG.md).

## [1.4.2] – gepland (nog geen datum)

Een kleine release: het dashboard, de flows, `hbc_battery.yaml` (alleen de tabbladnamen), `hbc_control.yaml` en `hbc_prices.yaml`
veranderen.

### Toegevoegd
- **Energieoverzicht** — een nieuwe weergave met drie grafieken, die je opent met een tegel onder *Instellingen & details*. Boven de
  nullijn: afname, batterijen ontladen en zon. Eronder: teruglevering en batterijen laden. Thuisverbruik is paars. De totalen in kWh
  staan boven en onder elke grafiek, en laten zien hoeveel van je zonnestroom het huis direct gebruikte en hoeveel naar het net ging.
  - *Vermogen op een dag, in W*: per 5 minuten, voor vandaag of een dag die je kiest met de pijlen of de kalender (daarvoor is
    apexcharts-card 3.0 of nieuwer nodig). Dagen ouder dan ongeveer 10 dagen tonen het gemiddelde per uur.
  - *Laatste 30 dagen, kWh per dag* en *Laatste 12 maanden, kWh per maand*: één staaf per dag of per maand.
  - De weergave leest de statistieken die Home Assistant al bijhoudt, dus ook eerdere dagen staan erin, tot de eerste dag die HBC+
    heeft gemeten.
- **Uurprijzen** — een schakelaar onder *Tariefbron* (*Details*) voor leveranciers die per uur afrekenen. Elk kwartier krijgt de
  gemiddelde prijs van zijn uur, zodat Price niet meer kiest op verschillen die je niet betaalt. Alleen met Grid Clock.
- **Eigen vergoedingen** — vul zelf de inkoopvergoeding (incl. btw), terugleverkosten en terugleverbonus van je contract in, in
  plaats van die van Grid Clock. Btw en energiebelasting komen uit de feed. Beide schakelaars staan standaard uit.
- **Links naar de release notes en de changelog** — *Release notes v1.4* en *Changelog v1.4.2* in *Info en handleidingen* op het
  Overzicht, onder *Gebruikershandleiding* en *HBC+ voor beginners*.
- **Link naar de app HBC+ Installer** — de melding dat er een nieuwe HBC+-versie is, linkt naar de app *HBC+ Installer*, als die app
  is geïnstalleerd.

### Gewijzigd
- **Ontladen tot 0 %** — *Stoppen met ontladen bij* (weergave Batterijen, per batterij) gaat nu van 0 tot 80 % in plaats van vanaf
  11 %, voor batterijen die je helemaal mag gebruiken. Voor Marstek blijft het advies 11 %. Je instelling verandert niet door de
  update, en een nieuwe installatie begint nog steeds op 11 %. Had je het minimum in `hbc_control.yaml` zelf verlaagd? Dan gaat een
  waarde onder 11 % bij de eerste start één keer terug naar 11 %: stel hem opnieuw in op het dashboard.
- **Waarschuwing bij een lage ontlaadgrens** — staat *Stoppen met ontladen bij* onder 11 %, dan waarschuwt de weergave Batterijen onder
  de instellingen van die batterij dat ontladen onder de 10 % de batterij kan beschadigen of de levensduur kan verkorten. Je
  instelling blijft zoals je die koos.

### Opgelost
- **Links in meldingen en kaarten werken weer** — *Open Node-RED log*, *Open Fasebewaking*, *Open Installatie* en *Instellingen
  prijsbewaking* op het dashboard deden niets: Home Assistant haalde het adres weg. Ze openen nu de juiste weergave.
- **Geen HELIOS-waarschuwing vlak na een herstart** — HELIOS berekent zijn eerste plan kort nadat Home Assistant is gestart. Tot die
  tijd draait HBC+ nog steeds *Full stop*, maar de waarschuwing *HELIOS has no plan* komt pas als er na 3 minuten nog geen plan is.

## [1.4.1] – 31 december 2026

### Toegevoegd
- **Link naar *HBC+ voor beginners*** — in *Info en handleidingen* op het Overzicht, onder *Gebruikershandleiding*. De handleidingen
  *voor dummies* heten nu *HBC+ voor beginners* / *HBC+ for beginners*.

### Opgelost
- **Charge slingerde rond het laaddoel** — met *Daarna overschakelen naar* op *Self-consumption* of *Zero import* bleven de batterijen
  rond het doel wisselen tussen laden en ontladen, tot de Oscillation Guard ingreep. Charge stopt nog steeds op het doel, maar begint
  pas opnieuw als de bruikbare energie van alle batterijen samen 3 % van hun maximum onder het doel zit. Een nieuw laadblok, een ander
  doel of een doel dat je verhoogt laadt weer tot het volle doel. Bij *solar forecast* telt een hoger doel pas als de batterijen er meer
  dan die marge onder zitten.
- **Rustiger na een time-out** — geeft een strategie niet binnen 1 seconde antwoord, dan draait de regellus 30 seconden lang hooguit eens
  per 3 seconden, zoals bij hoge belasting. Eerst merkte de begrenzer een time-out niet op.
- **Valse meldingen bij een nieuwe installatie** — de installatiecontrole meldde *missing input_text.hbc_strategy_arbiter* zolang je nog
  niet van strategie was gewisseld, en juist niet als de helper echt ontbrak. Buiten *Full control* is een ontbrekende heartbeat nu een
  waarschuwing (*not checked yet*) in plaats van een fout, en *Softwareversies* zegt alleen nog dat Node-RED niet draait als ook
  `sensor.hbc_health` geen waarde heeft.
- **Duidelijkere logboekregel van *HBC health*** — er staat nu *in the 10 minutes before this entry* (in de 10 minuten vóór deze regel) in
  plaats van *in the last 10 minutes*. De regel wordt één keer geschreven, als de status verandert, waardoor een oudere regel op een
  actueel probleem leek.

## [1.4.0] – 30 december 2026

Een minor release: elk onderdeel krijgt het nieuwe versienummer.

### Toegevoegd
- **De Node-RED-tabbladen bijwerken met een knop** — *Controleer Node-RED-tabbladen*, *Werk Node-RED-tabbladen bij* en *Zet de vorige
  tabbladen terug* op de weergave *Installatie*. Het bijwerken maakt een back-up, vervangt elk HBC+-tabblad in één keer, verwijdert
  dubbele kopieën, controleert of de nieuwe tabbladen werken en zet anders de vorige terug. Het verwijdert ook de
  tabbladen van de oorspronkelijke HBC (CodeBob), dus het kan het Node-RED-deel van een overstap doen. Andere tabbladen, de servernode,
  wachtwoorden en de omgevingsvariabelen van de HBC+-tabbladen blijven. Alleen met de Node-RED-app in Home Assistant. Nieuw:
  `hbc_update_flows.py` en een kopie van `hbc-plus-all-flows.json` in `packages/hbc_plus/`; scripts `hbc_flows_check`,
  `hbc_flows_update` en `hbc_flows_restore`, `shell_command.hbc_flows` en twee sensors in `hbc_control.yaml`. De tips van *HBC+ health*
  noemen de knop.
- **De weergave Installatie toont de volgende stap van een update** — nieuwe packagebestanden staan in de map maar zijn nog niet geladen
  (met een knop *Herstart Home Assistant*), de packages zijn geladen en de Node-RED-flows zijn aan de beurt, of alles is actueel.
  Nieuw: `sensor.hbc_package_files` en `binary_sensor.hbc_restart_needed` in `hbc_control.yaml`.
- **Price: *Extra kwartieren toevoegen indien nodig*** — met deze schakelaar aan laadt Price ook in gewone kwartieren die tussen goedkope
  vallen, als de goedkope kwartieren de batterijen binnen de afnamegrens niet vol krijgen. De prijs beslist: hoogstens
  1 ct/kWh boven de goedkope kwartieren eromheen, hoe lang het gat ook is, eerst de goedkoopste en niet meer dan nodig. Goedkope kwartieren vallen
  nooit weg. Standaard uit. Nieuw: `input_boolean.house_battery_dynamic_add_regular` in `hbc_control.yaml`, stap 3c in
  *Determine price strategy*, attribuut `regular_added` op `sensor.hbc_energy_prices_data` en een regel in het statusvak van *Price*.
- **Price: *Energie bewaren voor dure uren*** — met deze schakelaar aan leveren de batterijen niet aan het huis zolang HBC+ de opgeslagen
  energie verwacht nodig te hebben in kwartieren die minstens 1 ct/kWh meer kosten, en *Sell* verkoopt alleen wat er overblijft.
  Gebruikt het geleerde verbruiksprofiel. Standaard uit. Nieuw: `input_boolean.house_battery_dynamic_save_energy` in
  `hbc_control.yaml`, stap 3d in *Determine price strategy*, attribuut `save_energy` op `sensor.hbc_energy_prices_data` en een
  regel in het statusvak van *Price*. *Volgend kwartier* op het Overzicht volgt mee (`hbc_dashboard.yaml`).
- **Charge en Sell: *Stoppen als het doel is bereikt*** — is het doel bereikt, dan wordt de strategie erna je eigen keuze, dus Charge of
  Sell begint niet opnieuw als de batterijen onder of boven het doel komen. Standaard uit, alleen bij control mode *Manual*. HBC+
  wacht tot het doel 30 seconden bereikt is met gegevens van elke batterij. Nieuw:
  `input_boolean.house_battery_strategy_charge_stop_at_goal` en `…_sell_stop_at_goal` en automatisering
  `hbc_goal_reached_stop` in `hbc_control.yaml`, HA-event `hbc_goal_reached` uit de flows van Charge en Sell.
- **Gemiddelde prijs van de energie in de batterijen** — de subweergave *Besparing* toont wat een opgeslagen kWh je heeft gekost, inclusief
  verliezen, en hoeveel van de opgeslagen energie zon is: de regel *In de batterijen* in de eerste kaart. *Resterende batterij-energie*
  op het Overzicht toont de prijs ook (`hbc_control.yaml`). Energie van het net telt
  tegen de inkoopprijs, zon tegen 0 ct. Elke keer laden verandert de prijs, ontladen niet. Alleen met *Tariefbron* Grid
  Clock. Nieuw: `sensor.hbc_battery_energy_price` en `sensor.hbc_battery_solar_energy` in `hbc_savings.yaml`; alleen
  informatie, HBC+ stuurt er niet op.
- **Waarschuwing bij dubbele Node-RED-tabbladen** — *HBC+ health* noemt elk HBC+-tabblad dat meer dan één keer in Node-RED staat en
  zegt hoe je het oplost, ook op de weergave *Installatie*. Een tweede kopie legt de aansturing stil. Nieuw attribuut `duplicate_tabs` op `sensor.hbc_health`.
- **Eigen automaat per batterij** — voor twee of meer batterijen op één fase die elk een eigen automaat hebben. Met de schakelaar aan
  telt de batterij niet meer mee op *Batterijgroep* maar krijgt ze een eigen limiet in *Waarde automaat* (W; 0 = de waarde van
  *Batterijgroep*). De hoofdzekering telt nog steeds alle batterijen plus het huis. Standaard uit. Kies *Shared headroom* om de
  batterijen tegelijk te laten draaien. Nieuw: `input_boolean.marstek_m1_separate_breaker` … `m6`, `input_number.marstek_m1_breaker_w` … `m6`
  en `sensor.hbc_phase_l1_circuit_power` … `l3` in `hbc_battery.yaml`; de flows Start, Charge, Sell, Self-consumption en Phase monitor
  veranderen mee.

### Gewijzigd
- **Installatiecontrole: geen waarschuwing bij een eenfasige aansluiting** — *P1 power per phase* is nu OK als de sensoren van fase 2 en 3
  niet bestaan, L1 gelijk is aan het totaal en elke batterij op *L1* of *Own circuit* staat. In andere gevallen blijft de waarschuwing en
  zegt ze wat je kunt doen, want bij een driefasige aansluiting kan de fasebewaking een fase zonder sensor niet beschermen. *Fasen
  meten* zegt dan *1-fase-aansluiting* in plaats van *Niet gemeten* (`hbc_battery.yaml` en het dashboard).
- **Price: uitleg bij *Kies strategie* gebruikt de namen uit de keuzelijst** — *Charge PV* is wat elders op het dashboard *Solar only*
  heet, en de uitleg zegt nu per strategie wat er met zonne-overschot gebeurt.
- **Dashboard: één Overzicht in plaats van zeven tabbladen** — *Batterijen*, *Fasebewaking*, *Peak shaving*, *Besparing*, *Tarief & prijsbewaking*,
  *Koppelingen*, *PID-regeling*, *Node-RED log* en *Installatie* zijn subweergaven. Je opent ze met drie rijen tegels onder
  *Instellingen & details* op het Overzicht, en elke tegel toont een status, zoals de SoC, de modus van de fasebewaking of de besparing van
  deze maand. De pijl terug brengt je naar waar je was. De adressen van de bestaande weergaven blijven gelijk, dus links blijven werken.
- **Dashboard: tegeliconen tonen de status in kleur** — *Batterijen* naar laadniveau (groen vanaf 70 %, geel vanaf 30 %, daaronder rood),
  *Besparing* groen als het bedrag positief is en rood als het negatief is, *Fasebewaking* en *Tariefbron* (de prijsbewaking) geel op *Monitor* en groen op
  *Enforce* of *On*, *Peak shaving* groen als er een grens aan staat, *PID-regeling* groen zolang de PID draait, *Node-RED log* groen als het ok is, geel bij
  waarschuwingen en rood bij fouten of *draait niet*, *Installatie* groen als alles klaar en ok is, geel bij waarschuwingen en rood bij fouten.
- **Dashboard: nieuwe en hernoemde weergaven** — *Peak shaving* hoorde bij *Fasebewaking*. *Installatie* (installatiestappen,
  installatiecontrole, softwareversies) en *Koppelingen* (EV-stoptrigger, MQTT-aanvragen, meldingen) hoorden bij *Instellingen*. Wat er van
  *Instellingen* overbleef heet nu *Tarief & prijsbewaking*, en *Logging* heet nu *Node-RED log*.
- **Dashboard: verplaatste onderdelen** — *Batterijrendement*, met het voorgestelde *Minimaal prijsverschil* en *Slijtagekosten*, ging van
  *Besparing* naar *Batterijen*. *Fasetest batterijen* ging van *Batterijen* naar *Fasebewaking*; de meldingen die ernaar verwijzen
  (`hbc_battery.yaml`) zijn aangepast. *Nu kalibreren* staat nu onder *Instellingen batterijkalibratie*.
- **Dashboard: tariefbron op de weergave *Tarief & prijsbewaking*** — de sectie *Tariefbron* staat niet meer op het Overzicht maar in de 1e
  kolom van de weergave *Tarief & prijsbewaking*, met de instellingen van de prijsbewaking ernaast. Ze is nu ook te zien in *Dashboard mode*.
  De tegel op het Overzicht die de weergave opent, heet *Tariefbron* en toont de gekozen bron; de kleur van het icoon volgt de
  prijsbewaking.
- **Dashboard: externe controller naast *Control mode*** — met control mode *External* staat de gekozen controller (*HELIOS* of
  *Batterijplan*) rechts van de kop *Control mode*.
- **Dashboard: actieve strategie naast *Strategie*** — bij *Full control* staat de strategie die nu draait rechts van de kop
  *Strategie*, met dezelfde naam als de badge *Strategie* bovenaan.
- **Batterijrendement: eenvoudiger onderdeel** — één statusvak en één kaart. De tabel per batterij is weg: de kaart van elke batterij
  toont haar rendement met de energie erin en eruit, en het statusvak toont het totaal en legt een ⚠️ uit. *Voorgesteld minimaal
  prijsverschil* met *Overnemen* verschijnt alleen als het voorstel afwijkt van je instelling.
- **Node-RED log: fouten en waarschuwingen in een lijst** — de weergave toont die van de laatste 10 minuten, met hoe vaak en wanneer, ook
  zonder *Live*. De tegel op het Overzicht toont hoeveel het er zijn, of *ok*.
- **Tegel Node-RED log zegt *draait niet*** — binnen 2,5 minuut nadat Node-RED stopt. HBC+ stuurt zijn gezondheid nu elke minuut in
  plaats van elke 5, en `sensor.hbc_health` is na 2,5 minuut zonder bericht niet beschikbaar in plaats van na 15. Werk de
  Start-flow en `hbc_control.yaml` samen bij: met een oudere Start-flow zegt de tegel tussendoor *draait niet*.
- **Prijsgrafiek: prijsklasse altijd zichtbaar** — een kwartier waarin terugleveren geld kost heeft een paarse stip onder de
  staaf in plaats van een paarse staaf, zodat je ziet of het goedkoop, gewoon of duur is. Extra kwartieren zijn lichtgroen.
- **Prijsgrafiek: terugleverprijs zichtbaar buiten de staven** — waar achter de terugleverlijn geen staaf staat (onder 0 ct of boven de
  inkoopprijs), heeft ze de tekstkleur van je thema, dus wit op een donker thema. Eerst was ze overal zwart. Over de staven blijft ze zwart.
- **Volgend kwartier toont de prijs** — onder Price geeft de tegel na de prijsklasse de koopprijs van dat kwartier, bijvoorbeeld
  *normale prijs (23.4 ct/kWh)*. Bij een strategie die je zelf kiest (Manual) staat er *ongewijzigd (23.4 ct/kWh)*
  (`hbc_dashboard.yaml`).
- **Overzicht: *Charge gebruiken* en *Sell gebruiken*** — een inforegel onder beide koppen opent een popup met elke instelling, het
  vermogen en een voorbeeld, net als *Charge Deadline gebruiken*.
- **Overzicht: *Strategieën* begint met de strategie zelf** — met Dashboard mode uit zijn de kop *Strategieën* en *Strategieën gebruiken*
  verborgen; in Dashboard mode staan ze er nog.
- **Duidelijkere namen voor knoppen en regels** — *Toon details onboarding*, *Toon details softwareversies* en *Toon details installatie* op
  *Installatie*, *Toon details fasen* onder *Fasetest batterijen*; elke knop wordt *Verberg …* zolang hij open is. De
  ingeklapte regels voor kalibratie en verbruiksvoorspelling tonen alleen hun naam; tik op een
  regel voor de waarden.
- **Alle badges zichtbaar op de subweergaven** — de rij badges loopt door op een tweede regel in plaats van voorbij de rechterrand te
  schuiven. *PID-regeling* en *Node-RED log* hebben dezelfde badges als de andere weergaven.
- **Info en handleidingen zonder de link *Logging*** — de tegel *Node-RED log* opent die weergave.
- **Info en handleidingen: *Probleem melden* en *Nieuwe functie voorstellen*** — onder *Problemen oplossen*, openen de formulieren op GitHub. Het formulier voor problemen is nieuw; beide formulieren zijn in het Engels en Nederlands.
  Het getal tussen haakjes is hoeveel er openstaan op GitHub, opgevraagd bij het opstarten en elke 6 uur; zonder antwoord staat er geen
  getal. Klik op het getal om die lijst op GitHub te openen. Nieuw: `sensor.hbc_open_problem_reports` en `sensor.hbc_open_feature_requests` in `hbc_control.yaml`.
- **Info en handleidingen: Ko-fi-knop in de stijl van de GitHub-sterren** — dezelfde kleine knop in plaats van de grote groene,
  met het aantal supporters ernaast (`assets/ko-fi.json` op GitHub, met de hand bijgewerkt).
  Supporters die dat goed vinden, staan met hun naam onder de knop. Nieuw: `sensor.hbc_supporters` in `hbc_control.yaml`.
- **Dashboardlinks** — de links tussen weergaven blijven in het dashboard waarin je bent, dus de URL hoeft niet meer
  `home-battery-control-plus` te zijn.
- **UI eXtension vervangt card-mod** — de opmaak van het dashboard komt nu van UI eXtension (UIX), dat vóór de kaarten laadt.
  Met card-mod miste het dashboard soms zijn kleuren en kaders, met een lege ronde badge naast de klok, tot je een ander
  dashboard opende. Het dashboard houdt zijn `card_mod:`-sleutels, die UI eXtension ook leest, dus card-mod werkt nog.
  `sensor.hbc_marketplace` accepteert allebei; *Softwareversies* raadt UI eXtension aan als het card-mod vindt. De stappen
  staan in de installatiehandleiding.
- **Salderen verwijderd uit HBC+** — de teksten noemen het niet meer en de verwerking van de Grid Clock-feed heeft er geen regel meer voor.
  HBC+ gebruikt de terugleverprijs van de feed zoals hij is. In België komen de kosten van je *Netbeheerder* daardoor alleen bij de
  inkoopprijs: eerst kwamen ze bij de marktprijs zonder leverancier ook bij de terugleverprijs. Een leverancier zonder terugleverprijs
  toont er nu geen; Price en *Besparing* rekenen dan met de inkoopprijs, net als bij andere bronnen. In Nederland veranderen de prijzen niet.
- **Meldingen over overbelasting noemen de automaat** — de melding dat de batterijgroep overbelast is, toont per fase het vermogen en de
  limiet van de automaat die erboven zit, en *Gedeelde fase zonder bescherming* kijkt ook naar de hoofdzekering en de eigen automaat van een batterij.
- **Documentatie** — alle handleidingen beschrijven v1.4. Nieuw in de installatiehandleiding: de flows installeren met de knop of met de
  hand, waarbij het dashboard nu bij elke update vóór de flows komt, en *Van card-mod naar UI eXtension*, met hoe je
  controleert op een regel `extra_module_url`, en wat je doet als het dashboard geen kleuren of kaders toont. De gebruikershandleiding
  zegt welke instellingen van HBC+ Batterijplan vanaf 2.0 kan wijzigen.

### Opgelost
- **Waarschuwing bij verlopen prijzen** — stopte Node-RED, dan bleef de tariefkaart groen met de prijzen van gisteren en een lege
  grafiek. `binary_sensor.hbc_price_data_missing` (`hbc_control.yaml`) gaat nu ook aan als de laatste prijs voorbij is, met `status`
  *expired*; de tariefkaart, de waarschuwing op het Overzicht en de melding na 30 minuten zeggen dan dat je Node-RED moet controleren.
- **Statusvak van de prijsbewaking** — *Volgende negatieve prijs* zei altijd *geen in de prijslijst*. Het vak zegt nu ook wanneer er
  nog geen prijzen zijn, en waarom de prijsbewaking op *On* niet ingrijpt.
- **Een herstart van Home Assistant telt niet meer als fouten** — *Connection lost*, en een entiteit die niet gevonden wordt terwijl er
  geen verbinding is, gelden als andere korte onderbrekingen: pas een waarschuwing als de verbinding 3 minuten wegblijft.
- **Versiecontrole van het dashboard** — *Softwareversies* leidt de release om mee te vergelijken nu af uit de eigen versie van het
  dashboard in plaats van uit een los getal, en zegt dus alleen dat het dashboard niet past als de versies echt verschillen.

## [1.3.2] – 24 december 2026

Gewijzigde onderdelen: de Node-RED-flows, `hbc_battery.yaml`, `hbc_control.yaml`, `hbc_dashboard.yaml`,
`hbc_deadline_charge.yaml`, `hbc_savings.yaml` en het dashboard (EN/NL). Alleen `hbc_prices.yaml` blijft 1.3.1.

### Toegevoegd
- **P1-bewaking** — zonder P1-gegevens gedurende 30 seconden, of met een netvermogen dat 2 minuten lang helemaal niet
  verandert, zet HBC+ nu elke batterij stil en toont *Health* *No P1 data*. Voorheen hielden de batterijen tot ongeveer
  6 minuten hun laatste opdracht, zonder fasebewaking. Blijft P1 5 minuten weg, dan geeft Home Assistant de batterijen
  terug aan hun firmware, zoals voorheen. Nieuwe nodes *every 10 s* en *P1 watchdog* op het Start-tabblad.
- **Overbelastingsalarm per fase** — nieuw: `binary_sensor.hbc_phase_l1_battery_overload` … `l3` in `hbc_battery.yaml`:
  aan als de batterijen die fase 10 s overbelasten.
- **Melding: Gedeelde fase zonder bescherming** — een oranje regel onder *Status & bediening* en een regel *Shared phase* in de
  installatiecontrole, als twee of meer batterijen op één fase samen boven de batterijgroep-limiet kunnen komen en de
  fasebewaking niet op *Enforce* staat (nieuw `binary_sensor.hbc_phase_unprotected`).
- **Installatiecontrole: Time zone** — een waarschuwing als Node-RED in een andere tijdzone draait dan Home Assistant (in Docker
  vaak UTC). Price koos dan zijn goedkope uren op de verkeerde dag en tijd. De installatiehandleiding zegt hoe je het instelt.
- **Rendement per batterij** — een tabel op de view *Besparing* (ingeklapt onder *Batterijdetails*) en een regel op de kaart van elke batterij, met ⚠️ bij een batterij die
  5 punten of meer onder de andere zit. De eerste waarde komt na 6 dagen. Alleen informatie. Nieuw: `sensor.hbc_mN_round_trip_efficiency`,
  `sensor.hbc_mN_charge_energy` en `sensor.hbc_mN_discharge_energy`.
- **Meldingsdoelen: notify-entiteiten werken ook** — Home Assistant (2026.5 en nieuwer) geeft elke telefoon en tablet met de
  Companion-app een notify-entiteit (`notify.mijn_telefoon`) naast de notify-actie (`notify.mobile_app_mijn_telefoon`).
  *Meldingsdoelen* accepteert nu allebei; de entiteit gaf de reparatie *onbekende actie* en geen melding. Gewijzigd:
  `script.hbc_notify` en `script.hbc_notify_send` in `hbc_control.yaml`.
- **Info en handleidingen: link naar Problemen oplossen** — boven *Logging*, direct naar dat deel van de gebruikershandleiding.
- **Badge Info en handleidingen** — naast *Strategieën*: is hij gemarkeerd, dan staat het blok *Info en handleidingen* in de derde
  kolom, onder *Batterijen*, *Prijzen* of *Strategieën*, of los als alle drie dicht zijn. Standaard uit: na elke herstart en bij het
  aanzetten van *Dashboard mode*. Nieuw: `input_boolean.hbc_show_info` in `hbc_dashboard.yaml`.

### Gewijzigd
- **Strategie-aanvragen via MQTT staan standaard uit** — nieuwe schakelaar *MQTT-aanvragen toestaan* op de view *Instellingen*
  (`input_boolean.hbc_allow_mqtt_requests`). **Gebruik je ze (`hbc/arbiter/request`)? Zet hem dan aan na de update.** Zolang hij
  uit staat, weigert HBC+ elke aanvraag via MQTT, met een antwoord op `hbc/arbiter/result`. Aanvragen vanuit Home Assistant
  zelf blijven werken.
- **Price: één naam voor de strategiekeuze** — *Standaard* (gewone periode) en *Ik wil gebruiken* (goedkope en dure periodes)
  heten nu *Kies strategie*. Alleen de naam.
- **View Batterijen: duidelijkere instellingenregels** — elke batterij en de kalibratie hebben nu één ingeklapte regel met een eigen
  naam (*Instellingen Marstek M1*, *Instellingen batterijkalibratie*); tik op de regel om hem te openen.
- **Legenda bij de grafieken: dezelfde iconen als de prijsmarkeringen** — de legenda van de grafieken van HBC+, HELIOS en
  Batterijplan gebruikt nu de iconen van de tabel *Prijsmarkeringen*, even groot: bolletjes voor HBC+, vierkantjes voor HELIOS en
  Batterijplan, op één lijn met de tekst. *Terugleverprijs* staat niet meer in de legenda van HBC+; de regel eronder noemt de lijn
  al. Alleen weergave.
- **Nederlandse teksten in gewonere taal** — labels en uitleg op het Nederlandse dashboard, en de termen in de Nederlandse
  handleidingen. Onder meer *Minimum spread* heet nu *Minimaal prijsverschil*, *Netzekering per fase* *Hoofdzekering per fase*,
  *Venster vanaf* *Laden vanaf* en *Netvermogensgrens afname* *Maximale afname*. De meldingen van de fasebewaking en de tijdsduur
  in foutmeldingen zijn nu ook Nederlands. De knoppen (*Self-consumption*, *Charge*, *Price* …) blijven Engels. Beide dashboards
  noemen nu negen installatiestappen in plaats van zes. Alleen tekst.
- **GitHub-workflow** — alleen de release-job mag schrijven, en de acties staan vast op een commit. `tools/check-docs.py`
  controleert ook de versie in de titel en inleiding van de handleidingen.

### Opgelost
- **Rendement en besparing gebruikten het DC-vermogen van de batterijen** — de verliezen van de omvormer ontbraken: het rendement stond
  een paar procent te hoog en de voorgestelde *Minimum spread* te laag. Ze gebruiken nu het AC-vermogen, zoals de handleiding al zei.
  De eerste week na de update schuift het rendement stap voor stap naar de nieuwe waarde. De verbruiksvoorspelling gebruikt dezelfde tellers.
- **Teruglever-peakshaving laadde de batterijen van het net** — met teruglever-peakshaving aan stuurden *Solar only*, *Zero
  import* en *Standby* (ook vanuit Schedule en Price) de netafname op tot de terugleveringsgrens. Ze houden de teruglevering nu eronder.
- **Sell en Charge op vol vermogen negeerden de cutoff van een losse batterij** — een batterij op haar eigen ontlaad- of
  laadcutoff bleef draaien tot alle batterijen samen het doel haalden. Ze stopt nu, en mag weer draaien zodra haar SoC 2 %
  van de cutoff af is. Staat elke batterij op haar cutoff, dan geldt het doel als bereikt. *Set Batteries* weigert ook elk
  setpoint dat een batterij voorbij haar cutoff brengt.
- **Overbelasting terwijl een ander alarm aan stond** — een fase die alleen door het huisverbruik overbelast was, verborg een
  tweede fase die door de batterijen overbelast raakte, zodat *Full stop* niet volgde. Elke fase werkt nu apart, en ook het
  omzetten van de fasebewaking naar *Enforce* tijdens een overbelasting: de fasebewaking krijgt dan 20 seconden om die op te
  lossen voordat *Full stop* volgt.
- **Een batterij die offline was, legde haar gezonde partner stil** — op *Enforce*, als ze een fase delen. De offline batterij
  telt op de batterijgroep nu mee op haar volle vermogen, en de partner krijgt wat er over is (980 W bij een batterij van
  2500 W en een groep van 16 A).
- **Voorrangsbatterij boven het aantal batterijen** — bijvoorbeeld M5 bij twee batterijen legde de regellus stil. HBC+
  gebruikt nu M1 en toont een waarschuwing.
- **Een batterij die offline was, liet *Health* op ok staan** — *Battery not driven*, een mislukte faseplanner of
  fasebewaking, een vastzittende schrijfvergrendeling en onleesbare instellingen kwamen alleen in het Node-RED-log. Ze tellen
  nu mee in *Health*, met een tip, zodat het Overzicht ze toont; herhaalde fouten komen ook op je telefoon.
- **De fallback meldde elke batterij als overgedragen** — als HBC+ stopt, leest Home Assistant nu terug wat elke batterij deed,
  probeert het nog één keer, en zegt welke batterij *NOT CONFIRMED* is, met de waarschijnlijke oorzaak (P1-meter, een
  HBC+-fout, Node-RED).
- **EV-stop werkte alleen met een sensor die *on* zegt** — *charging*, *true*, *1* en dergelijke tellen nu ook. Valt de sensor
  even weg, dan blijft de trigger 5 minuten aan. Een status die HBC+ niet kent, geeft een waarschuwing op de view Instellingen
  en in de installatiecontrole.
- **De fasebewaking sloeg een tick over vlak bij het netdoel** — binnen 15 W van het doel geeft de strategie geen nieuwe
  setpoints, en de fasebewaking keek dan ook niet. Op *Enforce* controleert ze nu de laatste setpoints en verlaagt ze als een
  fase geen ruimte meer heeft.
- **Late antwoorden telden mee voor de verkeerde schrijfronde** — een traag antwoord van een afgebroken ronde kon de volgende te
  vroeg afronden.
- **Onmogelijke Grid Clock-prijzen werden geaccepteerd** — een prijs onder -200 of boven 500 ct/kWh beëindigt de prijslijst nu
  daar, met een waarschuwing. Met de prijsbewaking aan kon een foute negatieve prijs het laden starten.
- **Laadcutoffs konden op 100 % blijven staan** — als Home Assistant herstartte terwijl een batterijkalibratie startte. De
  bewaarde instellingen worden nu 2 minuten na de herstart teruggezet, en een nieuwe kalibratie overschrijft ze nooit.
- ***Health* hield zijn laatste waarde nadat Node-RED stopte** — hij is nu niet beschikbaar als er 15 minuten niets binnenkwam.
- **View Logging: lege *Flow-trace*** — het vak bleef leeg tot *Live* een keer aan was geweest. Het zegt nu wat je moet doen.
- **404-waarschuwing bij elke start** — de versiecontrole vroeg GitHub om `versions.json` voordat de nieuwste versie bekend was.
- **Charge Deadline op de dag dat de klok verspringt** — bij Price schoven de goedkope uren op die twee dagen per jaar een uur
  op: in maart werd het laatste goedkope uur gemist, in oktober konden ze allemaal wegvallen.
- **Huidige prijs nadat Node-RED stopte** — `sensor.hbc_energy_price_now` hield de laatste prijs vast. De sensor volgt nu de klok
  door de prijslijst, en is niet beschikbaar als de lijst geen prijs voor nu heeft.
- `sensor.deadline_cheap_blocks_tomorrow` gaf uren met de eenheid minuten. Nu zijn het minuten.
- **Eén fout meldingsdoel hield de andere tegen** — Home Assistant stopt een script bij een actie die niet bestaat: latere doelen
  kregen niets en de installatiecontrole eindigde met een fout. Elk doel krijgt nu een eigen run (nieuw: `script.hbc_notify_send`).
- **Gebruikershandleiding** — de inleiding noemde nog v1.2.

## [1.3.1] – 22 december 2026

Elk onderdeel is 1.3.1: alle zes packagebestanden, de Node-RED-flows en het dashboard (EN/NL).

### Toegevoegd
- **Zelftest: oude HBC-bestanden** — de nieuwe controle *Old HBC files* zoekt in `/config/packages` (ook in submappen)
  naar packagebestanden die van HBC zijn overgebleven: `house_battery_control.yaml` geeft een fout met de melding om het
  te verwijderen, `house_battery_control_config.yaml` een waarschuwing met de melding om het te hernoemen naar
  `hbc_config.yaml`. Nieuw: `shell_command.hbc_find_old_files` (alleen lezen) in `hbc_battery.yaml`.
- **Melding: Zelftest vond fouten / heeft waarschuwingen** — een regel onder *Status & bediening* op het Overzicht als de
  laatste zelftest iets vond om op te lossen: rood bij fouten (zoals *Old HBC files*), oranje bij alleen waarschuwingen;
  tik erop voor de lijst (nieuw `sensor.hbc_self_test_open_errors` en `sensor.hbc_self_test_open_warnings` in
  `hbc_battery.yaml`).
- **Melding: Marketplace-onderdelen niet gevonden** — een oranje regel onder *Status & bediening* op het Overzicht als
  HBC+ een Marketplace-onderdeel dat het nodig heeft niet vindt (Cheapest Energy Hours, card-mod, apexcharts-card,
  fold-entity-row, browser_mod); tik erop om te zien welk (`sensor.hbc_marketplace`, nieuw
  `input_boolean.hbc_show_missing_info` in `hbc_dashboard.yaml`). Vervangt de aparte melding *Cheapest Energy Hours niet
  geïnstalleerd*. Gebruikershandleiding: ook de rode kaarten *Configuratiefout* staan nu bij problemen oplossen.
- **Ko-fi-steunknop** — onder *Info en handleidingen* op het Overzicht, een knop om HBC+ te steunen via Ko-fi. Alleen
  weergave.

### Gewijzigd
- **Overzicht: hoogstens drie kolommen** — was vier. *Batterijen*, *Prijzen* of *Strategieën* (één tegelijk) is de derde
  kolom. Dezelfde kaarten, dezelfde volgorde.
- **View Instellingen: drie kolommen** — *Instellingen prijsbewaking* staat nu boven aan de 3e kolom, boven
  *EV-stoptrigger*; *Meldingen* staat nu in de 2e kolom, onder *Installatiecontrole*.
- **Zelftest gesplitst in twee secties** — *Installatiecontrole* (knop *Installatie controleren*) staat nu op de view
  Instellingen, ook tijdens de onboarding; *Fasetest batterijen* (knop *Fasen meten*, eerder *Volledige test starten*) blijft
  op de view Batterijen en draait nog steeds eerst de installatiecontrole. Elk heeft een eigen uitslag, datum en details
  (nieuw `input_boolean.hbc_show_phase_test_details` in `hbc_dashboard.yaml`). Scripts en flow ongewijzigd.
- **View Instellingen: *Versies* heet nu *Softwareversies*** — alleen de kop; Engels dashboard: *Software versions*.
- **Node-RED-tabbladnamen dragen de volledige versie** — *HBC+ Self-test v1.3.1* in plaats van *… v1.3*, en de
  notities *How this flow works* / *Part of HBC+* ook. `tools/set-version.py` hernoemt de tabbladen (en de tabbladnamen
  in de packages en de huidige docs) nu bij elke flows-bump, ook bij een patch; `tools/check-versions.py` controleert vX.Y.Z.
  Bijwerken: verwijder elk *HBC+*-tabblad en importeer `node-red/hbc-plus-all-flows.json`, zoals altijd.

### Opgelost
- **Zelftest: het faseresultaat blijft na een installatiecontrole** — het vak *Fasetest batterijen* toonde na elke
  installatiecontrole *fasen niet gemeten*, ook als ze eerder wel gemeten waren. Het houdt nu het laatste resultaat, met datum.
- **Zelftest met waarschuwingen telt als gedaan** — de installatiestatus (Overzicht en Instellingen) en stap 9 zochten naar
  `warning`, maar de sensor zegt `warnings`, dus de zelftest bleef een open stap.
- **Zelftest: strategie-opties** — de controle (nu *Strategy options*) test alle v1.3-opties van
  `input_select.house_battery_strategy`, niet alleen *Self-test*, en zegt waarom er een ontbreekt: de oude
  HBC-definitie staat nog naast HBC+ (met de versie die `hbc_control.yaml` meldt), of `hbc_control.yaml` is verouderd.
  Eerder zei hij altijd *copy hbc_control.yaml v1.3*, ook als dat bestand al 1.3.0 was. Gebruikershandleiding
  (controletabel, problemen oplossen) en de stap *Overstappen van HBC* bijgewerkt.

## [1.3.0] – 22 december 2026

Bevat alles uit 1.2.1 en 1.2.2.

### Toegevoegd
- **Bruto SoC op de Overview** — een badge naast *Batterijwaarden* wisselt de batterijkaarten tussen de eigen SoC
  van de batterij (standaard) en netto SoC (nieuw `input_boolean.hbc_show_usable_soc`,
  badgetekst `sensor.hbc_battery_soc_shown`). De velden van de kaarten heten nu *Netto SoC* / *Bruto SoC*,
  *Vermogen*, *Max laden*, *Max ontladen* en *Fase*. Netto SoC per batterij heeft 1 decimaal, net als de bruto SoC.
  Alleen weergave.
- **Kop Strategie & bediening** — onder *Status & bediening* op de Overview; de popup legt uit dat dit deel
  waarschuwingen, fouten en informatie toont, en dat je op een item klikt voor meer details. Alleen weergave.
- **Nieuwere versies van wat HBC+ gebruikt** — een blauwe regel onder *Status & bediening* als een
  Marketplace-onderdeel, de app Mosquitto broker of Node-RED, of Batterijplan of HELIOS een nieuwere versie heeft;
  tik erop voor de lijst (nieuw `sensor.hbc_component_updates`, `input_boolean.hbc_show_update_info`).
- **Kwartierbudget (CAPTAR)** — *Soort grens* *Quarter budget* maakt van de afnamegrens een energiebudget per
  kwartier, zoals het Vlaamse capaciteitstarief rekent: een nieuwe node *CAPTAR quarter budget* in de Start-flow zet
  de afnamegrens die elke strategie leest op wat het kwartier nog mag afnemen. Korte pieken mogen door als het
  kwartier ze kan opvangen; Charge en Charge Deadline gebruiken wat er over is. Gebruikt het kwartiergemiddelde van
  de meter (`sensor.p1_meter_average_demand`) als dat er is. Standaard aan bij Fluvius (Vlaanderen), anders *Instant*
  (zoals voorheen). Instellingen, sensoren en de standaard in `hbc_control.yaml`; badge *Afname 15 min* op elke view.
- **Badge Injectie 15 min** — met teruglever-peakshaving aan toont een badge op elke view, rechts van *Afname 15 min*,
  hoeveel van de terugleverenergie van het kwartier (*Limit power to grid* × 15 minuten) al is teruggeleverd: groen,
  amber als het huidige terugleververmogen het kwartier boven 100 % laat eindigen, rood bij 100 %. Nieuw
  `sensor.hbc_export_quarter_used` en `sensor.hbc_grid_export_quarter` (`hbc_savings.yaml`). Alleen weergave:
  teruglever-peakshaving werkt nog steeds op het momentane vermogen.
- **Nederlands dashboard** — `dashboards/hbc_plus.nl.yaml`: hetzelfde dashboard in het Nederlands (dezelfde views,
  entiteiten en URL). `tools/set-version.py` en `tools/check-versions.py` houden de versienummers gelijk met
  `hbc_plus.yaml`.
- **Besparing** (F1) — nieuwe view *Besparing*: wat je energie kostte met de batterijen vergeleken met zonder, per
  dag, maand en jaar, gesplitst in opgeslagen zonnestroom en laden van het net. In `hbc_savings.yaml`.
- **Gemeten rendement** (F2) — `sensor.hbc_round_trip_efficiency` over 7 dagen en een voorgestelde *Minimum spread*
  die je met één knop overneemt. Optioneel koppelt Price op wat een kWh na verliezen echt oplevert (*Price gebruikt
  gemeten rendement*, standaard uit). De dagelijkse momentopnames overleven een herstart van Home Assistant
  (`sensor.hbc_round_trip_efficiency_snapshots`).
- **Eén meldingsinstelling** (F3) — elke HBC+-melding gaat via `script.hbc_notify`. Stel *Meldingsdoelen* één keer
  in op de view *Instellingen* (met komma's gescheiden; leeg = `notify.notify`), met een knop *Stuur een testmelding*.
  In `hbc_control.yaml`.
- **Batterijkalibratie** (F4) — een batterij die 14 dagen niet vol is geweest, wordt één keer tot 100 % geladen, in
  het goedkoopste blok na middernacht, met Charge Deadline; de laadgrens gaat die nacht naar 100 % en daarna terug.
  Standaard aan (*Auto*). In `hbc_battery.yaml`.
- **Strategie-aanvragen vanuit Home Assistant** (F5) — `script.hbc_strategy_hold` en `script.hbc_strategy_release`
  houden een strategie vast via de Strategy arbiter, met een time-out, zonder Node-RED; ook via MQTT
  (`hbc/arbiter/request`). Actieve holds staan op de Overview (`sensor.hbc_strategy_holds`).
- **Vermogens-setpoint voor Charge en Sell** (F6) — een flow die *Charge* of *Sell* aanroept, kan een totaalvermogen
  meegeven in `msg.power_setpoint = { for, w, by }`; de batterijen draaien dan op dat vermogen in plaats van op hun
  maximum, binnen de faseregels en de netgrens. Voor een HELIOS-flow die het vermogen uitvoert dat Helios plande.
  Zonder setpoint verandert er niets.
- **Versiecheck** (F7) — elk HBC+-tabblad meldt zijn versie en de packages hebben `sensor.hbc_package_version`;
  *HBC+ health* waarschuwt (*HBC+ version mismatch*, attributen `version_ok`, `version_issues` van
  `sensor.hbc_health`) als tabbladen, of flows en packages, van verschillende HBC+-versies zijn, of als er een
  tabblad ontbreekt.
- **Updatecheck** — de Overview toont onder *Status & bediening* *HBC+ vX.Y.Z is available* als GitHub een nieuwere
  HBC+-release heeft dan je packages, met een link naar de release notes. Home Assistant vraagt het bij de start en
  elke 6 uur aan GitHub (`sensor.hbc_latest_version`, `binary_sensor.hbc_update_available`); er gaat geen token of
  persoonlijke informatie mee. Kopieer `packages/hbc_control.yaml` opnieuw en plak het dashboard opnieuw.
- **Versiecheck per onderdeel** — elk packagebestand heeft een eigen versie (`sensor.hbc_version_<bestand>`) en
  *HBC+ health* vergelijkt ook die met de flows, dus één oud of ontbrekend packagebestand geeft nu ook *HBC+ version
  mismatch*. Het dashboard controleert zichzelf: een kaart op de Overview zegt wanneer het van een andere release is
  dan de packages en flows. `sensor.hbc_package_version` is nu de nieuwste geïnstalleerde versie (packages en flows),
  met de attributen `files`, `flows` en `mixed`; nieuw `sensor.hbc_release_number`. Een lijst *Versies* op de view
  Instellingen toont elk onderdeel, gegroepeerd: het dashboard, *Node-RED flows* met elk tabblad (nieuw attribuut
  `flow_versions` op `sensor.hbc_health`), *Package files* met elk bestand, en *Marketplace* met elk onderdeel. Een
  minorrelease vervangt elk onderdeel; een patchrelease alleen de onderdelen die veranderd zijn, en de release notes
  zeggen welke. Voor beheerders: `tools/set-version.py`, `tools/check-versions.py` en een GitHub Action die een
  releasetag controleert.
- **Marketplace-onderdelen in de versiecheck** — `sensor.hbc_marketplace` vindt de vijf Marketplace-onderdelen die
  HBC+ nodig heeft (Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row, browser_mod) via hun
  Marketplace-update-entiteiten, op repository, dus een hernoemde entiteit telt nog mee. De details bij *Versies* op
  de view Instellingen tonen elk met de geïnstalleerde en de nieuwste versie (een nieuwere in oranje, een ontbrekende
  in rood), en het statusvak *Versies* waarschuwt als er een ontbreekt.
- **Apps in de versiecheck** — `sensor.hbc_apps` controleert de apps en diensten die HBC+ nodig heeft: MQTT ingesteld
  en verbonden, Node-RED actief (een melding van *HBC+ health* binnen 11 minuten), en met de Supervisor de versie van
  de apps Mosquitto broker en Node-RED. Ze staan onder *Apps* in de lijst *Versies*; het statusvak *Versies*
  waarschuwt als MQTT of Node-RED niet werkt. Een externe broker of een losse Node-RED is geen probleem.
- **Updatemelding per onderdeel** — een release bevat `versions.json` (elk onderdeel en zijn versie); Home Assistant
  leest die bij de releasetag (`sensor.hbc_release_manifest`), en de Overview noemt elk onderdeel dat ouder is dan de
  nieuwste release van jouw versielijn, het dashboard inbegrepen (*Not every part of HBC+ vX.Y.Z is installed*;
  `sensor.hbc_outdated_parts`, `sensor.hbc_release_dashboard_number`). De dashboardkop neemt zijn versie uit dezelfde
  constante als de andere versiekaarten.
- **Release-zip** — een release heeft `hbc-plus-vX.Y.Z.zip` onder *Assets* met alleen wat gebruikers installeren.
  Voor beheerders: de GitHub Action maakt bij een tag een conceptrelease met de zip, `versions.json` en notes
  (changelogregel plus de te kopiëren bestanden); `tools/release-files.py` toont wat er sinds de laatste tag veranderd
  is en weigert een gewijzigd onderdeel zonder nieuwe versie; `tools/check-docs.py` controleert of de Engelse en de
  Nederlandse handleiding gelijk lopen; `check-versions.py` controleert ook of elk tabblad gelijk is in
  `hbc-plus-all-flows.json` en in zijn eigen bestand; `tools/hooks/pre-commit` draait de controles voor elke commit.
- **Zelftest bij installatie** (F8) — één knop op de view *Batterijen* controleert de installatie (P1,
  batterij-entiteiten, mastermodus, heartbeat, health, de Node-RED-flow, vastgelegde prijssensor, meldingsdoelen,
  EV-stoptrigger) en meet per batterij op welke fase ze is aangesloten (800 W gedurende ongeveer 35 s per batterij,
  tot drie pogingen). Een fase die afwijkt van de fasekaart wordt alleen overgenomen met *Fasekaart toepassen*. In
  `hbc_battery.yaml`, nieuw tabblad *HBC+ Self-test v1.3*, uitslag in `sensor.hbc_self_test_status` en
  `sensor.hbc_self_test_phases`.
- **Voorspelling huisverbruik** (F9) — HBC+ leert het huisverbruik per kwartier (werkdagen en weekenddagen apart) en
  voorspelt de komende 24 uur (`sensor.hbc_load_forecast`). Optioneel (*Price gebruikt verbruiksvoorspelling*,
  standaard uit) houdt Price alleen de goedkope kwartieren die de dure kwartieren nodig hebben, de goedkoopste vóór
  elk. In `hbc_savings.yaml`; grafiek en instellingen op de view Besparing.
- **Aangestuurd door Batterijplan** (F10) — als [Batterijplan](https://github.com/satscan1/hbc-batterijplan) (Live)
  Price aanstuurt, laat het dashboard dat zien: de badge *Control mode* zegt *Batterijplan* (de badge *Controller* blijft
  *HBC+*), en zijn plan heeft een eigen grafiek bij control mode *External*, onder *Prijsmarkeringen die Batterijplan
  gebruikt* (met legenda); de grafiek onder *Prijzen* toont het in Dashboard mode ook zolang Batterijplan aan staat, en
  anders de eigen markering van HBC+. De Price-standen blijven bewerkbaar; Batterijplan zet ze elk kwartier. In
  `hbc_prices.yaml` (`binary_sensor.hbc_managed_by_batterijplan`, aan zolang `switch.batterijplan_live` aan staat en
  Batterijplan zijn plan als live meldt); zonder Batterijplan verandert er niets.
- **Batterijplan aan en uit vanuit HBC+** — control mode *External* (de tegel heette *HELIOS*) vraagt nu welke
  controller beslist (`input_select.hbc_external_controller`): *HELIOS* (strategie Helios) of *Batterijplan*.
  *Batterijplan* zet Price en zet `switch.batterijplan_live` aan; elke andere keuze zet hem eerst uit, zodat
  Batterijplan je eigen Price-standen terugzet voordat de nieuwe strategie geschreven wordt. *Live* omzetten in
  Batterijplan zelf neemt de keuze mee (aan: *External* + *Batterijplan*, uit: *External* met beide knoppen uit); de
  knoppen *HELIOS* en *Batterijplan* zijn schakelaars, hooguit één aan (beide uit: HBC+ draait zelf Price); de eigen
  *Charge* van Batterijplan voor een laadblok, en *Self-consumption* / *Charge* bij een vast contract, houden hem
  daar. Zonder Batterijplan, of met *Live* uit, stoppen de
  batterijen (*Full stop*, zie *External: ontbrekende controller*). Bij *External* + *Batterijplan* toont de Overview *Minimum spread* en de
  goedkope en dure uren, die de kwartieren nog steeds markeren. Beide dashboards.
- **Marktprijs** — elke regel in `marks` van `sensor.hbc_energy_prices_data` heeft `market` naast `price` (inkoop) en
  `sell`: de kale day-ahead-prijs uit de Grid Clock-feed (zijn `spot`; zonder btw, belasting, leveranciersmarge of
  netkosten), `null` bij elke andere bron. Nieuw `sensor.hbc_energy_market_price_now`; de gedeelde prijsophaling geeft
  `data_all.market` terug. Voor flows zoals HELIOS; Price gebruikt hem zelf niet.
- **Aangestuurd door HELIOS** — met control mode *External* (strategie *Helios*) zegt de badge *Control mode*
  *Helios* en blijft de badge *Controller* *HBC+* (de Overview zegt *HELIOS heeft geen plan* als er geen plan
  gevonden wordt). Alleen weergave.
- **HELIOS-plangrafiek** — met *External* + *HELIOS* gekozen kleurt een grafiek onder *Prijsmarkeringen die HELIOS
  gebruikt* de komende staven naar de HELIOS-strategie die HELIOS plande (`input_number.helios_optimizer_energy_plan`,
  attribuut `plan`, `strategy`) in de HELIOS-kleuren, met een legenda en de geplande strategie in de tooltip; voorbije staven tonen de sub-strategie die
  HELIOS echt draaide (Recorder-historie), andere voorbije staven zijn donkergrijs (*Niet gestuurd*). De
  Batterijplan-grafiek kleurt voorbije staven uit de historie van `sensor.batterijplan` (attribuut `actie`; vaag
  zolang het niet Live was), en zolang er nog geen Batterijplan-historie is uit de modus die HBC+ zelf draaide. Zonder
  HELIOS-plan tonen de komende staven de gewone prijsmarkeringen. Alleen weergave.
- **Maandpiek volgen** — voor een capaciteitstarief dat de hoogste kwartierpiek van de afname in de maand aanrekent:
  ligt de piek van deze maand (`sensor.p1_meter_peak_demand_current_month`, W of kW) meer dan *Bandbreedte voor
  verhogen* boven de afnamegrens, dan verhoogt HBC+ `input_number.house_battery_control_power_limit_import` voor de rest
  van de maand naar die piek, zodat de batterijen geen energie meer besteden aan een piek die toch al aangerekend
  wordt; op de 1e komt de oorspronkelijke grens (bewaard in `…_power_limit_import_base`) terug. Standaard uit
  (`input_boolean.house_battery_control_power_limit_import_follow_peak`, bandbreedte
  `input_number.house_battery_control_power_limit_import_follow_band`, 0–2000 W). Op de view Fasebewaking onder de
  afnamegrens, met de maandpiek en *Verhoogd naar … W* zolang hij verhoogd is. Een HomeWizard P1 met de naam *P1 meter*
  heeft de maandpiek; andere meters: nieuwe optie C in `hbc_config.yaml`. In `hbc_control.yaml`.
- **Volgend kwartier** — een kaart onder *Nu* op het Overzicht toont de strategie voor het volgende kwartier en
  waarom (periode of prijsklasse), uit `sensor.hbc_next_quarter_strategy`. Een hold of de price guard wordt niet
  voorzien.

### Gewijzigd
- **Info en handleidingen onderaan de vierde kolom** — het blok *Info en handleidingen* (handleiding, Logging,
  GitHub-ster) staat nu onderaan de vierde kolom van de Overview, onder *Batterijen*, *Prijzen* of *Strategieën*,
  welke die kolom ook toont. Alleen dashboard, in `hbc_plus.yaml` en `hbc_plus.nl.yaml`.
- **Prijslijst scrolt in zijn eigen kolom** — op bredere schermen (vanaf 870 px) is de prijslijst op de Overview
  (*Prijsmarkeringen*) nooit hoger dan het scherm: de lijst scrolt binnen zijn kolom terwijl de rest van de pagina
  blijft staan, en de tabelkop blijft zichtbaar. Op telefoons is de lijst ongewijzigd. Alleen dashboard (card-mod),
  in `hbc_plus.yaml` en `hbc_plus.nl.yaml`.
- **Charge Deadline bij Price en Schedule** — bij Schedule nemen *Venster vanaf* en *Klaar om* *Van* en *Tot* over van
  het tijdvak dat op Charge deadline staat, en zijn ze ook verborgen, en een tijdvak over middernacht (23:00–06:00)
  is één slot tot de volgende ochtend in plaats van afgekapt op 23:59:59 (`sensor.deadline_pacing`, attribuut `slots`).
  Bij Price: draait Price Charge Deadline in zijn goedkope periodes, dan volgen *Venster vanaf*
  en *Klaar om* vanzelf de goedkope uren (eerste goedkope blok van de dag tot het eind van het laatste; die van morgen
  als die van vandaag voorbij zijn) en verbergt het dashboard ze. Nieuwe automatisering in `hbc_deadline_charge.yaml`.
  Een goedkoop blok dat over middernacht loopt, is nu één blok (23:00–03:00): `sensor.deadline_cheap_blocks` laat een
  blok dat vandaag begint doorlopen tot de volgende ochtend (tijden na middernacht vanaf 24:00:00, bijvoorbeeld
  27:00:00 = 03:00), zodat het plan over de hele nacht doseert in plaats van vóór 23:59 klaar te willen zijn.
- **SoC is netto SoC** — de SoC-velden van Charge, Sell en Charge Deadline, de batterijkaarten en de statusvakken
  van *Charge* en *Sell* gebruiken nu netto SoC: 0 % bij de ontlaadgrens, 100 % bij de laadgrens (nieuw
  `sensor.hbc_battery_fleet_usable_soc` en `sensor.hbc_m1_usable_soc` … `_m6_`). *Sell until SoC* loopt nu van 0 tot
  99 %, *Charge until SoC* en *Deadline target SoC* van 1 tot 100 %. **Controleer je waarden bij het bijwerken.**
  Onder de ontlaadgrens tonen de batterijkaarten en *Resterende batterij-energie* een negatief percentage;
  *Resterende batterij-energie* toont de netto SoC na de kWh (*02:10 hours (2.25 kWh · 50%)*).
- **Wat nu draait, heeft een blauw kader** — op de Overview: de prijsklasse van het huidige kwartier (Price), het
  actieve tijdvak (Schedule; tijdvakken A–E en *Rest van de dag* hebben nu elk een kaart) en, in de kolom
  *Strategieën*, de strategie die draait (Price, Schedule, External). In Dashboard mode toont de kolom *Strategieën*
  alleen die strategie; Self-consumption, Solar only, Zero import, Standby en Stop verschijnen als één blauwe kaart.
  De kolom *Strategieën* verschijnt nu ook bij External. Het statusvak van Schedule heeft vette tijdvaknamen en grijze
  standen.
- **Badge Controller** — zegt *Battery* of *Manual* als de firmware beslist (was *Marstek*; `sensor.hbc_steered_by`),
  met het icoon van zijn knop; de knop *HBC+* heeft het stuur, Batterijplan de batterij met klok. De grijze badges
  *Batterijen*, *Prijzen* en *Strategieën* houden een grijs icoon.
- **Badges en statusvakken** — de badges staan in twee rijen: bovenaan wat HBC+ doet (*Gezondheid*, *Controller*,
  *Control mode*, *Strategie*, *Afname 15 min*, *Injectie 15 min*, *Tijd*, allemaal blauw), eronder de schakelaars: *Dashboard* /
  *Configure* (voorheen *Dashboard mode* / *Control mode*), *Batterijen*, *Prijzen* en *Strategieën*, met een grijze
  rand, amber zolang open. De badge *Strategie* noemt bij Schedule en Price altijd de substrategie, ook voordat
  Node-RED die meldt, in gewone woorden (ook *Charge only*, *Discharge only* en *Peak shave*;
  `sensor.hbc_control_state`). In de statusvakken staat een label zoals *Volgende goedkope:* of *Hoofdzekering:* vet
  met de waarde in grijs. De kaart peak shaving bij afname klapt haar getallen in onder *Grenzen* en *Maandpiek*, en
  met *Quarter budget* eindigt het statusvak met een regel *Instellingen*. De lijst *Versions* zegt *Marketplace*.
- **Controle op de HELIOS-flow** — *Geen actieve HELIOS-flow in Node-RED* (voorheen: *HELIOS-flow is niet
  geïnstalleerd*) verschijnt als Node-RED zijn tabbladen meldt maar *HBC+ Strategy Helios* niet actief is: met
  strategie *Helios* zouden de batterijen hun laatste instelpunt houden (`binary_sensor.hbc_helios_flow_missing`,
  nieuw attribuut `reason`).
- **Dynamic heet Price** — elke tekst die je ziet (dashboard, helpernamen, meldingen, zelftest, het Node-RED-tabblad
  *HBC+ Strategy Price* en zijn uitlegteksten, README en gebruikershandleiding) zegt *Price*, net als de control mode.
  De waarde van de strategie blijft `Dynamic`, net als de entiteit-id's en de namen van de link-in-nodes, zodat
  automatiseringen, Batterijplan en HELIOS blijven werken. Het flowbestand heet nu `02 strategy-price (HBC+).json`
  (was `02 strategy-dynamic (HBC+).json`).
- **Timed heet Schedule** — het Node-RED-tabblad heet nu *HBC+ Strategy Schedule*, net als de control mode, en de
  *Flow trace* op de view Logging toont *Price* en *Schedule* (strategie en flow) in plaats van `Dynamic` en `Timed`.
  De waarde van de strategie blijft `Timed`, net als de entiteit-id's en de namen van de link-in-nodes. Het
  flowbestand heet nu `02 strategy-schedule (HBC+).json` (was `02 strategy-timed (HBC+).json`). Importeren van
  `hbc-plus-all-flows.json` blijft hetzelfde; importeer je tabbladbestanden los, gebruik dan de nieuwe namen.
- **View Besparing** — drie getallen (vandaag, deze maand, dit jaar) in groen of rood vervangen de tegels; elke kop
  (Besparing, Batterijrendement, Besparing per dag, Geladen per maand) heeft een grijze regel eronder die een korte
  uitleg opent. Eén grafiek *Besparing per dag, laatste 30 dagen* (groen bespaard, rood meer gekost) vervangt de
  grafiek met/zonder. Batterijrendement krijgt een statusvak (verzamelde momentopnamen met een balk, een
  waarschuwing, of het rendement met de voorgestelde *Minimum spread*); *Voorstel overnemen* verschijnt alleen als er
  een voorstel is en *Slijtagekosten* is verhuisd naar een ingeklapte regel *Instellingen*. *Geladen per maand* toont
  deze maand als één balk (opgeslagen zon en van het net) boven de grafiek van 12 maanden.
- **Grafiek verbruiksvoorspelling** — nog niet geleerde kwartieren zijn indigo in plaats van vaag grijs, zodat ze
  zich onderscheiden van de andere kwartieren.
- **Verbruiksvoorspelling (view Besparing)** — een statusvak toont hoe ver het leren is (werkdagen van 7,
  weekenddagen van 4) of wat Price ermee deed; de grafiek begint bij 0 W, toont dure kwartieren in rood en nog niet
  geleerde kwartieren in indigo; *Marge* en *Vergeet het geleerde profiel* zijn verhuisd naar een ingeklapte regel
  *Instellingen*.
- **Batterijkaarten (view Batterijen)** — elke batterij toont wat hij nu doet, een balk van zijn bruikbare bereik met
  hoe vol hij is (*84 % · 3,7 kWh over*), zijn maximale vermogen uit en in op een eigen regel, en zijn instellingen in
  een ingeklapte regel *Instellingen*. Duidelijkere namen: *Stoppen met ontladen bij*, *Stoppen met laden bij*,
  *Max. ontlaadvermogen*, *Max. laadvermogen*.
- **Levensduur batterijen** — de laadvolgorde staat op één regel (*Volgorde nu: M6 → M1 → M2 …*, met wat de rotatie
  doet en hoe de batterijen ontladen); batterijknoppen M1 … M6 vervangen de getalkiezer voor *Laadt als eerste*;
  *Stoppen na inactiviteit* en *Hysteresis* tonen hun waarde niet meer twee keer.
- **View Fasebewaking** — één statusvak vervangt de tegels *Guard* en *Phase findings* (*Alle fases binnen de
  grenzen*, *HBC+ houdt een fase binnen zijn grenzen*, *N bevindingen die Enforce zou corrigeren*). Elke fase is één
  kaart: wat er op gebeurt, twee balken met 0 W in het midden (*Net tegen zekering*, *Batterijen tegen groep*) in
  plaats van de zes meters, en de batterijen met een kleine SoC-balk. De details zijn verhuisd naar een pop-up op de
  fasekop.
- **Nu kalibreren** — een knop onder *Batterijkalibratie* start meteen een kalibratie (elke batterij die aan de beurt
  is, en anders de batterij die het langst niet vol is geweest), van het net tegen de prijzen van vandaag; de gewone
  automatiseringen voor starten en afronden nemen het over (`script.hbc_calibration_now`, veld `batteries` voor
  automatiseringen).
- **View Batterijen: kalibratie en fasetest** — elk begint met een statusvak dat de uitkomst noemt (*Geen kalibratie
  nodig · Volgende: M1 over 6 dagen*, *M2 kalibreert vannacht*, *Alle controles geslaagd*, *M2 op een andere fase*).
  De kalibratie toont per batterij een gekleurde balk met de resterende dagen, en zijn ingeklapte regel
  *Instellingen* toont de huidige instellingen.
- **External: ontbrekende controller** — de badge *Control mode* noemt de gekozen controller (*Helios* of
  *Batterijplan*; nieuw `sensor.hbc_control_mode_shown`, jouw keuze blijft *External*); staan beide knoppen uit, dan
  draait HBC+ zelf Price en zegt de badge *Price*. Kan de gekozen controller niet sturen, dan stoppen de batterijen
  en zegt de badge *Controller* *HBC+* (`sensor.hbc_steered_by`): Batterijplan niet geïnstalleerd of *Live* een
  minuut uit (nieuw `binary_sensor.hbc_batterijplan_issue`) -> HBC+ draait *Full stop*, de knop *Batterijplan* krijgt
  een rode rand en de Overview toont *Batterijplan is niet geïnstalleerd* of *Batterijplan stuurt niet*; kan
  Batterijplan weer sturen, dan gaat HBC+ terug naar Price. HELIOS zonder plan -> de HELIOS-flow draait *Full stop*
  (*HELIOS heeft geen plan · batterijen stoppen*); geen actief tabblad *HBC+ Strategy Helios* -> rode rand en *Geen
  actieve HELIOS-flow in Node-RED* (`binary_sensor.hbc_batterijplan_missing`, `binary_sensor.hbc_helios_flow_missing`).
  De toestanden *Batterijplan offline* en *HELIOS offline* zijn weg.
- **HELIOS-strategieflow hoort bij HBC+** — het tabblad *HBC+ Strategy Helios* (`02 strategy-helios (HBC+).json`)
  vervangt *HBC+ Strategy Helios (placeholder)*. Het voert het plan van de HELIOS Optimizer uit: de substrategie die
  HELIOS schrijft, met het geplande vermogen voor *Charge* en *Sell* (vermogenssetpoint), en *Full stop* zolang HELIOS
  geen plan heeft. Het zit, zoals elk HBC+-tabblad, in `hbc-plus-all-flows.json` en in de versiecontrole; de knop
  *HELIOS* toont de versie van de HELIOS Optimizer (*Not installed* zonder zijn helpers).
- **View Instellingen** — *Meldingen*, *EV-stoptrigger*, *Instellingen fasebewaking* en *Instellingen prijsbewaking*
  beginnen elk met een statusvak dat zegt hoe ze ervoor staan (met de zekering in W en A, de volgende negatieve prijs,
  de meldingsdoelen, of de auto laadt), en waarschuwen voor een ongeldige notify-actie, een EV-sensor zonder waarde,
  een fasemarge van 0 W, of prijsbewaking *On* zonder Grid Clock. Kortere labels; velden die je zelden wijzigt, zijn
  ingeklapt (*Grenzen*, *Batterijkeuze*, *Planners*, *Drempels*); de uitleg is verhuisd naar info-pop-ups. De kaart
  *Home Energy Control* op de view Fasebewaking is weg: zijn helper bestaat niet meer (peak shaving terwijl de auto
  laadt = EV-stoptrigger met strategie *Standby / peak shave*).
- **Consistent dashboardontwerp** — elke kop die een uitleg opent, heeft hetzelfde ⓘ-icoon; statusvakken geven één
  gegeven per regel; grijze uitlegnotities die een pop-up al dekt, zijn weg (de PID-notities zijn verhuisd naar zijn
  pop-up; *Visit the Batteries tab* werd *Instellingen per batterij ›*); regels tonen korte namen (*Aantal
  batterijen*, *Tariefbron*, *Laden tot*, *Daarna overschakelen naar*, *Peak shaving bij afname*, …) zonder
  `[entity_id]`; zinsopbouw zonder hoofdletters midden in de zin. Nieuwe statusvakken: PID-regeling (preset en
  waarden, amber boven het veilige bereik; vervangt *High controller sensitivity*), de afname- en terugleveringsgrens op
  de view Fasebewaking, en de sensoren van de zonneprognose (gevonden, met de kWh van vandaag en morgen).
- **Meer statusvakken en voorbeelden** — de control modes op de Overview zeggen wat er nu en straks gebeurt: Price
  (*Nu: Gewoon kwartier · Self-consumption*, het volgende goedkope en dure blok), Schedule (het tijdvak nu en de
  andere), Charge, Charge Deadline en Sell (doel, wat er nog over is, venster en planning, wat er daarna draait) en
  *Tariefbron* (leverancier, zone, tot wanneer er prijzen zijn, fouten van de feed). Nieuwe info-pop-up *Charge
  Deadline gebruiken*; één pop-up *Batterijwaarden* vervangt de zes gelijke per batterij; de pop-ups voor control
  mode, Price, goedkope en dure periodes, Schedule, de terugleveringsgrens, de grenzen van de fasebewaking en de
  verbruiksvoorspelling kregen een voorbeeld met echte getallen en hun standaardwaarde. *Geen energieprijzen* en *Geen
  tariefbron · Full stop* zijn meldingen van één regel die openklappen (het waren koppen die nergens heen leidden).
  *Min. price difference* heet overal *Minimum spread*, net als op de view Besparing. Kortere labels (*Doel
  netvermogen*, *Batterijgroep*, *Zon voor batterijen*, *Vasthouden tot deadline*, *Rekenen op zon*);
  *(capaciteitstarief)* in plaats van *(CAPTAR)*.
- **Eenheden** — prijzen staan in `ct/kWh` en prijsverschillen in `ct` (was `cents/kWh` en `cents`), in de packages
  en op het dashboard. Home Assistant begint nieuwe langetermijnstatistieken voor de prijssensoren waarvan de eenheid
  veranderde.
- **Installatie en Versies (view Instellingen)** — elk begint met een info-pop-up en een statusvak, net als de andere
  onderdelen: *Installatie is klaar* toont de zes installatiestappen; *Versies* zegt *HBC+ v1.3.0 · alle onderdelen in
  orde* (dashboard, flows, packagebestanden, Marketplace-onderdelen, apps), of wat je moet nakijken, of dat er een
  nieuwe release is. De vier versietegels zijn weg; *Toon details* opent de volledige lijst.
- **Kader om de strategiegrafiek** — de prijsgrafiek van wie nu beslist (`sensor.hbc_steered_by`: HBC+, of het plan van
  Batterijplan of HELIOS) heeft hetzelfde blauwe kader als de geselecteerde knoppen.
- **Prijsgrafieken** — de lijn van de terugleverprijs is zwart.
- **Zes packagebestanden in plaats van zeven** — de packagebestanden zijn per onderwerp samengevoegd en staan in een
  eigen map, `packages/hbc_plus/`: `hbc_control.yaml` (met de Strategy arbiter, heartbeat en meldingen),
  `hbc_prices.yaml` (Grid Clock-feed, prijsbewaking, Batterijplan), `hbc_deadline_charge.yaml`, `hbc_battery.yaml`
  (fasebewaking, zelftest, kalibratie), `hbc_savings.yaml` (met de verbruiksvoorspelling) en `hbc_dashboard.yaml` (met
  de uitleg). `hbc_config.yaml` blijft in `packages/` en blijft van jou. De entiteit-id's zijn niet veranderd, dus
  instellingen en historie blijven. *HBC+ health* waarschuwt voor een oud packagebestand dat nog geladen wordt; de
  `tools/` volgen de nieuwe map.
- **Probleemmelding** — de Overview-melding *HBC+ keeps logging errors* toont hoe lang geleden het laatste bericht was
  en een regel *Fix* bij bekende problemen (nieuw attribuut `hint` op `sensor.hbc_health`, ook in de notificatie).
  Ongeveer 90 s na het laatste bericht wordt ze blauw met het tijdstip waarop ze verdwijnt, in plaats van na het
  oplossen van de oorzaak het hele venster van 10 minuten rood te blijven.
- **Dashboardindeling** — zeven views (v1.2 had er negen): Overview, Batterijen, PID-regeling, Fasebewaking,
  Besparing, Instellingen en Logging. De Overview neemt de views *Prices*, *Charge & Sell* en *Timed & Dynamic* over.
  Nieuw package `hbc_dashboard.yaml`, nodig voor het dashboard (met de uitleg-pop-ups):
  - **Control mode en modus** — je kiest in twee stappen: *Control mode* (`input_select.hbc_control_mode`: Manual,
    Schedule = Timed, Price = Dynamic, External = Helios of Batterijplan) en, bij Manual, de modus
    (`input_select.hbc_manual_mode`: Self-consumption, Solar only, Zero import, Standby, Charge, Charge deadline,
    Sell, Stop). Beide schrijven `input_select.house_battery_strategy` als jouw keuze via de Strategy arbiter, en volgen
    die als de strategie ergens anders verandert; Node-RED en de strategienamen zijn ongewijzigd. Holds, de
    EV-stoptrigger, de prijsbewaking en een fase-overbelasting veranderen je keuze niet: de Overview toont ze als
    *Override* (`binary_sensor.hbc_override_active`).
  - **Controller** — de mastermodus is de rij *Controller* op de Overview: *HBC+* (Full control), *Batterij*
    (Marstek control), *Handmatig* (Manual control). Als de firmware beslist, zegt de badge *Controller* *Battery* of
    *Manual*, net als de knop.
  - **Badges op elke view** — *Gezondheid*, *Controller* (`sensor.hbc_controller_shown`: HBC+, Battery of Manual;
    *HBC+* ook bij *External* + HELIOS of Batterijplan), *Control mode* (*Helios* of *Batterijplan* bij *External*),
    *Control mode*, *Strategie* (`sensor.hbc_control_state`: wat er nu draait, in gewone woorden) en *Tijd*.
  - **Thuisverbruik** — een tegel *Thuisverbruik* naast *Resterende batterij-energie*, *Batterijvermogen* en
    *Netvermogen* (vier gelijke tegels in twee rijen): nieuw `sensor.hbc_home_power` = net + batterijen + zon. De
    sensor voor zonnevermogen (W) is optioneel en stel je in bij *Installatie*, stap 3 op de view Instellingen
    (`input_text.hbc_pv_power_entity_id`), die net als de stap voor het netvermogen zegt of de sensor gevonden is, met
    zijn waarde.
  - **Dashboard mode** — aan na elke herstart: de Overview toont alleen Status & bediening, Nu en Batterijen. Staat
    hij uit, dan is *Nu* verborgen en kiezen de badges *Batterijen*, *Prijzen* en *Strategieën* de vierde kolom, één
    tegelijk (één aanzetten zet de andere twee uit; opnieuw gecontroleerd bij de start van Home Assistant en na het
    herladen van automatiseringen, waarbij de laatst gewijzigde blijft; geen kolom *Strategieën* met HELIOS); zelf een
    instelling wijzigen brengt *Strategieën* terug (Charge, Charge Deadline en Sell, voor zover de control mode ze
    gebruikt).
  - **Meldingen van één regel** — elke melding, en de regels van Batterijplan en HELIOS, is één regel; tik erop voor
    de details.
  - **Nieuwe vereiste: fold-entity-row** (Marketplace, *Dashboard*) — klapt de *Details* onder *Tariefbron* in en uit
    (zone, leverancier en netbeheerder van Grid Clock). Genoemd bij *Vereisten* en *Voor je begint*.
  - **Nieuwe vereiste: browser_mod** (Marketplace, *Integration*; herstart en *Integratie toevoegen* → *Browser Mod*)
    — tikken op een grijze kop opent een info-pop-up: waarvoor de kaart of instelling dient, met aan het eind *Meer in
    de gebruikershandleiding*, een link naar het bijbehorende stuk van de handleiding (elke pop-up heeft er een).
  - **Verhuisd** — de verbruiksvoorspelling naar de view Besparing; de instellingen van de prijsbewaking naar de view
    Instellingen; *Batterijkalibratie* op de view Batterijen, *Meldingen* op de view Instellingen, en *Vastgehouden
    door* op de Overview zolang een strategie-hold actief is.
  - **View Batterijen** — de uitslag van de zelftest is één regel (*13 van 13 geslaagd · alle batterijen op de
    verwachte fase*, met het tijdstip van de laatste run) die alleen noemt wat aandacht nodig heeft; *Toon details*
    opent elke controle en de fasetabel. Compacte knoppen *Volledige test starten* en *Alleen installatie
    controleren*. *Batterijkalibratie* toont de planning en per batterij een balk van de dagen sinds vol, met de
    instellingen ingeklapt. *Laadt als eerste* en *Rotatie* zijn ter plekke te wijzigen; *Inactiviteit en
    omschakelen* legt uit wat 0 en hogere waarden doen.
  - **View Fasebewaking** — per fase één statusregel (*L1 · laadt 1450 W · actief M1*) met de resterende ruimte in W,
    een oranje regel alleen als HBC+ iets zou veranderen, en de batterijen op de fase met wat ze doen; *Toon details*
    voegt toe waarom deze batterij, sinds wanneer en het setpoint.
  - **Beveiliging** — *Batterij* en *Handmatig* (de batterijen aan hun firmware geven) vragen om bevestiging, en de
    installatiestappen zeggen dat je het dashboard *Alleen beheerder* maakt. De badge met GitHub-sterren is een gewone
    link: er wordt geen afbeelding van een derde partij geladen.
- **Robuuster** — `sensor.hbc_package_version` leest een vaste lijst packagebestanden in plaats van over elke sensor
  te lopen (die lus rekende hem opnieuw uit bij elke sensorwijziging, P1 inbegrepen, tot eens per seconde);
  `tools/set-version.py` houdt de lijst bij en `tools/check-versions.py` controleert hem. De tabbladen *Master Switch* en
  *PID presets* hebben een catch-node, zodat hun fouten `sensor.hbc_health` bereiken zoals die van elk ander tabblad.
  Debug-nodes die naar de zijbalk schreven, staan standaard uit (de statustellers onder de nodes werken nog).
  `sensor.hbc_time` was twee keer gedefinieerd.
- **Strategy arbiter** — een nieuwe node *Fit state (255)* houdt de bewaarde status binnen de 255 tekens van
  `input_text.hbc_strategy_arbiter`: zijn er te veel holds actief, dan valt eerst een verlopen hold weg, dan een
  inactieve, dan de laagste prioriteit, en wordt er een waarschuwing gelogd (eerder weigerde Home Assistant de hele
  status). Via MQTT worden de aanvragers `selftest` en `calibration` en de strategie *Self-test* geweigerd; de
  MQTT-automatisering voegt een vaste `source: mqtt` toe, en de getoonde reden begint met *MQTT:*. Het
  Mosquitto-ACL-voorbeeld in de handleidingen geeft een client alleen schrijfrecht op `hbc/arbiter/request`.
- Dashboard, *Nu*: de grafiek toont één rij per ingestelde batterij (M1 tot de waarde van
  `input_number.house_battery_count`) in plaats van zes rijen met lege ertussen.
- Strategie-optie *Self-test* in `input_select.house_battery_strategy` (alleen gebruikt door de zelftest; met de hand
  gekozen stopt hij elke batterij). Strategy arbiter: aanvrager `selftest` heeft prioriteit 90.
- Dashboard: *Self-test* wordt niet als keuze aangeboden.
- Dashboard, *HBC+ stuurt de batterijen niet aan*: is `sensor.p1_meter_power` niet beschikbaar of kwam er al meer
  dan 5 minuten geen nieuwe waarde, dan zegt de melding dat en wijst ze naar de P1-meter en zijn integratie (HBC+
  draait alleen een regelcyclus bij een P1-update), in plaats van *Check that Node-RED runs*.
- Dashboard: *Aangestuurd door Batterijplan (Live)* en *Aangestuurd door HELIOS Optimizer (Live)* zijn verborgen
  zolang de heartbeat verouderd is: HBC+ stuurt dan niet, dus Batterijplan of HELIOS ook niet.
- Dashboard: de grafiek onder *Prijzen* toont de eigen markering van HBC+ (met label *HBC+*), of, in Dashboard mode
  zolang *HELIOS* of *Batterijplan* aan staat bij control mode *External*, het plan van die controller (ook te zien bij
  *External*), en *Aangestuurd door Batterijplan (Live)* / *Aangestuurd door HELIOS Optimizer (Live)* staan daar niet
  (de gekozen controller zegt het al). De HBC+-grafiek heeft een legenda zoals de grafieken van Batterijplan en
  HELIOS: Goedkoop, Gewoon, Duur (de huidige markering vet), de kleuren voor negatieve prijzen als die voorkomen, het
  huidige kwartier en, met aparte terugleverprijzen, de lijn van de terugleverprijs. Een historiegrafiek op de Overview
  toont control mode en strategie over 12 uur.
- Zelftest: met de fasebewaking op *Enforce* maakt de *HBC+ phase planner* de batterij die getest wordt de lader op
  zijn fase, ook als de fasekaart daar een andere batterij zet (eerder kon die batterij stil blijven: *did not
  charge*). *Did not charge* noemt nu de waarschijnlijke oorzaak; de kaart *Fasedetectie* toont de modus van de
  fasebewaking.
- Price, *Determine price strategy*: stap 3b voor de verbruiksvoorspelling; met de schakelaar uit zijn de
  markeringen gelijk aan voorheen. `sensor.hbc_energy_prices_data` heeft een nieuw attribuut `load_forecast`.
- **Wijzigingen van Health uitgelegd** — `sensor.hbc_health` komt binnen via MQTT, dat geen Home Assistant-context
  meestuurt, dus de activiteitsdetails van de badge *Health* zeiden altijd *No cause was recorded for this activity*.
  De nieuwe automatisering *HBC+: explain health changes in the logbook* (`hbc_control.yaml`) zet bij elke
  statuswijziging een logboekregel: de aantallen, de laatste waarschuwing of fout met de tijd, een versieprobleem en
  de oplossingstip.
- **Badge Controller opent de details** — tikken op de badge *Controller* (elke view) opent het detailvenster van
  Home Assistant voor `sensor.hbc_controller_shown`, zoals de badge *Control mode*: de geschiedenis en activiteit
  tonen wie wanneer stuurde. Eerst deed tikken niets.
- **Controle op het HELIOS-plan** — één regel, `binary_sensor.hbc_helios_plan_ok` (nieuw, `hbc_dashboard.yaml`),
  bepaalt nu of HELIOS een plan heeft, voor de flow *HBC+ Strategy Helios* en het dashboard tegelijk (eerst keek de
  flow naar de substrategie en het dashboard naar `input_number.helios_optimizer_energy_plan`, zodat ze het oneens
  konden zijn). Uit, en dus *Full stop*, ook als de substrategie `unavailable` is of geen HBC+-substrategie (eerst:
  een link call naar een strategie die niet bestaat), of als HELIOS meer dan 45 minuten niets schreef (eerst: het
  laatste plan bleef draaien). De flownode *HELIOS plan ok?* vervangt de switch *Has Helios Sub Strat*; hij leest het
  plan rechtstreeks uit Home Assistant en logt een wijziging één keer in plaats van elke tick. Het tabblad *HBC+
  Strategy Helios* is zijn achtergebleven kopie van de oude Dynamic-prijsophaling en timers kwijt, twee test-injects
  (één zette debug mode aan), zijn debugnodes en een dubbele inject van 15 minuten (83 -> 21 nodes); zijn link call
  *Sub-strategy* wacht 1 s, zoals elk strategietabblad.
- **Release-gereedschap** — `tools/check-docs.py` vergelijkt ook de CHANGELOG-regel, de release notes, de READMEs en
  de *voor dummies*-handleidingen (EN/NL); `tools/check-versions.py` leest nu ook een Overview-kop met een
  ontwikkelachtervoegsel zoals *(v1.3.0 - RC3)* (eerst sloeg hij die stil over), en weigert met `--tag` dat
  achtervoegsel en elk document dat de release nog *gepland* noemt; `tools/set-version.py --released JJJJ-MM-DD`
  lost beide op op de releasedag.
- Handmatig *Charge*, *Charge deadline* en *Sell* openen de kolom *Strategieën* met de lopende strategie blauw omlijnd.

- **View Besparing in drie kolommen** — geld (één kaart met vandaag, deze maand en dit jaar naast elkaar, en de
  energiekosten van vandaag met en zonder batterijen; *Laatste 30 dagen* met het netto totaal in de kop en een
  €-as), energie (*Geladen per maand* met deze maand in de kop van de grafiek, rendement) en de verbruiksvoorspelling
  (de grafiek in kW met de komende 24 uur en de dure kwartieren in de kop; de twee losse tegels zijn weg). Geen
  *N/A* meer in de koppen van grafieken, één legendaregel per grafiek, en getallen met een punt voor duizendtallen en
  een komma voor decimalen. *Batterijrendement meten* en *Voorspelling klaar · niet gebruikt* zijn blauw
  (informatie), niet meer amber of groen. Alleen het dashboard.
- **Instellingen fasebewaking op de view Fasebewaking** — verplaatst van de view Instellingen, na L1 · L2 · L3. De
  overbelastingsalarmen en de status zijn één kaart: *Alle fases binnen de grenzen* met de bewakingsmodus, batterijen
  per fase, bevindingen, hoofdzekering, *Batterijzekering* (was *Batterijgroep*) en marge. De afname- en
  terugleverkaart heten *Netvermogensgrens afname* en *Netvermogensgrens teruglevering*; *Maandpiek (15 min)* staat
  in de inklapregel *Maandpiek*. Met *Quarter budget* toont het statusvak na *Vorig kwartier* de regel *Deze maand*
  (de maandpiek, en wanneer een verhoogde grens terugkomt) en *Instellingen: max 25.000 W · min 2.500 W · marge 5 %*.
  Alleen het dashboard.
- **Duizendtalscheiding** — W- en Wh-waarden in de groene, rode en blauwe statusvakken hebben een punt als
  duizendtalscheiding (*22.081 W*). Alleen het dashboard.
- **Prijslijst toont het actieve plan** — de kolom *Plan* (was *Markering*) toont per kwartier het plan van
  Batterijplan of HELIOS als een van beide stuurt, met de kleurlegenda, anders de eigen markeringen van HBC+. De tabel
  vult de kolom, het huidige kwartier heeft een kader en staat bij openen in beeld, alleen de rijen scrollen onder een
  vaste kop, en de regels plan, bereik en legenda zijn beter leesbaar. Alleen het dashboard.
- **Kleinere details** — de inklapregels *Instellingen* onder *Batterijkalibratie*, *Price gebruikt gemeten rendement*
  en *Price gebruikt verbruiksvoorspelling* tonen alleen *Instellingen*; *HELIOS heeft geen plan · batterijen stoppen*
  klapt de uitleg open in dezelfde kaart; *HBC+ logged a problem* toont de tijd van het laatste bericht (*Laatste om
  10:53*); de view *Batterijen* begint met de batterijkaarten *Marstek M1…M6*. Alleen het dashboard.
- **Prijsmarkeringen met Batterijplan** — met control mode *External* + *Batterijplan* en geen plan van Batterijplan
  zegt de lijst *Vandaag & morgen per interval* *Batterijplan — geen plan ontvangen* en blijven de kolommen *Plan*
  leeg, in plaats van dat stil HBC+'s eigen markeringen verschijnen. Alleen het dashboard.

### Opgelost
- **Lege leverancierslijst** — de Grid Clock-leverancierslijst kon op *Market price (no supplier)* blijven staan tot
  00:10 of een zonewissel: na het herladen van YAML in Home Assistant (de selects vallen terug op hun YAML-optie,
  zonder herstart-event) of als het ophalen van de index bij de start mislukte. Een nieuwe controle in de Price-flow
  (*Every 2 min* → *Supplier list empty?*, groep *Grid Clock suppliers*) haalt de index opnieuw op als de lijst leeg
  is, en wacht na elke poging die de lijst niet vult langer (tot 30 minuten).
- **Geen verzonnen terugleverprijs bij andere tariefbronnen** — met elke andere tariefbron dan Grid Clock (Frank
  Energie, Nordpool, Tibber, …) kregen de prijsgegevens een terugleverprijs die een kopie was van de inkoopprijs. Dat
  klopt niet meer als de saldering in Nederland op 1 januari 2027 stopt. Zulke bronnen geven nu geen terugleverprijs:
  `sensor.hbc_energy_export_price_now` is niet beschikbaar, de grafiek toont geen terugleverlijn en de prijsbewaking
  kijkt alleen naar de inkoopprijs (`export_negative` vraagt een bekende terugleverprijs). Price waardeert *Sell* nog
  steeds tegen de inkoopprijs, zoals voorheen. De statusbox van de tariefbron zegt dat en verwijst naar Grid Clock.
  Zelf *Sell* kiezen werkt zoals voorheen.
- **Batterijvermogen en Thuisverbruik gebruiken de AC-kant** — *Batterijvermogen* (`sensor.house_total_battery_power`)
  telde het DC-vermogen naar de cellen op (`sensor.marstek_mN_battery_power`), terwijl de batterijkaarten het
  AC-vermogen tonen (`sensor.marstek_mN_ac_power`). Het verschil is het omvormerverlies en het eigen verbruik (zo'n
  25 W per batterij), dus de tegel klopte niet met de kaarten en *Thuisverbruik* telde dat verlies als huisverbruik
  (te hoog bij laden, te laag bij ontladen). Batterijvermogen, het batterijvermogen per fase
  (`sensor.hbc_phase_lN_battery_power`), de batterijkaarten op de Batterijen-weergave, de batterijregels op de
  Fasebewaking-weergave, de Start-flow (batterijtotalen, PID-feed-forward, fase-planner en fasebewaking op *Enforce*),
  de Fase-monitor en de fasedetectie van de setup-zelftest gebruiken nu het AC-vermogen, ook wat de meter, de
  batterijgroep en de hoofdzekering zien. Een batterij zonder AC-vermogen valt terug op het DC-vermogen. De
  Oscillation Guard houdt het DC-vermogen: die kijkt alleen naar het teken. Het AC-vermogen is bij laden positief,
  dus HBC+ neemt de grootte uit het AC-vermogen en het teken uit het DC-vermogen (positief bij laden); de nieuwe
  sensoren per batterij `sensor.hbc_mN_battery_power` (positief = ontladen) voeden de batterijkaarten,
  *Batterijvermogen* en de fasesommen.
- **Control mode bleef wisselen tussen External en Price** — de automatisering die de knoppen *Control mode* gelijk
  houdt met de strategie las de bewaarde toestand van de Strategy arbiter, die één wijziging achter kan lopen. Na een
  snelle wijziging (bijvoorbeeld External → HELIOS vlak na Batterijplan uit en aan) zette een verouderde kopie Price,
  de volgende kopie weer External, en zo elke seconde verder. Ze negeert nu een bewaarde toestand die niet klopt met
  de strategie die draait (behalve als er een hold actief is) en volgt ook de strategie zelf. In
  `hbc_dashboard.yaml`: kopieer hem opnieuw en herlaad de automatiseringen; zet *HBC+ control mode: follow the chosen
  strategy* weer aan als je hem had uitgezet.
- **Eigen verbruik: "Invalid value for input_number.house_battery_control_error_signal"** — de PID-stap kon een
  foutsignaal buiten het bereik van de helper schrijven (doel min netvermogen kan voorbij ±15000 W gaan), of geen getal
  als netvermogen of doel even onbekend was. De foutsignaal-helper loopt nu ±40000 W, de PID-stap begrenst het
  foutsignaal en de P/I/D-termen op het bereik van hun helpers, en een tik met onbekend netvermogen of doel wordt
  overgeslagen (de batterijen houden hun laatste setpoint). Node-RED en `hbc_control.yaml`.
- **Prijsgrafieken leeg met ApexCharts Card 2.3 en nieuwer** — de kaart leest gegenereerde data nu alleen als
  `[tijd, waarde]`. De drie prijsgrafieken geven dat terug, en de staafkleuren komen uit `apex_config.fill.colors`.
  ApexCharts Card **2.3 of nieuwer is nu nodig**; met 2.2.x blijven de prijsgrafieken leeg. Alleen dashboard.
- **Prijskleuren niet overal gelijk** — *Duur* was oranje in de legenda en de grafiek onder *Pricing*, en de prijzen in
  de lijst *Vandaag & morgen per interval* kregen alleen oranje/groen. *Duur* is nu overal rood, en de lijst kleurt
  elke prijs zoals de HBC+-prijsgrafiek: groen goedkoop, grijs gewoon, rood duur, paars als teruglevering of afname
  geld kost. Alleen dashboard.
- **Prijsmarkeringen toonden gisteren als Vandaag** — tot de prijzen van morgen gepubliceerd zijn, begint de Grid
  Clock-feed nog op gisteren 00:00, en de lijst *Vandaag & morgen per interval* las de prijslijst op positie:
  *Vandaag* toonde gisteren en *Morgen* toonde vandaag (ook de markering van het huidige kwartier, Bereik en
  Spreiding). *Grid Clock feed parse* laat de prijslijst nu beginnen om middernacht vandaag. In de Price-flow.
- **Heartbeat-fallback kon de batterijen niet teruggeven** — de automatiseringen die de batterijen teruggeven aan de
  Marstek-firmware (heartbeat-fallback, ook per fase) maakten de entiteitnamen met `\1`, wat een Home
  Assistant-template omzet in een stuurteken (`select.\x01_forcible_charge_discharge`), waardoor de aanroep faalde.
  De namen worden nu zonder dat gemaakt. In `hbc_control.yaml` en `hbc_battery.yaml`.
- **Status van de batterijkalibratie** — de kalibratie-automatiseringen faalden met *'Wrapper object' has no
  attribute 'startswith'* zodra een kalibratie een status had: Home Assistant had de opgeslagen status al omgezet in
  een dictionary. Beide vormen worden nu afgehandeld (`hbc_battery.yaml`).
- **Kleinere logfouten bij het starten** — de release-check logt geen *value_json is undefined* meer als GitHub
  zonder JSON antwoordt; `sensor.hbc_round_trip_efficiency` is *unknown* in plaats van de tekst "unknown" tot er 7
  dagen gegevens zijn; *HBC CAPTAR: default per region* stopt niet meer als het meldingsscript nog niet klaar is.
- **View Fasebewaking toonde een overdracht die nooit kwam** — de Phase monitor koos na een stille fase zelf een
  batterij (de volste), terwijl de regellus terecht de batterij hield die hij had (SoC-verschil onder *SoC delta*). De
  monitor toont nu de keuze van de regellus (de *HBC+ phase planner* deelt die in `hbc_phase_plan`), met de passende
  reden (*kept: SoC gap 2 % < 5 %*). Alleen weergave; aan wat de batterijen doen verandert niets.
- Price met Batterijplan: als Batterijplan de dure stand op *Sell* zette voor een terugleverkwartier, waardeerde Price
  de dure kant tegen de terugleverprijs en vond het geen paar meer, dus verdwenen alle markeringen (en daarmee de
  prijsklassen waarop Batterijplan stuurt). Zolang Batterijplan stuurt, telt de dure kant nu altijd tegen de
  inkoopprijs, zoals Batterijplan zelf ook doet, en wordt de stap van de verbruiksvoorspelling overgeslagen. Zonder
  Batterijplan verandert er niets.
- Dashboard: de historiegrafiek onder *Nu* vroeg 3 minuten historie op en faalde (*Invalid start_time*) als de klok
  van de browser meer dan 3 minuten voorliep; hij toont nu 6 minuten. De notities op de view *Batterijen* linkten naar
  een pagina die niet bestaat, en drie koppen gebruikten een icoon dat alleen bestaat als Batterijplan geïnstalleerd
  is.
- **Package laadde niet: duplicate key 'exclude'** — vier packages (kalibratie, verbruiksvoorspelling, fasebewaking en
  besparing) hadden elk een eigen `recorder: exclude:` naast `hbc_control.yaml`. Home Assistant staat die sleutel maar
  in één package toe, dus weigerde het `hbc_control.yaml` (*Setup of package 'hbc_control' failed: integration
  'recorder' has duplicate key 'exclude'*). Alle recorder-uitsluitingen van HBC+ staan nu in `hbc_control.yaml`, samen
  met `sensor.hbc_marketplace` en `sensor.hbc_apps`.
- Price: een tariefbron met de naam *Grid Clock feed*, *Grid Clock BE* of een andere naam die met *Grid Clock* begint,
  gaf geen prijzen; hij leest nu de Grid Clock-feed.
- Verbinding met Home Assistant kwijt: elke node die HA aanroept, faalde met `NoConnectionError` en werd gelogd als
  *Unhandled exception*-fout, meestal eerst van *HBC+ Strategy Timed >> Render settings* (het verversen van zijn
  instellingen elke 30 s), zodat de melding naar Timed wees. Het is nu ÉÉN waarschuwing per storing, *No connection to
  Home Assistant since HH:MM*, elke 5 minuten herhaald zolang het duurt, met een *Fix*-tip; *Once per (re)connect*
  (tabblad Start) ruimt hem op zodra HA weer draait. Timed slaat het verversen van zijn instellingen over zolang er geen
  verbinding is (nieuwe node *HA connected?*) en blijft de laatste instellingen gebruiken.
- Korte onderbrekingen van de verbinding met Home Assistant (HA even te druk, een websocket die opnieuw verbindt)
  geven geen waarschuwing meer: *HBC+ health* waarschuwt pas als de verbinding 3 minuten weg is, daarna elke
  5 minuten, en noemt de node die het als eerste zag. Charge deadline (*Render settings*, elke 30 s) en de
  PID-instellingen (*Read PID settings*, elke 60 s) slaan hun verversing nu ook over zolang er geen verbinding is
  (nieuwe nodes *HA connected?*).
- Dashboard, PID-regeling: de grafiek *PID-analyse* kon *Unable to load history: Invalid start_time* tonen. Hij vroeg
  maar 90 s historie op (`hours_to_show: 0.025`), en Home Assistant weigert een starttijd die later ligt dan zijn eigen
  klok, dus een browserklok die meer dan 90 s voorliep op de HA-server brak de grafiek. Hij toont nu 6 minuten
  (`hours_to_show: 0.1`).
- **Besturingsmodus zette de strategie niet om** — een besturingsmodus kiezen (bijvoorbeeld *Manual – Stop*)
  schreef de strategie alleen als die afweek van de opgeslagen basis, en die kan achterlopen (bijvoorbeeld nadat
  Node-RED niet draaide); de strategie bleef dan op *Self-consumption*. Hij schrijft nu ook als de lopende strategie
  afwijkt.

### Documentatie
- Nieuw: `docs/installation.en.md` en `docs/installatie.nl.md`, een aparte installatiehandleiding (na feedback van een v1.3-tester): de vereisten samengevoegd tot één checklist met per onderdeel hoe je het installeert (ook MQTT en Node-RED), kortere stappen, en de secties over de arbiter, meldingen en beveiliging verplaatst naar de gebruikershandleiding.
- Elke info-pop-up op het dashboard eindigt met een link naar het bijbehorende stuk van de gebruikershandleiding (op
  het Nederlandse dashboard naar de Nederlandse handleiding).
- Nieuw: `docs/hbc-plus-for-dummies.en.md` en `docs/hbc-plus-voor-dummies.nl.md`, *HBC+ for dummies* / *HBC+ voor
  dummies*: wat HBC+ doet, wat je nodig hebt, installeren in zes stappen, overstappen van HBC, dagelijks gebruik
  (controller, control modes, badges, kleuren van de vakken, views), problemen oplossen, bijwerken en een woordenlijst,
  in gewone taal. Gelinkt vanuit beide README's en beide handleidingen.
- De installatie in de gebruikershandleiding (Engels en Nederlands) is opgesplitst in routes: *Nieuwe installatie*
  (met de stappen in het kort), *Overstappen van HBC* (met je bestanden voor en na) en *HBC+ bijwerken*, en een nieuw
  stuk *Waar de bestanden komen* toont de mapindeling in Home Assistant (`packages/hbc_config.yaml`,
  `packages/hbc_plus/`, `www/hbc-plus/`). Stap 2 begint nu met de regel `packages:` in `configuration.yaml`. De
  snelstart in de README toont dezelfde indeling.
- README, gebruikershandleiding (Engels en Nederlands) en `node-red/README.md` beschrijven v1.3: de nieuwe
  dashboardindeling, onderdelen en meldingen, de entiteiten van de update- en versiecheck in de configuratiereferentie,
  problemen oplossen voor de updatemelding en testmeldingen, optionele vereisten (zonneprognose, Workday). Nieuwe
  release notes `docs/release-notes/v1.3.md`, ook in het Nederlands (`v1.3.nl.md`), een Nederlandse README
  (`README.nl.md`, ook in de release-zip) en deze Nederlandse changelog (`CHANGELOG.nl.md`).

### Bijwerken vanaf 1.2
Verwijder elk HBC+-packagebestand van 1.2 uit de map `packages/` van HA, behalve je eigen `hbc_config.yaml`, en
kopieer de map `packages/hbc_plus/` (zes bestanden) op zijn plaats; verwijder de oude HBC+-tabbladen en importeer
`node-red/hbc-plus-all-flows.json`, installeer **fold-entity-row** en **browser_mod** via Marketplace en plak het
dashboard opnieuw (`dashboards/hbc_plus.nl.yaml` of `hbc_plus.yaml`; nieuwe indeling; *Dashboard mode* staat aan na
een herstart, zet hem uit om alle instellingen te zien). Had je een eigen notify-actie ingesteld? Zet die bij
*Meldingsdoelen* en druk op *Stuur een testmelding*. Alle stappen: *Bijwerken vanaf v1.2* in de
gebruikershandleiding. Draai daarna één keer de zelftest (*Batterijen* → *Fasetest batterijen*).

## [1.2.2] – 24 november 2026

De fasebewaking op *Monitor* zet de batterijen niet meer stil; alleen *Enforce* doet dat. De Node-RED-flows zijn
ongewijzigd (nog steeds v1.2.1): je hoeft ze niet opnieuw te importeren.

### Gewijzigd
- Fasebewaking op *Monitor*: een fase die overbelast bleef met de batterijen als meeveroorzaker, schakelt niet meer
  naar *Full stop*. Op *Monitor* schrijft de automatisering *HBC+: Full stop when a phase stays overloaded by the
  batteries* nu alleen naar het logboek en meldt ze wat ze gedaan zou hebben (*HBC+: phase overload (Monitor)*);
  *Full stop* volgt alleen op *Enforce*. De notitie op de view Phase guard zegt dat nu ook.
  Kopieer `packages/hbc_phase_guard.yaml` opnieuw en plak het dashboard opnieuw.

## [1.2.1] – 21 november 2026

Fixes voor een nieuwe installatie, een aparte schakelaar *Pricing List* op de view Prices, en duidelijkere
installatiestappen.

### Gewijzigd
- View Prices: de badge *Insights mode* heet nu **Pricing List** (`input_boolean.house_battery_control_show_price_list`,
  nieuw). Hij toont of verbergt alleen de prijslijst (*Price marks visualisation*) en zet Insight mode (Logging
  *Live*) niet meer aan. Kopieer `packages/hbc_control.yaml` opnieuw en plak het dashboard opnieuw.

### Opgelost
- Nieuwe installatie: Self-consumption logde bij elke tick *Controller disabled — all PID gains are 0*. Het script
  *HBC+ phase guard: apply defaults* kiest nu ook de PID-preset *Safe* en zet zijn waarden (Kp 0.3, Ki 0.3, Kd 0.1).
- Nieuwe installatie: het dashboard bleef *Step 3 — Setup Node-RED* tonen nadat de flows gedeployed waren. Node-RED
  zette `input_boolean.house_battery_control_has_node_red` maar één keer aan, 2 s na de deploy, vaak voordat het met
  Home Assistant verbonden was. Het doet dit nu ook elke keer dat het (opnieuw) verbindt (tabblad *HBC+ Home Battery
  Start*).
- View Prices: de prijslijst en de link *Using the dynamic strategy* bleven verborgen als de Marketplace
  `update.cheapest_energy_hours_update` als unknown of unavailable meldde, wat bij een nieuwe installatie vaak
  gebeurt.

### Documentatie
- Installatie: nieuw stuk *Voor je begint — installeren via Marketplace* (Cheapest Energy Hours, card-mod,
  apexcharts-card); card-mod staat nu bij de vereisten.
- Vereisten als opsomming, in de gebruikershandleiding en in een nieuw stuk *Vereisten* in de README.
- De dashboard-URL moet `home-battery-control-plus` zijn, anders leiden de knoppen die andere views openen nergens
  heen.

### Bijwerken vanaf 1.2.0
Kopieer `packages/hbc_control.yaml` en `packages/hbc_phase_guard.yaml` opnieuw, controleer de configuratie en herstart
HA. Verwijder de oude HBC+-tabbladen in Node-RED, importeer `node-red/hbc-plus-all-flows.json` en deploy. Plak
`dashboards/hbc_plus.yaml` opnieuw. Logt Self-consumption *Controller disabled*, kies dan de PID-preset *Safe* op de
view PID Control.

## [1.2.0] – 20 november 2026

Klaar voor het einde van de salderingsregeling in Nederland op 1 januari 2027: vanaf dan levert een teruggeleverde kWh
minder op dan een afgenomen kWh kost. Met de standaardinstellingen gedraagt v1.2 zich precies als v1.1.

### Toegevoegd
- **Grid Clock-feed** (F6) — de *Tariff data source* *Grid Clock* heeft nu all-in inkoop- en terugleverprijzen per
  kwartier voor je eigen leverancier, uit de openbare bestanden op `cdn.gridclock.eu`. Geen account, token of
  registratie; alleen de zone en de korte naam van de leverancier staan in het verzoek. Leverancier en (België)
  netbeheerder kies je op de view Prices, en ze blijven bewaard na een herstart. Nieuw package `hbc_gridclock.yaml`,
  status in `sensor.hbc_grid_clock_feed`.
- **Inkoop- en terugleverprijs** (F7) — elk kwartier heeft een terugleverprijs naast de inkoopprijs. Dynamic waardeert
  *Sell* tegen de terugleverprijs; nieuw `sensor.hbc_energy_export_price_now`, de tegel *Sell now* en een
  terugleverlijn in de prijsgrafiek.
- **Prijsbewaking** (F8) — stopt bij negatieve prijzen met terugleveren en laadt in plaats daarvan (Off / Monitor /
  On, standaard Off), met signalen voor een PV-begrenzer (`binary_sensor.hbc_pv_curtail_advised`). Nieuw package
  `hbc_price_guard.yaml`. *On* alleen met de tariefbron *Grid Clock*; gaat nooit boven *Full stop* of de
  EV-stoptrigger.
- **Logo** — het HBC+-logo in de dashboardkop en de README. Nieuwe map `www/hbc-plus/`: kopieer die naar de map `www/`
  van HA. Alle logobestanden (SVG en PNG) staan in `assets/logo/`.

### Gewijzigd
- Dynamic: *Price split* geeft elke bron een terugleverlijst (teruglevering = inkoop zonder de feed); markeringen
  hebben `sell` en `neg`.
- Start, Timed, Charge en Sell passen de prijsbewaking toe; Charge heeft een nieuw *Price goal*.
- Alle flowtabbladen heten *v1.2*; de teksten *How this flow works* beschrijven de wijzigingen van v1.2.
- Dashboard: nieuwe tabbladindeling in de volgorde waarin je ze gebruikt: Overview, Prices, Charge & Sell, Timed &
  Dynamic, Phase guard, PID Control, Batteries, Settings en Logging; de adressen van de views blijven gelijk.
  Inkoop-/terugleveringstegels, terugleverlijn, een stuk prijsbewaking en een prijsbewakingsmelding op de Overview.
- De tariefbron *Grid Clock* leest de Grid Clock-feed in plaats van de Grid Clock-integratie; de integratie en zijn
  automatisering in `hbc_config.yaml` zijn niet meer nodig.
- Charge Deadline: *Deadline required power* en *HBC battery fleet SoC* tonen *unknown* zonder logfout als ze geen
  waarde hebben (eerder: *Received invalid sensor state: unknown … expected a number*).
- `hbc_config.yaml`: nette P1-aliassjablonen om aan te zetten (optie A: andere sensornamen, optie B: afname en
  teruglevering per fase, bijv. DSMR in kW); de bijwerkstappen houden je eigen kopie. Installatiestap 2 (view Settings)
  legt beide uit.

### Bijwerken vanaf 1.1
Kopieer alle packages behalve je eigen `hbc_config.yaml` (nieuw: `hbc_gridclock.yaml`, `hbc_price_guard.yaml`) en de
nieuwe map `www/hbc-plus/` naar de map `www/` van HA, verwijder de oude HBC+-tabbladen en importeer
`node-red/hbc-plus-all-flows.json`, plak het dashboard opnieuw (nieuwe tabbladindeling). Gebruikte je *Grid Clock* als
bron? Die blijft gekozen en leest nu de feed: kies je leverancier. Alle stappen: *Bijwerken vanaf v1.1* in de
gebruikershandleiding.

## [1.1.0] – 16 november 2026

Veiliger als er iets misgaat.

- **Robuustheid (R5–R12):** heartbeat alleen na een goede regelcyclus en niet meer ongedaan gemaakt door de Master
  Switch; vastgehouden waarden en gecontroleerde setpoints (geen NaN naar de batterijen); waarschuwingen en fouten
  altijd gelogd en gepubliceerd naar `sensor.hbc_health` met een melding; fail-safe fasebewaking op *Enforce*; Home
  Assistant schakelt naar *Full stop* als de batterijen een fase overbelast houden; een batterij die opdrachten negeert,
  wordt gemeld.
- **Beveiliging (S1–S3):** heartbeat beoordeeld op het moment dat HA hem ontving; een melding als een
  veiligheidsinstelling van de fasebewaking verandert; testknoppen verwijderd uit de live-flows.
- **Performance (P5–P8):** drukke fasesensoren uit de database, rustigere output-failsafe, lichtere regellus, Dynamic
  rekent één keer opnieuw, 3 s na de laatste instellingswijziging.
- **Dashboard:** vaste viewpaden en links (`/home-battery-control-plus/<view>`).
- **Flows:** tabbladnamen eindigen op v1.1; `node-red-node-smooth` is niet meer nodig.

## [1.0.0]

Eerste zelfstandige release van HBC+, gebouwd op HBC van CodeBob: de fasebewaking voor twee batterijen per fase, de
Strategy arbiter, Battery Oscillation Guard, Charge Deadline, de HA-heartbeat-fallback en de wijzigingen B1–B8, R1–R4,
P1–P4, F1–F5 en E1–E4 (zie *Verbeteringen in HBC+* in de gebruikershandleiding).
