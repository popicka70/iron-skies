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

record=0
for arg in "$@"; do
  if [ "$arg" = "--" ]; then
    break
  fi
  if [ "$arg" = "--record" ]; then
    record=1
    break
  fi
done

if [ "$record" -eq 0 ]; then
  exec "${GODOT_BIN:-godot}" --path "$root/game" "$@"
fi

out_dir="${IRON_SKIES_RECORD_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/iron-skies/0042-owner/$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$out_dir"
printf '[record] output=%s (pacing.csv + perf.log)\n' "$out_dir" >&2
printf '[record] press F7 in flight to drop a "felt stutter" marker\n' >&2

injected=0
count="$#"
i=0
while [ "$i" -lt "$count" ]; do
  arg="$1"
  shift
  i=$((i + 1))
  if [ "$injected" -eq 0 ] && [ "$arg" = "--record" ]; then
    continue
  elif [ "$injected" -eq 0 ] && [ "$arg" = "--" ]; then
    injected=1
    set -- "$@" "--" "--pacing-trace" "$out_dir/pacing.csv" "--pacing-interactive" "--pacing-warmup" "2" "--pacing-seconds" "600" "--perf-trace"
  else
    set -- "$@" "$arg"
  fi
done

if [ "$injected" -eq 0 ]; then
  set -- "$@" "--" "--pacing-trace" "$out_dir/pacing.csv" "--pacing-interactive" "--pacing-warmup" "2" "--pacing-seconds" "600" "--perf-trace"
fi

rc_file="$out_dir/.godot.rc"
rm -f "$rc_file"
set +e
(
  set +e
  "${GODOT_BIN:-godot}" --path "$root/game" "$@" 2>&1
  printf '%s\n' "$?" >"$rc_file"
) | tee "$out_dir/perf.log"
rc="$(cat "$rc_file" 2>/dev/null || printf '1')"
rm -f "$rc_file"
exit "$rc"
