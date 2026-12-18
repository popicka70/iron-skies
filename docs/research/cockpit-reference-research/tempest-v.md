# Hawker Tempest Mk V — cockpit reference dossier

**Iron Skies ID:** `tempest-v`  
**Confidence:** Medium — AP 2458C panel photo + keys are strong; no usable open interior photo yet.  
**Summary:** AP 2458C Fig. 1 key gives the Tempest V panel items and reveals missing warning lights plus a clock/watch-holder discrepancy; the current gyro sight mark lacks primary confirmation.

## Local material (git-ignored)

- Open photos: **0**; reference-only images/documents: **0**; manuals/text extracts: **1**; diagrams: **4**; video frames/clips: **0 / 0**.
- Local paths: `reference-photos/cockpit-research/tempest-v/{photos,reference-only,manuals,diagrams,video-frames,videos}/`; provenance/licence in `reference-photos/cockpit-research/manifest.json`.
- Existing IL-2 BoS refs (proprietary, separate folder): **4** file(s) in `reference-photos/il2-bos-cockpits/tempest-v/`.
- Manuals/extracts held: `AP2458C_Tempest_V_Pilot_Notes_Jul1944.pdf`
- Diagrams held: `AP2458C_p032_instrument_panel_fig1.jpg`; `AP2458C_p033_key_instrument_panel.jpg`; `AP2458C_p034_cockpit_port_starboard_figs2-3.jpg`; `AP2458C_p035_key_cockpit_port_starboard.jpg`

## Primary-source findings

- AP 2458C Pilot's Notes (Jul 1944): p32 Fig. 1 instrument panel photo, p33 key, p34 cockpit port/starboard plates, p35 keys (all extracted in `diagrams/`).
- Fig. 1 key (p33): 1 undercarriage indicator switch, 2 ignition switches, 3 watch holder, 4 undercarriage warning light, 5 oxygen regulator, 6 undercarriage indicator, 7 starter and booster-coil switches, 8 contactor switch, 9 remote contactor, 10 flap position indicator, 11–15 dimmer switches (port/starboard cockpit, gun sight, compass) and spare bulbs, 16 engine speed indicator, 17 boost gauge, 18 fuel tank contents gauge, 19 main tank fuel contents gauge, 20 compass card holder, 21 oil temperature gauge, 22 oil pressure gauge, 23 coolant temperature gauge, 24 fuel pressure warning light, 25 power failure warning light, 26 pneumatic pressure gauge.
- The central instrument flying panel (ASI, horizon, altimeter, VSI, turn, compass) is visible in the p32 plate but not individually numbered in the key; the engine gauges (rpm, boost, oil/coolant temp, oil pressure) sit on the right sub-panel, fuel contents on the right/lower, oxygen regulator at left.
- No open Tempest V interior photo is held: all seven downloaded Commons files are exteriors; the attempted PD/CC BY interior files (`RAF Museum Hendon 26488477669`, etc.) were not retrieved. IL-2 BoS refs (4 files) show the Series 2 cockpit.

## Current Iron Skies cockpit audit

- Current builder has 18 dials: Airspeed, Horizon, Climb, Altitude, Direction, Turn, Compass, Rpm, Boost, Coolant, OilTemp, Fuel (main 0–76 imp gal), OilPressure, BrakeAir, WingFuel (0–40), Clock (MK IIIC 8 days), Volts, OxygenGauge; sight `GYRO GUNSIGHT MK IIE`.
- Missing vs key: fuel-pressure warning light (item 24) and power-failure warning light (item 25) are not represented; the key has a watch holder (item 3), not an 8-day MK IIIC clock, and no voltmeter is listed in the panel key (current adds `Volts`).
- Two fuel gauges (`Fuel` main tank 76 gal + `WingFuel` wing tanks) match items 18–19 conceptually; check labels/ranges against the p32 plate and Sabre II fuel capacity.
- Gyro sight mark `MK IIE` is not confirmed by AP 2458C key/plate; verify whether the Tempest V used Mk IID/Mk II* and update placard/geometry. Oxygen gauge on panel should be checked (key item 5 is oxygen regulator; current also has a side regulator dial).

## Gaps / next research

- Obtain an open Tempest V interior photo (try RAF Museum Hendon image or IWM/PD museum photo again).
- Transcribe p32/p34 plate placards and confirm altimeter (1000-ft drum), clock/watch holder, voltmeter and warning-light positions.
- Resolve exact gunsight mark.

## Fix status

**2026-12-18 (Spec 0055 Step 6):** Fixed in the hero cockpit: added `FuelPressureWarningLamp` and `PowerFailureWarningLamp` with red warning placards, replaced the erroneous 8-day clock with the AP 2458C watch holder, and updated `cockpit_geometry.toml` for the split bubble hood. Atlas/GLB rebuilt and geometry/smoke gates passed. Sight mark (`Mk IIE`) remains unverified; no usable open Tempest V interior photo yet.

## Source register (primary / open)

- Manual: `AP2458C_Tempest_V_Pilot_Notes_Jul1944.pdf` — https://stephentaylorhistorian.com/wp-content/uploads/2020/04/tempestv-pilotnotes.pdf
