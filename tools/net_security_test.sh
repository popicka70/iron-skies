#!/usr/bin/env bash
# Hermetic headless E2E verification of Spec 0144 Dedicated Server DDoS Hardening,
# Rate Limiting, Progressive Auto-Bans & Bounded Rolling Logs:
#   1. Fail-closed CLI validation (--log-max-mb 0, --log-max-days 999, --trusted-ip bad, --security-ban-seconds 1).
#   2. Auth brute-force auto-ban (--rate-limit-loopback --security-max-auth-fails 2 --security-ban-seconds 60):
#      - 2 wrong-password clients trigger automatic IP ban (auth_failure_flood),
#        persisting active-autobans.json and writing fail2ban-compatible auto_ban JSONL to security.jsonl.
#   3. Silent drop while auto-banned:
#      - 3rd client with the CORRECT password is silently disconnected before auth (welcome=False),
#        emitting connect_rejected (reason=auto_banned) without reply amplification.
#   4. Admin console inspection & live unban:
#      - `security`, `autobans`, and `unban-auto 127.0.0.1` clear the active auto-ban live.
#      - 4th client with the CORRECT password now joins cleanly (welcome=True) and logs
#        player_joined / player_left into events.jsonl.
#   5. Rolling JSONL schema check:
#      - Verifies security.jsonl & events.jsonl parse cleanly line-by-line, match deploy/server/setup.sh's
#        fail2ban regex, and never leak passwords.
#
# Usage: ./tools/net_security_test.sh [base_port]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export XDG_DATA_HOME="${XDG_DATA_HOME:-$root/build/gates/xdg}"
mkdir -p "$XDG_DATA_HOME"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_security_test

base_port="${1:-7882}"
p_main="$base_port"
p_bad="$((base_port + 1))"

tmpdir="/tmp/iron-skies-security-test-$$"
rm -rf "$tmpdir"
mkdir -p "$tmpdir"
log_dir="$tmpdir/logs"
fifo="$tmpdir/admin.fifo"
srv_log="$tmpdir/server.log"

server_pid=""
cleanup() {
  exec 3>&- 2>/dev/null || true
  if [ -n "$server_pid" ] && kill -0 "$server_pid" 2>/dev/null; then
    kill -TERM "$server_pid" 2>/dev/null || true
    for _ in $(seq 1 20); do
      kill -0 "$server_pid" 2>/dev/null || break
      sleep 0.2
    done
    kill -KILL "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT

wait_for_log() {
  local file="$1" pattern="$2" tries="${3:-80}"
  for _ in $(seq 1 "$tries"); do
    if grep -Eq "$pattern" "$file" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

# --- 1. Fail-closed CLI validation ---
for bad_args in \
  "--log-max-mb 0" \
  "--log-max-days 999" \
  "--trusted-ip not-an-ip" \
  "--security-ban-seconds 1"; do
  bad_log="$tmpdir/bad-cli.log"
  set +e
  # shellcheck disable=SC2086
  timeout 40 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
    --server --port "$p_bad" --discovery-port 0 $bad_args >"$bad_log" 2>&1
  rc=$?
  set -e
  if [ "$rc" -eq 0 ] || grep -q "server listening" "$bad_log"; then
    echo "FAIL: server unexpectedly accepted invalid security args: $bad_args (rc=$rc)" >&2
    cat "$bad_log" >&2
    exit 1
  fi
done

# --- 2. Start server with loopback rate-limiting & rolling logs ---
mkfifo "$fifo"
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$p_main" --discovery-port 0 \
  --password "secret-pass-0144" \
  --rate-limit-loopback \
  --security-max-auth-fails 2 \
  --security-ban-seconds 60 \
  --log-dir "$log_dir" \
  --log-max-mb 2 \
  --log-max-files 4 \
  --log-max-days 7 \
  --admin-console <"$fifo" >"$srv_log" 2>&1 &
server_pid=$!
exec 3>"$fifo"

if ! wait_for_log "$srv_log" "server listening" 80; then
  echo "FAIL: security test server did not start:" >&2
  cat "$srv_log" >&2
  exit 1
fi

# 2a. Fire 2 wrong-password clients -> triggers auto-ban on 127.0.0.1.
for i in 1 2; do
  timeout 30 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
    --connect 127.0.0.1 --port "$p_main" \
    --password "wrong-$i" --callsign "Brute$i" \
    --net-test 2 --headless-client >"$tmpdir/bad-$i.log" 2>&1 || true
done

if ! wait_for_log "$srv_log" "\[security\] auto_ban ip=127\.0\.0\.1 reason=auth_failure_flood offense=1 duration=60s" 40; then
  echo "FAIL: 2 wrong passwords did not trigger auth_failure_flood auto-ban:" >&2
  cat "$srv_log" >&2
  exit 1
fi

# 3. Client with the CORRECT password must be silently dropped while auto-banned.
c_blocked="$tmpdir/c-blocked.log"
timeout 30 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_main" \
  --password "secret-pass-0144" --callsign "BlockedPilot" \
  --net-test 3 --headless-client >"$c_blocked" 2>&1 || true

# 4. Inspect security/autobans via admin console, clear auto-ban, then connect cleanly.
printf 'security\nautobans\nunban-auto 127.0.0.1\n' >&3
if ! wait_for_log "$srv_log" "\[admin\] Cleared auto-ban\(s\) for '127\.0\.0\.1'" 30; then
  echo "FAIL: admin console did not clear auto-ban:" >&2
  cat "$srv_log" >&2
  exit 1
fi

c_ok="$tmpdir/c-ok.log"
timeout 40 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_main" \
  --password "secret-pass-0144" --callsign "GoodPilot" \
  --net-test 3 --headless-client >"$c_ok" 2>&1 || true

# Graceful SIGTERM so rolling logger flushes server_stopped.
exec 3>&-
kill -TERM "$server_pid" 2>/dev/null || true
for _ in $(seq 1 30); do
  kill -0 "$server_pid" 2>/dev/null || break
  sleep 0.2
done
wait "$server_pid" 2>/dev/null || true
server_pid=""

# --- 5. Assert all server, client, and JSONL rolling-log outcomes ---
python3 - "$srv_log" "$c_blocked" "$c_ok" "$log_dir" "$root/deploy/server/setup.sh" <<'PY'
import json, re, sys
from pathlib import Path

srv = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
c_blocked = Path(sys.argv[2]).read_text(encoding="utf-8", errors="replace")
c_ok = Path(sys.argv[3]).read_text(encoding="utf-8", errors="replace")
log_dir = Path(sys.argv[4])
setup_sh = Path(sys.argv[5]).read_text(encoding="utf-8")

def must(cond, msg, dump=""):
    if not cond:
        print(f"FAIL: {msg}", file=sys.stderr)
        if dump:
            print(dump[-2500:], file=sys.stderr)
        sys.exit(1)

must("welcome=False" in c_blocked and "welcome=True" not in c_blocked,
     "Auto-banned client unexpectedly received Welcome", c_blocked)
must("Banned" not in c_blocked,
     "Auto-banned IP should be silently dropped with zero reply amplification", c_blocked)
must("welcome=True" in c_ok,
     "Unbanned client with correct password failed to join", c_ok + "\n---SRV---\n" + srv)
must(re.search(r"\[admin\] security enabled=True .* activeAutoBans=1 .* connectsRejected=[1-9]\d* .* autoBansIssued=1", srv),
     "Admin console `security` metrics missing expected activeAutoBans=1 and connectsRejected>=1", srv)
must("[admin] Active auto-bans (1):" in srv and "ip=127.0.0.1 reason=auth_failure_flood" in srv,
     "Admin console `autobans` output missing expected active auto-ban", srv)

sec_path = log_dir / "security.jsonl"
evt_path = log_dir / "events.jsonl"
must(sec_path.is_file() and evt_path.is_file(), "Missing security.jsonl or events.jsonl")

sec_lines = sec_path.read_text(encoding="utf-8").splitlines()
evt_lines = evt_path.read_text(encoding="utf-8").splitlines()
sec_recs = [json.loads(line) for line in sec_lines]
evt_recs = [json.loads(line) for line in evt_lines]

# Ensure zero password leakage in logs.
for raw in sec_lines + evt_lines:
    must("secret-pass-0144" not in raw and "wrong-1" not in raw, f"Password leaked in rolling log: {raw}")

sec_events = [r.get("event") for r in sec_recs]
for expected in ("auth_failure", "auto_ban", "auto_ban_cleared"):
    must(expected in sec_events, f"security.jsonl missing event '{expected}': {sec_events}", "\n".join(sec_lines))

# Verify fail2ban failregex from deploy/server/setup.sh matches the real server auto_ban line!
f2b_match = re.search(r"^failregex\s*=\s*(.+)$", setup_sh, re.MULTILINE)
must(f2b_match is not None, "Could not locate failregex in deploy/server/setup.sh")
f2b_re = re.compile(f2b_match.group(1).strip().replace("<HOST>", r"(?P<host>[0-9a-fA-F.:]+)"))
auto_ban_lines = [line for line, r in zip(sec_lines, sec_recs) if r.get("event") == "auto_ban"]
must(len(auto_ban_lines) >= 1, "No auto_ban line in security.jsonl")
m = f2b_re.search(auto_ban_lines[0])
must(m is not None and m.group("host") == "127.0.0.1",
     f"setup.sh fail2ban regex did not match real server auto_ban line: {auto_ban_lines[0]}")

evt_events = [r.get("event") for r in evt_recs]
for expected in ("server_started", "player_joined", "player_left"):
    must(expected in evt_events, f"events.jsonl missing event '{expected}': {evt_events}", "\n".join(evt_lines))

print("Security & Rolling Log E2E verified: fail-closed CLI, auth brute-force auto-ban, "
      "silent drop on reconnect, admin unban-auto, clean post-unban join, "
      "fail2ban-compatible security.jsonl + events.jsonl.")
PY

echo "server security & rolling logs E2E test passed"
