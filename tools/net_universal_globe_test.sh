#!/usr/bin/env bash
# Headless multi-AO Universal Globe multiplayer test (ADR-0076, Spec 0193):
#   1. Dedicated --theatre earth-globe --universal-globe --universal-globe-net-test server
#      (with a password set to prove version-0 ServerModeProbe executes BEFORE password/auth!).
#   2. Mismatch client without --globe is refused cleanly.
#   3. Password-free version-0 ServerModeProbe client probe returns GlobeUniversal (reason=13).
#   4. Client 1 spawns at London (51.50°N, -0.12°E) -> europe-1944 zone active.
#   5. Client 2 spawns at Guadalcanal (-9.43°S, 160.05°E) -> BOTH europe-1944 AND solomons-1942
#      zones concurrently active, > 10,000 km separation, zero NaN, zero exceptions, zero UTM calls!
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_universal_globe_test

port="${1:-7841}"
test_pass="probe-check-pw"
server_log="$(mktemp)"
mismatch_log="$(mktemp)"
probe_log="$(mktemp)"
client1_log="$(mktemp)"
client2_log="$(mktemp)"
pids=()

cleanup() {
  for pid in "${pids[@]}"; do
    kill "$pid" 2>/dev/null || true
  done
  for pid in "${pids[@]}"; do
    wait "$pid" 2>/dev/null || true
  done
  rm -f "$server_log" "$mismatch_log" "$probe_log" "$client1_log" "$client2_log"
}
trap cleanup EXIT

stdbuf -oL -eL godot --headless --path game scenes/Multiplayer.tscn -- \
  --theatre earth-globe --universal-globe --universal-globe-net-test \
  --port "$port" --password "$test_pass" --server >"$server_log" 2>&1 &
pids+=("$!")

for _ in $(seq 1 60); do
  if grep -q "server listening" "$server_log"; then
    break
  fi
  if ! kill -0 "${pids[0]}" 2>/dev/null; then
    break
  fi
  sleep 0.5
done

if ! grep -q "server listening" "$server_log"; then
  echo "universal globe server did not start:" >&2
  cat "$server_log" >&2
  exit 1
fi

# 1. Version-0 ServerModeProbe via Launcher --join (NO password!) must resolve GlobeUniversal BEFORE auth.
timeout 20s stdbuf -oL -eL godot --headless --path game scenes/Launcher.tscn -- \
  --join 127.0.0.1 --port "$port" >"$probe_log" 2>&1 || true
if ! grep -q "mode=GlobeUniversal" "$probe_log"; then
  echo "ServerModeProbe failed to return mode=GlobeUniversal prior to password check:" >&2
  cat "$probe_log" >&2
  cat "$server_log" >&2
  exit 1
fi
echo "probe ok: mode=GlobeUniversal (before password check)"

# 2. Client connecting without --globe must be refused with RequiresGlobe.
timeout 20s stdbuf -oL -eL godot --headless --path game scenes/Multiplayer.tscn -- \
  --port "$port" --connect 127.0.0.1 --password "$test_pass" \
  --headless-client --net-test 2 >"$mismatch_log" 2>&1 || true
if ! grep -qF "server requires --globe" "$mismatch_log" || ! grep -q "welcome=False" "$mismatch_log"; then
  echo "flat mismatch client was not refused cleanly:" >&2
  cat "$mismatch_log" >&2
  exit 1
fi
echo "mismatch ok: flat client refused"

# 3. Client 1 (London, europe-1944) and Client 2 (Guadalcanal, solomons-1942) concurrently.
stdbuf -oL -eL godot --headless --path game scenes/Multiplayer.tscn -- \
  --theatre earth-globe --universal-globe --globe --port "$port" \
  --connect 127.0.0.1 --password "$test_pass" --headless-client \
  --net-test 14 --net-test-controls --aircraft spitfire-mk9 >"$client1_log" 2>&1 &
pids+=("$!")

for _ in $(seq 1 40); do
  if grep -q "\[universal-globe-server\] player=1 joined" "$server_log" || ! kill -0 "${pids[1]}" 2>/dev/null; then
    break
  fi
  sleep 0.5
done

stdbuf -oL -eL godot --headless --path game scenes/Multiplayer.tscn -- \
  --theatre earth-globe --universal-globe --globe --port "$port" \
  --connect 127.0.0.1 --password "$test_pass" --headless-client \
  --net-test 10 --net-test-controls --aircraft p51d-25 >"$client2_log" 2>&1 &
pids+=("$!")

wait "${pids[1]}"
wait "${pids[2]}"
sleep 1

fail=0
for log in "$client1_log" "$client2_log"; do
  if ! grep -q "welcome=True" "$log"; then
    echo "universal globe client failed to join:" >&2
    cat "$log" >&2
    fail=1
  fi
  if ! grep -Eq "snapshots=[1-9][0-9]+" "$log"; then
    echo "universal globe client received too few snapshots:" >&2
    cat "$log" >&2
    fail=1
  fi
  if grep -Eq "Unhandled exception|ArgumentOutOfRangeException|NullReferenceException|InvalidOperationException|NaN" "$log"; then
    echo "exception or NaN in client log:" >&2
    grep -En "Unhandled exception|ArgumentOutOfRangeException|NullReferenceException|InvalidOperationException|NaN" "$log" >&2
    fail=1
  fi
  if ! grep -q "\[universal-globe-client\] welcome .* utmCalls=0" "$log"; then
    echo "client did not confirm zero UTM calls:" >&2
    cat "$log" >&2
    fail=1
  fi
done

if grep -Eq "Unhandled exception|ArgumentOutOfRangeException|NullReferenceException|InvalidOperationException" "$server_log"; then
  echo "exception in universal globe server log:" >&2
  grep -En "Unhandled exception|ArgumentOutOfRangeException|NullReferenceException|InvalidOperationException" "$server_log" >&2
  fail=1
fi

if ! grep -q "\[universal-globe-server\] player=1 joined ao=London" "$server_log"; then
  echo "server did not spawn player 1 at London:" >&2
  cat "$server_log" >&2
  fail=1
fi

if ! grep -q "\[universal-globe-server\] player=2 joined ao=Guadalcanal" "$server_log"; then
  echo "server did not spawn player 2 at Guadalcanal:" >&2
  cat "$server_log" >&2
  fail=1
fi

net_line="$(grep -E '^\[universal-globe-net-server\]' "$server_log" | tail -1 || true)"
if [ -z "$net_line" ]; then
  echo "server never emitted multi-AO [universal-globe-net-server] telemetry:" >&2
  cat "$server_log" >&2
  fail=1
else
  echo "$net_line"
  if ! echo "$net_line" | grep -q "anyNaN=False"; then
    echo "multi-AO telemetry reported NaN!" >&2
    fail=1
  fi
  if ! echo "$net_line" | grep -q "utmCalls=0"; then
    echo "multi-AO server executed UTM calls!" >&2
    fail=1
  fi
  if ! echo "$net_line" | grep -Eq "maxPairKm=1[0-9]{4}\."; then
    echo "expected > 10,000 km separation between London and Guadalcanal:" >&2
    fail=1
  fi
  if ! echo "$net_line" | grep -q "europe-1944" || ! echo "$net_line" | grep -q "solomons-1942"; then
    echo "expected both europe-1944 and solomons-1942 concurrently active:" >&2
    fail=1
  fi
fi

if [ "$fail" -ne 0 ]; then
  exit 1
fi

echo "universal globe multiplayer test passed (GlobeUniversal probe before auth, flat refused, London+Guadalcanal concurrent, >10,000 km, 0 NaN, 0 UTM calls)"
