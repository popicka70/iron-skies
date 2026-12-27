#!/usr/bin/env bash
# Build Linux and Windows release packages.
#
# Requirements:
#   * Godot 4.7.2 .NET build on PATH as `godot`
#   * matching mono export templates installed in
#     ~/.local/share/godot/export_templates/4.7.2.stable.mono/
#   * .NET SDK 10
#
# Usage:
#   ./tools/export_builds.sh                   # full Linux, Windows, Linux Server
#   ./tools/export_builds.sh --minimal         # minimal Linux + Windows + Linux Server (mounts packs/*.pck)
#   ./tools/export_builds.sh --minimal-linux   # minimal Linux only
#   ./tools/export_builds.sh --minimal-windows # minimal Windows only
#   ./tools/export_builds.sh --minimal-server  # minimal Linux Server only
#
# Environment:
#   BUILD_DIR                     output directory (default: <repo>/build)
#   OIDC_CLIENT_CONFIG            path to local Google/OIDC Desktop client JSON
#                                 (default: <repo>/oidc-client.local.json; required for client exports)
#   IRON_SKIES_ALLOW_MISSING_OIDC set to 1 to allow client exports without oidc-client.json
#                                 (for forks / CI / custom-OIDC builds; Google sign-in will fail without it)
#
# Deliberately NOT isolated with tools/lib/godot_profile.sh, unlike every
# other Godot-launching tool here:
#   * Godot finds the export templates under
#     $XDG_DATA_HOME/godot/export_templates/4.7.2.stable.mono/ — an isolated
#     user-data root would hide them and every export would fail.
#   * An export never runs the project's game (no Main.tscn), so it never
#     reads or writes user://settings.cfg (written by the running game's
#     GameSettings.Save) — there is no developer profile to protect here.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
build_dir="${BUILD_DIR:-$root/build}"
oidc_client_config="${OIDC_CLIENT_CONFIG:-$root/oidc-client.local.json}"
allow_missing_oidc="${IRON_SKIES_ALLOW_MISSING_OIDC:-0}"
cd "$root"

if ! command -v godot >/dev/null 2>&1; then
  echo "error: godot is not on PATH" >&2
  exit 1
fi


# Licence files ship next to every build (ADR-0015).
ship_licences() {
  for d in "$@"; do
    cp "$root/LICENSE" "$root/LICENSE-ASSETS.md" "$d/"
    [ -f "$root/THIRD_PARTY_NOTICES.txt" ] && cp "$root/THIRD_PARTY_NOTICES.txt" "$d/" || true
  done
}

# Launch wrappers apply DOTNET_GCgen0size=0x400000 (spec 0038).
ship_launcher() {
  local platform="$1" dir="$2"
  case "$platform" in
    linux)   install -m 0755 "$root/tools/launchers/iron-skies.sh" "$dir/iron-skies.sh" ;;
    windows) cp "$root/tools/launchers/iron-skies.cmd" "$dir/iron-skies.cmd" ;;
    server)  install -m 0755 "$root/tools/launchers/iron-skies-server.sh" "$dir/iron-skies-server.sh" ;;
    *) echo "error: unknown launcher platform '$platform'" >&2; return 2 ;;
  esac
}

# Official desktop/shortcut icons (all rights reserved; LICENSE-ASSETS.md).
ship_icons() {
  local platform="$1" dir="$2"
  mkdir -p "$dir/icons"
  case "$platform" in
    linux)
      cp "$root/game/assets/ui/icon/iron-skies.svg" \
         "$root/game/assets/ui/icon/iron-skies-48.png" \
         "$root/game/assets/ui/icon/iron-skies-128.png" \
         "$root/game/assets/ui/icon/iron-skies-256.png" \
         "$root/game/assets/ui/icon/iron-skies-512.png" "$dir/icons/"
      ;;
    windows)
      cp "$root/game/assets/ui/icon/iron-skies.ico" "$dir/icons/"
      ;;
    server)
      rmdir "$dir/icons" 2>/dev/null || true
      ;;
    *) echo "error: unknown icon platform '$platform'" >&2; return 2 ;;
  esac
}

# Validate local Google/OIDC desktop client config before running client exports (ADR-0062).
# Kept outside git and outside game/ so Godot never packs it into server PCKs.
require_oidc_client_config() {
  local src="$oidc_client_config"
  if [ ! -f "$src" ]; then
    if [ "$allow_missing_oidc" = "1" ]; then
      echo "warning: OIDC client config missing ($src); shipping client build WITHOUT oidc-client.json (IRON_SKIES_ALLOW_MISSING_OIDC=1)." >&2
      return 0
    fi
    echo "error: missing OIDC client config: $src" >&2
    echo "  Client exports require Google Desktop OAuth JSON (client_id + client_secret) so Sign in with Google works." >&2
    echo "  Place your mode-0600 file at $root/oidc-client.local.json (or set OIDC_CLIENT_CONFIG=/path/to/file)." >&2
    echo "  For forks/CI/custom-OIDC builds without Google sign-in, set IRON_SKIES_ALLOW_MISSING_OIDC=1." >&2
    exit 2
  fi
  python3 - "$src" <<'PY'
import json, sys
path = sys.argv[1]
try:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
except Exception as exc:
    print(f"error: OIDC client config {path} is not valid JSON ({exc.__class__.__name__})", file=sys.stderr)
    sys.exit(2)
if not isinstance(data, dict):
    print(f"error: OIDC client config {path} must be a JSON object", file=sys.stderr)
    sys.exit(2)
src = data.get("installed") if isinstance(data.get("installed"), dict) else data
client_id = str(src.get("client_id") or src.get("clientId") or "").strip()
client_secret = str(src.get("client_secret") or src.get("clientSecret") or "").strip()
if not client_id or not client_secret:
    print(f"error: OIDC client config {path} must contain non-empty client_id and client_secret", file=sys.stderr)
    sys.exit(2)
PY
}

ship_oidc_client_config() {
  local src="$oidc_client_config"
  if [ ! -f "$src" ]; then
    [ "$allow_missing_oidc" = "1" ] && return 0
    echo "error: missing OIDC client config: $src" >&2
    exit 2
  fi
  for d in "$@"; do
    install -m 0600 "$src" "$d/oidc-client.json"
  done
}

# Modular world-pack installer + manifest (ADR-0028).
ship_pack_installer() {
  local platform="$1" dir="$2"
  mkdir -p "$dir/packs"
  cp "$root/tools/launchers/packs-README.txt" "$dir/packs/README.txt"
  if [ -f "$root/content/world-packs.json" ]; then
    cp "$root/content/world-packs.json" "$dir/world-packs.json"
  fi
  case "$platform" in
    linux|server)
      install -m 0755 "$root/tools/launchers/install-world-packs.sh" "$dir/install-world-packs.sh"
      ;;
    windows)
      cp "$root/tools/launchers/install-world-packs.ps1" "$dir/install-world-packs.ps1"
      cp "$root/tools/launchers/install-world-packs.cmd" "$dir/install-world-packs.cmd"
      ;;
    *) echo "error: unknown installer platform '$platform'" >&2; return 2 ;;
  esac
}

mode="${1:-full}"
case "$mode" in
  -h|--help)
    sed -n '2,24p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
  --minimal)
    require_oidc_client_config
    mkdir -p "$build_dir/minimal/linux" "$build_dir/minimal/windows" "$build_dir/minimal/server"

    echo "==> Linux Minimal (Normandy base; mounts modular world packs from packs/)"
    godot --headless --path game --export-release "Linux Minimal" \
      "$build_dir/minimal/linux/iron-skies.x86_64"

    echo "==> Windows Minimal"
    godot --headless --path game --export-release "Windows Minimal" \
      "$build_dir/minimal/windows/iron-skies.exe"

    echo "==> Linux Server Minimal"
    godot --headless --path game --export-release "Linux Server Minimal" \
      "$build_dir/minimal/server/iron-skies-server.x86_64"

    ship_licences "$build_dir/minimal/linux" "$build_dir/minimal/windows" "$build_dir/minimal/server"
    ship_launcher linux "$build_dir/minimal/linux"
    ship_launcher windows "$build_dir/minimal/windows"
    ship_launcher server "$build_dir/minimal/server"
    ship_icons linux "$build_dir/minimal/linux"
    ship_icons windows "$build_dir/minimal/windows"
    ship_oidc_client_config "$build_dir/minimal/linux" "$build_dir/minimal/windows"
    ship_pack_installer linux "$build_dir/minimal/linux"
    ship_pack_installer windows "$build_dir/minimal/windows"
    ship_pack_installer server "$build_dir/minimal/server"
    echo
    ls -lh "$build_dir/minimal/linux" "$build_dir/minimal/windows" "$build_dir/minimal/server"
    echo
    echo "Modular world .pck packs are built by tools/build_pck_packs.py (ADR-0028)."
    exit 0
    ;;
  --minimal-linux)
    require_oidc_client_config
    mkdir -p "$build_dir/minimal/linux"

    echo "==> Linux Minimal (Normandy base; mounts modular world packs from packs/)"
    godot --headless --path game --export-release "Linux Minimal" \
      "$build_dir/minimal/linux/iron-skies.x86_64"

    ship_licences "$build_dir/minimal/linux"
    ship_launcher linux "$build_dir/minimal/linux"
    ship_icons linux "$build_dir/minimal/linux"
    ship_oidc_client_config "$build_dir/minimal/linux"
    ship_pack_installer linux "$build_dir/minimal/linux"
    echo
    ls -lh "$build_dir/minimal/linux"
    exit 0
    ;;
  --minimal-windows)
    require_oidc_client_config
    mkdir -p "$build_dir/minimal/windows"

    echo "==> Windows Minimal"
    godot --headless --path game --export-release "Windows Minimal" \
      "$build_dir/minimal/windows/iron-skies.exe"

    ship_licences "$build_dir/minimal/windows"
    ship_launcher windows "$build_dir/minimal/windows"
    ship_icons windows "$build_dir/minimal/windows"
    ship_oidc_client_config "$build_dir/minimal/windows"
    ship_pack_installer windows "$build_dir/minimal/windows"
    echo
    ls -lh "$build_dir/minimal/windows"
    exit 0
    ;;
  --minimal-server)
    mkdir -p "$build_dir/minimal/server"

    echo "==> Linux Server Minimal"
    godot --headless --path game --export-release "Linux Server Minimal" \
      "$build_dir/minimal/server/iron-skies-server.x86_64"

    ship_licences "$build_dir/minimal/server"
    ship_launcher server "$build_dir/minimal/server"
    ship_pack_installer server "$build_dir/minimal/server"
    echo
    ls -lh "$build_dir/minimal/server"
    exit 0
    ;;
  full|--full)
    ;;
  *)
    echo "error: unknown mode '$mode' (expected --minimal, --minimal-linux, --minimal-windows, --minimal-server, or --full)" >&2
    exit 2
    ;;
esac

require_oidc_client_config
mkdir -p "$build_dir/linux" "$build_dir/windows" "$build_dir/server"

echo "==> Linux"
godot --headless --path game --export-release "Linux" "$build_dir/linux/iron-skies.x86_64"

echo "==> Windows"
godot --headless --path game --export-release "Windows" "$build_dir/windows/iron-skies.exe"

echo "==> Linux dedicated server"
godot --headless --path game --export-release "Linux Server" "$build_dir/server/iron-skies-server.x86_64"

ship_licences "$build_dir/linux" "$build_dir/windows" "$build_dir/server"
ship_launcher linux "$build_dir/linux"
ship_launcher windows "$build_dir/windows"
ship_launcher server "$build_dir/server"
ship_icons linux "$build_dir/linux"
ship_icons windows "$build_dir/windows"
ship_oidc_client_config "$build_dir/linux" "$build_dir/windows"
echo
ls -lh "$build_dir/linux" "$build_dir/windows" "$build_dir/server"
