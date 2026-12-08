#!/usr/bin/env bash
# End-to-end M4 world & session persistence verification script.
# Launches headless multiplayer server + client against an isolated --session-db,
# verifies weather, celestial time-of-day, destruction state, placed items,
# airfields, and sorties survive cold restart, exports/verifies world.sqlite,
# and tests verified backup -> wipe -> restore round-trip.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile session_persistence_test

workdir="$(mktemp -d /tmp/iron-skies-session-e2e.XXXXXX)"
session_db="$workdir/session-db"
backup_dir="$workdir/backup-db"
sp_db="$workdir/sp-session-db"

pids=()
cleanup() {
  for pid in "${pids[@]}"; do
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
  rm -rf "$workdir"
}
trap cleanup EXIT

pick_free_port() {
  python3 -c 'import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()'
}

wait_for_server() {
  local log="$1"
  local pid="$2"
  for _ in $(seq 1 60); do
    if grep -q "server listening" "$log"; then
      return 0
    fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.5
  done
  echo "Server did not start cleanly:" >&2
  cat "$log" >&2
  return 1
}

port1="$(pick_free_port)"
srv1_log="$workdir/srv1.log"
cli1_log="$workdir/cli1.log"

echo "[1/5] Starting Run 1 (seed weather=stormy, time-of-day=18.5, smoke mutations)..."
timeout 45s godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port1" --session-db "$session_db" --session-id e2e-normandy \
  --weather stormy --time-of-day 18.5 --month-day 172 \
  --session-smoke-mutate --quit-after 10 >"$srv1_log" 2>&1 &
srv1_pid=$!
pids+=("$srv1_pid")
wait_for_server "$srv1_log" "$srv1_pid"

timeout 30s godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port1" --headless-client --net-test 5 >"$cli1_log" 2>&1
wait "$srv1_pid"

if ! grep -q "welcome=True" "$cli1_log"; then
  echo "Run 1 client did not connect:" >&2
  cat "$cli1_log" >&2
  exit 1
fi

if ! grep -q "\[session-db\] saved" "$srv1_log"; then
  echo "Run 1 did not flush session DB:" >&2
  cat "$srv1_log" >&2
  exit 1
fi

run1_dest_hash="$(grep -Eo 'destructionHash=[0-9A-F]{16}' "$srv1_log" | tail -1 | cut -d= -f2)"
run1_wire_hash="$(grep -Eo 'wireHash=[0-9A-F]{16}' "$srv1_log" | tail -1 | cut -d= -f2)"
echo "Run 1 saved: destructionHash=$run1_dest_hash wireHash=$run1_wire_hash"

port2="$(pick_free_port)"
srv2_log="$workdir/srv2.log"
cli2_log="$workdir/cli2.log"

echo "[2/5] Cold restart Run 2 (no --weather / --time-of-day / --session-smoke-mutate)..."
timeout 45s godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port2" --session-db "$session_db" --quit-after 10 >"$srv2_log" 2>&1 &
srv2_pid=$!
pids+=("$srv2_pid")
wait_for_server "$srv2_log" "$srv2_pid"

timeout 30s godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port2" --headless-client --net-test 5 >"$cli2_log" 2>&1
wait "$srv2_pid"

if ! grep -q "restored weather preset=stormy" "$srv2_log"; then
  echo "Run 2 did not restore weather preset=stormy:" >&2
  cat "$srv2_log" >&2
  exit 1
fi
if ! grep -q "restored timeOfDay=18.5" "$srv2_log"; then
  echo "Run 2 did not restore timeOfDay:" >&2
  cat "$srv2_log" >&2
  exit 1
fi
if ! grep -q "\[mp\] weather-map: stormy" "$cli2_log"; then
  echo "Run 2 client did not receive stormy weather-map:" >&2
  cat "$cli2_log" >&2
  exit 1
fi
if ! grep -q "\[mp\] session-time: hasTime=True utc=18.5" "$cli2_log"; then
  echo "Run 2 client did not receive restored session-time:" >&2
  cat "$cli2_log" >&2
  exit 1
fi

run2_dest_hash="$(grep -Eo 'destructionHash=[0-9A-F]{16}' "$srv2_log" | tail -1 | cut -d= -f2)"
run2_wire_hash="$(grep -Eo 'wireHash=[0-9A-F]{16}' "$srv2_log" | tail -1 | cut -d= -f2)"
if [ "$run1_dest_hash" != "$run2_dest_hash" ] || [ "$run1_wire_hash" != "$run2_wire_hash" ]; then
  echo "Destruction hash mismatch across cold restart: run1=($run1_dest_hash,$run1_wire_hash) run2=($run2_dest_hash,$run2_wire_hash)" >&2
  exit 1
fi

echo "[3/5] Verifying CAS/WAL & exporting world.sqlite via tools/session_db.py..."
python3 tools/session_db.py verify "$session_db"
python3 tools/session_db.py export-sqlite "$session_db"
python3 - "$session_db/world.sqlite" <<'PY'
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
cur = conn.cursor()
assert cur.execute("SELECT COUNT(*) FROM destroyed_buildings").fetchone()[0] >= 1
assert cur.execute("SELECT COUNT(*) FROM destroyed_landmarks").fetchone()[0] >= 1
assert cur.execute("SELECT COUNT(*) FROM placed_items").fetchone()[0] >= 1
assert cur.execute("SELECT COUNT(*) FROM airfield_state").fetchone()[0] >= 1
assert cur.execute("SELECT COUNT(*) FROM sorties").fetchone()[0] >= 1
assert cur.execute("SELECT COUNT(*) FROM cas_chunks").fetchone()[0] >= 2
conn.close()
PY

echo "[4/5] Testing backup -> wipe -> restore round-trip..."
python3 tools/session_db.py backup "$session_db" "$backup_dir"
rm -rf "$session_db"
python3 tools/session_db.py restore "$backup_dir" "$session_db"
python3 tools/session_db.py verify "$session_db"

port3="$(pick_free_port)"
srv3_log="$workdir/srv3.log"
timeout 45s godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port3" --session-db "$session_db" --quit-after 1.5 >"$srv3_log" 2>&1
run3_dest_hash="$(grep -Eo 'destructionHash=[0-9A-F]{16}' "$srv3_log" | tail -1 | cut -d= -f2)"
if [ "$run1_dest_hash" != "$run3_dest_hash" ]; then
  echo "Restored backup destructionHash mismatch: $run1_dest_hash != $run3_dest_hash" >&2
  cat "$srv3_log" >&2
  exit 1
fi

echo "[5/5] Verifying single-player Main.tscn --session-db weather & time-of-day persistence..."
sp1_log="$workdir/sp1.log"
sp2_log="$workdir/sp2.log"
timeout 45s godot --headless --path game scenes/Main.tscn -- \
  --session-db "$sp_db" --weather stormy --time-of-day 18.5 --month-day 172 --quit-after 1 >"$sp1_log" 2>&1
timeout 45s godot --headless --path game scenes/Main.tscn -- \
  --session-db "$sp_db" --quit-after 1 >"$sp2_log" 2>&1

if ! grep -q "restored weather preset=stormy" "$sp2_log" || ! grep -q "restored timeOfDay=18.5" "$sp2_log"; then
  echo "Single-player cold restart did not restore weather/timeOfDay:" >&2
  cat "$sp2_log" >&2
  exit 1
fi

echo "PASS: session_persistence_test.sh succeeded (destructionHash=$run3_dest_hash, wireHash=$run2_wire_hash)"
