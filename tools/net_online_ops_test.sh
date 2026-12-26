#!/usr/bin/env bash
# Hermetic headless end-to-end Online Theatre Operations test (ADR-0063 / Spec 0127).
# Verifies:
#   0. Invalid --operation exits cleanly with non-zero status.
#   1. Ready Room join on --operation normandy-breakout-1944 (briefing received, no mid-air spawn).
#   2. Disallowed aircraft and wrong-coalition airfield rejected authoritatively.
#   3. Two simultaneous clients on alg-a1-saint-pierre-du-mont runway receive distinct slots (zero overlap).
#   4. Finite-stock aircraft RTB on ground restores stock (outcome=Rtb, rtb_refund=True) while
#      mid-air FinishSortie on air_gate aborts without refund (outcome=Aborted, rtb_refund=False).
#   5. Legacy --server (no --operation) remains 100% untouched free-flight.
#
# Usage: ./tools/net_online_ops_test.sh [port]   (uses port and port+1)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_online_ops_test

port="${1:-7861}"
legacy_port="$((port + 1))"
tmpdir="$(mktemp -d)"

globe_args=()
if [ -f game/assets/terrain/europe-geodetic-1944/catalog.json ]; then
  globe_args=(--globe)
fi

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do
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

# 0. Invalid --operation fails closed with non-zero exit status.
bad_op_log="$tmpdir/bad-op.log"
set +e
timeout 45 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 --operation nonexistent-operation-id \
  >"$bad_op_log" 2>&1
bad_op_rc=$?
set -e
if [ "$bad_op_rc" -eq 0 ] || grep -q "server listening" "$bad_op_log"; then
  echo "server unexpectedly started with invalid --operation (rc=$bad_op_rc):" >&2
  cat "$bad_op_log" >&2
  exit 1
fi

# Start Theatre Operations server (normandy-breakout-1944).
ops_server_log="$tmpdir/ops-server.log"
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 \
  --operation normandy-breakout-1944 "${globe_args[@]}" \
  >"$ops_server_log" 2>&1 &
ops_server_pid=$!
pids+=("$ops_server_pid")

if ! wait_for_log "$ops_server_log" "\[online-ops\] active op=normandy-breakout-1944" 120; then
  echo "online-ops server did not become active:" >&2
  cat "$ops_server_log" >&2
  exit 1
fi

fail=0

if ! grep -q "\[online-ops\] active op=normandy-breakout-1944 date=1944-06-20 airfields=10 targets=12 tickets=1000/1000" "$ops_server_log"; then
  echo "unexpected [online-ops] active startup line:" >&2
  cat "$ops_server_log" >&2
  fail=1
fi

# 1. Client joins without --online-sortie -> enters Ready Room without spawning.
ready_log="$tmpdir/ready-room.log"
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign ReadyScout --net-test 5 --headless-client \
  >"$ready_log" 2>&1 || true

if ! grep -q "\[online-ops\] peer=.* ready_room callsign=ReadyScout" "$ops_server_log" \
  || ! grep -q "\[online-client\] briefing op=normandy-breakout-1944" "$ready_log" \
  || grep -q "welcome=True" "$ready_log"; then
  echo "Ready Room join check failed:" >&2
  cat "$ready_log" >&2
  tail -30 "$ops_server_log" >&2
  fail=1
fi

# 2a. Disallowed aircraft at Allied forward ALG -> rejected (AircraftNotInPlaneset).
bad_plane_log="$tmpdir/bad-plane.log"
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign BadPlane \
  --online-sortie "allies|alg-a1-saint-pierre-du-mont|runway|bf109-g6||0.8" \
  --net-test 6 --headless-client \
  >"$bad_plane_log" 2>&1 || true

if ! grep -q "\[online-ops\] peer=.* spawn_rejected reason=AircraftNotInPlaneset" "$ops_server_log" \
  || ! grep -q "\[online-client\] sortie_rejected reason=AircraftNotInPlaneset" "$bad_plane_log" \
  || grep -q "welcome=True" "$bad_plane_log"; then
  echo "disallowed aircraft rejection check failed:" >&2
  cat "$bad_plane_log" >&2
  tail -30 "$ops_server_log" >&2
  fail=1
fi

# 2b. Wrong coalition airfield (Allies pilot requesting Axis caen-carpiquet) -> rejected (WrongCoalition).
wrong_af_log="$tmpdir/wrong-af.log"
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign WrongSide \
  --online-sortie "allies|caen-carpiquet|runway|spitfire-mk9||0.8" \
  --net-test 6 --headless-client \
  >"$wrong_af_log" 2>&1 || true

if ! grep -q "\[online-ops\] peer=.* spawn_rejected reason=WrongCoalition" "$ops_server_log" \
  || ! grep -q "\[online-client\] sortie_rejected reason=WrongCoalition" "$wrong_af_log" \
  || grep -q "welcome=True" "$wrong_af_log"; then
  echo "wrong-coalition airfield rejection check failed:" >&2
  cat "$wrong_af_log" >&2
  tail -30 "$ops_server_log" >&2
  fail=1
fi

# 3. Two simultaneous clients spawn at alg-a1-saint-pierre-du-mont runway -> distinct slots (zero overlap).
slot1_log="$tmpdir/slot1.log"
slot2_log="$tmpdir/slot2.log"
timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign SlotLead \
  --online-sortie "allies|alg-a1-saint-pierre-du-mont|runway|spitfire-mk9||0.75" \
  --net-test 12 --headless-client \
  >"$slot1_log" 2>&1 &
slot1_pid=$!
pids+=("$slot1_pid")

if ! wait_for_log "$slot1_log" "\[online-client\] sortie_accepted slot=" 120; then
  echo "SlotLead did not receive sortie_accepted:" >&2
  cat "$slot1_log" >&2
  tail -30 "$ops_server_log" >&2
  fail=1
fi

timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign SlotWing \
  --online-sortie "allies|alg-a1-saint-pierre-du-mont|runway|p47d-25||0.75" \
  --net-test 8 --headless-client \
  >"$slot2_log" 2>&1 &
slot2_pid=$!
pids+=("$slot2_pid")

wait "$slot1_pid" || true
wait "$slot2_pid" || true

slot1="$(grep -Eo "\[online-client\] sortie_accepted slot=[0-9]+" "$slot1_log" | head -1 | sed 's/.*slot=//')"
slot2="$(grep -Eo "\[online-client\] sortie_accepted slot=[0-9]+" "$slot2_log" | head -1 | sed 's/.*slot=//')"
if [ -z "$slot1" ] || [ -z "$slot2" ] || [ "$slot1" = "$slot2" ] \
  || ! grep -q "welcome=True" "$slot1_log" \
  || ! grep -q "welcome=True" "$slot2_log" \
  || ! grep -q "\[online-ops\] peer=.* spawn_accepted af=alg-a1-saint-pierre-du-mont kind=RunwayThreshold slot=$slot1 ac=spitfire-mk9" "$ops_server_log" \
  || ! grep -q "\[online-ops\] peer=.* spawn_accepted af=alg-a1-saint-pierre-du-mont kind=RunwayThreshold slot=$slot2 ac=p47d-25" "$ops_server_log"; then
  echo "two-client runway slot deconfliction failed (slot1=${slot1:-none}, slot2=${slot2:-none}):" >&2
  cat "$slot1_log" >&2
  cat "$slot2_log" >&2
  tail -30 "$ops_server_log" >&2
  fail=1
fi

# 4a. Finite-stock aircraft (p38j) spawns on ground at gb-goodwood-aerodrome & finishes sortie -> Rtb + refund.
rtb_log="$tmpdir/rtb.log"
timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign RtbPilot \
  --online-sortie "allies|gb-goodwood-aerodrome|runway|p38j||0.6" \
  --online-finish-sortie 2 \
  --net-test 10 --headless-client \
  >"$rtb_log" 2>&1 || true

if ! grep -q "\[online-ops\] peer=.* spawn_accepted af=gb-goodwood-aerodrome kind=RunwayThreshold slot=.* ac=p38j" "$ops_server_log" \
  || ! grep -q "\[online-ops\] peer=.* debrief outcome=Rtb rtb_refund=True score=50" "$ops_server_log" \
  || ! grep -q "\[online-client\] debrief outcome=Rtb rtb_refund=True" "$rtb_log"; then
  echo "ground RTB stock-refund check failed:" >&2
  cat "$rtb_log" >&2
  tail -30 "$ops_server_log" >&2
  fail=1
fi

# 4b. Finite-stock aircraft (b17g) spawns mid-air at gb-raf-odiham air_gate & finishes sortie -> Aborted, no refund.
abort_log="$tmpdir/abort.log"
timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign AbortPilot \
  --online-sortie "allies|gb-raf-odiham|air_gate|b17g||0.7" \
  --online-finish-sortie 2 \
  --net-test 10 --headless-client \
  >"$abort_log" 2>&1 || true

if ! grep -q "\[online-ops\] peer=.* spawn_accepted af=gb-raf-odiham kind=AirSpawnGate slot=.* ac=b17g" "$ops_server_log" \
  || ! grep -q "\[online-ops\] peer=.* debrief outcome=Aborted rtb_refund=False score=0" "$ops_server_log" \
  || ! grep -q "\[online-client\] debrief outcome=Aborted rtb_refund=False" "$abort_log"; then
  echo "mid-air air_gate FinishSortie abort check failed:" >&2
  cat "$abort_log" >&2
  tail -30 "$ops_server_log" >&2
  fail=1
fi

# Stop ops server before running legacy regression check.
kill "$ops_server_pid" 2>/dev/null || true
wait "$ops_server_pid" 2>/dev/null || true

# 5. Legacy --server (no --operation) stays 100% untouched free-flight.
legacy_server_log="$tmpdir/legacy-server.log"
legacy_client_log="$tmpdir/legacy-client.log"
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$legacy_port" --discovery-port 0 \
  >"$legacy_server_log" 2>&1 &
legacy_server_pid=$!
pids+=("$legacy_server_pid")

if ! wait_for_log "$legacy_server_log" "server listening" 90; then
  echo "legacy server did not start:" >&2
  cat "$legacy_server_log" >&2
  exit 1
fi

timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$legacy_port" \
  --net-test 5 --headless-client \
  >"$legacy_client_log" 2>&1 || true

if grep -q "\[online-ops\] active" "$legacy_server_log" \
  || ! grep -q "Player 1 joined" "$legacy_server_log" \
  || ! grep -q "welcome=True" "$legacy_client_log"; then
  echo "legacy free-flight regression check failed:" >&2
  cat "$legacy_client_log" >&2
  cat "$legacy_server_log" >&2
  fail=1
fi

if [ "$fail" -ne 0 ]; then
  exit 1
fi

mode_label="flat"
[ "${#globe_args[@]}" -gt 0 ] && mode_label="globe"
echo "online theatre operations test passed ($mode_label: Ready Room, rejects, distinct runway slots $slot1/$slot2, ground RTB refund vs air_gate abort, legacy untouched)"
