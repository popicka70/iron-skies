#!/usr/bin/env bash
# Multiplayer wreck test (spec 0071): a player killed in the air respawns after 5 s, but the other
# client must keep the wreck until it is on the ground, and the killed client must fly again.
# Requires Godot 4.7.2 .NET on PATH as `godot` and a built game assembly.
#
# Usage: ./tools/net_wreck_test.sh [port] [--globe]
# --globe is unreliable until the globe join timeout in docs/ROADMAP.md is fixed: a client that loads
# the world for more than 5 s is dropped by the server before it plays.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_wreck_test

port="${1:-7811}"
world=()
[ "${2:-}" = "--globe" ] && world=(--globe)
logs="$(mktemp -d)"
server_pid=""

cleanup() {
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -rf "$logs"
}
trap cleanup EXIT

run() { godot --headless --path game scenes/Multiplayer.tscn -- --port "$port" "${world[@]}" "$@"; }

godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" "${world[@]}" --net-wreck-test >"$logs/server" 2>&1 &
server_pid=$!
for _ in $(seq 1 60); do
  grep -q "server listening" "$logs/server" && break
  sleep 1
done

run --connect 127.0.0.1 --net-test 60 --net-test-controls >"$logs/observer" 2>&1 &
observer=$!
for _ in $(seq 1 60); do
  grep -q "Player 1 joined" "$logs/server" && break
  sleep 1
done
run --connect 127.0.0.1 --net-test 50 --net-test-controls --aircraft bf109 >"$logs/victim" 2>&1 &
victim=$!
wait "$observer" || true
wait "$victim" || true

fail=0
expect() {  # <log> <regex> <what>
  if ! grep -Eq "$2" "$logs/$1"; then
    echo "FAIL: $3" >&2
    fail=1
  fi
}
expect server "tail of player 2 detached" "the server never killed player 2"
expect server "Player 2 respawned" "player 2 never respawned"
expect observer "wreck released player=2 agl=[0-9]{3,}" "the observer did not keep a wreck that was still in the air"
expect observer "wreck grounded player=2 agl=-?[0-9]\.[0-9]" "the wreck did not reach the ground"
expect victim "local respawn: player 2" "the killed client did not rebuild its aircraft"
expect victim "\[net-test\] aircraft=bf109-g6 health=[1-9]" "the killed client is not flying after the respawn"
if grep -Eq "Exception|SCRIPT ERROR" "$logs"/*; then
  echo "FAIL: exception in a log" >&2
  fail=1
fi
grep -hE "net-wreck-test|\] wreck|local respawn|respawned|\[crash\]|net-test\] aircraft|Exception" "$logs"/* || true
if [ "$fail" -ne 0 ]; then
  mkdir -p "$root/build/net_wreck_test_failed"
  cp "$logs"/* "$root/build/net_wreck_test_failed/"
  exit 1
fi
echo "multiplayer wreck test passed"
