#!/usr/bin/env bash
# Build and verify automated user-friendly installers for Windows and Linux.
#
# Outputs (under build/installers/ by default, override with OUT_DIR):
#   * IronSkies-Setup-win-x64.exe   — self-contained single-file Windows 10/11 GUI wizard
#   * iron-skies-setup-linux.sh     — self-contained Linux GUI (zenity/kdialog) & CLI installer
#   * SHA256SUMS                    — SHA-256 checksums for both installers
#
# Usage:
#   ./tools/build_installers.sh
#   ./tools/build_installers.sh --linux-only
#   ./tools/build_installers.sh --windows-only
#   ./tools/build_installers.sh --skip-tests
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out_dir="${OUT_DIR:-$root/build/installers}"
build_linux=1
build_windows=1
run_tests=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --linux-only) build_windows=0; shift ;;
    --windows-only) build_linux=0; shift ;;
    --skip-tests) run_tests=0; shift ;;
    -h|--help) sed -n '2,14p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "error: unknown option '$1'" >&2; exit 2 ;;
  esac
done

mkdir -p "$out_dir"

if [[ "$build_linux" -eq 1 ]]; then
  echo "==> Building standalone Linux installer (iron-skies-setup-linux.sh)"
  python3 - "$root" "$out_dir/iron-skies-setup-linux.sh" <<'PY'
import base64
import sys
from pathlib import Path

root = Path(sys.argv[1])
out_path = Path(sys.argv[2])

ui_src = (root / "tools/installer/linux/linux_ui.py").read_text("utf-8")
net_src = (root / "tools/installer/linux/linux_network.py").read_text("utf-8")
eng_src = (root / "tools/installer/linux/installer_engine.py").read_text("utf-8")
svg_bytes = (root / "game/assets/ui/icon/iron-skies.svg").read_bytes()
svg_b64 = base64.b64encode(svg_bytes).decode("ascii")

# Strip future imports from sub-modules and place a single one at the top.
def strip_future(text: str) -> str:
    return "\n".join(
        line for line in text.splitlines()
        if line.strip() != "from __future__ import annotations"
    )

eng_body = strip_future(eng_src).replace(
    'EMBEDDED_ICON_SVG_B64 = ""',
    f'EMBEDDED_ICON_SVG_B64 = "{svg_b64}"',
    1,
)
if svg_b64 not in eng_body:
    raise SystemExit("error: failed to embed iron-skies.svg into installer_engine.py")

combined_py = (
    "from __future__ import annotations\n\n"
    "# --- linux_ui.py ---\n"
    + strip_future(ui_src)
    + "\n\n# --- linux_network.py ---\n"
    + strip_future(net_src)
    + "\n\n# --- installer_engine.py ---\n"
    + eng_body
    + "\n"
)

# Sanity-compile the combined Python payload before writing.
compile(combined_py, str(out_path), "exec")

script = f"""#!/usr/bin/env bash
# Iron Skies — Automated Linux Setup & World Pack Manager
#
# Usage:
#   ./iron-skies-setup-linux.sh                      # opens graphical wizard (or terminal wizard on headless systems)
#   ./iron-skies-setup-linux.sh --yes                # non-interactive Full Europe install
#   ./iron-skies-setup-linux.sh --yes --edition starter
#   ./iron-skies-setup-linux.sh --yes --edition server
#   ./iron-skies-setup-linux.sh --uninstall
#   ./iron-skies-setup-linux.sh --help
set -euo pipefail

if ! command -v python3 >/dev/null 2>&1; then
  echo "error: python3 is required to run Iron Skies Setup." >&2
  echo "Install it via your distribution package manager (e.g. 'sudo apt install python3')." >&2
  exit 1
fi

if [[ -f "$0" ]]; then
  if command -v readlink >/dev/null 2>&1; then
    self_script="$(readlink -f -- "$0" 2>/dev/null || printf '%s' "$0")"
  else
    self_script="$0"
  fi
  export IRON_SKIES_SELF_SCRIPT="$self_script"
fi

tmp_py="$(mktemp "${{TMPDIR:-/tmp}}/iron-skies-setup.XXXXXX.py")"
trap 'rm -f "$tmp_py"' EXIT

cat > "$tmp_py" <<'__IRON_SKIES_SETUP_PY__'
{combined_py}__IRON_SKIES_SETUP_PY__

python3 "$tmp_py" "$@"
"""

out_path.write_text(script, encoding="utf-8")
out_path.chmod(0o755)
print(f"Wrote {out_path} ({out_path.stat().st_size:,} bytes)")
PY
  bash -n "$out_dir/iron-skies-setup-linux.sh"
fi

if [[ "$build_windows" -eq 1 ]]; then
  if [[ "$run_tests" -eq 1 ]]; then
    echo "==> Running IronSkies.Installer.Tests (.NET Release)"
    dotnet test "$root/tools/installer/IronSkies.Installer.Tests/IronSkies.Installer.Tests.csproj" -c Release --nologo
  fi

  echo "==> Publishing Windows GUI Setup executable (IronSkies-Setup-win-x64.exe)"
  win_stage="$out_dir/.win-publish"
  rm -rf "$win_stage"
  dotnet publish "$root/tools/installer/IronSkies.Installer.Windows/IronSkies.Installer.Windows.csproj" \
    -c Release \
    -r win-x64 \
    --self-contained true \
    -o "$win_stage" \
    --nologo
  cp -f "$win_stage/IronSkies-Setup.exe" "$out_dir/IronSkies-Setup-win-x64.exe"
  rm -rf "$win_stage"
  file "$out_dir/IronSkies-Setup-win-x64.exe"
fi

echo "==> Writing SHA256SUMS"
(
  cd "$out_dir"
  files=()
  [[ -f "IronSkies-Setup-win-x64.exe" ]] && files+=("IronSkies-Setup-win-x64.exe")
  [[ -f "iron-skies-setup-linux.sh" ]] && files+=("iron-skies-setup-linux.sh")
  if [[ "${#files[@]}" -gt 0 ]]; then
    sha256sum "${files[@]}" > SHA256SUMS
    cat SHA256SUMS
  fi
)

ls -lh "$out_dir"
