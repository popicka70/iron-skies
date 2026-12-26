# Landing gear: Supermarine Spitfire F Mk XIVe (`spitfire-mk14`)

Tags [S1]..[S10] are sources at the end. (estimate) = reasoned or photo-based by me. (from memory) = no source found.
The XIV is a Griffon-engined Mk VIII airframe. Its main legs are the **Merlin-Spitfire type, not the Mk 21 type**. The big
difference to the Mk IX and IIa is the **retractable tail wheel**. Details shared with the IX are in `spitfire-mk9.md`.

## Main gear (same as Mk VIII/IX: one oleo leg per side, half fork, D door on the leg)
- **One oleo-pneumatic leg per side**, pintle on the inner rear section of the main spar, **no side brace** [S3][S1].
- **Wheel on the OUTBOARD side of the leg bottom** (half fork); **D-shaped leg door on the INBOARD face** of the leg
  [S6][S7] (photos of the IX leg; the XIV leg is the VIII leg, medium confidence).
- Leg raked forward about 2 deg and splayed outward about 8 to 10 deg (estimate). The VII/VIII leg has the torque
  (scissor) links facing forward [S3]; the late IX/XVI leg has external V-shaped links [S3]. For a XIV use the VIII
  type (medium confidence: XIV and VIII share the airframe).
- Wheel: four-spoke Dunlop type, tyre about **24 in (0.61 m) x 6 to 7 in (0.17 m)** (low, see `spitfire-mk9.md`).
  Repo wheel radius 0.314 m (0.63 m dia) is about 2 cm larger than the estimate: no change needed.
- Track: **about 1.73 m (5 ft 8 in)**, the same legs and pivots as the IX (from memory, low). **The repo has 1.90 m**
  (0.98 + 0.95 in `aircraft.json`, with a validation note saying it "matches the visual"). 1.90 m looks like the
  **Mk 21 track**, where the legs were widened 7.75 in (0.20 m) and lengthened 4.5 in [S3]. For a XIV this is probably 0.15 to
  0.2 m too wide. Please re-check with a front-view photo before changing it.

## Retraction (outward and up, wheel flat)
- Same as the IX: the leg swings **outward and slightly backward** about 87 to 90 deg about an almost fore-aft axis
  [S3]; wheel axle ends up, tread down; **no wheel twist** about the leg; **no shortening** (only the Mk 21 shortens its
  legs by 8 in with levers) [S3].
- Actuator: **hydraulic jack per leg inside the fuselage on the firewall** [S1] (never visible). Pin locks up and down [S1].
- Timing: not found. 5 to 8 s (estimate); repo 12 s.

## Stowed and doors
- Wheel flat in the well, covered from below by the bowed D-door (flush or almost) [S3]. A narrow strip of tyre may show.
- Leg door on the leg, inboard face; **open (vertical) when gear down**. **No airframe doors** (those exist on the Mk 21).

## Tail wheel (RETRACTABLE on the XIV)
- **Retractable tail wheel**, hydraulically operated together with the main legs (estimate) (airpages.ru [S9] and the BARC Spitfire
  page [S10] both list a retractable tail wheel on the XIV; Wikipedia's Griffon page is silent, so confidence is medium). Fixed
  tail wheels are on the IIa, V and IX; do not mix them up [S5].
- Direction: **forward and up into the rear fuselage** (from memory: the Spitfire VIII/XIV unit folds forward; direction
  not confirmed in a source, low). A tail wheel on a leg that folds forward needs a **well in the fuselage underside** at
  about frame 22 [S3].
- Doors: **small doors close the opening** after retraction. The repo photoreal note says "twin small doors"; Seaman
  (about a Mk VIII) says "the little door that closes over the tailwheel when it is retracted" [S5]: single vs twin is
  not settled. Whether they are open or closed with the wheel down is **not found**. Plan: door(s) hinged on the lower
  fuselage edges, open when the wheel is down (estimate).
- Position: **about 0.8 m ahead of the rudder tip** (from the IX photos; the tail end of a XIV fuselage is the IX's,
  estimate). Axle height about 0.11 m. Tyre diameter about **0.20 to 0.24 m**, width 0.05 to 0.06 m (low). Wheelbase main axle
  to tail axle about **5.8 to 6.4 m** (low). Repo 5.88 m (0.98 + 4.9): OK.
- When retracted the wheel lies inside the fuselage; the door(s) close it flush (estimate).

## Traps
- **The Fleet model has no XIV entry**, so the tail wheel is squashed and hidden like the main wheel. Needs a real swing
  (forward/up) and doors.
- Do not use Mk 21 legs (longer, wider track, shortening, enclosure doors) [S3]. Do not widen the track to 1.90 m.
- The XIV and the IX look alike from the side; **only the tail wheel behaviour differs** (IX fixed, XIV retractable).
- The XIV radiator housings under the wings (larger than the IX's, from memory) sit close to the leg: check clearance of the stowed wheel.

## Corrections while building
- **Phase 3:** stowed wheel partly exposed as on the Mk IX (assumed the same leg and door). The old tail wheel sat under the rudder, it is now at its place
  and folds forward behind two doors.

## Sources
- [S1] AAIB Bulletin 6/2019 Spitfire T IX (jacks, pins): https://assets.publishing.service.gov.uk/media/5f467defd3bf7f5d8cf6ae9f/Spitfire_Mk_T_IX__Modified__G-CTIX_06-19.pdf
- [S3] Wikipedia Supermarine Spitfire (Griffon-powered variants) and the main page: https://en.wikipedia.org/wiki/Supermarine_Spitfire_(Griffon-powered_variants) , https://en.wikipedia.org/wiki/Supermarine_Spitfire
- [S5] Richard Seaman Duxford 2002 Spitfire sampler: https://richard-seaman.com/Aircraft/AirShows/Duxford2002/Spitfires/Sampler/index.html
- [S6] Commons "Legs of a Spit" (CC BY 2.0): https://commons.wikimedia.org/wiki/File:Legs_of_a_Spit_(6064894688).jpg
- [S7] Commons PH-OUQ Mk IX walkaround (CC BY-SA 4.0), photo scale; names in `docs/art/aircraft-references.md`.
- [S9] airpages.ru Spitfire XIV: https://www.airpages.ru/eng/uk/spitf14.shtml
- [S10] Warbirds Resource Group BARC Spitfire page: https://warbirdsresourcegroup.org/BARC/spitfire.html
