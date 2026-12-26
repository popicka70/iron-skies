#!/bin/sh
# Container entry point: turns IRON_SKIES_* variables into server arguments.
# Extra container arguments are passed to the server unchanged.
set -eu

port="${IRON_SKIES_PORT:-7777}"
case "$port" in
  ''|*[!0-9]*) echo "error: IRON_SKIES_PORT must be a number, got '$port'" >&2; exit 2 ;;
esac

if [ "${1:-}" = "--healthcheck" ]; then
  # Healthy = the UDP port is bound; the server binds it after the world is loaded.
  hex="$(printf ':%04X' "$port")"
  exec grep -qi "^ *[0-9]*: [0-9A-F]*$hex " /proc/net/udp /proc/net/udp6
fi

mode="${IRON_SKIES_MODE:-globe}"
case "$mode" in
  globe|flat) ;;
  *) echo "error: IRON_SKIES_MODE must be 'globe' or 'flat', got '$mode'" >&2; exit 2 ;;
esac

auth="${IRON_SKIES_AUTH:-}"
case "$auth" in
  ''|open|password) ;;
  oidc|oidc-whitelist)
    oidc_client_id="${IRON_SKIES_OIDC_CLIENT_ID:-}"
    if [ -z "$(printf '%s' "$oidc_client_id" | tr -d ' \t\r\n')" ]; then
      echo "error: IRON_SKIES_AUTH=$auth requires IRON_SKIES_OIDC_CLIENT_ID" >&2
      exit 2
    fi
    ;;
  *)
    echo "error: IRON_SKIES_AUTH must be 'open', 'password', 'oidc', or 'oidc-whitelist', got '$auth'" >&2
    exit 2
    ;;
esac

campaign_mode="${IRON_SKIES_CAMPAIGN_MODE:-}"
case "$campaign_mode" in
  ''|rotating|dynamic) ;;
  *)
    echo "error: IRON_SKIES_CAMPAIGN_MODE must be 'rotating' or 'dynamic', got '$campaign_mode'" >&2
    exit 2
    ;;
esac

if [ "$mode" = "globe" ]; then
  if ! ls "${IRON_SKIES_PACKS_DIR:-/packs}"/world-geodetic-heights.pck >/dev/null 2>&1; then
    echo "error: globe mode needs the world packs in ${IRON_SKIES_PACKS_DIR:-/packs} (install-world-packs.sh --profile server)" >&2
    exit 2
  fi
  set -- --globe "$@"
fi

case "$auth" in
  '')
    [ -z "${IRON_SKIES_PASSWORD:-}" ] || set -- --password "$IRON_SKIES_PASSWORD" "$@"
    ;;
  open)
    set -- --auth open "$@"
    ;;
  password)
    [ -z "${IRON_SKIES_PASSWORD:-}" ] || set -- --password "$IRON_SKIES_PASSWORD" "$@"
    set -- --auth password "$@"
    ;;
  oidc|oidc-whitelist)
    access_file="${IRON_SKIES_ACCESS_FILE:-/data/oidc-access.json}"
    set -- --access-file "$access_file" "$@"
    [ -z "${IRON_SKIES_OWNER:-}" ] || set -- --oidc-owner "$IRON_SKIES_OWNER" "$@"
    [ -z "${IRON_SKIES_OIDC_ISSUER:-}" ] || set -- --oidc-issuer "$IRON_SKIES_OIDC_ISSUER" "$@"
    set -- --oidc-client-id "$oidc_client_id" "$@"
    set -- --auth "$auth" "$@"
    ;;
esac

[ -z "${IRON_SKIES_WEATHER:-}" ] || set -- --weather "$IRON_SKIES_WEATHER" "$@"
case "$campaign_mode" in
  '')
    ;;
  rotating)
    set -- --campaign-mode rotating "$@"
    ;;
  dynamic)
    campaign_db="${IRON_SKIES_CAMPAIGN_DB:-/data/campaign.db}"
    if [ -z "$(printf '%s' "$campaign_db" | tr -d ' \t\r\n')" ]; then
      echo "error: IRON_SKIES_CAMPAIGN_MODE=dynamic requires a non-empty IRON_SKIES_CAMPAIGN_DB" >&2
      exit 2
    fi
    set -- --campaign-db "$campaign_db" "$@"
    set -- --campaign-mode dynamic "$@"
    ;;
esac
[ -z "${IRON_SKIES_OPERATIONS_DIR:-}" ] || set -- --operations-dir "$IRON_SKIES_OPERATIONS_DIR" "$@"
[ -z "${IRON_SKIES_OPERATION_PLAYLIST:-}" ] || set -- --operation-playlist "$IRON_SKIES_OPERATION_PLAYLIST" "$@"
[ -z "${IRON_SKIES_OPERATION:-}" ] || set -- --operation "$IRON_SKIES_OPERATION" "$@"
unset IRON_SKIES_PASSWORD

server_bin="${IRON_SKIES_SERVER_BIN:-}"
[ -n "$server_bin" ] || server_bin="$(dirname -- "$0")/iron-skies-server.x86_64"

# stdbuf: Godot block-buffers stdout without a terminal, so `docker logs` would lag.
exec stdbuf -oL -eL "$server_bin" --headless -- \
  --server --port "$port" --discovery-port 0 \
  --name "${IRON_SKIES_NAME:-Iron Skies}" "$@"
