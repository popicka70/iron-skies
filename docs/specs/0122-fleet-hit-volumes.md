# Spec 0122 — Hit volumes of the whole fleet

- **Status:** done
- **Area:** combat hit volumes, aircraft data, damage visuals
- **Date:** 2026-12-26

> **Related:** [Spec 0121](0121-yak1-damage-gear-stores-review.md) (found the fault, fixed the `yak1`),
> [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md),
> [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md) (amended),
> [Aircraft pipeline](../wiki/aircraft-pipeline.md).

## Goal

A round that passes through the drawn wing, tailplane or fin hits that part, on all 47 aircraft. Before,
one formula placed the volumes of 46 of them, and most wings and tailplanes lay outside.

## Result

Share of the drawn skin inside a hit volume, 46 aircraft without `yak1`:

| Panel | Median before | Aircraft with 0 % before | Lowest after |
| --- | --- | --- | --- |
| Inner wing | 14 % | 14 | 99 % |
| Outer wing | 10 % | 15 | 99 % |
| Tailplane | 0 % | 33 of 44 | 97 % |
| Fin | 11 % | 17 of 45 | 99 % |

The numbers before differ from spec 0121, because the new tool also separates nacelles, fillets and twin
fins. The panels fill 50 to 93 % of their boxes; the rest is taper, dihedral and thickness at the tip.

- [x] `game/assets/aircraft/<id>/damage.json` for the other 46 aircraft, each looked at as a picture (`--sheet`).
- [x] `tools/build_hit_volumes.py` reads the GLB directly: no Blender, the fleet in 3 s.
- [x] A part may have several volumes (twin fins, tail booms, two wings, bent or swept panels). A round
      damages the part once. Part order, armour and strength are unchanged.
- [x] Damage visuals: cuts and break stubs follow the new volumes, see below.
- [x] Tests: `AirframeHitVolumeDataTests`, `AirframeDamageVisualModelTests`, `tests/python/test_hit_volumes.py`
      (95 % coverage, 40 % fill, every aircraft).

## Combat balance

Rounds until the aircraft is down, median of 1,204 trials per cell: 301 from astern, high rear quarter,
beam and below each. The same random rounds before and after, spread 2 m (one sigma) around the centre
of gravity, no skill and no lead. Down: pilot killed, an inner wing or the rear fuselage off, all engines
dead or `IsDestroyed`. Leaks, fire and flight after the hit are not in it. 12.7 mm is M8 API (damage
4 × 1.15), 20 mm is Hispano HEI (8 × 1.15).

- **Rounds fired:** median −14 % (12.7 mm) and −16 % (20 mm). More of the rounds that pass through the
  drawn aircraft count.
- **Rounds that hit:** median −2 % and −4 %. The large bombers take more: up to +30 % (12.7 mm)
  and +36 % (20 mm) for the `halifax-b3`, because rounds spread over a wing that is now fully there.
- **Weaker:** `c47` −37 % and −39 % rounds fired, `wellington-bx` −35 % with 20 mm, `p47d-25` about −30 %,
  `fw190-d9` and `tempest-v` about −29 % with 12.7 mm.
- **Tougher:** `b24j` +20 %, `b26b` +18 %, `halifax-b3` +17 % with 12.7 mm; with 20 mm they stay within 8 %.
- **How they go down:** single-engined types lose the rear fuselage more often and the engine less often,
  because the generic engine box was larger than the cowling.

Strength was not changed to make up for this: the numbers of ADR-0020 stay, and this table is the input
for anyone who wants to tune them.

Coverage is inner wing / outer wing / tailplane / fin in percent.

| Aircraft | Coverage before | Coverage after | 12.7 mm fired | 12.7 mm hits | 20 mm fired | 20 mm hits |
| --- | --- | --- | --- | --- | --- | --- |
| `a20g` | 0 / 0 / 0 / 0 | 100 / 100 / 100 / 100 | 156 → 142 | 71 → 68 | 94 → 74 | 37 → 39 |
| `ar234-b2` | 0 / 0 / 0 / 0 | 99 / 99 / 97 / 100 | 178 → 157 | 68 → 76 | 105 → 94 | 35 → 40 |
| `b17g` | 38 / 48 / 0 / 0 | 99 / 99 / 98 / 99 | 143 → 144 | 87 → 101 | 98 → 88 | 53 → 64 |
| `b24j` | 0 / 0 / 0 / 7 | 99 / 99 / 100 / 99 | 142 → 170 | 87 → 108 | 96 → 95 | 53 → 64 |
| `b25j` | 43 / 48 / 0 / 0 | 99 / 100 / 100 / 100 | 139 → 118 | 68 → 64 | 86 → 65 | 35 → 37 |
| `b26b` | 66 / 81 / 0 / 0 | 99 / 100 / 100 / 100 | 171 → 201 | 89 → 107 | 111 → 115 | 55 → 71 |
| `bf109-f2` | 26 / 24 / 0 / 21 | 100 / 100 / 100 / 100 | 160 → 144 | 42 → 40 | 70 → 64 | 19 → 17 |
| `bf109-g6` | 27 / 24 / 0 / 21 | 100 / 100 / 100 / 100 | 160 → 144 | 42 → 40 | 70 → 64 | 19 → 18 |
| `bf109-k4` | 28 / 24 / 0 / 20 | 100 / 100 / 100 / 100 | 160 → 135 | 42 → 41 | 70 → 62 | 19 → 18 |
| `bf110-g4` | 0 / 0 / 0 / 0 | 99 / 100 / 100 / 100 | 156 → 164 | 70 → 76 | 89 → 84 | 36 → 36 |
| `c47` | 12 / 24 / 0 / 0 | 99 / 100 / 100 / 99 | 132 → 83 | 69 → 52 | 77 → 47 | 36 → 35 |
| `fw190-a8` | 10 / 4 / 17 / 86 | 100 / 99 / 100 / 100 | 154 → 114 | 42 → 36 | 68 → 54 | 20 → 17 |
| `fw190-d9` | 21 / 15 / 0 / 14 | 100 / 99 / 100 / 100 | 153 → 106 | 42 → 34 | 68 → 51 | 20 → 16 |
| `halifax-b3` | 43 / 38 / 0 / 0 | 99 / 99 / 99 / 100 | 146 → 171 | 86 → 112 | 98 → 106 | 53 → 72 |
| `he111-h16` | 10 / 31 / 36 / 59 | 100 / 99 / 100 / 100 | 113 → 100 | 65 → 57 | 70 → 57 | 34 → 37 |
| `ho229-v3` | 35 / 34 / – / – | 99 / 99 / – / – | 131 → 112 | 61 → 59 | 78 → 62 | 34 → 32 |
| `hs129` | 43 / 31 / 0 / 0 | 100 / 100 / 100 / 100 | 171 → 195 | 69 → 72 | 100 → 97 | 37 → 34 |
| `hurricane-mk2b` | 30 / 18 / 0 / 82 | 99 / 99 / 100 / 100 | 139 → 108 | 41 → 40 | 65 → 52 | 20 → 19 |
| `i16` | 0 / 0 / 0 / 85 | 99 / 100 / 100 / 100 | 163 → 143 | 42 → 38 | 71 → 58 | 19 → 16 |
| `il2m3` | 39 / 47 / 49 / 82 | 99 / 99 / 100 / 100 | 112 → 104 | 38 → 43 | 56 → 47 | 19 → 19 |
| `il4` | 40 / 53 / 8 / 10 | 99 / 99 / 100 / 99 | 130 → 109 | 67 → 68 | 79 → 65 | 35 → 34 |
| `ju52-3m` | 14 / 15 / 0 / 0 | 100 / 99 / 100 / 100 | 118 → 87 | 63 → 55 | 72 → 51 | 33 → 33 |
| `ju87d` | 23 / 54 / 0 / 3 | 100 / 100 / 99 / 100 | 125 → 108 | 40 → 44 | 61 → 52 | 20 → 20 |
| `ju88-a4` | 0 / 0 / 0 / 0 | 99 / 100 / 100 / 100 | 140 → 150 | 71 → 68 | 82 → 79 | 35 → 37 |
| `la5fn` | 6 / 6 / 0 / 23 | 100 / 100 / 100 / 100 | 153 → 140 | 42 → 41 | 69 → 59 | 20 → 19 |
| `la7` | 14 / 4 / 0 / 28 | 100 / 100 / 100 / 100 | 153 → 142 | 42 → 41 | 68 → 60 | 20 → 18 |
| `lancaster-b1` | 50 / 5 / 0 / 0 | 99 / 100 / 100 / 100 | 147 → 159 | 86 → 98 | 100 → 98 | 54 → 71 |
| `me163-b1a` | 49 / 49 / – / 0 | 99 / 100 / – / 100 | 140 → 116 | 41 → 35 | 69 → 56 | 20 → 19 |
| `me262-a1a` | 0 / 0 / 0 / 0 | 99 / 99 / 100 / 99 | 177 → 161 | 73 → 66 | 109 → 93 | 38 → 38 |
| `mosquito-fb6` | 33 / 22 / 5 / 70 | 100 / 100 / 100 / 100 | 139 → 136 | 69 → 71 | 84 → 74 | 35 → 34 |
| `p38j` | 16 / 0 / 0 / 0 | 100 / 100 / 100 / 100 | 178 → 162 | 72 → 79 | 103 → 93 | 36 → 40 |
| `p39q` | 0 / 0 / 34 / 90 | 99 / 100 / 100 / 100 | 147 → 119 | 42 → 45 | 67 → 64 | 20 → 20 |
| `p47b` | 13 / 30 / 0 / 9 | 100 / 100 / 100 / 100 | 127 → 102 | 40 → 40 | 61 → 48 | 20 → 20 |
| `p47d-25` | 0 / 0 / 0 / 76 | 100 / 100 / 100 / 100 | 127 → 89 | 40 → 35 | 61 → 43 | 20 → 17 |
| `p51d-25` | 0 / 0 / 25 / 86 | 100 / 100 / 100 / 100 | 143 → 104 | 42 → 40 | 66 → 49 | 20 → 18 |
| `pe2` | 30 / 25 / 3 / 0 | 99 / 100 / 100 / 100 | 156 → 138 | 70 → 74 | 88 → 76 | 36 → 37 |
| `po2` | 0 / 0 / 0 / 11 | 100 / 100 / 100 / 100 | 156 → 131 | 42 → 46 | 69 → 60 | 20 → 19 |
| `spitfire-mk14` | 14 / 2 / 0 / 79 | 99 / 100 / 99 / 100 | 141 → 115 | 42 → 44 | 65 → 53 | 20 → 19 |
| `spitfire-mk2a` | 5 / 3 / 0 / 83 | 99 / 100 / 100 / 100 | 141 → 113 | 42 → 42 | 65 → 53 | 20 → 18 |
| `spitfire-mk9` | 31 / 13 / 1 / 99 | 100 / 100 / 99 / 100 | 141 → 103 | 42 → 41 | 65 → 50 | 20 → 18 |
| `tempest-v` | 0 / 0 / 7 / 64 | 100 / 100 / 100 / 100 | 127 → 90 | 40 → 34 | 61 → 45 | 20 → 16 |
| `tu2` | 6 / 0 / 0 / 0 | 99 / 99 / 100 / 100 | 145 → 133 | 69 → 71 | 85 → 74 | 35 → 35 |
| `typhoon-1b` | 0 / 0 / 77 / 100 | 100 / 100 / 100 / 100 | 137 → 103 | 41 → 36 | 64 → 51 | 20 → 18 |
| `wellington-bx` | 15 / 1 / 0 / 4 | 99 / 99 / 100 / 100 | 135 → 100 | 68 → 53 | 79 → 51 | 34 → 28 |
| `yak3` | 30 / 24 / 0 / 67 | 99 / 99 / 100 / 100 | 162 → 140 | 42 → 43 | 71 → 60 | 19 → 18 |
| `yak9` | 0 / 2 / 0 / 88 | 100 / 100 / 100 / 100 | 155 → 133 | 42 → 40 | 69 → 58 | 20 → 18 |

## Damage visuals

Captured with a temporary shot list in the damage showcase (removed again): inner wing, outer wing,
tailplane, fin and rear fuselage lost, on all 47 aircraft; five types also with the old volumes. Fixed on the way:

- The edge of a lost wing or tailplane no longer tears the fuselage side of the heavy bombers.
- The cut of a lost fin stays at the fin and takes all of it. It cut into tailplanes with dihedral, and the
  front of a fin ahead of the tailplane stayed on (`a20g`, `b26b`, `mosquito-fb6`, `hs129`).
- Twin fins, tail booms and both wings of the `po2` get a stub each.
- The stub of the flat `ho229-v3` tail lies in the skin.

## Decisions

- **The mass of a lost part keeps its generic station** (`AirframeHitboxLayout.MassParts`). The recorded
  `po2` trajectory flies at 130 m/s and loses a wing, so measured volumes would have changed a flight
  golden. `damage.json` says where a round hits, nothing else.
- **Parts a type does not have** (tailplane of `me163-b1a` and `ho229-v3`, fin of `ho229-v3`, flaps of
  `po2`) are a 2 cm grain inside the body or wing: the part list stays complete and nothing hangs in the air.
- **The main tank** keeps its generic size. It moves up or down where it stuck out of the body.

## Known limits

- The rear end of long nacelles outside the wing chord, and long dorsal fillets (`b17g`, `c47`), are only
  partly inside a volume.
- An explosion at the tail of a tailless type can also break its "tailplane" grain.

## Follow-ups (fixed 2026-12-26)

- **Turret glass stayed in the air after the loss of the rear fuselage** (all types with a tail turret). The
  damage shader cuts only opaque skin. A mesh it does not cut is now hidden when its whole box lies on lost
  parts (`IsBoxDetached`, `SyncLostMeshes`); a propeller goes with the wing that carries its hub. Glass of nose
  and tail in one mesh (`tu2`, `pe2`, `he111-h16`) is cut in the canopy shader, dark panes (`halifax-b3`, `c47`)
  by the damage shader.
- **Engine faces, exhausts and wheel wells stayed after the loss of an inner wing** (found on the way, most
  twins and heavies). They are one mesh for both wings, and their material names or an origin of their own kept
  the shader off. Exterior hardware now takes it, with its place in the model as an instance uniform. The dive
  brakes of `ju87d`, `ju88-a4` and `pe2` stayed too, because they do not hang below the model node.
- **The tail boom of the `p38j` stayed after the loss of its inner wing.** Boom and fin of that side now go
  with it (`FractureBounds.BoomX`). Only the picture changes: the parts of the simulation stay as they are.
- **The flap node of `mosquito-fb6` held a piece of the tail.** The builder cut the flap without a rear limit.
  The faces are back in the skin, so its tailplane is measured as one box; coverage stays 100 %.
- **The wing tank of `p51d-25` and `hurricane-mk2b` lay behind the drawn wing**, also on `yak3`. The arm in
  `aircraft.json` is right and stays: it counts from the centre of gravity, but these models are drawn around
  another origin. The tool now places the box in the wing chord when the arm does not fit.

- **The plate in a torn section was too large** (seen on `he111-h16` and `yak3`; in all, seven rear fuselages and ten
  wing roots). `FitStubToSkin` gave up and kept the generic size when one of three sample lines missed the skin,
  for example because of a wire above the body. It now takes the largest rectangle inside the section.
- **An aerial wire stayed after the loss of the fin or tail it ends on** (33 types). The wires are baked into
  hardware meshes, so `tools/aerial_wires.py` finds them and `damage.json` holds their path and tail end
  (`wires`). The damage shader cuts a wire, with its lead-in, once that end is on a lost part.
  The mast at its front (`la7`: foot behind the cut, tip in front of it) goes the same way once its foot is lost.

The rounds-to-down table was measured again after the first five: no cell changed (leaks and fire are not in it).
