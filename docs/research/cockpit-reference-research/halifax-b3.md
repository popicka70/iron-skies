# Handley Page Halifax B Mk III — cockpit reference dossier

**Iron Skies ID:** `halifax-b3`  
**Confidence:** High — AP 1719C Fig. 1/Fig. 8 panel keys + AWM panel photo; current board is a generic Lancaster clone.  
**Summary:** AP 1719C gives a detailed Halifax pilot instrument panel key and separate flight-engineer panel key, and an AWM PD photo shows the real panel. Current 30-dial builder is an identical dial-list clone of Lancaster and misses the distinctive Halifax instruments/engineer station.

## Local material (git-ignored)

- Open photos: **3**; reference-only images/documents: **0**; manuals/text extracts: **1**; diagrams: **5**; video frames/clips: **0 / 0**.
- Local paths: `reference-photos/cockpit-research/halifax-b3/{photos,reference-only,manuals,diagrams,video-frames,videos}/`; provenance/licence in `reference-photos/cockpit-research/manifest.json`.
- Existing IL-2 BoS refs (proprietary, separate folder): **0** file(s) in `reference-photos/il2-bos-cockpits/halifax-b3/`.
- Manuals/extracts held: `AP1719C_Halifax_III_VII_Pilot_and_Flight_Engineers_Notes.pdf`
- Diagrams held: `AP1719C_p025_instrument_panel_fig1_and_key.jpg`; `AP1719C_p026_cockpit_view_of_pilot_and_key.jpg`; `AP1719C_p027_flight_engineers_panel_and_key.jpg`; `AP1719C_p028_cockpit_port_side_and_key.jpg`; `AP1719C_p032_flight_engineers_panel_Mk_VII_fig8.jpg`

## Primary-source findings

- AP 1719C Pilot's and Flight Engineer's Notes (Halifax III/VII; `manuals/`): p25 Fig. 1 Instrument Panel photo + key; p26 cockpit view of pilot; p27 flight engineer's panel + key; p28 cockpit port side + key; p32 Mark VII flight engineer's panel (Fig. 8) + key. Extracted in `diagrams/`.
- Fig. 1 key: camera warning light, oxygen flow meter, D.R. compass repeater, flaps indicator, A.R.I. destruction switches, beam approach indicator, bomb steering indicator, instrument flying panel, boost gauges, suction gauge, D.F. indicator switch, engine-speed indicators, bomb jettison handle, bomb doors warning lights, suction changeover cock, troop signalling lamps/switch, throttle friction lever, brakes & supply pressure gauge, landing lamps dipping lever, bomb-firing switch, starboard/port ignition switches, undercarriage indicator, horn warning light, air temperature gauge, auto-pilot pressure and trim gauge. Fig. 8 flight-engineer panel: oxygen valve, cowling gills motor controls/indicators, gills position indicators, long-range fuel pressure warning lights, booster-coil buttons, engine starting buttons, long-range fuel pump switches, fuel contents gauges + switch, oil temperature gauges, panel light switches, cylinder temperature gauges, oil pressure gauges, fuel pressure warning lights, long-range fuel pumps ground test buttons, refuelling tank contents gauges, warning light test buttons, replenishment pump switches, oil dilution switches, tank group pump switches/test buttons, oil cooler flaps controls/indicators, tank group fuel cock/control levers, crossfeed cock levers.
- Open photos: AWM instrument panel P01523.011 (PD, 450 px), IWM Halifax pilot in cockpit (PD), AWM crew at positions (PD). Attempts to fetch the AWM engineer panel/bombardier/crew-before-takeoff images failed (link-only). No IL-2 BoS refs.

## Current Iron Skies cockpit audit

- Current builder has 30 dials: Airspeed, Horizon, Climb, Altitude, AltitudeThousands, Direction (`DIR GYRO MK IA`), Compass, TurnBank (`TURN & SLIP 6A/675`), Rpm1–4, Boost1–4, Coolant1–4 (`CYL HEAD`), OilTemp1–4, FuelQty, FlapInd (`FLAPS/HYD`), VoltsAmps (`24V D.C. BUS`), Pitch/Roll/YawTrim.
- It is the same 30-dial list as Lancaster — generic RAF four-engine template rather than the AP 1719C panel. Missing distinct Halifax items from Fig. 1/8: oxygen flow meter, bomb steering/beam approach indicator, A.R.I. destruction switches, bomb doors warning, suction changeover/gauge, brake + supply pressure gauge, air temperature gauge, autopilot pressure & trim gauge, horn warning, flaps/undercarriage indicators, and all the separate flight-engineer panel gauges (fuel contents, oil pressure, cylinder temp, fuel pressure warnings, long-range/replenishment pumps, gills, etc.).
- It adds generic `Coolant1–4`/`OilTemp1–4`/`VoltsAmps` without evidence in the Fig. 1/8 key; these may live on the flight engineer's panel in different form. `Direction`/`TurnBank` labels need verification against Fig. 1 (D.R. compass repeater, A.P.I./beam approach).
- The engine-speed indicators and boost gauges are on the pilot panel in Fig. 1; oil pressure/cylinder temp/fuel contents belong on the flight engineer panel — split the stations as the manual does.

## Gaps / next research

- Transcribe AP 1719C p25 Fig. 1 and p27/p32 Fig. 8 keys into a full two-station builder layout.
- Retry AWM engineer-panel/bombardier/crew-before-takeoff PD photos; find higher-res panel photo.
- Confirm Halifax B III vs VII differences for the represented LV907 NP-F aircraft.

## Fix status

**2026-12-18 (Spec 0055 Step 12):** Fixed in the hero cockpit using AP 1719C Fig. 1/Fig. 3: expanded atlas to 7×7; added the pilot-board oxygen-flow meter, brakes/supply pressure, air-temperature and auto-pilot pressure/trim gauges; rebuilt the flight-engineer board with four fuel-contents gauges (outboard/inboard port and starboard) and a fifth 4-Hercules matrix row of oil-pressure gauges alongside the flap/voltmeter/bus strip. Builder card audit 122 cards / 0 problems, exterior penetration 0 verts; geometry gate 0 defects (glazing 4.49 mm, clearance 269.31 mm); smoke test passed. **Still open:** full Halifax III vs VII (LV907 NP-F) flight-engineer panel transcription, bomb-doors/horn warning lamps, A.R.I./oxygen flow-meter physical details and the AWM engineer-panel photo (still link-only).

## Source register (primary / open)

- Manual: `AP1719C_Halifax_III_VII_Pilot_and_Flight_Engineers_Notes.pdf` — https://stephentaylorhistorian.com/wp-content/uploads/2020/04/halifax3-7.pdf
- Key open photos (full list + licences in manifest): `Halifax_crew_at_positions_AWM_012799.jpg`; `Halifax_instrument_panel_AWM_P01523.011.jpg`; `Halifax_pilot_WWII_IWM_D_6051.jpg`
