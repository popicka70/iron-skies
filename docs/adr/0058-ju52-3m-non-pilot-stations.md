# ADR-0058: Junkers Ju 52/3m non-pilot crew and gunner stations

- **Status:** Accepted (implements [ADR-0046](0046-non-pilot-crew-stations-architecture.md); preserves [ADR-0002](0002-flight-model.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), and [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Date:** 2026-12-25
- **Area:** aircraft data, combat, cameras, rendering, art, audio
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [Spec 0107](../specs/0107-ju52-3m-non-pilot-stations.md),
  [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
  [ADR-0045](0045-realistic-weapon-fire-visualization-and-ballistics.md),
  [ju52-3m validation](../../game/assets/aircraft/ju52-3m/validation.md)

## Context

Iron Skies models the **Junkers Ju 52/3m** (`WNr 5074 G6+HU`, 10./TG 4, June 1944; titled
`Junkers Ju 52/3m g4e/g7e` in [aircraft.json](../../game/assets/aircraft/ju52-3m/aircraft.json)
and [validation.md](../../game/assets/aircraft/ju52-3m/validation.md)). Historically, military
Ju 52/3m production evolved from the early **g3e/g4e** bomber-transport (open dorsal `B-Stand`
7.92 mm `MG 15` on a circular *Drehkranz* ring + optional semi-retractable ventral *Topf*/*Puchero*
dustbin housing a second `MG 15` and the `Goerz Gv 219d` mechanical bombsight) to the pure
**g4e** transport (ventral dustbin deleted, single dorsal `B-Stand` `MG 15` with `15 × 75-rd`
*Doppeltrommel 15* drums = `1,125` rounds) and later **g7e / g14e** transports (upgrading dorsal
`B-Stand` to a belt-fed 13 mm `MG 131` and adding two flexible 7.92 mm `MG 15` side cabin window
*Fensterlafetten*, with no bombsight).

Iron Skies' current `ju52-3m` intentionally pairs the **g4e** single dorsal `B-Stand` `MG 15`
([gunners.json](../../game/assets/aircraft/ju52-3m/gunners.json),
[build_ju52.py](../../tools/blender/build_ju52.py)) with the g3e/early g4e utility `Goerz Gv 219d`
bombsight + vertical `DSAC-250` bomb cells ([bombing.json](../../game/assets/aircraft/ju52-3m/bombing.json)),
while omitting the drag-heavy ventral dustbin turret and g7e side-window guns.

Auditing `ju52-3m` uncovered **five concrete simulation and visual defects**:

1. **Spawns immediately locked in `AIRFRAME CUTOUT` (`#8`, `#11`):** `GunnerSystem` initializes
   `dorsal` (`[-180, +180]`) at `startAz = 0°` (dead forward), which lies directly inside its own
   `[1, 0, 0]` `25°` forward occlusion cone — locking the trigger red the instant the player enters
   the station!
2. **Missing vertical tail-fin occlusion:** Current `gunners.json` blocks only straight down
   (`[0, 0, 1]` `55°`) and forward (`[1, 0, 0]` `25°`), completely missing the Ju 52's tall
   `2.63 m` vertical tail fin dead astern (`180°`).
3. **No `75-rd` *Doppeltrommel 15* drum reload:** `gunners.json` fires all `1,125` rounds in a
   single continuous belt, whereas the real `MG 15` emptied each `75-rd` twin saddle drum in
   `~4.5 s` and required a manual drum swap from cabin racks.
4. **100% pitch-black bombardier screen (`#11`):** `bombing.json` sets `hasExteriorCutout: false`
   inside an uncarved corrugated belly floor (`posture: "hatch-prone"`), trapping `--camera
   bombardier` inside a sealed opaque fuselage with only a floating brass bar visible!
5. **Static exterior `B-Stand` & floating camera (`#11`):** `build_ju52.py` builds the dorsal
   `MG 15` under `ExteriorDark`/`EngineIron` (`0` `gun_metal` vertices, zero animated nodes), and
   `GunnerCameraRig` floats `+0.87 m` above the ring with zero corrugated cabin roof, windscreen,
   or `MG 15` visible. Additionally, `ju52-3m/bombing.json` sets `autopilot: "None"`, so leaving
   the pilot seat for either `B-Stand` or `Goerz Gv 219` currently leaves the trimotor completely
   unattended!

## Decision

Lock the Ju 52/3m's canonical **g4e utility-bomber hybrid** configuration, crew manifest,
`75-rd` *Doppeltrommel* reload mechanics, corrected `180°` spawn & tail-fin cutouts, and
corrugated *Wellblech* first-person 3D station interiors under
[ADR-0046](0046-non-pilot-crew-stations-architecture.md).

### 1. Variant lock, crew roster & autopilot handoff

Document and lock `ju52-3m` explicitly as the **Ju 52/3m g4e utility-bomber configuration**
(matching `WNr 5074 G6+HU` NACA-cowled airframe: **1× open dorsal `B-Stand` `MG 15`** + **floor-hatch
`Goerz Gv 219d` bombsight**; no ventral *Topf* dustbin gun and no g7e beam-window guns or `MG 131`
upgrade — those belong to a future dedicated `ju52-3m-g7e` sub-variant if ever added). Three
interactive stations register in `CrewManifest` for the 3–4 man flight crew:

| # | Station ID | `StationKind` | Luftwaffe Role & `CrewMemberId` | `PlanformNormPos` `(x, y)` | `RequiresLeavingPilotSeat` | Autopilot Handoff Behavior |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `Pilot` | *1. Flugzeugführer* (`crew_pilot`) — left flight-deck seat *(2. Pilot / Bordmechaniker on right)* | `(-0.18, +0.34)` | `false` | Manual flight. Option B stick breakout (`>20%` or `F6`) on return from `AutoCrewHandoff`. |
| 2 | `bombardier` | `Bombardier` | *Beobachter / Bombenschütze* (`crew_observer`) — prone corrugated cabin floor hatch (`Goerz Gv 219d`) | `(0.00, +0.08)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`) — critical because `ju52-3m` has `autopilot: "None"` in `bombing.json`! |
| 3 | `dorsal` | `Gunner` | *Bordfunker / Bordschütze* (`crew_radio_op`) — open **B-Stand** dorsal ring (`MG 15`) | `(0.00, -0.06)` | **`true`** | Auto-engages Spec 0069 level `FlightAssist` (`AutoCrewHandoff`). |

### 2. Dorsal `B-Stand` (`Drehkranz D 30`) armament, *Doppeltrommel* reload, kinematics, sight & interrupters

| Stand (`mount`) | Mount Hardware | Weapon & Barrels | Ballistics & Belt | Ammo (rpg / total) & Feed / Reload | Azimuth / Elevation (deg) | Slew (deg/s) | Historical 3D Gunsight | Airframe Interrupters & Occlusion |
|---|---|---|---|---|---|---|---|---|
| **B-Stand** (`dorsal`) | Open circular **Drehkranz D 30** (or `D 52`) traverse rail + pintle cradle + curved forward Perspex slipstream windscreen; manual (`powered: false`, `computingSight: false`) | `1× 7.92 mm MG 15` (1 barrel) | `760 m/s`, `1,000 rpm`, `0.0115 kg`, `lw-mg81-def` | **1,125 rds** = **`15 × 75-rd` *Doppeltrommel 15* twin saddle drums** (`1` fitted + `14` stowed; `4.5 s` drum swap every `75` rounds) | Az `[-180, +180]` (**`startAzimuthDeg: 180` aft!**), El `[0, +85]` | `55 / 60` | **Kreiskorn** spider-web AA ring + front **Windfahnenkorn** wind-vane bead (`WeathervaneRing`) | **Vertical tail fin dead-6** (`[-1, 0, -0.18]` `10°` — `2.63 m` tall fin!); forward cockpit greenhouse & DF loop (`[1, 0, 0]` `25°`); corrugated roof/wing/belly (`[0, 0, 1]` `55°`). |

### 3. First-person 3D interior & exterior visual architecture (corrugated *Wellblech* RLM 02/66, ADR-0015)

- **Dedicated station GLB (`tools/blender/build_ju52_stations.py` -> `game/assets/aircraft/ju52-3m/model/ju52-3m_stations.glb`):**
  - **`Station_dorsal_Root` (`B-Stand`):** Exposed open-air dorsal well set into the signature
    corrugated **40 mm *Wellblech*** roof skin, circular aluminum coaming collar, steel `D 30`
    traverse rail (`TurretYaw_dorsal` -> `TurretPitch_dorsal`), curved forward Perspex slipstream
    windscreen with tubular framing, animated `MG 15` (perforated barrel jacket, axial
    `BarrelRecoil_dorsal_0`, top-mounted swappable `75-rd` `MagazineDrum_dorsal` *Doppeltrommel 15*
    + `ChargingHandle_dorsal`, leather shoulder butt, `Kreiskorn` spider-web AA ring +
    *Windfahnenkorn*, `EyeTrack_dorsal`/`EyeAds_dorsal`), and corrugated RLM 02 interior cabin walls
    below with spare *Doppeltrommel* stowage racks.
  - **`Station_bombardier_Root` (`Goerz Gv 219d` floor hatch):** Authentic corrugated RLM 02 cabin
    interior with prone leather pad, **actually open ventral floor sighting hatch** looking cleanly
    downward at terrain (eliminating the 100% pitch-black uncarved belly from `#11`), detailed
    `Goerz Gv 219d` (`Fl. 52375-1`) mechanical drift/angle optical sight frame & setting dials,
    `EyeTrack_bombardier`, and adjacent vertical `DSAC-250` bomb-cell bulkhead.
- **Exterior GLB updates (`tools/blender/build_ju52.py`):**
  - Carve a clean recessed ventral belly sighting hatch opening matching `bombing.json`
    `opticalFlatBody: [0.80, 0.0, 0.95]` (enabling `hasExteriorCutout: true` without altering the
    accepted ONI 1943 side/top silhouette IoU `0.941 / 0.938`).
  - Re-assign `B-Stand` `MG 15` meshes to `gun_metal` and export articulated
    `ExteriorTurretYaw_dorsal` -> `ExteriorTurretPitch_dorsal` driven by `GunnerSystem`, with
    hideable `ExteriorHideCap_dorsal` meshes under `AircraftVisual.SetActiveCrewStation(...)`.
  - Apply `CockpitRigidView` to both `Station_dorsal_Root` and `Station_bombardier_Root`; retire
    the 2D crosshair in `GunnerSightOverlay`.

### 4. Station-aware acoustics, recoil & licensing

- **Acoustics:** `Station_dorsal_Root` sets `isOpenSlipstream: true` (strong open-air slipstream wind
  roar behind the Perspex windscreen + raw un-muffled 3× BMW 132 radial roar + snappy `MG 15`
  `1,000 rpm` report + distinct *Doppeltrommel* latch/swap clack + tail-fin cutout click).
  `Station_bombardier_Root` uses reverberant corrugated-cabin interior filtering with open belly-hatch
  draft.
- **Licensing (ADR-0015):** `build_ju52_stations.py`, `build_ju52.py`, and GLBs are Protected
  (`LICENSE-ASSETS.md`); JSON and C# remain MIT.

## Historical sources

- *D.(Luft) T. 2052 g3e–g11e Teil 12A: Schußwaffenanlage* (March 1942) & *D.(Luft) T. 2052
  g3e–g8e/Fl Bedienungsvorschrift-Fl*: `B-Stand` `Drehkranz D 30` / `D 52`, `MG 15` `75-rd`
  *Doppeltrommel 15* racks (`10–15` drums = `750–1,125` rds), `Goerz Gv 219d` (`Fl. 52375-1`).
- `ju52archiv.de` (`varianten.htm` & Werknummernliste `WNr 5074 / G6+HU`, 10./TG 4) and
  *Handbook for the Junkers Ju 52/3m* cited in
  [validation.md](../../game/assets/aircraft/ju52-3m/validation.md).

## Alternatives considered

| Alternative | Why rejected |
| --- | --- |
| Convert `ju52-3m` to full late-war `g7e` (`MG 131` dorsal + 2× beam `MG 15` + delete `Goerz Gv 219`) | Breaks existing Spec 0061 `Goerz Gv 219` bombing gameplay (`ju52-3m` is the sole aircraft showcasing the period `Goerz Gv 219` sight!) and contradicts `build_ju52.py`'s already-authored `MG 15` `B-Stand`. Better served by a separate `ju52-3m-g7e` variant later if desired. |
| Add the g3e/early g4e semi-retractable ventral *Topf* dustbin turret | Violates the accepted ONI 1943 blueprint mask (`validation.md`, side IoU `0.941`) and contradicts `WNr 5074` (1944 Western Front transport). |
| Leave `dorsal` spawning at `az = 0°` | Places the player immediately inside the forward `[1, 0, 0]` `25°` occlusion cone (`AIRFRAME CUTOUT`) on entry — must default to `180°` aft. |
| Keep continuous `1,125`-round firing without *Doppeltrommel* reloads | Destroys the defining tactical character of the Luftwaffe `MG 15` (short `4.5 s` `75-rd` saddle-drum bursts requiring disciplined trigger control and reload timing). |

## Consequences

- Fixes both critical `ju52-3m` failures (`100%` pitch-black bombardier screen and occluded `az=0°`
  dorsal spawn), adds authentic `75-rd` *Doppeltrommel* reloads and vertical tail-fin cutouts, and
  protects the trimotor with Spec 0069 level autopilot whenever the pilot leaves the flight deck.
- `ju52-3m_stations.glb` stays `<= 2.5 MB` (ADR-0013) and `0 B/f` in C# simulation.
