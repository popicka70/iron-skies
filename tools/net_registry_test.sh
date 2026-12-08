#!/usr/bin/env bash
# Offline end-to-end Internet server registry smoke test:
# 1. Starts tools/server_registry.py on an ephemeral localhost port with bearer token & short TTL.
# 2. Starts a headless dedicated server with --registry-url, --public-host, --registry-token, --require-whitelist, --password.
# 3. Verifies GET /api/v1/servers lists the server with matching name/port/maxPlayers/hasPassword/whitelist.
# 4. Runs --scan-servers --registry-url and verifies [INET] [PW] [WL] discovery output.
# 5. Stops the server cleanly (SIGTERM) and verifies graceful unregister removes it immediately.
# 6. Verifies TTL expiry removes stale entries after TTL elapses.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_registry_test

tmpdir="$(mktemp -d)"
port_file="$tmpdir/registry.port"
reg_log="$tmpdir/registry.log"
server_log="$tmpdir/server.log"
scan_log="$tmpdir/scan.log"
whitelist_json="$tmpdir/whitelist.json"
reg_pid=""
server_pid=""

cleanup() {
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  if [ -n "$reg_pid" ]; then
    kill "$reg_pid" 2>/dev/null || true
    wait "$reg_pid" 2>/dev/null || true
  fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT

cat >"$whitelist_json" <<'EOF'
{
  "enabled": true,
  "entries": ["AceOne"]
}
EOF

token="smoke-registry-token"
python3 "$root/tools/server_registry.py" \
  --host 127.0.0.1 \
  --port 0 \
  --ttl 3 \
  --token "$token" \
  --port-file "$port_file" >"$reg_log" 2>&1 &
reg_pid=$!

for _ in $(seq 1 40); do
  if [ -s "$port_file" ]; then
    break
  fi
  sleep 0.25
done

if [ ! -s "$port_file" ]; then
  echo "registry did not start:" >&2
  cat "$reg_log" >&2
  exit 1
fi

reg_port="$(tr -d '[:space:]' <"$port_file")"
reg_url="http://127.0.0.1:$reg_port"

game_port="${1:-$(python3 - <<'PY'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", 0))
print(s.getsockname()[1])
s.close()
PY
)}"

godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$game_port" \
  --discovery-port 0 \
  --name "Registry Smoke Test" \
  --password "secret-pass" \
  --whitelist "$whitelist_json" \
  --require-whitelist \
  --registry-url "$reg_url" \
  --public-host "127.0.0.1" \
  --registry-token "$token" \
  --registry-interval-s 5 >"$server_log" 2>&1 &
server_pid=$!

registered=0
for _ in $(seq 1 60); do
  if grep -q "server listening" "$server_log" && grep -q "\[registry\] registered with" "$server_log"; then
    registered=1
    break
  fi
  sleep 0.5
done

if [ "$registered" -ne 1 ]; then
  echo "dedicated server did not register with registry:" >&2
  cat "$server_log" >&2
  cat "$reg_log" >&2
  exit 1
fi

python3 - "$reg_url" "$game_port" <<'PY'
import json
import sys
import urllib.request

reg_url, game_port = sys.argv[1], int(sys.argv[2])
with urllib.request.urlopen(f"{reg_url}/api/v1/servers", timeout=5) as resp:
    data = json.loads(resp.read().decode("utf-8"))

assert data["protocolVersion"] == 1, data
servers = data["servers"]
assert len(servers) == 1, f"expected 1 server, got {servers}"
entry = servers[0]
assert entry["name"] == "Registry Smoke Test", entry
assert entry["host"] == "127.0.0.1", entry
assert entry["port"] == game_port, entry
assert entry["maxPlayers"] == 64, entry
assert entry["hasPassword"] is True, entry
assert entry["whitelist"] is True, entry
assert entry["theatre"] == "normandy-1944", entry
assert "secret" not in entry, entry
PY

# Verify Launcher CLI --scan-servers queries the registry too.
godot --headless --path game scenes/Launcher.tscn -- \
  --scan-servers --registry-url "$reg_url" >"$scan_log" 2>&1 || true

if ! grep -q "\[INET\] \[PW\] \[WL\] Registry Smoke Test | 127.0.0.1:$game_port" "$scan_log"; then
  echo "--scan-servers did not report registered server:" >&2
  cat "$scan_log" >&2
  exit 1
fi

# Clean stop -> should send DELETE /api/v1/servers/heartbeat immediately.
kill -TERM "$server_pid" 2>/dev/null || true
wait "$server_pid" 2>/dev/null || true
server_pid=""

python3 - "$reg_url" <<'PY'
import json
import sys
import time
import urllib.request

reg_url = sys.argv[1]
for _ in range(10):
    with urllib.request.urlopen(f"{reg_url}/api/v1/servers", timeout=5) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if len(data["servers"]) == 0:
        sys.exit(0)
    time.sleep(0.2)
raise AssertionError(f"server still listed after clean stop: {data}")
PY

# Verify TTL expiry for an ungraceful disconnect (no DELETE).
python3 - "$reg_url" "$token" <<'PY'
import json
import sys
import time
import urllib.request

reg_url, token = sys.argv[1], sys.argv[2]
req = urllib.request.Request(
    f"{reg_url}/api/v1/servers/heartbeat",
    data=json.dumps({"name": "Stale Ghost", "host": "127.0.0.1", "port": 7791}).encode("utf-8"),
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=5) as resp:
    assert resp.status == 200

time.sleep(3.3)
with urllib.request.urlopen(f"{reg_url}/api/v1/servers", timeout=5) as resp:
    data = json.loads(resp.read().decode("utf-8"))
assert len(data["servers"]) == 0, f"expected TTL expiry, got {data}"
PY

echo "net_registry_test passed (register, GET /api/v1/servers, --scan-servers, clean DELETE, TTL expiry)"
