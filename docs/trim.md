# Aircraft trim fits

The `trim` object in each `game/assets/aircraft/<id>/aircraft.json` records the
cockpit-adjustable trim fitted to that type. A `false` axis is not an omitted piece of
simulation data: it means any fixed/bendable/ground-adjustable tab is not available to
the pilot in flight. If the `trim` object is absent, the loader preserves the legacy
behaviour: elevator `true`, aileron `false`, rudder `false`.

The optional authorities are normalised gameplay values (`0.30` elevator, `0.10`
aileron, `0.20` rudder), not historical tab-deflection ranges. No authority override is
present in the current aircraft set.

## Flyable aircraft

| Aircraft | Elevator | Aileron | Rudder | Historical evidence |
| --- | --- | --- | --- | --- |
| Spitfire LF Mk IX | yes | no, ground-set | yes | *Pilot's Notes for Spitfire IX, XI & XVI*, “Trimming tabs”: elevator tabs use handwheel 30 and the rudder tab uses handwheel 27; no cockpit aileron control is listed. [PDF](https://www.aviatorsdatabase.com/wp-content/uploads/2013/07/Spitfire-MK-IXXI-and-XVI-Manual.pdf) |
| Spitfire Mk XIV | yes | no, ground-set | yes | *Pilot's Notes for Spitfire XIV & XIX*, items (i)–(ii): elevator handwheel 55 and rudder handwheel 54. [PDF](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-xi-vx-ix.pdf) |
| P-51D-25 | yes | yes | yes | *AN 01-60JE-1, Pilot's Flight Operating Instructions for P-51D/K*, cockpit/control description and trim controls. [Scan](https://archive.org/download/01-60-jf-1-foi-p-51-h/01-60JE-1%282%29%20%20%20FOI%20P-51D%20K_text.pdf) |
| P-47D-25 | yes | yes | yes | *AN 01-65BC-1A, Pilot's Flight Operating Instructions for P-47D-25…-35*, cockpit controls/trim tabs. [Manual record](https://everyspec.com/ARMY/ARMY-General/P-47D-25--35_AIRCRAFT_PILOTS_OPERATING_INSTRUCTIONS_1945_57084/) |
| Typhoon IB | yes | no, ground-set | yes | *Pilot's Notes for Typhoon IA and IB*, “Trimming tabs”: elevator wheel and smaller rudder wheel; both cockpit-controlled and each has an indicator. [PDF](https://www.spruemaster.com/wp-content/gallery/manual/Hawker-Typhoon-1A1B-Pilots-Manual.pdf) |
| Tempest V | yes | no, ground-set | yes | *AP 2458C PN, Pilot's Notes for the Hawker Tempest V* (July 1944), trimming-tab section; the same elevator/rudder wheel layout is represented in the pilot's notes rather than an aileron-trim control. [Catalogue/manual record](https://www.aircraftmanuals.aero/MENU_COMMON/SDETAIL.asp?mID=840) |
| Bf 109 G-6 | yes | no, ground-set | no, ground-set | Finnish Aviation Museum translation of the G-6 pilot's notes describes post-take-off stabiliser trim; the cockpit-adjustable pitch control is the stabiliser, while roll/yaw tabs are ground set. [English pilot notes](http://www.virtualpilots.fi/hist/pdf/bf109g6_english.pdf) |
| Bf 109 K-4 | yes | no, ground-set | no, ground-set | *Bf 109 K-4 Flugzeug-Handbuch*, pilot controls and stabiliser adjustment; no cockpit aileron/rudder trimmer is fitted. [German manual](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/bf109k4_pilots_notes_original_german.pdf) |
| Fw 190 A-8 | yes | no, fixed/ground-set | no, fixed/ground-set | The A-8 pilot handbook describes the electrically adjustable horizontal stabiliser controlled from the left console; aileron/rudder use fixed trim edges. [Pilot handbook](https://msfs.dev-pset.com/assets/docs/Focke-Wulf%20Fw%20190%20A-8%20POH%20(français).pdf) |
| Fw 190 D-9 | yes | no, fixed/ground-set | no, fixed/ground-set | *Bedienungsvorschrift-Fl 8-190 D-9*, “Steuerwerk”: no elevator/aileron/rudder trim tabs, only bendable trim edges; the horizontal stabiliser alone is electrically adjustable by the pilot. [Manual record and public-domain scan](https://wartimearchive.com/document/8-190-d-9-bedienungsvorschrift-fl-teil-1-bedienungsanweisung-1944) |
| B-17G | yes | yes | yes | *AN 01-20EG-1, Pilot's Flight Operating Instructions for B-17G & Fortress II* (15 Sep 1944), cockpit controls and trim. [Archive record](https://wright.libraryhost.com/repositories/2/archival_objects/37703) |
| B-24J | yes | yes | yes | *Army Air Forces Pilot Training Manual for the Liberator B-24* (revised 1 May 1945), cockpit controls/checks and three-axis trim. [Museum of Flight record](https://digitalcollections.museumofflight.org/nodes/view/2825) |
| B-25J | yes | yes | yes | *Pilot Training Manual for the B-25 Mitchell Bomber*, AAF 50-11 (1 Apr 1945), controls and trim procedures. [Public-domain scan](https://archive.org/details/50-11_202105) |
| B-26B | yes | yes | yes | *Pilot Training Manual for the B-26* (AAF, 21 Dec 1944), flying controls and three trim axes. [Museum of Flight record](https://digitalcollections.museumofflight.org/nodes/view/2830) |
| A-20G | yes | yes | yes | *TO 01-40AL-1, Pilot's Flight Operating Instructions for A-20G-1-DO* (10 Mar 1943), cockpit/control description. [AirCorps catalogue](https://app.aircorpslibrary.com/aircraft/douglas-a-20-havoc) |
| Lancaster I | yes | yes | yes | RAF taxiing drill/checklist explicitly lists “Aileron O, Rudder O, Elevator 2–4 degrees” among the trimming tabs. [Primary checklist scan](https://www.lancaster-archive.com/lancaster%20-%202%20taxiing%20drill.pdf) |
| Halifax III | yes | yes | yes | Pilot's notes/checklist: take-off trim records “Elevator: 2 Nose Up; Rudder and Aileron: Neutral”, confirming all three pilot-set axes. [IBCC manual record](https://ibccdigitalarchive.lincoln.ac.uk/collections/document/28659) |
| Ju 88 A-4 | yes | no, ground-set | yes | *Ju 88 A-4 Flugzeug-Handbuch / flying operations material*, pilot control station: stabiliser and rudder trim are cockpit-adjustable; the aileron tab is ground set. [Primary manual record](https://archive.org/details/ju-88-a-4-flugzeug-handbuch-teil-1-rumpfwerk-werkschrift-1034-1-december-1941) |
| He 111 H-16 | yes | yes | yes | The H-series control description identifies Flettner trim on elevator and rudder and the aileron trim tab system; the three controls are set from the cockpit. [Technical description](https://www.flugrevue.de/klassiker/heinkel-he-111-technik-und-aerodynamik-des-erfolgsbombers/) |
| Bf 110 G-4 | yes | no, ground-set | yes | *Instructions for Flying the Messerschmitt 110*: each aileron has a ground-adjustable trimmer tab, while elevator and rudder trimming tabs are controlled by the pilot. [Instructions PDF](https://www.wwiiaircraftperformance.org/me110/AM_Flying_Instructions_Me110.pdf) |
| Ju 52/3m | yes | no, fixed/ground-set | no, fixed/ground-set | *Teil 3 Leitwerk* describes ground-adjustable aileron and flap trailing-edge straps and the mechanical flight controls; pitch trim is the pilot-adjusted longitudinal-trim installation. [Airframe manual](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/ju-52-teil-3-leitwerk.pdf) |
| C-47 | yes | yes | yes | *AN 01-40NC-1, Pilot's Flight Operating Instructions for C-47 series*: trim tabs on elevators, right aileron and rudder, operated from the pedestal by wheel/hand cranks. [Manual record](https://app.aircorpslibrary.com/document/viewer/fa3a1ebc-f741-4ab3-a85a-40fc4888a7fc) |
| Mosquito FB VI | yes | yes | yes | Pilot's notes, flying controls: elevator, rudder and aileron trimming-tab controls and indicators; all work in the natural sense. [Cockpit/control transcription](http://airpages.ru/eng/uk/mos_02.shtml) |
| P-38J | yes | yes | yes | *Pilot's Flight Operating Instructions for P-38H/J/L and F-5B*: elevator, aileron and rudder trim-tab controls/checklists, including instruction to neutralise rudder trim. [Manual PDF](https://www.theshermantank.com/wp-content/uploads/2015/12/PilotsFlightOperatingInstruction-for-Army-Models-P-38H-J-L-1-L-5-and-F-5b.pdf) |
| Me 262 A-1a | yes | no, ground-set | yes | *Pilot Handbook for the Me 262 A-1*: aileron tabs are ground adjustable, rudder has a cockpit tab, and a cockpit lever drives electric horizontal-stabiliser trim. [Manual PDF](https://zenoswarbirdvideos.com/Images/Me262/262PilotHandbook.pdf) |
| Ar 234 B-2 | yes | no, ground-set | yes | Luftwaffe Ar 234 operating/control material records pilot-adjustable stabiliser and rudder trim, while the aileron tab is rigged on the ground. [Primary-document collection](https://dn720001.ca.archive.org/0/items/flugzeuchhandbucher/Arado_Ar234_Dokumente_Konvolut_text.pdf) |

## Review rule

Only a trim control available to the pilot from the cockpit is represented. A servo,
balance tab, fixed tab or turnbuckle adjusted by groundcrew is not a runtime trim axis.
Where variant-specific wording is unavailable, the source for the closest same-series
manual is used only when the documented control arrangement is common across that
series; this is recorded in the aircraft row rather than silently inferred.
