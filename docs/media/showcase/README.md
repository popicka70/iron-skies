# Spitfire LF Mk IX — In-Game Showcase Set (1280×720)

Seven unedited in-game frames captured directly from `scenes/Main.tscn` at
1280×720 (`--no-hud`, `--no-fullscreen`, AMD Radeon RX 9060 XT RADV,
`normandy-1944` theatre) for the upcoming README refresh. Every frame is
reproducible with the exact command line below (wrap with
`flock /tmp/iron-skies-gpu.lock` and an isolated `XDG_DATA_HOME` when running
alongside other GPU tasks).

| # | Frame | Description |
| --- | --- | --- |
| 1 | [`01-normandy-coast-low-pass.jpg`](01-normandy-coast-low-pass.jpg) | Low pass (110 m) along the Normandy coast, coastal village, beach, and English Channel |
| 2 | [`02-golden-hour-banking-climb.jpg`](02-golden-hour-banking-climb.jpg) | Banking turn at golden hour (`--sun-elevation 7.5`) with warm twilight/golden-hour sky, golden wing glint, and faint blue-violet Merlin 66 exhaust flames |
| 3 | [`03-formation-pair.jpg`](03-formation-pair.jpg) | Two Spitfire LF Mk IX fighters (`--wingmen 1`) patrolling east along the sunlit Normandy coast |
| 4 | [`04-airfield-ground.jpg`](04-airfield-ground.jpg) | Three-point ground stance on the 1944 Normandy ALG (Sommerfeld/PSP steel matting, blended shoulders, real-time & tyre contact shadows, clean `--no-hud`, seated pilot, motion-blur prop) |
| 5 | [`05-cockpit-dawn.jpg`](05-cockpit-dawn.jpg) | Hero Spitfire LF Mk IX cockpit at dawn (`--sun-elevation 4.5`) overlooking the warm backlit dawn clouds and Normandy bay: AP 1565J arched blind-flying sub-panel, slim dark walnut phenolic Bakelite engine-gauge bezels, stepped painted-metal armoured windscreen and canopy hoop flanges, Mk II* reflector sight with collimated tungsten-amber reticle, and warm-tinted Perspex reflections |
| 5b | [`05b-cockpit-noon.jpg`](05b-cockpit-noon.jpg) | Hero Spitfire LF Mk IX cockpit at midday (`--sun-elevation 42`) in matched framing showing calibrated RAF Interior Grey-Green (BS381C No. 283) painted-metal frames and darker inner flanges, C-channel sliding hood rails, streamlined rear-view mirror, Mk II* sight drums & coiled lead, and full AP 1565J panel detail |
| 6 | [`06-three-quarter-closeup.jpg`](06-three-quarter-closeup.jpg) | Tight 8 m in-game three-quarter close-up showing the seated 1944 RAF pilot, weathered MK392 JE-J paint & rivets, canopy reflections, and Rotol prop blur |
| 7a | [`07-cockpit-live-1.jpg`](07-cockpit-live-1.jpg) | Living Spitfire cockpit in level patrol: live 15 Hz aft-facing rear-view mirror clearly showing the trailing Spitfire LF Mk IX wingman (`--wingmen 1 --wingmen-trail`) alongside our vertical tail fin, horizontal tailplanes, coastline, and six o'clock sky; red `UP` undercarriage window illuminated (`DOWN` dark) and pneumatic flap finger lever UP |
| 7b | [`07-cockpit-live-2.jpg`](07-cockpit-live-2.jpg) | Living Spitfire cockpit in a right banking turn: control column pitched aft about its floor pivot, spade grip rolled right about the column-top roll hinge, parallel-link rudder pedals deflected (right forward / left aft), throttle & propeller levers forward, elevator trim wheel & panel pointer deflected `NOSE UP`, starboard chassis selector in forward `UP` gate |
| 7c | [`07-cockpit-live-3.jpg`](07-cockpit-live-3.jpg) | Living Spitfire cockpit reversing into a left banking turn: spade grip rolled sharply left about the column-top hinge, rudder pedals reversed (left forward / right aft), throttle lever pulled aft, elevator trim pointer deflected `NOSE DOWN`, artificial horizon banked left |
| 7d | [`07-cockpit-live-4.jpg`](07-cockpit-live-4.jpg) | Living Spitfire cockpit in a banked landing-approach turn: live rear-view mirror showing the banking Spitfire wingman, tail fin, and coastline; green `DOWN` undercarriage window illuminated (`UP` dark) and panel flap finger lever flipped DOWN |

## Regeneration commands

Run from the repository root (outputs are written as PNG by `--screenshot` and
converted to 1280×720 JPEG quality 90):

```bash
export XDG_DATA_HOME=~/.cache/iron-skies/showcase/xdg
OUT=~/.cache/iron-skies/showcase/raw
mkdir -p "$XDG_DATA_HOME" "$OUT"

# 1. Low pass over Normandy coast
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --aircraft spitfire-mk9 --air-start --spawn-east 1200 --spawn-north 10400 --altitude 110 --heading 285 \
  --sun-elevation 26 --camera chase --chase-yaw -142 --chase-pitch 10 --chase-distance 11 \
  --autopilot --no-hud --screenshot "$OUT/01-normandy-coast-low-pass.png" --screenshot-delay 2

# 2. Banking climb at golden hour
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --aircraft spitfire-mk9 --air-start --spawn-east 600 --spawn-north 8200 --altitude 550 --heading 235 \
  --sun-elevation 7.5 --camera chase --chase-yaw -136 --chase-pitch 15 --chase-distance 10.5 \
  --no-hud --screenshot "$OUT/02-golden-hour-banking-climb.png" --screenshot-delay 4

# 3. Formation pair (two Spitfires)
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --aircraft spitfire-mk9 --air-start --spawn-east -2000 --spawn-north 9200 --altitude 900 --heading 95 \
  --wingmen 1 --bandits 1 --sun-elevation 26 \
  --camera chase --chase-yaw 62 --chase-pitch -4 --chase-distance 11 \
  --autopilot --no-hud --screenshot "$OUT/03-formation-pair.png" --screenshot-delay 1

# 4. On the ground at an airfield
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --aircraft spitfire-mk9 --sun-elevation 18 \
  --camera chase --chase-yaw -138 --chase-pitch 12 --chase-distance 9.2 \
  --no-hud --screenshot "$OUT/04-airfield-ground.png" --screenshot-delay 4

# 5. Cockpit at dawn (fixed camera: --no-cockpit-life)
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --theatre normandy-1944 --aircraft spitfire-mk9 --air-start --spawn-east 1000 --spawn-north 10400 --altitude 480 --heading 135 \
  --sun-elevation 4.5 --camera cockpit --look-yaw 0.08 --look-pitch -0.02 --no-cockpit-life \
  --autopilot --no-hud --screenshot "$OUT/05-cockpit-dawn.png" --screenshot-delay 2

# 5b. Cockpit at noon (fixed camera: --no-cockpit-life)
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --theatre normandy-1944 --aircraft spitfire-mk9 --air-start --spawn-east 1000 --spawn-north 10400 --altitude 480 --heading 135 \
  --sun-elevation 42 --camera cockpit --look-yaw 0.08 --look-pitch -0.02 --no-cockpit-life \
  --autopilot --no-hud --screenshot "$OUT/05b-cockpit-noon.png" --screenshot-delay 2

# 6. Three-quarter close-up
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --aircraft spitfire-mk9 --air-start --spawn-east 800 --spawn-north 9200 --altitude 450 --heading 295 \
  --sun-elevation 18 --camera chase --chase-yaw -132 --chase-pitch 14 --chase-distance 8 \
  --autopilot --no-hud --screenshot "$OUT/06-three-quarter-closeup.png" --screenshot-delay 2

# 7a. Living cockpit: level patrol with trailing wingman in live rear-view mirror
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --theatre normandy-1944 --aircraft spitfire-mk9 --air-start --spawn-east 1000 --spawn-north 10400 --altitude 520 --heading 135 \
  --sun-elevation 34 --camera cockpit --look-yaw 0.04 --look-pitch 0.02 --cockpit-fov 72 \
  --wingmen 1 --wingmen-trail --autopilot --no-hud \
  --screenshot "$OUT/07-cockpit-live-1.png" --screenshot-delay 1

# 7b. Living cockpit: right banking turn (column pitch, spade grip roll right, pedals, levers, trim)
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --theatre normandy-1944 --aircraft spitfire-mk9 --air-start --spawn-east 1000 --spawn-north 10400 --altitude 620 --heading 135 \
  --sun-elevation 34 --camera cockpit --look-yaw 0.0 --look-pitch -0.52 --cockpit-fov 80 \
  --wingmen 1 --wingmen-trail --demo-controls 0.42,0.68,0.65,0.95,0.0,0.0,0.55,0.40 --no-hud \
  --screenshot "$OUT/07-cockpit-live-2.png" --screenshot-delay 1

# 7c. Living cockpit: left banking turn (spade grip roll left, reversed pedals, throttle back, nose-down trim)
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --theatre normandy-1944 --aircraft spitfire-mk9 --air-start --spawn-east 1000 --spawn-north 10400 --altitude 620 --heading 135 \
  --sun-elevation 34 --camera cockpit --look-yaw 0.0 --look-pitch -0.52 --cockpit-fov 80 \
  --wingmen 1 --wingmen-trail --demo-controls 0.35,-0.68,-0.65,0.25,0.0,0.0,-0.60,-0.50 --no-hud \
  --screenshot "$OUT/07-cockpit-live-3.png" --screenshot-delay 1

# 7d. Living cockpit: banked approach turn (gear DOWN green lamp, flap lever DOWN, wingman in mirror)
godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
  --theatre normandy-1944 --aircraft spitfire-mk9 --air-start --spawn-east 1000 --spawn-north 10400 --altitude 520 --heading 135 \
  --sun-elevation 34 --camera cockpit --look-yaw 0.04 --look-pitch 0.02 --cockpit-fov 76 \
  --wingmen 1 --wingmen-trail --demo-controls 0.15,0.32,0.20,0.55,1.0,1.0,0.45,0.20 --seed-gear-flaps --no-hud \
  --screenshot "$OUT/07-cockpit-live-4.png" --screenshot-delay 1
```
