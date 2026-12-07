# README Screenshot Set (1280×720)

Nine unedited in-game frames captured directly from `scenes/Main.tscn` at
1280×720 (`--no-fullscreen`, `--no-hud`, `--autopilot`, `--weather calm`,
AMD Radeon RX 9060 XT RADV, `europe-1944` theatre with installed regional
structures, waterways, forests/swamps, and geodetic globe bundles) for the
top-level [`README.md`](../../../README.md). The README hero image uses the
Spitfire LF Mk IX close-up from [`../showcase/06-three-quarter-closeup.jpg`](../showcase/06-three-quarter-closeup.jpg).

All exterior shots show only the **Spitfire LF Mk IX** showcase model
(`MK392 JE-J`); no other aircraft exterior appears in this set. Every frame is
compressed from the raw `--screenshot` PNG to 1280×720 JPEG quality 88
(108–253 KB) and can be regenerated with the commands below.

## Index and honest notes

| # | File | Delay | Size | What the frame shows |
| --- | --- | ---: | ---: | --- |
| 1 | [`01-paris-landmarks.jpg`](01-paris-landmarks.jpg) | 8 s | 253 KB | Paris from ~490 m MSL: authored Tour Eiffel unobstructed left of the Spitfire, golden dome of Les Invalides in mid-ground, the Seine with bridges and barges, and era-filtered Haussmann blocks to the horizon. Ground under the Champ-de-Mars is soft 120 m imagery. |
| 2 | [`02-rhine-valley.jpg`](02-rhine-valley.jpg) | 8 s | 179 KB | Rhine valley near the Siebengebirge (~480 m MSL): bank-bounded flowing river with sky Fresnel reflection curving between red-roofed riverside towns and densely wooded hills; settled near/mid trees and structures. |
| 3 | [`03-forest-low-pass.jpg`](03-forest-low-pass.jpg) | 8 s | 185 KB | Low pass (~230 m AGL) over the wooded Siebengebirge slopes: volumetric 3D beech, oak and conifer crowns right beneath the wings, dirt forest tracks, smooth handover into mid-distance wooded ridges, and the Rhine valley in the background. |
| 4 | [`04-pripyat-swamp.jpg`](04-pripyat-swamp.jpg) | 12 s | 108 KB | Low pass (~146 m AGL) in `--globe` mode over the Pripyat marshes near Pinsk: stunted, lower-density wooded swamp (`wetland=swamp`, birch/alder/oak mix), braided river meanders on the right, and a distant village on the left horizon. |
| 5 | [`05-globe-high-altitude.jpg`](05-globe-high-altitude.jpg) | 10 s | 113 KB | High-altitude `--globe` view (8,500 m MSL) over northern Italy looking northwest across Lake Como and the curved Alpine chain on the WGS84 ellipsoid, with aerial perspective and valley settlements visible below. |
| 6 | [`06-alps-peaks.jpg`](06-alps-peaks.jpg) | 8 s | 126 KB | Bernina/Engadin Alps at 4,200 m MSL: Copernicus GLO-30 relief with 30 m Sentinel-2 snow and rock ridges, shadowed valleys with small villages, and far terrain blending into atmospheric haze. |
| 7 | [`07-cockpit-alps.jpg`](07-cockpit-alps.jpg) | 8 s | 144 KB | Spitfire LF Mk IX hero 3D cockpit in flight at 3,800 m MSL over the Alps: sunlit 2K instrument dial atlas with live needles, glowing Mk II reflector sight, weathered canopy framing and wing-mounted Hispano cannons. |
| 8 | [`08-formation-sortie.jpg`](08-formation-sortie.jpg) | 2 s | 127 KB | Two Spitfire LF Mk IX fighters (`--wingmen 2`, one wingman banking ahead against the sun and cumulus clouds) patrolling over Normandy fields and villages (`--bandits 1` is spawned 1.5 km north behind the tail and is out of frame; 2 s delay keeps the wingman close). |
| 9 | [`09-coast-golden-hour.jpg`](09-coast-golden-hour.jpg) | 8 s | 153 KB | Normandy coast at golden hour (`--sun-elevation 7.5`) over `europe-1944`: low-sun warm sky coupling, sweeping sunset-lit bay with full continental horizon, coastal town, golden wing leading-edge glint and faint Merlin exhaust glow. |

## Regeneration commands

Run from the repository root. Wrap each windowed Godot call with
`flock /tmp/iron-skies-gpu.lock` when other GPU jobs may be running, and use
an isolated `XDG_DATA_HOME` so user settings are untouched.

```bash
export XDG_DATA_HOME="$HOME/.cache/iron-skies/agy-readme/xdg"
RAW="$HOME/.cache/iron-skies/agy-readme/raw"
mkdir -p "$XDG_DATA_HOME" "$RAW"

capture() {
  local out="$1"; shift
  flock -w 300 /tmp/iron-skies-gpu.lock timeout 120s \
    godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
      --theatre europe-1944 --aircraft spitfire-mk9 --air-start --autopilot \
      --no-hud --weather calm "$@" --screenshot "$RAW/$out.png"
  magick "$RAW/$out.png" -quality 88 "docs/media/readme/$out.jpg"
}

# 1. Paris landmarks (delay 8 s)
capture 01-paris-landmarks --bandits 0 --wingmen 0 \
  --spawn-east 195100 --spawn-north -30550 --altitude 490 --heading 76 \
  --sun-elevation 24 --camera chase --chase-yaw -28 --chase-pitch 16 --chase-distance 15 \
  --screenshot-delay 8

# 2. Rhine valley (delay 8 s)
capture 02-rhine-valley --bandits 0 --wingmen 0 \
  --spawn-east 527400 --spawn-north 209600 --altitude 480 --heading 155 \
  --sun-elevation 18 --camera chase --chase-yaw 20 --chase-pitch 16 --chase-distance 14 \
  --screenshot-delay 8

# 3. Forest low pass (delay 8 s)
capture 03-forest-low-pass --bandits 0 --wingmen 0 \
  --spawn-east 529200 --spawn-north 208800 --altitude 380 --heading 135 \
  --sun-elevation 19 --camera chase --chase-yaw -18 --chase-pitch 18 --chase-distance 12 \
  --screenshot-delay 8

# 4. Pripyat wooded swamp in globe mode (delay 12 s)
capture 04-pripyat-swamp --globe --bandits 0 --wingmen 0 \
  --spawn-lat 52.11 --spawn-lon 26.20 --altitude 280 --heading 68 \
  --sun-elevation 20 --camera chase --chase-yaw 26 --chase-pitch 16 --chase-distance 13 \
  --screenshot-delay 12

# 5. Round-Earth globe view from high altitude (delay 10 s)
capture 05-globe-high-altitude --globe --bandits 0 --wingmen 0 \
  --spawn-lat 45.80 --spawn-lon 9.60 --altitude 8500 --heading 335 \
  --sun-elevation 22 --camera chase --chase-yaw -25 --chase-pitch 8 --chase-distance 13 \
  --screenshot-delay 10

# 6. The Alps (delay 8 s)
capture 06-alps-peaks --bandits 0 --wingmen 0 \
  --spawn-east 785000 --spawn-north -214000 --altitude 4200 --heading 60 \
  --sun-elevation 22 --camera chase --chase-yaw -28 --chase-pitch 10 --chase-distance 14 \
  --screenshot-delay 8

# 7. Hero 3D cockpit in flight over the Alps (delay 8 s)
capture 07-cockpit-alps --bandits 0 --wingmen 0 \
  --spawn-east 785000 --spawn-north -214000 --altitude 3800 --heading 60 \
  --sun-elevation 24 --camera cockpit --look-yaw 0.04 --look-pitch -0.08 --cockpit-fov 68 \
  --screenshot-delay 8

# 8. Spitfire formation sortie (delay 2 s; bandit spawns 1.5 km north, behind the tail)
capture 08-formation-sortie --bandits 1 --wingmen 2 \
  --spawn-east 1800 --spawn-north 10400 --altitude 700 --heading 245 \
  --sun-elevation 24 --camera chase --chase-yaw 26 --chase-pitch -2 --chase-distance 12 \
  --screenshot-delay 2

# 9. Normandy coast at golden hour (delay 8 s)
capture 09-coast-golden-hour --bandits 0 --wingmen 0 \
  --spawn-east 1400 --spawn-north 10400 --altitude 340 --heading 285 \
  --sun-elevation 7.5 --camera chase --chase-yaw -138 --chase-pitch 10 --chase-distance 12 \
  --screenshot-delay 8
```

## Licensing

These screenshots show protected Iron Skies assets (the Spitfire LF Mk IX
exterior/cockpit and authored landmarks) alongside scenery derived from
© OpenStreetMap contributors (ODbL 1.0) and Copernicus DEM / Sentinel-2
imagery. Under [`LICENSE-ASSETS.md`](../../../LICENSE-ASSETS.md) §3
([ADR-0015](../../adr/0015-open-code-protected-assets.md)), the images may be
shared unmodified for news, reviews and community posts with credit to
"Iron Skies".
