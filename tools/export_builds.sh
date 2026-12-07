#!/usr/bin/env bash
# Build Linux and Windows release packages.
#
# Requirements:
#   * Godot 4.7.2 .NET build on PATH as `godot`
#   * matching mono export templates installed in
#     ~/.local/share/godot/export_templates/4.7.2.stable.mono/
#   * .NET SDK 10
#
# Usage: ./tools/export_builds.sh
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
cd "$root"

if ! command -v godot >/dev/null 2>&1; then
  echo "error: godot is not on PATH" >&2
  exit 1
fi


# Licence files ship next to every build (ADR-0015).
ship_licences() {
  for d in "$@"; do
    cp "$root/LICENSE" "$root/LICENSE-ASSETS.md" "$d/"
    [ -f "$root/THIRD_PARTY_NOTICES.txt" ] && cp "$root/THIRD_PARTY_NOTICES.txt" "$d/"
  done
}

mode="${1:-full}"
if [ "$mode" = "--minimal" ]; then
  mkdir -p build/minimal/linux build/minimal/windows

  echo "==> Linux Minimal (Normandy bundle only; optional terrain downloaded)"
  godot --headless --path game --export-release "Linux Minimal" \
    "$root/build/minimal/linux/iron-skies.x86_64"

  echo "==> Windows Minimal"
  godot --headless --path game --export-release "Windows Minimal" \
    "$root/build/minimal/windows/iron-skies.exe"

  ship_licences build/minimal/linux build/minimal/windows
  echo
  ls -lh build/minimal/linux build/minimal/windows
  echo
  echo "Optional terrain bundles are packaged separately by tools/package_terrain.py."
  exit 0
fi

mkdir -p build/linux build/windows build/server

echo "==> Linux"
godot --headless --path game --export-release "Linux" "$root/build/linux/iron-skies.x86_64"

echo "==> Windows"
godot --headless --path game --export-release "Windows" "$root/build/windows/iron-skies.exe"

echo "==> Linux dedicated server"
godot --headless --path game --export-release "Linux Server" "$root/build/server/iron-skies-server.x86_64"

ship_licences build/linux build/windows build/server
echo
ls -lh build/linux build/windows build/server
