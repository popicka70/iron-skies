#!/usr/bin/env sh
# Launch Iron Skies from the repository checkout with a 4 MiB .NET Gen0 GC
# budget (spec 0038: eliminates 13-21 ms Gen1 pauses over dense cities).
# Override with DOTNET_GCgen0size=<hex> or GODOT_BIN=<path>.
set -eu
if command -v readlink >/dev/null 2>&1; then
  script="$(readlink -f -- "$0" 2>/dev/null || printf '%s' "$0")"
else
  script="$0"
fi
root="$(CDPATH= cd -- "$(dirname -- "$script")/.." && pwd)"
export DOTNET_GCgen0size="${DOTNET_GCgen0size:-0x400000}"
exec "${GODOT_BIN:-godot}" --path "$root/game" "$@"
