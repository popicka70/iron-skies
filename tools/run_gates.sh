#!/usr/bin/env bash
# run_gates.sh — the whole merge gate in one command.
#
# Runs the sequence the orchestrator runs by hand for every merge
# (docs/agent-orchestration.md §Evaluation):
#
#   1. refuses to start on a conflicted tree — unmerged paths
#      (git diff --diff-filter=U) or conflict markers (^<<<<<<< |^>>>>>>> )
#      in tracked text files; prints the files and exits 2. (Twice the gates
#      ran on a conflicted tree and tested a stale binary.)
#   2. dotnet build game/IronSkies.Game.csproj (fail fast), then
#      godot --headless --path game --import, then restores the terrain
#      .import files the import touches (git checkout -- game/assets/terrain).
#   3. in parallel where safe (all headless; never takes
#      /tmp/iron-skies-gpu.lock), each under a timeout: dotnet test,
#      python unittest discover, check_licenses.py, check_takeoffs.py
#      (--jobs 2), --mission-test (landed=1), --formation-test (pass=True),
#      --strike-test (hits=3/3), --gunner-test (rounds=9788 hits=17,
#      deterministic), --destruction-test (PASS + deterministic hash),
#      net_smoke_test.sh on an automatically picked free
#      port. At most --jobs Godot processes at once (default 4): every
#      Godot-heavy check acquires slots from a semaphore (takeoffs=2,
#      net=3, the single-run tests=1).
#   4. prints a summary table (check, result, key number, seconds) and exits
#      non-zero if anything failed. Every check's full log is kept under
#      build/gates/<timestamp>/.
#
# All Godot invocations run with an isolated user-data dir
# (XDG_DATA_HOME=build/gates/xdg), so results never depend on — and never
# touch — the developer's settings.cfg.
#
# Usage:
#   tools/run_gates.sh                  # the full gate
#   tools/run_gates.sh --quick          # build + dotnet test + python tests + takeoffs
#   tools/run_gates.sh --only mission,net
#   tools/run_gates.sh --skip takeoffs,net
#   tools/run_gates.sh --jobs 6         # at most 6 concurrent Godot processes
#
# Checks: build unittest python licenses takeoffs mission formation strike
# gunner destruction net. `--only` runs exactly the named checks (no implicit build — the
# Godot checks use the compiled assembly in game/.godot/mono, so rebuild or
# include `build` after code changes). `--skip` removes checks from whatever
# set is selected. Exit codes: 0 all selected checks passed, 1 any failed,
# 2 the gate refused to start (conflicted tree, bad options).
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT" || exit 2

ALL_CHECKS=(build unittest python licenses docs takeoffs mission formation strike gunner destruction net)
QUICK_CHECKS=(build unittest python takeoffs)
JOBS=4
ONLY=""
SKIP=""
QUICK=0

usage() {
  sed -n '2,43p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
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
    -h|--help) usage; exit 0 ;;
    *) echo "run_gates.sh: unknown option '$1'" >&2; usage >&2; exit 2 ;;
  esac
done

case "$JOBS" in
  ''|*[!0-9]*) echo "run_gates.sh: --jobs needs a positive integer" >&2; exit 2 ;;
esac
[ "$JOBS" -ge 1 ] || { echo "run_gates.sh: --jobs needs a positive integer" >&2; exit 2; }
if [ -n "$ONLY" ] && [ "$QUICK" -eq 1 ]; then
  echo "run_gates.sh: --quick and --only are mutually exclusive" >&2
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
# Selection
# ---------------------------------------------------------------------------
SELECTED=()
if [ -n "$ONLY" ]; then
  IFS=',' read -ra _wanted <<<"$ONLY"
elif [ "$QUICK" -eq 1 ]; then
  _wanted=("${QUICK_CHECKS[@]}")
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

TS="$(date +%Y%m%d-%H%M%S)"
LOGDIR="$ROOT/build/gates/$TS"
mkdir -p "$LOGDIR" "$ROOT/build/gates/xdg"
# Isolated Godot user data for every invocation below (check_takeoffs.py and
# net_smoke_test.sh inherit it): settings.cfg, logs and caches stay under
# build/gates/xdg and the developer's ~/.local/share is never read or written.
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
# Godot-process semaphore (FIFO token bucket on fd 9)
# ---------------------------------------------------------------------------
sem_init() {  # <tokens>
  local n="$1" fifo="$LOGDIR/.sem.fifo" i
  rm -f "$fifo"
  mkfifo "$fifo"
  exec 9<>"$fifo"
  rm -f "$fifo"  # keep the fd open, unlink the name
  for ((i = 0; i < n; i++)); do printf 'x\n' >&9; done
}
sem_acquire() {  # <slots>
  local n="$1" i
  for ((i = 0; i < n; i++)); do read -u9 -r _; done
}
sem_release() {  # <slots>
  local n="$1" i
  for ((i = 0; i < n; i++)); do printf 'x\n' >&9; done
}
slots_for() {  # <check> -> Godot processes the check runs at once
  case "$1" in
    takeoffs) echo 2 ;;  # check_takeoffs.py --jobs 2
    net) echo 3 ;;       # server + 2 clients
    mission|formation|strike|gunner|destruction) echo 1 ;;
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
gate_build() {
  local log="$1" rc=0 key
  echo "== dotnet build game/IronSkies.Game.csproj ==" >>"$log"
  run_timed "$log" 900 dotnet build game/IronSkies.Game.csproj --nologo || rc=$?
  if [ "$rc" -ne 0 ]; then
    finish FAIL "dotnet build exit=$rc"
    return
  fi
  echo "== godot --headless --path game --import ==" >>"$log"
  rc=0
  run_timed "$log" 900 godot --headless --path game --import || rc=$?
  # The import rewrites terrain .import files; restore them so the tree stays clean.
  if ! git checkout -- game/assets/terrain 2>>"$log"; then
    echo "warning: 'git checkout -- game/assets/terrain' failed" >>"$log"
  fi
  if [ "$rc" -ne 0 ]; then
    finish FAIL "godot import exit=$rc"
    return
  fi
  key="$(last_match "$log" 'Build succeeded\.')"
  finish PASS "${key:-built+imported}"
}

gate_unittest() {  # dotnet test (C# unit tests)
  local log="$1" rc=0 key
  run_timed "$log" 1200 dotnet test --nologo || rc=$?
  key="$(last_match "$log" 'Failed: +[0-9]+, Passed: +[0-9]+')"
  if [ "$rc" -eq 0 ]; then
    finish PASS "${key:-passed}"
  else
    finish FAIL "exit=$rc ${key:-no summary}"
  fi
}

gate_python() {  # python3 -m unittest discover -s tests/python
  local log="$1" rc=0 key
  run_timed "$log" 600 python3 -m unittest discover -s tests/python || rc=$?
  key="$(last_match "$log" 'Ran [0-9]+ tests')"
  if [ "$rc" -eq 0 ]; then
    finish PASS "${key:-ok}"
  else
    finish FAIL "exit=$rc ${key:-no summary}"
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

gate_takeoffs() {  # all-aircraft take-off goldens (isolated user data)
  local log="$1" rc=0 key
  run_timed "$log" 5400 python3 tools/check_takeoffs.py --jobs 2 || rc=$?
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
  if [ "$rc" -eq 0 ] && grep -Eq 'rounds=9788 hits=17([^0-9]|$)' "$log" \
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
# Run: build first (fail fast, everything else needs the fresh binary and
# import), then the remaining checks in parallel under the Godot semaphore.
# ---------------------------------------------------------------------------
CHILD_PIDS=()
on_interrupt() {
  trap - INT TERM
  if [ "${#CHILD_PIDS[@]}" -gt 0 ]; then
    kill "${CHILD_PIDS[@]}" 2>/dev/null
  fi
  exit 130
}
trap on_interrupt INT TERM

sem_init "$JOBS"  # open the Godot-process semaphore before any check runs

rest=()
if in_list "$(IFS=,; echo "${SELECTED[*]}")" build; then
  run_check build
  for name in "${SELECTED[@]}"; do
    [ "$name" = build ] || rest+=("$name")
  done
else
  rest=("${SELECTED[@]}")
fi

for name in "${rest[@]}"; do
  ( run_check "$name" ) &
  CHILD_PIDS+=($!)
done
if [ "${#CHILD_PIDS[@]}" -gt 0 ]; then
  wait
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo
printf '%-10s %-6s %-44s %8s\n' CHECK RESULT "KEY NUMBER" SECONDS
printf '%s\n' "--------------------------------------------------------------------------------"
fails=0
for name in "${SELECTED[@]}"; do
  line="$(grep -m1 "^$name	" "$SUMMARY" 2>/dev/null)"
  if [ -z "$line" ]; then
    printf '%-10s %-6s %-44s %8s\n' "$name" MISSING "-" "-"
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
