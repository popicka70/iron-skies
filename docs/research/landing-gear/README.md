# Landing gear: research and evaluation

Phase 1 (research) and phase 2 (evaluation) of [spec 0136](../../specs/0136-landing-gear-from-real-geometry.md). One research page per
aircraft with sources; the machine-readable values are in `art/aircraft/<id>/gear_reference.toml`. How to build a gear: [`docs/landing-gear.md`](../../landing-gear.md).

**Status 2026-12-26:** all 46 aircraft researched and compared.

## Discrepancies by family
- [German aircraft](discrepancies-german.md)
- [Soviet aircraft](discrepancies-soviet.md)
- [American fighters and medium bombers](discrepancies-american.md)
- [Heavy bombers, Wellington and C-47](discrepancies-heavies.md)
- [RAF fighters and Mosquito](discrepancies-raf-fighters.md)

## Faults of the whole fleet
1. **The leg is squashed and hidden.** The default retraction scales the leg to nothing instead of turning it. Every aircraft without its own entry
   in `FleetExteriorKinematicsModel.Gear.cs` does this.
2. **Drawn wheel and physics contact disagree.** The contact points in `aircraft.json` were often estimated apart from the model.
3. **Wells are missing, or open in flight.** Many legs vanish into closed skin; others leave a hole that no door covers.
4. **Doors are loose plates** that do not follow the skin, or stay open in flight.
5. **No jack or brace changes its length** the way a real one does.

## Measured before the work (metres)
"Contact" is the physics contact in `aircraft.json`; "drawn" is the shipped LOD0. **Bold** = off by more than 4 % (track, wheelbase), 6 % (main tyre)
or 8 % (third tyre). "–" = no source, or the old model has no separate tyre node to measure. Real values carry their own confidence in
`gear_reference.toml`: a bold cell with a `low` confidence value is a question, not a proven fault.

| Aircraft | Track, contact / real | Track of the drawn wheels | Wheelbase, contact / real | Main tyre, drawn / real | Tail or nose tyre, drawn / real |
|---|---|---|---|---|---|
| [a20g](a20g.md) | 5.13 / 5.17 | 5.13 | **3.96 / 4.16** | 1.12 / 1.12 | 0.65 / 0.66 |
| [ar234-b2](ar234-b2.md) | **1.50 / 2.05** | 1.50 | 4.10 / – | 0.64 / – | 0.48 / – |
| [b17g](b17g.md) | 6.44 / 6.44 | 6.44 | **15.35 / 11.70** | 1.42 / 1.42 | 0.65 / 0.66 |
| [b24j](b24j.md) | 7.81 / 7.81 | 7.81 | **4.60 / 4.88** | **1.10 / 1.42** | **0.64 / 0.91** |
| [b25j](b25j.md) | **5.70 / 6.45** | 5.70 | **4.74 / 4.55** | 1.19 / 1.19 | 0.72 / 0.67 |
| [b26b](b26b.md) | **7.10 / 6.68** | 7.10 | **5.30 / 6.19** | 1.31 / 1.27 | **0.92 / 0.84** |
| [bf109-f2](bf109-f2.md) | 1.97 / 1.98 | 2.44 | 5.30 / 5.40 | 0.66 / 0.65 | 0.29 / 0.29 |
| [bf109-g6](bf109-g6.md) | **2.40 / 1.98** | 2.44 | 5.30 / 5.40 | 0.66 / 0.66 | 0.35 / 0.35 |
| [bf109-k4](bf109-k4.md) | 1.97 / 1.98 | 2.40 | **5.00 / 5.50** | 0.66 / 0.66 | **0.29 / 0.35** |
| [bf110-g4](bf110-g4.md) | 4.84 / 4.70 | 4.84 | 7.85 / 7.80 | **0.66 / 0.94** | **0.34 / 0.40** |
| [c47](c47.md) | 5.64 / 5.70 | 5.64 | 11.45 / – | **1.04 / 1.14** | 0.60 / 0.56 |
| [fw190-a8](fw190-a8.md) | 3.50 / 3.50 | 3.50 | **5.10 / 6.20** | 0.69 / 0.70 | 0.35 / 0.35 |
| [fw190-d9](fw190-d9.md) | **3.30 / 3.47** | 3.30 | **5.47 / 6.90** | **0.68 / 0.74** | **0.31 / 0.38** |
| [halifax-b3](halifax-b3.md) | 7.56 / 7.77 | 7.56 | 12.46 / – | **1.46 / 1.20** | 0.52 / 0.55 |
| [he111-h16](he111-h16.md) | 5.60 / 5.75 | 5.60 | 10.70 / 10.50 | 1.10 / 1.10 | **0.46 / 0.35** |
| [ho229-v3](ho229-v3.md) | 3.26 / – | – | 3.29 / – | – / 0.66 | – / 1.01 |
| [hs129](hs129.md) | **3.71 / 4.12** | – | 7.08 / – | – / 0.77 | – / – |
| [hurricane-mk2b](hurricane-mk2b.md) | 2.44 / 2.39 | – | 5.84 / 5.90 | – / 0.62 | – / 0.26 |
| [i16](i16.md) | 1.94 / – | 1.94 | 4.33 / – | 0.67 / 0.70 | 0.15 / – |
| [il2m3](il2m3.md) | **3.41 / 3.60** | – | 8.47 / 8.50 | – / 0.80 | – / 0.40 |
| [il4](il4.md) | 5.50 / 5.35 | – | 9.64 / 9.50 | – / 1.00 | – / 0.40 |
| [ju52-3m](ju52-3m.md) | 4.00 / 4.15 | 4.00 | 13.25 / 13.40 | **0.76 / 1.15** | **0.38 / 0.50** |
| [ju87d](ju87d.md) | 3.00 / – | 3.00 | 7.58 / – | **0.79 / 0.84** | 0.36 / 0.35 |
| [ju88-a4](ju88-a4.md) | **3.84 / 5.77** | 5.44 | **6.89 / 9.00** | 1.10 / 1.14 | 0.44 / 0.47 |
| [la5fn](la5fn.md) | 2.76 / 2.80 | 2.76 | 5.26 / – | 0.64 / 0.65 | 0.30 / 0.30 |
| [la7](la7.md) | 2.80 / – | – | 5.27 / – | – / 0.65 | – / 0.30 |
| [lancaster-b1](lancaster-b1.md) | 7.00 / 7.24 | 7.00 | 11.00 / – | **1.44 / 1.65** | 0.52 / 0.55 |
| [me163-b1a](me163-b1a.md) | **1.56 / 1.50** | – | **2.95 / 4.10** | – / 0.70 | – / 0.26 |
| [me262-a1a](me262-a1a.md) | **2.32 / 2.60** | 2.50 | 3.93 / 3.97 | 0.83 / 0.84 | 0.65 / 0.66 |
| [mosquito-fb6](mosquito-fb6.md) | 4.98 / – | 4.98 | 8.46 / – | 0.97 / – | 0.43 / 0.43 |
| [p38j](p38j.md) | 4.96 / 4.93 | 4.86 | **2.70 / 3.20** | 0.91 / 0.91 | 0.69 / 0.69 |
| [p39q](p39q.md) | 3.33 / – | – | 2.97 / – | – / – | – / – |
| [p47b](p47b.md) | 4.70 / 4.75 | 4.70 | 6.26 / 6.27 | 0.85 / 0.86 | 0.34 / 0.34 |
| [p47d-25](p47d-25.md) | **5.50 / 4.75** | 4.70 | **5.80 / 6.27** | 0.86 / 0.86 | 0.32 / 0.34 |
| [p51d-25](p51d-25.md) | **2.80 / 3.59** | 3.68 | **5.50 / 5.10** | **0.58 / 0.69** | **0.35 / 0.28** |
| [pe2](pe2.md) | 4.56 / 4.72 | – | 6.80 / 6.63 | – / 0.90 | – / 0.32 |
| [po2](po2.md) | 1.67 / 1.67 | 1.67 | 5.01 / – | 0.69 / 0.70 | – / – |
| [spitfire-mk14](spitfire-mk14.md) | **1.90 / 1.73** | 1.74 | 5.88 / 6.00 | 0.63 / 0.61 | **0.27 / 0.22** |
| [spitfire-mk2a](spitfire-mk2a.md) | 1.68 / 1.73 | – | **5.32 / 6.00** | – / 0.61 | – / 0.24 |
| [spitfire-mk9](spitfire-mk9.md) | 1.70 / 1.73 | 1.74 | **5.75 / 6.00** | 0.63 / 0.61 | **0.26 / 0.24** |
| [tempest-v](tempest-v.md) | 4.88 / 4.88 | 4.88 | **4.70 / 6.80** | 0.76 / 0.76 | **0.36 / 0.33** |
| [tu2](tu2.md) | 5.23 / 5.40 | – | 8.68 / 8.80 | – / 1.10 | – / 0.47 |
| [typhoon-1b](typhoon-1b.md) | 4.14 / 4.13 | 4.14 | **5.05 / 6.80** | **0.72 / 0.86** | 0.32 / 0.33 |
| [wellington-bx](wellington-bx.md) | 5.86 / – | – | 10.03 / – | – / – | – / – |
| [yak1](yak1.md) | 3.28 / – | – | 5.19 / – | – / 0.60 | – / 0.26 |
| [yak3](yak3.md) | 3.20 / – | – | 5.17 / – | – / 0.60 | – / 0.26 |
| [yak9](yak9.md) | 2.99 / – | – | 5.28 / – | – / 0.60 | – / 0.26 |

## How to read the research
- `wheel_twist_deg` is the turn about the **leg's own axis**, on top of the swing. A leg that swings 90° inward lays the wheel flat with a twist of 0.
  Only the Ju 88 is confirmed to turn its main wheel in this group.
- No source gave retraction times. The game keeps the times it has.
- Values marked "(from memory)" have no source. A photo that contradicts one wins.
