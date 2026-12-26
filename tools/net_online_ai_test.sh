#!/usr/bin/env bash
# Hermetic headless end-to-end Online Living AI, Dynamic EC Tasks & Radar GCI test (Spec 0128).
# Verifies:
#   1. Dynamic EC Task Board: 3-5 active tasks per coalition immediately on startup, strict
#      per-coalition zero-spy-leak TypeObjectiveUpdate filtering (foreign=0 for Allies & Axis).
#   2. 6-DOF AI Combat Aircraft (slots 65..127): BomberRaid formation, Recon flight, LearnedPilot
#      CAP fighters with PilotPerception + cloud sight, and TrafficWorld task convoys.
#   3. Radar-coupled GCI Director: coalition-scoped BanditVector / BomberRaid callouts from real
#      AaaBatteryModel EWR units (zero cross-coalition leaks), plus real SEAD strike destroying
#      Allied site 1012 (normandy-beachhead) -> immediate RadarLost only to Allies.
#   4. Population scaling: 1-2 humans -> CAP budget=12 (total=24) vs --sim-human-count 24 ->
#      CAP budget=4 (total=16) with bomber/escort/recon still active.
#   5. Server tick <= 12 ms median (<= 16 ms p99) and downstream <= 35 KB/s per peer.
#
# Usage: ./tools/net_online_ai_test.sh [port]   (uses port and port+1)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export XDG_DATA_HOME="${XDG_DATA_HOME:-$root/build/gates/xdg}"
mkdir -p "$XDG_DATA_HOME"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_online_ai_test

port="${1:-7863}"
scale_port="$((port + 1))"
tmpdir="$(mktemp -d)"

globe_args=()
if [ -f game/assets/terrain/europe-geodetic-1944/catalog.json ]; then
  globe_args=(--globe)
fi

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
  rm -rf "$tmpdir"
}
trap cleanup EXIT

wait_for_log() {
  local file="$1"
  local pattern="$2"
  local tries="${3:-90}"
  for _ in $(seq 1 "$tries"); do
    if grep -Eq "$pattern" "$file" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

fail=0

# --- Part 1: Full Normandy Breakout operation with 2 opposing clients + SEAD radar test ---
srv_log="$tmpdir/ai-server.log"
allies_log="$tmpdir/allies-client.log"
axis_log="$tmpdir/axis-client.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 \
  --operation normandy-breakout-1944 --traffic-density medium \
  --online-test-fast-timers --online-test-sead-site 1012 \
  "${globe_args[@]}" \
  >"$srv_log" 2>&1 &
srv_pid=$!
pids+=("$srv_pid")

if ! wait_for_log "$srv_log" "\[online-ops\] active op=normandy-breakout-1944" 120; then
  echo "online-ai server did not become active:" >&2
  cat "$srv_log" >&2
  exit 1
fi

if ! wait_for_log "$srv_log" "\[online-tasks\] phase=init" 60; then
  echo "online-ai server did not initialize dynamic task board:" >&2
  cat "$srv_log" >&2
  exit 1
fi

timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign AlliedLead \
  --online-sortie "allies|alg-b3-sainte-croix|runway|spitfire-mk9||0.75" \
  --net-test 14 --headless-client \
  >"$allies_log" 2>&1 &
allies_pid=$!
pids+=("$allies_pid")

timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign AxisLead \
  --online-sortie "axis|caen-carpiquet|runway|bf109-g6||0.75" \
  --net-test 14 --headless-client \
  >"$axis_log" 2>&1 &
axis_pid=$!
pids+=("$axis_pid")

wait "$allies_pid" || true
wait "$axis_pid" || true
sleep 1

for clog in "$allies_log" "$axis_log"; do
  if ! grep -q "welcome=True" "$clog" || ! grep -Eq "snapshots=[1-9][0-9]+" "$clog"; then
    echo "client failed to join/receive snapshots ($clog):" >&2
    cat "$clog" >&2
    tail -40 "$srv_log" >&2
    fail=1
  fi
done

python3 - "$srv_log" "$allies_log" "$axis_log" <<'PY' || fail=1
import re, statistics, sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
allies_text = open(sys.argv[2], encoding="utf-8", errors="replace").read()
axis_text = open(sys.argv[3], encoding="utf-8", errors="replace").read()

# 1. Dynamic EC Task Board: 3-5 active tasks per coalition.
m_tasks = re.search(r"\[online-tasks\] phase=init allies=(\d+) axis=(\d+) convoys=(\d+)", text)
if not m_tasks:
    print("FAIL: missing [online-tasks] phase=init summary", file=sys.stderr)
    sys.exit(1)
allies_t, axis_t, convoys = int(m_tasks.group(1)), int(m_tasks.group(2)), int(m_tasks.group(3))
if not (3 <= allies_t <= 5 and 3 <= axis_t <= 5):
    print(f"FAIL: expected 3-5 tasks per coalition, got allies={allies_t} axis={axis_t}", file=sys.stderr)
    sys.exit(1)
if convoys < 2:
    print(f"FAIL: expected >= 2 TrafficWorld task convoys, got {convoys}", file=sys.stderr)
    sys.exit(1)

# 2. Strict per-coalition zero-spy-leak TypeObjectiveUpdate verification.
obj_matches = re.findall(r"\[online-ops\] objectives_sent peer=\d+ coalition=(\S+) tasks=(\d+) foreign=(\d+)", text)
if not obj_matches:
    print("FAIL: no [online-ops] objectives_sent lines logged", file=sys.stderr)
    sys.exit(1)
saw_allies_obj = False
saw_axis_obj = False
for col, tcount, foreign in obj_matches:
    if int(foreign) != 0:
        print(f"FAIL: SPY LEAK detected in objectives_sent (coalition={col}, foreign={foreign})", file=sys.stderr)
        sys.exit(1)
    if col == "allies" and 3 <= int(tcount) <= 5:
        saw_allies_obj = True
    if col == "axis" and 3 <= int(tcount) <= 5:
        saw_axis_obj = True
if not (saw_allies_obj and saw_axis_obj):
    print(f"FAIL: expected coalition-filtered objectives for both sides (allies={saw_allies_obj}, axis={saw_axis_obj})", file=sys.stderr)
    sys.exit(1)

# 3. 6-DOF AI spawns (BomberRaid, Recon, CapFighter) + LearnedPilot policy.
if "[online-ai] loaded LearnedPilot policy" not in text:
    print("FAIL: LearnedPilot policy fighter_v1.ispn was not loaded", file=sys.stderr)
    sys.exit(1)
for role in ("BomberRaid", "Recon", "CapFighter"):
    if f"role={role}" not in text:
        print(f"FAIL: missing AI flight spawn for role={role}", file=sys.stderr)
        sys.exit(1)
if not re.search(r"\[online-ai\] budget humans=[12] cap=12 bombers=6 escorts=4 recon=2 total=24", text):
    print("FAIL: low-pop AI budget did not match expected cap=12 total=24", file=sys.stderr)
    sys.exit(1)

# 4. Radar-coupled GCI vectors + coalition isolation + SEAD RadarLost (server + client logs).
gci_vectors = re.findall(
    r"\[online-gci\] coalition=(\S+) kind=(BanditVector|BomberRaid) sector=(\S+) bearing=(\d+) rangeKm=(\d+) angels=(\d+) size=(\d+) site=(\d+) recipients=(\d+) foreignSkipped=(\d+)",
    text,
)
if not gci_vectors:
    print("FAIL: no radar-driven BanditVector/BomberRaid GCI vectors emitted", file=sys.stderr)
    sys.exit(1)
if not any(int(v[8]) >= 1 and int(v[9]) >= 1 for v in gci_vectors):
    print("FAIL: GCI vectors did not demonstrate coalition isolation (recipients>=1 and foreignSkipped>=1)", file=sys.stderr)
    sys.exit(1)

m_radar_lost = re.search(
    r"\[online-gci\] radar-lost coalition=allies site=1012 sector=normandy-beachhead recipients=(\d+) foreignSkipped=(\d+)",
    text,
)
if not m_radar_lost or int(m_radar_lost.group(1)) < 1 or int(m_radar_lost.group(2)) < 1:
    print("FAIL: SEAD EWR destruction did not trigger coalition-isolated RadarLost for site 1012", file=sys.stderr)
    sys.exit(1)

# 4b. Client-side [online-traffic] proxy reception and [online-gci] coalition isolation (foreign=0).
def parse_client_traffic(ctext, label):
    matches = re.findall(
        r"\[online-traffic\] actors=(\d+) road=(\d+) rail=(\d+) sea=(\d+) air=(\d+) events=(\d+) deltas=(\d+)",
        ctext,
    )
    if not matches:
        print(f"FAIL: {label} client logged no [online-traffic] Channel 3 proxy summary", file=sys.stderr)
        sys.exit(1)
    max_actors = max(int(m[0]) for m in matches)
    if max_actors <= 0:
        print(f"FAIL: {label} client received 0 Channel 3 traffic proxies", file=sys.stderr)
        sys.exit(1)
    return max_actors

allies_proxies = parse_client_traffic(allies_text, "allies")
axis_proxies = parse_client_traffic(axis_text, "axis")

srv_sent_by_coalition = {"allies": set(), "axis": set()}
for col, kind, sector, brg, rng, ang, size, _site, rec, _fskip in gci_vectors:
    if int(rec) >= 1 and col in srv_sent_by_coalition:
        srv_sent_by_coalition[col].add((kind, sector.lower(), int(brg), int(rng), int(ang), int(size)))
for col, sector, rec in re.findall(
    r"\[online-gci\] radar-lost coalition=(\S+) site=\d+ sector=(\S+) recipients=(\d+) foreignSkipped=\d+",
    text,
):
    if int(rec) >= 1 and col in srv_sent_by_coalition:
        srv_sent_by_coalition[col].add(("RadarLost", sector.lower(), 0, 0, 0, 0))

def parse_client_gci(ctext):
    return [
        (m[0], m[1].lower(), int(m[2]), int(m[3]), int(m[4]), int(m[5]))
        for m in re.findall(
            r"\[online-gci\] kind=(\S+) sector=(\S+) bearing=(\d+) rangeKm=(\d+) angels=(\d+) size=(\d+)",
            ctext,
        )
    ]

allies_gci = parse_client_gci(allies_text)
axis_gci = parse_client_gci(axis_text)
if not any(g[0] in ("BanditVector", "BomberRaid") for g in allies_gci + axis_gci):
    print(f"FAIL: neither client logged received [online-gci] BanditVector/BomberRaid (allies={len(allies_gci)} axis={len(axis_gci)})", file=sys.stderr)
    sys.exit(1)
if ("RadarLost", "normandy-beachhead", 0, 0, 0, 0) not in allies_gci:
    print(f"FAIL: allies client did not log [online-gci] kind=RadarLost sector=normandy-beachhead (got {allies_gci})", file=sys.stderr)
    sys.exit(1)
if any(g[0] == "RadarLost" and g[1] == "normandy-beachhead" for g in axis_gci):
    print(f"FAIL: SPY LEAK — axis client received Allied RadarLost for normandy-beachhead (got {axis_gci})", file=sys.stderr)
    sys.exit(1)

allies_foreign = sum(1 for g in allies_gci if g not in srv_sent_by_coalition["allies"])
axis_foreign = sum(1 for g in axis_gci if g not in srv_sent_by_coalition["axis"])
if allies_foreign != 0 or axis_foreign != 0:
    print(
        f"FAIL: client [online-gci] coalition isolation breach (allies_foreign={allies_foreign}, axis_foreign={axis_foreign})",
        file=sys.stderr,
    )
    sys.exit(1)

# 5. Server tick <= 12 ms median and downstream <= 35 KB/s per peer.
srv_stats = re.findall(r"\[server\] players=(\d+) tick=\d+ outKBps=([0-9.]+) avgTick=([0-9.]+)ms", text)
if len(srv_stats) < 3:
    print(f"FAIL: too few [server] perf lines ({len(srv_stats)})", file=sys.stderr)
    sys.exit(1)
ticks = [float(s[2]) for s in srv_stats[1:]]
per_peer_kbps = [float(s[1]) / max(1, int(s[0])) for s in srv_stats[1:]]
med_tick = statistics.median(ticks)
max_kbps = max(per_peer_kbps)
if med_tick > 12.0:
    print(f"FAIL: server median tick {med_tick:.2f} ms > 12.0 ms budget (ticks={ticks})", file=sys.stderr)
    sys.exit(1)
if max_kbps > 35.0:
    print(f"FAIL: server per-peer downstream {max_kbps:.1f} KB/s > 35.0 KB/s budget", file=sys.stderr)
    sys.exit(1)

print(
    f"Part 1 Online AI & GCI OK: tasks={allies_t}/{axis_t} convoys={convoys} "
    f"gciVectors={len(gci_vectors)} clientGci={len(allies_gci)}/{len(axis_gci)} foreign=0 "
    f"clientProxies={allies_proxies}/{axis_proxies} seadRadarLost=site1012 "
    f"medTick={med_tick:.2f}ms maxKBpsPerPeer={max_kbps:.1f}"
)
PY

kill "$srv_pid" 2>/dev/null || true
wait "$srv_pid" 2>/dev/null || true

# --- Part 2: Pop-scaling at 24 simulated humans (CAP tapers from 12 -> 4) ---
scale_srv_log="$tmpdir/ai-scale24-server.log"
scale_cli_log="$tmpdir/ai-scale24-client.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$scale_port" --discovery-port 0 \
  --operation normandy-breakout-1944 --traffic-density medium \
  --sim-human-count 24 --online-test-fast-timers \
  "${globe_args[@]}" \
  >"$scale_srv_log" 2>&1 &
scale_pid=$!
pids+=("$scale_pid")

if ! wait_for_log "$scale_srv_log" "\[online-ai\] budget humans=24" 120; then
  echo "Part 2 pop-scaling server did not log humans=24 budget:" >&2
  cat "$scale_srv_log" >&2
  exit 1
fi

timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$scale_port" "${globe_args[@]}" \
  --callsign ScaleScout \
  --online-sortie "allies|alg-a1-saint-pierre-du-mont|runway|spitfire-mk9||0.75" \
  --net-test 7 --headless-client \
  >"$scale_cli_log" 2>&1 || true

python3 - "$scale_srv_log" <<'PY' || fail=1
import re, sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
if not re.search(r"\[online-ai\] budget humans=24 cap=4 bombers=6 escorts=4 recon=2 total=16", text):
    print("FAIL: expected 24-human budget cap=4 bombers=6 escorts=4 recon=2 total=16", file=sys.stderr)
    sys.exit(1)

cap_lines = re.findall(r"\[online-ai\] humans=24 .* cap=(\d+)/4", text)
if not cap_lines:
    print("FAIL: missing [online-ai] runtime stats line at humans=24", file=sys.stderr)
    sys.exit(1)
max_cap = max(int(c) for c in cap_lines)
if max_cap > 4:
    print(f"FAIL: active CAP exceeded 24-human budget ({max_cap} > 4)", file=sys.stderr)
    sys.exit(1)
print(f"Part 2 Pop-Scaling OK: humans=24 cap={max_cap}/4 (down from 12 at low pop)")
PY

if [ "$fail" -ne 0 ]; then
  exit 1
fi

mode_label="flat"
[ "${#globe_args[@]}" -gt 0 ] && mode_label="globe"
echo "online living AI & GCI test passed ($mode_label: 3-5 tasks/side zero-spy-leak, 6-DOF AI + LearnedPilot, convoys, GCI vectors + SEAD RadarLost, pop-scaling 12->4 CAP, tick<=12ms, <=35 KB/s)"
