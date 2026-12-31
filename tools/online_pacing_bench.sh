#!/usr/bin/env bash
# online_pacing_bench.sh — frame pacing of a real online client against a local server (spec 0173).
#
# Usage:
#   tools/online_pacing_bench.sh <out-dir> [--net lan|wan|bad]... [--bots N] [--seconds N] [--warmup N]
#                                [--operation <id>] [--sortie <spec>] [--bot-sortie <spec>] [--extra "<client flags>"]
#
# Starts a headless server on one CPU core with two threads (like a small host), N headless bots on
# another core, and one visible 4K client that flies a sortie. wan and bad go through
# tools/net_impair_proxy.py: wan = 20 ms each way, 6 ms jitter, 0.5 % loss; bad = 45 ms, 20 ms jitter,
# 3 % loss and a 200 ms stall every 5 s. Writes <net>.csv (the trace), .log, .server.log and .png, then
# tools/pacing_report.py over all traces. One run takes about a minute. Compare lan with bad: a client
# whose frames depend on the network shows more hitches in bad. Never point this at a public server.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
[ $# -ge 1 ] && [ "${1#-}" = "$1" ] || usage
OUT="$1"; shift
NETS=(); BOTS=1; SECONDS_RUN=25; WARMUP=5; EXTRA=""
OPERATION="normandy-breakout-1944"
SORTIE="allies|alg-b3-sainte-croix|air_gate|spitfire-mk9||0.75"
BOT_SORTIE="axis|caen-carpiquet|air_gate|bf109-g6||0.75"
while [ $# -gt 0 ]; do
  [ $# -ge 2 ] || usage
  case "$1" in
    --net) case "$2" in lan|wan|bad) NETS+=("$2") ;; *) usage ;; esac ;;
    --bots) BOTS="$2" ;;
    --seconds) SECONDS_RUN="$2" ;;
    --warmup) WARMUP="$2" ;;
    --operation) OPERATION="$2" ;;
    --sortie) SORTIE="$2" ;;
    --bot-sortie) BOT_SORTIE="$2" ;;
    --extra) EXTRA="$2" ;;
    *) usage ;;
  esac
  shift 2
done
[ ${#NETS[@]} -gt 0 ] || NETS=(lan wan bad)
read -r -a EXTRA_FLAGS <<< "$EXTRA"

mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
PROFILE="${XDG_DATA_HOME:-$OUT/xdg}"
export DOTNET_GCgen0size="${DOTNET_GCgen0size-0x400000}"
PORT="${ONLINE_BENCH_PORT:-7960}"
CORES="$(nproc)"; HALF=$((CORES / 2))
pin() {  # <cpu list> command...: only where the machine has cores to spare
  local cpus="$1"; shift
  if [ "$CORES" -ge 12 ]; then exec taskset -c "$cpus" "$@"; else exec "$@"; fi
}
SERVER_CPUS="$((HALF - 1)),$((CORES - 1))"; BOT_CPUS="$((HALF - 2)),$((CORES - 2))"
CLIENT_CPUS="0-$((HALF - 3)),$HALF-$((CORES - 3))"

PIDS=()
stop_all() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done; wait 2>/dev/null; PIDS=(); }
trap stop_all EXIT
exec 9>/tmp/iron-skies-gpu.lock
flock -w 1800 9 || { echo "GPU lock busy" >&2; exit 1; }
cd "$ROOT" || exit 1

STATUS=0
for net in "${NETS[@]}"; do
  server_log="$OUT/$net.server.log"
  (XDG_DATA_HOME="$OUT/xdg-server" pin "$SERVER_CPUS" stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
    --server --port "$PORT" --discovery-port 0 --operation "$OPERATION" --traffic-density medium --globe --net-measure \
    >"$server_log" 2>&1 9>&-) & PIDS+=($!)
  ready=0
  for _ in $(seq 240); do
    grep -q '\[online-tasks\] phase=init' "$server_log" 2>/dev/null && { ready=1; break; }
    kill -0 "${PIDS[0]}" 2>/dev/null || break
    sleep 0.25
  done
  if [ "$ready" = 0 ]; then
    echo "== $net: FAILED, the server did not start: $(grep -m1 ERROR "$server_log")" >&2
    STATUS=1; stop_all; continue
  fi
  target="$PORT"
  if [ "$net" != lan ]; then
    target=$((PORT + 1))
    if [ "$net" = wan ]; then line=(--delay 20 --jitter 6 --loss 0.5)
    else line=(--delay 45 --jitter 20 --loss 3 --burst-every 5 --burst-ms 200); fi
    (exec python3 tools/net_impair_proxy.py --listen "$target" --target "127.0.0.1:$PORT" "${line[@]}" \
      >"$OUT/$net.relay.log" 2>&1 9>&-) & PIDS+=($!)
  fi
  for i in $(seq "$BOTS"); do
    (XDG_DATA_HOME="$OUT/xdg-bot" pin "$BOT_CPUS" godot --headless --path game scenes/Multiplayer.tscn -- \
      --connect 127.0.0.1 --port "$PORT" --globe --callsign "Bot$i" --online-sortie "$BOT_SORTIE" \
      --net-test 300 --headless-client >"$OUT/$net.bot$i.log" 2>&1 9>&-) & PIDS+=($!)
  done
  rm -f "$OUT/$net.csv"
  (XDG_DATA_HOME="$PROFILE" pin "$CLIENT_CPUS" timeout $((SECONDS_RUN + WARMUP + 90)) \
    godot --path game --windowed --resolution 3840x2160 scenes/Multiplayer.tscn -- \
    --connect 127.0.0.1 --port "$target" --globe --callsign Lead --online-sortie "$SORTIE" --no-hud --lock-cockpit-look \
    --quality ultra --camera cockpit "${EXTRA_FLAGS[@]}" \
    --pacing-trace "$OUT/$net.csv" --pacing-warmup "$WARMUP" --pacing-seconds "$SECONDS_RUN" \
    --pacing-screenshot "$OUT/$net.png" >"$OUT/$net.log" 2>&1 9>&-)
  stop_all
  if [ -s "$OUT/$net.csv" ] && grep -q 'sortie_accepted' "$OUT/$net.log"; then
    echo "== $net: $(grep -a '^\[mp-pacing-summary\]' "$OUT/$net.log" | tail -1)"
    grep -ao 'avgTick=[0-9.]*' "$server_log" | cut -d= -f2 | sort -n |
      awk '{ t[NR] = $1 } END { if (NR) printf "   server tick: median %.1f ms, longest second %.1f ms (33.3 ms allowed)\n", t[int((NR + 1) / 2)], t[NR] }'
  else
    echo "== $net: FAILED, see $OUT/$net.log" >&2; STATUS=1
  fi
done
mapfile -t traces < <(for net in "${NETS[@]}"; do [ -s "$OUT/$net.csv" ] && echo "$OUT/$net.csv"; done)
[ ${#traces[@]} -gt 0 ] && python3 tools/pacing_report.py "${traces[@]}" | tee "$OUT/report.txt"
exit $STATUS
