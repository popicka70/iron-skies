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
  globe)
    if ! ls "${IRON_SKIES_PACKS_DIR:-/packs}"/world-geodetic-heights.pck >/dev/null 2>&1; then
      echo "error: globe mode needs the world packs in ${IRON_SKIES_PACKS_DIR:-/packs} (install-world-packs.sh --profile server)" >&2
      exit 2
    fi
    set -- --globe "$@"
    ;;
  flat) ;;
  *) echo "error: IRON_SKIES_MODE must be 'globe' or 'flat', got '$mode'" >&2; exit 2 ;;
esac

[ -z "${IRON_SKIES_PASSWORD:-}" ] || set -- --password "$IRON_SKIES_PASSWORD" "$@"
[ -z "${IRON_SKIES_WEATHER:-}" ] || set -- --weather "$IRON_SKIES_WEATHER" "$@"
unset IRON_SKIES_PASSWORD

# stdbuf: Godot block-buffers stdout without a terminal, so `docker logs` would lag.
exec stdbuf -oL -eL "$(dirname -- "$0")/iron-skies-server.x86_64" --headless -- \
  --server --port "$port" --discovery-port 0 \
  --name "${IRON_SKIES_NAME:-Iron Skies}" "$@"
