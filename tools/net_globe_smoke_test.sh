#!/usr/bin/env bash
# Two clients with live terrain and remote interpolation. Keep logs for bandwidth/residency review.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
scratch="${IRON_SKIES_GLOBE_SCRATCH:-$HOME/.cache/iron-skies/globe-p5}"
export XDG_DATA_HOME="$scratch/xdg"
port="${1:-7805}"
mode="${2:-combat}"
serverLoadout=()
case "$mode" in
  combat) flags=(--globe --globe-net-test --globe-net-combat --telemetry)
          serverLoadout=(--loadout 1x500lb)
          type=spitfire-mk14; mismatch=(); reason='server requires --globe' ;;
  idle) flags=(--globe --globe-net-test)
        type=bf109; mismatch=(); reason='server requires --globe' ;;
  flat) flags=(); type=bf109; mismatch=(--globe); reason='connect without --globe' ;;
  *) echo "Usage: bash tools/net_globe_smoke_test.sh [port] [combat|idle|flat]" >&2; exit 2 ;;
esac
mkdir -p "$scratch"
logs="$(mktemp -d "$scratch/net-$mode.XXXXXX")"
echo "Logs: $logs"
pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
godot --headless --path game scenes/Multiplayer.tscn -- --theatre europe-1944 --port "$port" \
  --server --net-measure "${flags[@]}" "${serverLoadout[@]}" >"$logs/server.log" 2>&1 &
pids+=("$!")
for _ in $(seq 1 60); do
  grep -q 'server listening' "$logs/server.log" && break
  kill -0 "${pids[0]}" 2>/dev/null || break
  sleep 0.5
done
grep -q 'server listening' "$logs/server.log" || { cat "$logs/server.log"; exit 1; }

timeout 20s godot --headless --path game scenes/Multiplayer.tscn -- \
  --theatre europe-1944 --port "$port" --connect 127.0.0.1 --headless-client --net-test 2 \
  "${mismatch[@]}" >"$logs/mismatch.log" 2>&1
grep -qF "$reason" "$logs/mismatch.log"
grep -q 'welcome=False' "$logs/mismatch.log"

for i in 1 2; do
  aircraft=spitfire-mk9
  if [ "$i" = 2 ]; then aircraft="$type"; fi
  timeout 90s godot --headless --path game scenes/Multiplayer.tscn -- --theatre europe-1944 --port "$port" \
    --connect 127.0.0.1 --net-test 19 --net-test-controls --aircraft "$aircraft" "${flags[@]}" \
    >"$logs/client$i.log" 2>&1 &
  pids+=("$!")
done
wait "${pids[1]}"
wait "${pids[2]}"
for log in "$logs"/client?.log; do
  grep -E '^\[(net-test|globe-net-test|stream-count)\]' "$log"
  grep -q 'welcome=True' "$log"
  grep -q 'remote player' "$log"
  grep -Eq 'snapshots=[1-9][0-9]{2}' "$log"
  grep -Eq 'delta=[1-9][0-9]+' "$log"
  if [ "$mode" != flat ]; then
    grep -Eq 'originEpoch=[1-9][0-9]*' "$log"
    grep -Eq 'cellShiftN=-?[1-9][0-9]*' "$log"
    grep -Eq 'interpolated=[1-9][0-9]*' "$log"
  fi
  if [ "$mode" = combat ]; then
    grep -Eq 'roundSnapshots=[1-9][0-9]* storeSnapshots=[1-9][0-9]*' "$log"
    grep -q '"trueHeadingDeg":' "$log"
  fi
done
if [ "$mode" = combat ]; then
  grep -q 'serverDamage=True' "$logs"/client?.log
  for i in 1 2; do
    grep -Eq "^\\[globe-net-server\\] player=$i .*height pages fine/mid/coarse=[1-4]/[0-4]/0" "$logs/server.log"
  done
fi

# Exclude joins/departures; rates are per simulated second (30 server ticks).
awk '
  /^\[net-wire\]/ {
    split($2,player,"="); split($3,tick,"="); split($4,packets,"="); split($5,bytes,"=")
    i=player[2]; t=tick[2]; p=packets[2]; b=bytes[2]
    if (!first[i] && t >= 60) { first[i]=t; prevP[i]=p; prevB[i]=b }
    if (t <= 390) { last[i]=t; endP[i]=p; endB[i]=b }
  }
  END {
    for (i=1;i<=2;i++) {
      dt=last[i]-first[i]
      if (dt < 180 || endP[i]-prevP[i] != dt) exit 1
      printf "player=%d ticks=%d..%d snapshots/s=30 payloadB/s=%.1f\n",
        i, first[i], last[i], (endB[i]-prevB[i])*30/dt
    }
  }' "$logs/server.log"
grep -E '^\[globe-net-server\]' "$logs/server.log" | sort -u | tail -2 || true
echo "Multiplayer $mode smoke passed."
