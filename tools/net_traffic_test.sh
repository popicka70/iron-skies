#!/usr/bin/env bash
# Hermetic headless end-to-end TrafficWorld Channel 3 server test (Spec 0073 steps 3-4 / Spec 0128).
# Verifies:
#   1. Non-operation server with --traffic-density medium seeds ambient road/rail/sea/air actors,
#      emits Channel 3 packets to 2 headless clients within <= 6 KB/s nominal (<= 10 KB/s burst),
#      processes TypeEntityAck (38), and cleans up cleanly on peer disconnect.
#   2. Operation-scoped server (--operation normandy-breakout-1944 --traffic-density medium)
#      seeds AO traffic + task-bound convoys, emits Channel 3 within budget, and processes acks.
#
# Usage: ./tools/net_traffic_test.sh [port]   (uses port and port+1)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export XDG_DATA_HOME="${XDG_DATA_HOME:-$root/build/gates/xdg}"
mkdir -p "$XDG_DATA_HOME"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_traffic_test

port="${1:-7864}"
op_port="$((port + 1))"
tmpdir="$(mktemp -d)"

globe_args=()
if [ -f game/assets/terrain/europe-geodetic-1944/catalog.json ]; then
  globe_args=(--globe)
fi

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
  rm -rf "$tmpdir"
}
trap cleanup EXIT

wait_for_log() {
  local file="$1"
  local pattern="$2"
  local tries="${3:-90}"
  for _ in $(seq 1 "$tries"); do
    if grep -Eq "$pattern" "$file" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

fail=0

# --- Part 1: Non-operation server + 2 headless clients with --traffic-density medium ---
srv1_log="$tmpdir/traffic-srv1.log"
cli1_log="$tmpdir/traffic-cli1.log"
cli2_log="$tmpdir/traffic-cli2.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 \
  --traffic-density medium "${globe_args[@]}" \
  >"$srv1_log" 2>&1 &
srv1_pid=$!
pids+=("$srv1_pid")

if ! wait_for_log "$srv1_log" "\[online-traffic\] seeded op=theatre-ambient" 120; then
  echo "Part 1 traffic server did not seed TrafficWorld:" >&2
  cat "$srv1_log" >&2
  exit 1
fi

seeded1="$(grep -Eo "\[online-traffic\] seeded .* actors=[0-9]+" "$srv1_log" | head -1 | sed 's/.*actors=//')"
if [ "${seeded1:-0}" -lt 200 ]; then
  echo "Part 1 seeded too few traffic actors (${seeded1:-0} < 200):" >&2
  cat "$srv1_log" >&2
  fail=1
fi

timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign TrafficOne --net-test 10 --headless-client \
  >"$cli1_log" 2>&1 &
cli1_pid=$!
pids+=("$cli1_pid")

timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign TrafficTwo --aircraft bf109-g6 --net-test 10 --headless-client \
  >"$cli2_log" 2>&1 &
cli2_pid=$!
pids+=("$cli2_pid")

wait "$cli1_pid" || true
wait "$cli2_pid" || true
sleep 1

for clog in "$cli1_log" "$cli2_log"; do
  if ! grep -q "welcome=True" "$clog" || ! grep -Eq "snapshots=[1-9][0-9]+" "$clog"; then
    echo "Part 1 client failed to connect/receive snapshots ($clog):" >&2
    cat "$clog" >&2
    tail -30 "$srv1_log" >&2
    fail=1
  fi
done

if ! grep -q "Player 1 left" "$srv1_log" || ! grep -q "Player 2 left" "$srv1_log"; then
  echo "Part 1 clients did not disconnect cleanly:" >&2
  tail -40 "$srv1_log" >&2
  fail=1
fi

python3 - "$srv1_log" "$cli1_log" "$cli2_log" <<'PY' || fail=1
import re, sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
lines = [l for l in text.splitlines() if "[online-traffic] actors=" in l]
if not lines:
    print("FAIL: no [online-traffic] runtime telemetry lines in Part 1 log", file=sys.stderr)
    sys.exit(1)

max_known = 0
max_acks = 0
max_peak = 0.0
steady_rates = []
for idx, line in enumerate(lines):
    m = re.search(r"actors=(\d+).*alive=(\d+).*knownMax=(\d+).*ch3Bps=(\d+).*peakPeerBps=(\d+).*acks=(\d+)", line)
    if not m:
        continue
    known, ch3_bps, peak_bps, acks = int(m.group(3)), float(m.group(4)), float(m.group(5)), int(m.group(6))
    max_known = max(max_known, known)
    max_acks = max(max_acks, acks)
    max_peak = max(max_peak, peak_bps)
    if idx >= 1:
        steady_rates.append(ch3_bps)

if max_known <= 0:
    print(f"FAIL: Part 1 peer never received known TrafficWorld actors (knownMax={max_known})", file=sys.stderr)
    sys.exit(1)
if max_acks <= 0:
    print(f"FAIL: Part 1 server never processed TypeEntityAck (38) (acks={max_acks})", file=sys.stderr)
    sys.exit(1)
if max_peak > 10240.0:
    print(f"FAIL: Part 1 peak Channel 3 rate exceeded 10 KB/s burst ({max_peak:.0f} B/s)", file=sys.stderr)
    sys.exit(1)
avg_steady = (sum(steady_rates) / len(steady_rates)) if steady_rates else 0.0
if avg_steady > 6144.0:
    print(f"FAIL: Part 1 steady Channel 3 rate exceeded 6 KB/s nominal ({avg_steady:.0f} B/s)", file=sys.stderr)
    sys.exit(1)

cli_actors = []
cli_deltas = []
for idx, path in enumerate(sys.argv[2:], start=1):
    ctext = open(path, encoding="utf-8", errors="replace").read()
    matches = re.findall(
        r"\[online-traffic\] actors=(\d+) road=(\d+) rail=(\d+) sea=(\d+) air=(\d+) events=(\d+) deltas=(\d+)",
        ctext,
    )
    if not matches:
        print(f"FAIL: Part 1 client {idx} logged no [online-traffic] Channel 3 proxy summary ({path})", file=sys.stderr)
        sys.exit(1)
    max_c_actors = max(int(m[0]) for m in matches)
    max_c_deltas = max(int(m[6]) for m in matches)
    if max_c_actors <= 0:
        print(f"FAIL: Part 1 client {idx} received 0 Channel 3 traffic proxies", file=sys.stderr)
        sys.exit(1)
    cli_actors.append(max_c_actors)
    cli_deltas.append(max_c_deltas)

print(
    f"Part 1 TrafficWorld OK: knownMax={max_known} acks={max_acks} steadyBps={avg_steady:.0f} peakBps={max_peak:.0f} "
    f"clientProxies={cli_actors[0]}/{cli_actors[1]} clientDeltas={cli_deltas[0]}/{cli_deltas[1]}"
)
PY

kill "$srv1_pid" 2>/dev/null || true
wait "$srv1_pid" 2>/dev/null || true

# --- Part 2: Operation-scoped TrafficWorld (--operation normandy-breakout-1944) ---
srv2_log="$tmpdir/traffic-srv2.log"
cli3_log="$tmpdir/traffic-cli3.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$op_port" --discovery-port 0 \
  --operation normandy-breakout-1944 --traffic-density medium "${globe_args[@]}" \
  >"$srv2_log" 2>&1 &
srv2_pid=$!
pids+=("$srv2_pid")

if ! wait_for_log "$srv2_log" "\[online-traffic\] seeded op=normandy-breakout-1944" 120; then
  echo "Part 2 operation server did not seed TrafficWorld:" >&2
  cat "$srv2_log" >&2
  exit 1
fi

if ! wait_for_log "$srv2_log" "\[online-task\] convoy_spawned" 60; then
  echo "Part 2 operation server did not spawn task convoys:" >&2
  cat "$srv2_log" >&2
  fail=1
fi

timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$op_port" "${globe_args[@]}" \
  --callsign ConvoyScout \
  --online-sortie "allies|alg-a1-saint-pierre-du-mont|runway|spitfire-mk9||0.75" \
  --net-test 10 --headless-client \
  >"$cli3_log" 2>&1 || true

if ! grep -q "welcome=True" "$cli3_log"; then
  echo "Part 2 operation client did not spawn:" >&2
  cat "$cli3_log" >&2
  tail -30 "$srv2_log" >&2
  fail=1
fi

python3 - "$srv2_log" "$cli3_log" <<'PY' || fail=1
import re, sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
lines = [l for l in text.splitlines() if "[online-traffic] actors=" in l]
if not lines:
    print("FAIL: no [online-traffic] runtime telemetry lines in Part 2 log", file=sys.stderr)
    sys.exit(1)

max_known = 0
max_convoys = 0
max_acks = 0
max_peak = 0.0
for line in lines:
    m = re.search(r"convoys=(\d+).*knownMax=(\d+).*ch3Bps=(\d+).*peakPeerBps=(\d+).*acks=(\d+)", line)
    if not m:
        continue
    max_convoys = max(max_convoys, int(m.group(1)))
    max_known = max(max_known, int(m.group(2)))
    max_peak = max(max_peak, float(m.group(4)))
    max_acks = max(max_acks, int(m.group(5)))

if max_convoys < 2:
    print(f"FAIL: Part 2 expected >= 2 task convoys, got {max_convoys}", file=sys.stderr)
    sys.exit(1)
if max_known <= 0 or max_acks <= 0:
    print(f"FAIL: Part 2 Channel 3 sync incomplete (knownMax={max_known}, acks={max_acks})", file=sys.stderr)
    sys.exit(1)
if max_peak > 10240.0:
    print(f"FAIL: Part 2 peak Channel 3 rate exceeded 10 KB/s burst ({max_peak:.0f} B/s)", file=sys.stderr)
    sys.exit(1)

ctext = open(sys.argv[2], encoding="utf-8", errors="replace").read()
cmatches = re.findall(
    r"\[online-traffic\] actors=(\d+) road=(\d+) rail=(\d+) sea=(\d+) air=(\d+) events=(\d+) deltas=(\d+)",
    ctext,
)
if not cmatches:
    print("FAIL: Part 2 operation client logged no [online-traffic] Channel 3 proxy summary", file=sys.stderr)
    sys.exit(1)
c_actors = max(int(m[0]) for m in cmatches)
c_deltas = max(int(m[6]) for m in cmatches)
if c_actors <= 0:
    print("FAIL: Part 2 operation client received 0 Channel 3 traffic proxies", file=sys.stderr)
    sys.exit(1)

print(
    f"Part 2 Operation TrafficWorld OK: convoys={max_convoys} knownMax={max_known} acks={max_acks} "
    f"peakBps={max_peak:.0f} clientProxies={c_actors} clientDeltas={c_deltas}"
)
PY

if [ "$fail" -ne 0 ]; then
  exit 1
fi

mode_label="flat"
[ "${#globe_args[@]}" -gt 0 ] && mode_label="globe"
echo "online traffic test passed ($mode_label: ambient seeded=$seeded1, 2-client Ch3 sync+acks <=6/10 KB/s, operation convoys verified)"
