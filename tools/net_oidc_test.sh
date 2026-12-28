#!/usr/bin/env bash
# Hermetic headless end-to-end OIDC authentication & admin RPC test (ADR-0062 / Spec 0125).
# Uses only system openssl + Python stdlib to mint synthetic RSA-2048 JWKS and signed RS256
# JWTs (zero outbound HTTP, zero pip installs).
#
# Tests:
#   0. Server CLI validation (--auth oidc without --oidc-client-id exits cleanly).
#   1. ServerModeProbe / --join against --auth oidc server (mode=Flat, 0 extra players).
#   2. Missing token, wrong-audience token, expired token, and expired token + silent refresh retry.
#   3. Owner bootstrap (--oidc-owner), live admin RPCs (SetWhitelistMode, AllowlistAdd,
#      BanIdentity, SetRole, Unban), ban/whitelist enforcement, and --access-file persistence
#      across server restart.
#
# Usage: ./tools/net_oidc_test.sh [port]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile net_oidc_test

port="${1:-7814}"
issuer="https://issuer.test"
client_id="iron-skies-test-client"
tmpdir="$(mktemp -d)"

jwks_json="$tmpdir/jwks.json"
access_json="$tmpdir/access.json"
server1_log="$tmpdir/server1.log"
server2_log="$tmpdir/server2.log"
missing_cid_log="$tmpdir/missing-cid.log"
join_log="$tmpdir/join.log"
missing_tok_log="$tmpdir/missing-token.log"
wrong_aud_log="$tmpdir/wrong-aud.log"
expired_log="$tmpdir/expired.log"
refresh_log="$tmpdir/refresh.log"
owner_log="$tmpdir/owner.log"
banned_log="$tmpdir/banned.log"
unlisted_log="$tmpdir/unlisted.log"
allowlisted_log="$tmpdir/allowlisted.log"
kick_target_log="$tmpdir/kick-target.log"
owner_kick_log="$tmpdir/owner-kick.log"
admin_log="$tmpdir/admin.log"
static_admin_log="$tmpdir/static-admin.log"
idp_admin_log="$tmpdir/idp-admin.log"
offline_admin_log="$tmpdir/offline-admin.log"
restart_static_revoked_log="$tmpdir/restart-static-revoked.log"
restart_unlisted_log="$tmpdir/restart-unlisted.log"
restart_allowlisted_log="$tmpdir/restart-allowlisted.log"
restart_admin_log="$tmpdir/restart-admin.log"
restart_owner_log="$tmpdir/restart-owner.log"

server_pid=""
kick_target_pid=""

cleanup() {
  if [ -n "$kick_target_pid" ]; then
    kill "$kick_target_pid" 2>/dev/null || true
    wait "$kick_target_pid" 2>/dev/null || true
    kick_target_pid=""
  fi
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
    server_pid=""
  fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT

# Generate synthetic RSA-2048 keypair, static JWKS, and signed RS256 JWTs using openssl + stdlib python3.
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
kid = "oidc-test-rsa-1"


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


# Parse SubjectPublicKeyInfo DER -> RSAPublicKey (modulus n, exponent e).
spki = (tmpdir / "pub.der").read_bytes()
tag, body, _ = read_der_tlv(spki, 0)
assert tag == 0x30
_, _, pos = read_der_tlv(body, 0)  # AlgorithmIdentifier
tag, bitstr, _ = read_der_tlv(body, pos)  # BIT STRING
assert tag == 0x03 and bitstr[0] == 0x00
tag, rsa_seq, _ = read_der_tlv(bitstr[1:], 0)
assert tag == 0x30
tag, n_raw, pos = read_der_tlv(rsa_seq, 0)
assert tag == 0x02
tag, e_raw, _ = read_der_tlv(rsa_seq, pos)
assert tag == 0x02

n_bytes = n_raw.lstrip(b"\x00")
e_bytes = e_raw.lstrip(b"\x00")
assert len(n_bytes) >= 256, f"unexpected RSA modulus length {len(n_bytes)}"

jwks = {
    "keys": [
        {
            "kty": "RSA",
            "use": "sig",
            "alg": "RS256",
            "kid": kid,
            "n": b64u(n_bytes),
            "e": b64u(e_bytes),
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
    token = signing_input.decode("ascii") + "." + b64u(sig)
    (tmpdir / filename).write_text(token + "\n", encoding="utf-8")


now = int(time.time())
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
        "given_name": "PlayerOne",
    },
)
mint_jwt(
    "player2.jwt",
    {
        "iss": issuer,
        "sub": "player2-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "player2@example.test",
        "email_verified": True,
        "given_name": "PlayerTwo",
    },
)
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
    "admin.jwt",
    {
        "iss": issuer,
        "sub": "admin-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "admin@example.test",
        "email_verified": True,
        "given_name": "WingAdmin",
    },
)
mint_jwt(
    "banned.jwt",
    {
        "iss": issuer,
        "sub": "banned-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "banned@example.test",
        "email_verified": True,
        "given_name": "BannedPilot",
    },
)
mint_jwt(
    "expired.jwt",
    {
        "iss": issuer,
        "sub": "player1-sub",
        "aud": client_id,
        "iat": now - 7200,
        "exp": now - 3600,
        "email": "player1@example.test",
        "email_verified": True,
        "given_name": "PlayerOne",
    },
)
mint_jwt(
    "wrong_aud.jwt",
    {
        "iss": issuer,
        "sub": "player1-sub",
        "aud": "wrong-client-id",
        "iat": now - 10,
        "exp": now + 3600,
        "email": "player1@example.test",
        "email_verified": True,
        "given_name": "PlayerOne",
    },
)
mint_jwt(
    "static_admin.jwt",
    {
        "iss": issuer,
        "sub": "static-admin-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "staticadmin@example.test",
        "email_verified": True,
        "given_name": "StaticMod",
    },
)
mint_jwt(
    "idp_admin.jwt",
    {
        "iss": issuer,
        "sub": "idp-admin-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "idpadmin@example.test",
        "email_verified": True,
        "given_name": "IdpMod",
        "roles": ["pilot", "iron-skies-admin"],
    },
)
mint_jwt(
    "offline_admin.jwt",
    {
        "iss": issuer,
        "sub": "offline-admin-sub",
        "aud": client_id,
        "iat": now - 10,
        "exp": now + 3600,
        "email": "offlineadmin@example.test",
        "email_verified": True,
        "given_name": "OfflineMod",
    },
)
PY

player1_jwt="$tmpdir/player1.jwt"
player2_jwt="$tmpdir/player2.jwt"
owner_jwt="$tmpdir/owner.jwt"
admin_jwt="$tmpdir/admin.jwt"
banned_jwt="$tmpdir/banned.jwt"
expired_jwt="$tmpdir/expired.jwt"
wrong_aud_jwt="$tmpdir/wrong_aud.jwt"
static_admin_jwt="$tmpdir/static_admin.jwt"
idp_admin_jwt="$tmpdir/idp_admin.jwt"
offline_admin_jwt="$tmpdir/offline_admin.jwt"

player2_id="$issuer|player2-sub"
admin_id="$issuer|admin-sub"
banned_id="$issuer|banned-sub"
owner_id="$issuer|owner-sub"
static_admin_id="$issuer|static-admin-sub"
idp_admin_id="$issuer|idp-admin-sub"
offline_admin_id="$issuer|offline-admin-sub"

wait_for_log() {
  local file="$1"
  local pattern="$2"
  local tries="${3:-60}"
  for _ in $(seq 1 "$tries"); do
    if grep -Eq "$pattern" "$file" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

start_oidc_server() {
  local log="$1"
  shift
  stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
    --server --port "$port" --discovery-port 0 \
    --auth oidc \
    --oidc-issuer "$issuer" \
    --oidc-client-id "$client_id" \
    --oidc-jwks-file "$jwks_json" \
    --access-file "$access_json" \
    "$@" >"$log" 2>&1 &
  server_pid=$!
  if ! wait_for_log "$log" "server listening" 60; then
    echo "OIDC server did not start:" >&2
    cat "$log" >&2
    exit 1
  fi
}

stop_oidc_server() {
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
    server_pid=""
  fi
}

# 0. Missing --oidc-client-id exits cleanly with error.
set +e
timeout 30 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port "$port" --discovery-port 0 \
  --auth oidc --oidc-issuer "$issuer" --oidc-jwks-file "$jwks_json" \
  >"$missing_cid_log" 2>&1
missing_cid_rc=$?
set -e
if [ "$missing_cid_rc" -eq 0 ] || grep -q "server listening" "$missing_cid_log"; then
  echo "server started without --oidc-client-id (rc=$missing_cid_rc):" >&2
  cat "$missing_cid_log" >&2
  exit 1
fi

# Start OIDC server #1 with owner bootstrap, static admin email, and IdP claim mapping.
start_oidc_server "$server1_log" \
  --oidc-owner "owner@example.test" \
  --oidc-admin "staticadmin@example.test" \
  --oidc-admin-claim "roles" \
  --oidc-admin-role "iron-skies-admin"

# 1. ServerModeProbe / --join against --auth oidc server succeeds cleanly with 0 extra players.
timeout 90 stdbuf -oL godot --headless --path game -- \
  --join 127.0.0.1 --port "$port" \
  --oidc-token-file "$player1_jwt" --callsign PilotOne \
  --net-test 5 --headless-client >"$join_log" 2>&1 || true

fail=0
if ! grep -q "\[join\] .* mode=Flat" "$join_log" || ! grep -q "welcome=True" "$join_log"; then
  echo "ServerModeProbe/--join against OIDC server failed:" >&2
  tail -40 "$join_log" >&2
  fail=1
fi
if [ "$(grep -c "Player .* joined" "$server1_log")" -ne 1 ]; then
  echo "expected exactly 1 player join after ServerModeProbe + client:" >&2
  cat "$server1_log" >&2
  fail=1
fi
if ! grep -q "\[oidc\] peer=.* authenticated id=$issuer|player1-sub role=player callsign=PilotOne" "$server1_log"; then
  echo "server did not authenticate PilotOne with expected canonical ID & callsign:" >&2
  cat "$server1_log" >&2
  fail=1
fi

# 2a. Missing token -> challenged & rejected cleanly (fail-closed: must prove challenge/reject happened).
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --net-test 12 --headless-client >"$missing_tok_log" 2>&1 || true
if grep -q "welcome=True" "$missing_tok_log" \
  || ! grep -Eq "\[oidc-client\] challenge" "$missing_tok_log" \
  || ! grep -Eq "\[mp\]|Authentication failed|OIDC" "$missing_tok_log"; then
  echo "client without OIDC token was not challenged/rejected cleanly:" >&2
  cat "$missing_tok_log" >&2
  fail=1
fi

# 2b. Wrong-audience token -> rejected (AuthFailOidcInvalid=10).
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$wrong_aud_jwt" --callsign BadAud \
  --net-test 5 --headless-client >"$wrong_aud_log" 2>&1 || true
if grep -q "welcome=True" "$wrong_aud_log" \
  || ! grep -q "\[oidc\] peer=.* rejected reason=InvalidAudience" "$server1_log"; then
  echo "wrong-audience token was not rejected cleanly:" >&2
  cat "$wrong_aud_log" >&2
  cat "$server1_log" >&2
  fail=1
fi

# 2c. Expired token without refresh -> rejected (AuthFailOidcExpired=11).
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$expired_jwt" --callsign OldTok \
  --net-test 5 --headless-client >"$expired_log" 2>&1 || true
if grep -q "welcome=True" "$expired_log" \
  || ! grep -q "\[oidc\] peer=.* rejected reason=TokenExpired" "$server1_log"; then
  echo "expired token without refresh was not rejected cleanly:" >&2
  cat "$expired_log" >&2
  cat "$server1_log" >&2
  fail=1
fi

# 2d. Expired token WITH --oidc-token-refresh-file -> silent refresh retry succeeds!
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$expired_jwt" \
  --oidc-token-refresh-file "$player1_jwt" \
  --callsign RefreshAce \
  --net-test 8 --headless-client >"$refresh_log" 2>&1 || true
if ! grep -q "\[oidc-client\] silent_refresh_retry" "$refresh_log" \
  || ! grep -q "welcome=True" "$refresh_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$issuer|player1-sub role=player callsign=RefreshAce" "$server1_log"; then
  echo "expired token silent refresh retry did not succeed:" >&2
  cat "$refresh_log" >&2
  fail=1
fi

# 3a. Owner bootstrap + in-game admin RPCs (SetWhitelistMode, AllowlistAdd, BanIdentity, SetRole).
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$owner_jwt" --callsign OwnerLead \
  --oidc-admin-cmd "SetWhitelistMode|true|" \
  --oidc-admin-cmd "AllowlistAdd|$player2_id|" \
  --oidc-admin-cmd "BanIdentity|$banned_id|test ban" \
  --oidc-admin-cmd "SetRole|$admin_id|admin" \
  --oidc-admin-cmd "SetRole|offlineadmin@example.test|admin" \
  --net-test 8 --headless-client >"$owner_log" 2>&1 || true
if ! grep -q "welcome=True" "$owner_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$owner_id role=owner callsign=OwnerLead" "$server1_log" \
  || ! grep -q "\[oidc-admin\] actor=$owner_id op=SetWhitelistMode .* ok=True" "$server1_log" \
  || ! grep -q "\[oidc-admin\] actor=$owner_id op=AllowlistAdd .* ok=True" "$server1_log" \
  || ! grep -q "\[oidc-admin\] actor=$owner_id op=BanIdentity .* ok=True" "$server1_log" \
  || ! grep -q "\[oidc-admin\] actor=$owner_id op=SetRole .* ok=True" "$server1_log"; then
  echo "owner bootstrap / admin commands failed:" >&2
  cat "$owner_log" >&2
  cat "$server1_log" >&2
  fail=1
fi

# 3b. Enforce live ban, whitelist rejection, allowlist acceptance, and promoted Admin Unban.
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$banned_jwt" --callsign BannedPilot \
  --net-test 5 --headless-client >"$banned_log" 2>&1 || true
if grep -q "welcome=True" "$banned_log" \
  || ! grep -q "Banned from 127.0.0.1:$port" "$banned_log"; then
  echo "banned identity was not rejected cleanly:" >&2
  cat "$banned_log" >&2
  fail=1
fi

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$player1_jwt" --callsign UnlistedAce \
  --net-test 5 --headless-client >"$unlisted_log" 2>&1 || true
if grep -q "welcome=True" "$unlisted_log" \
  || ! grep -q "Not whitelisted on 127.0.0.1:$port" "$unlisted_log"; then
  echo "unlisted identity was not rejected under whitelist mode:" >&2
  cat "$unlisted_log" >&2
  fail=1
fi

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$player2_jwt" --callsign ListedAce \
  --net-test 5 --headless-client >"$allowlisted_log" 2>&1 || true
if ! grep -q "welcome=True" "$allowlisted_log"; then
  echo "allowlisted identity was rejected:" >&2
  cat "$allowlisted_log" >&2
  fail=1
fi

# 3b-kick. Live Kick RPC: allowlisted target joins, Owner kicks live with reason.
stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$player2_jwt" --callsign KickTarget \
  --net-test 10 --headless-client >"$kick_target_log" 2>&1 &
kick_target_pid=$!

if ! wait_for_log "$server1_log" "Player .* joined.*callsign='KickTarget'" 40; then
  echo "KickTarget did not join for live kick test:" >&2
  cat "$kick_target_log" >&2
  cat "$server1_log" >&2
  kill "$kick_target_pid" 2>/dev/null || true
  wait "$kick_target_pid" 2>/dev/null || true
  kick_target_pid=""
  fail=1
else
  timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
    --connect 127.0.0.1 --port "$port" \
    --oidc-token-file "$owner_jwt" --callsign OwnerLead \
    --oidc-admin-cmd "Kick|$player2_id|maintenance" \
    --net-test 5 --headless-client >"$owner_kick_log" 2>&1 || true
  wait "$kick_target_pid" || true
  kick_target_pid=""
  if ! grep -q "welcome=True" "$kick_target_log" \
    || ! grep -q "Kicked from 127.0.0.1:$port" "$kick_target_log" \
    || ! grep -q "\[oidc-admin\] actor=$owner_id op=Kick target=$player2_id ok=True" "$server1_log"; then
    echo "live admin Kick RPC failed:" >&2
    cat "$kick_target_log" >&2
    cat "$owner_kick_log" >&2
    cat "$server1_log" >&2
    fail=1
  fi
fi

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$admin_jwt" --callsign WingAdmin \
  --oidc-admin-cmd "Unban|$banned_id|" \
  --net-test 6 --headless-client >"$admin_log" 2>&1 || true
if ! grep -q "welcome=True" "$admin_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$admin_id role=admin callsign=WingAdmin" "$server1_log" \
  || ! grep -q "\[oidc-admin\] actor=$admin_id op=Unban .* ok=True" "$server1_log"; then
  echo "promoted admin Unban command failed:" >&2
  cat "$admin_log" >&2
  cat "$server1_log" >&2
  fail=1
fi

# 3b-static-idp. Pre-configured --oidc-admin email and --oidc-admin-claim JWT claim both grant Admin & bypass whitelist.
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$static_admin_jwt" --callsign StaticMod \
  --net-test 5 --headless-client >"$static_admin_log" 2>&1 || true
if ! grep -q "welcome=True" "$static_admin_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$static_admin_id role=admin callsign=StaticMod" "$server1_log"; then
  echo "static --oidc-admin email did not grant Admin:" >&2
  cat "$static_admin_log" >&2
  cat "$server1_log" >&2
  fail=1
fi

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$idp_admin_jwt" --callsign IdpMod \
  --net-test 5 --headless-client >"$idp_admin_log" 2>&1 || true
if ! grep -q "welcome=True" "$idp_admin_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$idp_admin_id role=admin callsign=IdpMod" "$server1_log"; then
  echo "OIDC JWT --oidc-admin-claim did not grant Admin:" >&2
  cat "$idp_admin_log" >&2
  cat "$server1_log" >&2
  fail=1
fi

# Verify atomic JSON access file persisted expected state.
if ! python3 - "$access_json" "$owner_id" "$admin_id" "$player2_id" "$banned_id" "$static_admin_id" "$idp_admin_id" <<'PY'
import json
import os
import stat
import sys

path, owner_id, admin_id, player2_id, banned_id, static_admin_id, idp_admin_id = sys.argv[1:8]
data = json.loads(open(path, encoding="utf-8").read())
mode = stat.S_IMODE(os.stat(path).st_mode)
assert mode == 0o600, f"expected 0600 permissions, got {oct(mode)}"
assert data.get("whitelistEnabled") is True, f"whitelistEnabled not persisted: {data}"
assert data.get("roles", {}).get(owner_id) == "owner", f"owner role missing: {data}"
assert data.get("roles", {}).get(admin_id) == "admin", f"admin role missing: {data}"
assert "offlineadmin@example.test" in data.get("adminEmails", []), f"pending admin email missing: {data}"
assert static_admin_id not in data.get("roles", {}), f"static admin must not persist to roles: {data}"
assert idp_admin_id not in data.get("roles", {}), f"idp claim admin must not persist to roles: {data}"
assert player2_id in data.get("allowlist", []), f"allowlist entry missing: {data}"
assert all(b.get("target") != banned_id for b in data.get("bans", [])), f"unbanned id still in bans: {data}"
PY
then
  echo "persisted access.json verification failed:" >&2
  cat "$access_json" >&2 || true
  fail=1
fi

# 3c. Restart server with the SAME --access-file (and --auth oidc, no --oidc-owner) to prove persistence.
stop_oidc_server
start_oidc_server "$server2_log"

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$player1_jwt" --callsign UnlistedAfterRestart \
  --net-test 5 --headless-client >"$restart_unlisted_log" 2>&1 || true
if grep -q "welcome=True" "$restart_unlisted_log" \
  || ! grep -q "Not whitelisted on 127.0.0.1:$port" "$restart_unlisted_log"; then
  echo "persisted whitelistEnabled was not enforced after restart:" >&2
  cat "$restart_unlisted_log" >&2
  fail=1
fi

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$player2_jwt" --callsign ListedAfterRestart \
  --net-test 5 --headless-client >"$restart_allowlisted_log" 2>&1 || true
if ! grep -q "welcome=True" "$restart_allowlisted_log"; then
  echo "persisted allowlist entry did not work after restart:" >&2
  cat "$restart_allowlisted_log" >&2
  fail=1
fi

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$admin_jwt" --callsign AdminAfterRestart \
  --net-test 5 --headless-client >"$restart_admin_log" 2>&1 || true
if ! grep -q "welcome=True" "$restart_admin_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$admin_id role=admin" "$server2_log"; then
  echo "persisted admin role did not survive restart:" >&2
  cat "$restart_admin_log" >&2
  cat "$server2_log" >&2
  fail=1
fi

timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$owner_jwt" --callsign OwnerAfterRestart \
  --net-test 5 --headless-client >"$restart_owner_log" 2>&1 || true
if ! grep -q "welcome=True" "$restart_owner_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$owner_id role=owner" "$server2_log"; then
  echo "persisted owner role did not survive restart:" >&2
  cat "$restart_owner_log" >&2
  cat "$server2_log" >&2
  fail=1
fi

# Pending offline admin email resolves to persisted Admin across restart!
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$offline_admin_jwt" --callsign OfflineMod \
  --net-test 5 --headless-client >"$offline_admin_log" 2>&1 || true
if ! grep -q "welcome=True" "$offline_admin_log" \
  || ! grep -q "\[oidc\] peer=.* authenticated id=$offline_admin_id role=admin" "$server2_log"; then
  echo "pending offline admin email did not resolve after restart:" >&2
  cat "$offline_admin_log" >&2
  cat "$server2_log" >&2
  fail=1
fi

# Removing --oidc-admin on restart revokes static admin (rejected by whitelist).
timeout 60 stdbuf -oL godot --headless --path game scenes/Multiplayer.tscn -- \
  --connect 127.0.0.1 --port "$port" \
  --oidc-token-file "$static_admin_jwt" --callsign RevokedStatic \
  --net-test 5 --headless-client >"$restart_static_revoked_log" 2>&1 || true
if grep -q "welcome=True" "$restart_static_revoked_log" \
  || ! grep -q "Not whitelisted on 127.0.0.1:$port" "$restart_static_revoked_log"; then
  echo "removed --oidc-admin was not revoked after restart:" >&2
  cat "$restart_static_revoked_log" >&2
  fail=1
fi

if [ "$fail" -ne 0 ]; then
  exit 1
fi

echo "OIDC authentication & admin RPC test passed (mode probe, reject/refresh, owner bootstrap, RBAC, restart persistence)"
