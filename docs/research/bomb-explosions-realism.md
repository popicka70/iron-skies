# WW2 Aerial Bomb Explosions — Real-World Physics & Visual Realism Research

- **Date:** 2026-12-18
- **Status:** Complete (pre-implementation research for [Spec 0057](../specs/0057-realistic-bomb-explosions.md))
- **Related:** [Spec 0057 — Realistic bomb explosions](../specs/0057-realistic-bomb-explosions.md), [WW2 Aircraft Armament & Payload Reference](combat-and-armament/aircraft-payloads.md), [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0016](../adr/0016-destructible-buildings-sync.md), [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md), [ADR-0021](../adr/0021-combat-visuals-tracers-and-audio-sync.md)

---

## 1. Executive Summary

Real WW2 aerial bomb detonations look fundamentally different from stylized video-game fireballs. Archival wartime gun-camera film, bomb-assessment photography, and blast physics literature (*Cole*, *Glasstone & Dolan*, *Hopkinson–Cranz* scaling, *US TM 9-1980*, *UK AP 1535*, *Luftwaffe Handbuch*) establish five defining visual truths:

1. **Shockwave before smoke:** An instantaneous blinding actinic flash (`5–40 ms`) drives a supersonic shock front and ground-reflected **Mach stem** that scours a fast low-lying **ground dust ring** (`7–11 · W_eq^(1/3)` m) well ahead of the slower debris and smoke column, accompanied in humid air by a fleeting white **Wilson condensation cloud** (`80–350 ms`).
2. **Brief fireball, dominant soot & ejecta:** A cased high-explosive (HE) fireball is **short-lived** (`~0.14–0.28 · W_eq^(1/3)` s luminous core — under `1 s` for a 500 lb GP bomb) and quickly veiled by opaque carbon soot, soil, and pulverized masonry — never a long-lived `2.6 s` campfire tongue.
3. **Ballistic debris with trailing dust whips:** Shattered steel fragments, soil clods, timber, and masonry arc outward in an **ejecta curtain cone** whose angle depends on casing thickness and fuze delay (`45–65°` GP, `30–50°` HC thin-drum, `75–88°` buried AP/SAP geyser), each heavy chunk leaving a distinct **tapered dust/smoke trail ("rooster tail")**.
4. **Buoyant toroidal plume driven by wind:** Hot detonation gases rise by buoyancy into a **narrow dusty stem** topped by a rolling **toroidal vortex (mushroom) cap** reaching `16–28 · W_eq^(1/3)` m (`~70–310 m` high) and drifting downwind for `25–150+ s`.
5. **Medium- & flammability-gated aftermath:** Water bursts throw tall hollow **aerated white water columns** with concentric foam rings and **zero fire/soot**; bare soil, wet grass, mud, snow, and concrete leave surface-appropriate craters/spalls with **zero sustained fire**; fires ignite **only** when hitting flammable targets (buildings, dry summer woodland, fuel/oil stores, or incendiary/drop-tank fuel) after a `2.5–15 s` blast-snuff kindling delay modulated by surface wetness and rain.

---

## 2. Temporal Anatomy of a Real-World WW2 Bomb Detonation

Every physical stage overlaps smoothly in time, governed by cube-root explosive scaling ($W_{\text{eq}}^{1/3}$, where $W_{\text{eq}}$ is TNT-equivalent filler mass in kg).

| Stage | Time Window (500 lb GP ref.) | Governing Physics | Primary Visual Signature |
|---|---|---|---|
| **0. Impact & Fuze Delay** | `t <= 0` (to `+0.05–11 s` delay) | Kinetic penetration into soil/masonry before booster initiation | Small kinetic dust/spall kick-up; silent pause on delayed GP or AP/SAP bombs |
| **1. Detonation & Actinic Flash** | `0 – 60 ms` | Detonation wave (`7,000–8,000 m/s`) converts solid fill to `>3,000–4,500 K` plasma | Blinding white-yellow flash (`5–35 ms` peak); intense ground/cloud bounce |
| **2. Shockwave, Mach Stem & Wilson Cloud** | `10 – 450 ms` | Supersonic compression front + ground reflection (**Mach stem**) + rarefaction adiabatic cooling | Fast radial ground dust scour ring + ephemeral white **Wilson vapor dome** (humidity-gated) |
| **3. Fireball & Soot Quench** | `0.04 – 0.9 s` (HE) / `3 – 5.5 s` (fuel) | Gas-bubble expansion + oxygen mixing vs casing energy loss & carbon soot condensation | White-hot -> orange -> crimson fissures swallowed rapidly by rolling black/grey soot |
| **4. Crater & Ballistic Ejecta Curtain** | `0.05 – 6.5 s` | Shock spallation & gas excavation hurling casing shards and earth/masonry clods | Expanding cone of earth/debris + **18–48 ballistic chunks trailing dust whips** |
| **5. Buoyant Stem & Toroidal Vortex Plume** | `1.5 – 150+ s` | Rayleigh–Taylor & Kelvin–Helmholtz buoyancy + ambient wind shear | Rising stem feeding a curling cauliflower/mushroom toroidal cap drifting downwind |
| **6. Delayed Secondary Fire** | `2.5 – 15 s` kindle -> minutes | Blast wind snuffs initial flame; residual embers/thermite/oil re-ignite shattered combustibles | Slow smoulder-to-flame build-up **only** on flammable structures, dry woods, or fuel |

### Stage-by-Stage Details

- **Stage 0 — Kinetic Impact & Fuze Delay:** Instantaneous nose fuzes (`0 s` delay) detonate before the bomb nose buries deeply, maximizing above-ground blast and fragmentation. Short-delay (`0.025–0.15 s` for low-level skip/anti-building attacks) and AP/SAP delay fuzes bury `1–4+ m` into earth or penetrate inside masonry/ships first, emitting a small pale kinetic impact puff at `t = 0`, followed by a brief pause and a **tamped subterranean eruption** (heavy vertical heave, greatly suppressed open fireball).
- **Stage 1 — Actinic Flash:** Thermal radiation from the `3,000–4,500 K` compressed gas capsule peaks in milliseconds. In bright midday daylight, exposure compresses the flash into a crisp white-yellow core; at dusk and night it illuminates surrounding clouds, terrain, and bomber bellies from below.
- **Stage 2 — Shockwave, Mach Stem & Wilson Condensation Cloud:**
  - The shock front initially expands faster than sound ($R(t) \propto t^{2/5}$ in the strong-blast regime, decaying toward $c_0 \approx 343\text{ m/s}$ as overpressure drops). Near the ground, the reflected wave merges with the incident wave to form a vertical **Mach stem** wall that tears loose topsoil, dry leaves, or sea spray outward as a **ground dust scour ring** (`7–11 · W_eq^(1/3)` m radius) ahead of the slower main cloud.
  - Immediately behind the positive compression pulse lies a sharp **negative-pressure rarefaction phase**. Adiabatic expansion drops air temperature instantaneously; when ambient relative humidity is moderate-to-high (`>= ~60%` RH — typical maritime, overcast, rain, or coastal European presets), atmospheric water vapor condenses into a smooth, translucent, ghostly white **Wilson condensation cloud** (`3.5–6.5 · W_eq^(1/3)` m radius, lasting `80–350 ms`) that evaporates back to clear air the moment pressure equalizes. In arid conditions (`desert-clear`), the Wilson dome is absent or faint, leaving only the radial sand scour ring.
- **Stage 3 — Fireball & Carbon-Soot Quench:**
  - For **bare** unconstrained TNT, secondary afterburning in air can swell the luminous envelope up to `~8.5 · W^(1/3)` m. For **cased WW2 aerial bombs**, however, `~25–35%` of the explosive energy fractures and accelerates the steel casing, and opaque carbon soot + pulverized earth envelop the gas bubble within fractions of a second.
  - Consequently, cased GP bombs exhibit a visible luminous fireball diameter of **`~2.6–3.6 · W_eq^(1/3)` m** lasting **`~0.14–0.22 · W_eq^(1/3)` s** (`~0.55–0.90 s` for 500 lb GP; `~1.1–1.7 s` for 2,000 lb GP). Thin-walled High-Capacity (`uk-hc-4000`) and aluminized fillings (`Torpex`/`Trialen`) expand to **`~4.2–5.5 · W_eq^(1/3)` m** and burn brighter/longer (`~1.8–2.5 s` for 4,000 lb HC) due to powdered aluminum afterburning.
- **Stage 4 — Crater Excavation & Ballistic Ejecta Curtain:**
  - Apparent soil crater diameter scales as **`~1.3–1.8 · W_eq^(1/3)` m** (roughly `1.4×` wider/deeper for shallow-buried delayed fuzes, `~0.35×` shallow spall mark on concrete runways, and `0 m` on water).
  - The **ejecta curtain** erupts along an azimuthally broken cone reaching **`~10–16 · W_eq^(1/3)` m** peak height. Individual soil clods, masonry chunks, timber splinters, and incandescent casing fragments shoot ahead of the curtain on true parabolic ballistic trajectories (`v_0 ~ 35–140 m/s`), dragging **long, tapering dark/tan dust whips** behind them — one of the single strongest visual cues separating real blast photography from particle blobs.
- **Stage 5 — Buoyant Plume Rise & Toroidal Vortex Cap:**
  - Buoyancy accelerates the hot gas pocket upward (`6–14 m/s` initial rise decaying with entrainment) while aerodynamic drag curls the cap perimeter down and inward into a **toroidal vortex ring** (cauliflower/mushroom head) above a narrower vertical **stem** of drawn-up dust and soot.
  - Stabilized plume top height reaches **`~16–28 · W_eq^(1/3)` m** (`~70–115 m` for 500 lb GP; `~180–310 m` for 4,000 lb HC), bending and shearing downwind under the ambient weather vector for **`25–150+ s`**.
- **Stage 6 — Target- & Weather-Dependent Secondary Fire:**
  - Real HE blast waves **extinguish** exposed flames at `t = 0` via supersonic blast wind and smothering dust. When an HE bomb hits a timber-framed or masonry/urban building, residual sparks and hot fragments take **`2.5–15 s`** to kindle shattered wood, furnishings, or ruptured gas lines as oxygen flows back in.
  - Hits on bare grass pasture, plowed farmland, desert sand, mud, snow, concrete runways, or water produce **zero sustained secondary fire** from conventional HE bombs. Only combustible targets (buildings, dry summer woodland/brush, fuel depots) or incendiary/hydrocarbon ordnance sustain post-blast fires, further attenuated by `WorldSurfaceWeatherModel` surface wetness, active rain, and snow cover.

---

## 3. Hopkinson–Cranz Scaling Across Iron Skies Ordnance

Under **Hopkinson–Cranz cube-root scaling**, linear blast dimensions scale with $W_{\text{eq}}^{1/3}$ and blast/fireball durations scale with $W_{\text{eq}}^{1/3}$ (where $W_{\text{eq}} = M_{\text{fill}} \cdot \text{RE}_{\text{TNT}}$).

> **Note on existing `stores.json` values:** [`game/assets/stores/stores.json`](../../game/assets/stores/stores.json) currently lists `an-m64-500` with `explosiveMassKg: 68.0` (derived from `0.30 lb/lb`, whereas historic US TM 9-1980 500 lb AN-M64 carried `~119–124 kg` TNT/Comp B; `an-m65-1000` is listed at `136.0 kg` vs `~240–270 kg`). The table below scales directly from the current `stores.json` `explosiveMassKg` values so damage goldens stay intact until any deliberate data recalibration, while demonstrating the huge real-world span (`0.88` to `11.08` cube-root scale — a **12.6×** linear range from `r4m-orkan` to `uk-hc-4000`).

| Store ID | Total / Filler (kg) | Chemistry (`RE`) | $W_{\text{eq}}^{1/3}$ | Fireball Dia. (m) | Fireball Dur. (s) | Dust Scour / Shock Vis. Radius (m) | Soil Crater Dia. (m) | Peak Ejecta / Water Col. (m) | Plume Height (m) | Plume Life (s) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `r4m-orkan` (rocket) | 3.85 / 0.52 | RDX/wax (`1.30`) | 0.88 | 2.3 | 0.14 | 6.5 | 1.1 | 7 / 9 | 14 | 10 |
| `hvar-5in` (rocket) | 61.0 / 3.4 | TNT/Comp B (`1.15`) | 1.58 | 4.3 | 0.25 | 12 | 2.1 | 14 / 20 | 26 | 16 |
| `wgr-21` (rocket) | 110.0 / 10.2 | TNT (`1.00`) | 2.17 | 6.1 | 0.35 | 17 | 3.0 | 22 / 29 | 38 | 22 |
| `rp3-60` (rocket) | 44.6 / 12.0 | TNT/RDX (`1.10`) | 2.36 | 6.6 | 0.38 | 19 | 3.3 | 24 / 32 | 42 | 24 |
| `sc-50` (50 kg GP) | 50.0 / 25.0 | Trialen/Amatol (`1.05`) | 2.97 | 9.2 | 0.50 | 25 | 4.3 | 33 / 44 | 56 | 32 |
| `uk-mc-250` (250 lb MC) | 111.0 / 30.0 | Amatol/TNT (`1.00`) | 3.11 | 9.6 | 0.52 | 27 | 4.6 | 35 / 47 | 60 | 35 |
| `an-m57-250` (250 lb GP) | 118.0 / 58.5 | TNT (`1.00`) | 3.88 | 11.6 | 0.65 | 34 | 5.8 | 45 / 60 | 78 | 45 |
| `an-m64-500` (500 lb GP) | 227.0 / 68.0 | TNT (`1.00`) | 4.08 | 12.2 | 0.68 | 36 | 6.2 | 48 / 64 | 82 | 48 |
| `uk-mc-500` (500 lb MC) | 227.0 / 102.0 | Amatol/TNT (`1.00`) | 4.67 | 14.5 | 0.78 | 42 | 7.2 | 56 / 75 | 96 | 56 |
| `an-m65-1000` (1000 lb GP) | 454.0 / 136.0 | TNT (`1.00`) | 5.14 | 15.8 | 0.86 | 46 | 8.0 | 63 / 84 | 108 | 62 |
| `sc-250` (250 kg GP) | 250.0 / 132.0 | Trialen/Amatol (`1.10`) | 5.26 | 17.8 | 0.95 | 48 | 8.2 | 64 / 86 | 112 | 65 |
| `uk-mc-1000` (1000 lb MC) | 454.0 / 204.0 | Amatol/TNT (`1.00`) | 5.89 | 18.5 | 0.99 | 54 | 9.2 | 73 / 98 | 126 | 72 |
| `sc-500` (500 kg GP) | 500.0 / 279.0 | Trialen/Amatol (`1.10`) | 6.75 | 23.0 | 1.25 | 63 | 10.7 | 85 / 115 | 148 | 85 |
| `an-m66-2000` (2000 lb GP) | 930.0 / 498.0 | TNT (`1.00`) | 7.93 | 25.0 | 1.35 | 74 | 12.6 | 102 / 138 | 178 | 100 |
| `sc-1000` (1000 kg GP) | 1002.0 / 530.0 | Amatol/Trialen (`1.05`) | 8.23 | 27.5 | 1.48 | 78 | 13.1 | 106 / 144 | 188 | 105 |
| `uk-hc-4000` (4000 lb HC) | 1814.0 / 1360.0 | Amatol (`1.00`) | 11.08 | 52.0 | 2.15 | 118 | 17.8 | 145 / 205 | 265 | 145 |
| *Proposed SAP 500 lb (delay)* | ~227 / ~32 | TNT/RDX (`1.00`) | 3.17 | 3.5* | 0.30* | 14* | 7.4 | 55 (geyser) | 48 | 35 |
| *Proposed Incendiary (oil/thermite)* | 113–227 / fill | Thermite / gelled oil | n/a | 14–22 (fuel) | 3.5–5.5 | 0–8 | 0–1.5 | Sparks / splash | 35–65 | 40–90 |
| *Full Drop Tank (jettison)* | 20–48 / 100–460 fuel | 100-oct avgas | n/a | 12–24 | 2.8–4.8 | 0 | 0 | Fuel splash | 40–80 | 30–60 |

*\*Delayed-fuze AP/SAP detonating underground vents a narrow vertical geyser with minimal surface fireball/shockwave.*

---

## 4. Bomb Type, Explosive Chemistry & Surface/Medium Matrices

### 4.1 Explosive Filler Chemistry Matrix

| Filler Chemistry | Typical WW2 Ordnance | Flash & Fireball Character | Smoke Plume Color & Composition | Sparks / Embers |
|---|---|---|---|---|
| **TNT** | US GP (`AN-M57/64/65/66`) | Sharp yellow-white flash; brief orange-yellow fireball (`O2`-deficient) | **Heavy, dense black-charcoal carbon soot** | Moderate hot casing shards |
| **Amatol** (`TNT + NH4NO3`) | UK MC/HC (`uk-mc-*`, `uk-hc-4000`) | Bright yellow-orange flash; dirty orange core | **Voluminous dirty grey to brownish-grey** smoke (more oxidized) | Moderate shards + dust |
| **RDX / Comp B** | Late-war GP, rockets (`R4M`, `HVAR`) | Very crisp, intense white-yellow brisant flash; short fireball | **Dark slate-grey** soot, crisp compact cloud | High-velocity bright sparks |
| **Aluminized (`Torpex` / `Trialen`)** | Luftwaffe `SC` anti-ship/HE, UK naval/MC | Blinding white-yellow flash; **brighter, wider, 1.4× longer afterburning fireball** | **Swirling bright white $\text{Al}_2\text{O}_3$ + dark grey soot** | Prominent **white-hot aluminum streamers** |
| **Thermite / Magnesium** | Incendiary clusters (`4 lb` SBC, `AB 250/500`) | **No blast wave**; blinding `>2,000 °C` actinic white/blue-white flares | Thin white-grey MgO vapor + delayed target smoke if ignited | Dense cascading white-gold shower |
| **Hydrocarbon Fuel / Oil** | Oil incendiaries (`AN-M76`), full drop tanks | Low-overpressure deflagration; slow rolling bright-orange `3–5 s` fireball | **Thick, oily pitch-black petroleum soot** | Burning liquid splash pools (`8–20 s`) |

### 4.2 Warhead Class & Fuze Matrix

- **General Purpose (GP, `30–50%` charge ratio) & Medium Capacity (MC, `45–55%`):** Balanced blast wave, casing fragmentation, medium `45–65°` ejecta curtain cone, soil crater, and buoyant mushroom stem/cap.
- **High Capacity / Blockbuster (`uk-hc-4000`, `75–80%` thin steel drum):** Minimal heavy casing fragments; overwhelming atmospheric Mach stem, wide low `30–50°` dust scour, strong Wilson condensation dome, colossal fireball (`~52 m`) and `~265 m` plume.
- **Armor-Piercing / Semi-Armor-Piercing (`AP`/`SAP`, `10–25%` charge ratio, delayed fuze):** High terminal kinetic penetration; `t = 0` emits only a small kinetic dust/spall kick-up, followed after `0.05–0.5+ s` by a **muffled subterranean/interior burst**: steep `75–88°` vertical dirt/masonry geyser, tiny surface fireball (`0.25×`), suppressed air shock, and deep crater/interior roof blow-out.
- **Incendiary (`IncendiaryThermite` / `IncendiaryOil`):** Zero blast crater or Mach stem; disperses intense white magnesium flares or flaming gelled-oil sub-munitions with high target ignition multiplier.
- **HE Rockets (`rp3-60`, `hvar-5in`, `wgr-21`, `r4m-orkan`):** Shallow grazing impact trajectory pitches ejecta slightly forward along the rocket velocity vector; crisp snap flash and fast-clearing `10–24 s` cordite/soot puff.
- **Jettisoned Drop Tanks (`FuelRemainingKg > 5 kg`):** Non-detonating impact ruptures the shell into a rolling orange avgas deflagration (`2.8–4.8 s`) + thick black oil smoke + brief burning fuel puddle; empty tanks (`<= 5 kg`) produce kinetic dust/spall only.

### 4.3 Surface & Target Medium Matrix

| Impact Medium | Primary Ejecta & Color | Crater / Mark | Shock / Surface Interaction | Secondary Fire Eligibility |
|---|---|---|---|---|
| **Soil / Grass / Farmland** | Dark earth clods + tan-brown topsoil dust (`45–65°`) | Deep soil rim + dark pit | Radial brown dust scour ring | **No** (from HE); dry brush only on incendiary |
| **Dry Sand / Desert** | Bright ochre-tan fine silica cloud + wide sand skirt | Wide shallow sand bowl | Wide bright sand Mach-stem ring; no Wilson cloud | **No** |
| **Mud / Wet Soil** | Heavy dark wet clods; suppressed fine dust | Wet dark mud pit | Mud spray ring; high Wilson cloud chance | **No** |
| **Snow / Alpine** | Crisp white-grey powder snow skirt + dark earth/rock core | Dark exposed earth pit ringed by dirty grey snow | White snow powder blow-off ring | **No** (except short oil/avgas pool) |
| **Concrete / Tarmac / Runway** | Pale grey pulverized concrete dust + bright metal/gravel sparks | Shallow pale blast-spall mark (`~0.35×` soil dia.) | Fast grazing dust sweep; bright casing sparks | **No** (except short oil/avgas pool) |
| **Urban Building / Masonry** | Brick-red & plaster-grey masonry cloud + timber/brick chunks | Rubble/breach state via `WorldDestructionState` | Dust pours out at street level | **Yes** — `2.5–15 s` delayed kindling, weather-gated |
| **Forest / Woodland** | Splintered bark/timber + shredded green/autumn foliage | Soil crater beneath canopy opening | Canopy blast shake/clearing | **Conditional** — dry weather/summer or incendiary |
| **Water (Sea / River / Lake)** | **Cole/Glasstone water column:** translucent base spray dome -> hollow aerated white water spire (`12–20 · W_eq^(1/3)` m) with dark gas vent at crown -> rain-down collapse | **None** (zero crater/scorch decal) | Concentric expanding **white surface foam ring** (`20–45 s`) | **Strictly zero** (even for incendiary/fuel) |

---

## 5. Audit of Current Iron Skies Implementation

Inspection of the current codebase reveals exact structural and visual gaps responsible for uniform, gamey detonation puffs:

1. **Missing metadata in `StoreSystem` & `stores.json`:**
   - [`StoreSystem.cs`](../../src/IronSkies.FlightModel/Combat/StoreSystem.cs#L11) defines `public readonly record struct DetonationEvent(Vec3 Position, double Radius, double ExplosiveKg);` — carrying no warhead class, explosive filler chemistry, surface medium, impact velocity, fuze delay, or buried/interior flag.
   - [`StoreDefinition.cs`](../../src/IronSkies.FlightModel/Combat/StoreDefinition.cs) and [`stores.json`](../../game/assets/stores/stores.json) define `24` stores (`16` explosive, `8` drop tanks) with no `warheadType` or `explosiveType`, no AP/SAP or incendiary bombs, and drop tanks unconditionally inert (`Inert = station.Store.IsDropTank`).
2. **Hard-clamped scaling & steady-fire shaders in `StoreVisual.cs`:**
   - [`StoreVisual.cs`](../../game/scripts/StoreVisual.cs#L663) (`1,261 / 1,300` ratchet lines) computes `blastScale = Mathf.Clamp((float)(evt.Radius / 15.0), 0.55f, 1.8f)`. This crushes a `1,360 kg` `uk-hc-4000` Cookie (`Radius = 42 m`, real ratio `~2.7×` linear over `an-m64-500`) down to `1.8×`, while inflating tiny `0.52 kg` `r4m-orkan` rockets (`Radius = 3 m`) up to `0.55×`.
   - `FireballSeconds = 2.60f` ([`StoreVisual.cs`](../../game/scripts/StoreVisual.cs#L483)) reuses steady building-fire tongues ([`structure_fire.gdshader`](../../game/assets/shaders/structure_fire.gdshader)) for `2.6 s` regardless of bomb size or type, producing long-lived flickering campfire flames instead of a `0.5–1.5 s` soot-quenched blast core.
   - Only `12` tiny additive `CpuParticles3D` embers are emitted ([`StoreVisual.cs`](../../game/scripts/StoreVisual.cs#L799-L808)); there are **no** ballistic debris chunks, **no** trailing dust whips, **no** shockwave/Mach-stem ring, and **no** Wilson condensation cloud.
   - `StoreVisual` is **surface-blind**: water, concrete runways, desert sand, and snow all spawn identical brown dust (`kind = 1` in [`smoke_plume.gdshader`](../../game/assets/shaders/smoke_plume.gdshader#L169-L175)) and a static `scorch.png` quad ([`StoreVisual.cs`](../../game/scripts/StoreVisual.cs#L1124-L1178), max 16), plus hard-coded `+0.55` east wind ([`StoreVisual.cs`](../../game/scripts/StoreVisual.cs#L994)) instead of weather wind, and short `6 s` smoke emission / `20 s` lifetime with no toroidal vortex cap.
   - [`StoreVisual.cs`](../../game/scripts/StoreVisual.cs#L1021-L1029) calls `PlumesMm.SetInstanceTransform` per active particle every frame — a documented Godot Forward+ stall risk (`_multimesh_make_local`, see [rendering-and-performance.md](../wiki/rendering-and-performance.md)).
3. **Duplicated burst path & instant fires in `StructureDamageFx.cs`:**
   - [`StructureDamageFx.cs`](../../game/scripts/World/StructureDamageFx.cs#L490-L575) (`1,021` lines) renders remote multiplayer `NetStructureDetonation` packets (`35 B` in [`DestructionNetProtocol.cs`](../../src/IronSkies.FlightModel/Net/DestructionNetProtocol.cs#L128)) through a separate `EmitDetonationBurst` (`5.5 s`, `12` puffs, clamped `2.0×`) instead of sharing one unified detonation renderer with `StoreVisual`.
   - [`WorldDestructionState.cs`](../../src/IronSkies.FlightModel/World/WorldDestructionState.cs#L595) rolls instant `ShouldIgnite` on damage stage change with no `2.5–15 s` post-blast kindling ramp, no warhead incendiary factor, no weather wetness modulation, and no support for non-building secondary fires (forests/woodland or spilled fuel pools).

### Existing Infrastructure Ready to Reuse

Iron Skies already provides the deterministic data and spatial query primitives needed without inventing new terrain systems:
- **Surface materials:** [`ISurfaceMaterialQuery`](../../src/IronSkies.FlightModel/Aircraft/SurfaceMaterial.cs#L42) (`Concrete`, `Tarmac`, `Grass`, `DesertSand`, `CompactedEarth`, `WinterSnow`, `Mud`, `Water`).
- **Water & rivers:** [`WaterwayData.SurfaceAt`](../../game/scripts/World/WaterwayData.cs#L283) alongside sea/terrain elevation.
- **Forests:** [`ForestStreamer.CanopyHeightAt`](../../game/scripts/World/ForestStreamer.cs#L585).
- **Buildings & landmarks:** [`StructureDamageResolver`](../../src/IronSkies.FlightModel/Combat/StructureDamageResolver.cs) and [`WorldDestructionState`](../../src/IronSkies.FlightModel/World/WorldDestructionState.cs).
- **Weather wetness & lighting:** `WorldSurfaceWeatherModel` (`Wetness`, `SnowCover`, `RainIntensity`), `CombatLightingModel`, and `SkyAtmosphereModel`.

---

## 6. Primary & Engineering Sources

- **Ordnance & Explosive Data:** US War Dept. *TM 9-1980 Bombs for Aircraft*; US Navy *OP 1664*; RAF *AP 1535* & *AP 2802/2804*; Luftwaffe *Handbuch der Flugzeugbordwaffenmunition* & *TM 9-1985-2*.
- **Blast, Crater & Water Hydrodynamics:** B. Hopkinson (1915) / C. Cranz (1926) cube-root blast scaling; S. Glasstone & P. J. Dolan, *The Effects of Nuclear Weapons* (3rd ed., Ch. 2–3: Mach stem, Wilson condensation cloud, cratering, shallow water column & base surge); R. H. Cole, *Underwater Explosions* (1948, Princeton Univ. Press: shock reflection rarefaction, gas bubble breach, hollow water plume).
- **Explosive Chemistry & Incendiaries:** T. Urbanski, *Chemistry and Technology of Explosives* (TNT negative oxygen balance soot, Amatol, Torpex/Trialen aluminum afterburning); USAAF / RAF wartime bomb-damage assessment notes on blast-snuff vs delayed kindling in urban structures.
