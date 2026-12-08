#!/usr/bin/env bash
# Headless admin/whitelist/banlist smoke test:
# one dedicated server (<= 2 concurrent Godot processes total) + scripted clients
# verifying ban rejection, whitelist enforcement, live say/kick/ban/unban/whitelist
# console commands, roster purge, and JSON persistence.
#
# Usage: ./tools/net_admin_test.sh [port]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_admin_test

port="${1:-7803}"
tmpdir="$(mktemp -d)"
server_log="$tmpdir/server.log"
ban_log="$tmpdir/ban.log"
unlisted_log="$tmpdir/unlisted.log"
kick_log="$tmpdir/kick.log"
added_log="$tmpdir/added.log"
dynban_log="$tmpdir/dynban.log"
whitelist_json="$tmpdir/whitelist.json"
banlist_json="$tmpdir/banlist.json"
fifo="$tmpdir/admin.fifo"
server_pid=""
kick_pid=""

cleanup() {
  exec 3>&- 2>/dev/null || true
  if [ -n "$kick_pid" ]; then
    kill "$kick_pid" 2>/dev/null || true
    wait "$kick_pid" 2>/dev/null || true
  fi
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT

cat >"$whitelist_json" <<'EOF'
{
  "enabled": true,
  "entries": ["AceOne", "TempGuest"]
}
EOF

cat >"$banlist_json" <<'EOF'
{
  "bans": [
    { "entry": "BadPilot", "reason": "griefing", "expiresAtUnixSeconds": null }
  ]
}
EOF

mkfifo "$fifo"
godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" \
  --whitelist "$whitelist_json" \
  --banlist "$banlist_json" \
  --require-whitelist \
  --admin-console <"$fifo" >"$server_log" 2>&1 &
server_pid=$!
exec 3>"$fifo"

wait_for_log() {
  local file="$1"
  local pattern="$2"
  local tries="${3:-30}"
  for _ in $(seq 1 "$tries"); do
    if grep -Eq "$pattern" "$file" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

if ! wait_for_log "$server_log" "server listening" 60; then
  echo "server did not start:" >&2
  cat "$server_log" >&2
  exit 1
fi

# 1. Banned callsign rejected before spawn.
godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --callsign BadPilot \
  --net-test 4 --headless-client >"$ban_log" 2>&1

# 2. Unlisted callsign rejected before spawn.
godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --callsign Stranger \
  --net-test 4 --headless-client >"$unlisted_log" 2>&1

# 3. Whitelisted callsign joins, receives say notice, and is kicked live.
godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --callsign AceOne \
  --net-test 8 --headless-client >"$kick_log" 2>&1 &
kick_pid=$!

if ! wait_for_log "$server_log" "Player 1 joined.*callsign='AceOne'" 40; then
  echo "AceOne did not join:" >&2
  cat "$server_log" >&2
  exit 1
fi

printf 'status\n' >&3
if ! wait_for_log "$server_log" "players=1/64" 20; then
  echo "status did not report AceOne:" >&2
  cat "$server_log" >&2
  exit 1
fi

printf 'say "Clear the runway"\n' >&3
if ! wait_for_log "$kick_log" "\[server-notice\] Clear the runway" 20; then
  echo "client did not receive say notice:" >&2
  cat "$kick_log" >&2
  exit 1
fi

printf 'kick AceOne maintenance\n' >&3
if ! wait_for_log "$kick_log" "Kicked from 127\.0\.0\.1:$port" 20; then
  echo "client did not receive kick reason:" >&2
  cat "$kick_log" >&2
  exit 1
fi

wait "$kick_pid" || true
kick_pid=""

printf 'status\n' >&3
if ! wait_for_log "$server_log" "players=0/64" 20; then
  echo "live roster purge after kick failed:" >&2
  cat "$server_log" >&2
  exit 1
fi

# 4. Live whitelist add + ban/unban + atomic JSON persistence.
printf 'whitelist add Stranger\n' >&3
if ! wait_for_log "$server_log" "Added 'Stranger' to whitelist" 20; then
  echo "whitelist add command failed:" >&2
  cat "$server_log" >&2
  exit 1
fi

godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --callsign Stranger \
  --net-test 4 --headless-client >"$added_log" 2>&1

printf 'ban TempGuest testban\n' >&3
if ! wait_for_log "$server_log" "Banned TempGuest" 20; then
  echo "ban command failed:" >&2
  cat "$server_log" >&2
  exit 1
fi

godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" --callsign TempGuest \
  --net-test 4 --headless-client >"$dynban_log" 2>&1

printf 'unban TempGuest\n' >&3
if ! wait_for_log "$server_log" "Unbanned 'TempGuest'" 20; then
  echo "unban command failed:" >&2
  cat "$server_log" >&2
  exit 1
fi

fail=0
if ! grep -q "Banned from 127.0.0.1:$port" "$ban_log" || grep -q "welcome=True" "$ban_log"; then
  echo "banned callsign was not rejected cleanly:" >&2
  cat "$ban_log" >&2
  fail=1
fi
if ! grep -q "Not whitelisted on 127.0.0.1:$port" "$unlisted_log" || grep -q "welcome=True" "$unlisted_log"; then
  echo "unlisted callsign was not rejected cleanly:" >&2
  cat "$unlisted_log" >&2
  fail=1
fi
if ! grep -q "welcome=True" "$kick_log"; then
  echo "whitelisted AceOne did not receive welcome before kick:" >&2
  cat "$kick_log" >&2
  fail=1
fi
if ! grep -q "welcome=True" "$added_log"; then
  echo "dynamically whitelisted Stranger was not accepted:" >&2
  cat "$added_log" >&2
  fail=1
fi
if ! grep -q "Banned from 127.0.0.1:$port" "$dynban_log" || grep -q "welcome=True" "$dynban_log"; then
  echo "dynamically banned TempGuest was not rejected:" >&2
  cat "$dynban_log" >&2
  fail=1
fi
if ! grep -q '"Stranger"' "$whitelist_json"; then
  echo "whitelist.json did not persist Stranger:" >&2
  cat "$whitelist_json" >&2
  fail=1
fi
if grep -q '"TempGuest"' "$banlist_json"; then
  echo "banlist.json still contained TempGuest after unban:" >&2
  cat "$banlist_json" >&2
  fail=1
fi

if [ "$fail" -ne 0 ]; then
  exit 1
fi

echo "admin/whitelist smoke test passed (ban/whitelist reject, live say/kick/purge, JSON persistence)"
