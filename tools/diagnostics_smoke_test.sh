#!/usr/bin/env bash
# Offline end-to-end verification for M5 diagnostics, PII scrubbing, opt-in update check,
# and multi-second deterministic simulation soak hardening:
#   1. --write-diagnostic-bundle <dir>: writes scrubbed JSON + summary using isolated XDG_DATA_HOME,
#      validates JSON schema and asserts zero PII strings leaked.
#   2. --check-update-url <url>: queries an ephemeral localhost HTTP server for up-to-date,
#      update-available, and invalid manifests; verifies generic User-Agent and CLI output.
#   3. Sim soak test: runs the 10,000-step (41.67 s @ 240 Hz) deterministic AircraftSimulator soak
#      verifying AllocationProbe == 0L and zero NaN/Inf states.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile diagnostics_smoke_test

tmpdir="$(mktemp -d)"
bundle_dir="$tmpdir/bundle"
port_file="$tmpdir/update.port"
ua_file="$tmpdir/user_agents.log"
server_log="$tmpdir/server.log"
diag_log="$tmpdir/diag.log"
upd1_log="$tmpdir/update_up_to_date.log"
upd2_log="$tmpdir/update_available.log"
upd3_log="$tmpdir/update_invalid.log"
server_pid=""

cleanup() {
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT

echo "== 1/3: --write-diagnostic-bundle (offline, isolated XDG_DATA_HOME) =="
godot --headless --path game scenes/Launcher.tscn -- \
  --write-diagnostic-bundle "$bundle_dir" >"$diag_log" 2>&1

if ! grep -q '^\[diagnostics\] status=ok ' "$diag_log"; then
  echo "error: --write-diagnostic-bundle did not report status=ok" >&2
  cat "$diag_log" >&2
  exit 1
fi

bundle_json="$bundle_dir/diagnostic-bundle.json"
bundle_summary="$bundle_dir/diagnostic-summary.txt"
if [ ! -s "$bundle_json" ] || [ ! -s "$bundle_summary" ]; then
  echo "error: expected diagnostic-bundle.json and diagnostic-summary.txt in $bundle_dir" >&2
  ls -la "$bundle_dir" >&2 || true
  exit 1
fi

python3 - "$bundle_json" "$bundle_summary" <<'PY'
import json
import os
import re
import sys

json_path, summary_path = sys.argv[1], sys.argv[2]
with open(json_path, "r", encoding="utf-8") as f:
    raw_json = f.read()
with open(summary_path, "r", encoding="utf-8") as f:
    raw_summary = f.read()

data = json.loads(raw_json)
assert data["schemaVersion"] == 1, data
assert data["appVersion"] == "1.3.2", data
assert data["health"]["status"] == "Healthy", data["health"]
assert data["health"]["hasNonFiniteValues"] is False, data["health"]
assert isinstance(data["events"], list) and len(data["events"]) >= 1, data["events"]

combined = raw_json + "\n" + raw_summary

# Ensure no PII paths, emails, IPs, or bearer tokens exist in exported diagnostics.
home_dir = os.environ.get("HOME", "")
user_name = os.environ.get("USER", "")
if home_dir:
    assert home_dir not in combined, f"leaked HOME path: {home_dir}"
if user_name and len(user_name) >= 3:
    assert f"/home/{user_name}" not in combined, f"leaked /home/{user_name}"
    assert f"/Users/{user_name}" not in combined, f"leaked /Users/{user_name}"
    assert f"Users\\{user_name}" not in combined, f"leaked Users\\{user_name}"

assert not re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", combined), "leaked email"
assert not re.search(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b", combined), "leaked IPv4"
assert "Bearer " not in combined, "leaked bearer token"
print("diagnostic bundle verified: valid JSON, Healthy, zero PII")
PY

echo "== 2/3: --check-update-url (ephemeral local HTTP server) =="
python3 - "$port_file" "$ua_file" >"$server_log" 2>&1 <<'PY' &
import http.server
import json
import socketserver
import sys

port_file, ua_file = sys.argv[1], sys.argv[2]
SHA = "a" * 64

PAYLOADS = {
    "/up-to-date.json": (200, json.dumps({
        "version": "1.3.2",
        "tag": "v1.3.2",
        "notesUrl": "https://example.org/iron-skies/releases/v1.3.2",
        "sha256": SHA,
        "minSupportedVersion": "1.0.0",
        "publishedUtc": "2026-12-24T00:00:00Z",
    })),
    "/update-available.json": (200, json.dumps({
        "version": "1.4.0",
        "tag": "v1.4.0",
        "notesUrl": "https://example.org/iron-skies/releases/v1.4.0",
        "sha256": SHA,
        "minSupportedVersion": "1.0.0",
        "publishedUtc": "2026-12-24T00:00:00Z",
    })),
    "/invalid.json": (200, "{not-valid-json"),
}

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ua = self.headers.get("User-Agent", "")
        with open(ua_file, "a", encoding="utf-8") as f:
            f.write(ua + "\n")
        status, body = PAYLOADS.get(self.path, (404, "{}"))
        raw = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format, *args):
        pass

class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True

with Server(("127.0.0.1", 0), Handler) as srv:
    with open(port_file, "w", encoding="utf-8") as f:
        f.write(str(srv.server_address[1]))
    srv.serve_forever()
PY
server_pid=$!

for _ in $(seq 1 40); do
  if [ -s "$port_file" ]; then
    break
  fi
  sleep 0.1
done

if [ ! -s "$port_file" ]; then
  echo "error: ephemeral update server failed to start" >&2
  cat "$server_log" >&2 || true
  exit 1
fi

upd_port="$(tr -d '[:space:]' <"$port_file")"
base_url="http://127.0.0.1:$upd_port"

godot --headless --path game scenes/Launcher.tscn -- \
  --check-update-url "$base_url/up-to-date.json" >"$upd1_log" 2>&1
if ! grep -q '^\[update-check\] status=UpToDate current=1.3.2 latest=1.3.2' "$upd1_log"; then
  echo "error: expected UpToDate output, got:" >&2
  cat "$upd1_log" >&2
  exit 1
fi

godot --headless --path game scenes/Launcher.tscn -- \
  --check-update-url "$base_url/update-available.json" >"$upd2_log" 2>&1
if ! grep -q '^\[update-check\] status=UpdateAvailable current=1.3.2 latest=1.4.0' "$upd2_log"; then
  echo "error: expected UpdateAvailable output, got:" >&2
  cat "$upd2_log" >&2
  exit 1
fi

set +e
godot --headless --path game scenes/Launcher.tscn -- \
  --check-update-url "$base_url/invalid.json" >"$upd3_log" 2>&1
rc_invalid=$?
set -e
if [ "$rc_invalid" -eq 0 ] || ! grep -q '^\[update-check\] status=Invalid ' "$upd3_log"; then
  echo "error: expected Invalid exit/output, rc=$rc_invalid:" >&2
  cat "$upd3_log" >&2
  exit 1
fi

expected_ua="IronSkies-UpdateCheck/1.0 (open-source flight sim; contact via repo)"
if [ ! -s "$ua_file" ] || ! grep -Fxq "$expected_ua" "$ua_file"; then
  echo "error: expected User-Agent '$expected_ua', observed:" >&2
  cat "$ua_file" >&2 || true
  exit 1
fi

echo "== 3/3: Deterministic sim soak test (AllocationProbe == 0L, 0 NaN/Inf) =="
dotnet test --nologo --filter "FullyQualifiedName~DiagnosticsAndUpdateTests"

echo "diagnostics_smoke_test passed (bundle scrub, update-check UpToDate/UpdateAvailable/Invalid, User-Agent, 10k-step soak)"
