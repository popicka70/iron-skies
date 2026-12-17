# Avro Lancaster B Mk I — cockpit reference dossier

**Iron Skies ID:** `lancaster-b1`  
**Confidence:** Medium — AP 2062A pilot and flight-engineer panel plates + CC0 interior photos; current board is a generic Halifax clone.  
**Summary:** AP 2062A separates the pilot's panel (p23) from the flight engineer's panel (p24), and open photos show the real Lancaster flight deck. Current builder collapses both into one 30-dial board identical to Halifax.

## Local material (git-ignored)

- Open photos: **6**; reference-only images/documents: **1**; manuals/text extracts: **1**; diagrams: **3**; video frames/clips: **0 / 0**.
- Local paths: `reference-photos/cockpit-research/lancaster-b1/{photos,reference-only,manuals,diagrams,video-frames,videos}/`; provenance/licence in `reference-photos/cockpit-research/manifest.json`.
- Existing IL-2 BoS refs (proprietary, separate folder): **0** file(s) in `reference-photos/il2-bos-cockpits/lancaster-b1/`.
- Manuals/extracts held: `AP2062A_Lancaster_I_III_X_Pilot_and_Flight_Engineers_Notes.pdf`
- Diagrams held: `AP2062A_p022_location_of_controls.jpg`; `AP2062A_p023_pilots_panel.jpg`; `AP2062A_p024_flight_engineers_panel.jpg`
- Reference-only photos (not asset input): `Inside_the_Avro_Lancaster.JPG`

## Primary-source findings

- AP 2062A Pilot's and Flight Engineer's Notes (Lancaster I/III/X; `manuals/`): p22 location of controls, p23 pilot's panel, p24 flight engineer's panel (extracted in `diagrams/`). The Lancaster is a single-pilot, offset-port-seat aircraft with a separate flight engineer station behind/right; the pilot's panel is the RAF blind-flying panel + engine gauges, while the flight engineer has fuel contents, oil/coolant temperatures, pressures, rpm/boost, electrical and fuel-system controls.
- Open photos: five CC0 John Veit photos of the Paine Field Lancaster B Mk I interior (`Lancastb`–`f`) and a CC BY 2.0 Elsham Wolds museum instrument panel (`Avro_Lancaster_Instrument_Panel`). The CC BY-SA `Inside_the_Avro_Lancaster` file was moved to reference-only.
- No IL-2 BoS refs (Lancaster not in IL-2 GB). A PD AWM “G for George controls” photo failed to download and remains a link-only source.

## Current Iron Skies cockpit audit

- Current builder has 30 dials: Airspeed, Horizon, Climb, Altitude, AltitudeThousands, Direction (DIR GYRO MK IA), Compass, TurnBank, Rpm1–4, Boost1–4, Coolant1–4 (`RAD TEMP`), OilTemp1–4, FuelQty, FlapInd, VoltsAmps, Pitch/Roll/YawTrim.
- Its dial list is identical to the Halifax build (30 names same) — a shared generic RAF four-engine template. It does not separate pilot's panel from flight engineer's panel nor place the flight engineer station/controls.
- Missing/uncertain: navigator/bomb-aimer and wireless-operator panels, propeller feathering, fuel tank selection/crossfeed, engine priming/starting, fire/extinguisher, oxygen, electrical panel switches/breakers, undercarriage/flap indicators, trim indicators, autopilot (if fitted), and correct Merlin XX gauge ranges/labels.
- Use AP 2062A p23/p24 + Paine Field photos to rebuild both stations; verify `FlapInd` vs real flap indicator, `VoltsAmps` and `Direction` labels.

## Gaps / next research

- Transcribe AP 2062A p23 pilot panel and p24 flight-engineer panel keys and compare with current 30-dial layout.
- Obtain open flight-engineer panel photo (the failed AWM G-for-George controls PD image is a candidate).
- Confirm Lancaster B I vs B III/X differences for the represented aircraft.

## Source register (primary / open)

- Manual: `AP2062A_Lancaster_I_III_X_Pilot_and_Flight_Engineers_Notes.pdf` — https://stephentaylorhistorian.com/wp-content/uploads/2020/04/lancaster-iiiiii-and-x.pdf
- Key open photos (full list + licences in manifest): `Avro_Lancaster_Instrument_Panel.jpg`; `Lancastb.jpg`; `Lancastc.jpg`; `Lancastd.jpg`; `Lancaste.jpg`; `Lancastf.jpg`
