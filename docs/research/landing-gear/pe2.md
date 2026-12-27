# Landing gear: Petlyakov Pe-2 (FT era, 1943-44) (`pe2`)

Tags [S1]..[S10] are sources at the end. (estimate) = reasoned or photo-scaled by me. (from memory) = no source.
Photos used: Pe-2FT, Polish Army Museum Warsaw (ex-Soviet, outdoor, gear down) [S6].

## Main gear (one per engine nacelle)
- **Two-strut retractable gear with tail wheel** [S1][S2]. One single wheel per leg, low-pressure tyre
  **900 x 300 mm** (0.90 m diameter, 0.30 m wide) [S3].
- Layout in photos [S6]: a vertical oleo-pneumatic leg (hub cap and torque link visible) with a second near-parallel
  tube beside it, joined by a V / scissor link near the top; the second tube passes behind the top of the tyre.
  So the gear is a twin-member leg (oleo + folding drag/side member), wheel on a stub axle on the oleo.
  Which tube is the brace and its knee direction: not found. (medium confidence on the layout, low on the knee)
- Track (wheel centre to wheel centre) **4.72 m**, wheelbase **6.63 m** (spec table, ru.wikipedia) [S1].
  Repo contacts: track 4.56 m, wheelbase 6.80 m; both within 4 percent (validation.md calls the leg length an estimate).
- Gear down photo: the wheel stands directly under the nacelle behind the radiator bay, about 1.0 m ahead of the
  centre of gravity (repo x = +0.97 m). The legs are close to vertical.
- Famous handling traps: bounces on landing because of the shock absorbers, and tips forward during the roll
  because of the main leg position [S1]. So the legs are short and stiff; do not model long soft legs.

## Retraction
- Legs fold **aft** into the **rear part of the engine nacelle**, which is the gear bay [S1][S4]. Ski version: "like the
  wheeled gear, retracted backwards", with the same nacelle and extra panels to close over the ski [S5][S7].
- Wheel plane stays upright inside the nacelle tail (twist 0) (estimate: the nacelle behind the wing is deep,
  it also holds the DZ-40 bomb racks [S1]). Swing about 90 degrees about a lateral axis, aft and up (estimate).
- Actuation: hydraulic gear system, pressure kept by an electric pump [S8]; Spanish source says electric DC
  actuators handle retraction [S3]. Treat it as electro-hydraulic. Jack position: not found.
- Leg shortening: not found (estimate: none; telescoping only by oleo stroke).
- Stowed: the wheel is inside the nacelle tail, closed by doors (estimate: flush; no source shows an exposed tyre).
- Doors: a secondary page mentions "twin doors for the main and tail gear" [S9]; I could not confirm the door
  layout. In the front photo [S6] a flat blade door hangs on the outboard side of each leg (medium). Whether the
  nacelle bay doors close again when the gear is down: not found.
- Order and timing: not found. Repo uses 10 s. Do not invent left/right asymmetry.

## Tail wheel (retractable on the Pe-2)
- **Retractable** into the tail cone [S2][S10], with doors (estimate). Free castoring, **no lock** [S8].
- Position (photo [S6]): at the very end of the tail cone, under the rear of the tailplane, directly on the centre line. It
  is a small wheel on a short fork; diameter about 0.3 to 0.35 m (estimate, scaled against the tailplane chord).
  Tyre size: not found.
- Direction of retraction (forward or aft): **not found.** Do not animate until a drawing or a photo with the
  gear up is found. Repo contact x = -5.83 m, z = 0.85 m.
- Tail wheel retracts together with the main legs on the same hydraulic system (from memory).

## Traps
- Not a "twin leg yoke": the wheel is on a stub axle on one tube.
- Pe-2 main wheels (0.9 m) are big: the nacelle tail must be deep and wide enough or the tyre pokes out.
- The nacelle tail is also the bomb bay: keep the DZ-40 bay and the gear bay as separate cavities.
- Pe-2 = twin fins, so no ventral fin; the tail wheel hangs below the fuselage tip, not under a fin.
- Pe-2I and Pe-2K have different (changed) gear [S1]; this file is for the standard Pe-2/Pe-2FT.

## Corrections while building
- **Phase 3 correction:** tail tyre 0.43 x 0.19 m and an **aft** retraction, from a camera fitted to photo 11055340114.

## Sources
- [S1] ru.wikipedia, "Пе-2" (construction, nacelle rear = main gear bay, track 4.72 m, base 6.63 m), https://ru.wikipedia.org/wiki/Пе-2
- [S2] de.wikipedia, Petljakow Pe-2 ("einziehbares Heckspornfahrwerk"), https://de.wikipedia.org/wiki/Petljakow_Pe-2
- [S3] EcuRed, Petlyakov Pe-2 (900 x 300 low-pressure tyres), https://www.ecured.cu/Petlyakov_Pe-2
- [S4] Forum post: main units "folded rearward into the underside of the nacelles", https://groups.google.com/g/rec.aviation.military/c/d-zpIXzAXk8
  (secondary; seen only as a search result excerpt, page not opened)
- [S5] airwar.ru, Pe-2 (ski version: usual gondola plus panels), https://www.airwar.ru/enc/bww2/pe2.html
- [S6] Wikimedia Commons: Pe-2FT MWP 01..05, "Petlyakov Pe2FT -ID unknown- (11055344944)" and (11055340114),
  Muzeum Wojska Polskiego, Warsaw. Local copies in ~/.cache/iron-skies/gear/photos/pe2/.
- [S7] military-history.fandom.com, Pe-2 (skis "like the normal wheeled gear, retracted backwards"),
  https://military-history.fandom.com/wiki/Pe-2 (secondary; search result excerpt only, page not opened)
- [S8] IL-2 Great Battles museum, Pe-2 ser.35, https://il2sturmovik.com/museum/bombers/pe-2-ser35/
- [S9] weaponsandwarfare.com, Pe-2 (twin doors mentioned), https://weaponsandwarfare.com/?p=14121 (secondary)
- [S10] migflug.com, Pe-2 ("retractable tailwheel"), https://migflug.com/aircraft/petlyakov-pe-2/
