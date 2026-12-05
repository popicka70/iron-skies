#!/usr/bin/env bash
# godot_profile.sh — shared helper: isolated Godot user-data for repo tools.
#
# Source this from a tool script, then call isolate_godot_profile <tool-name>
# before any godot invocation:
#
#   source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/lib/godot_profile.sh"
#   isolate_godot_profile cockpit_smoke_test
#
# Why: Godot resolves user:// (settings.cfg, logs, shader cache) under
# $XDG_DATA_HOME/godot/app_userdata/<project>. A run with the real user
# directory reads — and on exit rewrites — the developer's saved settings
# (bindings, last aircraft, theatre, start location), which both changes the
# test environment and touches the owner's profile. Every repo tool therefore
# gets an isolated user-data root, so results never depend on — and never
# touch — ~/.local/share.
#
# Precedence:
#   1. XDG_DATA_HOME already set by the caller (run_gates.sh exports
#      build/gates/xdg for the whole gate) -> left untouched.
#   2. IRON_SKIES_PROFILE_DIR set           -> used as the user-data root.
#   3. default                              -> <repo>/build/tool-profiles/<tool-name>
#      (build/ is git-ignored; one directory per tool keeps logs and caches
#      separate).
#
# Tools must not rely on saved settings: pass everything they need on the
# command line (--aircraft, --theatre, --start-location, ...). With no saved
# settings the game falls back to its built-in defaults (spitfire-mk9,
# airfield start, theatre resolution) — the same environment the gate's
# take-off goldens were recorded in.

# Directory of this helper (repo-root/tools/lib), resolved once at source time.
_GODOT_PROFILE_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

isolate_godot_profile() {  # <tool-name>
  local tool="${1:-}"
  if [ -z "$tool" ]; then
    echo "godot_profile.sh: isolate_godot_profile needs a tool name" >&2
    return 2
  fi
  if [ -n "${XDG_DATA_HOME:-}" ]; then
    # The caller chose the user-data root (e.g. run_gates.sh); respect it.
    return 0
  fi
  local repo_root
  repo_root="$(cd "$_GODOT_PROFILE_LIB/../.." && pwd)"
  local dir="${IRON_SKIES_PROFILE_DIR:-$repo_root/build/tool-profiles/$tool}"
  mkdir -p "$dir" || {
    echo "godot_profile.sh: cannot create $dir" >&2
    return 1
  }
  export XDG_DATA_HOME="$dir"
}