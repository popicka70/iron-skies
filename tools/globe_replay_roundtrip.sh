#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
scratch="${IRON_SKIES_GLOBE_SCRATCH:-$HOME/.cache/iron-skies/globe-p5}"
export XDG_DATA_HOME="$scratch/xdg"
mkdir -p "$scratch"
logs="$(mktemp -d "$scratch/replay.XXXXXX")"
echo "Logs: $logs"
timeout 120s godot --headless --path game scenes/Main.tscn -- --globe \
  --theatre europe-1944 --aircraft spitfire-mk9 --start-location airfield \
  --spawn-east 1850 --spawn-north 5420 --air-start --altitude 1050 --heading 90 \
  --autopilot --bandits 0 --wingmen 0 --weather calm --no-structures --no-forests --telemetry \
  --record "$logs/flight.isrp" --globe-replay-check-ticks 1440 >"$logs/record.log" 2>&1
test -s "$logs/flight.isrp"
timeout 120s godot --headless --path game scenes/Main.tscn -- \
  --start-location airfield --no-structures --no-forests --telemetry --replay "$logs/flight.isrp" \
  --globe-replay-verify >"$logs/play.log" 2>&1
for arm in record play; do
  grep -E '^\[globe-replay-file\] ticks=1440 ' "$logs/$arm.log" >"$logs/$arm.hash"
  grep -Eq '^\[telemetry\].*"worldFrame":"WGS84/ECEF".*"trueHeadingDeg":' "$logs/$arm.log"
done
cmp "$logs/record.hash" "$logs/play.hash"
cat "$logs/play.hash"
sha256sum "$logs/flight.isrp"
