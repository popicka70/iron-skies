# P-38J-25 Lightning cockpit review

The fit follows the [AN 01-75FF-1 cockpit diagrams](../../../specs/0016-photoreal-cockpits.md#p-38j-25--2026-12-05). The ground and airborne views use the reimported Godot asset and locked pilot eye. Air starts use autopilot; the banked view uses a replay seeded with a 25° roll. The exterior views use the unchanged Gallery asset.

| View | What it shows |
| --- | --- |
| [Ground](ground.jpg) | The N-3B is centred over the runway. The yellow takeoff hint is not the generic 2D instrument overlay. |
| [Straight](straight.jpg) | The curved screen bow and twin tachometers frame a wings-level coast view; the lower gauges are below the forward framing. |
| [Banked](banked.jpg) | The attitude display rolls with the horizon; the reflector stays on the pilot's centreline. |
| [Sun ahead](sun-ahead.jpg) | Low sun makes the board dark and puts a bright reflection on the coaming without hiding the reticle. |
| [Sun behind](sun-behind.jpg) | The black instrument finish, steel bezels and light pointers are easier to read in front lighting. |
| [Close panel](panel.jpg) | Both engine stacks and the lower flight instruments are visible without moving the pilot eye. |
| [Controls](controls.jpg) | A steeper pilot-eye view shows the yoke's grips, crossbar and central boss; the lower arc is foreshortened. |
| [Port](port.jpg) | Paired power levers with red mixture knobs and blue propeller knobs, with the left nacelle beyond the sill. |
| [Starboard](starboard.jpg) | The starboard well and breaker hardware, below the right engine instruments. |
| [Exterior front quarter](exterior-front.jpg), [side](exterior-side.jpg) | Rounded outer screen, raised hood and aft taper of the existing central nacelle. The more faceted historical screen is not an exterior change in this work. |

**Materials.** `CockpitUSInteriorGreen` (liner, bulkheads and panel backing), `CockpitUSInteriorGreenFrame` (canopy frames), `CockpitCrackle` (black instrument face), `CockpitBakelite` (wheel and fittings), `CockpitSteel` (hardware), `CockpitFasteners` (screw heads), `CockpitRed` (mixture and lamp), `CockpitBlue` (propeller grips), `CockpitGreenLamp` (gear lamps), `CockpitLeather` (pads), `CockpitWebbing` (harness), `CockpitRubber` (seals, coaming lip and grip insert), `CockpitNeedle` (pointers), `CockpitGlass` (glazing placeholder), and `CockpitDialAtlas` (original gauges and legends). Godot supplies the passive canopy and gauge glass, reflector, moving horizon and gear lamp finishes.

**Geometry.** Zero authored-part defects; eye clearance **106.46 mm** and panel face angle **13.23°**. Rays from the fixed eye reach the centres of all 17 main-panel dials; the separate trim readouts are partly obscured by sidewall fittings. The 52,255-triangle, 3,781,164-byte player GLB omits `_PART_ID`; the gate-only copy has the same position/index SHA-256 `1fa27018d74fe9ebf43bd5112d7616a12e6b6ae0f826ecea35b89e3cc029401b`. The renderer smoke passed.

**Frame time.** Uncapped, matched 1152×648 Normandy autopilot starts: **1.04 ms fallback → 1.08 ms hero (+3.85%)** median. Use the [same A/B procedure](../mosquito-fb6/README.md#reproduce-the-frame-time-check) with `aircraft=p38j`.
