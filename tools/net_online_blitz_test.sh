#!/usr/bin/env bash
# Hermetic headless end-to-end verification of Spec 0185 Blitz Wave Defense,
# Solomon Islands online support, live Solomons <-> Europe theatre hot-switching,
# mission-assigned aircraft enforcement, and restrained AAA:
#   1. Starts server on --operation-playlist blitz-action-playlist.json WITHOUT --theatre:
#      - Verifies server auto-selects theatre=solomons-1942 for blitz-munda-lagoon-1943,
#        mode=coop profile=blitz_wave_defense pace=blitz aaa=light coopSide=axis.
#   2. Client 1 (BlitzPilot, headless, NO --online-sortie, NO --theatre):
#      - Connects to Solomons Blitz server, hot-switches europe-1944 -> solomons-1942,
#        auto-deploys airborne in assigned a6m2 at airfield-munda-point (AirSpawnGate),
#        and flies while server spawns mixed AI GroundAttack (a20g) + BomberRaid (b25j) waves.
#   3. Client 2 (SqnOwner) triggers live admin NextOperation while Client 1 stays connected:
#      - Server hot-switches solomons-1942 -> europe-1944 into blitz-normandy-beachhead-1944
#        (mode=coop profile=blitz_wave_defense pace=blitz aaa=light coopSide=allies).
#      - Client 1 stays connected, hot-switches solomons-1942 -> europe-1944, and
#        auto-deploys airborne into newly assigned spitfire-mk9 at alg-b3-sainte-croix!
#      - Server spawns mixed Axis GroundAttack (ju87d) + BomberRaid (ju88-a4) waves.
#   4. Client 3 (OverridePilot) attempts a mismatched aircraft/runway spawn (b17g / runway):
#      - Server enforces mission-assigned aircraft & airborne gate -> spawns spitfire-mk9
#        via AirSpawnGate at alg-b3-sainte-croix cleanly.
#
# Usage: ./tools/net_online_blitz_test.sh [port]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export XDG_DATA_HOME="${XDG_DATA_HOME:-$root/build/gates/xdg}"
mkdir -p "$XDG_DATA_HOME"
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_online_blitz_test

port="${1:-7890}"
issuer="https://issuer.test"
client_id="iron-skies-blitz-test"
tmpdir="/tmp/iron-skies-blitz-test-$$"
rm -rf "$tmpdir"
mkdir -p "$tmpdir"

jwks_json="$tmpdir/jwks.json"
access_json="$tmpdir/access.json"

globe_args=()
if [ -f game/assets/terrain/europe-geodetic-1944/catalog.json ] && [ -f game/assets/terrain/solomons-geodetic-1942/catalog.json ]; then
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

# Mint hermetic RSA-2048 JWKS + signed RS256 JWTs for Owner and Players.
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$tmpdir/key.pem" >/dev/null 2>&1
openssl pkey -in "$tmpdir/key.pem" -pubout -outform DER -out "$tmpdir/pub.der" >/dev/null 2>&1

python3 - "$tmpdir" "$issuer" "$client_id" <<'PY'
import base64, json, subprocess, sys, time
from pathlib import Path

tmpdir, issuer, client_id = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
kid = "blitz-test-rsa-1"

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
mint("pilot.jwt", "pilot-sub", "pilot@example.test", "BlitzPilot")
mint("override.jwt", "override-sub", "override@example.test", "OverridePilot")
PY

owner_jwt="$tmpdir/owner.jwt"
pilot_jwt="$tmpdir/pilot.jwt"
override_jwt="$tmpdir/override.jwt"

# --- 1. Start Blitz server on blitz-action-playlist.json (starts in solomons-1942!) ---
srv_log="$tmpdir/srv-blitz.log"
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 \
  --operation-playlist blitz-action-playlist.json \
  --auth oidc \
  --oidc-issuer "$issuer" \
  --oidc-client-id "$client_id" \
  --oidc-jwks-file "$jwks_json" \
  --access-file "$access_json" \
  --oidc-owner "owner@example.test" \
  --logbook-db "$tmpdir/blitz.logbook" \
  --online-test-fast-timers \
  "${globe_args[@]}" \
  >"$srv_log" 2>&1 &
srv_pid=$!
pids+=("$srv_pid")

if ! wait_for_log "$srv_log" "\[online-ops\] active op=blitz-munda-lagoon-1943 .* mode=coop profile=blitz_wave_defense pace=blitz coopSide=axis theatre=solomons-1942 aaa=light" 120; then
  echo "FAIL: Blitz Solomons server did not start cleanly:" >&2
  cat "$srv_log" >&2
  exit 1
fi

# --- 1b. Launcher --join into Solomons Blitz server (ServerModeProbe mode=GlobeSolomons + full world BuildWorld/auto-deploy) ---
c_join_log="$tmpdir/c-join-solomons.log"
timeout 90 stdbuf -oL godot --headless --path game -- \
  --join 127.0.0.1 --port "$port" \
  --oidc-token-file "$override_jwt" --callsign JoinSolomons \
  --net-test 6 \
  >"$c_join_log" 2>&1 || true

# --- 2. Client 1 connects WITHOUT --headless-client (exercises full BuildWorld + RebuildClientVisualWorldForTheatreSwitch!) ---
c1_log="$tmpdir/c1-blitz.log"
timeout 120 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --oidc-token-file "$pilot_jwt" --callsign BlitzPilot \
  --net-test 24 \
  >"$c1_log" 2>&1 &
c1_pid=$!
pids+=("$c1_pid")

if ! wait_for_log "$c1_log" "\[online-blitz-client\] auto_deploy op=blitz-munda-lagoon-1943" 80; then
  echo "FAIL: BlitzPilot did not auto-deploy airborne in a6m2 at Munda:" >&2
  cat "$srv_log" >&2
  echo "--- CLIENT 1 ---" >&2
  cat "$c1_log" >&2
  exit 1
fi
wait_for_log "$c1_log" "\[mp\] welcome:" 40 || true

# Wait briefly for mixed Solomons AI waves (GroundAttack a20g + BomberRaid b25j) to spawn.
wait_for_log "$srv_log" "\[online-ai\] spawned .* role=GroundAttack .* ac=a20g" 40 || true
wait_for_log "$srv_log" "\[online-ai\] spawned .* role=BomberRaid .* ac=b25j" 40 || true

# --- 3. Owner rotates live Solomons -> Europe while Client 1 stays connected! ---
c_owner_log="$tmpdir/c-owner.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --oidc-token-file "$owner_jwt" --callsign SqnOwner \
  --oidc-admin-cmd "next-operation" \
  --net-test 4 --headless-client \
  >"$c_owner_log" 2>&1 || true

if ! wait_for_log "$srv_log" "\[online-ops\] active op=blitz-normandy-beachhead-1944 .* mode=coop profile=blitz_wave_defense pace=blitz coopSide=allies theatre=europe-1944 aaa=light" 60; then
  echo "FAIL: Server did not rotate Solomons -> Normandy Blitz cleanly:" >&2
  cat "$srv_log" >&2
  exit 1
fi

# Wait for Client 1 to auto-switch back to europe-1944 and auto-deploy into assigned spitfire-mk9!
wait_for_log "$srv_log" "spawn_accepted af=alg-b3-sainte-croix kind=AirSpawnGate .* ac=spitfire-mk9" 60 || true
wait_for_log "$srv_log" "\[online-ai\] spawned .* role=GroundAttack .* ac=ju87d" 40 || true
wait_for_log "$srv_log" "\[online-ai\] spawned .* role=BomberRaid .* ac=ju88-a4" 40 || true

wait "$c1_pid" || true

# --- 4. Client 3 tries to request non-assigned aircraft/runway -> server enforces mission-assigned spitfire-mk9 AirSpawnGate ---
c3_log="$tmpdir/c3-override.log"
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" "${globe_args[@]}" \
  --oidc-token-file "$override_jwt" --callsign OverridePilot \
  --online-sortie "allies|alg-a1-saint-pierre-du-mont|runway|b17g||0.7" \
  --net-test 5 --headless-client \
  >"$c3_log" 2>&1 || true

stop_server "$srv_pid"

# --- Assert all live E2E outcomes ---
python3 - "$srv_log" "$c_join_log" "$c1_log" "$c3_log" "${#globe_args[@]}" <<'PY'
import re, sys

srv = open(sys.argv[1], encoding="utf-8", errors="replace").read()
c_join = open(sys.argv[2], encoding="utf-8", errors="replace").read()
c1 = open(sys.argv[3], encoding="utf-8", errors="replace").read()
c3 = open(sys.argv[4], encoding="utf-8", errors="replace").read()
is_globe = int(sys.argv[5]) > 0

def must(cond, msg, dump=""):
    if not cond:
        print(f"FAIL: {msg}", file=sys.stderr)
        if dump:
            print(dump[-3000:], file=sys.stderr)
        sys.exit(1)

def must_no_exceptions(label, text):
    lines = text.splitlines()
    bad_idx = [
        i for i, line in enumerate(lines)
        if re.search(r"ObjectDisposedException|Unhandled|SCRIPT ERROR|System\.\w*Exception", line)
    ]
    if bad_idx:
        i0 = bad_idx[0]
        ctx = "\n".join(lines[max(0, i0 - 8):min(len(lines), i0 + 35)])
        must(False, f"{label} had {len(bad_idx)} runtime exception(s); first at line {i0 + 1}: {lines[i0]}", ctx)

must_no_exceptions("Server", srv)
must_no_exceptions("JoinSolomons client", c_join)
must_no_exceptions("Client 1 (full world theatre switch)", c1)
must_no_exceptions("Client 3", c3)

# 1. Server Solomons Blitz startup & Light AAA
must("active op=blitz-munda-lagoon-1943" in srv and "profile=blitz_wave_defense pace=blitz coopSide=axis theatre=solomons-1942 aaa=light" in srv,
     "Server did not start blitz-munda-lagoon-1943 in solomons-1942 with light AAA", srv)

# 1b. Launcher --join into Solomons Blitz server probed GlobeSolomons and auto-deployed cleanly
if is_globe:
    must("mode=GlobeSolomons" in c_join, "Launcher --join did not probe mode=GlobeSolomons", c_join)
    must("Theatre: solomons-1942" in c_join, "Launcher --join did not boot directly into Theatre: solomons-1942", c_join)
must("[online-blitz-client] auto_deploy op=blitz-munda-lagoon-1943 theatre=solomons-1942 col=axis af=airfield-munda-point ac=a6m2 kind=AirSpawnGate" in c_join,
     "Launcher --join client did not auto-deploy a6m2 into Solomons Blitz", c_join)
must("[net-test] aircraft=a6m2" in c_join, "Launcher --join client did not finish flying a6m2", c_join)

# 2. Client 1 auto-deployed airborne in assigned a6m2 in Solomons with full world rebuild
must("[online-blitz-client] auto_deploy op=blitz-munda-lagoon-1943 theatre=solomons-1942 col=axis af=airfield-munda-point ac=a6m2 kind=AirSpawnGate" in c1,
     "Client 1 did not auto-deploy into blitz-munda-lagoon-1943 a6m2", c1)
if is_globe:
    must("[online-client] theatre_switched from=europe-1944 to=solomons-1942 op=blitz-munda-lagoon-1943" in c1,
         "Client 1 did not hot-switch europe-1944 -> solomons-1942 on join", c1)

# 3. Mixed Solomons AI waves spawned (a20g ground attack + b25j bombers)
must(re.search(r"\[online-ai\] spawned .* role=GroundAttack coalition=allies ac=a20g", srv),
     "Server did not spawn Allied A-20G GroundAttack wave over Munda", srv)
must(re.search(r"\[online-ai\] spawned .* role=BomberRaid coalition=allies ac=b25j", srv),
     "Server did not spawn Allied B-25J BomberRaid wave over Munda", srv)

# 4. Live Solomons -> Europe rotation + full-world client hot-switch + new assigned spitfire-mk9 auto-deploy!
if is_globe:
    must("[online-ops] server_theatre_switched from=solomons-1942 to=europe-1944" in srv,
         "Server did not live hot-switch theatre solomons-1942 -> europe-1944", srv)
    must("[online-client] theatre_switched from=solomons-1942 to=europe-1944 op=blitz-normandy-beachhead-1944" in c1,
         "Client 1 did not live hot-switch solomons-1942 -> europe-1944 on rotation", c1)
must("[online-blitz-client] auto_deploy op=blitz-normandy-beachhead-1944 theatre=europe-1944 col=allies af=alg-b3-sainte-croix ac=spitfire-mk9 kind=AirSpawnGate" in c1,
     "Client 1 did not auto-deploy into newly assigned spitfire-mk9 after rotation", c1)
must("[net-test] aircraft=spitfire-mk9" in c1,
     "Client 1 did not remain healthy flying spitfire-mk9 after full-world theatre switch", c1)
must(re.search(r"\[online-ai\] spawned .* role=GroundAttack coalition=axis ac=ju87d", srv),
     "Server did not spawn Axis Ju 87D GroundAttack wave in Normandy Blitz", srv)
must(re.search(r"\[online-ai\] spawned .* role=BomberRaid coalition=axis ac=ju88-a4", srv),
     "Server did not spawn Axis Ju 88A-4 BomberRaid wave in Normandy Blitz", srv)

# 5. Mission-assigned aircraft enforcement overrode Client 3's mismatched b17g/runway request!
spit_spawns = re.findall(r"spawn_accepted af=alg-b3-sainte-croix kind=AirSpawnGate .* ac=spitfire-mk9", srv)
must(len(spit_spawns) >= 2 and "[net-test] aircraft=spitfire-mk9" in c3,
     f"Server did not override Client 3 mismatched sortie into assigned spitfire-mk9 (spit_spawns={len(spit_spawns)})",
     srv + "\n---CLIENT 3---\n" + c3)

print("Blitz Wave Defense E2E verified: Launcher --join GlobeSolomons, Solomons auto-start (aaa=light), "
      "full-world client europe->solomons->europe hot-switch with zero ObjectDisposedException, "
      "mixed A-20G + B-25J and Ju 87D + Ju 88A-4 waves, and mission-assigned aircraft override.")
PY

mode_label="flat"
[ "${#globe_args[@]}" -gt 0 ] && mode_label="globe"
echo "online Blitz Wave Defense E2E test passed ($mode_label)"
