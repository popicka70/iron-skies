# Engine sound: mechanics, synthesis, and recordings

The player generator uses the same synthesiser in single-player, multiplayer and the offline
renderer. It ships no samples and reads flight state without writing to it. Spec
[0020](../specs/0020-engine-sound.md) tracks acceptance.

## What to listen for

**Combustion.** Over a four-stroke cycle (720°) each cylinder fires once, so mean event
rate is `RPM × cylinders / 120`. This is not necessarily the loudest line. The common
60° V12 with a six-throw crank gives one event every 60°; the ordering decides which
bank and which exhaust stub radiates each event. The Merlin, Griffon, Allison, DB 605
and Jumo 211/213 are not interchangeable just because they have the same average rate.
The sleeve-valve Sabre couples two flat-12 cranks: two cylinders fire together at each
60° event rather than 24 evenly spaced events. At 3,700 RPM that is 740 individual
combustions/s but a 370 Hz paired pulse train. See Daniel Whitney's
[AEHS firing-order diagrams](https://www.enginehistory.org/Piston/fo/FO.shtml) and
[data](https://www.enginehistory.org/Piston/fo/engine.txt), and the [1942 *Flight* account of the Sabre](https://www.enginehistory.org/members/Sabre1.php).

In a nine-cylinder radial the firing order walks every other cylinder around the row,
wrapping through `1, 3, 5, 7, 9, 2, 4, 6, 8`. Twin-row 14- and 18-cylinder designs
interleave staggered rows of seven or nine. Real exhaust arrivals have different weights
and delays even when crank-angle events are evenly spaced. Projecting the two rows and
port positions differently creates sub-orders and amplitude modulation; a lope is not
proof that ignition is uneven. The sleeve-valve Hercules has different port geometry
from a poppet-valve BMW or Wright. Individual ejector stubs retain sharp pressure edges;
a collector combines different pulse paths, and shrouds/flame dampers attenuate high
frequencies. Open exhaust may afterfire when the throttle closes, not on every closure.
See [FAA-H-8083-32B chapters 1, 3 and 7](https://www.faa.gov/regulationspolicies/handbooksmanuals/aviation/faa-h-8083-32b-aviation-maintenance-technician).

**Propeller.** Blade-pass frequency is `RPM × (prop RPM / crank RPM) × blades / 60`.
For a 3,000 RPM Mk IX with a .477 reduction and four blades that is 95.4 Hz
(firing 300 Hz). The helical tip Mach estimate combines tangential tip speed and forward
speed in quadrature. Loading and thickness noise contain blade-pass harmonics; the
relative amplitude depends on thrust, torque, speed and observer angle. Transonic tips
produce more high orders and rasp (the synth brings these in progressively around Mach
0.8–0.9). A constant-speed governor controls pitch, so advancing power can make
substantially more sound without much RPM change. The sim does not expose blade angle;
MAP and airspeed are proxies, not a propeller force/noise computation. See
[NACA, *Propeller Rotation Noise Due to Torque and Thrust*](https://ntrs.nasa.gov/citations/19930081525),
[Hubbard, NASA RP-1258 vol. 1](https://ntrs.nasa.gov/citations/19920001380), and
the [A&AEE Tempest V report](https://www.wwiiaircraftperformance.com/org/tempest/tp.html)
(4.27 m four-blade prop and reported 0.94 helical tip Mach in one full-power condition).

**Boost and load.** Centrifugal impeller vane pass is
`RPM × impeller/crank ratio × vanes / 60`. Two-speed drive changes that frequency even
at constant engine RPM; two stages are not the same as two drive speeds. The Merlin 60
and Griffon 65 have both; the DB 605's barometrically controlled fluid coupling varies
speed progressively. GE turbo-superchargers are separate exhaust-driven machines:
P-47, P-38, B-17 and B-24 add a slower-responding whine from a load/altitude demand proxy.
Higher manifold pressure usually means more mass and pressure per firing, brighter
pulses and stronger prop loading, not just higher pitch. The audible boost shifts use
the sim gearbox crossover when available (currently Griffon, introduced in `90f063a`);
otherwise the authored altitude is an audio approximation, with hysteresis. Its DB
coupling uses an altitude ramp, not a hydraulic simulation.

**Turbojet.** The Jumo 004B is a single-shaft, eight-stage axial compressor and one-stage
turbine, nominally 8,700 RPM. Each blade row can radiate `shaft RPM × blade count / 60`
and interaction tones, but the game uses one representative compressor order and one
turbine order, plus shaft-rate modulation. Listen for the whine sweeping up as S3's
shaft accelerates, against the much steeper rise of exhaust mixing noise with power.
The latter uses a bounded speed-to-the-fourth *amplitude* proxy, motivated by the
eighth-power idealised acoustic-power relationship, not a calibrated SPL or jet velocity
model. A flame-out takes away the combustion-supported jet roar and turbine component;
the compressor can still windmill. Ordinary sorties start at idle, not from a cold
starter sequence. See [Smithsonian 004B data](https://collections.si.edu/search/detail/edanmdm:nasm_A19670124000),
[Meher-Homji, ASME 96-GT-457](https://asmedigitalcollection.asme.org/GT/proceedings/GT1996/78736/V002T02A012/243813),
and [Lighthill, 1952](https://doi.org/10.1098/rspa.1952.0060).

**Listener.** Chase keeps the open mix. Cockpit fades to a low-pass airframe/canopy
path (680 Hz pole plus direct leakage). Engines are panned separately by station and
mixed with independent phases and a ±0.3% presentation-only offset, so the Mosquito
and Lancaster beat even when the underlying engine RPMs are identical. Remote
aircraft, propagation distance, observer directivity, canopy position and Doppler are
not modelled.

## Roster parameters and provenance

`engineSound` is an aircraft-level JSON object for a shared installation, or an array
in flight-engine order (e.g. the handed P-38). It is read separately from the flight
configuration. Missing profiles preserve the legacy generator; `--legacy-engine-audio`
forces it. Typical piston values below are litres, prop/crank ratio × blades, and
impeller/crank ratio(s). Exhaust names describe the acoustic approximation, not the
exact collector plumbing. `≈` identifies transferred/provisional acoustic values, not
measurements of the specific installation. Vane counts (12–16), most shift heights,
the jet's representative 32-blade compressor order, transfer functions and gains are
authored assumptions unless noted.

| Aircraft (count) | Examined engine; installation | Mechanical sources |
| --- | --- | --- |
| Spitfire LF IX (1) | Merlin 66, V12 27.0; .477 × 4; stubs; two-stage 5.79/7.06 | [Merlin 60-series data](https://airpages.ru/eng/mt/merlin02.shtml), [Spitfire IX tests](https://www.wwiiaircraftperformance.com/org/spitcom/spitfire-IX.html), AEHS |
| P-51D-25 (1) | Packard V-1650-7, V12 27.0; .479 × 4; stubs; two-stage ≈5.8/7.35 | [V-1650 manual catalogue](https://onlineaviationlibrary.com/products/packard-v-1650-merlin-aircraft-engine-manuals-bundle-download), AEHS |
| Mosquito FB VI (2), Lancaster B.I (4) | Merlin 25 and Merlin XX-series respectively, V12 27.0; .477 × 3, stubs and dampers respectively; single-stage two-speed ≈6.39/8.35 | [Rolls-Royce single-stage overhaul manual listing, T.S.D. 293](https://app.aircorpslibrary.com/document/viewer/rrmer4), AEHS; aircraft `validation.md` |
| Spitfire XIV (1) | Griffon 65, V12 36.7; .51 × 5; stubs; two-stage ≈6.1/8.15 | [A&AEE/RAE Mk XIV trials](https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_Perf_Test.html), AEHS |
| P-38J (2) | V-1710-89/-91, V12 28.0; .5 × 3; turbo exhaust, 8.10 mechanical plus GE turbo ≈24 krpm | [AEHS Allison specs (F17R/L)](https://www.enginehistory.org/Piston/Allison/AllisonSpecs/AllisonSpecs.shtml), AEHS order diagrams |
| Bf 109 G-6/K-4 (1 each), Bf 110 G-4 (2) | DB 605 family, inverted V12 35.7; .593/.532/.593 × 3; stubs/stubs/dampers; fluid coupling ≈6–10 | [DB 605 handbook catalogue](https://onlineaviationlibrary.com/products/daimler-benz-db-605-aircraft-engine-technical-library), [fluid-coupling description](https://powerplants.warbirdsresourcegroup.org/german_daimler-benz_DB_605_design.html), AEHS (605A/B order also used for K-4) |
| He 111 H-16, Ju 88 A-4 (2 each) | Jumo 211 F/J family, inverted V12 35.0; ≈.645 × 3; collector voicing; ≈6.0/8.8 | [Jumo 211 F/J manuals catalogue](https://onlineaviationlibrary.com/products/junkers-jumo-211-engine-manuals-collection), [.645 family figure for the 211A](https://fr-academic.com/dic.nsf/frwiki/899657), AEHS |
| Fw 190 D-9 (1) | Jumo 213 A, inverted V12 35.0; ≈.417 × 3; stubs; ≈6.21/9.20 | [Jumo 213 development/variants](https://www.wikiwand.com/en/articles/Jumo_213A), AEHS 213A (not the 213E order) |
| Fw 190 A-8 (1) | BMW 801 D-2, radial 14, 41.8; ≈.54 × 3; stubs; ≈5.07/7.46 | [BMW 801 archive](https://luftfahrt-archiv-hafner.de/Motoren_Luftschrauben/bmw.html), [TIGHAR engine notes](https://tighar.org/Projects/Histpres/Corrosion_Report/bmw801.html), [variant discussion](https://ww2aircraft.net/forum/threads/fw-190-engines.5574/); cooling fan not modelled |
| Typhoon IB, Tempest V (1 each) | Sabre IIA, sleeve-valve H24 36.7; .274 × 3/4; stubs with paired pulses; ≈6.2/8.4 | [*Flight*/AEHS](https://www.enginehistory.org/members/Sabre1.php), AEHS timing/order, [A&AEE Tempest test](https://www.wwiiaircraftperformance.com/org/tempest/tp.html); Typhoon models the three-blade fit |
| P-47D-25 (1), B-26B (2) | R-2800-59/-43, radial 18, 46.0; ≈.5 × 4; turbo/collector; 7.6 plus ≈22 krpm turbo / ≈7.6/9.9 | [AEHS R-2800](https://www.enginehistory.org/Piston/P%26W/R-2800/r-2800.shtml), [FAA type sheet M](https://www.aviationhistorycanada.ca/type_certs/P%26W_R-2800%20M_(FAA).pdf) |
| B-17G (4) | Wright R-1820-97, radial 9, 29.9; .5625 × 3; turbo; 7.0 plus ≈22 krpm GE | [AEHS -97 dataplates](https://www.enginehistory.org/Dataplates/Cyclone9/Cyclone9Dataplates.shtml), [B-17 engine and turbo variants](https://www.aerovintage.com/2024/07/17/superchargers-engines-and-the-b-17/) |
| C-47 (2), B-24J (4) | R-1830-92/-65, radial 14, 30.0; ≈.5625 × 3; collector/turbo; ≈7.15/8.47 or ≈7.15 plus ≈22 krpm GE | [P&W B-24 instruction manual catalogue](https://app.aircorpslibrary.com/document/viewer/b24r1830impw), [New England Air Museum Twin Wasp](https://neam.org/pages/our-engines); aircraft `validation.md` |
| A-20G, B-25J (2 each) | Wright R-2600-23/-13, radial 14, 42.7; .5625 × 3; open/exposed exhaust voicing; 7.06/10.06 | [USAF museum R-2600-13 (16:9)](https://www.nationalmuseum.af.mil/Visit/Museum-Exhibits/Fact-Sheets/Display/Article/196236/wright-r-2600-13/), [Smithsonian R-2600](https://access.si.edu/object/nasm_A19660456000), [WRG engine drive data](https://powerplants.warbirdsresourcegroup.org/unitedstates_powerplants_wright_r2600.html) |
| Halifax B.III (4) | Hercules XVI, sleeve-valve radial 14, 38.7; ≈.4444 × 3; collector; ≈6.7/8.7 | [Halifax flight engineer notes](https://ibccdigitalarchive.lincoln.ac.uk/collections/document/33722), [Hercules variants and epicyclic gear](https://www.wikiwand.com/en/articles/Bristol_Hercules_Engines) |
| Ju 52/3m (3) | BMW 132A-family, radial 9, 27.7; ≈1 × 2; collector; ≈6.0 | [Deutsches Museum Ju 52/3m](https://digital.deutsches-museum.de/de/digital-catalogue/collection-object/1978-397/), [BMW 132 handbook catalogue](https://onlineaviationlibrary.com/products/bmw-132-aircraft-engine-manuals-technical-documents); assumes the two-blade configuration |
| Me 262 A-1a, Ar 234 B-2 (2 each) | Jumo 004 B, compressor 8 stages / ≈32 blades for the representative tone; turbine 1 stage / reported 61 blades | Smithsonian and ASME above; [61-blade secondary transcription](https://ww2-history.fandom.com/wiki/Junkers_Jumo_004_Engine) (not independently counted) |

## Reproduce and listen

From the repo root (`.NET 10`; comparison additionally needs FFmpeg, NumPy and Matplotlib):

```sh
cache="$HOME/.cache/iron-skies/engine-sound"
dotnet test --filter FullyQualifiedName~EngineSoundTests
dotnet run -c Release --project tools/audio -- render "$cache/wavs"
dotnet run -c Release --project tools/audio -- bench
python3 tools/audio/compare.py "$cache" --fetch
```

The 52 stereo sweeps are `<aircraft-id>-chase.wav` and `<aircraft-id>-cockpit.wav`
for the 26 flyable types, 16 seconds each. Start with `spitfire-mk9-chase.wav` versus
`fw190-a8-chase.wav` (smooth V12 vs. radial), then `tempest-v-chase.wav`,
`p47d-25-chase.wav`, `b25j-chase.wav`, and `me262-a1a-chase.wav`. Compare the cockpit
variant of each; headphones make the twins' stereo spread easier to hear. The piston
examples accelerate, raise load separately, reach the boost changeover where fitted, and
close throttle. The jet sweeps up from zero shaft speed. Source recordings and comparison
WAVs remain under `$cache/refs` and `$cache/comparison`.

In game, run the same aircraft twice with and without `--legacy-engine-audio`. For example:

```sh
XDG_DATA_HOME="$cache/xdg" godot --path game scenes/Main.tscn -- \
  --aircraft spitfire-mk9 --start-location airfield
# Add --legacy-engine-audio after the separator for the baseline.
```

Toggle cockpit/chase with the bound view-cycle control. Leave aircraft and conditions the
same; changing aircraft and power simultaneously obscures the comparison.

## Measurement against recordings

Four seconds per source, selected by video context and relatively stable low-order
ridges. Piston RPM is *apparent* RPM estimated from a putative blade-order ridge, or
half the second blade order, and rounded; the matched blade order is consequently not an
independent prediction. No recorded tach/MAP, geometry-to-microphone transfer, Doppler
correction, level calibration or independent hold-out set. Throttle/load, speed and
altitude are approximate controls in [`compare.py`](../../tools/audio/compare.py).
The legacy arm recreates the original steady-state generator equations, including
phase-locked equal-RPM engines; it uses the same numerical load as throttle.

| Reference (credit, licence) | Window | Apparent RPM | Interpretation |
| --- | ---: | ---: | --- |
| [Two Spitfires Flyby](https://freesound.org/people/Fight2FlyPhoto/sounds/142901/) — Fight2FlyPhoto, CC BY 3.0 | 20.5–24.5 s | 2,850 | Later pass is attributed to the Packard Merlin-powered IXe; analysed HQ MP3 preview |
| [Hahnweide 2011 Bf 109](https://commons.wikimedia.org/wiki/File:Hahnweide_Vintage_Air_Show_2011_-_Messerschmitt_Bf-109.ogv) — LEJ.approach/dvldi, CC BY 3.0 | 49–53 s | 2,760 | D-FWME was [restored with a DB 605A](https://airport-data.com/aircraft/D-FWME); strongest stable blade candidate is 2× |
| [Fw 190 A-5 + Bf 109 E-3](https://commons.wikimedia.org/wiki/File:Messerschmitt_BF_109_E-3_(Emil)_and_Focke_Wulf_190_A-5_make_a_fly-by_at_Paine_Field_USA_Aug_2011_with_sound.ogv) — John Veit/5shot, CC0 | 22–26 s | 2,175 | Early on-ground A-5 segment, before the edit to the Bf 109; original BMW 801, not an ASh-82 replica |
| [P-47D at Paine Field](https://commons.wikimedia.org/wiki/File:Republic_Aviation_-_P-47D_Thunderbolt_start-up_and_fly-by_at_Paine_Field_USA_Aug_2011_with_sound.ogv) — John Veit/5shot, CC0 | 37–41 s | 2,500 | Moving aircraft; strongest steady low line is the putative first blade order |
| [B-25 Mitchell at Paine Field](https://commons.wikimedia.org/wiki/File:B-25_Mitchell_Bomber_start-up_and_fly-by_at_Paine_Field_USA_Sept_2011_with_sound.ogv) — John Veit/5shot, CC0 | 38–42 s | 2,650 | Mixed twin, inferred motion-shifted RPM; not separate tach estimates |
| [ILA 2014 Me 262 display](https://commons.wikimedia.org/wiki/File:ILA_2014_-_Messerschmitt_Me-262_Flying_Display.ogv) — LEJ.approach/dvldi, CC BY 3.0 | 27–31 s | — | GE-powered replica; generic jet-noise proxy only, synthetic Jumo comparison at 8,000 RPM |

An alternate [Kogo G-10 recording](https://commons.wikimedia.org/wiki/File:Bf109g10.ogv)
is GFDL 1.2 only and was not used in the published analysis. No genuine Jumo 004 recording
with confirmed synchronised engine sound and usable licensing was identified.

### Harmonic peak positions

Values are Hz as **predicted → recording / legacy / calibrated**. Four peaks use the
mechanics above: blade pass, second blade pass, firing, and mechanical blower. A dash
means no peak above the script's local-background and relative-energy thresholds
within ±3.5% or 5 Hz (whichever is larger). Peaks can overlap unrelated orders; a small
delta alone is not source identification. Welch power uses a 16,384-sample Hann window
and 75% overlap (2.69 Hz bins). The GE rotor speeds and blade counts are not inferred.

| Reference | Prop | 2× prop | Firing | Mechanical blower |
| --- | --- | --- | --- | --- |
| Merlin | 90.6 → 92 / — / 92 | 181.2 → 180 / — / 180 | 285 → — / 285 / 285 | 4,400 → — / — / 4,401 |
| DB 605 | 81.8 → — / — / 81 | 163.6 → 164 / — / 164 | 276 → — / 277 / 277 | 3,907 → — / — / 3,908 |
| BMW 801 | 58.7 → — / — / 59 | 117.4 → 118 / — / 118 | 253.8 → — / — / 253 | 2,573 → — / — / 2,573 |
| R-2800 | 83.3 → 83 / — / 83 | 166.6 → 167 / — / 167 | 375 → 369 / — / 374 | 4,750 → — / — / 4,751 |
| R-2600 | 74.5 → 75 / — / 75 | 149 → 151 / — / 148 | 309.2 → 301 / — / 299 | 4,365 → — / — / 4,352 |
| Jet proxy | — | — | — | Jumo estimates: compressor 4,267 and turbine 8,133; not validated by the GE recording |

### Spectral distance and envelope

Hellinger distance on normalised one-sixth-octave power, 0 = identical spectrum
and 1 = disjoint power distributions. Compare **legacy → initial physical →
calibrated**; the initial values used the synth at `ac7d643` on the same windows.
The power centroid (35–12,000 Hz) is **recording / legacy / calibrated**, in Hz.
The last column gives the coefficient of variation of 5 ms RMS and the strongest
2–45 Hz envelope feature, for **recording / calibrated**. For a flyby that includes
changing distance or direction, those envelope statistics are not an isolated lope test.

| Reference | 35–1,600 Hz distance | 35–12,000 Hz distance | Centroid (Hz) | Envelope CV @ Hz |
| --- | --- | --- | --- | --- |
| Merlin | .868 → .795 → .744 | .879 → .814 → .759 | 966 / 204 / 245 | .38 @ 15.0 / .30 @ 19.3 |
| DB 605 | .878 → .764 → .641 | .878 → .763 → .639 | 515 / 197 / 257 | .26 @ 31.0 / .34 @ 36.8 |
| BMW 801 | .885 → .770 → .579 | .887 → .771 → .582 | 387 / 153 / 154 | .10 @ 39.0 / .39 @ 18.8 |
| R-2800 | .799 → .495 → .466 | .828 → .581 → .535 | 1,130 / 177 / 224 | .21 @ 4.5 / .27 @ 33.8 |
| R-2600 | .912 → .663 → .601 | .941 → .773 → .726 | 2,833 / 188 / 238 | .07 @ 14.3 / .39 @ 11.0 |
| GE jet proxy | .828 → .285 → .316 | .844 → .436 → .430 | 1,478 / 563 / 2,788 | .18 @ 2.5 / .14 @ 25.5 |

Takeaways from the inspected sheets: the recordings' bright, often curved second
blade-order lines were underrepresented in the initial synthesiser. The calibrated
mix strengthens the second and fourth orders (especially exposed twin-row installs)
and adds load-scaled broadband exhaust edge. The B-25 shows two drifting ridges; the
digital twins produce a narrower split and overstate envelope depth, as does the BMW.
The GE clip has a broad roar where legacy draws false piston lines, but the synthetic
jet is still brighter; softening the upper noise band improved wideband distance
while worsening low-band distance. Recorded piston centroids are markedly higher
even after the changes; microphone clipping, wind, crowd and compressed media all
contribute. Do not tune away those residuals by treating the clips as clean dyno data.

Each panel is independently normalised, with cyan lines at the predicted orders.
The plots are magnitude analyses, not recordings; source credits and licences above
also apply to derived panels.

![Recording, legacy and calibrated spectrograms: Merlin, DB 605, BMW 801](piston-fighters.png)

![Recording, legacy and calibrated spectrograms: R-2800, B-25 and GE jet proxy](radials-and-jet.png)

## Implementation and budget

`EngineSynth` bakes soft/hard 720° pressure pulse tables from per-cylinder width, order and
level; it then interpolates by load and processes a damped exhaust resonance. Propeller
and rotor components use phase-continuous sine tables, with near-Nyquist rotor fade.
Per-engine inputs are smoothed at buffer cadence; flame-out, fuel starvation, seizure
and feathering reduce the corresponding components without resetting phase. The audio
loop allocates nothing in managed code. Startup table generation and loading are not
part of the measured steady-state budget.

The `bench` command measures batches on this branch and asserts zero managed thread
allocation. `--profile-engine-audio` additionally times `SetEngine`, sample generation
and `AudioStreamGeneratorPlayback.PushBuffer` in a live game; it logs only when there
are nonempty fills and does not instrument the legacy path.

On a Ryzen 7 5800X3D, Release `bench` p95 for 735 samples (one 60 Hz frame at 44.1 kHz)
was **0.071 ms** for the Spitfire IX, **0.072 ms** for the Me 262, and **0.232 ms** for
the four-engine Lancaster, with zero managed allocations. At 4,096 samples the same
figures were 0.435, 0.402 and 1.172 ms. All 52 final WAV sweeps were 44.1 kHz stereo
PCM16 with no full-scale samples; the peak was 29,243 of 32,767 (B-25J chase).

The Debug game with Godot's headless Dummy backend requested much larger batches:
120 Lancaster fills averaging 4,096 samples, p50 **5.721 ms** and p95 **7.365 ms**
including submission. The offline DSP clears the 0.5 ms goal at 735 samples; this
headless result does not establish the budget for an end-to-end desktop audio frame.

```sh
XDG_DATA_HOME="$cache/xdg" godot --headless --path game --max-fps 60 scenes/Main.tscn -- \
  --theatre normandy-1944 --aircraft lancaster-b1 --start-location airfield \
  --profile-engine-audio --quit-after 15
```
