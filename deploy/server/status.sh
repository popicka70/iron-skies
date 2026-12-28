#!/usr/bin/env bash
# Read-only health, disk, firewall, fail2ban, and rolling-log dashboard for
# an Iron Skies dedicated server deployed via deploy/server/setup.sh.
#
# Usage: sudo /opt/iron-skies/deploy/server/status.sh [--tail N]
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../.." && pwd)"
env_file="$here/.env"
tail_n=10

while [ $# -gt 0 ]; do
  case "$1" in
    --tail) [ $# -ge 2 ] || { echo "error: --tail needs a number" >&2; exit 2; }; tail_n="$2"; shift 2 ;;
    -h|--help) sed -n '2,/^set -euo/{/^set -euo/d;s/^# \{0,1\}//;p}' "$0"; exit 0 ;;
    *) echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
done

setting() {
  [ -f "$env_file" ] || return 0
  sed -n "s/^$1=//p" "$env_file" | tail -1 | tr -d "\"'"
}

data_dir="$(setting IRON_SKIES_DATA_DIR)"
data_dir="${data_dir:-./data}"
case "$data_dir" in
  /*) ;;
  *) data_dir="$here/$data_dir" ;;
esac
log_dir="$data_dir/logs"

echo "=== Iron Skies Server Status ($(date -u '+%Y-%m-%d %H:%M:%S UTC')) ==="
echo "Deploy dir: $here"
echo "Data dir:   $data_dir"
echo

if command -v docker >/dev/null 2>&1 && [ -f "$here/compose.yaml" ]; then
  echo "--- Container ---"
  (cd "$here" && docker compose ps 2>/dev/null) || true
  cid="$(cd "$here" && docker compose ps -q server 2>/dev/null || true)"
  if [ -n "$cid" ]; then
    docker inspect -f 'Image={{.Config.Image}} Health={{.State.Health.Status}} Restarts={{.RestartCount}} Started={{.State.StartedAt}}' "$cid" 2>/dev/null || true
    docker stats --no-stream --format 'CPU={{.CPUPerc}} Mem={{.MemUsage}} ({{.MemPerc}}) PIDs={{.PIDs}}' "$cid" 2>/dev/null || true
  fi
  echo
fi

echo "--- Disk Usage ---"
df -h / "$data_dir" 2>/dev/null | awk 'NR==1 || !seen[$0]++'
for p in "$root/packs" "$data_dir" "$log_dir" "$data_dir/backups"; do
  [ -e "$p" ] && du -sh "$p" 2>/dev/null || true
done
echo

if command -v fail2ban-client >/dev/null 2>&1; then
  echo "--- Fail2ban ---"
  for jail in iron-skies sshd; do
    fail2ban-client status "$jail" 2>/dev/null | sed 's/^/  /' || echo "  $jail: not active"
  done
  echo
fi

if command -v nft >/dev/null 2>&1; then
  echo "--- Kernel UDP Guard (nftables) ---"
  if nft list table inet iron_skies_guard >/dev/null 2>&1; then
    nft list table inet iron_skies_guard 2>/dev/null | sed 's/^/  /'
  else
    echo "  table inet iron_skies_guard not loaded"
  fi
  echo
fi

python3 - "$log_dir" "$tail_n" <<'PY'
import collections, json, sys, time
from pathlib import Path

log_dir = Path(sys.argv[1])
tail_n = max(1, min(100, int(sys.argv[2])))
now = int(time.time())

autobans = log_dir / "active-autobans.json"
print("--- Active In-Server Auto-Bans ---")
if autobans.is_file():
    try:
        data = json.loads(autobans.read_text(encoding="utf-8"))
        active = [b for b in data.get("bans", []) if int(b.get("expiresUnix", 0)) > now]
        if not active:
            print("  (none)")
        for b in active:
            rem = max(0, int(b["expiresUnix"]) - now)
            print(f"  ip={b.get('ip')} reason={b.get('reason')} offense={b.get('offenseCount')} remaining={rem}s")
    except Exception as exc:
        print(f"  (unreadable: {exc})")
else:
    print("  (none)")
print()

def summarize_jsonl(path: Path, title: str) -> None:
    print(f"--- {title} ({path}) ---")
    if not path.is_file():
        print("  (no file yet)")
        print()
        return
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    counts = collections.Counter()
    top_ips = collections.Counter()
    for line in lines[-5000:]:
        try:
            rec = json.loads(line)
        except Exception:
            continue
        ev = rec.get("event", "unknown")
        counts[ev] += 1
        ip = rec.get("ip", "")
        if ip:
            top_ips[ip] += 1
    if counts:
        summary = ", ".join(f"{k}={v}" for k, v in counts.most_common(8))
        print(f"  Recent counts (last <=5000 lines): {summary}")
    if top_ips:
        ips = ", ".join(f"{ip}({n})" for ip, n in top_ips.most_common(5))
        print(f"  Top IPs: {ips}")
    print(f"  Last {tail_n} entries:")
    for line in lines[-tail_n:]:
        print(f"    {line}")
    print()

summarize_jsonl(log_dir / "security.jsonl", "Security Log")
summarize_jsonl(log_dir / "events.jsonl", "Events Log")
PY
