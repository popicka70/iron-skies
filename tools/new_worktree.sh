#!/usr/bin/env bash
# new_worktree.sh — create a lane's git worktree with the standard local setup.
#
# The orchestrator creates every lane's worktree the same way (see
# docs/agent-orchestration.md §Machine setup, "New worktree for a lane").
# This script is that boilerplate:
#
#   1. git worktree add <wt-root>/<lane> on <branch> from main
#      (or checks out <branch> if the branch already exists);
#   2. symlinks every game/assets/terrain/* set from the main checkout;
#   3. links the git-ignored forests/structures/water/osm content of the
#      tracked region dirs (europe-1944, normandy-1944) — a fresh worktree
#      has the tracked files but not those directories;
#   4. --local-region <id> (repeatable): replaces the structures/ symlink of
#      a tracked region with a local copy, for a lane that rebuilds that
#      region's structures;
#   5. copies game/.godot (the import cache; ~2 GB, needed by anything that
#      runs Godot);
#   6. links reference-photos (skip with --no-photos);
#   7. creates ~/.cache/iron-skies/<lane>/ (the lane's scratch dir).
#
# Idempotent: re-running completes what is missing, keeps what already
# exists, never overwrites a local copy, and relinks dangling symlinks. A
# worktree that exists on the requested branch is reused; on any other
# branch the script stops (it never switches branches).
#
# Usage:
#   tools/new_worktree.sh <lane> <branch> [--local-region <id>]... [--no-photos]
#   tools/new_worktree.sh --here [--local-region <id>]... [--no-photos]
#   tools/new_worktree.sh --help
#
# --here prepares the worktree this script is in, on any branch: one that the
# desktop app made has Git LFS pointers, no terrain sets and no import cache.
#
# Environment overrides:
#   IRON_SKIES_MAIN           main checkout (default: derived from this repo)
#   IRON_SKIES_WT_ROOT        worktree parent dir
#                             (default: <parent of main>/iron-skies-wt)
#   IRON_SKIES_REFERENCE_DIR  external reference directory to symlink as
#                             reference-photos (default: $MAIN/reference-photos)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

die() { echo "new_worktree.sh: $*" >&2; exit 1; }

usage() {
  sed -n '2,40p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

LANE=""
BRANCH=""
NO_PHOTOS=0
HERE=0
LOCAL_REGIONS=()

while [ $# -gt 0 ]; do
  case "$1" in
    --local-region)
      [ $# -ge 2 ] && [ -n "${2:-}" ] || die "--local-region needs a region id"
      LOCAL_REGIONS+=("$2"); shift 2 ;;
    --no-photos) NO_PHOTOS=1; shift ;;
    --here) HERE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) die "unknown option '$1' (see --help)" ;;
    *)
      if [ -z "$LANE" ]; then LANE="$1"
      elif [ -z "$BRANCH" ]; then BRANCH="$1"
      else die "unexpected extra argument '$1' (see --help)"
      fi
      shift ;;
  esac
done

if [ "$HERE" = 1 ]; then
  [ -z "$LANE" ] || die "--here takes no lane and no branch"
  WT="$(cd "$SCRIPT_DIR/.." && pwd)"
  LANE="$(basename "$WT")"
  BRANCH="$(git -C "$WT" branch --show-current)"
  [ -n "$BRANCH" ] || die "'$WT' is not on a branch (git switch -c feature/<topic>)"
fi
[ -n "$LANE" ] || { usage >&2; exit 2; }
[ -n "$BRANCH" ] || { usage >&2; echo "new_worktree.sh: missing <branch>" >&2; exit 2; }
case "$LANE" in
  *[!A-Za-z0-9._-]* | '' | . | ..) die "invalid lane name '$LANE' (letters, digits, . _ - only)" ;;
esac
[ "$BRANCH" != main ] || die "refusing to set up a worktree on 'main'"
case "$BRANCH" in
  -* | *[!A-Za-z0-9/._-]*) die "invalid branch name '$BRANCH'" ;;
esac

# --- locate the main checkout and the worktree root -------------------------
MAIN="${IRON_SKIES_MAIN:-}"
if [ -z "$MAIN" ]; then
  common="$(git -C "$SCRIPT_DIR" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" \
    || die "$SCRIPT_DIR is not inside a git checkout"
  MAIN="$(cd "$common/.." && pwd)"
fi
[ -d "$MAIN/.git" ] || [ -f "$MAIN/.git" ] || die "main checkout '$MAIN' has no .git"
git -C "$MAIN" rev-parse --verify --quiet main >/dev/null \
  || die "branch 'main' does not exist in $MAIN"

if [ "$HERE" = 1 ]; then
  WT_ROOT="$(dirname "$WT")"
  [ "$WT" != "$(cd "$MAIN" && pwd)" ] || die "this is the main checkout, not a worktree"
else
  WT_ROOT="${IRON_SKIES_WT_ROOT:-$(dirname "$MAIN")/iron-skies-wt}"
  WT="$WT_ROOT/$LANE"
fi
TERRAIN_REL="game/assets/terrain"

echo "lane:       $LANE"
echo "branch:     $BRANCH"
echo "main:       $MAIN"
echo "worktree:   $WT"
for id in ${LOCAL_REGIONS[@]+"${LOCAL_REGIONS[@]}"}; do echo "local region: $id (structures/ copied locally)"; done
[ "$NO_PHOTOS" = 1 ] && echo "photos:     skipped (--no-photos)"

# --- 1. the worktree itself ---------------------------------------------------
if [ -e "$WT" ] || [ -L "$WT" ]; then
  git -C "$WT" rev-parse --git-dir >/dev/null 2>&1 \
    || die "'$WT' exists and is not a git worktree — remove it first"
  current="$(git -C "$WT" branch --show-current)"
  [ "$current" = "$BRANCH" ] \
    || die "'$WT' exists on branch '$current', not '$BRANCH' — the script never switches branches"
  echo "worktree already exists on '$BRANCH' — reusing (idempotent)"
else
  mkdir -p "$WT_ROOT"
  if git -C "$MAIN" rev-parse --verify --quiet "refs/heads/$BRANCH" >/dev/null; then
    git -C "$MAIN" worktree add -q "$WT" "$BRANCH"
    echo "worktree created (existing branch '$BRANCH')"
  else
    git -C "$MAIN" worktree add -q -b "$BRANCH" "$WT" main
    echo "worktree created (new branch '$BRANCH' from main)"
  fi
fi

if [ "$HERE" = 1 ]; then
  git -C "$WT" lfs pull
  echo "lfs:        files are present"
fi

# --- 2. terrain sets: symlink every set of the main checkout ------------------
# A tracked region dir (europe-1944, normandy-1944) already exists in the
# worktree, so it is skipped here; its git-ignored content is linked in step 3.
linked=0; relinked=0; kept=0
for d in "$MAIN/$TERRAIN_REL"/*/; do
  [ -d "$d" ] || continue
  name="$(basename "$d")"
  target="$WT/$TERRAIN_REL/$name"
  if [ -L "$target" ] && [ ! -e "$target" ]; then
    rm "$target"; ln -s "$d" "$target"; relinked=$((relinked + 1))
  elif [ -e "$target" ] || [ -L "$target" ]; then
    kept=$((kept + 1))
  else
    ln -s "$d" "$target"; linked=$((linked + 1))
  fi
done
echo "terrain sets: $linked linked, $relinked relinked (dangling), $kept kept"

# --- 3. git-ignored content of the tracked region dirs ------------------------
# Only real (tracked) region dirs in the worktree get the links; a symlinked
# generated set already exposes its content through the link.
clinked=0; crelinked=0
for g in forests structures water osm; do
  for d in "$MAIN/$TERRAIN_REL"/*/"$g"; do
    [ -d "$d" ] || continue
    region="$(basename "$(dirname "$d")")"
    t="$WT/$TERRAIN_REL/$region"
    [ -d "$t" ] && [ ! -L "$t" ] || continue
    if [ -L "$t/$g" ] && [ ! -e "$t/$g" ]; then
      rm "$t/$g"; ln -s "$d" "$t/$g"; crelinked=$((crelinked + 1))
    elif [ ! -e "$t/$g" ] && [ ! -L "$t/$g" ]; then
      ln -s "$d" "$t/$g"; clinked=$((clinked + 1))
    fi
  done
done
echo "region content: $clinked linked, $crelinked relinked (forests/structures/water/osm)"

# --- 4. --local-region: local copy of a tracked region's structures/ ----------
for id in ${LOCAL_REGIONS[@]+"${LOCAL_REGIONS[@]}"}; do
  src="$MAIN/$TERRAIN_REL/$id/structures"
  dst="$WT/$TERRAIN_REL/$id/structures"
  [ -d "$src" ] || die "region '$id': no structures/ in the main checkout ($src)"
  region_dir="$WT/$TERRAIN_REL/$id"
  { [ -d "$region_dir" ] && [ ! -L "$region_dir" ]; } \
    || die "region '$id': not a tracked region dir in the worktree — --local-region applies to tracked regions (europe-1944, normandy-1944); symlinked generated sets cannot host a local structures/"
  if [ -d "$dst" ] && [ ! -L "$dst" ]; then
    echo "region $id: structures/ already a local copy — kept"
  else
    [ -L "$dst" ] && rm "$dst"
    cp -a --reflink=auto "$src" "$dst"
    echo "region $id: structures/ replaced by a local copy"
  fi
done

# --- 5. game/.godot (import cache) --------------------------------------------
if [ -d "$WT/game/.godot" ]; then
  echo ".godot: already present — kept"
elif [ -d "$MAIN/game/.godot" ]; then
  cp -a --reflink=auto "$MAIN/game/.godot" "$WT/game/"
  echo ".godot: copied from the main checkout"
else
  echo "warning: no game/.godot in $MAIN — run 'godot --headless --path game --import' in the worktree" >&2
fi

# --- 6. reference-photos -------------------------------------------------------
REF_SRC=""
if [ -n "${IRON_SKIES_REFERENCE_DIR:-}" ]; then
  if [ -d "$IRON_SKIES_REFERENCE_DIR" ]; then
    REF_SRC="$(cd "$IRON_SKIES_REFERENCE_DIR" && pwd -P)"
  else
    echo "warning: IRON_SKIES_REFERENCE_DIR='$IRON_SKIES_REFERENCE_DIR' does not exist — falling back" >&2
  fi
fi
if [ -z "$REF_SRC" ] && [ -d "$MAIN/reference-photos" ]; then
  REF_SRC="$(cd "$MAIN/reference-photos" && pwd -P)"
fi

if [ "$NO_PHOTOS" = 1 ]; then
  echo "reference-photos: skipped (--no-photos)"
elif [ -z "$REF_SRC" ]; then
  echo "warning: no reference-photos in $MAIN (and IRON_SKIES_REFERENCE_DIR unset) — skipped" >&2
elif [ -L "$WT/reference-photos" ] && [ ! -e "$WT/reference-photos" ]; then
  rm "$WT/reference-photos"; ln -s "$REF_SRC" "$WT/reference-photos"
  echo "reference-photos: relinked (dangling -> $REF_SRC)"
elif [ -e "$WT/reference-photos" ] || [ -L "$WT/reference-photos" ]; then
  echo "reference-photos: already present — kept"
else
  ln -s "$REF_SRC" "$WT/reference-photos"
  echo "reference-photos: linked -> $REF_SRC"
fi

# --- 7. the lane's scratch dir --------------------------------------------------
mkdir -p "$HOME/.cache/iron-skies/$LANE"
echo "scratch:    $HOME/.cache/iron-skies/$LANE"

echo
echo "done: $WT on '$BRANCH' @ $(git -C "$WT" log --oneline -1)"