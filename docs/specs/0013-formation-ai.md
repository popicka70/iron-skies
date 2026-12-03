# 0013 — Formation AI and bomber stream (spec 0011 system S4)

**Status:** active
**Updated:** 2026-12-02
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

- station-keeping error after a 60 s settle: mean ≤ 15 m, p95 ≤ 35 m in level flight;
  p95 ≤ 60 m during a 90° turn at the leader's bank limit;
- minimum separation between any two aircraft over the run ≥ the configured minimum;
- leader destroyed at t = 120 s: a new leader within 1 s, box re-formed (mean error ≤ 25 m)
  within 60 s;
- no aircraft below 300 m AGL, no stall (alpha below the type's stall alpha), no crash.

Determinism: the bit-for-bit test above. Performance: report the frame time with 18 and 36
bombers in view (`tools/check_render_perf.py` or the in-game FPS line) — reported, not gated.

### Measured 2026-12-02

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

The level, turn, succession and safety values are direct headless measurements. The
combat-box minimum-separation and post-succession recovery thresholds are not yet met for
all three aircraft; stream station keeping is also below the required tolerance. The spec
therefore remains active rather than done.

## Risks and decisions

- **Twins as stand-ins.** Until the B-17G lands, the box is tested with B-26B/Ju 88/C-47;
  formation data must not assume one type (spacing scales with span from `aircraft.json`).
- **Gunners (S2) are out of scope**: the formation does not shoot. Mutual fire support is a
  later step on top of this.
- **Network:** formation AI runs on the authoritative server like every other AI; clients
  only interpolate. No new wire messages in this spec.
- **Acceptance follow-up:** the first B-26B full-FDM combat-box run meets level/turn
  station keeping, leader succession and safety, but the 1.5× target separation guard still
  allows a turn-time 18.50 m closest approach and the 60 s close-up mean is 75.02 m.
  Direct collision-control overrides were rejected because they produced unsafe alpha;
  this remains open before the spec can be marked done.

## Remaining work

- S2 defensive gunners on formation members; fighter escort/attack behaviour against boxes;
  straggler logic if not done; RAF stream timing over a target; formation takeoff/assembly.
- Close the measured acceptance gaps: keep B-26/Ju 88/C-47 separation ≥ 30 m, close the box
  to ≤ 25 m mean within 60 s after succession, then tune stream turn and recovery controls.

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
