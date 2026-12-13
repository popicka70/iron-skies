# Regional Inventory of WW2 Military Airfields Across the Iron Skies Map (1940–1945)

This inventory divides the entire Iron Skies map (`25°–72° N`, `25° W–45° E`, covering both `europe-1944` and `--globe` `europe-geodetic-1944` `26°–64° N, 14° W–42° E`) into **12 macro-regions**.

To stay both historically faithful and performant without cluttering the Kneeboard or Launcher, airfields are classified into **3 operational tiers**:
- **Tier 1 (Hero / Strategic & Famous Sector Bases, ~140 total):** Major permanent multi-runway hubs, Battle of Britain sector stations, RAF Class A / 8th AF bomber bases, major *Fliegerhorste*, *Operation Frantic* / Soviet main bases, Malta/Crete/Foggia/North Africa anchor bases.
- **Tier 2 (Regional Operational Stations, ~380 total):** Secondary wartime stations, coastal/maritime bases, neutral air-defence hubs, Balkan/Central European/Nordic operational fields.
- **Tier 3 (Forward ALGs, Desert LGs & Field Strips, ~500 total):** Representative Normandy/Continental `B-`/`A-`/`Y-`/`R-` ALGs, Western Desert numbered `LG-` strips, Corsica "USS Corsica" strips, and Eastern Front *polevye aerodromy* spaced cleanly (`>= 8–12 km` separation except authentic tight complexes like Foggia/Malta/Normandy beachhead).

---

## Summary Allocation Across the 12 Macro-Regions

| # | Macro-Region | Mapped Structure Regions (`theatres/`) | Est. Real 1940–45 Total | Target Tier 1 | Target Tier 2 | Target Tier 3 | Target Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | UK & Ireland | `england-southeast`, `england-wales`, `scotland-north-england` | ~700+ (300–400+ major) | 28 | 62 | 45 | **135** |
| 2 | France & Low Countries | 11 French regions, `low-countries`, `wallonia-ardennes` | ~800+ | 20 | 55 | 75 | **150** |
| 3 | Germany & Austria | `germany-{north,central,south-austria}`, `rhine-ruhr`, `saar-pfalz`, `upper-rhine` | ~900+ | 20 | 50 | 45 | **115** |
| 4 | Poland, Czechia, Slovakia & Hungary | `poland-{west,east}`, `czechia`, `hungary-slovakia` | ~450+ | 10 | 32 | 38 | **80** |
| 5 | Scandinavia, Finland & Iceland | `denmark-norway`, `finland-south`, `karelia-isthmus`, `scandes-*`, `iceland` | ~220+ | 10 | 32 | 33 | **75** |
| 6 | Italy, Sicily, Sardinia & Corsica | `italy-north`, `italy-central-south`, `med-islands` | ~250+ | 12 | 34 | 44 | **90** |
| 7 | Malta, Greece, Crete & Aegean | `greece`, `med-islands` | ~90+ | 6 | 14 | 15 | **35** |
| 8 | Balkans, Romania & Bulgaria | `balkans-romania`, `balkans-south`, `yugoslavia-nw` | ~200+ | 6 | 22 | 27 | **55** |
| 9 | Baltics & Belarus | `baltics`, `belarus` | ~350+ | 5 | 18 | 32 | **55** |
| 10 | Ukraine, Moldova & Western/NW Russia | `ukraine-{west,south,east}`, `moldova`, `russia-{west,northwest,svir}` | ~2,500+ (incl. *polevye*) | 10 | 35 | 85 | **130** |
| 11 | North Africa (Morocco → Egypt) | `algeria-morocco`, `tunisia`, `libya`, `egypt-delta` | ~450+ (250+ LGs alone) | 11 | 22 | 52 | **85** |
| 12 | Iberia, Switzerland & Gibraltar | `iberia-central`, `cantabrian`, `sierra-nevada`, `pyrenees` | ~120+ | 4 | 16 | 5 | **25** |
| **Total** | **Entire Iron Skies Map** | **All 49 structure regions + outer globe/continental** | **~7,000–10,000+** | **142** | **392** | **496** | **1,030** |

---

## 1. UK & Ireland (1940–1945)
- **Operational profile:** Battle of Britain Fighter Command Sector Stations (No. 10, 11, 12, 13 Groups), Bomber Command Class A hubs (Lincolnshire ~50 stations, Yorkshire, East Anglia ~70–100+ RAF + 8th AF stations), Coastal Command (Cornwall, Wales, Scotland, Northern Ireland), Emergency FIDO strips (Manston, Woodbridge, Carnaby), and neutral Irish Air Corps (Baldonnel).
- **OSM/Terrain pitfalls:** Former London-ring fields (Croydon, Hendon, Hornchurch, Heston) are heavily urbanized in modern OSM (`IsInClearZone` + multi-runway clear fan required); Scottish/Welsh valleys require DEM slope clamping.

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `raf-biggin-hill` | RAF Biggin Hill *(existing)* | UK | 51.3308 | 0.0325 | 1940–45 | RAF 11 Grp | `raf-fighter-sector` | 2-rwy cross (1,400 m; Sector Station) |
| `raf-kenley` | RAF Kenley | UK | 51.3036 | -0.0950 | 1940–45 | RAF 11 Grp | `raf-fighter-sector` | 2-rwy paved (1,050 m; chalk Downs) |
| `raf-hornchurch` | RAF Hornchurch | UK | 51.5386 | 0.2047 | 1940–45 | RAF 11 Grp | `raf-fighter-sector` | Oval grass → paved 1,250 m |
| `raf-tangmere` | RAF Tangmere *(existing)* | UK | 50.8458 | -0.7064 | 1940–45 | RAF 11 Grp | `raf-fighter-sector` | 2-rwy tarmac/grass (1,450 m) |
| `raf-northolt` | RAF Northolt | UK | 51.5531 | -0.4183 | 1940–45 | RAF / Polish 303 | `raf-fighter-sector` | 2-rwy tarmac/concrete (1,680 m) |
| `raf-debden` | RAF Debden | UK | 51.9917 | 0.2706 | 1940–45 | RAF / USAAF 4th FG | `raf-fighter-sector` | 3-rwy concrete/tarmac (1,600 m) |
| `raf-duxford` | RAF Duxford *(existing)* | UK | 52.0908 | 0.1319 | 1940–45 | RAF 12 Grp / USAAF 78th FG | `raf-fighter-sector` | Concrete/grass (1,400 m) |
| `raf-manston` | RAF Manston *(existing)* | UK | 51.3422 | 1.3461 | 1940–45 | RAF / FIDO Emergency | `raf-bomber-class-a` | Emergency FIDO wide strip (2,740 m × 228 m) |
| `raf-woodbridge` | RAF Woodbridge | UK | 52.0878 | 1.4008 | 1943–45 | RAF / FIDO Emergency | `raf-bomber-class-a` | Emergency FIDO wide strip (2,740 m × 228 m) |
| `raf-carnaby` | RAF Carnaby | UK | 54.0608 | -0.2617 | 1944–45 | RAF / FIDO Emergency | `raf-bomber-class-a` | Emergency FIDO wide strip (2,740 m × 228 m) |
| `raf-coningsby` | RAF Coningsby *(existing)* | UK | 53.0931 | -0.1661 | 1940–45 | RAF 5 Grp (617 Sqn) | `raf-bomber-class-a` | 3-rwy Class A triangle (1,830/1,280/1,280 m) |
| `raf-scampton` | RAF Scampton | UK | 53.3078 | -0.5508 | 1940–45 | RAF 5 Grp (Dambusters) | `raf-bomber-class-a` | 3-rwy Class A triangle (1,830/1,280/1,280 m) |
| `raf-lakenheath` | RAF Lakenheath | UK | 52.4094 | 0.5611 | 1941–45 | RAF 3 Grp | `raf-bomber-class-a` | 3-rwy Class A triangle |
| `raf-mildenhall` | RAF Mildenhall | UK | 52.3650 | 0.4808 | 1940–45 | RAF 3 Grp | `raf-bomber-class-a` | 3-rwy Class A triangle |
| `usaaf-bassingbourn` | RAF Bassingbourn (Sta. 121) | UK | 52.0967 | -0.0531 | 1942–45 | USAAF 8th AF (91st BG) | `usaaf-heavy-bomber` | 3-rwy Class A concrete triangle |
| `iac-baldonnel` | Baldonnel (Casement) | Ireland | 53.3017 | -6.4511 | 1940–45 | Irish Air Corps | `raf-fighter-sector` | Neutrality patrol grass/paved (1,200 m) |

## 2. France & Low Countries (1940–1945)
- **Operational profile:** 1940 French/BEF grass fields; 1940–44 *Luftflotte 3* fortified Channel & Atlantic Wall *Fliegerhorste* (Abbeville-Drucat, Saint-Omer, Lille, Beaumont-le-Roger, Caen-Carpiquet, Brest-Guipavas, Bordeaux-Mérignac, Brussels-Melsbroek, Eindhoven, Gilze-Rijen, Leeuwarden, Volkel, Florennes, Chièvres); June–September 1944 Allied Overlord/Dragoon `B-`, `A-`, and `Y-` ALGs.
- **OSM/Terrain pitfalls:** `airfield` (Normandy Carpiquet at UTM `700, 5900`) sits ~8 km NE of real `caen-carpiquet` (`49.1733, -0.4500`) and MUST remain untouched for golden-test parity; Dutch polders lie below sea level (`<= 0 m`, verify `GradedAirfieldGround` + waterway exclusions around Schiphol/Leeuwarden).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `airfield` | Normandy — Carpiquet ALG *(legacy)* | France | 49.2728 | -0.3575 | 1944 | Allied / Legacy Ref | `normandy-alg` | 1,200×44 m (`exactLocal` 700, 5900 preserved) |
| `caen-carpiquet` | Caen-Carpiquet *(existing)* | France | 49.1733 | -0.4500 | 1940–45 | Armée de l'Air / LW / RAF | `luftwaffe-fliegerhorst` | Concrete/tarmac (1,400–1,600 m) |
| `alg-b3-sainte-croix` | ALG B.3 Sainte-Croix *(existing)* | France | 49.3189 | -0.5183 | 1944 | RAF 2nd TAF | `normandy-alg` | SMT 1,200 m |
| `alg-a1-saint-pierre-du-mont` | ALG A-1 Saint-Pierre-du-Mont *(existing)* | France | 49.3911 | -0.9472 | 1944 | USAAF 9th AF | `normandy-alg` | SMT 1,400 m |
| `alg-a8-picauville` | ALG A-8 Picauville *(existing)* | France | 49.3947 | -1.4078 | 1944 | USAAF 9th AF | `normandy-alg` | SMT/PBS 1,400 m |
| `abbeville-drucat` | Abbeville-Drucat *(existing)* | France | 50.1417 | 1.8453 | 1940–44 | LW JG 26 / RAF | `luftwaffe-fliegerhorst` | Paved + grass 1,400 m |
| `evreux-fauville` | Évreux-Fauville (ALG B-28) | France | 49.0286 | 1.2197 | 1940–45 | LW / RAF B-28 / USAAF | `luftwaffe-fliegerhorst` | 2-rwy paved (1,600 m) |
| `saint-omer-longuenesse` | Saint-Omer-Longuenesse | France | 50.7275 | 2.2325 | 1940–44 | LW JG 26 | `luftwaffe-fliegerhorst` | Paved + grass (1,300 m) |
| `lille-marcq` | Lille-Marcq / Vendeville (B-57) | France | 50.6872 | 3.0758 | 1940–45 | LW / RAF B-57 | `luftwaffe-fliegerhorst` | 2-rwy paved (1,400 m) |
| `beaumont-le-roger` | Beaumont-le-Roger *(existing)* | France | 49.0944 | 0.7889 | 1940–44 | LW JG 2 / USAAF | `luftwaffe-feldflugplatz` | Grass strip (1,200 m) |
| `brussels-melsbroek` | Brussels-Melsbroek *(existing)* | Belgium | 50.9058 | 4.4795 | 1940–45 | LW / RAF B-58 | `luftwaffe-fliegerhorst` | 2-rwy concrete (1,600–2,000 m) |
| `florennes` | Florennes (ALG A-78) | Belgium | 50.2433 | 4.6458 | 1942–45 | LW NJG 1 / USAAF A-78 | `luftwaffe-fliegerhorst` | 2-rwy concrete (1,650 m) |
| `chievres` | Chièvres (ALG A-84) | Belgium | 50.5758 | 3.8311 | 1940–45 | LW / USAAF A-84 | `luftwaffe-fliegerhorst` | 2-rwy paved (1,600 m) |
| `eindhoven-welschap` | Eindhoven / Welschap (B-78) | Netherlands | 51.4500 | 5.3744 | 1940–45 | LW / RAF B-78 | `luftwaffe-fliegerhorst` | 2-rwy paved (1,600 m) |
| `gilze-rijen` | Gilze-Rijen | Netherlands | 51.5672 | 4.9317 | 1940–45 | LW NJG / RAF | `luftwaffe-fliegerhorst` | 3-rwy concrete/tarmac (1,600 m) |
| `leeuwarden` | Leeuwarden | Netherlands | 53.2286 | 5.7606 | 1940–45 | LW NJG 1 | `luftwaffe-fliegerhorst` | 2-rwy concrete (1,600 m) |
| `volkel` | Volkel (ALG B-80) | Netherlands | 51.6572 | 5.6908 | 1940–45 | LW / RAF B-80 (Tempest) | `luftwaffe-fliegerhorst` | Paved + grass (1,500 m) |
| `venlo-herongen` | Venlo-Herongen *(existing)* | Netherlands | 51.3686 | 6.2122 | 1941–45 | LW NJG 1 / USAAF Y-55 | `luftwaffe-fliegerhorst` | 2-rwy tarmac (1,400 m) |

## 3. Germany & Austria (1940–1945)
- **Operational profile:** ~341 pre-war Reich airfields (Sept 1939: ~64 major *Leithorste*, ~120 *Einsatzhäfen*) expanding past 800+ wartime bases, testing centers (Rechlin-Lärz, Peenemünde), night-fighter / *Reichsverteidigung* hubs (Berlin-Gatow, Tempelhof, Brandenburg-Briest, Cologne-Butzweilerhof, Frankfurt-Rhein-Main, Munich-Riem, Vienna-Aspern, Wiener Neustadt), **40+ Me 262 jet airfields** (Lechfeld, Neuburg, Brandenburg-Briest, Kaltenkirchen), late-war *Autobahn-Notlandeplätze*, and spring 1945 Allied `R-` ALGs.
- **OSM/Terrain pitfalls:** Munich-Riem, Berlin-Tempelhof, Vienna-Aspern, and Cologne-Butzweilerhof are now parks/urban districts in OSM; clear corridors must suppress post-war structures cleanly.

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `rechlin-larz` | Rechlin-Lärz *(existing)* | Germany | 53.3064 | 12.7531 | 1940–45 | LW Erprobungsstelle | `luftwaffe-fliegerhorst` | Paved + circular grass (1,600 m) |
| `berlin-gatow` | Berlin-Gatow | Germany | 52.4744 | 13.1381 | 1940–45 | LW Luftkriegsschule / RAF | `luftwaffe-fliegerhorst` | Concrete/grass (1,600 m) |
| `berlin-tempelhof` | Berlin-Tempelhof | Germany | 52.4736 | 13.4017 | 1940–45 | LW / Civil / USAAF | `luftwaffe-fliegerhorst` | Elliptical grass + paved (1,800 m) |
| `lechfeld` | Lechfeld (R-71) | Germany | 48.1861 | 10.8617 | 1940–45 | LW Me 262 / USAAF R-71 | `luftwaffe-fliegerhorst` | Jet-extended concrete (2,000 m) |
| `neuburg` | Neuburg an der Donau (R-60) | Germany | 48.7117 | 11.2117 | 1940–45 | LW KG 51 / Me 262 | `luftwaffe-fliegerhorst` | Jet concrete (1,800 m) |
| `munich-riem` | Munich-Riem *(existing)* | Germany | 48.1378 | 11.6903 | 1940–45 | LW / JV 44 Me 262 | `luftwaffe-fliegerhorst` | Concrete/tarmac (1,600 m) |
| `hildesheim` | Hildesheim *(existing)* | Germany | 52.1800 | 9.9456 | 1940–45 | LW / USAAF R-16 | `luftwaffe-feldflugplatz` | Grass/paved (1,200 m) |
| `bad-aibling` | Bad Aibling *(existing)* | Germany | 47.8794 | 11.9667 | 1940–45 | LW / USAAF R-79 | `luftwaffe-feldflugplatz` | Grass strip (1,200 m) |
| `vienna-aspern` | Vienna-Aspern *(existing)* | Austria | 48.2247 | 16.5083 | 1940–45 | LW / VVS | `luftwaffe-fliegerhorst` | Tarmac/grass (1,200 m) |

## 4. Poland, Czechia, Slovakia & Hungary (1940–1945)
- **Operational profile:** Pre-war Polish bases (Warsaw-Okęcie, Kraków-Rakowice, Dęblin, Poznań-Ławica, Mielec), Protectorate/Czech Luftwaffe industrial & training hubs (Prague-Kbely, Prague-Ruzyně, Pardubice, Brno), Slovak National Uprising airlift fields (Tri Duby / Sliač, Piešťany, Zolná), and Hungarian/German air defence & Eastern Front staging hubs (Budapest-Budaörs, Ferihegy, Veszprém, Debrecen, Szolnok).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `warsaw-okecie` | Warsaw-Okęcie | Poland | 52.1658 | 20.9672 | 1940–45 | LW / VVS | `luftwaffe-fliegerhorst` | 2-rwy concrete/tarmac (1,600 m) |
| `deblin-irena` | Dęblin | Poland | 51.5514 | 21.8933 | 1940–45 | LW / VVS / Polish AF | `luftwaffe-fliegerhorst` | Paved + grass (1,500 m) |
| `krakow-rakowice` | Kraków-Rakowice-Czyżyny | Poland | 50.0833 | 19.9944 | 1940–45 | LW / VVS | `luftwaffe-fliegerhorst` | Concrete/grass (1,400 m) |
| `prague-kbely` | Prague-Kbely | Czechia | 50.1211 | 14.5431 | 1940–45 | LW (Me 262 assembly/test) | `luftwaffe-fliegerhorst` | Paved + grass (1,500 m) |
| `prague-ruzyne` | Prague-Ruzyně | Czechia | 50.1017 | 14.2633 | 1940–45 | LW (KG(J) 54 Me 262) | `luftwaffe-fliegerhorst` | 2-rwy concrete (1,800 m) |
| `piestany` | Piešťany | Slovakia | 48.6153 | 17.8375 | 1940–45 | Slovak AF / LW / VVS | `luftwaffe-feldflugplatz` | Grass/compacted strip (1,300 m) |
| `tri-duby-sliac` | Tri Duby (Sliač) | Slovakia | 48.6372 | 19.1342 | 1944–45 | Slovak Insurgent AF / VVS | `vvs-polevoy` | Grass/tarmac mountain valley (1,200 m) |
| `budapest-budaors` | Budapest-Budaörs | Hungary | 47.4514 | 18.9800 | 1940–45 | MKHL / LW / VVS | `luftwaffe-fliegerhorst` | Grass/tarmac (1,300 m) |
| `budapest-ferihegy` | Budapest-Ferihegy | Hungary | 47.4394 | 19.2619 | 1942–45 | MKHL / LW / VVS | `luftwaffe-fliegerhorst` | Concrete (1,600 m) |

## 5. Scandinavia, Finland & Iceland (1940–1945)
- **Operational profile:** April 1940 German *Weserübung* airhead fields (Aalborg, Stavanger-Sola, Oslo-Fornebu) expanded into massive Arctic anti-convoy & defense *Fliegerhorste* (Karup/Grove, Gardermoen, Værnes, Bardufoss, Banak at `70.07° N`); Finnish Continuation War & Detachment Kuhlmey bases (Malmi, Utti, Immola, Lappeenranta, Rovaniemi); neutral Swedish *Flygvapnet* (Barkarby, Bromma, Såtenäs, Luleå-Kallax); Allied North Atlantic convoy hubs in Iceland (RAF Reykjavík, USAAF Keflavík/Meeks Field).
- **OSM/Terrain pitfalls:** Fjord/Arctic airfields beyond `64° N` (Bardufoss `69.06° N`, Banak `70.07° N`, Rovaniemi `66.56° N`, Reykjavík `64.13° N`) rely on the continental/mountain terrain stack rather than `europe-geodetic-1944` (`26°–64° N`).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `aalborg-west` | Aalborg West | Denmark | 57.0928 | 9.8492 | 1940–45 | LW *Fliegerhorst* | `luftwaffe-fliegerhorst` | 2-rwy concrete/tarmac (1,800 m) |
| `karup-grove` | Karup (*Einsatzhafen Grove*) | Denmark | 56.2794 | 9.1203 | 1940–45 | LW | `luftwaffe-fliegerhorst` | 2-rwy concrete (2,000 m) |
| `stavanger-sola` | Stavanger-Sola | Norway | 58.8767 | 5.6378 | 1940–45 | LW *Fliegerhorst* | `luftwaffe-fliegerhorst` | 3-rwy concrete (1,800 m; first concrete in Europe) |
| `gardermoen` | Gardermoen | Norway | 60.1939 | 11.1006 | 1940–45 | LW | `luftwaffe-fliegerhorst` | 2-rwy concrete (2,000 m) |
| `bardufoss` | Bardufoss *(north of 64° N)* | Norway | 69.0561 | 18.5403 | 1940–45 | LW (Arctic / Tirpitz) | `nordic-forest-strip` | Timber/paved valley strip (1,600 m) |
| `banak-lakselv` | Banak *(north of 64° N)* | Norway | 70.0667 | 24.9739 | 1940–44 | LW (Arctic convoys) | `nordic-forest-strip` | Timber-plank / gravel (1,500 m) |
| `helsinki-malmi` | Helsinki-Malmi | Finland | 60.2539 | 25.0442 | 1940–45 | Ilmavoimat | `nordic-forest-strip` | 4-way gravel/paved cross (1,400 m) |
| `utti` | Utti | Finland | 60.8964 | 26.9381 | 1940–45 | Ilmavoimat | `nordic-forest-strip` | Forest gravel/turf (1,400 m) |
| `immola` | Immola | Finland | 61.2497 | 28.9036 | 1940–44 | Ilmavoimat / Gefechtsverband Kuhlmey | `nordic-forest-strip` | Forest gravel/turf (1,200 m) |
| `rovaniemi` | Rovaniemi *(north of 64° N)* | Finland | 66.5617 | 25.8308 | 1940–44 | Ilmavoimat / LW | `nordic-forest-strip` | Forest strip (1,400 m) |
| `stockholm-barkarby` | Stockholm-Barkarby (F 8) | Sweden | 59.4158 | 17.8892 | 1940–45 | Flygvapnet (Neutral) | `nordic-forest-strip` | Paved/grass (1,400 m) |
| `iceland-keflavik` | Keflavík (Meeks Field) | Iceland | 63.9850 | -22.6056 | 1942–45 | USAAF / RAF | `usaaf-heavy-bomber` | 2-rwy asphalt/gravel (1,980 m) |
| `iceland-reykjavik` | RAF Reykjavík *(>64° N)* | Iceland | 64.1300 | -21.9406 | 1940–45 | RAF Coastal Cmd | `raf-fighter-sector` | 3-rwy tarmac/PSP (1,500 m) |

## 6. Italy, Sicily, Sardinia & Corsica (1940–1945)
- **Operational profile:** ~100–200 mainland/island *Regia Aeronautica* fields, transitioning after Sept 1943 to two giant Allied strategic/tactical complexes: the **Foggia Airfield Complex** (~30 fields in Apulia for USAAF 15th AF & RAF) and **"USS Corsica"** (17 PSP/graded coastal fields for USAAF 12th AF & French units), while northern Italy operated under RSI/Luftwaffe. Special architectural highlight: Pantelleria's volcanic tuff rock terrain & Sicily's Gerbini 7-strip satellite cluster.

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `guidonia` | Guidonia (*Barbieri*) | Italy | 41.9903 | 12.7408 | 1940–45 | Regia Aeronautica / LW | `regia-aeroporto` | Paved + test strip (1,600 m) |
| `rome-ciampino` | Rome-Ciampino | Italy | 41.7994 | 12.5914 | 1940–45 | Regia Aeronautica / LW / USAAF | `regia-aeroporto` | Tarmac/concrete (1,700 m) |
| `foggia-tortorella` | Foggia-Tortorella | Italy | 41.4853 | 15.6514 | 1940–45 | Regia Aeronautica / USAAF 15th AF | `usaaf-heavy-bomber` | PSP/tarmac heavy bomber (1,850 m) |
| `gerbini` | Gerbini Main (Sicily) | Italy | 37.4644 | 14.8728 | 1940–44 | Regia Aeronautica / LW / USAAF | `med-island-strip` | Tufa/PSP (1,500 m; 7 satellite fields) |
| `comiso` | Comiso (Sicily) | Italy | 36.9917 | 14.6069 | 1940–45 | Regia Aeronautica / LW / RAF | `regia-aeroporto` | Paved (1,500 m) |
| `catania-fontanarossa` | Catania-Fontanarossa | Italy | 37.4672 | 15.0650 | 1940–45 | Regia Aeronautica / LW / RAF | `regia-aeroporto` | Tarmac (1,500 m) |
| `cagliari-elmas` | Cagliari-Elmas (Sardinia) | Italy | 39.2514 | 9.0542 | 1940–45 | Regia Aeronautica / LW / Allied | `regia-aeroporto` | Tarmac/grass (1,600 m) |
| `bastia-poretta` | Bastia-Poretta (Corsica) | France | 42.5525 | 9.4836 | 1943–45 | USAAF 12th AF / FAF | `med-island-strip` | PSP/tarmac (1,600 m) |
| `solenzara` | Solenzara (Corsica) | France | 41.9244 | 9.4056 | 1943–45 | USAAF 12th AF ("USS Corsica") | `med-island-strip` | PSP strip (1,600 m) |

## 7. Malta, Greece, Crete & Aegean (1940–1945)
- **Operational profile:** Malta's besieged fortress triad (**Luqa**, **Ta' Qali**, **Ħal Far**, plus **Safi** dispersal strip & **Gozo** 1943 ALG); Crete's airborne-battlefields (**Maleme**, **Heraklion**, **Kastelli**); mainland Greece (**Eleusis**, **Tatoi**, **Kalamaki/Hellinikon**, **Larissa**); Dodecanese (**Rhodes Maritsa** & **Gadurra**).
- **OSM/Terrain pitfalls:** Malta is small (~27×14 km); Luqa, Ta' Qali, and Ħal Far sit within 5–10 km of each other, so clear-corridor margins must remain tight without swallowing historic villages or steep cliffs (`Ta' Qali` sits in a flat central basin).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `raf-luqa` | RAF Luqa | Malta | 35.8575 | 14.4775 | 1940–45 | RAF / USAAF | `med-island-strip` | 2-rwy limestone/tarmac (1,650 m; stone pens) |
| `raf-ta-qali` | RAF Ta' Qali | Malta | 35.8950 | 14.4208 | 1940–45 | RAF (Hurricanes/Spitfires) | `med-island-strip` | Crushed limestone/PSP (1,200 m; stone pens) |
| `raf-hal-far` | RAF Ħal Far | Malta | 35.8142 | 14.5108 | 1940–45 | RAF / Fleet Air Arm | `med-island-strip` | Crushed limestone/tarmac (1,200 m) |
| `eleusis` | Eleusis (Elefsina) | Greece | 38.0681 | 23.5539 | 1940–45 | RHAF / RAF / LW | `med-island-strip` | Tarmac/limestone (1,600 m) |
| `tatoi-dekeleia` | Tatoi (Dekeleia) | Greece | 38.1094 | 23.7842 | 1940–45 | RHAF / LW / RAF | `med-island-strip` | Limestone/grass (1,300 m) |
| `maleme` | Maleme (Crete) | Greece | 35.5292 | 23.8322 | 1941–45 | RAF / LW (*Fall Merkur*) | `med-island-strip` | Gravel/PSP coastal strip (1,100 m) |
| `heraklion` | Heraklion (Crete) | Greece | 35.3397 | 25.1803 | 1940–45 | RAF / LW | `med-island-strip` | Limestone/tarmac (1,500 m) |
| `rhodes-maritsa` | Rhodes-Maritsa | Greece | 36.3844 | 28.1178 | 1940–45 | Regia Aeronautica / LW | `med-island-strip` | Limestone/tarmac (1,250 m) |
| `rhodes-gadurra` | Rhodes-Gadurra (Kalathos) | Greece | 36.1439 | 28.0689 | 1940–45 | Regia Aeronautica / LW | `med-island-strip` | Graded gravel/earth (1,300 m) |

## 8. Balkans, Romania & Bulgaria (1940–1945)
- **Operational profile:** Ploiești oilfield air-defence ring (**Otopeni**, **Târgșor**, **Pipera**, **Buzău** — ARR IAR-80 & LW JG 52/JG 53 defenders vs 1943 *Tidal Wave* / 1944 15th AF raids), Bulgarian defence bases (**Sofia-Vrazhdebna**, **Karlovo**, **Bozhurishte**), and Yugoslavian 1941 / partisan / Balkan Air Force bases (**Zagreb-Lučko**, **Belgrade-Zemun**, **Mostar**, **Niš**, **Vis** island strip).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `bucharest-otopeni` | Bucharest-Otopeni | Romania | 44.5711 | 26.0850 | 1940–45 | ARR / LW (Ploiești defence) | `luftwaffe-fliegerhorst` | Concrete/tarmac (1,600 m) |
| `zagreb-lucko` | Zagreb-Lučko | Croatia | 45.7667 | 15.8486 | 1940–45 | NDH / LW | `luftwaffe-feldflugplatz` | Grass/compacted strip (1,300 m) |
| `belgrade-zemun` | Belgrade-Zemun | Serbia | 44.8167 | 20.4000 | 1940–45 | VKJ / LW / VVS | `luftwaffe-fliegerhorst` | Paved + grass (1,400 m) |
| `sofia-vrazhdebna` | Sofia-Vrazhdebna | Bulgaria | 42.6950 | 23.4083 | 1940–45 | VNVV / LW / VVS | `luftwaffe-fliegerhorst` | Paved/grass (1,500 m) |

## 9. Baltics & Belarus (1940–1945)
- **Operational profile:** Pre-war Baltic states bases (**Riga-Spilve**, **Tallinn-Ülemiste**, **Tallinn-Lasnamäe**, **Šiauliai/Zokniai**, **Kaunas-Aleksotas**) overrun in June 1941, heavily developed by *Luftflotte 1* & *Luftflotte 6*, and retaken during **Operation Bagration** (June–August 1944) alongside Belarussian fortified hubs (**Minsk-Machulishchy**, **Orsha-Balbasovo**, **Bobruisk**, **Baranovichi**, **Vitebsk**).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `riga-spilve` | Riga-Spilve | Latvia | 56.9911 | 24.0750 | 1940–45 | VVS / LW | `luftwaffe-fliegerhorst` | Paved + grass (1,400 m) |
| `siauliai-zokniai` | Šiauliai (Zokniai) | Lithuania | 55.8939 | 23.3947 | 1940–45 | VVS / LW / VVS | `vvs-airbase` | Concrete/tarmac (1,600 m) |
| `tallinn-ulemiste` | Tallinn-Ülemiste | Estonia | 59.4133 | 24.8325 | 1940–45 | VVS / LW | `vvs-airbase` | Concrete/grass (1,400 m) |
| `minsk-machulishchy` | Minsk-Machulishchy | Belarus | 53.7736 | 27.5772 | 1940–45 | VVS / LW / VVS | `vvs-airbase` | Concrete (1,800 m) |
| `orsha-balbasovo` | Orsha-Balbasovo | Belarus | 54.4400 | 30.2967 | 1940–45 | VVS / LW / VVS | `vvs-airbase` | Concrete/tarmac (1,700 m) |

## 10. Ukraine, Moldova & Western/NW Russia (1940–1945)
- **Operational profile:** Enormous operational theatre: pre-war VVS had ~1,147 bases (~200 concrete) before adding >2,200 field strips in 1941 alone. Includes Leningrad Siege bases (**Gorelovo**, **Levashovo**, **Krasnogvardeysk/Gatchina**), Central Front Luftwaffe bomber hubs (**Seshcha**, **Shatalovo**, **Smolensk-Severny**), Kursk salient (**Oryol**, **Kursk**, **Belgorod**, **Voronezh**), Ukraine & Crimea (**Kyiv-Zhuliany**, **Odessa**, **Sevastopol-Belbek**, **Saki**), and **Operation Frantic** USAAF/VVS shuttle bases (**Poltava**, **Mirgorod**, **Piryatin** upgraded with PSP).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `kyiv-zhuliany` | Kyiv-Zhuliany | Ukraine | 50.4017 | 30.4517 | 1940–45 | VVS / LW / VVS | `vvs-airbase` | Concrete/tarmac (1,600 m) |
| `poltava` | Poltava *(Operation Frantic)* | Ukraine | 49.6269 | 34.4869 | 1941–45 | VVS / LW / USAAF Frantic | `vvs-airbase` | PSP/concrete (1,800 m) |
| `sevastopol-belbek` | Sevastopol-Belbek | Ukraine | 44.6919 | 33.5744 | 1941–45 | VVS / LW | `vvs-airbase` | Paved/compacted (1,600 m) |
| `seshcha` | Seshcha | Russia | 53.7150 | 33.3389 | 1941–45 | LW KG 4/53 / VVS | `vvs-airbase` | Concrete/timber *Knüppeldamm* (1,600 m) |
| `shatalovo` | Shatalovo | Russia | 54.3400 | 32.4733 | 1941–45 | LW / VVS | `vvs-polevoy` | Earth/timber/paved (1,400 m) |
| `gorelovo` | Leningrad-Gorelovo | Russia | 59.7683 | 30.0631 | 1940–45 | VVS PVO | `vvs-airbase` | Paved/snow strip (1,400 m) |

## 11. North Africa: Morocco, Algeria, Tunisia, Libya & Egypt (1940–1944)
- **Operational profile:** Already seeded with **8** airfields in `airfields.json` (`airfield-tunis-el-aouina`, `airfield-tripoli-castel-benito`, `airfield-benghazi-benina`, `airfield-tobruk-el-adem`, `airfield-el-alamein-lg104`, `airfield-cairo-west`, `airfield-algiers-maison-blanche`, `airfield-casablanca-cazes`), which currently fall back to Normandy's green layout (`AirfieldStructureLayout`). Expanding to **~85** airfields captures the **Western Desert LG network (`LG-01`..`LG-251`)**, Cyrenaica forward hubs (**Gambut**, **Gazala**, **Martuba**), Suez Canal staging stations (**Abu Sueir**, **Kabrit**), Egyptian coastal fields (**El Daba**, **Fuka**), Tunisia (**Bizerte/Sidi Ahmed**, **Thélepte**, **Souk el Arba**), and Algeria/Morocco Torch bases (**Oran-La Sénia**, **Tafaraoui**, **Blida**).

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `abu-sueir` | RAF Abu Sueir (LG-205) | Egypt | 30.5722 | 32.0958 | 1940–45 | RAF Middle East | `desert-alg` | Paved/desert hardpan (1,700 m) |
| `kabrit` | RAF Kabrit (LG-213) | Egypt | 30.2458 | 32.4900 | 1941–45 | RAF / SAS Staging | `desert-alg` | Graded sand/PSP (1,600 m) |
| `el-daba` | El Daba (LG-105) | Egypt | 30.9997 | 28.4664 | 1941–43 | RAF / LW | `desert-alg` | Graded desert hardpan (1,400 m) |
| `fuka` | Fuka Complex | Egypt | 31.0667 | 28.5000 | 1941–43 | RAF / LW | `desert-alg` | Graded desert LG (1,400 m) |
| `gambut-lg139` | Gambut / Kambut (LG-139) | Libya | 31.8681 | 24.4847 | 1941–43 | DAF / LW | `desert-alg` | Graded sand/PSP (1,500 m) |
| `gazala-lg149` | Gazala (LG-149) | Libya | 32.1417 | 23.4264 | 1941–43 | DAF / LW | `desert-alg` | Graded desert strip (1,400 m) |
| `martuba` | Martuba Complex | Libya | 32.5250 | 22.7111 | 1941–43 | Regia Aeronautica / LW / DAF | `desert-alg` | Hardpan/tarmac (1,500 m) |
| `bizerte-sidi-ahmed` | Bizerte-Sidi Ahmed | Tunisia | 37.2428 | 9.8100 | 1940–45 | FAF / LW / USAAF | `regia-aeroporto` | Concrete/PSP (1,600 m) |
| `thelepte` | Thélepte | Tunisia | 35.0042 | 8.5936 | 1942–43 | USAAF 12th AF | `desert-alg` | Graded sand/PSP (1,400 m) |
| `oran-la-senia` | Oran-La Sénia | Algeria | 35.6206 | -0.6189 | 1940–45 | FAF / USAAF 12th AF | `regia-aeroporto` | Paved/PSP (1,600 m) |
| `tafaraoui` | Tafaraoui | Algeria | 35.5417 | -0.5333 | 1942–44 | FAF / USAAF 12th AF | `desert-alg` | Graded/PSP (1,500 m) |
| `blida` | Blida | Algeria | 36.5039 | 2.8144 | 1940–45 | FAF / RAF / USAAF | `regia-aeroporto` | Tarmac/PSP (1,500 m) |

## 12. Iberia, Switzerland & Gibraltar (1940–1945)
- **Operational profile:** **Gibraltar North Front** (indispensable British staging runway extending into the bay, `36.1511° N, -5.3497° E`); Swiss Neutrality air defence bases (**Dübendorf**, **Emmen**, **Meiringen** Alpine cavern valley strip, **Payerne**); Spanish Air Force (**Getafe**, **Cuatro Vientos**, **Tablada**); Portuguese Air Force (**Sintra**).
- **OSM/Terrain pitfalls:** Alpine valleys (**Meiringen**) and coastal peninsulas (**Gibraltar North Front**) require precise runway elevation grading and waterway boundary checking so the strip does not carve cliffs or sink into coastal water tiles.

| ID | Name | Country | Lat | Lon | Active | Operators | Profile | Runways / Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `gibraltar-north-front` | RAF Gibraltar (North Front) | Gibraltar | 36.1511 | -5.3497 | 1940–45 | RAF / Allied Ferry | `med-island-strip` | Tarmac/PSP peninsula strip (1,600 m) |
| `dubendorf` | Dübendorf | Switzerland | 47.3986 | 8.6481 | 1940–45 | Swiss Air Force (Neutral) | `luftwaffe-fliegerhorst` | Concrete/grass (1,400 m) |
| `emmen` | Emmen | Switzerland | 47.0922 | 8.3044 | 1940–45 | Swiss Air Force (Neutral) | `luftwaffe-fliegerhorst` | Concrete (1,500 m) |
| `getafe` | Getafe | Spain | 40.2958 | -3.7250 | 1940–45 | Ejército del Aire (Neutral) | `regia-aeroporto` | Paved/grass (1,600 m) |
| `sintra` | Sintra (BA 1) | Portugal | 38.8311 | -9.3394 | 1940–45 | Portuguese AF (Neutral) | `regia-aeroporto` | Tarmac/grass (1,300 m) |
