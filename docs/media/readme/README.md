# README Screenshot Set (1280×720, JPEG)

Thirteen unedited in-game frames (ten from `scenes/Main.tscn` and three from
`scenes/Launcher.tscn`) plus a 192×192 JPEG variant of the application icon for
the top-level [`README.md`](../../../README.md). All frames are stored as JPEG
because some external sites only accept JPEG images. Flight frames were captured
at 1280×720 (`--no-fullscreen`, `--no-hud`, AMD Radeon RX 9060 XT RADV,
`europe-1944` theatre with installed regional structures, waterways,
forests/swamps, and WGS84 `--globe` Europe & North Africa bundles); weather-map
frames were captured at 1600×900 in `Launcher.tscn` and downscaled to 1280×720
JPEG quality 88 for crisp labels, isobars, fronts, and wind barbs.

The set spans **eight flyable WW2 aircraft** across RAF, USAAF and Luftwaffe
roles (`p51d-25`, `b17g`, `spitfire-mk9`, `bf109-g6`, `he111-h16`, `bf110-g4`,
`me262-a1a`, `p47d-25` — refreshed with the rebuilt photoreal bubble-top model),
daylight and night hero 3D cockpits, 1944 flare-lit night airfield operations,
wartime blackout towns, volumetric European forests and waterways, round-Earth
`--globe` flight over both the Alps and North Africa, and forecast-grade Spec
0058 continental synoptic weather maps (`Radar / Rain`, `Wind`, and `Clouds`).

## Index and honest notes

| # | File | Source / Aircraft | Delay | Size | What the frame shows |
| --- | --- | --- | ---: | ---: | --- |
| — | [`iron-skies-icon.jpg`](iron-skies-icon.jpg) | `iron-skies-256.png` | — | 17 KB | 192×192 JPEG variant (white background, displayed at 96×96) of the machined-brass Iron Skies application icon so `README.md` uses JPEG images exclusively. |
| 1 | [`01-hero-p51d-normandy.jpg`](01-hero-p51d-normandy.jpg) | `p51d-25` | 6 s | 159 KB | Bare-metal P-51D-25 Mustang (`PE-H`) over the Normandy coast at late afternoon (`--sun-elevation 15`): 4K PBR finish, sky-coupled Fresnel bubble canopy with seated pilot, motion-blur propeller disc, red-roofed coastal town, English Channel and cumulus clouds. |
| 2 | [`02-b17g-paris-landmarks.jpg`](02-b17g-paris-landmarks.jpg) | `b17g` | 8 s | 295 KB | B-17G Flying Fortress (`231909 OR`) over Paris at ~540 m MSL: authored Tour Eiffel unobstructed left of the port wingtip, golden dome of Les Invalides in mid-ground, the Seine with bridges, and era-filtered Haussmann blocks to the horizon. Ground under the Champ-de-Mars uses 120 m regional imagery. |
| 3 | [`03-spitfire-rhine-forest.jpg`](03-spitfire-rhine-forest.jpg) | `spitfire-mk9` | 8 s | 206 KB | Spitfire LF Mk IX (`JE-J`) low over the Siebengebirge and Rhine (~410 m MSL): volumetric 3D beech/oak/conifer forest slopes on the left, red-roofed riverside villages in the foreground/distance, and the bank-bounded Fresnel-reflective Rhine curving north-west. |
| 4 | [`04-bf109-alps-globe.jpg`](04-bf109-alps-globe.jpg) | `bf109-g6` | 10 s | 161 KB | Messerschmitt Bf 109 G-6 (`Yellow 7`) at 5,200 m MSL in `--globe` mode over the Italian/Swiss Alps: verdant Alpine valleys with riverside settlements below, snow-capped Bernina/Engadin ridges with procedural rock detail, and curved Earth aerial perspective. |
| 5 | [`05-north-africa-giza-globe.jpg`](05-north-africa-giza-globe.jpg) | `he111-h16` | 10 s | 132 KB | Heinkel He 111 H-16 (`A1+AF`) in `--globe` mode (`--weather desert-clear`, `--sun-elevation 13.5`) passing the Giza Plateau: authored Great Pyramid, Khafre, Menkaure, Queen pyramids and Sphinx on the left, with Cairo structures and the Nile valley stretching across the background. A modern straight road edge crosses the bottom-right desert floor. |
| 6 | [`06-cockpit-day-spitfire.jpg`](06-cockpit-day-spitfire.jpg) | `spitfire-mk9` | 8 s | 166 KB | Spitfire LF Mk IX hero 3D cockpit in sunlit flight at 3,800 m MSL over the Alps (`--no-cockpit-life`): 2K instrument dial atlas with live needles, collimated Mk II\* reflector sight, Perspex reflections, RAF Interior Grey-Green framing and wing-mounted Hispano cannons. |
| 7 | [`07-cockpit-night-bf110.jpg`](07-cockpit-night-bf110.jpg) | `bf110-g4` | 6 s | 104 KB | Messerschmitt Bf 110 G-4 hero 3D night-fighter cockpit at night (`--sun-elevation -10`, `--no-cockpit-life`) over Caen: Luftwaffe UV *Schwarzlicht* flood lighting, self-illuminated pale-green *Leuchtfarbe* twin-engine dials, dimmed Revi 16 B gunsight, starry sky, and 1944 blackout-curtain Caen outside the starboard panes without unshaded town glare. |
| 8 | [`08-night-airfield-flares.jpg`](08-night-airfield-flares.jpg) | `spitfire-mk9` | 4 s | 101 KB | Spitfire LF Mk IX on the 1944 Normandy ALG at dusk/night (`--sun-elevation -2.5`): warm-white gear-down landing light beam illuminating the PSP steel matting, glowing port red / starboard green nav lights, moonlit Perspex canopy, gooseneck paraffin runway flares, green approach threshold bar, blue dispersal marker, warm Watch Office windows, ruby roof beacon and illuminated windsock. |
| 9 | [`09-night-blackout-me262.jpg`](09-night-blackout-me262.jpg) | `me262-a1a` | 6 s | 168 KB | Messerschmitt Me 262 A-1a (`White 3`) night patrol (`--sun-elevation -3.8`) over Caen: port red and tail white navigation lights, moonlit fuselage/canopy, and era-filtered 1944 Caen buildings showing sparse warm tungsten-amber blackout-curtain window slits and shaded moonlit rooftops. |
| 10 | [`10-formation-weather-p47d.jpg`](10-formation-weather-p47d.jpg) | `p47d-25` | 2 s | 119 KB | Rebuilt photoreal Republic P-47D-25 Thunderbolt (`42-26641`, `A8-K`, June 1944 D-Day invasion stripes) sunlit starboard front 3/4 view over the Normandy coast in `clear-summer` weather: bubble canopy with seated pilot, exposed R-2800 radial engine inside the horse-collar cowling, 4-blade yellow-tipped motion-blur prop disc, bocage/villages, English Channel and 3D volumetric cumulus clouds with ground shadows (`--wingmen 2` are spawned out of frame). |
| 11 | [`11-weather-map-cyclone-radar.jpg`](11-weather-map-cyclone-radar.jpg) | `Launcher.tscn` | — | 151 KB | Spec 0058 forecast-grade continental weather map (`01-atlantic-bomb-cyclone`, `Radar / Rain` layer, `weather_month=1`): Natural Earth 110 m coastlines, 973/974 hPa Lows, 1035/1034 hPa Highs, 4 hPa MSLP isobars, WMO cold/warm/occluded fronts, rain/storm/snow radar bands and Normandy Carpiquet telemetry readout. |
| 12 | [`12-weather-map-cyclone-wind.jpg`](12-weather-map-cyclone-wind.jpg) | `Launcher.tscn` | — | 153 KB | Same January Atlantic Bomb Cyclone on the `Wind` layer: curved RK2 wind streamlines, WMO wind barbs, 5–50+ kt isotachs, counter-clockwise cyclonic inflow and clockwise anticyclonic outflow. |
| 13 | [`13-weather-map-overlord-clouds.jpg`](13-weather-map-overlord-clouds.jpg) | `Launcher.tscn` | — | 145 KB | Spec 0058 continental weather map (`06-normandy-overlord-front`, `Clouds` layer, `weather_month=6`): Meteosat/MODIS-style spiraling comma-cloud shield, frontal bands, dry slot and 979 hPa Channel depression readout. |

## Regeneration commands

Run from the repository root. Remove any stray `game/assets/terrain/rock/rock`
symlink before running Godot, wrap each GPU capture with
`flock --no-fork /tmp/iron-skies-gpu.lock`, and use an isolated
`XDG_DATA_HOME` so user settings remain untouched.

```bash
export XDG_DATA_HOME=/tmp/readme-refresh-xdg
RAW=/tmp/readme-refresh-raw
mkdir -p "$XDG_DATA_HOME" "$RAW"

capture_auto() {
  local out="$1"; shift
  rm -f game/assets/terrain/rock/rock
  flock --no-fork -w 300 /tmp/iron-skies-gpu.lock timeout 120s \
    godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
      --air-start --autopilot --no-hud "$@" --screenshot "$RAW/$out.png"
  magick "$RAW/$out.png" -quality 88 "docs/media/readme/$out.jpg"
}

# 1. Hero: P-51D-25 Mustang over Normandy coast (delay 6 s)
capture_auto 01-hero-p51d-normandy \
  --theatre europe-1944 --aircraft p51d-25 --weather calm \
  --bandits 0 --wingmen 0 \
  --spawn-east 1400 --spawn-north 10400 --altitude 260 --heading 285 \
  --sun-elevation 15 --camera chase --chase-yaw -134 --chase-pitch 12 --chase-distance 9.2 \
  --screenshot-delay 6

# 2. Cities & landmarks: B-17G Flying Fortress over Paris (delay 8 s)
capture_auto 02-b17g-paris-landmarks \
  --theatre europe-1944 --aircraft b17g --weather calm \
  --bandits 0 --wingmen 0 \
  --spawn-east 195180 --spawn-north -30820 --altitude 540 --heading 72 \
  --sun-elevation 24 --camera chase --chase-yaw -34 --chase-pitch 15 --chase-distance 27 \
  --screenshot-delay 8

# 3. Rivers & volumetric forests: Spitfire LF Mk IX over Rhine & Siebengebirge (delay 8 s)
capture_auto 03-spitfire-rhine-forest \
  --theatre europe-1944 --aircraft spitfire-mk9 --weather calm \
  --bandits 0 --wingmen 0 \
  --spawn-east 527700 --spawn-north 209350 --altitude 410 --heading 152 \
  --sun-elevation 22 --camera chase --chase-yaw 18 --chase-pitch 16 --chase-distance 12.0 \
  --screenshot-delay 8

# 4. Round-Earth globe & Alps: Bf 109 G-6 at 5,200 m (delay 10 s)
capture_auto 04-bf109-alps-globe \
  --theatre europe-1944 --globe --aircraft bf109-g6 --weather calm \
  --bandits 0 --wingmen 0 \
  --spawn-lat 46.02 --spawn-lon 9.48 --altitude 5200 --heading 22 \
  --sun-elevation 22 --camera chase --chase-yaw -26 --chase-pitch 11 --chase-distance 10.5 \
  --screenshot-delay 10

# 5. North Africa (--globe): He 111 H-16 over Giza Pyramids & Nile valley (delay 10 s)
capture_auto 05-north-africa-giza-globe \
  --theatre europe-1944 --globe --aircraft he111-h16 --weather desert-clear \
  --bandits 0 --wingmen 0 \
  --spawn-lat 29.954 --spawn-lon 31.116 --altitude 410 --heading 42 \
  --sun-elevation 13.5 --camera chase --chase-yaw -22 --chase-pitch 13 --chase-distance 17.0 \
  --screenshot-delay 10

# 6. Hero 3D cockpit (day): Spitfire LF Mk IX over the Alps (delay 8 s)
capture_auto 06-cockpit-day-spitfire \
  --theatre europe-1944 --aircraft spitfire-mk9 --weather calm \
  --bandits 0 --wingmen 0 \
  --spawn-east 785000 --spawn-north -214000 --altitude 3800 --heading 60 \
  --sun-elevation 24 --camera cockpit --look-yaw 0.04 --look-pitch -0.08 --cockpit-fov 68 \
  --no-cockpit-life --screenshot-delay 8

# 7. Hero 3D cockpit (night): Bf 110 G-4 UV Schwarzlicht over blackout Caen (delay 6 s)
capture_auto 07-cockpit-night-bf110 \
  --theatre europe-1944 --aircraft bf110-g4 --weather calm \
  --bandits 0 --wingmen 0 \
  --spawn-east -300 --spawn-north -4800 --altitude 480 --heading 12 \
  --sun-elevation -10 --camera cockpit --look-yaw 0.0 --look-pitch -0.10 --cockpit-fov 72 \
  --no-cockpit-life --screenshot-delay 6

# 8. 1944 Night airfield ops: Spitfire LF Mk IX on flare-lit Normandy ALG (delay 4 s, ground start)
rm -f game/assets/terrain/rock/rock
flock --no-fork -w 300 /tmp/iron-skies-gpu.lock timeout 120s \
  godot --path game --resolution 1280x720 scenes/Main.tscn -- --no-fullscreen \
    --theatre europe-1944 --aircraft spitfire-mk9 --weather calm \
    --bandits 0 --wingmen 0 --no-hud --sun-elevation -2.5 \
    --camera chase --chase-yaw -150 --chase-pitch 12 --chase-distance 11.5 \
    --screenshot "$RAW/08-night-airfield-flares.png" --screenshot-delay 4
magick "$RAW/08-night-airfield-flares.png" -quality 88 docs/media/readme/08-night-airfield-flares.jpg

# 9. 1944 Night blackout patrol: Me 262 A-1a over Caen (delay 6 s)
capture_auto 09-night-blackout-me262 \
  --theatre europe-1944 --aircraft me262-a1a --weather calm \
  --bandits 0 --wingmen 0 \
  --spawn-east -320 --spawn-north -4850 --altitude 380 --heading 15 \
  --sun-elevation -3.8 --camera chase --chase-yaw -26 --chase-pitch 8 --chase-distance 11.0 \
  --screenshot-delay 6

# Icon JPEG variant (192x192 displayed at 96x96)
magick game/assets/ui/icon/iron-skies-256.png \
  -background white -alpha remove -alpha off -resize 192x192 -quality 92 \
  docs/media/readme/iron-skies-icon.jpg

# 10. Rebuilt photoreal P-47D-25 coastal patrol & volumetric clouds over Normandy (delay 2 s)
capture_auto 10-formation-weather-p47d \
  --theatre europe-1944 --aircraft p47d-25 --weather clear-summer \
  --bandits 0 --wingmen 2 \
  --spawn-east -2000 --spawn-north 9200 --altitude 950 --heading 95 \
  --sun-elevation 22 --camera chase --chase-yaw 132 --chase-pitch 8 --chase-distance 11.2 \
  --screenshot-delay 2

# 11-13. Forecast-grade continental weather maps (Spec 0058, 1600x900 resized to 1280x720)
for spec in \
  "11-weather-map-cyclone-radar:1:01-atlantic-bomb-cyclone:radar" \
  "12-weather-map-cyclone-wind:1:01-atlantic-bomb-cyclone:wind" \
  "13-weather-map-overlord-clouds:6:06-normandy-overlord-front:clouds"; do
  IFS=: read -r out month preset layer <<< "$spec"
  xdg="$XDG_DATA_HOME-w$month"
  mkdir -p "$xdg/godot/app_userdata/Iron Skies"
  printf '[game]\ntheatre="europe-1944"\nweather_month=%s\n' "$month" \
    > "$xdg/godot/app_userdata/Iron Skies/settings.cfg"
  flock --no-fork -w 300 /tmp/iron-skies-gpu.lock timeout 60s \
    env XDG_DATA_HOME="$xdg" godot --path game --resolution 1600x900 scenes/Launcher.tscn -- \
      --no-fullscreen --open-singleplayer --weather "$preset" --weather-layer "$layer" \
      --launcher-shot "$RAW/$out.png"
  magick "$RAW/$out.png" -resize 1280x720 -quality 88 "docs/media/readme/$out.jpg"
done
```

## Licensing

These screenshots show protected Iron Skies assets (flyable WW2 aircraft
exteriors/cockpits, 1944 airfield props and authored landmarks) alongside
scenery derived from © OpenStreetMap contributors (ODbL 1.0) and Copernicus DEM
/ Sentinel-2 imagery. Under [`LICENSE-ASSETS.md`](../../../LICENSE-ASSETS.md) §3
([ADR-0015](../../adr/0015-open-code-protected-assets.md)), the images may be
shared unmodified for news, reviews and community posts with credit to
"Iron Skies".
