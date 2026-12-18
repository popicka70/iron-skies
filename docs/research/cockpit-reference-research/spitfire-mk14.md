# Supermarine Spitfire F Mk XIVe — cockpit reference dossier

**Iron Skies ID:** `spitfire-mk14`  
**Confidence:** Good — primary panel key collected; no exact Mk XIV interior photo yet.  
**Summary:** AP 1565TW gives a clear instrument-panel key and both cockpit-side keys; current builder adds a fuel-pressure dial, omits the voltmeter/tab indicator, and has an internal Mk IID vs Mk IIE gunsight contradiction.

## Local material (git-ignored)

- Open photos: **1**; reference-only images/documents: **0**; manuals/text extracts: **1**; diagrams: **3**; video frames/clips: **0 / 0**.
- Local paths: `reference-photos/cockpit-research/spitfire-mk14/{photos,reference-only,manuals,diagrams,video-frames,videos}/`; provenance/licence in `reference-photos/cockpit-research/manifest.json`.
- Existing IL-2 BoS refs (proprietary, separate folder): **4** file(s) in `reference-photos/il2-bos-cockpits/spitfire-mk14/`.
- Manuals/extracts held: `AP1565TW_Spitfire_XIV_XIX_Pilot_Notes_1945.pdf`
- Diagrams held: `AP1565TW_p018_key_fig1_and_instrument_panel.jpg`; `AP1565TW_p019_cockpit_port_side_and_key.jpg`; `AP1565TW_p020_cockpit_starboard_side_and_key.jpg`

## Primary-source findings

- AP 1565TW Part V: Fig. 1 instrument panel (key on p18) lists: gun firing pushbutton, pneumatic pressure gauge, ignition switches, undercarriage indicator master switch, tailwheel indicator, undercarriage indicator, radio pushbutton controller, oxygen regulator, flap control, instrument flying panel, voltmeter, engine speed indicator, cockpit ventilator control, supercharger override switch, supercharger warning light, boost gauge, coolant temperature gauge, oil temperature gauge, oil pressure gauge, fuel contents gauge, fuel pressure warning light, starter breech reloading control, engine starter pushbutton, fuel cock control, cockpit floodlight switches, camera gun pushbutton, elevator tab indicator, and brake lever.
- Figs. 2–3 (p19–20) give cockpit port and starboard side plates/keys; the blind-flying panel is the standard RAF 6-dial cluster, with the Griffon engine gauges on the right sub-panel.
- Fuel pressure is only a warning light in the primary panel key; a dedicated fuel-pressure gauge is not listed. The voltmeter, elevator-tab indicator, pneumatic pressure gauge, and supercharger warning light are explicitly listed.
- The only kept open photo is a CC BY 2.0 Mk XVIII at Oshkosh (open canopy, cockpit visible from outside); it is a close Griffon variant but not an instrument-panel macro. The Mk IX `Spitfire_cockpit.jpg` duplicate was excluded as the wrong variant.

## Current Iron Skies cockpit audit

- Current builder has 16 dials: Airspeed, Horizon, Climb, Altitude, Direction, Turn, Compass, Rpm, Boost, Coolant, OilTemp, Fuel, OilPressure, FuelPressure, Brakes, Oxygen. It uses a standard 6-dial blind-flying panel plus Griffon gauges.
- It models `FuelPressure` as a full dial (e.g. 0–10 lb/sq in scale) whereas AP 1565TW Fig. 1 item 21 is a fuel-pressure warning light only.
- It has no voltmeter (item 11) and no elevator-tab indicator (item 27); its `Brakes` gauge is plausible for the pneumatic system but should be checked against item 2/key.
- Sight geometry comments say G.G.S. Mk IID, but the sight placard text/atlas labels it `GYRO GUNSIGHT MK IIE` (same string also used by Tempest). This is an internal inconsistency; verify the correct wartime mark and make geometry/atlas agree.

## Gaps / next research

- Exact Mk XIVe interior/panel photo (the failed CC BY Mk XVIII cockpit image was replaced only by an exterior/open-canopy shot).
- Confirm sight mark (Mk IID vs Mk II* vs Mk IIE), panel warning-light layout, and whether a brake-pressure gauge was fitted.
- Check supercharger override switch/warning lamp placement against p19–20 cockpit side keys.

## Fix status

**2026-12-18 (Spec 0055 Step 5):** Fixed in the hero cockpit: fuel-pressure gauge removed and existing red warning lens wired as `FuelPressureWarningLamp`; added `Voltmeter` and `ElevTrimGauge` dials; sight placard corrected to `GYRO GUNSIGHT MK IID`; exterior `cockpit_geometry.toml` updated for the split bubble hood (`CanopyHoodGlass`/`CanopyHoodFrame`/`WindscreenFrame`). Atlas/GLB rebuilt and geometry/smoke gates passed. Exact Mk XIV interior photo and brake-pressure gauge confirmation remain open.

## Source register (primary / open)

- Manual: `AP1565TW_Spitfire_XIV_XIX_Pilot_Notes_1945.pdf` — https://www.docdroid.com/file/download/soV1A9s/pilots-notes-for-spitfire-xiv-xix-pdf.pdf
- Key open photos (full list + licences in manifest): `Spitfire_Mk_XVIII_at_2006_Oshkosh_Air_Show_Flickr_261274331.jpg`
