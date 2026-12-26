#!/usr/bin/env bash
# Hermetic headless end-to-end Dynamic Campaign, Supply Logistics & Restart Persistence test
# (ADR-0063 Phase 3 / Spec 0129).
#
# Verifies:
#   0. Invalid --campaign-mode fails closed; --campaign-mode rotating without --operation starts cleanly.
#   1. Server Run 1 (--campaign-mode dynamic --campaign-db "$TMP_DB" --online-test-campaign-scenario):
#      (a) Bridge cut (caen-orne-bridge, spanMask=5) + depot damage (cherbourg-ammo, mask=13) throttle supply,
#          rear strategic base gb-raf-odiham holds >= 50% floor (0 closed pads), and 0%-readiness forward
#          strip alg-a1-saint-pierre-du-mont rejects spawn with AirfieldClosed.
#      (b) Real C-47 cargo landing (supply-cargo + FinishSortie) at damaged gb-goodwood-aerodrome restores
#          +25% readiness, reopens damaged pads, repairs EWR, and replenishes scarce p38j/mosquito-fb6 stock.
#      (c) Full-garrison caen-sector rejects paratroop drop (GarrisonTooStrong); after softening to <= 35%,
#          valid C-47 paratroop-stick drop captures caen-sector and flips caen-carpiquet to Allies.
#      (d) Dynamic cycle advances (cycle=2, MissionDate=1944-06-21) with adjacent shift cap + elasticity.
#      (e) Clean SIGTERM shutdown flushes lossless snapshot to "$TMP_DB".
#   2. Server Run 2 (WITHOUT --online-test-campaign-scenario, pointing at the SAME "$TMP_DB"):
#      Restores exact sector owners, captured airfield coalition, damage masks, scarce stock, link cuts,
#      cycle=2, and MissionDate=1944-06-21; broadcasts packet 53 & session-time date=19440621 to a freshly
#      connected Allied client that spawns on captured caen-carpiquet while Axis is rejected (WrongCoalition).
#
# Usage: ./tools/net_online_campaign_test.sh [port]   (uses port, port+1, port+2)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export XDG_DATA_HOME="${XDG_DATA_HOME:-$root/build/gates/xdg}"
mkdir -p "$XDG_DATA_HOME"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_online_campaign_test

port="${1:-7864}"
port2="$((port + 1))"
port3="$((port + 2))"
tmpdir="/tmp/iron-skies-campaign-test-$$"
rm -rf "$tmpdir"
mkdir -p "$tmpdir"
campaign_db="$tmpdir/campaign.db"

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
  local tries="${3:-120}"
  for _ in $(seq 1 "$tries"); do
    if grep -Eq "$pattern" "$file" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

stop_server_gracefully() {
  local pid="$1"
  local log="$2"
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null || true
    for _ in $(seq 1 40); do
      if ! kill -0 "$pid" 2>/dev/null; then
        break
      fi
      sleep 0.25
    done
    if kill -0 "$pid" 2>/dev/null; then
      echo "server pid=$pid did not exit cleanly after SIGTERM:" >&2
      tail -40 "$log" >&2
      kill -KILL "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      return 1
    fi
  fi
  wait "$pid" 2>/dev/null || true
  return 0
}

# 0a. Invalid --campaign-mode fails closed.
bad_mode_log="$tmpdir/bad-mode.log"
set +e
timeout 45 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port3" --discovery-port 0 --campaign-mode bogus \
  >"$bad_mode_log" 2>&1
bad_rc=$?
set -e
if [ "$bad_rc" -eq 0 ] || grep -q "server listening" "$bad_mode_log"; then
  echo "server unexpectedly accepted invalid --campaign-mode (rc=$bad_rc):" >&2
  cat "$bad_mode_log" >&2
  exit 1
fi

# 0b. --campaign-mode rotating without --operation starts cleanly (deploy/server/compose.yaml default).
no_op_log="$tmpdir/no-op-rotating.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port3" --discovery-port 0 --campaign-mode rotating --quit-after 2 \
  >"$no_op_log" 2>&1 || true
if ! grep -q "server listening" "$no_op_log" || grep -q "\[online-ops\] active" "$no_op_log"; then
  echo "server with --campaign-mode rotating and no --operation failed:" >&2
  cat "$no_op_log" >&2
  exit 1
fi

# --- Run 1: Dynamic campaign exercise (damage throttle, C-47 resupply, paratroop capture, cycle +1 day) ---
srv1_log="$tmpdir/srv1.log"
pad_log="$tmpdir/pad-closed.log"
cargo_log="$tmpdir/cargo-resupply.log"
para_log="$tmpdir/para-capture.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 \
  --operation normandy-breakout-1944 \
  --campaign-mode dynamic --campaign-db "$campaign_db" \
  --online-test-fast-timers --online-test-campaign-scenario \
  "${globe_args[@]}" \
  >"$srv1_log" 2>&1 &
srv1_pid=$!
pids+=("$srv1_pid")

if ! wait_for_log "$srv1_log" "\[online-campaign-test\] phase=damage-throttle" 120; then
  echo "Run 1 server did not reach damage-throttle phase:" >&2
  cat "$srv1_log" >&2
  exit 1
fi

# 1a. Pad-closure enforcement on 0%-readiness alg-a1-saint-pierre-du-mont -> AirfieldClosed.
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign PadClosedPilot \
  --online-sortie "allies|alg-a1-saint-pierre-du-mont|runway|spitfire-mk9||0.7" \
  --net-test 4 --headless-client \
  >"$pad_log" 2>&1 || true

# 1b. Real C-47 cargo resupply sortie on damaged gb-goodwood-aerodrome (readiness 25% -> 50%, +4 scarce stock).
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign CargoPilot \
  --online-sortie "allies|gb-goodwood-aerodrome|runway|c47|supply-cargo|0.6" \
  --online-finish-sortie 2 --net-test 8 --headless-client \
  >"$cargo_log" 2>&1 || true

if ! wait_for_log "$srv1_log" "\[online-logistics\] resupply " 30; then
  echo "Run 1 C-47 cargo resupply did not complete:" >&2
  cat "$cargo_log" >&2
  tail -40 "$srv1_log" >&2
  exit 1
fi

# 1c. Real C-47 paratroop-stick sortie triggers softened caen-sector drop, capture, airfield flip, and cycle +1 day.
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --callsign ParaPilot \
  --online-sortie "allies|gb-goodwood-aerodrome|runway|c47|paratroop-stick|0.6" \
  --net-test 9 --headless-client \
  >"$para_log" 2>&1 &
para_pid=$!
pids+=("$para_pid")

if ! wait_for_log "$srv1_log" "\[online-campaign\] cycle-advanced cycle=2 date=1944-06-21" 90; then
  echo "Run 1 did not advance dynamic campaign cycle to cycle=2 / 1944-06-21:" >&2
  cat "$para_log" >&2
  tail -60 "$srv1_log" >&2
  exit 1
fi
wait "$para_pid" || true

# 1d. Clean SIGTERM shutdown flushes final snapshot to $campaign_db.
stop_server_gracefully "$srv1_pid" "$srv1_log"

if [ ! -s "$campaign_db" ]; then
  echo "Run 1 did not produce non-empty campaign DB at $campaign_db:" >&2
  tail -40 "$srv1_log" >&2
  exit 1
fi

# --- Run 2: Cold restart from SAME $campaign_db WITHOUT --online-test-campaign-scenario ---
srv2_log="$tmpdir/srv2.log"
cli2_allies_log="$tmpdir/cli2-allies.log"
cli2_axis_log="$tmpdir/cli2-axis.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port2" --discovery-port 0 \
  --operation normandy-breakout-1944 \
  --campaign-mode dynamic --campaign-db "$campaign_db" \
  "${globe_args[@]}" \
  >"$srv2_log" 2>&1 &
srv2_pid=$!
pids+=("$srv2_pid")

if ! wait_for_log "$srv2_log" "\[online-ops\] active op=normandy-breakout-1944" 120; then
  echo "Run 2 server did not start:" >&2
  cat "$srv2_log" >&2
  exit 1
fi

# 2a. Fresh Allied client connects to Run 2 and spawns on CAPTURED caen-carpiquet!
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port2" "${globe_args[@]}" \
  --callsign RestoredAllies \
  --online-sortie "allies|caen-carpiquet|runway|bf109-g6||0.75" \
  --net-test 6 --headless-client \
  >"$cli2_allies_log" 2>&1 || true

# 2b. Fresh Axis client connects to Run 2 and is denied caen-carpiquet (WrongCoalition).
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port2" "${globe_args[@]}" \
  --callsign DeniedAxis \
  --online-sortie "axis|caen-carpiquet|runway|bf109-g6||0.75" \
  --net-test 5 --headless-client \
  >"$cli2_axis_log" 2>&1 || true

stop_server_gracefully "$srv2_pid" "$srv2_log"

# --- Full verification across Run 1 & Run 2 server + client logs ---
python3 - "$srv1_log" "$pad_log" "$cargo_log" "$para_log" "$srv2_log" "$cli2_allies_log" "$cli2_axis_log" <<'PY'
import re, sys

srv1, pad, cargo, para, srv2, cli2_allies, cli2_axis = [
    open(p, encoding="utf-8", errors="replace").read() for p in sys.argv[1:]
]

def must(cond, msg, dump=""):
    if not cond:
        print(f"FAIL: {msg}", file=sys.stderr)
        if dump:
            print(dump[-2000:], file=sys.stderr)
        sys.exit(1)

# Run 1 startup + damage throttle
must(
    re.search(r"\[online-campaign\] mode=dynamic db=\S+ restored=false cycle=1 date=1944-06-20 sectors=6 airfields=10 links=8", srv1),
    "Run 1 missing expected startup [online-campaign] line", srv1,
)
must(
    re.search(
        r"\[online-campaign-test\] phase=damage-throttle bridgeCut=caen-orne-bridge cutLinks=2 bridgeMask=5 "
        r"railStatus=BridgeCut railTp=0\.00 depot=cherbourg-ammo depotMask=13 depotStatus=DepotDamaged depotTp=0\.50 "
        r"goodwoodR=25\.0 goodwoodPads=[1-6] odihamR=50\.0 odihamPads=0 a1R=0\.0 a1Pads=6",
        srv1,
    ),
    "Run 1 damage-throttle check mismatch", srv1,
)

# 1a. Pad closure rejection
must(
    "spawn_rejected reason=AirfieldClosed" in srv1 and "sortie_rejected reason=AirfieldClosed" in pad,
    "0%-readiness alg-a1-saint-pierre-du-mont did not reject spawn with AirfieldClosed", pad + "\n" + srv1,
)

# 1b. C-47 cargo resupply
m_resup = re.search(
    r"\[online-logistics\] resupply peer=\d+ coalition=allies airfield=gb-goodwood-aerodrome aircraft=c47 "
    r"readiness=([0-9.]+) padsReopened=(\d+) stockReplenished=(\d+)",
    srv1,
)
must(m_resup is not None, "Run 1 missing [online-logistics] resupply line", cargo + "\n" + srv1)
must(float(m_resup.group(1)) >= 50.0, f"expected resupplied readiness >= 50.0, got {m_resup.group(1)}", srv1)
must(int(m_resup.group(2)) >= 1, f"expected padsReopened >= 1, got {m_resup.group(2)}", srv1)
must(int(m_resup.group(3)) == 4, f"expected stockReplenished == 4 (2 p38j + 2 mosquito), got {m_resup.group(3)}", srv1)
must("[online-client] debrief outcome=Rtb" in cargo, "CargoPilot did not finish with Rtb debrief", cargo)

# 1c. Paratroop drop, rejection before softening, sector capture + airfield flip
must(
    re.search(
        r"\[online-campaign-test\] phase=paratroops-dropped peer=\d+ preSoftenReject=GarrisonTooStrong "
        r"sector=caen-sector garrison=25\.0 acceptedSticks=3 activeChutes=3",
        srv1,
    ),
    "Run 1 paratroop drop test phase missing/mismatched", srv1,
)
must(
    re.search(r"\[online-logistics\] paratroop-capture sector=caen-sector newOwner=allies capturedAirfields=1", srv1),
    "Run 1 missing paratroop capture of caen-sector + 1 airfield flip", srv1,
)

# 1d. Dynamic cycle advance (+1 day)
must(
    re.search(r"\[online-campaign\] cycle-advanced cycle=2 date=1944-06-21 winner=allies .*retreating=axis", srv1),
    "Run 1 missing cycle-advanced to cycle=2 / 1944-06-21", srv1,
)

# 1e. Clean shutdown flush + saved-state
must(re.search(r"\[online-campaign\] flushed db=\S+ cycle=2 date=1944-06-21", srv1), "Run 1 missing flushed log", srv1)
m_saved = re.search(r"\[online-campaign\] saved-state (.*)", srv1)
must(m_saved is not None, "Run 1 missing saved-state summary", srv1)
saved_state = m_saved.group(1).strip()

# Run 2 exact lossless restore
must(
    re.search(r"\[online-campaign\] mode=dynamic db=\S+ restored=true cycle=2 date=1944-06-21 sectors=6 airfields=10 links=8", srv2),
    "Run 2 missing restored=true startup line", srv2,
)
must(
    re.search(r"\[online-ops\] active op=normandy-breakout-1944 date=1944-06-21", srv2),
    "Run 2 [online-ops] active line did not report restored date 1944-06-21", srv2,
)
m_restored = re.search(r"\[online-campaign\] restored-state (.*)", srv2)
must(m_restored is not None, "Run 2 missing restored-state summary", srv2)
restored_state = m_restored.group(1).strip()

must(
    saved_state == restored_state,
    f"Lossless restore mismatch!\n  saved:    {saved_state}\n  restored: {restored_state}",
)
for expected_token in (
    "cycle=2 date=1944-06-21",
    "caen-sector:allies:",
    "caen-carpiquet:allies:",
    "gb-goodwood-aerodrome:allies:",
    ":p38j=4:mosquito-fb6=5",
    "caen-orne-bridge:hp=0.00:fm=0:bm=5:rc=0",
    "cherbourg-ammo:hp=0.50:fm=13:bm=0:rc=0",
    "axis-evreux-caen-rail:BridgeCut:tp=0",
    "axis-caen-pol-road:BridgeCut:tp=0",
    "axis-cherbourg-saint-lo-road:None:tp=50",
):
    must(expected_token in restored_state, f"Run 2 restored-state missing '{expected_token}'", restored_state)

# Run 2 wire broadcast + client packet 53 decode + captured airfield ownership verified by fresh clients!
must(
    re.search(r"\[online-logistics\] sent peer=\d+ mode=dynamic cycle=2 date=1944-06-21 airfields=10 links=8 sectors=6", srv2),
    "Run 2 did not broadcast TypeLogisticsState (53) with cycle=2 date=1944-06-21 to client", srv2,
)
must(
    re.search(
        r"\[online-logistics-client\] mode=dynamic cycle=2 date=1944-06-21 links=8 airfields=10 droppable=\d+ chutes=\d+",
        cli2_allies,
    ),
    "Run 2 Allied client did not decode TypeLogisticsState (53) into [online-logistics-client]", cli2_allies,
)
must(
    "[online-client] briefing op=normandy-breakout-1944" in cli2_allies
    and "[online-client] sortie_accepted" in cli2_allies
    and "welcome=True" in cli2_allies
    and "date=19440621" in cli2_allies,
    "Run 2 Allied client did not receive restored date=19440621 or spawn on captured caen-carpiquet", cli2_allies,
)
must(
    "spawn_accepted af=caen-carpiquet" in srv2,
    "Run 2 server did not accept Allied spawn at captured caen-carpiquet", srv2,
)
must(
    "[online-client] sortie_rejected reason=WrongCoalition" in cli2_axis
    and "spawn_rejected reason=WrongCoalition" in srv2,
    "Run 2 did not reject Axis spawn at Allies-captured caen-carpiquet with WrongCoalition", cli2_axis + "\n" + srv2,
)

print(
    f"Dynamic campaign E2E verified: resupply=({m_resup.group(1)}% +{m_resup.group(3)} stock, "
    f"{m_resup.group(2)} pad reopened), paratroop-capture=(caen-sector+caen-carpiquet->allies), "
    f"cycle=2 date=1944-06-21 lossless restart restore=EXACT."
)
PY

mode_label="flat"
[ "${#globe_args[@]}" -gt 0 ] && mode_label="globe"
echo "online campaign persistence test passed ($mode_label)"
