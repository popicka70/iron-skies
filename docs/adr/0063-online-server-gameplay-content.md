# ADR-0063: Online server gameplay content — operations, planesets, airfields, targets, weather and living AI

- **Status:** Accepted
- **Date:** 2026-12-26
- **Area:** multiplayer, mission, world, ai, traffic, weather, ui
- **Related:** [ADR-0003](0003-maps-and-persistence.md), [ADR-0004](0004-networking.md),
  [ADR-0014](0014-round-earth-world.md), [ADR-0016](0016-destructible-buildings-sync.md),
  [ADR-0022](0022-continental-multi-runway-airfields.md),
  [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md),
  [ADR-0024](0024-realistic-aircraft-visibility-and-spotting.md),
  [ADR-0027](0027-learned-ai-policy-inference-and-format.md),
  [ADR-0029](0029-multilingual-localization-and-radio-comms.md),
  [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
  [ADR-0031](0031-realistic-ai-tactical-flight-formations.md),
  [ADR-0032](0032-continental-railway-network.md),
  [ADR-0033](0033-destructible-ground-vehicles-and-trains.md),
  [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md),
  [ADR-0035](0035-destructible-integrated-aaa-and-radars.md),
  [ADR-0036](0036-realtime-multi-domain-ai-traffic.md),
  [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md),
  [ADR-0039](0039-online-continental-traffic-server.md),
  [ADR-0041](0041-living-weather-and-cloud-light.md),
  [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [ADR-0062](0062-oidc-online-authentication.md),
  [Spec 0127](../specs/0127-online-theatre-operations-and-ready-room.md),
  [Spec 0128](../specs/0128-online-living-ai-tasks-and-gci.md),
  [Spec 0129](../specs/0129-online-logistics-and-dynamic-front.md),
  [Spec 0130](../specs/0130-online-playlist-and-oidc-logbook.md)

## Context

Iron Skies now has a live dedicated `--globe` server (`deploy/server/`), 47+ flyable WW2
aircraft spanning 1940–1945 (fighters, fighter-bombers, dive bombers, medium and 4-engine heavy
bombers, night fighters, and transports), ~1,030 historically dated European and North African
airfields ([ADR-0022](0022-continental-multi-runway-airfields.md)), destructible buildings,
bridges, dams, railways, vehicles, trains, ships, AAA/radars, and strategic hazard complexes
([ADR-0016](0016-destructible-buildings-sync.md), [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md),
[ADR-0032](0032-continental-railway-network.md)–[ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)),
evolving synoptic continental weather ([ADR-0041](0041-living-weather-and-cloud-light.md)), and
an engine-free architecture for online multi-domain AI traffic ([ADR-0039](0039-online-continental-traffic-server.md)).

Yet today's online server is still an M0 free-flight sandbox:

- Connecting drops every player straight into the air around four fixed spawn points with no
  coalition, airfield choice, briefing, or aircraft restriction.
- There are no mission objectives, strategic targets, frontline sectors, victory conditions, or
  mission rotations.
- Online AI traffic, AI bomber raids, patrols, and convoys are not populated yet
  ([spec 0073](../specs/0073-online-continental-traffic.md)).
- A 5-second automatic air respawn removes the incentive to navigate, manage fuel/damage, or
  return to base (RTB).

Without structured gameplay content, players joining the online server have no shared purpose,
no way to find action reliably across a 4,000 × 4,000 km continent, and no role for bombers,
attackers, recon, or transport crews.

### Inspiration from established online combat flight simulators

| Simulator / Server | Proven mechanic worth adopting | Pitfall to avoid |
| --- | --- | --- |
| **IL-2 Great Battles: *Combat Box*** | Curated `3–4 h` historical operations focused in a `200–300 km` Active Operations (AO) box so `10–64` players reliably find fights; airfield-tiered planesets; optional high-altitude air-spawn ingress gates for heavy bombers; varied targets (depots, railyards, bridges, convoys, airfields) with GCI radar callouts. | Static mission files require manual scripting per map and lack persistent multi-day front movement. |
| **IL-2: *Finnish Virtual Pilots Dynamic War* & *Tactical Air War (TAW)*** | Persistent multi-day shifting frontline sectors; supply depots/convoys feed airfield readiness; transport sorties (`C-47`, `Ju 52/3m`) repair fields and capture sectors; finite/replenishing rare-aircraft pools reward safe RTB. | Punitive pilot-death lockouts and long empty flights when server population is low (`< 10` players). |
| **War Thunder Sim: *Enduring Confrontation (EC)*** | Drop-in / drop-out living battle with continuous dynamic sub-missions (AI bomber stream to escort/intercept, AI recon plane, frontline ground battle, convoy interdiction, naval convoy, air-superiority zone). Guarantees immediate, meaningful sorties even for 1–4 players. | Punitive in-game currency repair costs, spawn-point grind, and arcade HUD spotting aids. |
| **DCS World: *Enigma's Cold War*, *Grayflag* & *Contention*** | Clear sector-control & target map in the Ready Room / F10 kneeboard; live EWR/GCI vectors ("Bandits 270 for 45 km, angels 15") so pilots locate combat without arcade icons; SEAD gameplay where destroying enemy radars degrades enemy GCI; SQLite persistence across restarts. | Heavy manual trigger scripts per terrain and weak pacing when player count drops at off-peak hours. |
| **Aces High III / WWII Online** | Continental supply chain (rear factories → rail/road/sea convoys → forward depots → airfields) giving fighters, jabos, heavy bombers, and transports complementary roles in one war. | Spreading `20–64` players across an entire continent with no active AO box leads to 45-minute empty commutes. |

## Decision

**Run the online server around data-driven *Theatre Operations*: focused `200–350 km` frontline
battlefields on the real continental `--globe` map, with an in-server Ready Room & Briefing
Map, airfield-tiered historical planesets, six destructible target classes coupled to living
multi-domain AI traffic, continuous EC-style dynamic sub-missions, evolving synoptic weather,
and radar-driven GCI callouts (zero arcade icons).**

### 1. Focused Theatre Operations on the Continental Map

- An **Operation** is a pure data file under `game/assets/online_operations/<id>.json` (and
  operator drop-ins under `/data/operations/*.json`), requiring zero code rebuilds to author
  or rotate scenarios.
- Each operation anchors an **Active Operations Box (AO)** (`~200–350 km` across) on the real
  WGS84 continent so players reliably encounter each other within `5–12` minutes of takeoff,
  while leaving surrounding Europe/North Africa live for wide flanking or high-altitude bomber
  ingress.
- Each operation specifies:
  - Historical `MissionDate` ([ADR-0022](0022-continental-multi-runway-airfields.md)) and UTC
    start time (advancing `1×` in real time; optional dusk/night raids with searchlights).
  - Two coalitions (`Allies` vs `Axis`, or `Soviet` vs `Axis`) with sector polygons (initialized
    from `frontlines.json` or operation-specific frontline sectors).
  - Active airfields (referenced by canonical `AirfieldCatalog` IDs), planesets, target groups,
    weather profile, AI traffic/tasking budgets, and victory conditions (`duration_s`, default
    `10,800 s` / `3 h`, or coalition ticket depletion / sector capture goal).
- **Two progression modes using the same operation schema:**
  1. **Rotating Operations (Phase 1 default):** When a coalition wins or the `3 h` timer
     expires, the server shows a 60-second debrief summary and rotates cleanly to the next
     operation in the server's playlist.
  2. **Persistent Dynamic Front (Phase 3):** SQLite ([ADR-0003](0003-maps-and-persistence.md))
     persists sector ownership, destroyed facilities, bridge/rail cuts, and airfield stock
     across mission cycles and server restarts; each completed cycle shifts the frontline and
     advances the campaign date.
- **Initial curated operation playlist (leveraging installed Europe + North Africa data):**
  1. *Normandy Breakout (1944-06-20)* — Channel/Normandy AO (first shipped vertical slice).
  2. *Battle of Britain (1940-08-15)* — Southern England & Pas-de-Calais AO.
  3. *El Alamein (1942-10-23)* — Western Desert coastal & desert-ALG AO.
  4. *Eastern Front — Kursk / Belgorod Corridor (1943-07-10)* — VVS vs Luftwaffe AO.
  5. *Ardennes Winter Offensive (1944-12-20)* — Low Countries / Eifel winter AO.
  6. *Defense of the Reich — Ruhr & Rhine (1945-03-15)* — High-altitude strategic bomber & late
     jet/superprop intercept AO.

### 2. Coalitions, Historical Planesets and Airfield-Tiered Allocation

- **Historical planesets per operation & coalition:** Each operation lists permitted aircraft
  IDs and allowed loadouts per coalition, matching the operation's historical date and theatre
  (e.g., `spitfire-mk2a` / `hurricane-mk2b` vs `bf109-f2` / `he111-h16` / `ju88-a4` in 1940;
  `spitfire-mk9` / `p51d-25` / `p47d-25` / `typhoon-1b` / `mosquito-fb6` / `b17g` / `lancaster-b1`
  / `c47` vs `bf109-g6` / `fw190-a8` / `ju88-a4` / `ju52-3m` in June 1944; `me262-a1a` /
  `bf109-k4` / `fw190-d9` / `ar234-b2` vs `spitfire-mk14` / `tempest-v` / `p51d-25` / `b24j` in
  1945).
- **Airfield tiering (prevents ahistorical heavy bombers on 700 m dirt strips and rewards
  realistic staging):**
  - *Forward Strips / ALGs (`30–60 km` from front):* single-engine fighters, fighter-bombers,
    and CAS (`Spitfire`, `Bf 109`, `Fw 190`, `Typhoon`, `Il-2`, `Ju 87`, `Hs 129`, `Po-2`).
  - *Main Tactical Bases (`60–140 km`):* long-range escorts, twin-engine strike/medium bombers,
    and transports (`P-51D`, `P-38J`, `Mosquito`, `A-20G`, `B-25J`, `B-26B`, `Ju 88`, `He 111`,
    `Pe-2`, `Tu-2`, `C-47`, `Ju 52/3m`).
  - *Strategic Rear Bases & Optional Air-Spawn Gates (`120–250 km`):* 4-engine heavy bombers
    (`B-17G`, `B-24J`, `Lancaster`, `Halifax`, `Wellington`) and late-war high-altitude jets /
    interceptors (`Me 262`, `Ar 234`, `Me 163`).
- **Soft scarcity (no punitive pay-to-fly grind):** Workhorse fighters/attackers are unlimited;
  rare or late-war types (e.g. `Me 262`, `Spitfire Mk XIV`, `Tempest V`, `Fw 190 D-9`) and
  heavy-bomber slots use a per-airfield pool that replenishes over time (accelerated by
  surviving supply convoys and transport sorties) and is immediately credited back when a pilot
  lands safely at a friendly airfield (RTB).
- **Coalition balance:** Soft imbalance cap (configurable, default `±3` players) with a session
  side-switch cooldown (e.g. `15 min`) to prevent spy/recon exploits.

### 3. In-Server Ready Room, Briefing Map, Airfields and Spawnpoints

Connecting to an online server no longer drops the player mid-air with a 5-second auto-respawn.
Instead, the client enters an in-server **Ready Room & Briefing Map** (reusing the existing
`KneeboardMapPanel` and `WeatherMapPreview` rendering):

1. **Coalition & Mission Overview:** Live frontline sectors, coalition theatre strength / ticket
   bar, active dynamic tasks, remaining mission clock, and live player roster.
2. **Airfield & Spawnpoint Picker:** Click any active, intact friendly airfield from the
   operation's `ADR-0022` `AirfieldCatalog` set, then choose a valid **spawnpoint**:
   - **Parking / Apron Pad** (cold/warm ramp start, engines idle via `GroundThrottleLatch`).
   - **Runway Threshold** (default tactical start on graded `RunwayGradeProfile`, with
     server-owned slot reservation & clearance check so two aircraft never spawn overlapping).
   - **Optional Air-Spawn Ingress Gate** (enabled per role/airfield in the operation JSON, e.g.
     `4,500–6,000 m` rear ingress gate for 4-engine heavy bombers so crews spend their session
     bombing and defending stations ([ADR-0046](0046-non-pilot-crew-stations-architecture.md))
     rather than climbing for 30 minutes).
3. **Aircraft & Sortie Loadout:** Aircraft filtered to the selected airfield's planeset and
   stock, loadout (`loadouts.json`), fuel percentage (`30–100%`), and gun convergence.
4. **Live Weather & Forecast Tab:** Per-airfield METAR (surface wind/crosswind, visibility,
   cloud base/top, freezing level, runway condition) plus the evolving `Now / +2h / +4h`
   synoptic weather map ([ADR-0041](0041-living-weather-and-cloud-light.md)).
5. **Sortie End & RTB Loop:** On crash, bailout, or full-stop landing at a friendly airfield
   (`Finish Sortie`), the server records the sortie outcome (awarding full RTB credit and
   returning scarce airframes to airfield stock) and transitions the client cleanly back to the
   Ready Room without disconnecting.

### 4. Missions, Targets, Dynamic Sub-Missions and Goals

- **Coalition Victory Bar (Theatre Strength / Tickets):** Each side begins with configurable
  theatre strength (e.g. `1,000` points) and/or target sector count. Destroying strategic
  targets, winning dynamic sub-missions, and capturing frontline sectors drains enemy strength.
- **Six Destructible Target Classes — wired directly to existing Iron Skies subsystems:**
  1. **Strategic Industrial & Supply Nodes ([ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)):**
     Refineries, fuel depots, ammo dumps, factories, railyards (`ISSP` v1 /
     `strategic_facilities.json`). Secondary explosions and 40 km smoke plumes give natural
     visual battle-damage assessment from high altitude.
  2. **Airfield Infrastructure ([ADR-0022](0022-continental-multi-runway-airfields.md),
     [ADR-0016](0016-destructible-buildings-sync.md), [ADR-0035](0035-destructible-integrated-aaa-and-radars.md)):**
     Hangars, fuel tanks, revetments, towers, and flak rings. Heavy airfield damage throttles
     rare-plane replenishment or temporarily closes damaged spawn pads until repaired or
     resupplied.
  3. **Bridges, Dams & Rail Choke Points ([ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md),
     [ADR-0032](0032-continental-railway-network.md)):** Dropping bridge spans or cutting rail
     tracks physically stalls or reroutes enemy AI supply convoys and freight trains.
  4. **Mobile Road Convoys & Articulated Trains ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md)):**
     Supply truck columns, armored spearheads, and freight/troop trains moving between depots
     and the front.
  5. **Maritime Convoys & Coastal Shipping ([ADR-0034](0034-destructible-maritime-vessels-and-submarines.md)):**
     Coastal merchantmen, escort destroyers, river barges, and U-boats on `ISML` v1 lanes.
  6. **Integrated Air Defence & Radars ([ADR-0035](0035-destructible-integrated-aaa-and-radars.md)):**
     Early-warning radars (`Chain Home`, `Freya`, `Würzburg`), searchlights, and flak batteries.
     **Direct tactical effect:** destroying an enemy EWR creates a blind gap in enemy GCI
     reporting across that sector until repaired.
- **Continuous EC-Style Dynamic Task Board (`OnlineMissionDirector`):**
  To guarantee constant, varied goals at every population level, the server maintains `3–5`
  active timed tasks per coalition (shown on the Briefing Map, in-flight Kneeboard `M`, and
  announced via GCI radio):
  - **Bomber Stream — Escort / Intercept:** Periodic AI bomber formation
    ([ADR-0031](0031-realistic-ai-tactical-flight-formations.md)) launches from a rear base
    toward an active strategic target; attackers get an escort task, defenders get an intercept
    task.
  - **Frontline Ground Battle (CAS):** Active armored/vehicle clash in a contested sector;
    close air support shifts the sector bar and triggers capture.
  - **Logistics Interdiction:** Live road convoy, freight train, or coastal ship convoy en
    route to a forward depot or airfield; destroying ≥ 70% cancels that supply delivery.
  - **Aerial Reconnaissance:** Overfly a suspected enemy depot/radar/marshalling yard and RTB
    (or intercept the enemy AI recon aircraft) to reveal exact target pinpoints on the
    coalition kneeboard.
  - **Airfield Resupply & Paratroop Drop:** Fly a `C-47` or `Ju 52/3m` to deliver repair
    supplies to a damaged forward field or drop paratroopers onto a softened frontline sector.
  - **Air Superiority (CAP):** Contest a frontline sector for a timed window to drain enemy
    theatre strength and protect friendly strike flights.

### 5. Weather and Time-of-Day Evolution

- Every operation binds its historical month and climate zone to the living weather system
  ([ADR-0041](0041-living-weather-and-cloud-light.md)): either a curated seasonal preset with
  semi-dynamic seeding or a generated weather situation (`WeatherSituations`), broadcast via
  `TypeWeatherMap = 25` + deterministic seed/clock.
- Weather **evolves continuously** across the `3 h` operation (advecting fronts, burning off
  morning valley fog, shifting runway crosswinds, changing cloud decks and freezing levels),
  forcing real tactical adaptation (cloud cover for bombers, low ceilings shifting fights to
  deck level, icing management) while keeping the Briefing Room forecast (`Now / +2h / +4h`)
  truthful.

### 6. AI-Controlled Traffic, Population Scaling and Authentic GCI

- **Single shared simulation ([ADR-0039](0039-online-continental-traffic-server.md)):** All
  online road convoys, rail freight, maritime shipping, and rear liaison flights run through
  the engine-free `TrafficWorld` (50 km spatial grid + per-area Tier-0 budgets + Channel 3
  `<= 6 KB/s` cap) — never a separate server-only ad-hoc spawner.
- **Mission-coupled AI flights:** Tactical AI bomber streams ([ADR-0031](0031-realistic-ai-tactical-flight-formations.md)),
  recon flights, and CAP patrols fly the exact same 6-DOF flight/damage model with human-like
  `PilotPerception` (cloud LOS, sun glare) and `LearnedPilot` `ISPN` policies
  ([ADR-0027](0027-learned-ai-policy-inference-and-format.md)).
- **Population-responsive AI scaling:**
  - *Low human population (`1–12` players):* Director allocates up to `16–24` Tier-0 AI combat
    aircraft (CAP flights + bomber/escort packages + recon) so even a solo player immediately
    enters a living war.
  - *Medium/High human population (`24–64` players):* AI fighter CAP scales smoothly down toward
    `0–4` so PvP takes center stage, while AI bomber streams, ground convoys, trains, ships,
    and AAA stay active within the `30 Hz` tick (`<= 12 ms` target) and `<= 35 KB/s/client`
    total downstream budget.
- **Authentic GCI instead of arcade HUD markers:** Preserving `owner-preferences.md` (cockpit
  view locked online, zero floating HUD icons), surviving `ADR-0035` radars feed a server-side
  GCI director that broadcasts periodic structured radio vectors (`RadioCommsModel`,
  [ADR-0029](0029-multilingual-localization-and-radio-comms.md), 29 languages) and coarse
  kneeboard sector alerts (e.g. *"Bandits bearing 280, 40 km, angels 15, heading east — large
  formation"*), naturally concentrating players toward real fights and giving SEAD strikes
  genuine value.

### 7. Architecture, Wire Protocol and Phased Rollout

- **Engine-free core (`src/IronSkies.FlightModel/Online/`):** `OperationDefinition`,
  `CoalitionPlaneset`, `OnlineMissionDirector`, `SectorControlState`, `SpawnSlotManager`,
  `OnlineTaskGenerator`, and `OnlineScoreboard` — deterministic, zero per-tick allocations,
  unit-tested headlessly without Godot.
- **Additive wire protocol (`src/IronSkies.FlightModel/Net/OnlineNetProtocol.cs`):** Leaves
  capped `NetProtocol.cs` (`1..29`) and `OidcNetProtocol.cs` (`42..45`) untouched; adds reliable
  Channel 0 messages `46..52`: `TypeMissionBriefing = 46`, `TypeFrontlineState = 47`,
  `TypeObjectiveUpdate = 48`, `TypeSortieRequest = 49` (coalition, airfield, spawnpoint,
  aircraft, loadout, fuel, convergence), `TypeSortieResult = 50`, `TypeGciVector = 51`, and
  `TypeRosterUpdate = 52` (optional `TypeLogbookSnapshot = 53` in Phase 4).
- **Phased delivery (each phase independently playable on the live VPS):**

| Phase | Spec | Scope | Playable outcome |
| --- | --- | --- | --- |
| **Phase 1 — Operations & Ready Room** | [0127](../specs/0127-online-theatre-operations-and-ready-room.md) | Operation JSON schema + *Normandy Breakout* operation; in-server Ready Room & Briefing Map; coalition + airfield + spawnpoint (pad/runway/air-gate) + planeset/loadout/fuel picker; static strategic/airfield/bridge targets; victory tickets; RTB debrief; mission rotation. | Real structured online PvP/PvE sorties with objectives and airfield spawns. |
| **Phase 2 — Living AI & Dynamic Tasks** | [0128](../specs/0128-online-living-ai-tasks-and-gci.md) | Wire `TrafficWorld` ([ADR-0039](0039-online-continental-traffic-server.md), [spec 0073](../specs/0073-online-continental-traffic.md)); EC-style dynamic task board (AI bomber raids, convoys, trains, ships, recon, CAP); pop-scaled AI CAP (`LearnedPilot`); radar-coupled GCI callouts (`ADR-0035` + `ADR-0029`). | Server feels alive at 1 player or 64 players; every aircraft role has live tasks. |
| **Phase 3 — Logistics & Dynamic Front** | [0129](../specs/0129-online-logistics-and-dynamic-front.md) | SQLite persistence across cycles/restarts ([ADR-0003](0003-maps-and-persistence.md)); supply-coupled airfield repair & scarce-plane replenishment; `C-47`/`Ju 52/3m` resupply & paratroop sector capture; shifting frontline sectors. | True multi-day persistent dynamic war. |
| **Phase 4 — Multi-Theatre Playlist & Logbook** | [0130](../specs/0130-online-playlist-and-oidc-logbook.md) | Full 6-operation playlist (1940–1945 Europe & North Africa) with `check_online_operations.py` CI gate and OIDC-keyed ([ADR-0062](0062-oidc-online-authentication.md)) pilot/squadron sortie logbook. | Long-term replayability and community identity across all theatres. |

## Alternatives considered

| Option | Why not |
| --- | --- |
| **Unbounded 4,000 km continental sandbox (all ~1,030 airfields open at once)** | With `10–64` players across Europe, pilots fly for an hour without seeing another human or coordinated objective. Focusing an Active Operations Box while keeping the rest of the continent live gives both density and scale. |
| **Short 15-minute arena deathmatch rounds** | Discards bombers, navigation, weather evolution, logistics, multi-crew gunners, and Iron Skies' 4,000 km real-geodata world; duplicates arcade shooters instead of combat flight sims. |
| **Hand-scripted one-off trigger missions (classic DCS/IL-2 editor style)** | High authoring and maintenance burden per map, brittle when players ignore a trigger, and fails to scale dynamically with player count. Data-driven operations + `OnlineMissionDirector` generate living tasks automatically from real map data. |
| **Arcade HUD markers / global radar icons for spotting** | Violates `owner-preferences.md` realism bar; realistic silhouettes ([ADR-0024](0024-realistic-aircraft-visibility-and-spotting.md)), 40 km target plumes ([ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)), and destructible EWR/GCI radio vectors solve findability authentically. |
| **Separate server-only AI spawner** | Duplicates `TrafficWorld` ([ADR-0039](0039-online-continental-traffic-server.md)) and breaks single-player/online parity and deterministic testing. |

## Consequences

- Gives the online server a coherent, replayable WW2 combat loop covering **every aircraft role**
  (fighters, interceptors, jabos, dive/medium/heavy bombers, recon, and transports).
- Reuses nearly every major world subsystem already built in Iron Skies (`AirfieldCatalog`,
  `WorldDestructionState`, `DamHydrology`, `ISRN`/`ISRD`/`ISML`, `StrategicHazardResolver`,
  `AaaSystem`, `TrafficWorld`, `Formation`, `LearnedPilot`, `WeatherSituations`,
  `RadioCommsModel`, `KneeboardMapPanel`, `SessionPersistenceModel`).
- Keeps server CPU and bandwidth predictable (`<= 35 KB/s/client` across 4 ENet channels,
  `0 B/tick` hot loop) by scaling AI combat slots inversely with human population and sharing
  the 50 km spatial grid of [ADR-0039](0039-online-continental-traffic-server.md).
- Makes [spec 0073](../specs/0073-online-continental-traffic.md) (`TrafficWorld`) a high-leverage
  dependency for Phase 2 and pairs naturally with [ADR-0062](0062-oidc-online-authentication.md)
  (OIDC identity) for cross-session moderation and Phase 4 pilot statistics.
- Requires new Ready Room UI strings across all 29 locales ([ADR-0029](0029-multilingual-localization-and-radio-comms.md))
  and headless multiplayer integration tests covering spawn-slot deconfliction, planeset
  enforcement, target scoring, and mission rotation.
