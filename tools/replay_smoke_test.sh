#!/usr/bin/env bash
# Record a short headless flight and replay it. Requires Godot 4.7.2 .NET on PATH.
# Usage: [REPLAY_SMOKE_WEATHER=preset] ./tools/replay_smoke_test.sh
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

# Isolated Godot user-data (build/tool-profiles/...): record and replay must
# not read or rewrite the developer's settings.cfg. Both runs are driven by
# command-line flags (--air-start/--record/--replay), never saved settings.
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile replay_smoke_test

replay_file="$(mktemp --suffix=.isrp)"
record_log="$(mktemp)"
play_log="$(mktemp)"

cleanup() {
  rm -f "$replay_file" "$record_log" "$play_log"
}
trap cleanup EXIT

if ! godot --headless --path game scenes/Main.tscn --quit-after 300 -- \
  --air-start --record "$replay_file" ${REPLAY_SMOKE_WEATHER:+--weather "$REPLAY_SMOKE_WEATHER"} >"$record_log" 2>&1; then
  echo "recording run failed:" >&2
  cat "$record_log" >&2
  exit 1
fi
if ! grep -q "\[replay\] wrote" "$record_log" || [ ! -s "$replay_file" ]; then
  echo "recording was not written:" >&2
  cat "$record_log" >&2
  exit 1
fi

if ! godot --headless --path game scenes/Main.tscn --quit-after 400 -- \
  --replay "$replay_file" >"$play_log" 2>&1; then
  echo "replay run failed:" >&2
  cat "$play_log" >&2
  exit 1
fi
if ! grep -q "\[replay\]" "$play_log"; then
  echo "replay did not load:" >&2
  cat "$play_log" >&2
  exit 1
fi
if ! grep -q "^Weather:" "$record_log" || [ "$(grep -m1 '^Weather:' "$record_log")" != "$(grep -m1 '^Weather:' "$play_log")" ]; then
  echo "the replay has another weather:" >&2
  grep -h '^Weather:' "$record_log" "$play_log" >&2
  exit 1
fi

# A flat recording holds the start pose but not the state of the engine, so the replay may end a little off.
end_of() { grep -m1 '^\[replay\] end position=' "$1" | sed 's/.*position=//; s/ ice=.*//'; }
if ! paste -d' ' <(end_of "$record_log") <(end_of "$play_log") | awk '
  NF != 6 { exit 1 }
  { d = sqrt(($1-$4)^2 + ($2-$5)^2 + ($3-$6)^2); printf "end of the replay is %.1f m from the recording\n", d; exit d > 5 }'; then
  echo "the replay ends at another place:" >&2
  grep -h '^\[replay\] end' "$record_log" "$play_log" >&2
  exit 1
fi

echo "replay smoke test passed (record + replay)"
