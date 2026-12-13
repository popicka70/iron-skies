# Missions

Three scripted sorties are available from the launcher's **Missions** screen.

**Strike** starts airborne 250 m over the target area with the gear down, three supply
trucks parked together in a tight dump on open ground east of the airfield (north of the
runway clear zone) and two Bf 109s patrolling. The trucks sit close enough that one
well-placed pair of 500 lb bombs can destroy the whole dump.

**Free Hunt** starts at 1500 m over the home airfield with two Bf 109s 400 m ahead:
shoot both down, then land back at the strip.

**Bomber Intercept** starts at 1500 m over the airfield with three Ju 88s (placeholder
twin-engine model) approaching from the north in a V, plus one Bf 109 escort. Shoot down
the bombers, then land. AI wingmen launch with you.

The launcher's **Duel** button (or `--duel`) starts a head-on 1v1 400 m from a bandit.
`--bandits 0-6` overrides the number of AI fighters; `--wingmen 0-3` sets the
number of friendly AI wingmen (default 2, none in a duel).

Command line:

```bash
godot --path game scenes/Main.tscn -- --strike    # Strike
godot --path game scenes/Main.tscn -- --hunt      # Free Hunt
godot --path game scenes/Main.tscn -- --duel      # 1v1
godot --path game scenes/Main.tscn -- --bombers   # Bomber Intercept
```

`--strike-test` runs a scripted strike with no pilot: it forces the P-47D with the
`2x500lb+108gal` fit and flies the real simulator with a level-flight autopilot (scripted
controls through the normal `_sim.Step` path, exactly like `--takeoff-test` — not a
kinematic pose). It holds the release altitude and a north heading, releases the bomb pair
with `Controls.Release` at the computed release point, and prints the stores before/after,
each detonation position and the hit count. The state is a pure function of the fixed-step
tick, so two runs are identical (currently release tick=1314 north=6508.0 alt=281.0
speed=95.1, `2× AN-M64, 1× 108 gal` → `1× 108 gal`, `hits=3/3`, detonations at
(898,7146)/(902,7146)).

`--strike-shots <dir>` (implies `--strike-test`) additionally captures four framed
1280×720 q82 screenshots into `<dir>` — `release.jpg` (chase camera 13 m behind / 6 m
below / 8 m right of the P-47 at release+0.3 s, both 500 lb bombs separating under the
wings), `falling.jpg` (camera 10 m abeam / 13 m astern / 5 m above the bomb pair halfway
down, both bombs and the truck cluster in frame), `detonation.jpg` (150 m from the
cluster, 40 m up, 0.1 s after impact: the 13 m flash and the dust fountain) and
`aftermath.jpg` (same camera 5 s later: the smoke column and the burning wrecks) — each
logging its camera position/target and tick.

A 500 lb AN-M64 detonation is presentation-only: a 0.15 s additive flash (13 m, plus a
6 m hot core and a short-lived omni light), a dark debris fountain (240 one-shot
particles), a smoke column that rises ~30 m by 5 s and fades over ~10–18 s (600
particles, 5 s emission), 12 embers and a 16 × 14 m soft ground scorch. The 68 kg
TNT/amatol fill is the cited AN-M64 figure in `stores.json` (TM 9-1980 / OP 1664); the
13 m flash and scorch size are estimates from that fill and the 15 m game damage radius,
not photometric measurements. The sim is untouched, so the strike result is still
deterministic.

| Objective | Success condition |
| --- | --- |
| Destroy the supply dump | all three trucks destroyed |
| Land safely | touch down within 2 km of the airfield and slow below 8 m/s after the dump is destroyed |

The HUD shows the mission name, elapsed time and objective progress. Destroying the
trucks and landing shows **MISSION COMPLETE** with the time; being shot down shows
**MISSION FAILED**. Press **R** to restart.

Launch it from the launcher's **Strike Mission** button or:

```bash
godot --path game scenes/Main.tscn -- --strike
```

## Implementation

`IronSkies.FlightModel.Mission.MissionState` owns the objectives, timer and win/fail
state and is unit-tested. The game wires target health and touchdown detection into it,
so mission rules stay independent of rendering and networking. Objectives are currently
built in code; a JSON mission format and a selector are the next step.

The home airfield is at east 700 / north 5900 (the free-flight spawn is the south
threshold). It is a draped 1200 × 44 m strip on the smooth section south of the terrain
ridge, with a raised 1 m platform, tapered shoulders, markings, a hangar, a control tower
and a windsock.

`--ai-senses` (spec 0036) gives bandits human-like senses: they act only on what their pilot
has seen (blind sector astern and under the nose, sun glare, 0.25 s reaction, range-dependent
spotting, noisy estimates, 10 s memory) and grey out/black out under the same G rules as the
player. Without the flag bandits keep the legacy all-seeing behaviour.

`--mission-test`, `--hunt-test`, `--bomber-test` and `--strike-test` run the sorties headless,
destroy the objectives and land the aircraft programmatically (the strike test releases real
bombs and counts the hits). CI uses these to verify the completion paths without a pilot.
