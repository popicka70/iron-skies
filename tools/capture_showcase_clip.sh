#!/usr/bin/env bash
# Record a YouTube-ready 4K/HD showcase MP4 directly from Iron Skies (Godot Movie Maker + ffmpeg).
#
# Uses isolated XDG_DATA_HOME via tools/lib/godot_profile.sh and serializes GPU access
# via /tmp/iron-skies-gpu.lock so user settings.cfg is never touched.
#
# Usage:
#   ./tools/capture_showcase_clip.sh --preset normandy-p51d [options] [-- <extra Main.tscn flags>]
#   ./tools/capture_showcase_clip.sh --list-presets
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PRESET="normandy-p51d"
RESOLUTION="3840x2160"
FPS=60
SECONDS_LEN=12
OUT_FILE=""
THUMB_FILE=""
CRF=""
CODEC="auto"
DRY_RUN=0
EXTRA_ARGS=()

usage() {
  cat <<'EOF'
Usage: capture_showcase_clip.sh [options] [-- <extra Main.tscn flags>]

Options:
  --preset <name>       Curated preset (default: normandy-p51d). Use 'custom' with '-- ...'
  --list-presets        Print available curated presets and exit
  --resolution <WxH>    Render resolution (default: 3840x2160)
  --fps <int>           Fixed Movie Maker FPS (default: 60)
  --seconds <int>       Clip duration in seconds (default: 12)
  --out <file.mp4>      Output MP4 path (default: build/youtube-clips/<preset>-<WxH>-<fps>fps.mp4)
  --thumbnail <file>    Optional 1280x720 thumbnail JPEG extracted at 40% clip duration
  --codec <name>        Video encoder: auto|libx264|libsvtav1|libvpx-vp9|libopenh264 (default: auto)
  --crf <int>           Codec CRF quality override (default: 16 x264, 22 av1/vp9)
  --dry-run             Print planned Godot + ffmpeg commands without running them
  -h, --help            Show this help
EOF
}

pick_video_encoder() {
  if [ "$CODEC" != "auto" ]; then
    echo "$CODEC"
    return 0
  fi
  local available
  available="$(ffmpeg -hide_banner -encoders 2>/dev/null || true)"
  for candidate in libx264 libsvtav1 libvpx-vp9 libopenh264; do
    if grep -qE "(^|[[:space:]])${candidate}([[:space:]]|$)" <<< "$available"; then
      echo "$candidate"
      return 0
    fi
  done
  echo "capture_showcase_clip.sh: no supported video encoder (libx264/libsvtav1/libvpx-vp9/libopenh264) in ffmpeg" >&2
  return 1
}

list_presets() {
  cat <<'EOF'
normandy-p51d         P-51D-25 Mustang over the Normandy coast (clear-summer golden hour)
carpathians-clouds    Spitfire LF Mk IX over the Carpathians in volumetric thunderstorms
paris-b17g            B-17G Flying Fortress past the Eiffel Tower, Les Invalides & Seine
spitfire-cockpit-alps Spitfire LF Mk IX 3D hero cockpit over snow-capped Alpine peaks
bf110-night-caen      Bf 110 G-4 UV Schwarzlicht night cockpit over 1944 blackout Caen
giza-he111            He 111 H-16 in round-Earth --globe mode over Giza Pyramids & Nile
promo-paris-p38j            P-38J Lightning low-level swaying chase past Eiffel Tower & Les Invalides (golden hour)
promo-prague-me262          Me 262 A-1a Schwalbe fixed-vantage flypast over Prague Castle & Charles Bridge (morning mist)
promo-rome-p51d             P-51D-25 Mustang swaying orbit over Rome (Colosseum, Vittoriano & Vatican, sunset)
promo-alps-spitfire-cockpit Spitfire LF Mk IX hero 3D cockpit high-altitude over Alpine peaks & summer clouds
promo-tatras-fw190d         Fw 190 D-9 medium-altitude swaying chase over High Tatras in volumetric thunderstorms
promo-malta-mosquito        Mosquito FB Mk VI low-level fixed-vantage pass over Valletta Bastions & Fort St Elmo
promo-giza-b17g             B-17G Flying Fortress swaying orbit in --globe mode over Giza Pyramids & Sphinx (dusk)
promo-caen-lancaster-bombing Lancaster B.I fixed-vantage bombing run destroying 1944 Caen buildings (channel front)
promo-hi-venice-b24j        B-24J Liberator high-altitude (1,350 m) overhead swaying orbit over Venice lagoon
promo-hi-berlin-ar234       Ar 234 B-2 jet high-altitude (2,500 m) overhead pass over Berlin & Tiergarten
promo-hi-athens-p47d        P-47D-25 Thunderbolt (1,150 m) overhead --globe pass over Athens & Acropolis
promo-hi-vienna-halifax     Halifax B.III (2,100 m) overhead swaying pass over Vienna & Danube
promo-hi-dresden-he111      He 111 H-16 high-altitude (3,300 m) steep overhead view over Dresden & Elbe
promo-hi-edinburgh-spitfire14 Spitfire Mk XIVe (1,650 m) oblique overhead chase over Edinburgh & Forth
promo-hi-cologne-ju88       Ju 88 A-4 (950 m) steady overhead chase pass over Cologne Cathedral & Rhine
promo-hi-marseille-tempest  Tempest V high-altitude (4,200 m) near-vertical recon over Marseille & Mediterranean
promo-dam-breach-flood      Lancaster B.I bombing Barrage de Vezins — breach, followup collapse & valley flooding
promo-bridge-collapse       B-26B Marauder bombing Remagen Ludendorff Bridge — center span collapse over Rhine
custom                Use only user flags passed after '--'
EOF
}

preset_args_for() {
  case "$1" in
    normandy-p51d)
      echo "--theatre europe-1944 --aircraft p51d-25 --weather clear-summer --bandits 0 --wingmen 0 --spawn-east 1400 --spawn-north 10400 --altitude 380 --heading 285 --sun-elevation 14 --camera chase --chase-yaw -134 --chase-pitch 10 --chase-distance 11.5"
      ;;
    carpathians-clouds)
      echo "--theatre europe-1944 --aircraft spitfire-mk9 --weather 08-rhine-elba-thunderstorms --bandits 0 --wingmen 0 --spawn-lat 49.05 --spawn-lon 19.65 --altitude 2200 --heading 85 --sun-elevation 16 --camera chase --chase-yaw -122 --chase-pitch 9 --chase-distance 11.0"
      ;;
    paris-b17g)
      echo "--theatre europe-1944 --aircraft b17g --weather calm --bandits 0 --wingmen 0 --spawn-east 195180 --spawn-north -30820 --altitude 540 --heading 72 --sun-elevation 24 --camera chase --chase-yaw -34 --chase-pitch 15 --chase-distance 27"
      ;;
    spitfire-cockpit-alps)
      echo "--theatre europe-1944 --aircraft spitfire-mk9 --weather calm --bandits 0 --wingmen 0 --spawn-east 785000 --spawn-north -214000 --altitude 3800 --heading 60 --sun-elevation 24 --camera cockpit --look-yaw 0.04 --look-pitch -0.08 --cockpit-fov 68"
      ;;
    bf110-night-caen)
      echo "--theatre europe-1944 --aircraft bf110-g4 --weather calm --bandits 0 --wingmen 0 --spawn-east -300 --spawn-north -4800 --altitude 480 --heading 12 --sun-elevation -10 --camera cockpit --look-yaw 0.0 --look-pitch -0.10 --cockpit-fov 72"
      ;;
    giza-he111)
      echo "--theatre europe-1944 --globe --aircraft he111-h16 --weather desert-clear --bandits 0 --wingmen 0 --spawn-lat 29.954 --spawn-lon 31.116 --altitude 410 --heading 42 --sun-elevation 13.5 --camera chase --chase-yaw -22 --chase-pitch 13 --chase-distance 17.0"
      ;;
    promo-paris-p38j)
      echo "--theatre europe-1944 --aircraft p38j --weather clear-summer --bandits 0 --wingmen 0 --spawn-east 195700 --spawn-north -30350 --altitude 380 --heading 82 --sun-elevation 13 --camera chase --chase-yaw -36 --chase-pitch 12 --chase-distance 15.0 --chase-sway 14,3.5,14 --chase-orbit-rate 4.5"
      ;;
    promo-prague-me262)
      echo "--theatre europe-1944 --aircraft me262-a1a --weather 09-indian-summer-morning-mist --bandits 0 --wingmen 0 --spawn-east 1048850 --spawn-north 239780 --altitude 340 --heading 78 --sun-elevation 19 --camera chase --cam-fixed-offset 110,950,-65,34 --cam-fixed-target aircraft"
      ;;
    promo-rome-p51d)
      echo "--theatre europe-1944 --aircraft p51d-25 --weather 08-mediterranean-meltemi-high --bandits 0 --wingmen 0 --spawn-east 1096150 --spawn-north -700220 --altitude 420 --heading 286 --sun-elevation 16 --camera chase --chase-yaw 26 --chase-pitch 18 --chase-distance 13.0 --chase-sway 16,4.0,12 --chase-orbit-rate -3.0"
      ;;
    promo-alps-spitfire-cockpit)
      echo "--theatre europe-1944 --aircraft spitfire-mk9 --weather 03-continental-spring-high --bandits 0 --wingmen 0 --spawn-east 785000 --spawn-north -214000 --altitude 3350 --heading 60 --sun-elevation 26 --camera cockpit --look-yaw 0.06 --look-pitch -0.10 --cockpit-fov 68"
      ;;
    promo-tatras-fw190d)
      echo "--theatre europe-1944 --aircraft fw190-d9 --weather 08-rhine-elba-thunderstorms --bandits 0 --wingmen 0 --spawn-lat 49.155 --spawn-lon 20.055 --altitude 2850 --heading 65 --sun-elevation 10 --camera chase --chase-yaw -115 --chase-pitch 10 --chase-distance 12.5 --chase-sway 18,4.5,14 --chase-orbit-rate 6.5"
      ;;
    promo-malta-mosquito)
      echo "--theatre europe-1944 --aircraft mosquito-fb6 --weather 04-azores-ridge-fair --bandits 0 --wingmen 0 --spawn-east 1395850 --spawn-north -1338350 --altitude 190 --heading 42 --sun-elevation 42 --camera chase --cam-fixed-offset 95,880,-55,34 --cam-fixed-target aircraft"
      ;;
    promo-giza-b17g)
      echo "--theatre europe-1944 --globe --aircraft b17g --weather desert-clear --bandits 0 --wingmen 0 --spawn-lat 29.954 --spawn-lon 31.116 --altitude 380 --heading 42 --sun-elevation 11 --camera chase --chase-yaw -28 --chase-pitch 14 --chase-distance 26.0 --chase-sway 12,3.5,16 --chase-orbit-rate -4.0"
      ;;
    promo-caen-lancaster-bombing)
      echo "--theatre europe-1944 --aircraft lancaster-b1 --loadout cookie+12x500lb --weather breezy --bandits 0 --wingmen 0 --spawn-east 385 --spawn-north -4900 --altitude 260 --heading 0 --sun-elevation 24 --camera chase --cam-fixed-offset 125,640,-85,38 --cam-fixed-target bombs --release-at 1.8,2.3,2.8,3.3"
      ;;
    promo-hi-venice-b24j)
      echo "--theatre europe-1944 --aircraft b24j --weather 08-mediterranean-meltemi-high --bandits 0 --wingmen 0 --spawn-east 1006800 --spawn-north -308900 --altitude 1350 --heading 62 --sun-elevation 28 --camera chase --chase-yaw -40 --chase-pitch 64 --chase-distance 28.0 --chase-sway 14,3.0,15 --chase-orbit-rate 5.5"
      ;;
    promo-hi-berlin-ar234)
      echo "--theatre europe-1944 --aircraft ar234-b2 --weather 03-continental-spring-high --bandits 0 --wingmen 0 --spawn-east 914300 --spawn-north 489900 --altitude 2500 --heading 72 --sun-elevation 16 --camera chase --chase-yaw 35 --chase-pitch 56 --chase-distance 19.0 --chase-sway 12,3.5,14 --chase-orbit-rate -6.0"
      ;;
    promo-hi-athens-p47d)
      echo "--theatre europe-1944 --globe --aircraft p47d-25 --weather 04-azores-ridge-fair --bandits 0 --wingmen 0 --spawn-lat 37.961 --spawn-lon 23.715 --altitude 1150 --heading 38 --sun-elevation 34 --camera chase --chase-yaw -115 --chase-pitch 44 --chase-distance 14.0 --chase-sway 16,4.0,13 --chase-orbit-rate 4.0"
      ;;
    promo-hi-vienna-halifax)
      echo "--theatre europe-1944 --aircraft halifax-b3 --weather 09-indian-summer-morning-mist --bandits 0 --wingmen 0 --spawn-east 1243200 --spawn-north 67500 --altitude 2100 --heading 42 --sun-elevation 21 --camera chase --chase-yaw 135 --chase-pitch 50 --chase-distance 30.0 --chase-sway 14,3.5,16 --chase-orbit-rate -4.5"
      ;;
    promo-hi-dresden-he111)
      echo "--theatre europe-1944 --aircraft he111-h16 --weather 04-azores-ridge-fair --bandits 0 --wingmen 0 --spawn-east 976700 --spawn-north 334600 --altitude 3300 --heading 72 --sun-elevation 30 --camera chase --chase-yaw -25 --chase-pitch 66 --chase-distance 24.0 --chase-sway 10,2.5,14 --chase-orbit-rate 6.5"
      ;;
    promo-hi-edinburgh-spitfire14)
      echo "--theatre europe-1944 --aircraft spitfire-mk14 --weather clear-summer --bandits 0 --wingmen 0 --spawn-east -202850 --spawn-north 744600 --altitude 1650 --heading 296 --sun-elevation 15 --camera chase --chase-yaw -145 --chase-pitch 42 --chase-distance 13.0 --chase-sway 18,4.0,14 --chase-orbit-rate 5.0"
      ;;
    promo-hi-cologne-ju88)
      echo "--theatre europe-1944 --aircraft ju88-a4 --weather breezy --bandits 0 --wingmen 0 --spawn-east 507050 --spawn-north 234500 --altitude 950 --heading 18 --sun-elevation 22 --camera chase --chase-yaw -28 --chase-pitch 54 --chase-distance 20.0"
      ;;
    promo-hi-marseille-tempest)
      echo "--theatre europe-1944 --aircraft tempest-v --weather 07-heatwave-continental-dome --bandits 0 --wingmen 0 --spawn-east 486000 --spawn-north -626600 --altitude 4200 --heading 135 --sun-elevation 46 --camera chase --chase-yaw 0 --chase-pitch 78 --chase-distance 16.0 --chase-sway 12,2.0,16 --chase-orbit-rate 8.0"
      ;;
    promo-dam-breach-flood)
      echo "--theatre europe-1944 --aircraft lancaster-b1 --loadout 14x1000lb --weather clear-summer --bandits 0 --wingmen 0 --spawn-east -61223 --spawn-north -73950 --altitude 180 --heading 0 --sun-elevation 19 --camera chase --cam-fixed-offset -165,1160,-42,45 --cam-fixed-target bombs --cam-fixed-post-pan -20,115,-14,6.5,7.0 --release-at 2.1"
      ;;
    promo-bridge-collapse)
      echo "--theatre europe-1944 --aircraft b26b --loadout 2x2000lb-bay --weather clear-summer --bandits 0 --wingmen 0 --spawn-east 532247 --spawn-north 197806 --altitude 195 --heading 70 --sun-elevation 19 --camera chase --cam-fixed-offset 275,1060,-100,45 --cam-fixed-target bombs --release-at 2.0"
      ;;
    custom)
      echo ""
      ;;
    *)
      echo "capture_showcase_clip.sh: unknown preset '$1' (use --list-presets)" >&2
      return 2
      ;;
  esac
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --preset)
      PRESET="${2:-}"; shift 2 ;;
    --list-presets)
      list_presets; exit 0 ;;
    --resolution)
      RESOLUTION="${2:-}"; shift 2 ;;
    --fps)
      FPS="${2:-}"; shift 2 ;;
    --seconds)
      SECONDS_LEN="${2:-}"; shift 2 ;;
    --out)
      OUT_FILE="${2:-}"; shift 2 ;;
    --thumbnail)
      THUMB_FILE="${2:-}"; shift 2 ;;
    --codec)
      CODEC="${2:-}"; shift 2 ;;
    --crf)
      CRF="${2:-}"; shift 2 ;;
    --dry-run)
      DRY_RUN=1; shift ;;
    -h|--help)
      usage; exit 0 ;;
    --)
      shift
      EXTRA_ARGS=("$@")
      break ;;
    *)
      echo "capture_showcase_clip.sh: unknown argument '$1'" >&2
      usage >&2
      exit 2 ;;
  esac
done

if ! [[ "$RESOLUTION" =~ ^[0-9]+x[0-9]+$ ]]; then
  echo "capture_showcase_clip.sh: --resolution must be WxH (got '$RESOLUTION')" >&2
  exit 2
fi
if ! [[ "$FPS" =~ ^[0-9]+$ ]] || [ "$FPS" -le 0 ]; then
  echo "capture_showcase_clip.sh: --fps must be a positive integer (got '$FPS')" >&2
  exit 2
fi
if ! [[ "$SECONDS_LEN" =~ ^[0-9]+$ ]] || [ "$SECONDS_LEN" -le 0 ]; then
  echo "capture_showcase_clip.sh: --seconds must be a positive integer (got '$SECONDS_LEN')" >&2
  exit 2
fi
case "$CODEC" in
  auto|libx264|libsvtav1|libvpx-vp9|libopenh264) ;;
  *)
    echo "capture_showcase_clip.sh: unsupported --codec '$CODEC'" >&2
    exit 2 ;;
esac

PRESET_STR="$(preset_args_for "$PRESET")"
read -r -a PRESET_ARGS <<< "$PRESET_STR"

if [ -z "$OUT_FILE" ]; then
  OUT_FILE="$ROOT/build/youtube-clips/${PRESET}-${RESOLUTION}-${FPS}fps.mp4"
elif [[ "$OUT_FILE" != /* ]]; then
  OUT_FILE="$ROOT/$OUT_FILE"
fi
if [ -n "$THUMB_FILE" ] && [[ "$THUMB_FILE" != /* ]]; then
  THUMB_FILE="$ROOT/$THUMB_FILE"
fi

FRAMES=$((FPS * SECONDS_LEN))
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/iron-skies-clip.XXXXXX")"
RAW_AVI="$TMP_DIR/capture.avi"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

# Important: --quit-after <frames> BEFORE '--' is Godot's Movie Maker frame cap,
# whereas '--quit-after <sec>' after '--' is Main.cs's wall-clock quit timer.
GODOT_CMD=(
  godot --path game
  --windowed
  --resolution "$RESOLUTION"
  --fixed-fps "$FPS"
  --write-movie "$RAW_AVI"
  --quit-after "$FRAMES"
  scenes/Main.tscn
  --
  --no-fullscreen --no-hud --lock-cockpit-look
)
# SHOWCASE_GROUND=1 leaves the aircraft on its airfield with nobody at the controls.
if [ "${SHOWCASE_GROUND:-0}" -ne 1 ]; then
  GODOT_CMD+=(--air-start --autopilot)
fi
if [ "${#PRESET_ARGS[@]}" -gt 0 ]; then
  GODOT_CMD+=("${PRESET_ARGS[@]}")
fi
if [ "${#EXTRA_ARGS[@]}" -gt 0 ]; then
  GODOT_CMD+=("${EXTRA_ARGS[@]}")
fi

if [ "$DRY_RUN" -eq 1 ]; then
  printf 'GODOT_CMD:'
  printf ' %q' "${GODOT_CMD[@]}"
  printf '\n'
  printf 'OUT_FILE: %s\n' "$OUT_FILE"
  printf 'FRAMES: %s (%ss @ %sfps)\n' "$FRAMES" "$SECONDS_LEN" "$FPS"
  printf 'CODEC: %s\n' "$CODEC"
  if [ -n "$THUMB_FILE" ]; then
    printf 'THUMB_FILE: %s\n' "$THUMB_FILE"
  fi
  exit 0
fi

for bin in godot ffmpeg ffprobe flock; do
  if ! command -v "$bin" >/dev/null 2>&1; then
    echo "capture_showcase_clip.sh: required tool '$bin' not found in PATH" >&2
    exit 1
  fi
done

source "$ROOT/tools/lib/godot_profile.sh"
isolate_godot_profile showcase_clip

mkdir -p "$(dirname "$OUT_FILE")"
rm -f game/assets/terrain/rock/rock

TIMEOUT_SECS=$((SECONDS_LEN * 10 + 180))
flock --no-fork -w 300 /tmp/iron-skies-gpu.lock timeout "$TIMEOUT_SECS" "${GODOT_CMD[@]}"

if [ ! -s "$RAW_AVI" ]; then
  echo "capture_showcase_clip.sh: Godot did not produce '$RAW_AVI'" >&2
  exit 1
fi

HAS_AUDIO=0
if [ -n "$(ffprobe -v error -select_streams a -show_entries stream=index -of csv=p=0 "$RAW_AVI" || true)" ]; then
  HAS_AUDIO=1
fi

SELECTED_ENCODER="$(pick_video_encoder)"
TARGET_W="${RESOLUTION%x*}"
TARGET_H="${RESOLUTION#*x}"
RAW_DIMS="$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 "$RAW_AVI" | head -n 1 || true)"

FFMPEG_CMD=(ffmpeg -y -v warning -i "$RAW_AVI")
if [ -n "$RAW_DIMS" ] && [ "$RAW_DIMS" != "$RESOLUTION" ]; then
  FFMPEG_CMD+=(-vf "scale=${TARGET_W}:${TARGET_H}:flags=lanczos")
fi

case "$SELECTED_ENCODER" in
  libx264)
    FFMPEG_CMD+=(-c:v libx264 -preset slow -crf "${CRF:-16}" -pix_fmt yuv420p) ;;
  libsvtav1)
    FFMPEG_CMD+=(-c:v libsvtav1 -preset 6 -crf "${CRF:-22}" -pix_fmt yuv420p) ;;
  libvpx-vp9)
    FFMPEG_CMD+=(-c:v libvpx-vp9 -b:v 0 -crf "${CRF:-22}" -pix_fmt yuv420p) ;;
  libopenh264)
    FFMPEG_CMD+=(-c:v libopenh264 -b:v 35M -pix_fmt yuv420p) ;;
esac
FFMPEG_CMD+=(-movflags +faststart)

if [ "$HAS_AUDIO" -eq 1 ]; then
  FFMPEG_CMD+=(-c:a aac -b:a 384k -ar 48000)
else
  FFMPEG_CMD+=(-an)
fi
FFMPEG_CMD+=("$OUT_FILE")
echo "Transcoding with $SELECTED_ENCODER (source=$RAW_DIMS -> target=$RESOLUTION)..."
"${FFMPEG_CMD[@]}"

if [ -n "$THUMB_FILE" ]; then
  mkdir -p "$(dirname "$THUMB_FILE")"
  THUMB_AT="$(python3 -c "print(f'{max(0.0, $SECONDS_LEN * 0.40):.2f}')")"
  ffmpeg -y -v warning -ss "$THUMB_AT" -i "$OUT_FILE" -frames:v 1 -update 1 \
    -vf "scale=1280:720:flags=lanczos" -q:v 2 "$THUMB_FILE"
fi

echo "Wrote showcase clip: $OUT_FILE"
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate -of compact "$OUT_FILE"
