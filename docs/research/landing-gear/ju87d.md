# Ju 87 D-5 — landing gear research (spec 0136, phase 1)

Body frame: x forward, y right, z down. Tags: [S#] = source below; (estimate) = derived by the researcher;
(from memory) = not found in a source, treat as unverified.
FIXED GEAR (retracts = false). Nothing folds. THIS FILE IS THE THINNEST OF THE SET: no numeric source was reachable.

## Summary
Fixed, non-retractable main gear: one strong leg per side, carried from the wing at the inverted-gull kink, often with a
streamlined spat or fairing over the wheel (large teardrop on early types, reduced fairing on the Hendon G-2). A castoring tail wheel on a short leg under the rear fuselage.

## Main gear
- Fixed and non-retractable [S1, S2, S3]. The D reworked and reinforced the legs compared with the B, and the first
  D production used the B's smaller wheels until the new gear arrived [S3] (this limited take-off weight to 5009 kg).
- One leg and one wheel per side. The G-2 (a D-5 conversion) at Hendon [S4]: a heavy single leg with a ribbed rubber dust
  boot on the oleo, ending in a short rounded fairing that covers the upper part of the wheel (a reduced spat); the
  rest of the tyre shows below it.
- Spats: earlier Ju 87 series had large streamlined wheel spats, and crews removed them in mud (A-series, Spain) [S5];
  the same field removal is common on the D (from memory). Make the large spat a separate node so it can be shown or
  hidden. Do not assume which one the repo scheme wants; the Hendon G-2 shows the reduced fairing [S4].
- Track: NOT found. The repo has 3.0 m (y = ±1.5). I cannot confirm or reject it (no measurement was possible from
  the photos).
- Tyre: about 840 x 300 mm (from memory, low). The repo model: unknown (build script has no wheel constant).
- Brakes: hydraulic (from memory).

## Retraction
None. Do not animate. The oleo compresses only.

## Tail wheel
- Fixed, castoring, lockable by the pilot before taxiing: the D-5 manual extract says "unlock the tail wheel" [S6].
- Position: close to the end of the fuselage, under the rear fuselage just ahead of the tailplane. The repo has x = -6.73 m
  from the CG on an 11.5 m airframe. Not checked against a drawing.
- Size: about 350 x 135 mm (from memory, low); the repo shows a fork pivot at the fuselage bottom.

## Traps
- Do not give the D-5 retractable gear animation (the repo already marks retracts = false).
- The B/D legs differ; do not use B photos for D leg details.
- The Hendon G-2 carries gun pods under the wing; do not copy the pods onto a D-5 bomber.

## Gaps (no source found)
- Track, tyre sizes of D-5, tail wheel size and exact position, spat dimensions.

## Sources
- [S1] Polish Wikipedia, Junkers Ju 87 (fixed "podwozie klasyczne - stałe") — https://pl.wikipedia.org/wiki/Junkers_Ju_87
- [S2] Luftwaffe Resource Center, Ju 87 design — https://www.warbirdsresourcegroup.org/LRG/luftwaffe_junkers_ju87_design.html
- [S3] Russian Wikipedia, Ju 87 (D landing gear reworked, early D with B wheels) — https://ru.wikipedia.org/wiki/Ju_87
- [S4] Ju 87 G-2 W.Nr. 494083 at RAF Museum Hendon (photos) —
  https://commons.wikimedia.org/wiki/Category:Junkers_Ju_87G_(494083)_at_RAF_Museum_London
- [S5] Polish Wikipedia, Ju 87 (A-series wheel covers removed because of mud) — https://pl.wikipedia.org/wiki/Junkers_Ju_87
- [S6] Flight-simulator forum manual extract: D-5 fixed gear, tail wheel unlock —
  https://forum.il2sturmovik.com/applications/core/interface/file/attachment.php?id=3592 (from a search snippet, not opened)
