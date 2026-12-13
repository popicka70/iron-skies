# Detailed Damage Model & In-Flight Structural Failure Proposal

- **Date:** 2026-12-13
- **Extends:** [ADR-0017 §2 (Battle Damage)](../../adr/0017-airframe-damage-and-ground-contact.md)
- **Target ADRs:** [ADR-0020](../../adr/0020-inflight-structural-failure-and-damage-model.md) (physics & net), [ADR-0021](../../adr/0021-combat-visuals-tracers-and-audio-sync.md) (visuals)

## 1. Design Goals & Architectural Fit

1. **Deterministic & engine-free:** All hit resolution, structural stress, flutter fatigue, aerodynamic asymmetry, and mass-property shifts live in `src/IronSkies.FlightModel`, use `DeterministicMath` only, and allocate **0 B** inside `AircraftSimulator.Step`.
2. **Real structural causes:** Damage comes from *where rounds hit*, *what armor/systems they cross*, *aerodynamic overspeed/flutter*, *over-G overload*, and *ground contact* — never an opaque global HP bar.
3. **Multiplayer-feasible at 64 players:** Authoritative server owns truth with 240 Hz `PoseHistory` rewind; clients predict reversible buffet/audio locally and confirm irreversible breaks (`detach`, `collapse`, `kill`) within `<= 1 RTT` using `<= 45 B` event-driven state deltas (`< 1.0 KB/s` per client in combat).

## 2. Canonical 32-Part Structural Hierarchy & Bitmasks

Every airframe maps onto up to 32 indexed parts (`AirframePartId`, `byte` index `0..31`) so all state fits in fixed arrays and `uint` bitmasks (`detachedMask`, `jammedMask`, `freeMask`, `burningMask`):

```
FuselageCenter (root, fatal on structural collapse)
├── FuselageFront ──► Engine0..3 (or wing-mounted Engine0..3), Propeller0..3
├── Cockpit (Pilot + ArmoredWindscreen + PilotSeatArmor)
├── FuselageRear (fatal structural break detaches entire tail unit)
│   ├── Fin ──► Rudder
│   ├── TailplaneL ──► ElevatorL
│   └── TailplaneR ──► ElevatorR
├── WingInnerL ──► FlapL, GearMainL, EngineL (twin/quad), FuelTankWingL
│   └── WingOuterL ──► AileronL
└── WingInnerR ──► FlapR, GearMainR, EngineR (twin/quad), FuelTankWingR
    └── WingOuterR ──► AileronR
```

- **Parent-child cascade:** Detaching `WingInnerL` automatically marks `WingOuterL`, `AileronL`, `FlapL`, outboard `Engine*`, and `FuelTankWingL` detached in the same deterministic step; detaching `FuselageRear` detaches `Fin`, `Rudder`, `TailplaneL/R`, and `ElevatorL/R`.
- **Internal systems (fixed array):** `ControlRunElevator`, `ControlRunAileron`, `ControlRunRudder`, `Hydraulics`, `FuelMain`, per-engine `Coolant[0..3]` & `Oil[0..3]`, and `Pilot` (`Ok / Wounded / Killed`).

## 3. Multi-Layer Hitboxes (`damage.json`) & Terminal Ballistics

Each aircraft gains an optional `damage.json` generated offline from its accepted blueprint `profiles.json` (`IoU >= 0.93`, ADR-0010) plus a reviewed overrides file for armor plates, self-sealing tanks, and spar break stations:

1. **Broad phase:** Per-type `BoundingRadiusM` computed from the part hulls (replacing today's hardcoded 6/8/10 m call-site spheres).
2. **Narrow phase (segment vs OBB / capsule in part order):**
   - **Kinetic / AP / API rounds:** Carry a penetration budget $P(v_{\text{rel}})$ in RHA-equivalent mm. Each crossed skin (`~1.5–2.5 mm` duralumin equiv.), structural spar, or armor plate (`6–12 mm` pilot backrest, `38–64 mm` armoured windscreen, `5–10 mm` nacelle firewall) subtracts $t / \cos\theta$ from $P$. Shallow angles ($\theta > 72^\circ$) trigger deterministic ricochet with reduced skin grazing damage.
   - **HE / HEI / *Minengeschoss*:** Nose percussion fuze detonates at first skin contact (or short delay inside fuselage/wing box for SAPHE). Applies a spherical blast + deterministic fragment ray kernel (`DeterministicRandom` seeded per sortie/round) across parts within `blastRadiusM`, shredding skin, spars, coolant radiators, and control cables simultaneously.
   - **Incendiary / API:** When a hit punctures a fuel tank or oil line, ignition probability scales with incendiary flag, remaining fuel-vapor space, and `selfSealing` reduction (`~0.12×` vs non-self-sealing). Self-sealing tanks decay `leakArea` exponentially over `~8–15 s` after minor `.303`/`.50` punctures, whereas `20/30 mm` HE tears exceed seal capacity.

## 4. In-Flight Structural Failure Mechanics

### 4.1 Three-Stage Overspeed & Aeroelastic Flutter (`V_ne`, `M_crit`, `V_fe`, `V_le`)

Driven by true dynamic pressure $\bar{q} = \frac{1}{2}\rho V_{\text{TAS}}^2$ (equivalent to IAS limit $\bar{q}_{\text{ne}} = \frac{1}{2}\rho_0 V_{\text{ne,IAS}}^2$) and Mach exceedance $\Delta M = M - M_{\text{crit}}$:

| Stage | Trigger Envelope | Physics & Control Consequence | Visual / Audio Feedback |
| --- | --- | --- | --- |
| **Stage 1: Buffet & Fatigue** | $\bar{q} \in [1.00, 1.12]\,\bar{q}_{\text{ne}}$ or $M > M_{\text{crit}}$ | High-frequency airframe shake impulse (`CockpitCameraImpulseModel`); control stiffening/Mach tuck; control-surface hinge fatigue accumulates $\propto (\bar{q}/\bar{q}_{\text{ne}} - 1)^2 \cdot \Delta t$. | Cockpit rattle/buffet audio, wingtip/canopy shudder |
| **Stage 2: Surface Tear-Off & Flutter** | Flaps: $\bar{q} > \bar{q}_{\text{fe}}$; Gear: $\bar{q} > \bar{q}_{\text{le}}$; Surfaces: $\bar{q} \in [1.12, 1.25]\,\bar{q}_{\text{ne}}$ or flutter fatigue $\ge 1.0$ | Extended flaps shear off asymmetrically (if one side fails first, violent roll kick) or jam; extended gear doors/legs jam/collapse; individual control surfaces (`AileronL/R`, `ElevatorL/R`, `Rudder`) suffer hinge failure → **free-floating** (zero pilot authority, aerodynamic trail) or **torn off** (loss of surface damping + area). | Visible torn `Part_Aileron*`/`Part_Flap*`, metallic snap audio, sudden trim/roll kick |
| **Stage 3: Torsional Airframe Breakup** | $\bar{q} > 1.25\,\bar{q}_{\text{ne}}$ (lowered proportionally by outer-wing/tailplane integrity) | Torsional divergence snaps the weakest outer wing (`WingOuterL/R`) or horizontal stabilizer (`TailplaneL/R`). Asymmetric outer-wing loss induces uncontrollable roll divergence unless speed is immediately cut; tailplane loss induces pitch divergence. | `Part_WingOuter*` / `Part_Tailplane*` separates with `Stub_*` torn root + client debris |

### 4.2 Over-G & Combat-Weakened Spar Failure

Each wing and tail root tracks effective ultimate load factor degraded by battle damage and permanent overstress:

$$n_{\text{ult,eff}} = n_{\text{ult}} \cdot \max\bigl(0.20,\; I_{\text{spar}} \cdot (1 - 0.5\,\text{overstress})\bigr), \qquad n_{\text{ult}} = 1.5 \, n_{\text{limit}}$$

- **Overstress accumulation:** Pulling $n_z > n_{\text{limit}}$ (or $n_z < n_{\text{limit,neg}}$) permanently bends/buckles airframe structure (`overstress` $\in [0, 1]$), lowering future $n_{\text{ult,eff}}$ and adding permanent minor drag/roll trim asymmetry.
- **Snap criterion:** When $|n_z|$ (including rolling pull-out peak load on the upward-loaded wing) exceeds $n_{\text{ult,eff}}$, the weakest wing panel (`WingOuterL/R`, or `WingInnerL/R` if inner spar integrity $< 0.35$) snaps cleanly. Tie-break: higher local wing load (rolling direction), then left (`DeterministicMath`, bit-identical across OSes).

### 4.3 Aerodynamic & Mass-Properties Coupling

- **Wing panel loss:** Each `WingInnerL/R` and `WingOuterL/R` contributes its geometric share of $C_L$, induced/parasitic $C_D$, and $C_{l_p}$ applied at its body-frame centroid. Partial integrity (`0..1`) reduces lift by $k_L(1 - I)$ and increases drag; detachment zeroes its lift and removes its spanwise damping, generating realistic roll/yaw moments directly from geometry without fake `RollBias` hacks.
- **Empennage loss:** `TailplaneL/R` scales $C_{m_\alpha}$, $C_{m_q}$, and $C_{m_{\delta_e}}$; `Fin` / `Rudder` scales $C_{n_\beta}$, $C_{n_r}$, $C_{n_{\delta_r}}$, and $C_{y_\beta}$. Losing both elevators or the tailplane forces pitch instability; losing the fin/rudder induces flat spin / Dutch-roll divergence.
- **Event-driven mass & inertia (`AirframeMassProperties`):** Computed **only when a part detaches** (never per `Step`, `0 B` allocation): removes the detached part's mass fraction, shifts CoG ($\Delta \mathbf{r}_{\text{cg}}$), and updates $I_{xx}, I_{yy}, I_{zz}$ via the parallel-axis theorem.

## 5. Structural Limits Reference Table (All 26 Fleet Aircraft)

Values compiled from WW2 Pilot's Notes, Technical Orders (`T.O.`), RAF *Air Publications*, and Luftwaffe *Kennblatt* placards (SI conversion: $1\text{ mph} = 1.609\text{ km/h}$; $n_{\text{ult}} = 1.5\,n_{\text{limit}}$):

| Aircraft | $V_{\text{ne}}$ (km/h IAS) | $M_{\text{crit}}$ (`aircraft.json`) | $+n_{\text{limit}}$ / $-n_{\text{limit}}$ (g) | $V_{\text{fe}}$ flaps (km/h IAS) | $V_{\text{le}}$ gear (km/h IAS) | Primary Source / Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `spitfire-mk9` | 725 (450 mph) | 0.85 limit (0.70 onset) | +8.0 / −4.0 | 260 (160 mph) | 260 (160 mph) | AP 1565J (altitude-stepped above 20k ft) |
| `spitfire-mk14` | 740 (460 mph) | 0.85 limit (0.72 onset) | +8.0 / −4.0 | 260 (160 mph) | 260 (160 mph) | AP 1565P / Griffon XIV notes |
| `typhoon-1b` | 755 (470 mph) | 0.80 limit (0.67 onset) | +7.5 / −3.5 | 255 (158 mph) | 290 (180 mph) | AP 1804A |
| `tempest-v` | 740 (460 mph) | 0.82 limit (0.74 onset) | +7.5 / −3.5 | 265 (165 mph) | 305 (190 mph) | AP 2458B |
| `p51d-25` | 710–810 (440–505 mph) | 0.80 limit (0.74 onset) | +7.3 / −3.5 | 265 (165 mph) | 275 (170 mph) | T.O. 01-60JE-1 (440–505 mph by alt/weight) |
| `p47d-25` | 740–805 (460–500 mph) | 0.78 limit (0.68 onset) | +7.3 / −3.5 | 315 (195 mph) | 320 (200 mph) | T.O. 01-65BC-1 ("Jug" dive envelope) |
| `p38j` | 690–725 (430–450 mph) | 0.75 limit (0.67 onset) | +6.5 / −3.0 | 250 (155 mph) | 280 (175 mph) | T.O. 01-75FF-1 (dive-flap equipped) |
| `bf109-g6` | 750 (placard; 800 ult) | 0.78 limit (0.70 onset) | +7.0 / −3.5 | 250 | 300 | Bf 109 G *Bedienungsvorschrift* |
| `bf109-k4` | 750 (placard; 820 ult) | 0.79 limit (0.70 onset) | +7.0 / −3.5 | 250 | 300 | Bf 109 K-4 *Flughandbuch* |
| `fw190-a8` | 800–850 | 0.80 limit (0.72 onset) | +7.5 / −3.5 | 300 | 310 | Fw 190 A-8 *Flughandbuch* |
| `fw190-d9` | 820–850 | 0.82 limit (0.72 onset) | +7.5 / −3.5 | 300 | 310 | Fw 190 D-9 *Flughandbuch* |
| `bf110-g4` | 700 | 0.75 limit (0.67 onset) | +5.5 / −2.5 | 250 | 280 | Bf 110 G *Handbuch* |
| `me262-a1a` | 950 (or $M 0.84$) | 0.84 limit (0.78 onset) | +7.0 / −3.0 | 300 | 350 | Me 262 A-1a *Flughandbuch* (strict $M 0.84$ tuck) |
| `ar234-b2` | 750 IAS (850 TAS) | 0.82 limit (0.75 onset) | +4.5 / −2.0 | 280 | 320 | Ar 234 B-2 *Flughandbuch* (+6.0 g ult) |
| `mosquito-fb6` | 690 (430 mph) | 0.77 limit (0.70 onset) | +5.5 / −2.5 | 255 (160 mph) | 275 (170 mph) | AP 2095 (wood airframe flutter limit) |
| `a20g` | 645 (400 mph) | 0.72 limit (0.66 onset) | +4.5 / −2.0 | 240 (150 mph) | 265 (165 mph) | T.O. 01-40AJ-1 |
| `b25j` | 545 (340 mph) | 0.70 limit (0.65 onset) | +4.0 / −1.5 | 235 (145 mph) | 255 (160 mph) | T.O. 01-60GB-1 |
| `b26b` | 565 (350 mph) | 0.72 limit (0.66 onset) | +4.0 / −1.5 | 240 (150 mph) | 265 (165 mph) | T.O. 01-35EB-1 |
| `ju88-a4` | 670 (dive-brake rated) | 0.74 limit (0.67 onset) | +5.3 / −2.0 | 280 | 300 | Ju 88 A-4 *Handbuch* (+8.0 g ult dive-bomber) |
| `he111-h16` | 500 | 0.68 limit (0.64 onset) | +3.5 / −1.5 | 220 | 250 | He 111 H *Flughandbuch* |
| `b17g` | 435 (270 mph; 220 early) | 0.68 limit (0.65 onset) | +3.0 / −1.0 | 225 (140 mph) | 255 (160 mph) | T.O. 01-20EF-1 |
| `b24j` | 440–525 (weight-dep.) | 0.68 limit (0.64 onset) | +3.0 / −1.0 | 225 (140 mph) | 250 (155 mph) | T.O. 01-5E-1 (275 mph @ 56,000 lb) |
| `lancaster-b1` | 480 (300 mph) | 0.68 limit (0.65 onset) | +3.0 / −1.0 | 225 (140 mph) | 255 (160 mph) | AP 2062A |
| `halifax-b3` | 475 (295 mph) | 0.68 limit (0.64 onset) | +3.0 / −1.0 | 225 (140 mph) | 255 (160 mph) | AP 2305C |
| `ju52-3m` | 360 | 0.62 limit | +2.5 / −1.0 | 180 | *(fixed)* | Ju 52/3m *Betriebsanleitung* |
| `c47` | 435 (270 mph) | 0.65 limit (0.63 onset) | +3.0 / −1.0 | 240 (150 mph) | 255 (160 mph) | T.O. 01-40NC-1 |

## 6. Online Multiplayer Feasibility & Wire Budget

| Metric | Design Constraint | Projected Cost (64-Player Combat) |
| --- | --- | --- |
| **Authority** | Headless Linux server owns `AirframeDamageState`; 240 Hz `PoseHistory` view-delay rewind for hit tests | Existing `PoseHistory` + OBB narrow phase only on broad-phase hit (`<= +0.5 ms/tick` vs `~6 ms` today) |
| **Wire message** | Event-driven message type `29` (plus full/late-join snapshot block): `uint` masks (detached/jammed/free/burning = 16 B) + 4-bit integrity for 32 parts (16 B) + 4× engine coolant/oil + gear/pilot (10–13 B) | **`<= 45 B`** per changed aircraft; `< 1.0 KB/s` per client in intense dogfights (well inside `32 KB/s` budget shared with ADR-0016) |
| **Client prediction** | Clients run local `V_ne`/over-G buffet & audio immediately; **irreversible transitions** (`detach`, `collapse`, `kill`) wait for server confirmation (`<= 1 RTT`) | Zero mispredicted wing snaps or rubber-band re-attachments |
| **Debris** | Detached `Part_*` spawns client-only tumbling rigid debris from parent state at event tick | `0 B/s` network traffic, `0 ms` server physics |
