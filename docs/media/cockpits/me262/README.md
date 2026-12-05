# Me 262 A-1a pilot-eye review

The W.Nr. 500071 / R7 fit follows the source notes in [spec 0016](../../../specs/0016-photoreal-cockpits.md#me-262-a-1a--2026-12-05). These are Godot captures after reimport; the exterior views use the Aircraft Gallery. The cockpit views use a locked pilot eye, and the airborne sorties use an autopilot air start. The banked view uses a replay seeded at a bank rather than tilting the image. All captures use the isolated Me 262 profile.

| View | What it shows |
|---|---|
| [Ground](ground.jpg) | The centered Revi reticle over the runway, with both throttles visible. The yellow takeoff hint is not part of the panel and still appears with the generic instrument overlay hidden. |
| [Straight](straight.jpg) | The swept front bow, the blind-flight group and the paired engine stack. The sides of the dash partly cover some of the outer instruments from the normal eye. |
| [Banked](banked.jpg) | The attitude display banks with the coastline while the reticle stays centered in the reflector. |
| [Close panel](panel.jpg) | The recessed instrument faces, charging controls, lower fittings and closed footwell. Some of the outer dials remain occluded even at this angle. |
| [Port wall](port.jpg) | The paired throttle gates and starter grips, sill latch, trim switch and adjacent console fittings. |
| [Starboard wall](starboard.jpg) | The right-hand hood hinge fittings above the electrical console and its red control. |
| [Sun ahead](sun-ahead.jpg) | The low sun silhouettes the bow and dash, with a bright reflection below the still-visible Revi reticle. |
| [Sun behind](sun-behind.jpg) | The lit instrument board and sill hardware are easier to read without direct sun in the glass. |
| [Exterior front](exterior-front.jpg) | The flat center screen and its raked side quarters in the wider frontal view. |
| [Exterior side](exterior-side.jpg) | The sloped fixed windscreen, crowned opening section, fixed aft glazing and the starboard seam. |
| [Exterior three-quarter](exterior-three-quarter.jpg) | The three glazing sections and their continuous bows are easiest to distinguish from above. The existing distant impostor was not rebuilt. |

## Materials

The player GLB contains `CockpitCrackle` (textured RLM 66 dashboard), `CockpitBlind` (raised blind-flight board), `CockpitRlm66` (painted structure), `CockpitRlm66Frame` (painted frames), `CockpitBakelite` (black grips, knobs and fittings), `CockpitSteel` (bare hardware), `CockpitFasteners` (dark hardware), `CockpitRed` and `CockpitBlue` (control accents), `CockpitLeather` (seat), `CockpitWebbing` (harness), `CockpitRubber` (seals and conduit), `CockpitNeedle` (pale pointers), `CockpitGlass` (glazing placeholder) and `CockpitDialAtlas` (instrument and placard artwork). Godot overrides the glazing with passive glass for the hood, armour faces and edge, and instruments, plus separate Revi glass. The attitude display and red/green gear lamps also use runtime material overrides. The exterior refit reuses its existing `frame` and `perspex` materials.

## Measured fit

The geometry gate found **0 defects** across glazing, frame alignment, mounting, skin penetration, pilot clearance and symmetry. The diagnostic pilot/aft views show the sight assembly and rear deck; the top and side views show the closed tub and canopy profile. The 62,362-triangle gate and player exports have matching position/index SHA-256 `3104804ee259d8ae4f5435024329146e5b1ae5c765b2f9c00a4094a382e0d6e5`. The gate export identifies 766 part names with none unknown; the 4,520,948-byte player export omits `_PART_ID`.

The renderer smoke capture shows the hero active with the regular diagnostics HUD still enabled. `tools/cockpit_smoke_test.sh me262-a1a` passed without frustum errors.

## Frame time and takeoff

The uncapped Normandy A/B used 1280×720, heading 35°, a locked 72° cockpit view and an autopilot air start. Both runs measured **1.04 ms** median (**0.00%** change, budget +20%). The fallback capture shows its plain panel and closed legacy footwell; the hero replaces it with the recessed instrument board and centered sight. All ten `tools/run_gates.sh` checks passed, including the takeoff goldens. The Me 262 remains at **983 m**, tick **9208**, hash `0C67CA521E2FE7AB`.

To reproduce the A/B, use the same isolated profile for each window and
run them one at a time:

```bash
scratch="$HOME/.cache/iron-skies/cockpit-me262"
mkdir -p "$scratch/before" "$scratch/after"
for fit in before after; do
  extra=()
  if [ "$fit" = before ]; then extra=(--legacy-cockpit); fi
  pgrep -fa 'godot.*europe-1944' || true
  XDG_DATA_HOME="$scratch/xdg" flock /tmp/iron-skies-gpu.lock \
    godot --path game --resolution 1280x720 --disable-vsync --max-fps 0 \
    scenes/Main.tscn -- --theatre normandy-1944 --aircraft me262-a1a \
    --camera cockpit --air-start --autopilot --heading 35 \
    --lock-cockpit-look --look-pitch -0.13 --cockpit-fov 72 --no-hud \
    --bandits 0 --wingmen 0 --telemetry --screenshot-delay 20 \
    --screenshot "$scratch/$fit/straight.png" "${extra[@]}" \
    > "$scratch/$fit/straight.log" 2>&1
done
python3 tools/check_render_perf.py --max-regression-pct 20 \
  --baseline-dir "$scratch/before" "$scratch/after/straight.log"
```
