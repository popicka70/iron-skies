#!/usr/bin/env bash
# Hermetic headless end-to-end verification of Spec 0143 Online Mission Variety & Co-op Mode:
#   1. Fail-closed CLI validation (--play-mode arcade, --coop-side mars, --play-mode pvp --coop-side allies).
#   2. Co-op Bomber Swarm Defense (blitz-london-swarm-defense-1940, OIDC auth):
#      - Boots in mode=coop profile=bomber_swarm_defense coopSide=allies with multi-wave AI bomber swarm.
#      - Rejects AI-only coalition spawn (axis) with CoalitionAiOnly.
#      - Accepts airborne scramble Air-Gate spawn for defender (allies, spitfire-mk2a).
#      - Rejects Regular Player SetPlayMode RPC with AccessDenied.
#      - Owner live SetPlayMode(pvp) unlocks Competitive mode -> Axis spawn now succeeds!
#   3. Fast-Paced Air Combat (channel-fighter-sweep-1944, Competitive PvP):
#      - Boots mode=pvp profile=fast_air_combat with bombers=0.
#      - Both Allied (spitfire-mk9) and Axis (fw190-a8) clients spawn airborne via Air Gates cleanly.
#   4. Long-Range Strategic Bomber (big-week-strategic-raids-1944):
#      - Boots mode=pvp profile=long_range_bomber.
#      - Heavy bomber (b17g, 12x500lb) spawns airborne via North Sea Air Gate cleanly at high altitude.
#
# Usage: ./tools/net_online_variety_coop_test.sh [base_port]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export XDG_DATA_HOME="${XDG_DATA_HOME:-$root/build/gates/xdg}"
mkdir -p "$XDG_DATA_HOME"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_online_variety_coop_test

base_port="${1:-7875}"
p_coop="$base_port"
p_fast="$((base_port + 1))"
p_bomber="$((base_port + 2))"
p_bad="$((base_port + 3))"

issuer="https://issuer.test"
client_id="iron-skies-coop-test"
tmpdir="/tmp/iron-skies-variety-coop-test-$$"
rm -rf "$tmpdir"
mkdir -p "$tmpdir"

jwks_json="$tmpdir/jwks.json"
access_json="$tmpdir/access.json"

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
  local file="$1" pattern="$2" tries="${3:-120}"
  for _ in $(seq 1 "$tries"); do
    if grep -Eq "$pattern" "$file" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

stop_server() {
  local pid="$1"
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null || true
    for _ in $(seq 1 30); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.2
    done
    kill -KILL "$pid" 2>/dev/null || true
  fi
  wait "$pid" 2>/dev/null || true
}

# Mint hermetic RSA-2048 JWKS + signed RS256 JWTs for Owner and Player.
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$tmpdir/key.pem" >/dev/null 2>&1
openssl pkey -in "$tmpdir/key.pem" -pubout -outform DER -out "$tmpdir/pub.der" >/dev/null 2>&1

python3 - "$tmpdir" "$issuer" "$client_id" <<'PY'
import base64, json, subprocess, sys, time
from pathlib import Path

tmpdir, issuer, client_id = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
kid = "coop-test-rsa-1"

def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def read_der_tlv(buf: bytes, off: int):
    tag = buf[off]; off += 1
    first = buf[off]; off += 1
    if first < 0x80:
        length = first
    else:
        nbytes = first & 0x7F
        length = int.from_bytes(buf[off:off+nbytes], "big")
        off += nbytes
    return tag, buf[off:off+length], off + length

spki = (tmpdir / "pub.der").read_bytes()
_, body, _ = read_der_tlv(spki, 0)
_, _, pos = read_der_tlv(body, 0)
_, bitstr, _ = read_der_tlv(body, pos)
_, rsa_seq, _ = read_der_tlv(bitstr[1:], 0)
_, n_raw, pos = read_der_tlv(rsa_seq, 0)
_, e_raw, _ = read_der_tlv(rsa_seq, pos)

jwks = {"keys": [{"kty": "RSA", "use": "sig", "alg": "RS256", "kid": kid,
                  "n": b64u(n_raw.lstrip(b"\x00")), "e": b64u(e_raw.lstrip(b"\x00"))}]}
(tmpdir / "jwks.json").write_text(json.dumps(jwks) + "\n", encoding="utf-8")

def mint(name: str, sub: str, email: str, given: str) -> None:
    now = int(time.time())
    hdr = {"alg": "RS256", "typ": "JWT", "kid": kid}
    claims = {"iss": issuer, "sub": sub, "aud": client_id, "iat": now - 10, "exp": now + 3600,
              "email": email, "email_verified": True, "given_name": given}
    si = f"{b64u(json.dumps(hdr, separators=(',', ':')).encode())}.{b64u(json.dumps(claims, separators=(',', ':')).encode())}".encode()
    sig = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", str(tmpdir / "key.pem")], input=si)
    (tmpdir / name).write_text(si.decode() + "." + b64u(sig) + "\n", encoding="utf-8")

mint("owner.jwt", "owner-sub", "owner@example.test", "SqnOwner")
mint("player.jwt", "player-sub", "player@example.test", "WingPilot")
PY

owner_jwt="$tmpdir/owner.jwt"
player_jwt="$tmpdir/player.jwt"

# --- 1. Fail-closed CLI checks ---
for bad_case in \
  "--operation channel-fighter-sweep-1944 --play-mode arcade" \
  "--operation blitz-london-swarm-defense-1940 --coop-side mars" \
  "--operation blitz-london-swarm-defense-1940 --play-mode pvp --coop-side allies"; do
  bad_log="$tmpdir/bad-cli.log"
  set +e
  # shellcheck disable=SC2086
  timeout 40 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
    --server --port "$p_bad" --discovery-port 0 $bad_case >"$bad_log" 2>&1
  rc=$?
  set -e
  if [ "$rc" -eq 0 ] || grep -q "server listening" "$bad_log"; then
    echo "FAIL: server unexpectedly accepted invalid args: $bad_case (rc=$rc)" >&2
    cat "$bad_log" >&2
    exit 1
  fi
done

# --- 2. Co-op Bomber Swarm Defense (blitz-london-swarm-defense-1940) + live SetPlayMode(pvp) ---
srv_coop_log="$tmpdir/srv-coop.log"
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$p_coop" --discovery-port 0 \
  --operation blitz-london-swarm-defense-1940 \
  --auth oidc \
  --oidc-issuer "$issuer" \
  --oidc-client-id "$client_id" \
  --oidc-jwks-file "$jwks_json" \
  --access-file "$access_json" \
  --oidc-owner "owner@example.test" \
  --logbook-db "$tmpdir/coop.logbook" \
  --online-test-fast-timers \
  "${globe_args[@]}" \
  >"$srv_coop_log" 2>&1 &
srv_coop_pid=$!
pids+=("$srv_coop_pid")

if ! wait_for_log "$srv_coop_log" "\[online-ops\] active op=blitz-london-swarm-defense-1940 .* mode=coop profile=bomber_swarm_defense pace=fast coopSide=allies" 120; then
  echo "FAIL: Co-op swarm defense server did not start cleanly:" >&2
  cat "$srv_coop_log" >&2
  exit 1
fi

# 2a. Player attempting AI-only coalition (axis) must be rejected with CoalitionAiOnly.
c_reject_log="$tmpdir/c-reject.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_coop" "${globe_args[@]}" \
  --oidc-token-file "$player_jwt" --callsign WingPilot \
  --online-sortie "axis|saint-omer-longuenesse|runway|bf109-f2||0.7" \
  --net-test 4 --headless-client \
  >"$c_reject_log" 2>&1 || true

# 2b. Defender spawns airborne via RAF Biggin Hill Air Gate + Regular Player SetPlayMode(pvp) is rejected.
c_defend_log="$tmpdir/c-defend.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_coop" "${globe_args[@]}" \
  --oidc-token-file "$player_jwt" --callsign WingPilot \
  --online-sortie "allies|raf-biggin-hill|air_gate|spitfire-mk2a||0.7" \
  --oidc-admin-cmd "set-play-mode|pvp" \
  --net-test 5 --headless-client \
  >"$c_defend_log" 2>&1 || true

# 2c. Owner switches live server to Competitive (PvP).
c_owner_mode_log="$tmpdir/c-owner-mode.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_coop" "${globe_args[@]}" \
  --oidc-token-file "$owner_jwt" --callsign SqnOwner \
  --oidc-admin-cmd "set-play-mode|pvp" \
  --net-test 4 --headless-client \
  >"$c_owner_mode_log" 2>&1 || true

wait_for_log "$srv_coop_log" "\[online-ops\] play_mode_switched op=blitz-london-swarm-defense-1940 mode=pvp" 30 || true

# 2d. After switching to PvP, Axis sortie is now ACCEPTED!
c_axis_ok_log="$tmpdir/c-axis-ok.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_coop" "${globe_args[@]}" \
  --oidc-token-file "$player_jwt" --callsign WingPilot \
  --online-sortie "axis|saint-omer-longuenesse|air_gate|bf109-f2||0.7" \
  --net-test 4 --headless-client \
  >"$c_axis_ok_log" 2>&1 || true

stop_server "$srv_coop_pid"

# --- 3. Fast-Paced Air Combat (channel-fighter-sweep-1944, PvP, both sides Air-Gate spawn) ---
srv_fast_log="$tmpdir/srv-fast.log"
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$p_fast" --discovery-port 0 \
  --operation channel-fighter-sweep-1944 \
  --logbook-db "$tmpdir/fast.logbook" \
  --online-test-fast-timers \
  "${globe_args[@]}" \
  >"$srv_fast_log" 2>&1 &
srv_fast_pid=$!
pids+=("$srv_fast_pid")

if ! wait_for_log "$srv_fast_log" "\[online-ops\] active op=channel-fighter-sweep-1944 .* mode=pvp profile=fast_air_combat pace=fast" 120; then
  echo "FAIL: Fast Air Combat server did not start cleanly:" >&2
  cat "$srv_fast_log" >&2
  exit 1
fi

c_fast_allies_log="$tmpdir/c-fast-allies.log"
c_fast_axis_log="$tmpdir/c-fast-axis.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_fast" "${globe_args[@]}" \
  --callsign SpitOne --online-sortie "allies|raf-manston|air_gate|spitfire-mk9||0.7" \
  --online-request-vector 1.5 --net-test 6 --headless-client >"$c_fast_allies_log" 2>&1 &
p1=$!; pids+=("$p1")
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_fast" "${globe_args[@]}" \
  --callsign FwOne --online-sortie "axis|be-koksijde-air-base|air_gate|fw190-a8||0.7" \
  --net-test 6 --headless-client >"$c_fast_axis_log" 2>&1 &
p2=$!; pids+=("$p2")
wait "$p1" || true
wait "$p2" || true
stop_server "$srv_fast_pid"

# --- 4. Long-Range Heavy Bomber (big-week-strategic-raids-1944, b17g North Sea Air Gate) ---
srv_bomber_log="$tmpdir/srv-bomber.log"
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$p_bomber" --discovery-port 0 \
  --operation big-week-strategic-raids-1944 \
  --logbook-db "$tmpdir/bomber.logbook" \
  --online-test-fast-timers \
  "${globe_args[@]}" \
  >"$srv_bomber_log" 2>&1 &
srv_bomber_pid=$!
pids+=("$srv_bomber_pid")

if ! wait_for_log "$srv_bomber_log" "\[online-ops\] active op=big-week-strategic-raids-1944 .* mode=pvp profile=long_range_bomber pace=long_term" 120; then
  echo "FAIL: Long-Range Bomber server did not start cleanly:" >&2
  cat "$srv_bomber_log" >&2
  exit 1
fi

c_b17_log="$tmpdir/c-b17.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$p_bomber" "${globe_args[@]}" \
  --callsign FortressLead --online-sortie "allies|usaaf-bassingbourn|air_gate|b17g|12x500lb|0.85" \
  --online-request-vector 1.5 --net-test 6 --headless-client >"$c_b17_log" 2>&1 || true
stop_server "$srv_bomber_pid"

# --- Assert all outcomes ---
python3 - "$srv_coop_log" "$c_reject_log" "$c_defend_log" "$c_axis_ok_log" \
          "$srv_fast_log" "$c_fast_allies_log" "$c_fast_axis_log" \
          "$srv_bomber_log" "$c_b17_log" "$issuer" <<'PY'
import re, sys

(srv_coop, c_rej, c_def, c_axis_ok,
 srv_fast, c_fa, c_fx,
 srv_bomb, c_b17) = [open(p, encoding="utf-8", errors="replace").read() for p in sys.argv[1:10]]
issuer = sys.argv[10]

def must(cond, msg, dump=""):
    if not cond:
        print(f"FAIL: {msg}", file=sys.stderr)
        if dump:
            print(dump[-2500:], file=sys.stderr)
        sys.exit(1)

# Co-op swarm defense checks
must("reason=CoalitionAiOnly" in srv_coop and "sortie_rejected reason=CoalitionAiOnly" in c_rej,
     "Co-op mode did not reject AI-only Axis coalition with CoalitionAiOnly", srv_coop + "\n---CLIENT---\n" + c_rej)
must("spawn_accepted af=raf-biggin-hill kind=AirSpawnGate" in srv_coop and "sortie_accepted" in c_def,
     "Co-op defender airborne Air-Gate spawn at raf-biggin-hill failed", srv_coop + "\n---CLIENT---\n" + c_def)
must(re.search(r"\[online-ai\] budget humans=\d+ cap=\d+ bombers=(1[2-8]|[89])", srv_coop),
     "Co-op swarm defense did not budget >= 8 bombers", srv_coop)
must(f"[oidc-admin] actor={issuer}|player-sub op=SetPlayMode target=pvp ok=False msg=AccessDenied" in srv_coop,
     "Regular Player SetPlayMode was not rejected with AccessDenied", srv_coop)
must(f"[oidc-admin] actor={issuer}|owner-sub op=SetPlayMode target=pvp ok=True" in srv_coop,
     "Owner SetPlayMode(pvp) did not succeed", srv_coop)
must("[online-ops] play_mode_switched op=blitz-london-swarm-defense-1940 mode=pvp coopSide=all byAdmin=SqnOwner" in srv_coop,
     "Missing play_mode_switched log line", srv_coop)
must("spawn_accepted af=saint-omer-longuenesse kind=AirSpawnGate" in srv_coop and "sortie_accepted" in c_axis_ok,
     "Post-PvP-switch Axis Air-Gate spawn failed", srv_coop + "\n---CLIENT---\n" + c_axis_ok)

# Fast Air Combat checks
must(re.search(r"\[online-ai\] budget humans=[12] cap=16 bombers=0 escorts=0 recon=0 total=16", srv_fast),
     "Fast Air Combat did not set zero bombers and 16 CAP fighters", srv_fast)
must("spawn_accepted af=raf-manston kind=AirSpawnGate" in srv_fast and "sortie_accepted" in c_fa,
     "Fast Air Combat Allied Air-Gate spawn failed", srv_fast + "\n---CLIENT---\n" + c_fa)
must("spawn_accepted af=be-koksijde-air-base kind=AirSpawnGate" in srv_fast and "sortie_accepted" in c_fx,
     "Fast Air Combat Axis Air-Gate spawn failed", srv_fast + "\n---CLIENT---\n" + c_fx)
must("[net-test] aircraft=spitfire-mk9" in c_fa and "[net-test] aircraft=fw190-a8" in c_fx,
     "Fast Air Combat clients did not survive airborne flight", c_fa + "\n---\n" + c_fx)
must("[online-client] sent manual RequestVector" in c_fa and "[online-radio-guide]" in srv_fast and "manual=True" in srv_fast,
     "Fast Air Combat manual RequestVector did not round-trip to action radio guidance", srv_fast + "\n---\n" + c_fa)
must(("[online-radio-guide]" in c_fa or "[online-gci]" in c_fa),
     "Fast Air Combat pilot did not receive player-relative radio vector", c_fa)

# Long-Range Bomber checks (including zero-Allied-EWR StrikeVector guidance!)
must("spawn_accepted af=usaaf-bassingbourn kind=AirSpawnGate" in srv_bomb and "sortie_accepted" in c_b17,
     "Long-Range Bomber B-17G Air-Gate spawn failed", srv_bomb + "\n---CLIENT---\n" + c_b17)
must("[net-test] aircraft=b17g" in c_b17,
     "B-17G did not survive airborne Air-Gate spawn in Big Week", c_b17)
must("kind=StrikeVector" in srv_bomb and "kind=StrikeVector" in c_b17,
     "Long-Range B-17G pilot did not receive StrikeVector action guidance without Allied EWR", srv_bomb + "\n---\n" + c_b17)

print("Variety, Co-op & Action Radio E2E verified: fail-closed CLI, pace tiers (fast/long_term), "
      "Co-op CoalitionAiOnly reject + defender Air-Gate + swarm budget, RBAC SetPlayMode + live PvP switch, "
      "Fast Air Combat dual Air-Gate spawns + manual RequestVector, Long-Range B-17G StrikeVector guidance.")
PY

mode_label="flat"
[ "${#globe_args[@]}" -gt 0 ] && mode_label="globe"
echo "online variety & Co-op E2E test passed ($mode_label)"
