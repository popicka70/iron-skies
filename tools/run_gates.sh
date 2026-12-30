#!/usr/bin/env bash
# run_gates.sh — the whole merge gate in one command.
#
# Runs the verification gate for merges and releases
# (docs/agent-orchestration.md §Evaluation):
#
#   1. refuses to start on a conflicted tree — unmerged paths
#      (git diff --diff-filter=U) or conflict markers (^<<<<<<< |^>>>>>>> )
#      in tracked text files; prints the files and exits 2.
#   2. build first (fail fast — aborts before launching tests if build fails):
#      dotnet build game/IronSkies.Game.csproj, plus
#      godot --headless --path game --import when imported assets changed (or
#      --force-import / missing cache), restoring game/assets/terrain and
#      game/default_bus_layout.tres afterwards.
#   3. remaining checks in parallel under an atomic flock-guarded Godot-process
#      semaphore (never takes /tmp/iron-skies-gpu.lock), longest checks first:
#      takeoffs, net, formation, gunner, unittest (Release), python (parallel),
#      mission, strike, destruction, alloc, licenses, docs, sizes.
#   4. timing: the unit tests with a time limit, alone, after everything else.
#   5. prints a summary table (check, result, key number, seconds) and exits
#      non-zero if anything failed. Logs stay under build/gates/<timestamp>/.
#
# All Godot invocations run with an isolated absolute user-data dir
# (XDG_DATA_HOME=$ROOT/build/gates/xdg), so results never depend on — and never
# touch — the developer's settings.cfg.
#
# Usage:
#   tools/run_gates.sh                      # the full 15-check gate
#   tools/run_gates.sh --changed [base-ref] # path-scoped checks vs base-ref (default origin/main or main)
#   tools/run_gates.sh --quick              # build + unittest + python + licenses + docs + sizes + timing
#   tools/run_gates.sh --only mission,net
#   tools/run_gates.sh --skip takeoffs,net
#   tools/run_gates.sh --jobs 6             # at most 6 concurrent Godot processes
#   tools/run_gates.sh --force-import       # always run godot --import in build
#   tools/run_gates.sh --no-lock            # bypass the cross-worktree gate lock
#   tools/run_gates.sh --print-plan         # print selected checks and exit 0
#
# Checks: build unittest python licenses docs sizes takeoffs mission formation strike
# gunner destruction net alloc timing. `--only` runs exactly the named checks (no implicit build — the
# Godot checks use the compiled assembly in game/.godot/mono, so rebuild or
# include `build` after code changes). `--skip` removes checks from whatever
# set is selected. Heavy runs serialize across worktrees with `flock -o` on
# `/tmp/iron-skies-gate-runner.lock` so sibling gates do not starve `timing` or
# `python` (light `docs,licenses,sizes` runs bypass the lock). Exit codes: 0 all
# selected checks passed, 1 any failed, 2 the gate refused to start (conflicted
# tree, bad options).
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_PATH="$SCRIPT_DIR/$(basename "${BASH_SOURCE[0]}")"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ORIG_ARGS=("$@")
cd "$ROOT" || exit 2

ALL_CHECKS=(build unittest python licenses docs sizes takeoffs mission formation strike gunner destruction net alloc timing)
QUICK_CHECKS=(build unittest python licenses docs sizes timing)
PRIORITY_ORDER=(takeoffs net formation gunner unittest python mission strike destruction licenses docs sizes)

_nproc="$(nproc 2>/dev/null || echo 8)"
_half=$(( _nproc / 2 ))
if [ "$_half" -lt 4 ]; then
  JOBS=4
elif [ "$_half" -gt 6 ]; then
  JOBS=6
else
  JOBS="$_half"
fi

ONLY=""
SKIP=""
QUICK=0
CHANGED=0
CHANGED_BASE=""
FORCE_IMPORT=0
NO_LOCK=0
PRINT_PLAN=0

usage() {
  sed -n '2,47p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

in_list() {  # <csv> <name> -> 0 when <name> is one of the comma-separated items
  local IFS=','
  local item
  for item in $1; do
    [ "$item" = "$2" ] && return 0
  done
  return 1
}

while [ $# -gt 0 ]; do
  case "$1" in
    --jobs)   JOBS="${2:-}"; shift 2 ;;
    --skip)   SKIP="${2:-}"; shift 2 ;;
    --only)   ONLY="${2:-}"; shift 2 ;;
    --quick)  QUICK=1; shift ;;
    --changed)
      CHANGED=1
      if [ $# -ge 2 ] && [ -n "${2:-}" ] && [[ "${2}" != -* ]]; then
        CHANGED_BASE="$2"
        shift 2
      else
        shift
      fi
      ;;
    --force-import) FORCE_IMPORT=1; shift ;;
    --no-lock)      NO_LOCK=1; shift ;;
    --print-plan)   PRINT_PLAN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "run_gates.sh: unknown option '$1'" >&2; usage >&2; exit 2 ;;
  esac
done

case "$JOBS" in
  ''|*[!0-9]*) echo "run_gates.sh: --jobs needs a positive integer" >&2; exit 2 ;;
esac
[ "$JOBS" -ge 1 ] || { echo "run_gates.sh: --jobs needs a positive integer" >&2; exit 2; }
mode_count=0
[ -n "$ONLY" ] && mode_count=$((mode_count + 1))
[ "$QUICK" -eq 1 ] && mode_count=$((mode_count + 1))
[ "$CHANGED" -eq 1 ] && mode_count=$((mode_count + 1))
if [ "$mode_count" -gt 1 ]; then
  echo "run_gates.sh: --quick, --only, and --changed are mutually exclusive" >&2
  exit 2
fi
for name in ${ONLY//,/ }; do
  in_list "$(IFS=,; echo "${ALL_CHECKS[*]}")" "$name" || {
    echo "run_gates.sh: unknown check '$name' (valid: ${ALL_CHECKS[*]})" >&2
    exit 2
  }
done
for name in ${SKIP//,/ }; do
  in_list "$(IFS=,; echo "${ALL_CHECKS[*]}")" "$name" || {
    echo "run_gates.sh: unknown check '$name' (valid: ${ALL_CHECKS[*]})" >&2
    exit 2
  }
done

# ---------------------------------------------------------------------------
# 1. Conflict guard: refuse to start on a tree the merge left behind.
# ---------------------------------------------------------------------------
git rev-parse --git-dir >/dev/null 2>&1 || {
  echo "run_gates.sh: $ROOT is not a git checkout" >&2
  exit 2
}

unmerged="$(git diff --name-only --diff-filter=U 2>/dev/null)"
if [ -n "$unmerged" ]; then
  echo "run_gates.sh: refusing to run the gate — unmerged paths:" >&2
  echo "$unmerged" >&2
  exit 2
fi
# git grep searches tracked files only; -I skips binaries. Exit 1 = no match.
markers="$(git grep -I -n -E '^(<<<<<<< |>>>>>>> )' 2>/dev/null)"
if [ -n "$markers" ]; then
  echo "run_gates.sh: refusing to run the gate — conflict markers in tracked files:" >&2
  echo "$markers" >&2
  exit 2
fi

# ---------------------------------------------------------------------------
# Changed-path collection & tier classification (--changed, --import check)
# ---------------------------------------------------------------------------
resolve_base_ref() {
  if [ -n "$CHANGED_BASE" ]; then
    git rev-parse --verify --quiet "$CHANGED_BASE" >/dev/null 2>&1 || {
      echo "run_gates.sh: unknown base ref '$CHANGED_BASE'" >&2
      exit 2
    }
    echo "$CHANGED_BASE"
    return
  fi
  if git rev-parse --verify --quiet origin/main >/dev/null 2>&1; then
    echo "origin/main"
  elif git rev-parse --verify --quiet main >/dev/null 2>&1; then
    echo "main"
  else
    echo "HEAD"
  fi
}

collect_changed_files() {  # [base-ref] -> newline-separated unique repo-relative paths
  local base="$1"
  {
    if [ -n "$base" ] && git rev-parse --verify --quiet "$base" >/dev/null 2>&1; then
      git diff --name-only "$base...HEAD" 2>/dev/null || true
    fi
    git diff --name-only 2>/dev/null || true
    git diff --name-only --cached 2>/dev/null || true
    git ls-files --others --exclude-standard 2>/dev/null || true
  } | awk 'NF && !seen[$0]++'
}

classify_changed_checks() {  # reads newline-separated paths on stdin; prints check names
  local paths=() line
  while IFS= read -r line; do
    [ -n "$line" ] && paths+=("$line")
  done

  if [ "${#paths[@]}" -eq 0 ]; then
    echo "docs"
    return
  fi

  local need_full=0 need_game=0 need_python=0 need_licenses=0
  local p
  for p in "${paths[@]}"; do
    case "$p" in
      src/IronSkies.FlightModel/*|\
      game/assets/aircraft/*/aircraft.json|\
      game/assets/aircraft/*/aero.csv|\
      game/assets/aircraft/*/loadouts.json|\
      game/assets/aircraft/*/gunners.json|\
      game/assets/stores/*|\
      game/assets/ai/*|\
      game/assets/structures/destruction.json|\
      game/scripts/Main*.cs|\
      game/scripts/Multiplayer*|\
      game/scripts/World/*Obstacle*|\
      game/scripts/World/*Destruction*|\
      game/scripts/World/StructureStreamer*.cs|\
      game/project.godot|\
      IronSkies.sln|\
      *.csproj|\
      */IronSkies.*.csproj|\
      tools/run_gates.sh|\
      tools/check_takeoffs.py|\
      tools/net_smoke_test.sh)
        need_full=1
        ;;
      game/assets/aircraft/*/damage.json)
        need_game=1
        need_python=1
        ;;
      game/*|art/*|tests/IronSkies.FlightModel.Tests/*)
        need_game=1
        ;;
      tools/*|tests/python/*|theatres/*)
        need_python=1
        ;;
      LICENSE*|docs/assets-and-licensing.md)
        need_licenses=1
        ;;
    esac
  done

  if [ "$need_full" -eq 1 ]; then
    echo "${ALL_CHECKS[*]}"
    return
  fi

  local wanted=()
  if [ "$need_game" -eq 1 ]; then
    wanted+=(build unittest timing)
    [ "$need_python" -eq 1 ] && wanted+=(python)
    wanted+=(licenses docs sizes)
  elif [ "$need_python" -eq 1 ]; then
    wanted+=(python licenses docs sizes)
  else
    [ "$need_licenses" -eq 1 ] && wanted+=(licenses)
    wanted+=(docs)
  fi

  local out=() c
  for c in "${ALL_CHECKS[@]}"; do
    if in_list "$(IFS=,; echo "${wanted[*]}")" "$c"; then
      out+=("$c")
    fi
  done
  echo "${out[*]}"
}

needs_godot_import() {
  [ "$FORCE_IMPORT" -eq 1 ] && return 0
  [ ! -d "$ROOT/game/.godot/imported" ] && return 0
  if ! python3 "$ROOT/tools/workflow/status.py" --check-imports >/dev/null 2>&1; then
    return 0
  fi

  local base=""
  if [ "$CHANGED" -eq 1 ]; then
    base="$(resolve_base_ref)"
  else
    local cur_branch
    cur_branch="$(git branch --show-current 2>/dev/null || true)"
    if [ -n "$cur_branch" ] && [ "$cur_branch" != "main" ]; then
      base="$(resolve_base_ref)"
    elif git rev-parse --verify --quiet HEAD~1 >/dev/null 2>&1; then
      base="HEAD~1"
    fi
  fi

  local p
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    case "$p" in
      game/project.godot|\
      *.glb|*.gltf|*.png|*.jpg|*.jpeg|*.webp|*.svg|*.ico|\
      *.tscn|*.tres|*.gdshader|*.gdshaderinc|*.glsl|*.glslinc|*.import|*.wav|*.ogg)
        return 0
        ;;
    esac
  done < <(collect_changed_files "$base")
  return 1
}

# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------
SELECTED=()
CHANGED_FILES_LIST=""
if [ -n "$ONLY" ]; then
  IFS=',' read -ra _wanted <<<"$ONLY"
elif [ "$QUICK" -eq 1 ]; then
  _wanted=("${QUICK_CHECKS[@]}")
elif [ "$CHANGED" -eq 1 ]; then
  RESOLVED_BASE="$(resolve_base_ref)"
  CHANGED_FILES_LIST="$(collect_changed_files "$RESOLVED_BASE")"
  read -ra _wanted <<<"$(printf '%s\n' "$CHANGED_FILES_LIST" | classify_changed_checks)"
else
  _wanted=("${ALL_CHECKS[@]}")
fi

for name in "${_wanted[@]}"; do
  [ -n "$name" ] || continue
  in_list "$SKIP" "$name" && continue
  SELECTED+=("$name")
done
if [ "${#SELECTED[@]}" -eq 0 ]; then
  echo "run_gates.sh: no checks selected" >&2
  exit 2
fi

TAKEOFFS_JOBS=$(( JOBS > 6 ? 6 : JOBS ))

if [ "$PRINT_PLAN" -eq 1 ]; then
  echo "checks: ${SELECTED[*]}"
  echo "jobs: $JOBS"
  echo "takeoffs_jobs: $TAKEOFFS_JOBS"
  if [ "$CHANGED" -eq 1 ]; then
    echo "base: $RESOLVED_BASE"
    if [ -n "$CHANGED_FILES_LIST" ]; then
      echo "changed:"
      printf '%s\n' "$CHANGED_FILES_LIST" | sed 's/^/  /'
    else
      echo "changed: (none)"
    fi
  fi
  exit 0
fi

# ---------------------------------------------------------------------------
# Worktree readiness guard: fail fast in unprepared worktrees (missing terrain
# sets, LFS pointers, or import cache) instead of failing minutes into a gate.
# ---------------------------------------------------------------------------
need_worktree_assets=0
for name in "${SELECTED[@]}"; do
  case "$name" in
    docs|licenses|sizes) ;;
    *) need_worktree_assets=1; break ;;
  esac
done
if [ "$need_worktree_assets" -eq 1 ]; then
  wt_msg="$(python3 "$ROOT/tools/workflow/status.py" --check-worktree 2>&1)" || {
    echo "run_gates.sh: refusing to run the gate — $wt_msg" >&2
    exit 2
  }
fi

# ---------------------------------------------------------------------------
# Cross-worktree gate lock: running heavy gates from sibling worktrees at the
# same time drives CPU load above 30, timing out python checks and preempting
# timing. flock -o closes the lock fd before exec so dotnet/VBCSCompiler never
# inherits it; light checks (docs/licenses/sizes) bypass the lock.
# ---------------------------------------------------------------------------
GATE_LOCK="${IRON_SKIES_GATE_LOCK_FILE:-/tmp/iron-skies-gate-runner.lock}"
if [ "$need_worktree_assets" -eq 1 ] && [ "$NO_LOCK" -eq 0 ] \
  && [ "${IRON_SKIES_NO_GATE_LOCK:-0}" != "1" ] \
  && [ "${IRON_SKIES_GATE_LOCKED:-0}" != "1" ] \
  && command -v flock >/dev/null 2>&1; then
  if ! flock -n "$GATE_LOCK" true 2>/dev/null; then
    echo "run_gates.sh: waiting for $GATE_LOCK (another worktree gate is running)..." >&2
  fi
  exec env IRON_SKIES_GATE_LOCKED=1 DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER=1 \
    flock -o "$GATE_LOCK" bash "$SCRIPT_PATH" "${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"}"
fi

TS="$(date +%Y%m%d-%H%M%S)"
LOGDIR="$ROOT/build/gates/$TS"
mkdir -p "$LOGDIR" "$ROOT/build/gates/xdg"
# Isolated Godot user data for every invocation below (check_takeoffs.py and
# net_smoke_test.sh inherit it): settings.cfg, logs and caches stay under
# $ROOT/build/gates/xdg (absolute path per XDG spec) and ~/.local/share is untouched.
export XDG_DATA_HOME="$ROOT/build/gates/xdg"
SUMMARY="$LOGDIR/summary.tsv"
: > "$SUMMARY"

echo "iron-skies merge gate"
echo "  repo:      $ROOT"
echo "  branch:    $(git branch --show-current 2>/dev/null || echo '?')  @ $(git rev-parse --short HEAD 2>/dev/null || echo '?')"
echo "  jobs:      $JOBS (max concurrent Godot processes)"
echo "  checks:    ${SELECTED[*]}"
echo "  logs:      $LOGDIR"
echo "  user-data: $XDG_DATA_HOME (isolated)"
echo

# ---------------------------------------------------------------------------
# Atomic Godot-process semaphore (flock-guarded slot counter)
# ---------------------------------------------------------------------------
SEM_AVAIL="$LOGDIR/.sem.avail"
SEM_LOCK="$LOGDIR/.sem.lock"

sem_init() {  # <tokens>
  printf '%s\n' "$1" > "$SEM_AVAIL"
  : > "$SEM_LOCK"
}

sem_acquire() {  # <slots>
  local need="$1"
  [ "$need" -le 0 ] && return 0
  while :; do
    if (
      flock -x 9
      local avail
      read -r avail < "$SEM_AVAIL"
      if [ "${avail:-0}" -ge "$need" ]; then
        printf '%s\n' $(( avail - need )) > "$SEM_AVAIL"
        exit 0
      fi
      exit 1
    ) 9>"$SEM_LOCK"; then
      return 0
    fi
    sleep 0.1
  done
}

sem_release() {  # <slots>
  local n="$1"
  [ "$n" -le 0 ] && return 0
  (
    flock -x 9
    local avail
    read -r avail < "$SEM_AVAIL"
    printf '%s\n' $(( ${avail:-0} + n )) > "$SEM_AVAIL"
  ) 9>"$SEM_LOCK"
}

slots_for() {  # <check> -> Godot processes the check runs at once
  case "$1" in
    takeoffs) echo "$TAKEOFFS_JOBS" ;;
    net) echo 3 ;;       # server + 2 clients
    mission|formation|strike|gunner|destruction|alloc) echo 1 ;;
    *) echo 0 ;;
  esac
}

# ---------------------------------------------------------------------------
# Check plumbing
# ---------------------------------------------------------------------------
RESULT=""
KEY=""
finish() { RESULT="$1"; KEY="$2"; }

record() {  # <name> <result> <key> <seconds>
  printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" >> "$SUMMARY"
}

run_timed() {  # <log> <timeout-sec> <cmd...>
  local log="$1" tmo="$2"
  shift 2
  timeout -k 15 "$tmo" "$@" >>"$log" 2>&1
}

last_match() {  # <log> <extended-regex> -> last matching substring, or empty
  grep -Eo "$2" "$1" 2>/dev/null | tail -1
}

pick_free_port() {
  python3 - <<'PY'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    s.bind(("127.0.0.1", 0))
    print(s.getsockname()[1])
finally:
    s.close()
PY
}

run_check() {  # <name> — one check: slots, timeout (inside gate_*), log, record
  local name="$1" log="$LOGDIR/$1.log" slots start end secs
  slots="$(slots_for "$name")"
  [ "$slots" -gt "$JOBS" ] && slots="$JOBS"  # never wait for slots that do not exist
  sem_acquire "$slots"
  start=$(date +%s)
  : > "$log"
  "gate_$name" "$log"
  sem_release "$slots"
  end=$(date +%s)
  secs=$((end - start))
  [ -n "$RESULT" ] || { RESULT=FAIL; KEY="crashed"; }
  record "$name" "$RESULT" "${KEY:--}" "$secs"
  printf '[%4ss] %-9s %-4s %s\n' "$secs" "$name" "$RESULT" "$KEY"
}

# ---------------------------------------------------------------------------
# The checks (each writes its full log to build/gates/<ts>/<name>.log)
# ---------------------------------------------------------------------------
missing_uids() {  # scripts and shaders whose .uid is not in Git; Godot would write a new one in every checkout
  comm -23 \
    <(git ls-files -- 'game/*.cs' 'game/*.gd' 'game/*.gdshader' 'game/*.gdshaderinc' | sort) \
    <(git ls-files -- 'game/*.uid' | sed 's/\.uid$//' | sort)
}

gate_build() {
  local log="$1" rc=0 key missing import_note="import skipped (no asset changes)"
  missing="$(missing_uids)"
  if [ -n "$missing" ]; then
    printf 'No .uid in Git for:\n%s\nRun XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import and commit the .uid files.\n' \
      "$missing" | tee -a "$log" >&2
    finish FAIL "$(printf '%s\n' "$missing" | wc -l) file(s) without a committed .uid (see log)"
    return
  fi
  echo "== dotnet build game/IronSkies.Game.csproj ==" >>"$log"
  run_timed "$log" 900 dotnet build game/IronSkies.Game.csproj --nologo || rc=$?
  if [ "$rc" -ne 0 ]; then
    finish FAIL "dotnet build exit=$rc"
    return
  fi
  if needs_godot_import; then
    local import_issues
    import_issues="$(python3 "$ROOT/tools/workflow/status.py" --check-imports 2>&1 || true)"
    if printf '%s\n' "$import_issues" | grep -q 'volumetric_clouds_\*\.res'; then
      echo "== clearing stale volumetric_clouds_*.{res,md5} before import ==" >>"$log"
      rm -f "$ROOT"/game/.godot/imported/volumetric_clouds_*.res "$ROOT"/game/.godot/imported/volumetric_clouds_*.md5
    fi
    echo "== godot --headless --path game --import ==" >>"$log"
    rc=0
    run_timed "$log" 900 godot --headless --path game --import || rc=$?
    # The import rewrites terrain .import files and default_bus_layout.tres; restore them.
    if ! git checkout -- game/assets/terrain game/default_bus_layout.tres 2>>"$log"; then
      echo "warning: 'git checkout -- game/assets/terrain game/default_bus_layout.tres' failed" >>"$log"
    fi
    if [ "$rc" -ne 0 ]; then
      finish FAIL "godot import exit=$rc"
      return
    fi
    import_note="built+imported"
  else
    echo "== godot --import skipped (no asset changes) ==" >>"$log"
  fi
  if ! python3 "$ROOT/tools/workflow/status.py" --check-imports >>"$log" 2>&1; then
    finish FAIL "incomplete or stale Godot import cache (see log)"
    return
  fi
  echo "== MergeTest: aircraft parts merged into one mesh keep triangles, animation and tangents ==" >>"$log"
  run_timed "$log" 300 godot --headless --path game scenes/MergeTest.tscn || rc=$?
  if [ "$rc" -ne 0 ]; then
    finish FAIL "merged aircraft meshes exit=$rc (search the log for [merge-test])"
    return
  fi
  key="$(last_match "$log" 'Build succeeded\.')"
  finish PASS "${key:-$import_note}"
}

gate_unittest() {  # dotnet test (C# unit tests, Release); the timed ones too, unless "timing" runs them alone
  local log="$1" rc=0 key
  local -a filter=()
  in_list "$(IFS=,; echo "${SELECTED[*]}")" timing && filter=(--filter 'Category!=WallClock')
  # Match IronSkies.Game.csproj (<TieredCompilation>false</TieredCompilation>, ADR-0007):
  # prevents tiered-JIT OSR bookkeeping (~7 KiB) from flaking zero-allocation tests under parallel gate load.
  run_timed "$log" 1200 env DOTNET_TieredCompilation=0 dotnet test tests/IronSkies.FlightModel.Tests -c Release --nologo "${filter[@]}" || rc=$?
  key="$(last_match "$log" 'Failed: +[0-9]+, Passed: +[0-9]+')"
  if [ "$rc" -eq 0 ]; then
    finish PASS "${key:-passed}"
  else
    finish FAIL "exit=$rc ${key:-no summary}"
  fi
}

gate_timing() {  # unit tests with a time limit (WallClockCollection), with nothing else of this gate running
  local log="$1" rc=0 key load
  read -r load _ < /proc/loadavg
  run_timed "$log" 600 env DOTNET_TieredCompilation=0 dotnet test tests/IronSkies.FlightModel.Tests -c Release --nologo --filter 'Category=WallClock' || rc=$?
  key="$(last_match "$log" 'Failed: +[0-9]+, Passed: +[0-9]+')"
  if [ "$rc" -eq 0 ] && [ -n "$key" ]; then  # a filter that matches nothing also exits 0
    finish PASS "$key"
  else
    finish FAIL "exit=$rc ${key:-no summary} load=$load"
  fi
}

gate_python() {  # parallel python unit tests + fleet gun placement & crew station gates (Specs 0091, 0095-0108)
  local log="$1" rc=0 key
  # Every step runs, also after a failed one: a host with failing unit tests must still check the fleet.
  run_timed "$log" 600 bash -c '
    failed=""
    python3 tools/run_python_tests.py || failed="$failed unit-tests"
    python3 tools/check_gun_placement.py || failed="$failed gun-placement"
    python3 tools/check_side_profile.py || failed="$failed side-profile"
    python3 tools/check_crew_stations.py --require-all || failed="$failed crew-stations"
    python3 tools/check_station_arcs.py || failed="$failed station-arcs"
    python3 tools/check_damage_data.py || failed="$failed damage-data"
    [ -z "$failed" ] || { echo "FAILED STEPS:$failed"; exit 1; }' || rc=$?
  key="$(last_match "$log" 'Ran [0-9]+ tests')"
  if [ "$rc" -eq 0 ]; then
    finish PASS "${key:-ok}"
  else
    finish FAIL "exit=$rc ${key:-no summary} $(last_match "$log" 'FAILED STEPS:.*')"
  fi
}

gate_licenses() {
  local log="$1" rc=0 key
  run_timed "$log" 300 python3 tools/check_licenses.py || rc=$?
  key="$(grep -v '^[[:space:]]*$' "$log" 2>/dev/null | tail -1)"
  if [ "$rc" -eq 0 ]; then
    finish PASS "${key:-ok}"
  else
    finish FAIL "exit=$rc ${key:-}"
  fi
}

gate_docs() {
  local log="$1" rc=0 key
  run_timed "$log" 120 python3 tools/check_docs.py --warn-only || rc=$?
  key="$(grep -v '^[[:space:]]*$' "$log" 2>/dev/null | tail -1)"
  if [ "$rc" -ne 0 ]; then
    finish FAIL "exit=$rc ${key:-}"
  elif echo "$key" | grep -q '^DOCS WARN:'; then
    finish WARN "$key"
  else
    finish PASS "${key:-DOCS OK}"
  fi
}

gate_sizes() {
  local log="$1" rc=0 key
  run_timed "$log" 120 python3 tools/check_file_sizes.py || rc=$?
  key="$(grep -v '^[[:space:]]*$' "$log" 2>/dev/null | tail -1)"
  if [ "$rc" -eq 0 ]; then
    finish PASS "${key:-FILE SIZES OK}"
  else
    finish FAIL "exit=$rc ${key:-}"
  fi
}

gate_takeoffs() {  # all-aircraft take-off goldens (isolated user data)
  local log="$1" rc=0 key
  run_timed "$log" 5400 python3 tools/check_takeoffs.py --jobs "$TAKEOFFS_JOBS" || rc=$?
  key="$(grep -v '^[[:space:]]*$' "$log" 2>/dev/null | tail -1)"
  if [ "$rc" -eq 0 ]; then
    finish PASS "${key:-ok}"
  else
    finish FAIL "exit=$rc ${key:-}"
  fi
}

gate_mission() {
  local log="$1" rc=0 key
  run_timed "$log" 900 godot --headless --path game scenes/Main.tscn \
    -- --mission-test || rc=$?
  key="$(last_match "$log" 'landed=[0-9]+')"
  if [ "$rc" -eq 0 ] && grep -Eq 'landed=1([^0-9]|$)' "$log"; then
    finish PASS "landed=1"
  else
    finish FAIL "exit=$rc ${key:-no landed= line}"
  fi
}

gate_formation() {
  local log="$1" rc=0 key
  run_timed "$log" 1800 godot --headless --path game scenes/Main.tscn \
    -- --formation-test || rc=$?
  key="$(last_match "$log" 'pass=(True|False)')"
  if [ "$rc" -eq 0 ] && grep -q 'pass=True' "$log"; then
    finish PASS "pass=True"
  else
    finish FAIL "exit=$rc ${key:-no pass= line}"
  fi
}

gate_strike() {
  local log="$1" rc=0 key
  run_timed "$log" 900 godot --headless --path game scenes/Main.tscn \
    -- --strike-test || rc=$?
  key="$(last_match "$log" 'hits=[0-9]+/[0-9]+')"
  if [ "$rc" -eq 0 ] && grep -Eq 'hits=3/3([^0-9]|$)' "$log"; then
    finish PASS "hits=3/3"
  else
    finish FAIL "exit=$rc ${key:-no hits= line}"
  fi
}

gate_gunner() {
  local log="$1" rc=0 key
  run_timed "$log" 1200 godot --headless --path game scenes/Main.tscn \
    -- --gunner-test || rc=$?
  key="$(last_match "$log" 'rounds=[0-9]+ hits=[0-9]+')"
  # Golden updated for Spec 0095 core + Spec 0096 / ADR-0047 b17g/gunners.json (historical
  # Sperry A-1A 34/28 deg/s & Bendix chin 33 deg/s slew, outboard cheek arcs, aft-only radio
  # [135, 225]/[5, 65], plus Spec 0095 ROE 1000 m range band, turret inertia, and thermal model).
  # 682 -> 674 (spec 0119): the chin gun no longer fires 8 rounds into, or within half a degree
  # of, its own nose frame; every other mount fires as before.
  # 674 -> 676 (spec 0138, 2026-12-27): raising the Cheyenne tail turret +26 cm inline with the
  # rear fuselage adds 2 rounds (one twin-barrel tick, tail 198 -> 200); all other 8 mounts are unchanged.
  # 676/0 -> 668/1 (spec 0156, 2026-12-30): intact approach (tick 0..1920, all 5 forward/overhead
  # mounts) is unchanged; after the scripted over-G WingInnerL+WingOuterL snap (tick 1920..2160),
  # damaged aero/mass rolls the one-winged Bf 109 G-6 laterally (~34 m E by tick 3360), changing
  # only the aft Cheyenne tail mount (200/0 -> 192/1).
  # 668/1 -> 730/0 (spec 0157, 2026-12-30): intact approach (tick 0..1920, sep=(-2.890, 101.204,
  # -165.102), chin=154, cheek_l=13, cheek_r=13, top=218, hits=0, playerHealth=1000.0) stays
  # bit-identical; coupled half-wing bending-torsion snap at tick 1920..2160 (playerHealth=662.5)
  # shifts only the post-snap aft departure (ball 78 -> 110, tail 192 -> 222, rounds=730 hits=0).
  if [ "$rc" -eq 0 ] && grep -Eq 'rounds=730 hits=0([^0-9]|$)' "$log" \
    && grep -q 'deterministic' "$log"; then
    finish PASS "${key:-ok} deterministic"
  else
    finish FAIL "exit=$rc ${key:-no rounds= line}"
  fi
}

gate_destruction() {
  local log="$1" rc=0 key
  run_timed "$log" 900 godot --headless --path game scenes/Main.tscn \
    -- --destruction-test || rc=$?
  key="$(last_match "$log" 'hash=[0-9A-F]+')"
  if [ "$rc" -eq 0 ] && grep -q '\[destruction-test\] PASS' "$log"; then
    finish PASS "${key:-ok}"
  else
    finish FAIL "exit=$rc ${key:-no PASS line}"
  fi
}

gate_alloc() {  # headless combat main-thread allocation gate (specs 0042 S4, 0094)
  # Twice: combat alone, then with traffic and AAA. The budget stays close to the measured value
  # (188 B, mostly one-off): at 900 B it hid a closure allocated on every physics tick.
  local log="$1" rc=0 plain="" living="" budget=300
  local -a probe=(godot --headless --path game scenes/Main.tscn
    -- --air-start --autopilot --bandits 2 --no-hud
    --alloc-probe --alloc-probe-seconds 5 --alloc-probe-max-sim-bytes 0 --alloc-probe-max-bytes "$budget")
  run_timed "$log" 300 "${probe[@]}" || rc=$?
  plain="$(last_match "$log" 'avg_b_per_frame=[0-9.]+')"
  if [ "$rc" -eq 0 ]; then
    run_timed "$log.living-world" 300 "${probe[@]}" --alloc-probe-living-world || rc=$?
    living="$(last_match "$log.living-world" 'avg_b_per_frame=[0-9.]+')"
  fi
  if [ "$rc" -eq 0 ] && [ -n "$plain" ] && [ -n "$living" ]; then
    finish PASS "$plain living=${living#*=}"
  else
    finish FAIL "exit=$rc ${plain:-no alloc-probe line} living=${living#*=}"
  fi
}

gate_net() {  # dedicated server + 2 clients on an automatically picked free port
  local log="$1" rc=0 port
  port="$(pick_free_port)"
  if [ -z "$port" ]; then
    finish FAIL "no free port found"
    return
  fi
  run_timed "$log" 600 ./tools/net_smoke_test.sh "$port" || rc=$?
  if [ "$rc" -eq 0 ]; then
    finish PASS "port=$port"
  else
    finish FAIL "exit=$rc port=$port"
  fi
}

# ---------------------------------------------------------------------------
# Summary helper
# ---------------------------------------------------------------------------
print_summary_and_exit() {
  rm -f "$SEM_AVAIL" "$SEM_LOCK"
  echo
  printf '%-10s %-6s %-44s %8s\n' CHECK RESULT "KEY NUMBER" SECONDS
  printf '%s\n' "--------------------------------------------------------------------------------"
  local fails=0 name line _n result key secs
  for name in "${SELECTED[@]}"; do
    line="$(grep -m1 "^$name	" "$SUMMARY" 2>/dev/null || true)"
    if [ -z "$line" ]; then
      printf '%-10s %-6s %-44s %8s\n' "$name" SKIPPED "-" "-"
      fails=$((fails + 1))
      continue
    fi
    IFS=$'\t' read -r _n result key secs <<<"$line"
    printf '%-10s %-6s %-44s %8s\n' "$name" "$result" "$key" "$secs"
    [ "$result" = PASS ] || [ "$result" = WARN ] || fails=$((fails + 1))
  done

  echo
  if [ "$fails" -eq 0 ]; then
    echo "GATE PASSED — ${#SELECTED[@]} check(s), logs: $LOGDIR"
    exit 0
  fi
  echo "GATE FAILED — $fails of ${#SELECTED[@]} check(s) failed, logs: $LOGDIR"
  exit 1
}

# ---------------------------------------------------------------------------
# Run: build first (fail fast, everything else needs the fresh binary and
# import), then the remaining checks in parallel (longest checks first).
# ---------------------------------------------------------------------------
CHILD_PIDS=()
on_interrupt() {
  trap - INT TERM
  if [ "${#CHILD_PIDS[@]}" -gt 0 ]; then
    kill "${CHILD_PIDS[@]}" 2>/dev/null
  fi
  rm -f "$SEM_AVAIL" "$SEM_LOCK"
  exit 130
}
trap on_interrupt INT TERM

sem_init "$JOBS"  # open the Godot-process semaphore before any check runs

if in_list "$(IFS=,; echo "${SELECTED[*]}")" build; then
  run_check build
  if [ "$RESULT" != PASS ]; then
    echo
    echo "run_gates.sh: build failed — aborting remaining checks so stale binaries are not tested." >&2
    print_summary_and_exit
  fi
fi

rest=()
for name in "${PRIORITY_ORDER[@]}"; do
  [ "$name" = build ] && continue
  if in_list "$(IFS=,; echo "${SELECTED[*]}")" "$name"; then
    rest+=("$name")
  fi
done

for name in "${rest[@]}"; do
  ( run_check "$name" ) &
  CHILD_PIDS+=($!)
done
if [ "${#CHILD_PIDS[@]}" -gt 0 ]; then
  wait
  CHILD_PIDS=()
fi

if in_list "$(IFS=,; echo "${SELECTED[*]}")" alloc; then  # alone: 3 s wall-clock warmup must not be starved by parallel jobs
  run_check alloc &
  CHILD_PIDS=($!)
  wait
  CHILD_PIDS=()
fi

if in_list "$(IFS=,; echo "${SELECTED[*]}")" timing; then  # last and alone: its limits are wall-clock time
  run_check timing &
  CHILD_PIDS=($!)
  wait
  CHILD_PIDS=()
fi

print_summary_and_exit
