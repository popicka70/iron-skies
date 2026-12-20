#!/usr/bin/env bash
# Iron Skies automated Linux installer (checkout launcher).
#
# For distribution, `tools/build_installers.sh` bundles this script together with
# `linux_ui.py`, `installer_engine.py`, and `iron-skies.svg` into a single
# self-contained `build/installers/iron-skies-setup-linux.sh` release file.
set -euo pipefail

if command -v readlink >/dev/null 2>&1; then
  self="$(readlink -f -- "$0" 2>/dev/null || printf '%s' "$0")"
else
  self="$0"
fi
dir="$(CDPATH= cd -- "$(dirname -- "$self")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "error: python3 is required to run Iron Skies Setup." >&2
  exit 1
fi

export IRON_SKIES_SELF_SCRIPT="$self"
exec python3 "$dir/installer_engine.py" "$@"
