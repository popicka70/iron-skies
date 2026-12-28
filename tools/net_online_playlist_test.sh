#!/usr/bin/env bash
# Hermetic headless end-to-end 6-Theatre Operation Playlist, Admin Rotation & OIDC Pilot Logbook
# persistence test (ADR-0063 Phase 4 / Spec 0130).
#
# Uses only system openssl + Python stdlib to mint synthetic RSA-2048 JWKS and signed RS256 JWTs
# (zero outbound HTTP, zero pip installs).
#
# Verifies:
#   0a. Invalid --operation-playlist fails closed (non-zero exit).
#   0b. --operation-playlist default-playlist.json --operation kursk-belgorod-1943 starts on Kursk.
#   1. Server Run 1 (--operation-playlist default-playlist.json --auth oidc --campaign-db "$TMP/campaign.db"):
#      - Starts on battle-of-britain-1940 (1940-08-15, 11-op playlist).
#      - Connects real Owner OIDC client + Regular Player OIDC client over ENet.
#      - Owner spawns real spitfire-mk2a at raf-biggin-hill and completes RTB sortie.
#      - Owner sets squadron tag RAF303 via TypeLogbookAction (55); invalid tag rejected without clobbering.
#      - Friendly-fire anti-padding (ADR-0038) deducts score and never inflates airKills.
#      - Regular Player OidcAdminOp.NextOperation is REJECTED (AccessDenied); unknown SwitchOperation REJECTED.
#      - Owner OidcAdminOp.NextOperation rotates battle-of-britain-1940 -> el-alamein-1942 (1942-10-23, desert-clear)
#        and broadcasts refreshed briefing + session time to BOTH live clients.
#      - Owner OidcAdminOp.SwitchOperation("defense-of-the-reich-1945") switches to 1945-03-15
#        (03-alpine-pyrenees-wave-deck) and broadcasts to BOTH live clients.
#      - Clean SIGTERM shutdown flushes "$campaign_db.logbook".
#   2. Server Run 2 (WITHOUT --online-test-playlist-scenario, pointing at SAME --campaign-db / --access-file):
#      - Loads persisted OIDC Pilot Logbook (2 pilots), reconnects Owner OIDC client, and serves restored
#        RAF303 tag, sorties=1, rtb=1, score=50, leaderboard=2, playlistOps=6 with ZERO raw email leaks
#        in wire packets, logs, or persisted logbook bytes.
#
# Usage: ./tools/net_online_playlist_test.sh [port]   (uses port, port+1, port+2)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export XDG_DATA_HOME="${XDG_DATA_HOME:-$root/build/gates/xdg}"
mkdir -p "$XDG_DATA_HOME"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_online_playlist_test

port="${1:-7865}"
port2="$((port + 1))"
port3="$((port + 2))"
issuer="https://issuer.test"
client_id="iron-skies-playlist-test"
tmpdir="/tmp/iron-skies-playlist-test-$$"
rm -rf "$tmpdir"
mkdir -p "$tmpdir"

jwks_json="$tmpdir/jwks.json"
access_json="$tmpdir/access.json"
campaign_db="$tmpdir/campaign.db"
logbook_db="$campaign_db.logbook"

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

# Mint synthetic RSA-2048 JWKS and signed RS256 JWTs for Owner + Regular Player (hermetic, stdlib only).
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$tmpdir/key.pem" >/dev/null 2>&1
openssl pkey -in "$tmpdir/key.pem" -pubout -outform DER -out "$tmpdir/pub.der" >/dev/null 2>&1

python3 - "$tmpdir" "$issuer" "$client_id" <<'PY'
import base64
import json
import subprocess
import sys
import time
from pathlib import Path

tmpdir = Path(sys.argv[1])
issuer = sys.argv[2]
client_id = sys.argv[3]
kid = "playlist-test-rsa-1"


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def read_der_tlv(buf: bytes, off: int):
    tag = buf[off]
    off += 1
    first = buf[off]
    off += 1
    if first < 0x80:
        length = first
    else:
        nbytes = first & 0x7F
        length = int.from_bytes(buf[off : off + nbytes], "big")
        off += nbytes
    return tag, buf[off : off + length], off + length


spki = (tmpdir / "pub.der").read_bytes()
tag, body, _ = read_der_tlv(spki, 0)
assert tag == 0x30
_, _, pos = read_der_tlv(body, 0)
tag, bitstr, _ = read_der_tlv(body, pos)
assert tag == 0x03 and bitstr[0] == 0x00
tag, rsa_seq, _ = read_der_tlv(bitstr[1:], 0)
assert tag == 0x30
tag, n_raw, pos = read_der_tlv(rsa_seq, 0)
assert tag == 0x02
tag, e_raw, _ = read_der_tlv(rsa_seq, pos)
assert tag == 0x02

jwks = {
    "keys": [
        {
            "kty": "RSA",
            "use": "sig",
            "alg": "RS256",
            "kid": kid,
            "n": b64u(n_raw.lstrip(b"\x00")),
            "e": b64u(e_raw.lstrip(b"\x00")),
        }
    ]
}
(tmpdir / "jwks.json").write_text(json.dumps(jwks, indent=2) + "\n", encoding="utf-8")


def mint_jwt(filename: str, claims: dict) -> None:
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    signing_input = (
        f"{b64u(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{b64u(json.dumps(claims, separators=(',', ':')).encode('utf-8'))}"
    ).encode("ascii")
    sig = subprocess.check_output(
        ["openssl", "dgst", "-sha256", "-sign", str(tmpdir / "key.pem")],
        input=signing_input,
    )
    (tmpdir / filename).write_text(signing_input.decode("ascii") + "." + b64u(sig) + "\n", encoding="utf-8")


now = int(time.time())
mint_jwt(
    "owner.jwt",
    {
        "iss": issuer,
        "sub": "owner-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "owner@example.test",
        "email_verified": True,
        "given_name": "OwnerLead",
    },
)
mint_jwt(
    "player1.jwt",
    {
        "iss": issuer,
        "sub": "player1-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "player1@example.test",
        "email_verified": True,
        "given_name": "WingPlayer",
    },
)
PY

owner_jwt="$tmpdir/owner.jwt"
player1_jwt="$tmpdir/player1.jwt"

# 0a. Invalid --operation-playlist fails closed.
bad_pl_log="$tmpdir/bad-playlist.log"
set +e
timeout 45 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port3" --discovery-port 0 \
  --operation-playlist nonexistent-playlist.json \
  >"$bad_pl_log" 2>&1
bad_rc=$?
set -e
if [ "$bad_rc" -eq 0 ] || grep -q "server listening" "$bad_pl_log"; then
  echo "server unexpectedly accepted invalid --operation-playlist (rc=$bad_rc):" >&2
  cat "$bad_pl_log" >&2
  exit 1
fi

# 0b. --operation-playlist default-playlist.json --operation kursk-belgorod-1943 starts on Kursk.
kursk_log="$tmpdir/kursk-start.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port3" --discovery-port 0 \
  --operation-playlist default-playlist.json \
  --operation kursk-belgorod-1943 \
  --logbook-db "$tmpdir/kursk.logbook" \
  --quit-after 2 \
  >"$kursk_log" 2>&1 || true
if ! grep -q "\[online-ops\] active op=kursk-belgorod-1943 date=1943-07-10" "$kursk_log" \
  || ! grep -q "\[online-logbook\] ready .* playlist=default-playlist ops=11 activeOp=kursk-belgorod-1943" "$kursk_log"; then
  echo "server with --operation-playlist + --operation kursk-belgorod-1943 did not start cleanly on Kursk:" >&2
  cat "$kursk_log" >&2
  exit 1
fi

# --- Server Run 1: 11-op playlist + OIDC auth + live rotation + logbook persistence ---
srv1_log="$tmpdir/srv1.log"
owner1_log="$tmpdir/owner1.log"
player1_log="$tmpdir/player1.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 \
  --operation-playlist default-playlist.json \
  --auth oidc \
  --oidc-issuer "$issuer" \
  --oidc-client-id "$client_id" \
  --oidc-jwks-file "$jwks_json" \
  --access-file "$access_json" \
  --oidc-owner "owner@example.test" \
  --campaign-db "$campaign_db" \
  --online-test-playlist-scenario \
  "${globe_args[@]}" \
  >"$srv1_log" 2>&1 &
srv1_pid=$!
pids+=("$srv1_pid")

if ! wait_for_log "$srv1_log" "\[online-ops\] active op=battle-of-britain-1940" 120; then
  echo "Run 1 server did not become active on battle-of-britain-1940:" >&2
  cat "$srv1_log" >&2
  exit 1
fi

# Launch Regular Player OIDC client (stays in Ready Room to receive all 3 theatre briefings).
timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --oidc-token-file "$player1_jwt" --callsign WingPlayer \
  --net-test 22 --headless-client \
  >"$player1_log" 2>&1 &
player1_pid=$!
pids+=("$player1_pid")

# Launch Owner OIDC client (completes a real spitfire-mk2a RTB sortie at raf-biggin-hill, then receives rotations).
timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --oidc-token-file "$owner_jwt" --callsign OwnerLead \
  --online-sortie "allies|raf-biggin-hill|runway|spitfire-mk2a||0.7" \
  --online-finish-sortie 2 \
  --net-test 22 --headless-client \
  >"$owner1_log" 2>&1 &
owner1_pid=$!
pids+=("$owner1_pid")

if ! wait_for_log "$srv1_log" "\[online-playlist-test\] phase=complete" 120; then
  echo "Run 1 playlist/logbook scenario did not reach phase=complete:" >&2
  echo "--- owner1 ---" >&2
  tail -40 "$owner1_log" >&2 || true
  echo "--- player1 ---" >&2
  tail -40 "$player1_log" >&2 || true
  echo "--- srv1 ---" >&2
  tail -80 "$srv1_log" >&2 || true
  exit 1
fi

# Wait briefly for both clients to receive the final defense-of-the-reich-1945 briefing & logbook snapshot, then let them finish.
wait_for_log "$owner1_log" "\[online-client\] briefing op=defense-of-the-reich-1945" 30 || true
wait_for_log "$owner1_log" "\[online-logbook-client\] callsign=OwnerLead tag=RAF303 .* activeOp=defense-of-the-reich-1945" 30 || true
wait_for_log "$player1_log" "\[online-client\] briefing op=defense-of-the-reich-1945" 30 || true
wait_for_log "$player1_log" "\[online-logbook-client\] callsign=WingPlayer .* activeOp=defense-of-the-reich-1945" 30 || true
wait "$owner1_pid" || true
wait "$player1_pid" || true

# Clean SIGTERM shutdown flushes $logbook_db cleanly to disk.
stop_server_gracefully "$srv1_pid" "$srv1_log"

if [ ! -s "$logbook_db" ]; then
  echo "Run 1 did not produce non-empty logbook file at $logbook_db:" >&2
  tail -40 "$srv1_log" >&2
  exit 1
fi

# --- Server Run 2: Cold restart WITHOUT --online-test-playlist-scenario ---
srv2_log="$tmpdir/srv2.log"
owner2_log="$tmpdir/owner2.log"

stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port2" --discovery-port 0 \
  --operation-playlist default-playlist.json \
  --auth oidc \
  --oidc-issuer "$issuer" \
  --oidc-client-id "$client_id" \
  --oidc-jwks-file "$jwks_json" \
  --access-file "$access_json" \
  --campaign-db "$campaign_db" \
  "${globe_args[@]}" \
  >"$srv2_log" 2>&1 &
srv2_pid=$!
pids+=("$srv2_pid")

if ! wait_for_log "$srv2_log" "\[online-ops\] active op=battle-of-britain-1940" 120; then
  echo "Run 2 server did not start:" >&2
  cat "$srv2_log" >&2
  exit 1
fi

# Reconnect Owner OIDC client and verify persisted logbook snapshot is served cleanly.
timeout 90 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port2" "${globe_args[@]}" \
  --oidc-token-file "$owner_jwt" --callsign OwnerLead \
  --net-test 6 --headless-client \
  >"$owner2_log" 2>&1 || true

# Verify post-rotation airfield grading: switch Run 2 live from battle-of-britain-1940 (1940-08-15)
# to el-alamein-1942 (1942-10-23) via Ready Room OIDC admin and spawn cleanly on LG104 runway.
owner2_rot_log="$tmpdir/owner2-rot.log"
owner2_spawn_log="$tmpdir/owner2-spawn.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port2" "${globe_args[@]}" \
  --oidc-token-file "$owner_jwt" --callsign OwnerLead \
  --oidc-admin-cmd "switch-op|el-alamein-1942" \
  --net-test 4 --headless-client \
  >"$owner2_rot_log" 2>&1 || true

wait_for_log "$srv2_log" "\[online-playlist\] switched op=el-alamein-1942" 30 || true

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port2" "${globe_args[@]}" \
  --oidc-token-file "$owner_jwt" --callsign OwnerLead \
  --online-sortie "allies|airfield-el-alamein-lg104|runway|hurricane-mk2b||0.7" \
  --net-test 4 --headless-client \
  >"$owner2_spawn_log" 2>&1 || true

stop_server_gracefully "$srv2_pid" "$srv2_log"

# --- Full verification across Run 1, Run 2, client logs, and persisted logbook binary ---
python3 - "$srv1_log" "$owner1_log" "$player1_log" "$srv2_log" "$owner2_log" "$owner2_spawn_log" "$logbook_db" "$issuer" <<'PY'
import re
import sys

srv1_p, owner1_p, player1_p, srv2_p, owner2_p, owner2_spawn_p, logbook_p, issuer = sys.argv[1:9]
srv1 = open(srv1_p, encoding="utf-8", errors="replace").read()
owner1 = open(owner1_p, encoding="utf-8", errors="replace").read()
player1 = open(player1_p, encoding="utf-8", errors="replace").read()
srv2 = open(srv2_p, encoding="utf-8", errors="replace").read()
owner2 = open(owner2_p, encoding="utf-8", errors="replace").read()
owner2_spawn = open(owner2_spawn_p, encoding="utf-8", errors="replace").read()
logbook_raw = open(logbook_p, "rb").read()


def must(cond, msg, dump=""):
    if not cond:
        print(f"FAIL: {msg}", file=sys.stderr)
        if dump:
            print(dump[-2500:], file=sys.stderr)
        sys.exit(1)


# 1. Run 1 startup, OIDC auth, initial Battle of Britain briefing & snapshot (playlistOps=11)
must(
    "[online-ops] active op=battle-of-britain-1940 date=1940-08-15" in srv1,
    "Run 1 did not start on battle-of-britain-1940 (1940-08-15)", srv1,
)
must(
    re.search(r"\[online-logbook\] ready db=\S+ loaded=False pilots=0 .* playlist=default-playlist ops=11 activeOp=battle-of-britain-1940", srv1),
    "Run 1 missing expected [online-logbook] ready line", srv1,
)
must(
    f"[oidc] peer=" in srv1 and f"authenticated id={issuer}|owner-sub role=owner callsign=OwnerLead" in srv1,
    "Run 1 did not authenticate OwnerLead as owner", srv1,
)
must(
    f"authenticated id={issuer}|player1-sub role=player callsign=WingPlayer" in srv1,
    "Run 1 did not authenticate WingPlayer as player", srv1,
)
must(
    re.search(r"\[online-logbook\] snapshot_sent peer=\d+ callsign=OwnerLead .* playlistOps=11 activeIdx=0", srv1),
    "Run 1 did not send initial TypeLogbookSnapshot (playlistOps=11, activeIdx=0) to OwnerLead", srv1,
)
must(
    re.search(r"\[online-logbook\] snapshot_sent peer=\d+ callsign=WingPlayer .* playlistOps=11 activeIdx=0", srv1),
    "Run 1 did not send initial TypeLogbookSnapshot (playlistOps=11, activeIdx=0) to WingPlayer", srv1,
)

# 2. Real Owner sortie completion + RAF303 squadron tag + anti-padding FF check
must(
    re.search(r"\[online-ops\] peer=\d+ spawn_accepted af=raf-biggin-hill kind=RunwayThreshold slot=\d+ ac=spitfire-mk2a", srv1),
    "Run 1 OwnerLead did not spawn spitfire-mk2a at raf-biggin-hill", srv1,
)
must(
    "[online-client] debrief outcome=Rtb" in owner1,
    "Run 1 OwnerLead did not complete RTB sortie", owner1,
)
must(
    re.search(r"\[online-logbook\] tag_updated peer=\d+ callsign=OwnerLead tag=RAF303 persistent=True", srv1),
    "Run 1 OwnerLead squadron tag RAF303 update missing", srv1,
)
must(
    "[online-playlist-test] phase=rotated-next invalidTagRejected=True op=el-alamein-1942" in srv1,
    "Run 1 invalid tag rejection / rotated-next phase mismatch", srv1,
)
must(
    "[online-playlist-test] phase=complete ownerTag=RAF303 ownerSorties=1 ownerRtb=1 ownerScore=50 "
    "playerAirKills=0 playerFfKills=1 playerScore=-250 wireClean=True playlistOps=11 activeIdx=5" in srv1,
    "Run 1 phase=complete logbook/anti-padding/wireClean assertions failed", srv1,
)

# 3. RBAC enforcement + Owner NextOperation & SwitchOperation across theatres
must(
    f"[oidc-admin] actor={issuer}|player1-sub op=NextOperation target= ok=False msg=AccessDenied: admin role required." in srv1,
    "Regular Player NextOperation was not rejected with AccessDenied", srv1,
)
must(
    f"[oidc-admin] actor={issuer}|owner-sub op=SwitchOperation target=nonexistent-op ok=False" in srv1,
    "Unknown SwitchOperation target was not rejected with ok=False", srv1,
)
must(
    f"[oidc-admin] actor={issuer}|owner-sub op=NextOperation target= ok=True msg=Switched operation to el-alamein-1942." in srv1,
    "Owner NextOperation did not succeed to el-alamein-1942", srv1,
)
must(
    "[online-playlist] switched op=el-alamein-1942 index=2/11 date=1942-10-23 weather=desert-clear byAdmin=OwnerLead" in srv1,
    "Run 1 missing [online-playlist] switched line for el-alamein-1942", srv1,
)
must(
    f"[oidc-admin] actor={issuer}|owner-sub op=SwitchOperation target=defense-of-the-reich-1945 ok=True msg=Switched operation to defense-of-the-reich-1945." in srv1,
    "Owner SwitchOperation to defense-of-the-reich-1945 did not succeed", srv1,
)
must(
    "[online-playlist] switched op=defense-of-the-reich-1945 index=6/11 date=1945-03-15 weather=03-alpine-pyrenees-wave-deck byAdmin=OwnerLead" in srv1,
    "Run 1 missing [online-playlist] switched line for defense-of-the-reich-1945", srv1,
)

# 4. BOTH live connected clients received all 3 theatre briefings & dates AND decoded Packet 54 logbook snapshots over ENet!
for label, clog in (("owner1", owner1), ("player1", player1)):
    for expected in (
        "[online-client] briefing op=battle-of-britain-1940",
        "[online-client] briefing op=el-alamein-1942",
        "[online-client] briefing op=defense-of-the-reich-1945",
        "date=19400815",
        "date=19421023",
        "date=19450315",
    ):
        must(expected in clog, f"{label} missing '{expected}' after live playlist rotation", clog)

must(
    "[online-logbook-client] callsign=OwnerLead tag=RAF303 sorties=1 score=50 leaderboard=2 playlistOps=11 activeOp=defense-of-the-reich-1945"
    in owner1,
    "Run 1 owner1 missing decoded [online-logbook-client] packet 54 snapshot with RAF303 tag, sorties=1, score=50, activeOp=defense-of-the-reich-1945",
    owner1,
)
must(
    re.search(r"\[online-logbook-client\] callsign=WingPlayer .* playlistOps=11 activeOp=defense-of-the-reich-1945", player1),
    "Run 1 player1 missing decoded [online-logbook-client] packet 54 snapshot with playlistOps=11",
    player1,
)

# 5. Clean SIGTERM flush + Server Run 2 lossless restart restore
must(
    re.search(r"\[online-logbook\] flushed db=\S+ persistentPilots=2", srv1),
    "Run 1 missing clean SIGTERM [online-logbook] flushed log", srv1,
)
must(
    re.search(r"\[online-logbook\] ready db=\S+ loaded=True pilots=2 .* playlist=default-playlist ops=11 activeOp=battle-of-britain-1940", srv2),
    "Run 2 did not load persisted logbook with 2 pilots", srv2,
)
must(
    re.search(
        r"\[online-logbook\] snapshot_sent peer=\d+ callsign=OwnerLead tag=RAF303 persistent=True "
        r"sorties=1 rtb=1 airKills=0 ffKills=0 score=50 leaderboard=2 playlistOps=11 activeIdx=0",
        srv2,
    ),
    "Run 2 did not restore and broadcast OwnerLead's persisted RAF303/sorties=1/rtb=1/score=50 logbook", srv2,
)
must(
    "[online-client] briefing op=battle-of-britain-1940" in owner2,
    "Run 2 reconnected OwnerLead did not receive battle-of-britain-1940 briefing", owner2,
)
must(
    "[online-logbook-client] callsign=OwnerLead tag=RAF303 sorties=1 score=50 leaderboard=2 playlistOps=11 activeOp=battle-of-britain-1940"
    in owner2,
    "Run 2 reconnected owner2 missing decoded [online-logbook-client] packet 54 snapshot with restored RAF303 tag & sorties=1",
    owner2,
)
must(
    "[online-playlist] switched op=el-alamein-1942 index=2/11 date=1942-10-23 weather=desert-clear byAdmin=OwnerLead" in srv2,
    "Run 2 live Ready-Room OIDC admin switch to el-alamein-1942 failed",
    srv2,
)
must(
    "[net-test] aircraft=hurricane-mk2b health=1150 " in owner2_spawn,
    "Run 2 post-rotation spawn at airfield-el-alamein-lg104 runway did not survive at full health=1150",
    owner2_spawn,
)

# 6. Privacy / zero raw email leak checks across ALL logs and persisted logbook binary
for label, text in (("srv1", srv1), ("owner1", owner1), ("player1", player1), ("srv2", srv2), ("owner2", owner2)):
    for forbidden in ("owner@example.test", "player1@example.test"):
        must(forbidden not in text, f"PRIVACY LEAK: '{forbidden}' found in {label} log!")
for label, text in (("owner1", owner1), ("player1", player1), ("owner2", owner2)):
    for forbidden in ("owner-sub", "player1-sub"):
        must(forbidden not in text, f"PRIVACY LEAK: raw sub '{forbidden}' found in {label} client log!")
for line in (srv1 + "\n" + srv2).splitlines():
    if "[online-logbook]" in line or "[online-playlist]" in line:
        for forbidden in ("owner-sub", "player1-sub", "@example.test"):
            must(forbidden not in line, f"PRIVACY LEAK in public server line: {line}")
for forbidden_b in (b"owner@example.test", b"player1@example.test"):
    must(forbidden_b not in logbook_raw, f"PRIVACY LEAK: {forbidden_b!r} found in persisted .logbook file!")

print(
    "Playlist & OIDC logbook E2E verified: 11-op playlist boot, kursk start override, "
    "OIDC RAF303 tag + invalid-tag guard, FF anti-padding (airKills=0, score=-250), "
    "RBAC AccessDenied + Owner rotation (BoB 1940 -> El Alamein 1942 -> Defense of the Reich 1945) "
    "broadcast to 2 live clients, SIGTERM flush -> Run 2 lossless restore, zero email/sub leaks."
)
PY

mode_label="flat"
[ "${#globe_args[@]}" -gt 0 ] && mode_label="globe"
echo "online playlist & OIDC logbook test passed ($mode_label)"
