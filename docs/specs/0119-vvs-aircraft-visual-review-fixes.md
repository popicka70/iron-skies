# Spec 0119 — VVS aircraft visual review and shape fixes

- **Status:** done
- **Area:** aircraft art, aircraft data, tools, docs
- **Date:** 2026-12-25

> **Related:** [Spec 0115](0115-eastern-front-air-war.md),
> [Spec 0006](0006-blueprint-driven-aircraft.md),
> [ADR-0010](../adr/0010-blueprint-driven-aircraft.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [Aircraft pipeline](../wiki/aircraft-pipeline.md).

## Goal

The six VVS aircraft of spec 0115 (`la5fn`, `yak3`, `yak9`, `il2m3`, `pe2`, `p39q`) shipped without a
visual review. A review on 2026-12-25 against period photographs and scaled drawings confirmed 40
flaws. Correct them all, and make the two kinds that a machine can see (holes, inside-out skin) fail
a check.

## Requirements and constraints

- Four donor meshes are no longer on disk. `art/aircraft/<id>/<id>_base.blend` is the shipped scene,
  frozen; `tools/blender/refine_<id>.py` corrects it and re-bakes (`vvs_refine.py`). `la5fn` keeps its
  own builder, because its donor is in the repository.
- Reference drawings from airwar.ru and airpages.ru have no open licence: they are looked at and
  measured, never traced, stored or published.
- No other aircraft changes. No contract node is renamed. LOD0 stays at or below 60,000 triangles.
- The Yak-3 undercarriage changes flight data; its take-off golden is measured again.

## Findings

P0 looks broken at chase distance, P1 is recognisably the wrong shape, P2 is detail.

### Il-2M3
- [x] **IL1** (P0) port wingtip has a see-through gap. The tip cap outboard of 6.9 m is inside out, and the game culls back faces of the airframe skin (AircraftVisual.LoadingAndLods.cs:674). The starboard tip is correct.
- [x] **IL2** (P0) hole through the rear fuselage below the tailplane, about 800 cm2, light visible through it (z 6.25 to 6.98 m).
- [x] **IL3** (P0) open wedge in front of both elevators, about 1,200 cm2 per side.
- [x] **IL4** (P1) canopy is a round-hooped greenhouse. The real one has a flat-paned armoured windscreen, a framed sliding hood and a separate gunner section (Il-2m3_MWP_01, _02).
- [x] **IL5** (P1) no pilot and no gunner.
- [x] **IL6** (P1) the air intake on top of the cowling is closed over. The drawing shows a wide open mouth.
- [x] **IL7** (P2) round intake pipe at both wing roots. The drawing and photo il2-6 show one, on the starboard side.
- [x] **IL8** (P2) undercarriage pods hang below the wing as separate balls instead of blending into the leading edge. The round front itself is right (il2-7, il2-10).
- [x] **IL9** (P2) camouflage changes colour exactly at the rudder hinge, through the star.

### Yak-3
- [x] **Y3-1** (P0) main legs about 0.45 m too short. In level attitude the propeller reaches 0.11 m below the ground; drawings give 0.33 to 0.37 m clearance. The gear contact height in aircraft.json (1.292 m) has the same error.
- [x] **Y3-2** (P1) canopy about 0.5 m too far aft.
- [x] **Y3-3** (P1) belly radiator about 0.65 m too far forward and about 0.1 m too deep.
- [x] **Y3-4** (P1) main wheels about 0.5 m too far aft.
- [x] **Y3-5** (P1) fin 0.17 to 0.19 m too low with a flat, cut-off top; the real one is rounded.
- [x] **Y3-6** (P1) rudder stops above the tail and the fuselage ends in a square block. The real rudder runs to the bottom (yak3-6).
- [x] **Y3-7** (P1) tailwheel mostly buried in the fuselage.
- [x] **Y3-8** (P2) pitot tube on the starboard wing; both drawings show port.
- [x] **Y3-9** (P2) no aerial wire from fin to canopy; canopy cross-section too round; ragged propeller blade edges; oil-cooler inlets stand proud of the wing root.

### La-5FN
- [x] **LA1** (P0) torn, jagged geometry at the exhaust opening on both sides. Photos la5fn-4 and la5fn-6 show a clean rectangular flap and a flat plate.
- [x] **LA2** (P1) fuselage spine behind the canopy 0.18 to 0.23 m too low (two drawings).
- [x] **LA3** (P1) the front of the fin ends in a loose point standing off the fuselage instead of a small smooth fillet.
- [x] **LA4** (P1) cowling side panels are ribbed like corrugated sheet; the real panels are smooth.
- [x] **LA5** (P2) rudder and lower tail are bluish against a dark fin; canopy cross-section too round.

### Pe-2FT
- [x] **PE1** (P1) engine nacelles about 55% too wide (1.36 m against 0.85 to 0.88 m); spinners about 20% too large.
- [x] **PE2** (P1) fins almost circular (height/width 1.05 against 1.17) with a 0.12 m step at the bottom of the rudder hinge and a small one at the top.
- [x] **PE3** (P1) no radiator inlets in the wing leading edge beside the nacelles.
- [x] **PE4** (P1) main gear too short, 0.2 to 0.3 m estimated from photos (no drawing with gear down). Level propeller clearance is only 0.035 m.
- [x] **PE5** (P1) no crew.
- [x] **PE6** (P2) nacelle tail cones about 0.6 m too long; white dashes along the leading edge; ragged propeller blade edges.
- [x] **PE7** (data) both fixed guns named their shell mass `projectileMass`, a key the loader ignores, so they fired massless rounds without recoil. `RecoilTests` now checks every shipped fixed gun.

### P-39Q-15
- [x] **P39-1** (P1) the wing-root fillet splits behind the wing into two loose fins on each side. Photo p39q-8 shows one smooth fillet.
- [x] **P39-2** (P1) radiator inlets are two dark plates hanging under the leading edge. The real ones are openings in it, two per side (p39q-1).
- [x] **P39-3** (P2) aerial mast 0.44 m too far aft and too short; wing gun pods about 0.57 m too far inboard.
- [x] **P39-4** (P2) square bump on top of the fin; stretched texture at the base of the rudder.
- [x] **P39-5** (P2) nose leg about 0.14 m too short and main legs 0.16 m too long, so it sits level instead of slightly nose-up (one drawing, medium confidence).

### Yak-9D
- [x] **Y9-1** (P1) aerial mast 1.28 m too far aft and leaning back about 45 degrees. The real one is upright, right behind the canopy, with a wire to the fin (yak9d-4).
- [x] **Y9-2** (P1) rear canopy is a cage of many frames; the real one is mostly clear.
- [x] **Y9-3** (P2) exhausts are six equal stubs; the drawing and photo yak9d-4 show four grouped outlets.
- [x] **Y9-4** (P2) bulbous wingtip lamps (23 x 15 cm) where the drawing has thin flush ones.
- [x] **Y9-5** (P2) jagged white edges on propeller tips and below the canopy frame; hard rectangular patches in the paint; fabric ribbing too strong.
- [x] **Y9-6** (P2) main legs about 0.3 m longer and tailwheel about 0.35 m further forward than the drawing (one drawing, low confidence).


## The rest of the fleet (2026-12-26)

`check_airframe_skin.py --all` reported patches on 21 aircraft outside the six. Each was looked at in the game
from the reported side first.

| Aircraft | Largest patch before (cm²) | What it was |
|---|---|---|
| `lancaster-b1` | 7084 | open nose, bomb-aimer and tail turret rings, radiator ducts |
| `i16` | 2583 | both wingtip caps inside out; windscreen skirt in mid-air |
| `hs129` | 1889 | both engine cowlings inside out |
| `ju87d` | 750 | tailplane tip caps inside out |
| `hurricane-mk2b` | 681 | aileron coves inside out |
| `ju52-3m` | 483 | cockpit side fairings |
| `fw190-d9`, `fw190-a8` | 470, 184 | stowed wheel door; cooling fan ring |
| `p51d-25` | 466 | wing-root fillets, tailwheel bay |
| `wellington-bx` | 359 | steps at the aileron and flap gaps, tail turret ring |
| `tempest-v`, `typhoon-1b` | 348, 108 | radiator duct, cockpit sill |
| `b24j` | 258 | nose ring, ball turret well, cowl rings |
| `he111-h16`, `il4` | 230, 214 | trailing edge beside the fuselage; direction-finder loop fairing |
| `bf109-g6`, `mosquito-fb6`, `p47d-25`, `p47b` | 94 to 111 | under the nose, aileron gap, hoods under the wing roots |

All 19 now have no patch over 80 cm² and are held to that by `LIMITS_CM2`. Not repaired: `po2` (177 cm² on the
rudder), harmless, because a second surface within 0.1 mm faces the viewer and the game draws that one; the
check now knows this case. `yak1` was closed
in [spec 0120](0120-yak1-visual-review.md).

The repair is `tools/blender/skin_closure.py`. It ran on the shipped `.blend`, which matched the GLB in every
case, so UV atlas and textures stay; every builder calls the same function before it saves. No frozen
`_base.blend` is needed, because the repair does nothing on a closed skin.

## Verification

- `python3 tools/check_airframe_skin.py`: no hole or inside-out patch over 150 cm² on the six.
- Every finding is looked at again in the game from the angle that showed it.
- Full `tools/run_gates.sh`.

## Remaining work

- Red stars on the upper wings of the Il-2, Pe-2 and P-39Q: sources disagree for 1943 onwards.
- Not reviewed: damage states, cockpits against references. Retracted gear was only looked at on the
  aircraft whose gear changed.
- The Pe-2 main gear length is an estimate from photographs (+0.30 m, within 0.10 m).
- Gunner stations whose view is still blocked (`tools/check_station_arcs.py --verbose`, judged 2026-12-26):
  - The noses of `b17g`, `b25j`, `b26b`, `he111-h16`, `il4` and `halifax-b3` show thin frames only. Waist guns
    are judged from the numbers: mostly the aircraft's own flaps and wing.
- The ball gunner's eye sits about 0.15 m above the guns, so near level (within 15 deg) the belly hides the sight at 67 of 1340 (`b17g`) and 80 of 1347 (`b24j`) aims where the guns may still fire.
- No reference gives the real firing arc of the He 111 and Ju 88 ventral mounts,
  so the arcs in `gunners.json` stay as they were.
- Small parts still missing: P-39Q belly shutters, inner wheel doors and aerial wire; Yak-3 cowl and
  belly blisters and wing-root trailing fillet. The Yak-3 wing sits 0.07 to 0.13 m high.
- Yak-3: the open inner wheel doors hang under `GearTail` and vanish with it if it is shot off.
- I-16 wingtip caps: the paint taken from the wing next to them is slightly patchy within a metre or two.
  A new bake would cure it.

## Changelog

- 2026-12-25: Created from the review.
- 2026-12-25: IL1 to IL9 fixed. Added PE7 from the review document, which this list had missed.
- 2026-12-25: PE1 to PE6, P39-1 to P39-5, LA1 to LA5 and Y9-1 to Y9-6 fixed. Y9-6 and P39-5 were low and medium confidence; photographs supported both. The P-39's nose-up stance exposed a wrong sign in `TakeoffPilot` and `AirTrafficPilot`, fixed with a test.
- 2026-12-25: Y3-1 to Y3-9 fixed; all six aircraft merged, gallery pictures and distant silhouettes renewed.
- 2026-12-25: Renumbered from 0118, which [Eastern Front phase 2](0118-eastern-front-phase2.md) took on `main` first. Commit messages on this branch still say 0118.
- 2026-12-26: Pe-2 ventral station fixed: the exterior bulkhead and static gun in front of the gunner hang under `ExteriorHideCap_ventral`, the bay is open at the hatch. Blocked aims 61 of 61 before, 0 after ([captures](../media/aircraft/pe2-ventral-view/before-after.jpg)). New check `tools/check_station_arcs.py`.
- 2026-12-26: Ventral stations of `tu2`, `il4`, `he111-h16` and `ju88-a4` opened. Blocked aims before and after: 62 to 0, 47 to 0, 41 to 0 and 43 to 1 of 62; the last one is the Ju 88's real belly aerial mast. On `tu2` and `il4` the bulkheads and the static gun hang under `ExteriorHideCap_ventral` (`tools/blender/exterior_hide_cap.py`); on the two German aircraft the bay ceiling stood below the eye once the gun pointed down ([captures](../media/aircraft/ventral-arcs/before-after.jpg)). `check_station_arcs.py` now judges with the tail wheel up, as in flight.
- 2026-12-26: Skin holes closed on 19 more aircraft, see "The rest of the fleet". The I-16 windscreen skirt now stands on the cockpit rim and its wingtip lamps moved 14 mm outboard, out of the closed cap.
- 2026-12-26: Merged `main` with the phase 2 aircraft. The new projectile mass test found the PE7 fault on `tu2` too (`projectileMass` on both wing cannons, so weightless shells); corrected to `projectileMassKg`.
- 2026-12-26: Dorsal turrets of `a20g`, `b25j` and `b26b` and the nose and both dorsal stations of `ju88-a4` opened ([captures](../media/aircraft/station-arcs/before-after.jpg)). Blocked aims before and after, the turret's own parts counted: `a20g` 50 to 7 of 59, `b25j` 36 to 2 of 63, `b26b` 48 to 7 of 61, Ju 88 nose 31 to 25 of 63 and each dorsal 24 to 6 of 61; what is left is the aircraft's tail, propeller and thin frames. The turret collar was a solid disc and the seat back stood before the eye once the guns rose; on the Ju 88 it was the cabin liner and the cabin belly. The outside models are unchanged triangle for triangle. `check_station_arcs.py` now also tests parts that turn with the turret, which showed the same seat fault on the Lancaster, Wellington, Halifax and B-17.
- 2026-12-26: Nine more turrets opened, `lancaster-b1` nose, mid-upper and tail, `wellington-bx` nose and tail, `halifax-b3` dorsal and tail, `b17g` top and tail ([captures](../media/aircraft/turret-seats/before-after.jpg)). Blocked aims before and after: 45, 45 and 36, 45 and 36, 45 and 45, 19 and 45 of about 60 each; now none, but for one propeller aim at the B-17 top turret. The seat and the control column on the centre line swing with the guns, and the nose and tail turrets are glazed below the ring.
- 2026-12-26: `ju87d` rear and `b24j` nose and tail opened ([captures](../media/aircraft/turret-seats/ju87d-b24j.jpg)). Ju 87: the static outside MG 81Z and mount hide for the gunner, 60 to 10 of 62 blocked aims; the aerial wire, tailplane and one canopy bow stay. B-24: turret front glazed below the ring, seat and column swing with the guns, the bombardier's deck hides for the nose gunner; 27 to 9 of 63 in the nose, 18 to 9 in the tail, all nine the turret ring at one elevation.
- 2026-12-26: `tu2`, `pe2` and `il4` dorsal stations opened ([captures](../media/aircraft/turret-seats/vvs-dorsal.jpg)). The static outside UBT with its ring, the Tu-2 aft hood bars and the Pe-2 pilot's bulkhead hide for that gunner; the station's traverse rail is open on the gunner's side (`traverse_rail.py`), as the eye sinks below it above about 40 deg. Blocked aims: `tu2` fwd 8 to 3 of 61, aft 19 to 0 of 55, `pe2` 14 to 2 of 61, `il4` 10 to 6 of 61 (aerial wire).
- 2026-12-26: guns of `he111-h16` and `ju88-a4` ([captures](../media/aircraft/turret-seats/he111-ju88-guns.jpg)). New `tools/check_gun_arcs.py` casts the bore line over each arc. He 111 waist: 75 of 225 aims per side went into the own wing or flap; two occlusion cones per side (27 and 16.5 deg) leave none, 148 aims stay free. Ju 88 nose: the mount pivoted in the gondola, 0.77 m below and 1.00 m behind the outside gun; pivot and station moved to the gun, `[3.78, 0.16, -0.90]`, and the outside nose frame hides for this gunner.
- 2026-12-26: guns of `b25j` and `b24j` ([captures](../media/aircraft/turret-seats/b25j-b24j-guns.jpg)). B-25 waist: 70 (left) and 42 (right) of 233 free aims went into the own flap or wing; two more cones per side leave none, 159 and 189 aims stay free. B-24 ball: the mount fired from the modeled rest height, inside the belly, while the game lowers the ball 0.33 m with the gear up; the pivot is now the lowered ball (z 1.75), which left only level shots forward, closed by three cones: 293 of 1373 aims before, 0 of 1351 after.
- 2026-12-26: the `b24j` ball fires only with the gear up, for the player, AI gunners and the server (`GunnerSystem.GearPosition`; any mount with a `retractNode`). Spec 0097 claimed this lockout, but the code was missing. The HUD shows the cutout warning while the ball is stowed.
- 2026-12-26: guns of `a20g`, `bf110-g4`, `il2m3` and the `b24j` top turret ([captures](../media/aircraft/turret-seats/remaining-gun-arcs.jpg)). `tools/check_gun_arcs.py` now casts every barrel, takes a propeller as its whole disc and ignores aerial wires. Free aims into the own aircraft, before and after more cones: `a20g` dorsal 98 of 1329, 0 of 1201; `bf110-g4` rear 30 of 537, 0 of 495; `il2m3` rear 6 of 261, 0 of 243; `b24j` top 83 of 1339, 0 of 1226; `b24j` ball 2 of 1351, 0 of 1347. The Bf 110 gun starts at 12 deg instead of 5, clear of the direction-finding loop behind it.
- 2026-12-26: guns of `wellington-bx` tail, `b17g` chin and `b24j` waist ([captures](../media/aircraft/turret-seats/last-gun-arcs.jpg)). Free aims into the own aircraft, before and after more cones: Wellington tail 38 of 810, 0 of 770; B-17 chin 14 of 525, 0 of 505; B-24 waist left 7 of 234, 0 of 227, right 2 of 234, 0 of 228. The first B-17 fit also closed clear aims dead ahead, which `--gunner-test` caught (26 rounds); the same fault was in the cones merged with PR 81 for `a20g`, `bf110-g4` and the `b24j` top turret, near the tail. All four are fitted again on a 1 deg grid there: 0 hits, 1205, 499 and 1230 aims free. The `--gunner-test` golden goes from 682 to 674: 8 chin rounds that hit the own nose frame or passed within half a degree of it.
- 2026-12-26: the last 19 mounts with a few aims into their own aircraft ([captures](../media/aircraft/turret-seats/small-gun-arcs.jpg)): `b17g` top, ball and waist, `b25j` top, `b26b` top and waist, `halifax-b3`, `he111-h16`, `il4` and `ju52-3m` dorsal, `ju87d` and `po2` rear, `ju88-a4` dorsal, `lancaster-b1` nose and mid-upper, `pe2` beams. `tools/check_gun_arcs.py` now ignores parts thinner than 25 mm (wires, window bars) and a retractable gear, and fails on any hit; all 59 mounts are at zero. The cones were fitted on a 1 deg grid with more weight ahead and astern. The `b26b` nose gun meets one thin window bar at its muzzle between the grid steps of the tool: left open. Values are in `gunners.json`; the older tables in specs 0096 to 0108 do not list these cones.
- 2026-12-26: The ball gunners of `b17g` and `b24j` no longer see through the own fuselage: `HullLiner` now also draws the inside of the skin for the `ball` station, except inside the ball itself ([before and after](../media/aircraft/turret-seats/ball-hull-liner.jpg)). The ventral guns of the other aircraft look through hatches and stay without it.
