#!/usr/bin/env bash
# Package, verify and (optionally) publish the generated content as a GitHub
# Release (ADR-0013).
#
#   tools/publish_content.sh --tag content-2026.12.01 --dry-run
#   tools/publish_content.sh --tag content-2026.12.01            # draft release + upload
#
# Environment: SOURCE (terrain root, default game/assets/terrain of this checkout),
# OUT (default ~/.cache/iron-skies/content/<tag>), JOBS (archives in parallel, default 6),
# REPO (owner/repo, default from `gh repo view`).
set -euo pipefail

tag=""
dry_run=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag) tag="$2"; shift 2 ;;
    --dry-run) dry_run=1; shift ;;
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
repo="${REPO:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
verify="$out/.verify"

if [[ -e "$out" ]]; then
  echo "$out exists; move it away first (packs are written fresh per tag)" >&2
  exit 1
fi
mkdir -p "$out"

echo "== licences"
python3 "$root/tools/check_licenses.py"

echo "== package ($source_root -> $out, $jobs jobs)"
start=$(date +%s)
python3 "$root/tools/package_terrain.py" --source "$source_root" --out "$out" \
  --all-terrain --structures-all --jobs "$jobs" \
  --release-repo "$repo" --release-tag "$tag" | tee "$out/package.log"
echo "packaging took $(( $(date +%s) - start )) s"

echo "== round-trip install of every pack into $verify"
mkdir -p "$verify"
python3 "$root/tools/fetch_assets.py" --manifest "$out/manifest.json" \
  --profiles "$root/content/profiles.toml" --profile europe \
  --source-dir "$out" --dest "$verify" | tail -n 3
python3 - "$out/manifest.json" "$source_root" "$verify" <<'PY'
import json, sys, hashlib
from pathlib import Path
manifest, source, verify = json.load(open(sys.argv[1])), Path(sys.argv[2]), Path(sys.argv[3])
bad = 0
for entry in manifest["bundles"]:
    base = entry["id"] + ("/structures" if entry.get("kind") == "structures" else "")
    for path in sorted((verify / base).rglob("*")):
        if not path.is_file() or path.name == ".installed.json":
            continue
        relative = path.relative_to(verify / base)
        if entry.get("kind") != "structures" and relative.parts[0] == "structures":
            continue  # a structures pack installed next to this terrain bundle
        original = source / base / relative
        if not original.is_file() or original.read_bytes() != path.read_bytes():
            bad += 1
            print(f"MISMATCH {original}")
print(f"round trip: {len(manifest['bundles'])} packs, {bad} mismatching files")
sys.exit(1 if bad else 0)
PY
rm -rf -- "$verify"

python3 - "$out/manifest.json" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
files = [p for e in m["bundles"] for p in e["parts"]]
print(f"== summary: {len(m['bundles'])} packs, {len(files)} release files, "
      f"{sum(p['bytes'] for p in files) / 2**30:.2f} GiB, "
      f"largest {max(p['bytes'] for p in files) / 2**30:.2f} GiB")
assert max(p["bytes"] for p in files) < 2 * 2**30, "a part exceeds the 2 GiB asset limit"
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
} > "$notes"
gh release create "$tag" --repo "$repo" --draft --title "Content $tag" --notes-file "$notes"
find "$out" -maxdepth 1 -type f \( -name '*.tar' -o -name '*.tar.xz' \) -print0 \
  | sort -z | xargs -0 -n 4 gh release upload "$tag" --repo "$repo"
gh release upload "$tag" --repo "$repo" "$out/manifest.json"
cp "$out/manifest.json" "$root/content/manifest.json"
echo "uploaded; review the draft, publish it, then commit content/manifest.json in a PR"
