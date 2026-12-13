#!/usr/bin/env bash
# aa_experiment.sh — spec 0037: compare anti-aliasing techniques on identical flights.
#
# Two modes, both over London on the High preset (the megacity benchmark of specs
# 0029-0033), each in Chase Forward and Cockpit Sideways 90 degrees:
#
#   perf  real-time run with VSync off; logs render-gpu and frame percentiles
#         (--globe-profile --globe-profile-stages).
#   dump  fixed 60 FPS timestep; writes consecutive lossless frames per variant
#         (--frame-dump) so tools/aa_experiment_metrics.py can score each variant
#         against the supersampled reference.
#
# Usage:
#   tools/aa_experiment.sh perf <out-dir> [--res WxH] [--seconds N] [--only <variant>]...
#   tools/aa_experiment.sh dump <out-dir> [--res WxH] [--frames N] [--warmup N] [--only <variant>]...
#
# Variants are "<name>" = "--aa-mode <mode> [--aa-scale <s>] [--aa-keep-ssao]"; see
# variant_flags below. Runs use an isolated Godot profile and the shared GPU lock.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODE="${1:-}"; OUT="${2:-}"
[ "$MODE" = perf ] || [ "$MODE" = dump ] || { sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
[ -n "$OUT" ] || { echo "aa_experiment.sh: missing <out-dir>" >&2; exit 2; }
shift 2

RES="1600x900"; SECONDS_LEN=25; FRAMES=120; WARMUP=600; ONLY=(); SCENES_ONLY=()
while [ $# -gt 0 ]; do
  case "$1" in
    --res) RES="$2"; shift 2 ;;
    --seconds) SECONDS_LEN="$2"; shift 2 ;;
    --frames) FRAMES="$2"; shift 2 ;;
    --warmup) WARMUP="$2"; shift 2 ;;
    --only) ONLY+=("$2"); shift 2 ;;
    --scene) SCENES_ONLY+=("$2"); shift 2 ;;
    *) echo "aa_experiment.sh: unknown option '$1'" >&2; exit 2 ;;
  esac
done

variant_flags() {
  case "$1" in
    preset) echo "" ;;                   # no override: the preset and the user's AA setting
    none) echo "--aa-mode none" ;;
    fxaa) echo "--aa-mode fxaa" ;;
    smaa) echo "--aa-mode smaa" ;;
    msaa2) echo "--aa-mode msaa2" ;;
    msaa4) echo "--aa-mode msaa4" ;;
    taa) echo "--aa-mode taa" ;;
    fsr2-100) echo "--aa-mode fsr2 --aa-scale 1.0" ;;
    fsr2-077) echo "--aa-mode fsr2 --aa-scale 0.77" ;;
    fsr2-067) echo "--aa-mode fsr2 --aa-scale 0.67" ;;
    fxaa-ssao) echo "--aa-mode fxaa --aa-keep-ssao" ;;
    taa-ssao) echo "--aa-mode taa --aa-keep-ssao" ;;
    fsr2-100-ssao) echo "--aa-mode fsr2 --aa-scale 1.0 --aa-keep-ssao" ;;
    fsr2-077-ssao) echo "--aa-mode fsr2 --aa-scale 0.77 --aa-keep-ssao" ;;
    fsr2-067-ssao) echo "--aa-mode fsr2 --aa-scale 0.67 --aa-keep-ssao" ;;
    ssaa) echo "--aa-mode ssaa --aa-keep-ssao" ;;
    msaa2-b) echo "--aa-mode msaa2" ;;   # A/A repeat: run-to-run noise floor
    *) return 1 ;;
  esac
}

scene_flags() {
  case "$1" in
    london-chase) echo "--camera chase" ;;
    london-cockpit-side) echo "--camera cockpit --look-yaw -1.5708 --look-pitch -0.18" ;;
    # Heads east from the spawn (east 7,810 m): crosses the 16 km render-origin cell
    # boundary at east 8,000 m about two seconds into the flight.
    london-rebase) echo "--camera chase --heading 90" ;;
    *) return 1 ;;
  esac
}

if [ "${#ONLY[@]}" -eq 0 ]; then
  if [ "$MODE" = dump ]; then
    ONLY=(ssaa msaa2 msaa2-b none fxaa smaa msaa4 taa fsr2-100 fsr2-077 fsr2-067)
  else
    ONLY=(msaa2 msaa2-b none fxaa smaa msaa4 taa fsr2-100 fsr2-077 fsr2-067)
  fi
fi
[ "${#SCENES_ONLY[@]}" -gt 0 ] || SCENES_ONLY=(london-chase london-cockpit-side)

source "$ROOT/tools/lib/godot_profile.sh"
isolate_godot_profile aa_experiment
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

COMMON=(--no-fullscreen --quality high --air-start --autopilot --no-hud --lock-cockpit-look
  --theatre europe-1944 --start-location capital-london --aircraft p47d-25 --altitude 500
  --bandits 0 --wingmen 0)

for scene in "${SCENES_ONLY[@]}"; do
  read -r -a SCENE_ARGS <<< "$(scene_flags "$scene")"
  for variant in "${ONLY[@]}"; do
    read -r -a AA_ARGS <<< "$(variant_flags "$variant")" || { echo "unknown variant '$variant'" >&2; exit 2; }
    tag="$scene.$variant.$RES"
    log="$OUT/$tag.log"
    if [ "$MODE" = perf ]; then
      cmd=(godot --path game --windowed --resolution "$RES" scenes/Main.tscn --
        "${COMMON[@]}" "${SCENE_ARGS[@]}" "${AA_ARGS[@]}"
        --globe-profile --globe-profile-stages --quit-after "$SECONDS_LEN")
    else
      frames_dir="$OUT/frames/$tag"
      rm -rf "$frames_dir"
      cmd=(godot --path game --windowed --resolution "$RES" --fixed-fps 60 scenes/Main.tscn --
        "${COMMON[@]}" "${SCENE_ARGS[@]}" "${AA_ARGS[@]}"
        --frame-dump "$frames_dir" --frame-dump-start "$WARMUP" --frame-dump-count "$FRAMES")
    fi
    echo "== $tag"
    flock --no-fork -w 1800 /tmp/iron-skies-gpu.lock timeout 600 "${cmd[@]}" >"$log" 2>&1 \
      || echo "   run failed (exit $?) — see $log"
    grep -E '^\[aa\]|^\[globe-stages\] render-gpu|^\[globe-profile\]|^\[frame-dump\]' "$log" | cut -c1-260 | sed 's/^/   /' || true
  done
done
