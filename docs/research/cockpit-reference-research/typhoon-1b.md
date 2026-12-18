# Hawker Typhoon Mk Ib — cockpit reference dossier

**Iron Skies ID:** `typhoon-1b`  
**Confidence:** Medium — AP 1804A plates + CC0 wartime cockpit photo; exact sight mark and some panel items need confirmation.  
**Summary:** The Typhoon Ib shares the Hawker blind-flying panel + Sabre engine cluster family with Tempest, but the current builder's 19-dial panel and Mk II sight need verification against AP 1804A plate 19–20 and the 1944 cockpit photo.

## Local material (git-ignored)

- Open photos: **1**; reference-only images/documents: **2**; manuals/text extracts: **1**; diagrams: **2**; video frames/clips: **0 / 0**.
- Local paths: `reference-photos/cockpit-research/typhoon-1b/{photos,reference-only,manuals,diagrams,video-frames,videos}/`; provenance/licence in `reference-photos/cockpit-research/manifest.json`.
- Existing IL-2 BoS refs (proprietary, separate folder): **4** file(s) in `reference-photos/il2-bos-cockpits/typhoon-1b/`.
- Manuals/extracts held: `AP1804A_Typhoon_IA_IB_Pilot_Notes_2nd_ed_Nov1943.pdf`
- Diagrams held: `AP1804A_p019_cockpit_illustrations_plate1.jpg`; `AP1804A_p020_cockpit_illustrations_plate2.jpg`
- Reference-only photos (not asset input): `Typhoon_cockpit_instrumentation_3276177313_.jpg`; `Typhoon_cockpit_instrumentation_3276997824_.jpg`

## Primary-source findings

- AP 1804A Pilot's Notes (2nd ed., Nov 1943) Part V illustrations (PDF p19–20) include cockpit plates/keys and a fuel-system diagram; the PDF pages are two-page spreads (fuel diagram + plate on p19, key + plate on p20).
- Open CC0 wartime photo “Cockpit of Hawker Typhoon, 1944” (297×400) shows the Hawker tubular cockpit with blind-flying panel, engine cluster, gunsight and side consoles; two larger CC BY-SA 2.0 photos of a preserved Typhoon cockpit are held reference-only (not asset input).
- Expected Hawker Typhoon Ib fit: standard RAF blind-flying panel (ASI, horizon, altimeter, VSI, turn, direction/compass), engine cluster with RPM, boost, oil temp, coolant/radiator temp, oil pressure, fuel contents, flap position, pneumatic brake pressure, oxygen, clock/voltmeter class items; the Sabre engine uses a boost gauge in lb/sq in and rpm scale to ~4000.
- IL-2 BoS refs (4 files) show the late sliding-bubble Typhoon Ib cockpit for visual comparison only.

## Current Iron Skies cockpit audit

- Current builder has 19 dials: Airspeed, Horizon, Climb, Altitude, AltitudeThousands, Direction, Turn, Compass, Rpm, Boost, Coolant, OilTemp, Fuel, Flap, OilPressure, AirPressure (brake air), Clock, Volts, OxygenGauge; Mk II reflector sight.
- The panel concept matches the RAF blind-flying + Sabre engine cluster, but exact layout/key must be checked against AP 1804A p19–20; the extracted pages are low-resolution two-page spreads and include a fuel diagram.
- Sight is a generic `REFLECTOR SIGHT MK II` (Mk II class); late Typhoon Ib aircraft often carried Mk II* reflector or Mk IID gyro sights. Verify the exact mark from the 1944 photo/preserved aircraft before keeping the placard.
- Check whether a separate AltitudeThousands dial is justified (usually one altimeter with 1000-ft drum), and whether oxygen is a panel gauge or regulator-mounted (current has oxygen gauge on panel + Oxygen placard).

## Gaps / next research

- Transcribe AP 1804A cockpit plate keys (p19–20) and crop the cockpit plate cleanly from the fuel-diagram side.
- Confirm gunsight mark, panel gauge ranges, and brake/flap/oxygen item layout.
- Find a higher-resolution open Typhoon Ib panel photo.

## Fix status

**2026-12-18 (Spec 0055 Step 13):** Fixed the split sliding-hood exterior classification in `art/aircraft/typhoon-1b/cockpit_geometry.toml` (`CanopyHoodGlass`/`CanopyHoodFrame` alongside `Canopy`), which removes the false outside-hood/glazing errors on the rebuilt LOD0. Verified the existing AP 1804A-concept RAF blind-flying + Sabre IIA panel (RPM, boost, radiator/oil temp, fuel contents, flap, oil/brake pressure, clock, volts, oxygen) and Mk II reflector sight; card audit 65 cards / 0 problems; geometry gate 0 defects (glazing 0.42 mm, clearance 251.43 mm); smoke test passed. **Still open:** exact AP 1804A plate key/layout, precise reflector sight mark (Mk II vs Mk II*/IID) and separate altitude-thousands/oxygen placement questions remain unverified.

## Source register (primary / open)

- Manual: `AP1804A_Typhoon_IA_IB_Pilot_Notes_2nd_ed_Nov1943.pdf` — https://stephentaylorhistorian.com/wp-content/uploads/2020/04/typhoon-1a1b.pdf
- Key open photos (full list + licences in manifest): `Cockpit_of_Hawker_Typhoon_1944.jpg`
