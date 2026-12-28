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
    oidc_admin_claim="${IRON_SKIES_OIDC_ADMIN_CLAIM:-}"
    oidc_admin_role="${IRON_SKIES_OIDC_ADMIN_ROLE:-}"
    if [ -n "$(printf '%s' "$oidc_admin_role" | tr -d ' \t\r\n')" ] \
      && [ -z "$(printf '%s' "$oidc_admin_claim" | tr -d ' \t\r\n')" ]; then
      echo "error: IRON_SKIES_OIDC_ADMIN_ROLE requires IRON_SKIES_OIDC_ADMIN_CLAIM" >&2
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

traffic_density="${IRON_SKIES_TRAFFIC_DENSITY:-}"
case "$traffic_density" in
  ''|off|low|medium|high) ;;
  *)
    echo "error: IRON_SKIES_TRAFFIC_DENSITY must be 'off', 'low', 'medium', or 'high', got '$traffic_density'" >&2
    exit 2
    ;;
esac

play_mode="${IRON_SKIES_PLAY_MODE:-}"
case "$play_mode" in
  ''|pvp|coop) ;;
  *)
    echo "error: IRON_SKIES_PLAY_MODE must be 'pvp' or 'coop', got '$play_mode'" >&2
    exit 2
    ;;
esac

coop_side="${IRON_SKIES_COOP_SIDE:-}"
if [ -n "$coop_side" ] && [ "$play_mode" = "pvp" ]; then
  echo "error: IRON_SKIES_COOP_SIDE cannot be set when IRON_SKIES_PLAY_MODE=pvp" >&2
  exit 2
fi

log_dir="${IRON_SKIES_LOG_DIR:-}"
log_max_mb="${IRON_SKIES_LOG_MAX_MB:-}"
if [ -n "$log_max_mb" ]; then
  case "$log_max_mb" in
    *[!0-9]*) echo "error: IRON_SKIES_LOG_MAX_MB must be an integer 1..256, got '$log_max_mb'" >&2; exit 2 ;;
  esac
  if [ "$log_max_mb" -lt 1 ] || [ "$log_max_mb" -gt 256 ]; then
    echo "error: IRON_SKIES_LOG_MAX_MB must be 1..256, got '$log_max_mb'" >&2; exit 2
  fi
fi

log_max_files="${IRON_SKIES_LOG_MAX_FILES:-}"
if [ -n "$log_max_files" ]; then
  case "$log_max_files" in
    *[!0-9]*) echo "error: IRON_SKIES_LOG_MAX_FILES must be an integer 1..100, got '$log_max_files'" >&2; exit 2 ;;
  esac
  if [ "$log_max_files" -lt 1 ] || [ "$log_max_files" -gt 100 ]; then
    echo "error: IRON_SKIES_LOG_MAX_FILES must be 1..100, got '$log_max_files'" >&2; exit 2
  fi
fi

log_max_days="${IRON_SKIES_LOG_MAX_DAYS:-}"
if [ -n "$log_max_days" ]; then
  case "$log_max_days" in
    *[!0-9]*) echo "error: IRON_SKIES_LOG_MAX_DAYS must be an integer 1..365, got '$log_max_days'" >&2; exit 2 ;;
  esac
  if [ "$log_max_days" -lt 1 ] || [ "$log_max_days" -gt 365 ]; then
    echo "error: IRON_SKIES_LOG_MAX_DAYS must be 1..365, got '$log_max_days'" >&2; exit 2
  fi
fi

trusted_ips="${IRON_SKIES_TRUSTED_IPS:-}"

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
    [ -z "${IRON_SKIES_OIDC_ADMIN_ROLE:-}" ] || set -- --oidc-admin-role "$IRON_SKIES_OIDC_ADMIN_ROLE" "$@"
    [ -z "${IRON_SKIES_OIDC_ADMIN_CLAIM:-}" ] || set -- --oidc-admin-claim "$IRON_SKIES_OIDC_ADMIN_CLAIM" "$@"
    [ -z "${IRON_SKIES_ADMINS:-}" ] || set -- --oidc-admin "$IRON_SKIES_ADMINS" "$@"
    [ -z "${IRON_SKIES_OWNER:-}" ] || set -- --oidc-owner "$IRON_SKIES_OWNER" "$@"
    [ -z "${IRON_SKIES_OIDC_ISSUER:-}" ] || set -- --oidc-issuer "$IRON_SKIES_OIDC_ISSUER" "$@"
    set -- --oidc-client-id "$oidc_client_id" "$@"
    set -- --auth "$auth" "$@"
    ;;
esac

[ -z "${IRON_SKIES_WEATHER:-}" ] || set -- --weather "$IRON_SKIES_WEATHER" "$@"
[ -z "$traffic_density" ] || set -- --traffic-density "$traffic_density" "$@"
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
if [ -n "${IRON_SKIES_OPERATION:-}" ] || [ -n "${IRON_SKIES_OPERATION_PLAYLIST:-}" ]; then
  logbook_db="${IRON_SKIES_LOGBOOK_DB:-/data/pilot-logbook.db}"
  if [ -z "$(printf '%s' "$logbook_db" | tr -d ' \t\r\n')" ]; then
    echo "error: IRON_SKIES_LOGBOOK_DB must not be blank when an online operation is enabled" >&2
    exit 2
  fi
  set -- --logbook-db "$logbook_db" "$@"
fi
[ -z "${IRON_SKIES_OPERATIONS_DIR:-}" ] || set -- --operations-dir "$IRON_SKIES_OPERATIONS_DIR" "$@"
[ -z "${IRON_SKIES_OPERATION_PLAYLIST:-}" ] || set -- --operation-playlist "$IRON_SKIES_OPERATION_PLAYLIST" "$@"
[ -z "${IRON_SKIES_OPERATION:-}" ] || set -- --operation "$IRON_SKIES_OPERATION" "$@"
[ -z "$play_mode" ] || set -- --play-mode "$play_mode" "$@"
[ -z "$coop_side" ] || set -- --coop-side "$coop_side" "$@"
[ -z "$log_dir" ] || set -- --log-dir "$log_dir" "$@"
[ -z "$log_max_mb" ] || set -- --log-max-mb "$log_max_mb" "$@"
[ -z "$log_max_files" ] || set -- --log-max-files "$log_max_files" "$@"
[ -z "$log_max_days" ] || set -- --log-max-days "$log_max_days" "$@"
[ -z "$trusted_ips" ] || set -- --trusted-ip "$trusted_ips" "$@"
unset IRON_SKIES_PASSWORD

server_bin="${IRON_SKIES_SERVER_BIN:-}"
[ -n "$server_bin" ] || server_bin="$(dirname -- "$0")/iron-skies-server.x86_64"

# stdbuf: Godot block-buffers stdout without a terminal, so `docker logs` would lag.
exec stdbuf -oL -eL "$server_bin" --headless -- \
  --server --port "$port" --discovery-port 0 \
  --name "${IRON_SKIES_NAME:-Iron Skies}" "$@"
