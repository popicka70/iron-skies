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
#   ./tools/export_builds.sh --minimal         # minimal Linux + Windows (Normandy only)
#   ./tools/export_builds.sh --minimal-linux   # minimal Linux only
#   ./tools/export_builds.sh --minimal-windows # minimal Windows only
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

mode="${1:-full}"
case "$mode" in
  -h|--help)
    sed -n '2,23p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
  --minimal)
    mkdir -p "$build_dir/minimal/linux" "$build_dir/minimal/windows"

    echo "==> Linux Minimal (Normandy sample + structures/forests; optional terrain downloaded)"
    godot --headless --path game --export-release "Linux Minimal" \
      "$build_dir/minimal/linux/iron-skies.x86_64"

    echo "==> Windows Minimal"
    godot --headless --path game --export-release "Windows Minimal" \
      "$build_dir/minimal/windows/iron-skies.exe"

    ship_licences "$build_dir/minimal/linux" "$build_dir/minimal/windows"
    ship_launcher linux "$build_dir/minimal/linux"
    ship_launcher windows "$build_dir/minimal/windows"
    echo
    ls -lh "$build_dir/minimal/linux" "$build_dir/minimal/windows"
    echo
    echo "Optional terrain bundles are packaged separately by tools/package_terrain.py."
    exit 0
    ;;
  --minimal-linux)
    mkdir -p "$build_dir/minimal/linux"

    echo "==> Linux Minimal (Normandy sample + structures/forests; optional terrain downloaded)"
    godot --headless --path game --export-release "Linux Minimal" \
      "$build_dir/minimal/linux/iron-skies.x86_64"

    ship_licences "$build_dir/minimal/linux"
    ship_launcher linux "$build_dir/minimal/linux"
    echo
    ls -lh "$build_dir/minimal/linux"
    exit 0
    ;;
  --minimal-windows)
    mkdir -p "$build_dir/minimal/windows"

    echo "==> Windows Minimal"
    godot --headless --path game --export-release "Windows Minimal" \
      "$build_dir/minimal/windows/iron-skies.exe"

    ship_licences "$build_dir/minimal/windows"
    ship_launcher windows "$build_dir/minimal/windows"
    echo
    ls -lh "$build_dir/minimal/windows"
    exit 0
    ;;
  full|--full)
    ;;
  *)
    echo "error: unknown mode '$mode' (expected --minimal, --minimal-linux, --minimal-windows, or --full)" >&2
    exit 2
    ;;
esac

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
echo
ls -lh "$build_dir/linux" "$build_dir/windows" "$build_dir/server"
