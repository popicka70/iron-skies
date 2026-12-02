#!/usr/bin/env bash
# Package, verify and (optionally) publish the generated content as a GitHub
# Release (ADR-0013). Only parts whose bytes changed since the previous manifest
# are uploaded; unchanged shards keep the tag/URL that already holds them.
#
#   tools/publish_content.sh --tag content-2026.12.03 --dry-run
#   tools/publish_content.sh --tag content-2026.12.03            # draft release + upload
#
# Environment: SOURCE (terrain root, default game/assets/terrain of this checkout),
# OUT (default ~/.cache/iron-skies/content/<tag>), JOBS (archives in parallel, default 6),
# UPLOAD_JOBS (parallel `gh release upload` calls, default 3),
# PREVIOUS (previous manifest, default content/manifest.json), REPO (owner/repo,
# default from `gh repo view`).
set -euo pipefail

tag=""
dry_run=0
previous=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag) tag="$2"; shift 2 ;;
    --dry-run) dry_run=1; shift ;;
    --previous) previous="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [[ ! "$tag" =~ ^content-[0-9]{4}\.[0-9]{2}\.[0-9]{2}(\.[0-9]+)?$ ]]; then
  echo "use --tag content-YYYY.MM.DD[.N]" >&2
  exit 2
fi

root="$(cd "$(dirname "$0")/.." && pwd)"
source_root="${SOURCE:-$root/game/assets/terrain}"
out="${OUT:-$HOME/.cache/iron-skies/content/$tag}"
jobs="${JOBS:-6}"
upload_jobs="${UPLOAD_JOBS:-3}"
previous="${previous:-${PREVIOUS:-$root/content/manifest.json}}"
repo="${REPO:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
verify="$out/.verify"

if [[ -e "$out" ]]; then
  echo "$out exists; move it away first (packs are written fresh per tag)" >&2
  exit 1
fi
mkdir -p "$out"

echo "== licences"
python3 "$root/tools/check_licenses.py"

previous_args=()
if [[ -f "$previous" ]]; then
  previous_args=(--previous "$previous")
  echo "== previous manifest: $previous"
else
  echo "== previous manifest: none ($previous is missing)"
fi
# A dry run may reference a previous tag that was never uploaded (e.g. an earlier
# dry run); warn instead of failing. A real publish verifies reused assets.
reuse_check="warn"
[[ $dry_run -eq 1 ]] || reuse_check="strict"

echo "== package ($source_root -> $out, $jobs jobs)"
start=$(date +%s)
python3 "$root/tools/package_terrain.py" --source "$source_root" --out "$out" \
  --all-terrain --structures-all --jobs "$jobs" \
  --release-repo "$repo" --release-tag "$tag" \
  --verify-reused "$reuse_check" "${previous_args[@]}" | tee "$out/package.log"
echo "packaging took $(( $(date +%s) - start )) s"

echo "== round-trip install of every pack into $verify"
mkdir -p "$verify"
python3 "$root/tools/fetch_assets.py" --manifest "$out/manifest.json" \
  --profiles "$root/content/profiles.toml" --profile europe \
  --source-dir "$out" --dest "$verify" | tail -n 3
python3 - "$out/manifest.json" "$source_root" "$verify" <<'PY'
import json, sys
from pathlib import Path
manifest, source, verify = json.load(open(sys.argv[1])), Path(sys.argv[2]), Path(sys.argv[3])
SKIP_SUFFIXES = {".import", ".uid", ".tmp", ".part"}
SKIP_NAMES = {".DS_Store", "__pycache__", ".installed.json", "build-log.jsonl"}
bad = 0
checked = 0
for entry in manifest["bundles"]:
    base = entry["id"] + ("/structures" if entry.get("kind") == "structures" else "")
    source_base = source / base
    installed_base = verify / base
    expected = set()
    for path in source_base.rglob("*"):
        if not path.is_file() or path.suffix in SKIP_SUFFIXES:
            continue
        relative = path.relative_to(source_base)
        if any(part in SKIP_NAMES for part in relative.parts):
            continue
        if entry.get("kind") != "structures" and relative.parts[0] == "structures":
            continue  # a structures pack installed next to this terrain bundle
        expected.add(relative)
    for relative in sorted(expected):
        installed = installed_base / relative
        original = source_base / relative
        checked += 1
        if not installed.is_file() or installed.read_bytes() != original.read_bytes():
            bad += 1
            print(f"MISMATCH {original}")
    for path in sorted(installed_base.rglob("*")):
        if not path.is_file() or path.name == ".installed.json":
            continue
        relative = path.relative_to(installed_base)
        if entry.get("kind") != "structures" and relative.parts[0] == "structures":
            continue
        if relative not in expected:
            bad += 1
            print(f"UNEXPECTED {path}")
print(f"round trip: {len(manifest['bundles'])} packs, {checked} files, "
      f"{bad} mismatching files")
sys.exit(1 if bad else 0)
PY
rm -rf -- "$verify"

python3 - "$out/manifest.json" "$out/upload-plan.json" <<'PY'
import json, sys
from pathlib import Path
manifest = json.load(open(sys.argv[1]))
plan = json.load(open(sys.argv[2]))
parts = [p for e in manifest["bundles"] for p in e["parts"]]
manifest_path = Path(sys.argv[1])
print(f"== summary: {len(manifest['bundles'])} packs, {len(parts)} shards, "
      f"{sum(p['bytes'] for p in parts) / 2**30:.2f} GiB, "
      f"largest {max(p['bytes'] for p in parts) / 2**20:.1f} MiB, "
      f"manifest {manifest_path.stat().st_size / 1_048_576:.2f} MiB JSON")
print(f"== upload plan: {len(plan['upload'])} new files "
      f"{plan['uploadBytes'] / 2**30:.2f} GiB; {len(plan['reused'])} reused "
      f"{plan['reusedBytes'] / 2**30:.2f} GiB; {plan['assetCount']} assets")
assert plan["assetCount"] < 1000, "a release may hold at most 1000 assets"
assert max(p["bytes"] for p in parts) < 2 * 2**30, "a part exceeds the 2 GiB asset limit"
PY

if [[ $dry_run -eq 1 ]]; then
  echo "dry run: nothing uploaded; packs and manifest in $out"
  exit 0
fi

echo "== draft release $tag on $repo"
notes="$out/release-notes.md"
{
  echo "Generated content for Iron Skies (ADR-0013). Install with"
  echo '`python3 tools/fetch_assets.py --profile europe` from a checkout whose'
  echo '`content/manifest.json` pins this tag.'
  echo
  echo "Every pack carries its LICENSE-DATA.txt. World-structures packs are an ODbL 1.0"
  echo "Derivative Database (© OpenStreetMap contributors)."
  echo
  echo "Unchanged shards are referenced from earlier content releases; do not delete"
  echo "releases that a committed manifest references."
} > "$notes"
gh release create "$tag" --repo "$repo" --draft --title "Content $tag" --notes-file "$notes"

# Small files first; retry a failed asset with --clobber.
upload_one() {
  local file="$1" attempt
  for attempt in 1 2 3; do
    if [[ $attempt -eq 1 ]]; then
      gh release upload "$tag" --repo "$repo" "$out/$file" && return 0
    else
      gh release upload "$tag" --repo "$repo" "$out/$file" --clobber && return 0
    fi
    echo "upload failed ($attempt/3): $file" >&2
    sleep $((attempt * 3))
  done
  echo "giving up on $file" >&2
  return 1
}
export -f upload_one
export tag repo out

python3 - "$out/upload-plan.json" > "$out/.upload-files" <<'PY'
import json, sys
for item in json.load(open(sys.argv[1]))["upload"]:
    print(item["file"])
PY
if [[ -s "$out/.upload-files" ]]; then
  xargs -r -d '\n' -n 1 -P "$upload_jobs" bash -c 'upload_one "$1"' _ \
    < "$out/.upload-files"
fi
gh release upload "$tag" --repo "$repo" "$out/manifest.json" --clobber
cp "$out/manifest.json" "$root/content/manifest.json"
echo "uploaded; review the draft, publish it, then commit content/manifest.json in a PR"
