# ADR-0012: Multi-engine propulsion data format

- **Status:** Accepted
- **Date:** 2026-12-01
- **Area:** flight-model, netcode, art/data

## Context

The flight model has always had one `EngineModel` per aircraft. It reads the
aircraft-level propulsion keys (`enginePowerHp`, `maxStaticThrustN`,
`fuelBurnKgPerSecondAtFullThrottle`, `propellerEfficiency`, the RPM/manifold/thermal
limits) and applies thrust on the body +X axis through the centre of gravity. That is
correct for the single-engine fighters and is the reason the takeoff test is 832 m.

The roster in spec 0011 needs twins and four-engine types (Ju 88 first, then B-17,
Lancaster, C-47, Mosquito, P-38, …). A twin needs per-engine positions (asymmetric
thrust yaw and roll), per-engine rotation (torque reaction), per-engine failure and
feathering, and per-engine HUD/visual state. The single-engine behaviour must not
change: every existing `aircraft.json` must produce byte-identical simulation output,
and the 832 m takeoff must stay 832 m.

## Decision

1. **`engines` is an optional array in `aircraft.json`.** Each entry is:

   ```json
   {
     "id": "left",
     "positionM": [3.14, -2.72, -0.86],
     "thrustAxis": [1, 0, 0],
     "rotation": "cw",
     "propellerDiameterM": 3.4,
     "enginePowerHp": [[0, 1420], [1500, 1260], ...],
     "maxStaticThrustN": 15000,
     "propellerEfficiency": 0.82,
     "fuelBurnKgPerSecondAtFullThrottle": 0.25,
     "idleRpm": 500, "maxRpm": 2600, "rpmLagSeconds": 1.6,
     "maxManifoldPressureInHg": 36, "boostLimitSeconds": 300,
     "coolantMaxC": 120, "oilMaxC": 95
   }
   ```

   `positionM` is the body frame used by `gear`: +X forward, +Y right, +Z down,
   origin at the centre of gravity. `thrustAxis` is an optional unit vector and
   defaults to +X. Every propulsion key may be overridden per engine; an omitted key
   inherits the aircraft-level value. The aircraft-level keys therefore keep their
   meaning as **per-engine** values for the default engine.

2. **Absent `engines` means exactly today.** The simulator synthesises one engine at
   the origin with the +X thrust axis and `rotation: "none"`. It produces the same
   force vector, no moment, no propeller torque reaction and no windmilling drag, so
   the single-engine state trajectory and state hash are unchanged. A golden-trajectory
   test covers all four shipped aircraft.

3. **Forces and moments.** For engine *i* at body position `r_i` with unit axis `a_i`:

   ```
   T_i   = clamp(η_i · P_i / V_eff, 0, T_static_i)
   F_i   = a_i · T_i
   M_i   = r_i × F_i  −  s_i · Q_i · a_i
   Q_i   = P_i / ω_i          (ω_i = max(RPM_i, 1) · 2π/60)
   ```

   `s_i` is `+1` for `rotation: "cw"`, `-1` for `"ccw"`, and `0` when no rotation is
   declared (the single-engine default). Rotation is **seen from behind** (pilot's
   view looking forward): `cw` is a positive roll-rate in body axes, so its reaction
   torque is negative roll. The existing model has no P-factor or slipstream terms, so
   none are invented here; the ADR records torque reaction as the only prop-induced
   moment.

4. **Controls stay linked.** One throttle/mixture/radiator input drives every engine.
   The sim API exposes per-engine throttle, mixture and feather overrides
   (`SetEngineThrottle`, `SetEngineMixture`, `SetEngineFeathered`, `SetEngineFailed`)
   for AI, tests and the one-engine-out checks. Fuel burn is the sum of the engines'
   burn rates.

5. **Failure and feathering.** Per-engine damage is carried by `DamageModel` as an
   optional array. `DamageTarget` maps a hit to the nearest engine by body position
   when the target was configured with engine positions; without that configuration
   the single-engine zone rule is unchanged. A failed/seized engine that is not
   feathered windmills: it adds `q · A_disc · C_D,windmill` along the shaft, with
   `C_D,windmill = 0.12` (estimate). Feathering stops the engine and reduces the
   coefficient to `0.015` (estimate). Propeller drag is only applied when `engines`
   is present, preserving the single-engine path. Figures are marked as estimates in
   the Ju 88 `validation.md`.

6. **Net and replay versioning.** `ReplayCodec` keeps version 1 readable; version 2
   adds an optional block of per-engine RPM/damage/feather bytes after the controls.
   `NetProtocol` keeps message types 3/4 (snapshot/delta) for single-engine clients
   and adds types 9/10 (`TypeSnapshotMulti`, `TypeSnapshotDeltaMulti`) that append an
   engine block per player. A snapshot uses the multi form when any player has more
   than one engine RPM entry. A legacy message decodes to a one-entry engine array,
   so old code paths still work.

7. **Godot reads per-engine state.** `AircraftSimulator.EngineCount`,
   `EngineRpmAt(i)`, `EngineManifoldPressureAt(i)` etc. are the only accessors the
   presentation layer needs. The HUD prints `RPM 2450 / 2440` only when
   `EngineCount > 1`. Propeller contract nodes `PropellerL`/`PropellerR` are matched
   to engine indices; engine audio sums the per-engine firing frequencies (which is
   equivalent to the mean RPM for an in-phase pair) and uses the loudest failed engine
   as the misfire source.

## Alternatives considered

- **A separate `engine.json` per aircraft.** The architecture page sketched this, but
  it breaks the one-file-per-aircraft loader and makes per-engine overrides clumsy.
  Keeping `engines` inside `aircraft.json` follows the "data, not code" rule with the
  least new plumbing.
- **Always array (require `engines`).** Rewriting the four shipped files and every
  loader test is more churn and gives no behaviour, so absent stays meaning today.
- **Per-engine controls everywhere.** More cockpit work than S1 needs; the linked
  control plus explicit overrides covers AI, failure tests and future cockpit work.
- **Full blade-element propeller maps now.** The current model is power/velocity with
  a static cap; adding maps is a separate fidelity step (spec 0011 risk list) and not
  needed to make a twin fly correctly.

## Consequences

- Aircraft data can describe twins and four-engine types without code changes.
- Single-engine byte-compatibility is a hard contract with a golden test; any change
  to the force summation order must keep it green.
- Asymmetric thrust and torque reaction are modelled; P-factor, slipstream swirl and
  gyroscopic precession remain out of scope and are recorded as gaps.
- Net snapshots carry one extra block for multi-engine aircraft only; single-engine
  traffic keeps its existing packet size.
- Windmilling/feather drag coefficients are engineering estimates until a propeller
  map or test data exists. (2026-12-22, spec 0070: NACA TR 464 supports 0.12 for the windmill
  coefficient, and running engines with a closed throttle now use it too.)

## Addendum (2026-12-02, spec 0011 S3): engine `type`

The `engines[]` entry gains an optional `type` key: `"piston"` (default, the model above)
or `"jet"` (turbojet, `Propulsion/JetEngineModel.cs`). Absent `type` is `"piston"`, so every
existing aircraft and the single-engine golden trajectories are byte-identical; the turbojet
is selected only by an explicit `type: "jet"`. Both models implement `IEngineModel`
(`Step` + `ThrustN`), so the simulator holds one array and never branches on the concrete
type in the hot path. The turbojet's spool/thrust/handling/fuel model is documented in
`docs/architecture/flight-model.md` §4 (Jumo 004B data, cited; estimates marked).

The per-engine snapshot block (types 9/10) is unchanged in size: the existing per-engine
"feathered" byte becomes a flags byte — bit 0 feathered, **bit 1 flamed out**. Piston engines
always write bit 1 = 0, so the Ju 88 and every existing multi-engine snapshot are byte-identical;
a flamed-out jet sets bit 1 so a client can render the flame-out. The relight timer is not sent
(it is a deterministic function of the flamed-out state and the flight condition, reconstructed
by the client). Replay v2 needs no change: the jet state is rebuilt by re-simulating the
per-engine throttle frames from the initial state.

## Addendum (2026-12-03, spec 0011 S5): store release input

`Controls` gains two booleans, `Release` and `Jettison` (default `false`, so every existing
control path and the 12-float type-1 input are byte-identical). Because the wire input is 12
float32 values, adding the two flags changes the message size, so a **new input message type**
is used rather than widening the existing one (the type-9/10 precedent):

- `TypeInputStores = 12` (client → server, unreliable): the type-1 `Input` layout (sequence,
  acked tick, the 12 control float32 values) **plus two flag bytes** (`Release`, `Jettison`).
  The existing 57-byte `TypeInput` packet is untouched and still decodable.
- `NetProtocol.EncodeInputStores` writes the type-12 frame; `TryDecodeInputStores` decodes it
  and **falls back to a legacy type-1 packet** (release/jettison = false), so an old client and
  a new server interoperate and a new client and an old server (which ignores the extra bytes)
  still work. The client sends type-12; the server decodes with `TryDecodeInputStores`.
- The release itself is server-owned: the server steps the same deterministic `StoreSystem`
  (spec 0011 S5), so the released projectiles and their damage are authoritative; clients
  render the result. No new snapshot field is needed (the stores are not per-player state a
  client must predict — the server owns the release and the client sees the result).
- Replay is unchanged: the codec still writes the 14 original control fields, so a recorded
  release is not reproduced on replay (a known gap; the release is a one-shot edge the replay
  format does not yet carry — S5b can add a v3 block if a replayed release is needed).

## Addendum (2026-12-05, spec 0019): all-axis trim input

`Controls` already carried elevator, aileron and rudder trim values, and replay format
1/2 already stored all three even though only elevator trim was collected by the game.
Replay encoding therefore advances from v1/v2 to **v3/v4** (without/with per-engine
frames) to mark the all-axis-trim semantic. The layouts remain unchanged and the decoder
continues to accept v1/v2; neutral legacy frames contain zero for the new axes.

Multiplayer uses a new `TypeInputTrim = 14` rather than widening type 1 or 12:

- 14 float32 control values (the prior 12 plus aileron/rudder trim) followed by the two
  store flag bytes; 67 bytes total.
- `TryDecodeInputTrim` accepts type 14 and falls back to type 12 or type 1. Legacy
  packets produce zero aileron/rudder trim, preserving old-client input on a new server.
- Existing type 1 and type 12 bytes and IDs remain unchanged.

The network architecture remains ADR-0004's authoritative/predicted model. A trim axis is
ordinary pilot input; the server and client use the same data-gated deterministic FDM.
No trim value is added to snapshots.

## Addendum (2026-12-30, ADR-0068 / Specs 0158–0159): cooling, governor, shutoff & extinguisher metadata

[ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md) (tracked by
[Spec 0158](../specs/0158-fluid-leaks-engine-thermals-and-delayed-seizure.md) and
[Spec 0159](../specs/0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md))
extends `aircraft.json` propulsion entries (both aircraft-level defaults and per-engine
overrides in `engines[]`) with explicit damage- and systems-coupled metadata:

- **`coolingType`:** `"liquid"` | `"air"` | `"jet"` | `"rocket"` (replaces the fragile
  `coolantMaxC >= 180` inference that misclassified 10/47 fleet aircraft).
- **`propGovernorType`:** `"counterweight_hydraulic"` | `"hydromatic_double_acting"` |
  `"electric"` | `"fixed"` | `"none"` (governs oil-pressure loss behavior vs electrical-loss
  lock).
- **`coolantCapPressureKpa` & `fuelType`:** pressurized glycol relief cap pressure and
  `"avgas100"` / `"j2_kerosene"` / `"hypergolic_rocket"` flammability properties.
- **`extinguisherType` & `extinguisherCharges`:** finite per-engine / nacelle agent
  inventory (`"none"`, `"co2"`, `"methyl_bromide"`) and per-engine fuel/ignition shutoff
  controls (carried over multiplayer via additive `TypeInputSystems = 57`, leaving legacy
  input packets `1`, `12`, `14`, `15`, and `30` byte-identical).

Absent keys default safely to backward-compatible intact behavior so single- and
multi-engine intact trajectories and all 47 aircraft + `default` take-off goldens remain bit-identical.
