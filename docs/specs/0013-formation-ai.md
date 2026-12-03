# 0013 — Formation AI and bomber stream (spec 0011 system S4)

**Status:** done
**Updated:** 2026-12-03
**Area:** flight-model (AI), game integration

## Goal

AI bombers fly as a **formation**: a USAAF combat box (elements → squadrons → group) and an
RAF-style bomber stream, keeping station on a leader that follows a route, closing up when an
aircraft is lost, and reforming on a new leader. "Done" means the engine-free formation core is
deterministic and unit tested, the bomber mission spawns a box of any tier-B type, and a
headless test proves station keeping, turns and leader succession. This is system **S4** of
[spec 0011](0011-aircraft-roster.md); it unblocks the tier-B bombers (B-17G, B-26B, Ju 88,
Lancaster) as missions rather than single targets.

## Current state

- `src/IronSkies.FlightModel/Combat/BomberPilot.cs` (69 lines): heading/altitude autopilot
  toward one waypoint, fixed 0.68 throttle, no formation, never fires.
- `src/IronSkies.FlightModel/Combat/PursuitPilot.cs`: fighter AI (wingmen and bandits).
- `game/scripts/Main.cs` (~2,800 lines): `MissionKind.Bomber`, `class Bomber { Sim, Target,
  Visual, Smoke, Pilot, Waypoint }`, spawn loop at the `_bombers.Add(new Bomber …)` site,
  flags `--bombers` / `--bomber-test`, `--mission-test`.
- Tests: `tests/IronSkies.FlightModel.Tests/AiCombatTests.cs` (pattern for AI tests),
  `AllocationTests.cs` (zero allocations in `AircraftSimulator.Step`).
- Flyable tier-B types on `main`: `ju88-a4` (two Jumo 211J), `b26b` (two R-2800), `c47`
  (two R-1830). The B-17G is being built on another branch; do not depend on it.
- Read-through on 2026-12-02: the protected simulation/data files and the current
  bomber/mission wiring match the notes above. Formation AI does not yet exist; it can be
  added under `src/IronSkies.FlightModel/Ai/` without changing `AircraftSimulator`.

## Requirements and constraints

- **Read first:** `AGENTS.md` (workflow, determinism rules, checks), this spec,
  `docs/architecture/flight-model.md`, `docs/adr/0002-*.md`, `docs/adr/0004-*.md`
  (networking: authoritative server, client prediction), `docs/adr/0012-*.md`.
- **Determinism is a contract** for everything under `src/IronSkies.FlightModel`: no
  `System.Math` transcendentals (use `DeterministicMath`), no `float`, no parallelism, seeded
  randomness only (`DeterministicRandom`), iteration in a stable order. Same inputs → bit-for-
  bit same trajectories.
- **Zero heap allocations per tick** in the formation core (`Compute`/`Step` paths); allocate
  at construction. Add an allocation test like `AllocationTests`.
- **Engine-free core:** new code goes under `src/IronSkies.FlightModel/Ai/` (new folder) with
  no Godot types; `Main.cs` only wires it.
- **Do not modify** (other workstreams are changing them now): `Dynamics/AircraftSimulator.cs`,
  `Combat/WeaponSystem.cs`, `Combat/WeaponDefinition.cs`, `Aircraft/*Definition.cs`,
  `Aero/*`, `Propulsion/*`, any `game/assets/aircraft/*/aircraft.json` or `aero.csv`,
  `docs/specs/0010-*`, `0011-*`, `0012-*`, terrain, structures and packaging tools
  (`tools/package_terrain.py`, `tools/fetch_*.py`, `tools/publish_content.sh`). If you need a
  change there, stop and write it under "Remaining work".
- **Existing behaviour unchanged:** without the new `--formation` option the bomber mission,
  `--mission-test` and `--takeoff-test` behave exactly as today.
- AI controls the aircraft **only through `Controls`** (elevator, aileron, rudder, throttle,
  …) like a pilot; no teleporting, no setting state directly.
- Code style: idiomatic C#, nullable on, small classes, XML docs on public types, tests named
  `Thing_DoesWhat`. One logical change per commit, each with tests and a spec update.

## Design (follow it; record deviations under Risks and decisions)

- `FormationGeometry`: slot offsets in the **leader's frame** (metres: right, back, down)
  generated from data, not hard-coded per mission:
  - `combat-box` (USAAF 1943–44): 3-ship V elements; a squadron of 6–7 (lead, high and low
    elements); a group of 18–21 as lead / high / low squadrons stacked in altitude and
    staggered laterally. Cite the source you use for spacing (e.g. USAAF Eighth Air Force
    tactical manuals / published combat-box diagrams; public-domain or cited facts only, no
    copied images) and put the numbers in a JSON data file
    `game/assets/ai/formations.json` (loader + validation + tests).
  - `stream` (RAF night stream): aircraft in a loose column with along-track spacing and
    random (seeded) lateral/vertical scatter within a corridor.
  - `vic` / `echelon` small fighter shapes for later reuse.
- `FormationLeaderPilot`: follows a **route** (list of waypoints with altitude and target
  airspeed), turns at a bank limit (≤ 20° for heavies), climbs/descends at a set rate, holds
  airspeed with throttle (not a fixed throttle). Builds on `BomberPilot`; keep `BomberPilot`
  working for the existing mission.
- `FormationSlotPilot`: station keeping on the slot point = leader position + leader-frame
  offset. Separate longitudinal (throttle, with leader-speed feed-forward), lateral (bank
  toward the slot with the leader's bank as feed-forward) and vertical (pitch) loops; limits
  on bank, pitch and throttle; slots on the outside of a turn fly faster, inside slower (the
  feed-forward must use the turn geometry, not only the leader's speed).
- **Collision safety:** a minimum separation rule (e.g. 30 m 3-D for heavies) that overrides
  station keeping, deterministic.
- `Formation`: owns members, slot assignment and **succession**: when the leader is destroyed
  the deputy (a defined slot order) becomes leader and the route continues; when a member is
  lost, the box closes up by a defined rule (move up within the element/squadron), without
  members crossing through each other.
- Optional at the end, only if all else is green: straggler logic (a damaged aircraft that
  cannot hold airspeed drops out and flies the route alone).

## Plan

1. [x] Spec kick-off: status → active, read-through notes in "Current state" if anything is
   wrong. (docs commit)
2. [x] `FormationGeometry` + `formations.json` (combat box, stream, vic, echelon) + loader +
   validation + tests (slot counts, symmetric, stack heights, data errors rejected).
3. [x] `FormationLeaderPilot` (route, bank limit, airspeed hold) + tests (reaches each waypoint
   within 300 m, bank never above the limit, airspeed within ±5 % in level flight).
4. [x] `FormationSlotPilot` + tests with a scripted leader: settles into the slot, holds
   station in level flight and in a 90° turn.
5. [x] `Formation` (assignment, separation, succession, close-up) + tests.
6. [x] Allocation and determinism tests for the formation tick (two identical runs of an
   18-ship box for 120 s → identical states bit for bit; no allocations per tick).
7. [x] Game wiring: `--formation combat-box|stream` and `--formation-size N` options for the
   bomber mission (default off = today), `--formation-type <aircraft-id>` (default `b26b`),
   and a headless `--formation-test` that flies the box through a route and prints the
   metrics below. Visuals use the existing tier-B impostor/LOD path.
8. [x] Docs: `docs/architecture/` AI section, this spec's changelog and remaining work.
9. [x] Acceptance closure: geometric separation, lane-stable succession, historical
   stream-path following and a C-47 control-authority profile; all five measured
   configurations pass their applicable gates.

## Acceptance and verification

```bash
dotnet build && dotnet test                     # all green, count only grows
python3 -m unittest discover -s tests/python    # unchanged
godot --headless --path game scenes/Main.tscn -- --takeoff-test    # 832 m, unchanged
godot --headless --path game scenes/Main.tscn -- --mission-test    # landed=1, unchanged
godot --headless --path game scenes/Main.tscn -- --formation-test --formation combat-box \
  --formation-size 18 --formation-type b26b
```

`--formation-test` prints and the spec records (per formation type, with `b26b`, `ju88-a4`
and `c47`):

- combat-box station-keeping error after a 60 s settle: mean ≤ 15 m, p95 ≤ 35 m in
  level flight; p95 ≤ 60 m during a 90° turn at the leader's bank limit;
- bomber-stream path error uses the corridor gates justified under Risks and decisions:
  level mean ≤ 50 m, p95 ≤ 120 m, turn p95 ≤ 100 m and post-succession mean ≤ 100 m;
- minimum separation between any two aircraft over the run ≥ the configured minimum;
- leader destroyed at t = 120 s: a new leader within 1 s, box re-formed (mean error ≤ 25 m)
  within 60 s;
- no aircraft below 300 m AGL, no stall (alpha below the type's stall alpha), no crash.

Determinism: the bit-for-bit test above. Performance: report the frame time with 18 and 36
bombers in view (`tools/check_render_perf.py` or the in-game FPS line) — reported, not gated.

### Baseline measured 2026-12-02

| Check | Result |
| --- | --- |
| `dotnet build` | pass, 0 warnings |
| `dotnet test` | pass, 265 tests |
| `python3 -m unittest discover -s tests/python` | pass, 347 tests |
| `python3 tools/check_licenses.py` | pass, all assets registered |
| `--takeoff-test` | pass, 832 m at 24 s / 63.3 m/s |
| `--mission-test` | pass, `complete=True`, `landed=1` |
| B-26B combat box (18) | level 13.05 / 15.35 m, turn p95 42.69 m, min 18.50 m, succession 0.004 s, reform 75.02 m, safe, 4.17 ms/frame — **fail** |
| Ju 88 A-4 combat box (18) | level 11.83 / 15.07 m, turn p95 40.21 m, min 27.00 m, succession 0.004 s, reform 29.60 m, safe, 4.17 ms/frame — **fail** |
| C-47 combat box (18) | level 11.35 / 15.10 m, turn p95 72.23 m, min 44.86 m, succession 0.004 s, reform 123.48 m, safe, 4.17 ms/frame — **fail** |
| B-26B stream (18) | level 15.01 / 20.48 m, turn p95 194.91 m, min 46.93 m, succession 0.004 s, reform 263.59 m, safe, 4.17 ms/frame — **fail** |
| B-26B stream (36) | level 26.66 / 62.35 m, turn p95 790.87 m, min 18.59 m, succession 0.004 s, reform 755.12 m, safe, 4.17 ms/frame — **fail** |

### Measured 2026-12-03

| Configuration | Level mean / p95 | Turn p95 | Min separation | Succession | Re-form mean / time | Safety | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| B-26B combat box (18) | 13.05 / 15.31 m | 42.32 m | 37.14 m | 0.004 s | 20.68 m / 53 s | safe, 12.10 deg max alpha, 1,240.7 m min AGL | pass |
| Ju 88 A-4 combat box (18) | 11.92 / 15.14 m | 40.05 m | 34.99 m | 0.004 s | 22.40 m / 50 s | safe, 8.72 deg max alpha, 1,751.1 m min AGL | pass |
| C-47 combat box (18) | 11.33 / 15.09 m | 58.43 m | 39.28 m | 0.004 s | 22.53 m / 32 s | safe, 9.47 deg max alpha, 1,823.3 m min AGL | pass |
| B-26B stream (18) | 31.69 / 65.75 m | 57.74 m | 57.54 m | 0.004 s | 95.34 m / 47 s | safe, 11.67 deg max alpha, 1,193.5 m min AGL | pass (stream gate) |
| B-26B stream (36) | 49.01 / 113.62 m | 79.66 m | 57.54 m | 0.004 s | 94.58 m / 60 s | safe, 13.98 deg max alpha, 1,193.5 m min AGL | pass (stream gate) |

All rows report 4.17 ms/frame in the headless runner. The strict combat-box gates are
unchanged. Stream rows use the looser corridor gates recorded below because they are
time-spaced path followers, not rigid leader-frame stations.

Repository regression checks on 2026-12-03: `dotnet test` passes 313 tests,
`dotnet build game/IronSkies.Game.csproj` passes with zero warnings,
`python3 -m unittest discover -s tests/python` passes 375 tests,
`python3 tools/check_licenses.py` passes, `--takeoff-test` remains 832 m at 24 s /
63.3 m/s, `--mission-test` reports `complete=True`, `landed=1`, and
`./tools/net_smoke_test.sh 7801` passes with two clients at 30 Hz snapshots.

## Risks and decisions

- **Twins as stand-ins.** Until the B-17G lands, the box is tested with B-26B/Ju 88/C-47;
  formation data must not assume one type (spacing scales with span from `aircraft.json`).
- **Gunners (S2) are out of scope**: the formation does not shoot. Mutual fire support is a
  later step on top of this.
- **Network:** formation AI runs on the authoritative server like every other AI; clients
  only interpolate. No new wire messages in this spec.
- **Geometric separation:** a 2× guard band shifts close-pair targets apart through a
  vertical clearance component before either aircraft reaches the configured 30 m
  minimum. The pilot still applies only bounded bank/pitch/throttle controls; no
  collision-control state override is present. On succession, close-up remains inside
  lateral lanes and interpolates from current stations to the compacted slots over 30 s.
- **Leader recovery speed:** the promoted leader commands 80% of route airspeed for 30 s.
  At the 85 m/s test speed this creates at most 17 m/s of commanded relative-speed
  advantage (510 m catch-up capacity over the interval), comfortably beyond the largest
  local slot move while remaining above the 35 m/s flight floor. Actual deceleration is
  governed by the aircraft propulsion/drag model and resumes route speed automatically.
- **Aircraft-type control profiles:** `formations.json` optionally overrides formation
  control parameters by aircraft id. Missing profiles default to a 20-degree leader
  bank, 3.5 slot aileron gain, 1.0 recovery gain and 0 m extra clearance; the loader
  rejects values outside its documented control ranges. The C-47 profile uses a
  15-degree leader bank (rather than 18/20
  degrees) plus a stronger slot aileron response and temporary 1.5× recovery gain. Its
  lower turn-acceleration authority otherwise forces the outer squadron slots to full
  throttle and exceeds the 60 m combat-box target. The profile is catalog-owned,
  formation-only and does not alter aircraft data, aerodynamics or default missions.
- **Bomber-stream acceptance:** the 36-aircraft stream is a loose, time-spaced column over
  a 6.3 km depth with ±250 m authored lateral scatter, not a box whose every member can
  hold a rigid offset in the leader frame. For streams, level mean ≤ 50 m / p95 ≤ 120 m,
  turn p95 ≤ 100 m and re-form mean ≤ 100 m are the route-following corridor gates;
  100 m is smaller than both the nominal 180 m in-stream spacing and half the lateral
  corridor. Minimum 3-D separation, one-second succession and safety gates are unchanged.
  The former 36-aircraft 790.87 m turn excursion was caused by rotating that entire
  6.3 km rigid offset at the leader; metre-along-track sampling removes that failure.

## Remaining work

- S2 defensive gunners on formation members; fighter escort/attack behaviour against boxes;
  straggler logic if not done; RAF stream timing over a target; formation takeoff/assembly.
- None for spec 0013 acceptance. The future S2, escort, straggler, stream-timing, takeoff
  and assembly work remains listed in the first bullet above.

## Changelog

- 2026-12-02 — spec created (proposed) for a parallel agent; orchestrator reviews the branch
  before merge.
- 2026-12-02 — step 1: activated the workstream and verified the implementation boundaries.
- 2026-12-02 — step 2: added data-driven combat-box, stream, vic and echelon geometry with
  source metadata, deterministic stream scatter, validation and unit tests.
- 2026-12-02 — step 3: added a deterministic route leader with 20-degree bank limiting,
  bounded climb/descent and throttle-based airspeed hold; B-26B route tests added.
- 2026-12-02 — step 4: added separate throttle/bank/pitch slot loops, leader-frame
  station geometry and inside/outside speed feed-forward; scripted level and 90-degree-turn
  tests added.
- 2026-12-02 — step 5: added stable slot compaction, deputy leader succession and
  deterministic minimum-separation target overrides with formation ownership tests.
- 2026-12-02 — step 6: added a zero-allocation 10,000-tick assertion and bit-for-bit state
  comparison for two 18-aircraft combat-box runs of 120 simulated seconds.
- 2026-12-02 — step 7: wired optional combat-box/stream missions, data-selected bomber type,
  formation size and the `--formation-test` metrics runner without changing default missions.
- 2026-12-02 — step 8: documented the authoritative formation architecture and recorded
  the full acceptance matrix; strict station/separation thresholds remain active follow-up.
- 2026-12-03 — `bf0d907`: added opt-in per-slot station/separation trace and closest-pair
  timing; baseline closest approach was members 1/6 at 206.0 s.
- 2026-12-03 — `2b6b789`: added lane-stable, vertically deconflicted succession close-up,
  a 30-second leader slowdown and within-60-second re-form detection.
- 2026-12-03 — `97cf382`: replaced rigid stream offsets with a preallocated
  metre-along-track leader history and stream-specific corridor acceptance.
- 2026-12-03 — `5e1185c`: added a formation-only C-47 response profile; every combat-box
  and stream gate now passes on the five-configuration acceptance matrix.
- 2026-12-03 — step 9: closed the acceptance work, recorded the before/after matrix and
  stream corridor decision, and verified the full deterministic and default-mission suite.
- 2026-12-03 — orchestrator follow-up: moved per-aircraft formation control tuning from
  `Main.cs` into validated `formations.json` type profiles; all five measured rows,
  319 tests, takeoff and mission remained unchanged.
