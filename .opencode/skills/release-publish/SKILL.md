---
name: release-publish
description: Cut, verify, package, and publish an Iron Skies GitHub Release. Use when preparing a new vX.Y.Z release, deciding whether world .pck packs need rebuilding, bumping version strings, running release gates, exporting Minimal builds and installers, staging archives/checksums, or uploading assets with publish_pck_release.sh.
---

# Release & Publish (`vX.Y.Z`)

Repeatable workflow for cutting frequent Iron Skies releases on GitHub Releases under ADR-0028 (thin `Minimal` base binaries + shared `world-pck-*` terrain packs).

## Step 1 — Check whether world `.pck` packs need rebuilding

1. Compare against the previous app tag:
   ```bash
   git diff --name-only <prev-tag>..HEAD -- game/assets/terrain/
   find game/assets/terrain -maxdepth 2 -newermt "<prev-release-date>" 2>/dev/null | head -n 30
   ```
2. **If no terrain, structure, waterway, forest, geodetic, airfield-ortho, or baked-LOD files changed:**
   - Do **not** rebuild or re-upload `world-pck-*`.
   - Leave `content/world-packs.json` pinned to the existing `world-pck-*` tag.
   - Ship only the three thin `--minimal` builds plus installers (`publish_pck_release.sh` with `--app-tag` only, omitting `--world-tag`).
3. **Only when terrain/world bundles changed:**
   - Rebuild packs via `python3 tools/build_pck_packs.py --tag world-pck-YYYY.MM.DD --jobs 6`.
   - Copy the generated `world-packs.json` into `content/world-packs.json`.
   - Upload them with `tools/publish_pck_release.sh --world-tag world-pck-YYYY.MM.DD --world-dir ...` (never delete any previously published `world-pck-*` tag referenced by an older `world-packs.json`).

## Step 2 — SemVer bump & release notes checklist

Check `git worktree list` first. If the primary checkout is occupied by another branch, do all work in a temporary worktree under `../iron-skies-wt/` created from `main`.

On a feature branch (`feature/release-<VER>`), bump `<prev>` -> `<VER>` in:
- `src/IronSkies.FlightModel/Control/DiagnosticsAndUpdateModel.cs` (`CurrentAppVersion`)
- `game/export_presets.cfg` (`[preset.1.options]` and `[preset.4.options]`: `application/file_version="<VER>.0"`, `application/product_version="<VER>"`)
- `tools/diagnostics_smoke_test.sh` (`appVersion`, `/up-to-date.json` `version`/`tag`/`notesUrl`/`publishedUtc`, and `UpToDate`/`UpdateAvailable` grep assertions — bump the synthetic `/update-available.json` target version strictly higher than `<VER>`, e.g. `1.4.0` when releasing `1.3.0`)
- Installer defaults (leave synthetic `v1.0.2`/`v1.0.3` upgrade test fixtures untouched):
  - `tools/installer/IronSkies.Installer.Core/InstallerModels.cs` (`DefaultFallbackTag`)
  - `tools/installer/IronSkies.Installer.Core/InstallEngine.cs` (fallback version string)
  - `tools/installer/IronSkies.Installer.Windows/IronSkies.Installer.Windows.csproj` (`<Version>`)
  - `tools/installer/IronSkies.Installer.Windows/app.manifest` (`assemblyIdentity version="<VER>.0"`)
  - `tools/installer/IronSkies.Installer.Windows/WindowsIntegration.cs` (fallback `DisplayVersion`)
  - `tools/installer/IronSkies.Installer.Windows/Program.cs` (`--tag` help example)
  - `tools/installer/linux/linux_network.py` (`DEFAULT_FALLBACK_TAG`)
  - `tools/installer/linux/installer_engine.py` (fallback version string and `--tag` help example)
- Add or update `docs/RELEASE-NOTES-<X.Y>.md` (include a clear "What's New" summary and state explicitly whether `world-pck-*` is unchanged) and index any new file in `docs/README.md`.

## Step 3 — Installer update rule

Existing `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` binaries dynamically discover the latest `v*` app release (skipping `world-pck-*` tags), verify archives via `SHA256SUMS`, and fetch that release's `world-packs.json` to download only new or changed `.pck` packs while keeping valid `packs/*.pck` files intact.

Still rebuild and attach both installers via `./tools/build_installers.sh` (~10 s) on every app release so `/releases/latest/download/` links and fallback tag metadata stay current — and rebuilding is **mandatory** whenever code under `tools/installer/` changes.

## Step 4 — Targeted checks, merge & full release gates

1. Run targeted checks on the release branch:
   ```bash
   python3 tools/gen_export_presets.py --check
   python3 tools/check_docs.py
   python3 tools/check_licenses.py
   python3 tools/check_file_sizes.py
   dotnet test tools/installer/IronSkies.Installer.Tests -c Release
   python3 -m unittest tests/python/test_linux_installer.py
   ```
2. Run the full release gate and diagnostics soak on the release branch (after merging any latest `origin/main` changes):
   ```bash
   ./tools/run_gates.sh
   ./tools/diagnostics_smoke_test.sh
   ```
3. Commit, push the branch, open a PR (`gh pr create` with what/why/gate results/wiki delta), and merge into `main` once green (`gh pr merge <n> --merge --match-head-commit <sha>`); direct pushes to `main` are rejected. If `main` moved since the gate ran, merge `origin/main` in and re-run the gate before merging.

## Step 5 — Clean, reimport, export `--minimal`, and clean untracked `.uid`s

1. Clear previous staging directories so no stale artifacts leak into archives:
   ```bash
   rm -rf build/minimal build/installers build/release-<VER>
   ```
2. Refresh Godot imports with an isolated absolute `XDG_DATA_HOME` (keeps the owner's `settings.cfg` untouched and satisfies `lessons.toml`'s `godot-owner-profile` guard), then export **Minimal** builds with the real `XDG_DATA_HOME` so Godot locates `~/.local/share/godot/export_templates/4.7.2.stable.mono/`:
   ```bash
   XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import
   ./tools/export_builds.sh --minimal
   ```
   Never run bare `./tools/export_builds.sh` for GitHub Releases (it builds ~102 GiB monolithic exports). Official Google sign-in uses the stateless HTTPS token broker (`https://www.iron-skies.net/oidc-token.php`), so no local `oidc-client.local.json` file is needed or shipped.
3. Clean only untracked `.uid` files regenerated for unmodified assets (never delete `.uid` files for newly added/modified `.cs`, `.gdshader`, or `.tscn` files) and revert stray editor side effects, then confirm `git status --short` is empty:
   ```bash
   python3 - <<'PY'
   import subprocess
   from pathlib import Path
   mod = set(subprocess.check_output(["git", "diff", "--name-only", "HEAD"], text=True).splitlines())
   untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], text=True).splitlines()
   keep = mod | {p for p in untracked if not p.endswith(".uid")}
   for p in untracked:
       if p.endswith(".uid") and not (p[:-4].endswith((".cs", ".gdshader", ".tscn")) and p[:-4] in keep):
           Path(p).unlink(missing_ok=True)
   PY
   git checkout -- game/default_bus_layout.tres 2>/dev/null || true
   git status --short
   ```

## Step 6 — Smoke-test exported binaries & build installers

Always use an isolated absolute `XDG_DATA_HOME` when running exported binaries so developer `settings.cfg` is untouched:
- Linux client takeoff check:
  ```bash
  tmp_xdg="$(mktemp -d)"
  XDG_DATA_HOME="$tmp_xdg" ./build/minimal/linux/iron-skies.sh --headless -- --takeoff-test
  rm -rf "$tmp_xdg"
  ```
- Linux dedicated server boot check (wrap in `stdbuf -oL -eL` because Godot block-buffers stdout without a TTY):
  ```bash
  tmp_xdg="$(mktemp -d)"
  stdbuf -oL -eL timeout 20s env XDG_DATA_HOME="$tmp_xdg" \
    ./build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819
  rm -rf "$tmp_xdg"
  ```
- Verify `build/minimal/windows/` contains `iron-skies.exe`, sidecar `iron-skies.pck`, `iron-skies.cmd`, `world-packs.json`, `install-world-packs.{ps1,cmd}`, `data_IronSkies.Game_windows_x86_64/`, `icons/iron-skies.ico`, `LICENSE`, and `LICENSE-ASSETS.md`. Confirm none of `build/minimal/{linux,windows,server}/` contains `oidc-client.json`.
- Join the packaged globe server with the packaged Linux client before you publish (`IRON_SKIES_PACKS_DIR` points to the full
  packs): `iron-skies.sh -- --join 127.0.0.1 --port <p> --password <pw> --screenshot <png> --screenshot-delay 15`. Expect
  `mode=Globe`, a `[mp] welcome` line and a correct picture.
- Compare `WeatherNetProtocol.Version` and `GlobeNetProtocol` with the previous tag. When a version changed, say at the top of the
  notes that server and players must update together.
- Build and sanity-check both installers:
  ```bash
  ./tools/build_installers.sh
  ./build/installers/iron-skies-setup-linux.sh --help
  ```

## Step 7 — Stage `build/release-<VER>/`, tag, push, publish, and verify

1. Stage archives with single top-level wrapper folders (`iron-skies-<VER>-{linux-x86_64,server-linux-x86_64,windows-x86_64}/`), copy `content/world-packs.json` and both installers, remove `.stage`, and write/check `SHA256SUMS`:
   ```bash
   mkdir -p build/release-<VER>/.stage
   cp -al build/minimal/linux   build/release-<VER>/.stage/iron-skies-<VER>-linux-x86_64
   cp -al build/minimal/server  build/release-<VER>/.stage/iron-skies-<VER>-server-linux-x86_64
   cp -al build/minimal/windows build/release-<VER>/.stage/iron-skies-<VER>-windows-x86_64
   tar -czf build/release-<VER>/iron-skies-<VER>-linux-x86_64.tar.gz -C build/release-<VER>/.stage iron-skies-<VER>-linux-x86_64
   tar -czf build/release-<VER>/iron-skies-<VER>-server-linux-x86_64.tar.gz -C build/release-<VER>/.stage iron-skies-<VER>-server-linux-x86_64
   if command -v zip >/dev/null 2>&1; then
     (cd "build/release-<VER>/.stage" && zip -r -q "../iron-skies-<VER>-windows-x86_64.zip" "iron-skies-<VER>-windows-x86_64")
   else
     python3 -c '
import os, sys, zipfile
stage, root_name, out_zip = sys.argv[1:4]
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for d, dirs, files in os.walk(os.path.join(stage, root_name)):
        dirs.sort(); files.sort()
        if not dirs and not files:
            zf.writestr(os.path.relpath(d, stage).rstrip("/") + "/", "")
        for f in files:
            zf.write(os.path.join(d, f), os.path.relpath(os.path.join(d, f), stage))
' "build/release-<VER>/.stage" "iron-skies-<VER>-windows-x86_64" "build/release-<VER>/iron-skies-<VER>-windows-x86_64.zip"
   fi
   rm -rf build/release-<VER>/.stage
   cp content/world-packs.json build/release-<VER>/
   cp build/installers/IronSkies-Setup-win-x64.exe build/installers/iron-skies-setup-linux.sh build/release-<VER>/
   (cd build/release-<VER> && sha256sum iron-skies-<VER>-*.tar.gz iron-skies-<VER>-*.zip world-packs.json IronSkies-Setup-win-x64.exe iron-skies-setup-linux.sh > SHA256SUMS && sha256sum -c SHA256SUMS)
   ```
   Confirm exactly 7 files, single wrapper folders in all 3 archives, and every file strictly `< 2 GiB` (`2,147,483,648` B), then verify no archive leaks OAuth secrets (`publish_pck_release.sh` also runs this check automatically before upload):
   ```bash
   ./tools/publish_pck_release.sh --verify-only --app-dir build/release-<VER>
   ```
2. Create an annotated tag on the merged, pulled `main` and push only the tag. Later changes to `main` need their own pull request:
   ```bash
   git switch main && git pull --ff-only
   git tag -a v<VER> -m "Iron Skies <VER> — <short summary>"
   git push origin v<VER>
   ```
3. Publish with sequential uploads (`UPLOAD_JOBS=1` default; built-in retries handle transient `HTTP 408` upload timeouts):
   ```bash
   ./tools/publish_pck_release.sh --app-tag v<VER> --app-dir build/release-<VER> --notes docs/RELEASE-NOTES-<X.Y>.md
   ```
4. Verify via `gh release view v<VER> --json tagName,name,url,isDraft,assets` that `isDraft` is `false` and all 7 remote asset byte sizes match `build/release-<VER>/` exactly. Confirm any unchanged `world-pck-*` release was untouched.
5. Update the public server when nobody is online, then join it: `setup.sh --version <VER>` on the host
   ([dedicated-server.md](../../../docs/dedicated-server.md)); it downloads only the server package when the world packs are unchanged.
