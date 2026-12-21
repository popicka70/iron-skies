# 0067 — Realistic AI Tactical Flight Formations

**Status:** active
**Updated:** 2026-12-20
**Area:** flight-model (AI), combat, net, audio/comms

> **Related:** [ADR-0031](../adr/0031-realistic-ai-tactical-flight-formations.md),
> [ADR-0001](../adr/0001-engine-and-language.md),
> [ADR-0002](../adr/0002-flight-model.md),
> [ADR-0004](../adr/0004-networking.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0027](../adr/0027-learned-ai-policy-inference-and-format.md),
> [ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md),
> [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md),
> [Spec 0013](0013-formation-ai.md),
> [Spec 0036](0036-learned-ai-pilots.md).

## Goal

Upgrade Iron Skies' engine-free formation AI from flat single-leader cruise offsets (`formations.json` v1) to historically authentic 1940–1945 tactical formation doctrine (`formations.json` v2): hierarchical command trees (`parentSlot[]`, max depth `4`), deterministic tactical state machine (`Assembling`, `Ingress`, `Cruise`, `TacTurn`, `EvadingFlak`, `BombRun`, `EscortWeave`, `EngagedSplit`, `Reforming`, `BreakToLand`, `Egress`), cross-over turns, per-element detach/rejoin leases, synchronized lead-cue bombing (`0.3–0.9 s` wingman lag), battle-damage straggler detachment (`< 85%` cruise thrust-drag margin), seeded human-like station breathing/reaction lag, and typed `RadioCommsModel` event emission — actuated exclusively via `Controls` with zero new Channel 1 wire message types.

## Current state

- `src/IronSkies.FlightModel/Ai/Formation.cs` (`661` lines), `FormationGeometry.cs` (`511` lines), `FormationLeaderPilot.cs` (`259` lines), and `FormationSlotPilot.cs` (`268` lines) implement Spec 0013 baseline station-keeping, leader succession, collision avoidance, and stream track following.
- `game/assets/ai/formations.json` (`99` lines) is `version: 1` with `combat-box` (`36` slots), `stream` (max `36`), `vic` (`3`), and `echelon` (`4`), plus `typeProfiles.c47`.
- `src/IronSkies.FlightModel/Control/RadioCommsModel.cs` (`415` lines) defines `31` language-neutral `RadioMessageId` values (including `FlightFormUp`, `FlightEngaging`, `FlightBreakLeft`, `FlightBreakRight`, `FlightRtb`, `FlightBombsAway`).
- `NetProtocol.cs` is capped at its baseline line limit (`2,397` lines) and must remain untouched.

## Exact File Ownership

- `docs/specs/0067-realistic-ai-tactical-flight-formations.md` (this spec)
- `game/assets/ai/formations.json` (backward-compatible `version: 2`)
- `src/IronSkies.FlightModel/Ai/FormationGeometry.cs` (minimal additive v2 catalog parsing & metadata; preserves v1 parsing)
- `src/IronSkies.FlightModel/Ai/FormationHierarchy.cs` (new: static parent-slot tree, max depth `4`, cascade-damped `<= 2` ancestor feed-forward)
- `src/IronSkies.FlightModel/Ai/FormationTacticsState.cs` (new: state enum, element lease structs, straggler/bomb-cue/radio event value types)
- `src/IronSkies.FlightModel/Ai/FormationTacticsController.cs` (new: zero-alloc deterministic tactical state machine)
- `src/IronSkies.FlightModel/Ai/FormationHumanVariance.cs` (new: `DeterministicRandom` reaction lag, skill-scaled station breathing, wake step bias)
- `src/IronSkies.FlightModel/Ai/Formation.cs` (minimal additive hooks for optional hierarchy, tactics controller, and human variance)
- `tests/IronSkies.FlightModel.Tests/TacticalFormationTests.cs` (new: unit, determinism, and zero-alloc tests)

## Schemas

### `game/assets/ai/formations.json` (`version: 2`, backward-compatible with `version: 1`)

- Parser accepts both `"version": 1` (existing flat templates, `parentSlot` synthesized as `[ -1, 0, 0, ... ]`, role `Unspecified`) and `"version": 2`.
- Per-template additive v2 fields (optional when loading v1):
  - `role`: `"Fighter" | "HeavyBomber" | "MediumBomber" | "DiveBomber" | "Transport" | "Escort"`
  - `activeFrom` / `activeTo`: optional `MissionDate` ISO bounds (`"YYYY-MM-DD"`, `"YYYY-MM"`, or `"YYYY"`)
  - `parentSlot`: `int[]` of length `slots.Length` (or `null` for generated stream templates), `parentSlot[0] == -1`, `0 <= parentSlot[i] < i`, max ancestor depth `<= 4`
  - `isCrossOverCapable`: `bool` (enables fighter `90°`/`180°` side-swap `TacTurn`)
  - `isDefensiveCircle`: `bool` (for `lufbery`)
  - `defaultBankLimitDeg`: optional doctrine bank limit (fighters up to `45°`, heavies `<= 20°`)
- Doctrine templates shipped in v2 (preserving legacy `vic` and `echelon` aliases for compatibility):
  - `rotte` (2), `schwarm` (4), `staffel` (12), `finger-four` (4), `fluid-four` (4), `vic-1940` (3), `lufbery` (6), `echelon-left` (4), `echelon-right` (4), `trail` (4), `dive-echelon` (6), `combat-box` (36, 3-level Wing->Squadron->Element hierarchy), `stream` (max 36, generated corridor), plus legacy `vic` (3) and `echelon` (4).

### `FormationHierarchy` & Cascade-Damped Feed-Forward

- Validates `parentSlot[0] == -1`, acyclic parent index `< slotIndex`, and `depth[i] <= 4`.
- Precomputes at construction: `int[] ParentSlot`, `byte[] Depth`, `int[] Ancestor1`, `int[] Ancestor2`, `int[] ElementId`.
- Feed-forward blends local parent state (`w1 = 0.70`) and grandparent state (`w2 = 0.30` when depth `>= 2`, clamped to `<= 2` ancestor hops) so outer wingmen in a 12-ship `staffel` or 36-ship `combat-box` track turns smoothly without whip-crack throttle spikes.

### `FormationTacticsState` State Machine

States (`byte` enum `FormationTactic`):
- `Assembling` — staggered takeoff join-up onto route altitude/heading; transitions to `Ingress` once mean slot error `<= 60 m` (or timeout).
- `Ingress` — transit to target/IP; transitions to `Cruise`, `EscortWeave`, `EvadingFlak`, or `BombRun`.
- `Cruise` — steady route holding; responds to `TacTurn`, `EvadingFlak`, `EngagedSplit`, `BombRun`, `Egress`, `BreakToLand`.
- `TacTurn` — `90°`/`180°` cross-over turn swapping paired wingman/element lateral signs (`RightMeters -> -RightMeters`) deterministically over turn completion; returns to prior cruising state.
- `EvadingFlak` — periodic bounded jinks (`±10–25°` heading, `±80–200 m` altitude) when heavy AAA salvo threat is active **outside** final `BombRun`; disciplined steady hold inside final `BombRun`.
- `BombRun` — lead opens bomb bays (`LeadBombBayOpen = true`); upon `TriggerLeadBombCue`, wingmen open bays and emit staggered `BombReleaseReady` flags after seeded per-slot lag `0.3–0.9 s`.
- `EscortWeave` — deterministic sinusoidal lateral/altitude weave (`±120–350 m` lateral, `+150–350 m` above) relative to linked bomber track while preserving `MinimumSeparationMeters`.
- `EngagedSplit` — per-element detach lease (`LeaseDurationSeconds`, `MaxRangeMeters`, `ThreatBearingRad`); detached members yield control slot to `PursuitPilot`/`LearnedPilot` while parent continues uninterrupted. Threat clearance, bingo fuel, or lease expiry triggers `Reforming`.
- `Reforming` — detached surviving members recover into compacted lane-stable slots; returns to `Cruise`/`EscortWeave`/`Egress` when within tolerance.
- `Egress` — withdrawal leg post-bombing or low fuel/ammo.
- `BreakToLand` — staggered overhead break spacing (`RightMeters`/interval delay) aligned to runway heading.

Cross-cutting rules:
- **Straggler detachment:** if `memberThrustDragRatio < 0.85` (thrust-minus-drag margin below `85%` of formation cruise airspeed), automatically mark member `IsStraggler[i] = true` (permanent or until reset), assign direct egress vector, and emit `RadioMessageId.FlightBingoFuel` / `RadioMessageId.PilotMayday` radio event ID without slowing the main formation.
- **Radio events:** zero-alloc fixed ring buffer of `FormationRadioEvent(double SimTimeSeconds, int MemberIndex, RadioMessageId MessageId)` covering `TacTurn` (`FlightBreakLeft`/`FlightBreakRight`), `EngagedSplit` (`FlightEngaging`), `Reforming` (`FlightFormUp`), `BombRun` (`FlightBombsAway`), `Egress`/`BreakToLand` (`FlightRtb`), leader succession (`FlightFormUp`), and straggler calls (`PilotMayday`).

### `FormationHumanVariance`

- Seeded per `(formationSeed, memberIndex)` via `DeterministicRandom` (SplitMix64).
- Preallocated ring delay queue per member for reaction lag `0.15–0.45 s` (scaled by `AiSkillTier`: `Novice` near `0.45 s`, `Average` ~`0.28 s`, `Veteran` near `0.15 s`).
- Smooth low-frequency sinusoidal/filtered station breathing of `±2–6 m` (`Novice` `±6 m`, `Average` `±4 m`, `Veteran` `±2 m`).
- Deterministic wake-turbulence step bias (`DownMeters` and slight lateral bias for trailing slots sitting directly inside a leader's slipstream cone).

## Requirements and Constraints

- **Determinism & zero alloc:** `double` and `DeterministicMath` only under `src/IronSkies.FlightModel/Ai/`; zero `System.Math` transcendentals, zero `float`, zero per-tick heap allocations (`0 B/tick` measured via `AllocationProbe`).
- **Controls-only actuation:** outputs `Controls` only; never mutates `AircraftState` position/velocity/orientation.
- **Backwards compatibility:** ALL existing `FormationGeometryTests`, `FormationTests`, `FormationDeterminismTests`, and `FormationGateScenarioTests` must remain green verbatim.
- **Wire parity:** zero new message types on Channel 1 (`NetProtocol.cs` untouched).
- **File size:** every touched/added file `<= 1,200` lines.

## Plan

1. [x] Merge `main` (ADRs 0031–0037) and author Spec 0067.
2. [x] Upgrade `game/assets/ai/formations.json` to backward-compatible `version: 2` with all 13 doctrine templates (+ `vic`/`echelon` aliases) and add additive v2 metadata loading in `FormationGeometry.cs`.
3. [x] Implement `FormationHierarchy.cs`, `FormationTacticsState.cs`, `FormationTacticsController.cs`, `FormationHumanVariance.cs`, and minimal additive hooks in `Formation.cs`.
4. [x] Add `tests/IronSkies.FlightModel.Tests/TacticalFormationTests.cs` covering all doctrine templates, v1 compat, cross-over tac-turns, detach/rejoin leases, bomb-run lead-cue lag, flak evasion, escort weave, straggler detachment, human variance, radio events, bit-for-bit determinism, and `0 B/tick` alloc.
5. [x] Verify with `dotnet test`, `dotnet build`, `check_file_sizes.py`, `check_licenses.py`, and `check_docs.py`.

## Acceptance and Verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Expected: all existing + new `TacticalFormationTests` pass (`0` failures), `game/IronSkies.Game.csproj` builds cleanly with zero errors, `0 B/tick` allocation on formation compute and tactics ticks, bit-for-bit deterministic replay, and `check_file_sizes.py` / `check_licenses.py` green.

## Risks and Decisions

- **Trade-off:** Legacy `Formation(geometry, route, ...)` callers get flat offsets with zero variance/tactics overhead unless opting into `FormationTacticsController` / `FormationHumanVariance` — preserves Spec 0013 `B26CombatBox_MeetsTheFormationGateCriteria` goldens bit-for-bit.
- **Rejected:** Boids flocking, kinematic slot welding, LLM tactical commanders, and Channel 1 packet extensions (see [ADR-0031](../adr/0031-realistic-ai-tactical-flight-formations.md)).

## Remaining work

- Integrate `FormationTacticsController` directly with live `AaaBatteryModel` salvo events, `BombsightModel` / `BombBayState`, `LearnedPilot` / `PursuitPilot`, and `WorldTrafficDirector` Tier-0 promotion in a subsequent wiring pass.

## Changelog

- 2026-12-21 — Wave 2 runtime-wiring — Hooked `FormationTacticsController` to live `AaaBatteryModel` `HeavyAirburst` threats and typed `RadioCommsService.Emit` callouts in `Main.LivingWorld.cs` (isolated off inside legacy `--formation-test`).
- 2026-12-20 — initial draft — authored Spec 0067 from accepted ADR-0031.
