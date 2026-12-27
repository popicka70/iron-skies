# Wellington B.X (wellington-bx) undercarriage - research for modellers

Evidence tier: LOW-MEDIUM. System description from the pilot's notes (AP.1578, Mk III/X) and two secondary pages; layout from IWM photos (gear down).
NO dimensioned drawing, no tyre size, no track and no timing found. Everything not tagged with a source is (estimate) or (from memory).
Tags: [S#] source. Photos viewed (<=1100 px): IWM CBM1922 and a head-on Wellington on Commons; no in-flight underside photo.

## Main gear (one unit under each engine nacelle, Bristol Hercules)
- **One Vickers oleo-pneumatic leg per side with one wheel.** [S2] The wheel sits on one side of the leg (half-fork) (estimate; photos too soft to say which).
- Mechanical up and down locks on each main unit; the **locks are released by hydraulic pressure** (jack does the moving, a catch does the holding). [S1]
- Tyre/size/track: not found. Estimate (from memory) 1.1 m x 0.38 m (a "46 in" type), track ~5.9 m (aircraft.json 5.86). Treat as low.
- Wellington gear is long: the leg is tall so the nacelle can hold the prop clearance and a wheels-up belly landing remains survivable. (from memory)

## Retraction
- **Aft**, hydraulic, into the rear of the engine nacelle. "Wheels retract backward into engine nacelles." [S2]
- Wheel plane stays fore-aft; no twist (nacelle is slim and the wheel sits in the plane of the leg). (estimate)
- **Exposure: Mk I wheels were fully enclosed by doors; on later marks (larger wheels) the lower part of the tyre stays outside the nacelle.** [S3] The Mk X
  has the larger wheel, so **stowed = partly-exposed**, wheel visible below the cowl line from the side. (medium; secondary source, summary only)
- Swing ~80-90 deg about a transverse axis. (estimate). Mk IA moved the gear forward by 3 in and strengthened it for the larger wheels. [S4]
- Hydraulic pump on the port engine; emergency lowering by hand/accumulator. Raising/lowering control is **one lever for the main gear AND the tail wheel**. [S1]
- Sequence: not documented. Both main units hang from the same hydraulic circuit as the tail wheel jack. (estimate)

## Doors
- Mk I: doors close the well, leg-carried or nacelle-hinged unknown. For the Mk X with exposed tyre, only a split or small fairing door is expected. (estimate)
- When gear is down the well has a partial door that stays with the leg (estimate); no photos of open airframe doors found.

## Tail wheel
- **Retractable**: the same lever raises and lowers the tail wheel with the main gear. [S1]
- Direction/doors not found. (from memory) It swings forward into the rear fuselage bay and the bay stays open at the bottom with the wheel sticking out slightly.
- Single wheel in a castoring fork on a short oleo, centred under the rear fuselage; aircraft.json puts it 6.98 m behind the CG (steerable). Tyre ~0.5 m
  (estimate, from memory). [S4]
- Overall: length 64 ft 7 in (19.7 m), span 86 ft 2 in (26.3 m), height 17 ft 5 in (5.3 m). [S5]

## Timing
- Not found. The repo has 14 s; leave as is. Pump-driven (engine pump), not electric.

## Traps
1. Tail wheel DOES retract (unlike Lancaster/C-47); it must move with the same input as the mains.
2. Mains retract aft with the lower tyre still visible: do not hide the whole wheel, do not squash it.
3. Single leg with one wheel, not a twin-leg yoke.
4. Slim nacelle: keep the leg swing arc and the tyre inside the nacelle volume except for the exposed lower tyre.
5. Unknown quantities (tyre, track, timing, tail direction) are guesses; flag them in the review.

## Corrections while building
- **Phase 3:** **two** oleo legs per side with an X brace, not one (IWM CBM1922, C245, DWI front view). Tyre 1.32 x 0.42 m, propeller 3.67 m from a camera fit.
  That the tail wheel goes forward is an assumption.

## Sources
- S1 AP.1578 Wellington III/X Pilot's Notes (reproduction): https://airpages.ru/eng/uk/wel_02.shtml (para 16, "Raising and lowering of the undercarriage and tailwheel is controlled by a lever"), https://airpages.ru/eng/uk/wel_01.shtml (hydraulics, emergency lowering)
- S2 worldwarphotos.info, Vickers Wellington gallery https://www.worldwarphotos.info/gallery/uk/raf/wellington1 ("wheels retract backward into engine nacelles", Vickers oleo-pneumatic)
- S3 backtonormandy.org, Wellington story https://backtonormandy.org/stories/wellington.html (via search summary; page not opened)
- S4 Wikipedia, Vickers Wellington https://en.wikipedia.org/wiki/Vickers_Wellington (Mk IA gear moved forward 3 in, stronger u/c with larger wheels)
- S5 Wikipedia, Vickers Wellington, specifications for the Mk X (64 ft 7 in, 86 ft 2 in, 17 ft 5 in) - same page as S4
- Photos: IWM CBM1922 and a head-on Wellington on Wikimedia Commons (category Vickers Wellington); exact file URLs not recorded.
