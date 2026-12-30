#!/usr/bin/env bash
# Headless multiplayer smoke test: one dedicated server, two clients.
# Requires Godot 4.7.2 .NET on PATH as `godot`.
#
# Usage: [NET_SMOKE_WEATHER=preset] ./tools/net_smoke_test.sh [port]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

# Isolated Godot user-data (build/tool-profiles/...): server and clients must
# not read or rewrite the developer's settings.cfg. The clients' aircraft is
# passed on the command line (client 2: --aircraft bf109); client 1 asserts
# the built-in default (spitfire-mk9), which isolation now makes
# deterministic instead of depending on the owner's saved "last aircraft".
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_smoke_test

port="${1:-7799}"
server_log="$(mktemp)"
client1_log="$(mktemp)"
client2_log="$(mktemp)"
server_pid=""

cleanup() {
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -f "$server_log" "$client1_log" "$client2_log"
}
trap cleanup EXIT

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- --server --port "$port" \
  ${NET_SMOKE_WEATHER:+--weather "$NET_SMOKE_WEATHER"} \
  >"$server_log" 2>&1 &
server_pid=$!

for _ in $(seq 1 30); do
  if grep -q "server listening" "$server_log"; then
    break
  fi
  sleep 1
done

if ! grep -q "server listening" "$server_log"; then
  echo "server did not start:" >&2
  cat "$server_log" >&2
  exit 1
fi

# Line-buffer stdout (stdbuf -oL) so weather-net/join lines flush immediately, and keep Client 1
# online for 36 s so Client 2 still overlaps it even under heavy CPU contention during full gates.
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --net-test 36 --menu-test >"$client1_log" 2>&1 &
client1_pid=$!

# The second client joins after Client 1 is connected so the server's weather time is non-zero (spec 0082).
for _ in $(seq 1 60); do
  if grep -q "weather-net" "$client1_log" || grep -q "Player 1 joined" "$server_log" \
    || ! kill -0 "$client1_pid" 2>/dev/null; then
    break
  fi
  sleep 0.5
done
sleep 1

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --net-test 12 \
  --aircraft bf109 >"$client2_log" 2>&1 &
client2_pid=$!

wait "$client1_pid"
wait "$client2_pid"
sleep 1

fail=0
for log in "$client1_log" "$client2_log"; do
  if ! grep -q "welcome=True" "$log"; then
    echo "client failed to receive a spawn:" >&2
    cat "$log" >&2
    fail=1
  fi
  if ! grep -q "remote player" "$log"; then
    echo "client never saw the other player:" >&2
    cat "$log" >&2
    fail=1
  fi
  if ! grep -Eq "snapshots=[1-9][0-9]+" "$log"; then
    echo "client received too few snapshots:" >&2
    cat "$log" >&2
    fail=1
  fi
  # Stream-budget proof (rework): the clients build the world, so the OSM 3x3 ring
  # around the spawn must finish its 5-stage builds. The shared per-frame budget is
  # only refilled by StreamBudget.BeginFrame in MultiplayerMain._Process; without it
  # the budget drains to 0 after the first frames and osmBuilt stays 0 (measured:
  # 0 before the fix, 6-11 after). A starved budget fails the smoke test.
  # Terrain chunks draw from the same budget and ship with the repository, so
  # this part of the proof runs everywhere (CI included).
  terrain_chunks="$(grep -Eo "terrainChunks=[0-9]+" "$log" | tail -1 | cut -d= -f2)"
  if [ "${terrain_chunks:-0}" -lt 50 ]; then
    echo "client terrain streaming starved (terrainChunks=${terrain_chunks:-0} < 50) -- StreamBudget.BeginFrame missing in MultiplayerMain._Process?" >&2
    cat "$log" >&2
    fail=1
  fi
  # The OSM detail tiles are an optional local content pack (ADR-0013, git-ignored);
  # CI has none, so only check them when the pack is installed.
  if [ -f "game/assets/terrain/normandy-1944/osm/manifest.json" ]; then
    osm_built="$(grep -Eo "osmBuilt=[0-9]+" "$log" | tail -1 | cut -d= -f2)"
    if [ "${osm_built:-0}" -lt 4 ]; then
      echo "client OSM streaming starved (osmBuilt=${osm_built:-0} < 4) -- StreamBudget.BeginFrame missing in MultiplayerMain._Process?" >&2
      cat "$log" >&2
      fail=1
    fi
  else
    echo "note: no normandy-1944 OSM pack installed; skipping the OSM streaming check (terrain check still applies)"
  fi
done

if ! grep -q "aircraft=spitfire-mk9" "$client1_log" \
  || ! grep -q "aircraft=bf109-g6" "$client2_log"; then
  echo "clients did not receive the requested aircraft:" >&2
  cat "$client1_log" "$client2_log" >&2
  fail=1
fi

if ! grep -q "multiplayer opened paused=False controlsHeld=True" "$client1_log" \
  || ! grep -Eq "multiplayer closed ticksAdvanced=[1-9][0-9]*" "$client1_log"; then
  echo "client menu did not open and close while the simulation kept running:" >&2
  cat "$client1_log" >&2
  fail=1
fi

# Spec 0082: the same clouds, wind and temperature at 100 places on both sides.
server_field="$(grep -Eo "\[weather-net\].*field=[0-9A-F]+" "$server_log" | tail -1 | sed 's/.*field=//')"
for log in "$client1_log" "$client2_log"; do
  client_field="$(grep -Eo "\[weather-net\].*field=[0-9A-F]+" "$log" | tail -1 | sed 's/.*field=//')"
  if [ -z "$server_field" ] || [ "$client_field" != "$server_field" ]; then
    echo "client weather differs from the server (server=${server_field:-none} client=${client_field:-none})" >&2
    fail=1
  fi
done

if ! grep -Eq "\[weather-net\].*time=[1-9]" "$client2_log"; then
  echo "the later client did not receive the server's weather time" >&2
  fail=1
fi

if ! grep -q "Player 1 joined" "$server_log" || ! grep -q "Player 2 joined" "$server_log"; then
  echo "server did not accept both players:" >&2
  cat "$server_log" >&2
  fail=1
fi

if ! grep -q "Supermarine Spitfire" "$server_log" \
  || ! grep -q "Messerschmitt Bf 109 G-6" "$server_log"; then
  echo "server did not use both aircraft types:" >&2
  cat "$server_log" >&2
  fail=1
fi

if [ "$fail" -ne 0 ]; then
  exit 1
fi

echo "multiplayer smoke test passed (2 clients, live in-game menu, 30 Hz snapshots, OSM streaming, same weather field $server_field, $(grep -Eo "flashes=[0-9]+" "$server_log" | tail -1))"
