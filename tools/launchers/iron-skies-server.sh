#!/usr/bin/env sh
# Launch exported Iron Skies dedicated server with a 4 MiB .NET Gen0 GC budget (spec 0038).
# Override with DOTNET_GCgen0size=<hex> in the environment.
set -eu
if command -v readlink >/dev/null 2>&1; then
  script="$(readlink -f -- "$0" 2>/dev/null || printf '%s' "$0")"
else
  script="$0"
fi
dir="$(CDPATH= cd -- "$(dirname -- "$script")" && pwd)"
export DOTNET_GCgen0size="${DOTNET_GCgen0size:-0x400000}"
exec "$dir/iron-skies-server.x86_64" "$@"
