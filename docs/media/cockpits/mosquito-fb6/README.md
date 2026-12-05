# Mosquito FB VI cockpit review

The two-seat fit follows [A.P. 2019E-P.N.](../../../specs/0016-photoreal-cockpits.md#mosquito-fb-vi--2026-12-05). The navigator's seat is empty; the harness, chart board, intercom and wireless shelf occupy the right station. The in-flight captures use the locked left pilot eye; autopilot holds the straight views, and the banked view uses a replay seeded with a 25° roll. The external canopy views use the unchanged Gallery model.

| View | What it shows |
| --- | --- |
| [Ground](ground.jpg) | The left-hand reflector and flat screen over the runway; yellow text is the takeoff hint, not the 2D instrument overlay. |
| [Straight](straight.jpg) | Framing of the FB VI hood and the offset pilot's relationship to the two-seat board. |
| [Banked](banked.jpg) | Coastline and horizon tipped behind the upright cockpit frame; the attitude display moves with the bank. |
| [Sun ahead](sun-ahead.jpg) | The sun behind the Mk II reflector makes the black panel hard to read; the reticle remains visible. |
| [Sun behind](sun-behind.jpg) | The front-lit board and greens are more legible; some exterior haze remains at the horizon. |
| [Panel](panel.jpg), [controls](controls.jpg) | Paired RPM, boost, radiator and oil temperatures; the spade grip and its two inert buttons below the board. |
| [Port](port.jpg) | The left throttle box, controls, and side glazing over the port wing. |
| [Starboard](starboard.jpg) | The empty navigator seat and belts, chart board and wireless set; a dark wing-root/sill seam remains visible outside the cabin. |
| [Exterior front quarter](exterior-front.jpg), [side](exterior-side.jpg) | The unchanged flat raked fighter windscreen, roof and faceted bulged side window. |

**Materials.** `CockpitRAFInteriorGreen` (painted plywood, trim mounts and bulkheads), `CockpitRAFInteriorGreenFrame` (frames), `CockpitCrackle` (black panel), `CockpitBakelite` (grip, electrical and radio fittings), `CockpitSteel` (bezels and hardware), `CockpitFasteners` (screws), `CockpitRed` (grip button and gear lamp), `CockpitGreenLamp` (gear lamps), `CockpitLeather` (pilot pad), `CockpitKhakiCanvas` (navigator pad), `CockpitWebbing` (harness), `CockpitChartPaper` (chart), `CockpitRubber` (seals, heel ribs and lip), `CockpitNeedle` (pointers), `CockpitGlass` (glazing placeholder), and `CockpitDialAtlas` (original gauges and legends). Godot supplies passive glazing, reflector, moving horizon and gear lamp finishes.

**Geometry.** Zero authored-part defects; eye clearance **120.56 mm**, panel face angle **18.14°**, reflector vertical offset **2.00 mm**. Rays from the fixed pilot eye reach the centres of all 17 main-panel dials and the three trim readouts. The 55,167-triangle, 3,971,380-byte player GLB omits `_PART_ID`; the gate-only copy has the same position/index SHA-256 `96e8101b031c8df005567d9681d39b6f452b4ff028aa9e83d13eeac8b9d31b40`. The renderer smoke passed.

**Frame time.** Uncapped, matched 1152×648 Normandy autopilot starts: **1.14 ms fallback → 1.12 ms hero (−1.75%)** median.

## Reproduce the frame-time check

Run each mode alone with the same isolated profile, scene and lens, switching only `--legacy-cockpit`, with a separate GPU lock for each run. Use the logged `frameMs` median, not inverse FPS.

```bash
aircraft=mosquito-fb6 # or p38j
scratch="$HOME/.cache/iron-skies/cockpit-twins"
mkdir -p "$scratch/ab/$aircraft/"{baseline,hero}
export XDG_DATA_HOME="$scratch/xdg"
for mode in baseline hero; do
  extra=()
  if [[ "$mode" == baseline ]]; then extra=(--legacy-cockpit); fi
  out="$scratch/ab/$aircraft/$mode"
  pgrep -fa 'godot.*europe-1944' || true
  flock /tmp/iron-skies-gpu.lock godot --path game --resolution 1152x648 \
    --disable-vsync --max-fps 0 scenes/Main.tscn -- \
    --theatre normandy-1944 --aircraft "$aircraft" --camera cockpit --air-start \
    --autopilot --heading 35 --lock-cockpit-look --look-pitch -0.20 --cockpit-fov 72 \
    --no-hud --wingmen 0 --bandits 0 --telemetry --screenshot-delay 20 \
    --screenshot "$out/straight.png" "${extra[@]}" >"$out/straight.log" 2>&1
done
python3 tools/check_render_perf.py --max-regression-pct 20 \
  --baseline-dir "$scratch/ab/$aircraft/baseline" "$scratch/ab/$aircraft/hero/straight.log"
```
