#!/usr/bin/env bash
# Headless multiplayer destructible-buildings sync & 64-client stress test (spec 0022 Phases 3 & 6):
#   1. Dedicated server + compat version hard-reject & source-pin mismatch warning checks.
#   2. Client A drops a real 500 lb bomb onto downtown Caen cell (0, -3) -> Client B nearby
#      receives the matching cell revision, razed mask & wire hash within 500 ms.
#   3. Client C joins late outside the 8 km L0/L1 ring (receives L2 block summary first),
#      flies into the cell, and receives the full cell state + razed mask matching the server.
#   4. Verifies per-client destruction traffic <= 8 KB/s burst / 4 KB/s sustained AND total
#      server outbound <= 32 KB/s/client + tick time within 30 Hz budget.
#   5. Runs the 64-client concurrent raid + late-joiner soak/stress test verifying combined
#      flight + destruction traffic <= 32 KB/s/client and <= 1.0 ms destruction tick budget.
#
# Usage: ./tools/net_destruction_test.sh [port] [--clients N] [--skip-dotnet]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_destruction_test

if [ ! -f "game/assets/terrain/normandy-1944/structures/manifest.json" ]; then
  echo "error: normandy-1944 structure bundle is required for net_destruction_test.sh" >&2
  exit 2
fi

port="7807"
extra_clients=0
skip_dotnet=0
if [ $# -ge 1 ] && [[ "$1" != --* ]]; then
  port="$1"
  shift
fi
while [ $# -gt 0 ]; do
  case "$1" in
    --clients) extra_clients="${2:-0}"; shift 2 ;;
    --skip-dotnet) skip_dotnet=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

workdir="$(mktemp -d)"
server_log="$workdir/server.log"
client_badver_log="$workdir/client_badver.log"
client_mismatch_log="$workdir/client_mismatch.log"
client_a_log="$workdir/client_a.log"
client_b_log="$workdir/client_b.log"
client_c_log="$workdir/client_c.log"

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  for pid in "${pids[@]:-}"; do
    wait "$pid" 2>/dev/null || true
  done
  rm -rf "$workdir"
}
trap cleanup EXIT

godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --theatre normandy-1944 \
  --loadout 1x500lb --destruction-net-test --destruction-cap 3 \
  >"$server_log" 2>&1 &
pids+=("$!")

for _ in $(seq 1 60); do
  if grep -q "server listening" "$server_log"; then
    break
  fi
  kill -0 "${pids[0]}" 2>/dev/null || break
  sleep 0.5
done

if ! grep -q "server listening" "$server_log"; then
  echo "server did not start:" >&2
  cat "$server_log" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# 1. Compatibility handshake checks (version hard reject + fingerprint warning)
# ---------------------------------------------------------------------------
timeout 20s godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --theatre normandy-1944 \
  --headless-client --net-test 3 --destruction-net-test \
  --destruction-compat-version 99 >"$client_badver_log" 2>&1 || true

if ! grep -q "Incompatible destruction protocol version" "$client_badver_log" \
  && ! grep -q "incompatible destruction protocol version" "$server_log"; then
  echo "compat version mismatch was not rejected:" >&2
  cat "$client_badver_log" >&2
  cat "$server_log" >&2
  exit 1
fi

timeout 20s godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --theatre normandy-1944 \
  --headless-client --net-test 3 --destruction-net-test \
  --destruction-fingerprint 00000000DEADBEEF >"$client_mismatch_log" 2>&1

if ! grep -q "welcome=True" "$client_mismatch_log" \
  || ! grep -q "compatWarning=True" "$client_mismatch_log"; then
  echo "compat fingerprint mismatch did not warn and continue:" >&2
  cat "$client_mismatch_log" >&2
  exit 1
fi

# Wait briefly so the probe peer disconnects cleanly and player slots 1..3 are free.
sleep 1

# ---------------------------------------------------------------------------
# 2. Live 2-client bombing (Client A bomber, Client B nearby Tier 0 observer)
# ---------------------------------------------------------------------------
timeout 45s godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --theatre normandy-1944 \
  --headless-client --net-test 22 --aircraft spitfire-mk14 --loadout 1x500lb \
  --destruction-net-test --destruction-net-bomb >"$client_a_log" 2>&1 &
client_a_pid=$!
pids+=("$client_a_pid")

# Small stagger so Client A gets player 1 (bomber) and Client B gets player 2 (observer).
sleep 0.6
timeout 45s godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --theatre normandy-1944 \
  --headless-client --net-test 22 --aircraft bf109 \
  --destruction-net-test >"$client_b_log" 2>&1 &
client_b_pid=$!
pids+=("$client_b_pid")

# Wait for Client A's real bomb to detonate on the server.
detonated=0
for _ in $(seq 1 120); do
  if grep -q "\[destruction-server\] detonation" "$server_log"; then
    detonated=1
    break
  fi
  sleep 0.25
done

if [ "$detonated" -ne 1 ]; then
  echo "server never recorded a detonation from Client A's bomb:" >&2
  cat "$server_log" >&2
  cat "$client_a_log" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# 3. Late-joiner Client C (joins after detonation outside 8 km, flies into cell)
# ---------------------------------------------------------------------------
sleep 0.5
timeout 35s godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --theatre normandy-1944 \
  --headless-client --net-test 12 --aircraft spitfire-mk9 \
  --destruction-net-test >"$client_c_log" 2>&1 &
client_c_pid=$!
pids+=("$client_c_pid")

extra_pids=()
if [ "$extra_clients" -gt 3 ]; then
  extra_count=$((extra_clients - 3))
  for i in $(seq 1 "$extra_count"); do
    ac="bf109"
    if [ $((i % 2)) -eq 0 ]; then
      ac="spitfire-mk9"
    fi
    timeout 35s godot --headless --path game scenes/Multiplayer.tscn -- \
      --connect 127.0.0.1 --port "$port" --theatre normandy-1944 \
      --headless-client --net-test 12 --aircraft "$ac" \
      --destruction-net-test >"$workdir/extra-$i.log" 2>&1 &
    extra_pids+=("$!")
    pids+=("${extra_pids[-1]}")
  done
fi

wait "$client_a_pid"
wait "$client_b_pid"
wait "$client_c_pid"
if [ "${#extra_pids[@]}" -gt 0 ]; then
  for pid in "${extra_pids[@]}"; do
    wait "$pid" || true
  done
fi

# ---------------------------------------------------------------------------
# 4. Verify all assertions
# ---------------------------------------------------------------------------
python3 - "$server_log" "$client_a_log" "$client_b_log" "$client_c_log" <<'PY'
import re, sys

srv_path, a_path, b_path, c_path = sys.argv[1:5]
srv = open(srv_path).read()
a_log = open(a_path).read()
b_log = open(b_path).read()
c_log = open(c_path).read()

def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    print("--- server.log ---", file=sys.stderr)
    print(srv, file=sys.stderr)
    print("--- client_a.log ---", file=sys.stderr)
    print(a_log, file=sys.stderr)
    print("--- client_b.log ---", file=sys.stderr)
    print(b_log, file=sys.stderr)
    print("--- client_c.log ---", file=sys.stderr)
    print(c_log, file=sys.stderr)
    sys.exit(1)

det_matches = re.findall(
    r"\[destruction-server\] detonation player=(\d+) cell=\((-?\d+),(-?\d+)\) rev=(\d+) tracked=(\d+) razed=(\d+) cellHash=([0-9A-F]+) wireHash=([0-9A-F]+) ms=(\d+)",
    srv,
)
if not det_matches:
    fail("no [destruction-server] detonation line found")

det_player, cx, cy, srv_rev, srv_tracked, srv_razed, srv_cell_hash, srv_wire_hash, srv_ms = det_matches[-1]
cx, cy = int(cx), int(cy)
srv_rev, srv_tracked, srv_razed, srv_ms = int(srv_rev), int(srv_tracked), int(srv_razed), int(srv_ms)

if (cx, cy) != (0, -3):
    fail(f"expected detonation in Caen cell (0,-3), got ({cx},{cy})")
if srv_rev < 1:
    fail(f"expected server cell rev >= 1, got {srv_rev}")
if srv_razed < 1:
    fail(f"expected razed-sector promotion (razed >= 1) under --destruction-cap 3, got {srv_razed}")

def parse_summary(name, text):
    if "welcome=True" not in text:
        fail(f"{name}: missing welcome=True")
    m = re.search(
        r"\[destruction-net-test\] compatReceived=(True|False) compatMatched=(True|False) compatWarning=(True|False) "
        r"packets=(\d+) bytes=(\d+) peakBps=(\d+) avgBps=([0-9.]+) "
        r"deltas=(\d+) fullCells=(\d+) blocks=(\d+) detonations=(\d+) "
        r"activeCells=(\d+) targetCellRev=(\d+) targetTracked=(\d+) targetRazed=(\d+) "
        r"targetCellHash=([0-9A-F]+) wireHash=([0-9A-F]+)",
        text,
    )
    if not m:
        fail(f"{name}: missing [destruction-net-test] summary")
    return {
        "compatReceived": m.group(1) == "True",
        "compatMatched": m.group(2) == "True",
        "compatWarning": m.group(3) == "True",
        "packets": int(m.group(4)),
        "bytes": int(m.group(5)),
        "peakBps": int(m.group(6)),
        "avgBps": float(m.group(7)),
        "deltas": int(m.group(8)),
        "fullCells": int(m.group(9)),
        "blocks": int(m.group(10)),
        "detonations": int(m.group(11)),
        "activeCells": int(m.group(12)),
        "targetCellRev": int(m.group(13)),
        "targetTracked": int(m.group(14)),
        "targetRazed": int(m.group(15)),
        "targetCellHash": m.group(16),
        "wireHash": m.group(17),
    }

sum_a = parse_summary("client_a", a_log)
sum_b = parse_summary("client_b", b_log)
sum_c = parse_summary("client_c", c_log)

# Client B: nearby observer must receive matching rev/razed/hash within 500 ms.
b_cell_events = re.findall(
    r"\[destruction-client\] player=(\d+) cell=\(0,-3\) rev=(\d+) tracked=(\d+) razed=(\d+) cellHash=([0-9A-F]+) ms=(\d+)",
    b_log,
)
if not b_cell_events:
    fail("client_b never logged a sync event for cell (0,-3)")

b_matched = [e for e in b_cell_events if int(e[1]) >= srv_rev and e[4] == srv_cell_hash]
if not b_matched:
    fail(f"client_b never matched server cell rev={srv_rev} hash={srv_cell_hash}; events={b_cell_events}")

b_latency_ms = int(b_matched[0][5]) - srv_ms
if b_latency_ms < 0 or b_latency_ms > 500:
    fail(f"client_b sync latency {b_latency_ms} ms exceeded 500 ms budget")

if sum_b["targetCellRev"] != srv_rev or sum_b["targetRazed"] != srv_razed or sum_b["targetCellHash"] != srv_cell_hash:
    fail(f"client_b final state mismatch: {sum_b} vs server rev={srv_rev} razed={srv_razed} hash={srv_cell_hash}")
if not sum_b["compatMatched"]:
    fail("client_b compat handshake did not match")

# Client C: late joiner flies into cell -> receives full cell + razed mask + matching hash (and L2 block summary).
if sum_c["fullCells"] < 1:
    fail(f"client_c expected fullCells >= 1 on late-join area load, got {sum_c['fullCells']}")
if sum_c["blocks"] < 1:
    fail(f"client_c expected blocks >= 1 (L2 summary before entering 8 km ring), got {sum_c['blocks']}")
if sum_c["targetCellRev"] != srv_rev or sum_c["targetRazed"] != srv_razed or sum_c["targetCellHash"] != srv_cell_hash:
    fail(f"client_c late-join state mismatch: {sum_c} vs server rev={srv_rev} razed={srv_razed} hash={srv_cell_hash}")
if not sum_c["compatMatched"]:
    fail("client_c compat handshake did not match")

# Bandwidth bounds on every client: <= 8 KB/s burst, <= 4 KB/s sustained.
for name, s in [("client_a", sum_a), ("client_b", sum_b), ("client_c", sum_c)]:
    if s["peakBps"] > 8192:
        fail(f"{name}: peakBps={s['peakBps']} exceeded 8192 B/s burst cap")
    if s["avgBps"] > 4096.0:
        fail(f"{name}: avgBps={s['avgBps']:.1f} exceeded 4096 B/s sustained cap")

# Server-wide total outbound (flight + destruction) must stay <= 32 KB/s per client and within 30 Hz tick.
srv_stats = re.findall(
    r"\[server\] players=(\d+) tick=(\d+) outKBps=([0-9.]+) avgTick=([0-9.]+)ms",
    srv,
)
max_srv_per_client_kbps = 0.0
max_srv_tick_ms = 0.0
for p_str, _t, kbps_str, tick_str in srv_stats:
    players = int(p_str)
    if players > 0:
        per_client_kbps = float(kbps_str) / players
        if per_client_kbps > max_srv_per_client_kbps:
            max_srv_per_client_kbps = per_client_kbps
        if per_client_kbps > 32.0:
            fail(f"server total outbound {per_client_kbps:.2f} KB/s/client (players={players}) exceeded 32.0 KB/s cap")
    tick_ms = float(tick_str)
    if tick_ms > max_srv_tick_ms:
        max_srv_tick_ms = tick_ms
    if tick_ms > 33.3:
        fail(f"server avgTick={tick_ms:.2f} ms exceeded 33.3 ms 30 Hz tick budget")

print(
    f"net_destruction_test PASSED: server cell=(0,-3) rev={srv_rev} tracked={srv_tracked} razed={srv_razed} hash={srv_cell_hash} "
    f"(srvMaxOut={max_srv_per_client_kbps:.2f}KB/s/client srvMaxTick={max_srv_tick_ms:.2f}ms); "
    f"client_b sync={b_latency_ms}ms (peak={sum_b['peakBps']}B/s avg={sum_b['avgBps']:.1f}B/s det={sum_b['detonations']}); "
    f"client_c late-join fullCells={sum_c['fullCells']} blocks={sum_c['blocks']} rev={sum_c['targetCellRev']} razed={sum_c['targetRazed']} hash={sum_c['targetCellHash']} (peak={sum_c['peakBps']}B/s avg={sum_c['avgBps']:.1f}B/s); "
    f"compat version reject + fingerprint warn OK."
)
PY

if [ "$extra_clients" -gt 3 ]; then
  extra_count=$((extra_clients - 3))
  welcome_extra=0
  for i in $(seq 1 "$extra_count"); do
    if grep -q "welcome=True" "$workdir/extra-$i.log"; then
      welcome_extra=$((welcome_extra + 1))
    else
      echo "extra client $i failed to welcome" >&2
      tail -n 5 "$workdir/extra-$i.log" >&2 || true
      exit 1
    fi
  done
  echo "live multi-client soak PASSED: extra_welcome=$welcome_extra/$extra_count"
fi

if [ "$skip_dotnet" -eq 0 ]; then
  stress_log="$workdir/stress64.log"
  dotnet test tests/IronSkies.FlightModel.Tests/IronSkies.FlightModel.Tests.csproj \
    --filter "StressSoak_64Clients_ConcurrentRaidAndLateJoiners_Within32KBpsAndTickBudget" \
    --nologo --logger "console;verbosity=detailed" >"$stress_log" 2>&1 || {
      cat "$stress_log" >&2
      exit 1
    }
  grep "\[D6.2 64-client stress\]" "$stress_log" || {
    echo "missing [D6.2 64-client stress] output" >&2
    cat "$stress_log" >&2
    exit 1
  }
fi
