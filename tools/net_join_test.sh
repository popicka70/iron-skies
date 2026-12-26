#!/usr/bin/env bash
# Launcher Join test: the Join screen must enter a flat and a globe server, both with a
# password, and report a server that does not answer. The globe part needs the Europe
# geodetic terrain. Requires Godot 4.7.2 .NET on PATH as `godot`.
#
# Usage: ./tools/net_join_test.sh [port]      (uses port .. port+2)
# IRON_SKIES_SERVER_BIN=<path> tests against an exported server, such as a release.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_join_test

port="${1:-7841}"
logs="$(mktemp -d)"
pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
  rm -rf "$logs"
}
trap cleanup EXIT

server() {  # <log> <port> [args...]
  local log="$1" p="$2"; shift 2
  local cmd=(godot --headless --path game scenes/Multiplayer.tscn)
  [ -z "${IRON_SKIES_SERVER_BIN:-}" ] || cmd=("$IRON_SKIES_SERVER_BIN" --headless)
  stdbuf -oL "${cmd[@]}" -- --server --port "$p" --discovery-port 0 --password secret "$@" >"$log" 2>&1 &
  pids+=($!)
  for _ in $(seq 1 90); do
    grep -q "server listening" "$log" && return 0
    sleep 1
  done
  echo "server on $p did not start:" >&2; cat "$log" >&2; exit 1
}

join() {  # <log> <port>
  timeout 120 stdbuf -oL godot --headless --path game -- --join 127.0.0.1 --port "$2" \
    --password secret --net-test 6 --headless-client >"$1" 2>&1 || true
}

fail=0
check() {  # <log> <mode>
  if ! grep -q "\[join\] .* mode=$2" "$1" || ! grep -q "welcome=True" "$1"; then
    echo "Join did not enter the $2 server:" >&2; tail -30 "$1" >&2; fail=1
  fi
}

server "$logs/flat-server.log" "$port"
join "$logs/flat.log" "$port"
check "$logs/flat.log" Flat

if [ -f game/assets/terrain/europe-geodetic-1944/catalog.json ]; then
  server "$logs/globe-server.log" "$((port + 1))" --globe
  join "$logs/globe.log" "$((port + 1))"
  check "$logs/globe.log" Globe
  # The query itself must not create a player.
  if [ "$(grep -c "Player .* joined" "$logs/globe-server.log")" -ne 1 ]; then
    echo "expected exactly one player on the globe server:" >&2
    tail -20 "$logs/globe-server.log" >&2; fail=1
  fi
else
  echo "globe part skipped: europe-geodetic-1944 is not installed"
fi

timeout 15 stdbuf -oL godot --headless --path game -- --join 127.0.0.1 --port "$((port + 2))" \
  --headless-client >"$logs/none.log" 2>&1 || true
if ! grep -q "\[join\] .* mode=NoAnswer" "$logs/none.log"; then
  echo "a dead port was not reported:" >&2; tail -20 "$logs/none.log" >&2; fail=1
fi

[ "$fail" -eq 0 ] || exit 1
echo "launcher join test passed"
