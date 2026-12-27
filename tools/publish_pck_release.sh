#!/usr/bin/env bash
# Resumable GitHub Release uploader for modular Iron Skies world .pck packs and
# platform base archives (ADR-0028).
#
# Usage:
#   # Upload shared world .pck packs (skips assets already on the release with matching byte size):
#   tools/publish_pck_release.sh --world-tag world-pck-2026.12.19 --world-dir ~/.cache/iron-skies/world-pck/world-pck-2026.12.19
#
#   # Upload app release binaries (Linux, Windows, Server minimal archives):
#   tools/publish_pck_release.sh --app-tag v1.0.1 --app-dir build/release-1.0.1 --notes docs/RELEASE-NOTES-1.0.md
#
#   # Verify staged app archives locally without uploading:
#   tools/publish_pck_release.sh --verify-only --app-dir build/release-1.0.1
#
# Environment:
#   REPO        owner/repo (default from `gh repo view`)
#   UPLOAD_JOBS parallel `gh release upload` workers (default 1)
#   DRAFT       set to 1 to create draft releases instead of published releases (default 0)
set -euo pipefail

world_tag=""
world_dir=""
app_tag=""
app_dir=""
notes_file=""
verify_only=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --world-tag) world_tag="$2"; shift 2 ;;
    --world-dir) world_dir="$2"; shift 2 ;;
    --app-tag) app_tag="$2"; shift 2 ;;
    --app-dir) app_dir="$2"; shift 2 ;;
    --notes) notes_file="$2"; shift 2 ;;
    --verify-only) verify_only=1; shift ;;
    -h|--help) sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

verify_app_archives() {
  local dir="$1"
  python3 - "$dir" <<'PY'
import sys
import tarfile
import zipfile
from pathlib import Path

app_dir = Path(sys.argv[1])
forbidden = {"oidc-client.json", "oidc-client.local.json", "oidc-secret.local.php"}
errors: list[str] = []

for path in sorted(app_dir.iterdir()):
    if not path.is_file():
        continue
    name = path.name
    if name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as tf:
            for m in tf.getmembers():
                if Path(m.name).name in forbidden:
                    errors.append(
                        f"{name} must NOT contain {m.name} (official clients use the stateless token broker; never ship OAuth secrets)"
                    )
    elif name.endswith(".zip"):
        with zipfile.ZipFile(path, "r") as zf:
            for member in zf.namelist():
                if not member.endswith("/") and Path(member).name in forbidden:
                    errors.append(
                        f"{name} must NOT contain {member} (official clients use the stateless token broker; never ship OAuth secrets)"
                    )

if errors:
    for err in errors:
        print(f"error: {err}", file=sys.stderr)
    sys.exit(2)
PY
}

if [[ "$verify_only" -eq 1 ]]; then
  [[ -n "$app_dir" && -d "$app_dir" ]] || { echo "error: --verify-only requires an existing --app-dir" >&2; exit 2; }
  verify_app_archives "$app_dir"
  echo "== app archive verification passed: $app_dir"
  exit 0
fi

repo="${REPO:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
upload_jobs="${UPLOAD_JOBS:-1}"
draft="${DRAFT:-0}"

ensure_release() {
  local tag="$1" title="$2" notes="$3" target_arg="${4:-}"
  if gh release view "$tag" --repo "$repo" >/dev/null 2>&1; then
    echo "== release $tag already exists on $repo (resuming upload)"
    return 0
  fi
  local flags=()
  [[ "$draft" -eq 1 ]] && flags+=(--draft)
  [[ -n "$target_arg" ]] && flags+=(--target "$target_arg")
  gh release create "$tag" --repo "$repo" --title "$title" --notes-file "$notes" "${flags[@]}"
}

upload_dir_assets() {
  local tag="$1" dir="$2"
  shift 2
  local files=("$@")

  local existing_json
  existing_json="$(gh release view "$tag" --repo "$repo" --json assets)"

  local pending=()
  local f name local_size remote_size
  for f in "${files[@]}"; do
    name="$(basename "$f")"
    local_size="$(stat -c%s "$f")"
    remote_size="$(python3 -c '
import json, sys
target = sys.argv[1]
for a in json.load(sys.stdin).get("assets", []):
    if a.get("name") == target:
        print(a.get("size", -1))
        break
' "$name" <<<"$existing_json")"
    if [[ -n "$remote_size" && "$remote_size" == "$local_size" ]]; then
      echo "  SKIP (already uploaded, ${local_size} B): $name"
    else
      pending+=("$f")
    fi
  done

  if [[ "${#pending[@]}" -eq 0 ]]; then
    echo "== all assets already present on $tag"
    return 0
  fi

  echo "== uploading ${#pending[@]} asset(s) to $tag (jobs=$upload_jobs)"
  upload_one() {
    local tag="$1" repo="$2" filepath="$3"
    local name attempt
    name="$(basename "$filepath")"
    for attempt in 1 2 3 4; do
      echo "  [upload attempt $attempt] $name ($(du -h "$filepath" | cut -f1))"
      if gh release upload "$tag" --repo "$repo" "$filepath" --clobber; then
        echo "  [done] $name"
        return 0
      fi
      echo "  [retry] upload failed ($attempt/4): $name" >&2
      sleep $((attempt * 5))
    done
    echo "  [error] giving up on $name" >&2
    return 1
  }
  export -f upload_one

  printf '%s\0' "${pending[@]}" | xargs -0 -r -n 1 -P "$upload_jobs" bash -c 'upload_one "$1" "$2" "$3"' _ "$tag" "$repo"
}

if [[ -n "$world_tag" ]]; then
  [[ -d "$world_dir" ]] || { echo "error: --world-dir not found: $world_dir" >&2; exit 2; }
  manifest="$world_dir/world-packs.json"
  [[ -f "$manifest" ]] || { echo "error: missing $manifest" >&2; exit 2; }

  w_notes="$(mktemp)"
  trap 'rm -f "$w_notes"' EXIT
  {
    echo "Shared modular Godot 4.7.2 \`.pck\` world content packs for Iron Skies (ADR-0028)."
    echo
    echo "These packs are platform-independent and shared across Linux, Windows, and Linux Dedicated Server releases."
    echo "Download the Iron Skies game release and run \`./install-world-packs.sh\` (Linux/Server) or \`install-world-packs.cmd\` (Windows)."
    echo
    echo "Every pack carries its attribution and licence metadata (Copernicus DEM/Sentinel, ESA WorldCover CC BY 4.0, OpenStreetMap ODbL 1.0)."
    echo "Do not delete a \`world-pck-*\` release referenced by any published \`world-packs.json\`."
  } > "$w_notes"

  ensure_release "$world_tag" "World Packs $world_tag" "$w_notes"

  mapfile -t world_assets < <(python3 - "$manifest" "$world_dir" <<'PY'
import json, sys
from pathlib import Path
m = json.load(open(sys.argv[1]))
d = Path(sys.argv[2])
# Smallest first so metadata and quick packs land first.
packs = sorted(m["packs"], key=lambda p: p["downloadBytes"])
for p in packs:
    if p["tag"] == m["release"]["tag"]:
        print(d / p["asset"])
print(d / "SHA256SUMS")
print(d / "world-packs.json")
PY
)
  upload_dir_assets "$world_tag" "$world_dir" "${world_assets[@]}"
fi

if [[ -n "$app_tag" ]]; then
  [[ -d "$app_dir" ]] || { echo "error: --app-dir not found: $app_dir" >&2; exit 2; }
  [[ -n "$notes_file" && -f "$notes_file" ]] || { echo "error: --notes file required for --app-tag" >&2; exit 2; }

  verify_app_archives "$app_dir"
  ensure_release "$app_tag" "Iron Skies $app_tag" "$notes_file"

  app_assets=()
  for f in "$app_dir"/*; do
    [[ -f "$f" ]] && app_assets+=("$f")
  done
  upload_dir_assets "$app_tag" "$app_dir" "${app_assets[@]}"
fi
