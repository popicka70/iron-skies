# Building and packaging

## Development build

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
./tools/launch.sh          # Linux (sets DOTNET_GCgen0size=0x400000; Windows: tools\launch.cmd)
```

Passing args (`./tools/launch.sh -- ...`) forwards flags after `--path game`, and `godot --path game` still works directly. Requirements: .NET SDK 10, Godot 4.7.2 .NET build. The simulation library builds without
Godot.

## Getting the generated content (fresh clone)

A clone contains the code, the aircraft (Git LFS: run `git lfs install` before cloning)
and the Normandy sample. The continental terrain, the mountain patches and the
world-structures regions are generated data (~8.4 GiB packed) published as GitHub
Release packs (ADR-0013) and pinned by `content/manifest.json`:

```bash
gh auth login                                   # while the repository is private
python3 tools/fetch_assets.py --list            # profiles and sizes
python3 tools/fetch_assets.py --profile europe  # or: minimal, normandy
```

Every shard is SHA-256 verified, its sorted member list is checked, and every structures
region is digest-verified after install. Re-running with a newer manifest is incremental:
`.installed.json` records each shard and its members, so only changed shards are
downloaded, stale members of a changed shard are deleted, and removed shards delete their
members. An install from a pre-v3 manifest is skipped unless `--force` (one full reinstall).
`content/profiles.toml` defines the profiles.

Publishing a new content version (build machine only — the content cannot be rebuilt in
CI). Unchanged shards are reused from the previous manifest, so only new/changed shards
are uploaded:

```bash
SOURCE=game/assets/terrain JOBS=6 tools/publish_content.sh --tag content-YYYY.MM.DD --dry-run
tools/publish_content.sh --tag content-YYYY.MM.DD   # draft release + upload + content/manifest.json
```

The script takes `--previous content/manifest.json` by default (override with
`--previous <path>`), checks licences, refuses structures bundles with checker issues,
packs reproducible shards (xz only where it pays; a 1.8 GiB part limit remains a safety
net), verifies every reused part still exists on its release, round-trips an install of
every pack and compares it byte for byte with the source, and only then creates a
**draft** release. It uploads the new/changed shards smallest first with `UPLOAD_JOBS`
(default 3) parallel `gh release upload` calls and retries a failed asset with `--clobber`.
Review and publish the draft, then commit the updated `content/manifest.json` in a PR.
A release referenced by a committed manifest must never be deleted.

Dry run 2026-12-03 (`content-2026.12.03`, not uploaded): 36 packs in **468 shards,
8.37 GiB**, largest shard 99.3 MiB, manifest 330 KB, 18:57 with `JOBS=2`, peak RSS
0.97 GiB; round trip 36 packs / 159,921 files, 0 mismatching files. Against the published
v2 manifest 462 new files / 7.98 GiB would be uploaded (6 parts reused, 0.39 GiB); a
second dry run with tag `content-2026.12.04` and `--previous` = the first dry run's
manifest plans **0 bytes** (run on a frozen hard-link copy of the same 36-pack source;
the concurrent R10 build added `germany-south-austria-1944` in between).

| Pack | Packed | Notes |
| --- | --- | --- |
| `europe-30m-tiles-1944` | 5.14 GiB, 172 shards | G=4 tile shards; `.r16z` + JPEG: plain tar (xz gains < 1 %); `.jpg.bin` de-duplicated (281.9 MiB) |
| `europe-90m-tiles-1944` | 0.48 GiB, 50 shards | G=8 tile shards (raw `.r16` xz to 25 %); median 10.7 MiB |
| `europe-250m/500m-1944` | 118 MiB, 2 shards | xz; 250 m reused unchanged |
| 18 mountain patches + `france-northwest-1944` | 0.57 GiB, 20 shards | xz, 15–37 % |
| 14 structures regions | 2.07 GiB, 226 shards | 5 small regions one archive; 9 sharded by 64 km super-block (plain tar mostly) |

## Release exports

Install the **mono export templates** for 4.7.2 once:

```bash
curl -L -o /tmp/godot_templates.tpz \
  https://github.com/godotengine/godot/releases/download/4.7.2-stable/Godot_v4.7.2-stable_mono_export_templates.tpz
unzip -q /tmp/godot_templates.tpz -d /tmp/godot_templates
mkdir -p ~/.local/share/godot/export_templates/4.7.2.stable.mono
cp -r /tmp/godot_templates/templates/* ~/.local/share/godot/export_templates/4.7.2.stable.mono/
```

Then:

```bash
./tools/export_builds.sh
```

Outputs:

```
build/linux/iron-skies.sh
build/linux/iron-skies.x86_64
build/linux/data_IronSkies.Game_linuxbsd_x86_64/
build/windows/iron-skies.cmd
build/windows/iron-skies.exe
build/windows/iron-skies.pck
build/windows/data_IronSkies.Game_windows_x86_64/
build/server/iron-skies-server.sh
build/server/iron-skies-server.x86_64
build/server/data_IronSkies.Game_linuxbsd_x86_64/
```

The dedicated server package and container are described in
[dedicated-server.md](dedicated-server.md).

Linux and the dedicated server embed the PCK. Windows uses a sidecar
`iron-skies.pck` because Godot refuses to embed a PCK of 4 GiB or more; keep the `.exe`
and `.pck` together. The .NET assemblies live in the `data_*` directory next to the
executable, so ship that too. With all generated terrain, structures, forests, water, and
geodetic bundles installed locally, a full client export grows from ~11 GiB (terrain layers
only) to **~26.5 GiB** (~20.8 GiB for `Linux Server`, which omits visual-only ortho/forest
data); the minimal preset is **~669 MiB** on Linux (**757 MiB** directory) and **~789 MiB**
on Windows, and a clean clone without local `normandy-1944/{structures,forests,osm}` is
smaller still.

`export_presets.cfg` (generated by `tools/gen_export_presets.py`) lists the plain terrain,
structures, forest, water, geodetic, baked-LOD, airfield-ortho, cliff, weapon, AI-policy,
palette, starts, and aircraft files explicitly, because `.r16`, `.r16z`, `.bin`, `.bin.gz`,
`.water`, `.quays`, `.ispn`, and `.gz` are not imported resources. The orthophoto and
landcover are stored as raw `.jpg.bin` / `.png.bin` buffers because Godot does not ship
imported image originals in the PCK; the runtime decodes them with `LoadJpgFromBuffer` /
`LoadPngFromBuffer`, while the unused `.jpg`/`.png` terrain siblings are excluded via
`exclude_filter` so Godot does not pack ~6.3 GiB of duplicate `.ctex` textures.

`.csv` and raw-read `.png` atlases are different: Godot's built-in `csv_translation`
importer claims `.csv` files and the `texture` importer claims `.png` files, so the PCK
would contain only the imported `Translation` or `.ctex` plus the `.import` sidecar.
`FileAccess.GetFileAsString("res://assets/aircraft/<id>/aero.csv")` and
`FileAccess.GetFileAsBytes("res://assets/forest/textures/{leaf,impostor}_atlas.png")`
would then return empty data in exported builds (spec 0008). Those `.import` files
therefore select Godot's **Keep File** importer (`importer="keep"`), which packs the raw
files verbatim. Keep those `.import` files tracked (`tests/python/test_export_presets.py`
enforces them), and verify an export with the takeoff test: the exported run must match the
editor's distance (`612 m` for the full-Europe editor check, `615 m` / `ADDD460CA5345386`
for the Normandy-only minimal export).

### Minimal packages & modular `.pck` world distribution (ADR-0028)

The `Linux Minimal`, `Windows Minimal`, and `Linux Server Minimal` presets (generated by
`tools/gen_export_presets.py`) include the committed Normandy sample, Normandy structures/
forests/OSM (when present; `Linux Server Minimal` omits visual-only assets), all 26
aircraft, landmarks, shaders, palettes, airfields, AI policies, and starts, while
excluding every other optional terrain, structures, water, forest, baked-LOD, and
geodetic directory via `exclude_filter`. They are the GitHub Release base packages:

```bash
./tools/export_builds.sh --minimal         # Linux Minimal + Windows Minimal + Linux Server Minimal
./tools/export_builds.sh --minimal-linux   # Linux Minimal only
./tools/export_builds.sh --minimal-server  # Linux Server Minimal only
```

At startup, the `ContentPackLoader` autoload (`game/scripts/ContentPackLoader.cs`, first
autoload in `project.godot`) automatically mounts all `*.pck` files from `<exe>/packs/`
and `user://packs/` (plus any `--packs-dir <path>` or `IRON_SKIES_PACKS_DIR`, disabled
with `--no-packs`) via `ProjectSettings.LoadResourcePack(..., replaceFiles: true)`.

Shared platform-independent world `.pck` packs (strictly `< 2 GiB` per file) are built
and published separately from code releases. Use `--previous content/world-packs.json`
with `--only-groups` when adding a new theatre so unchanged Europe packs stay pinned to
their prior `world-pck-*` release without rebuilding or re-uploading:

```bash
# Full world-pack rebuild:
python3 tools/build_pck_packs.py --tag world-pck-YYYY.MM.DD --jobs 6

# Additive theatre update (e.g. Solomon Islands only, reusing Europe packs verbatim):
python3 tools/build_pck_packs.py --tag world-pck-YYYY.MM.DD \
  --previous content/world-packs.json --only-groups solomons-heights,solomons-visual \
  --out ~/.cache/iron-skies/world-pck/world-pck-YYYY.MM.DD

cp ~/.cache/iron-skies/world-pck/world-pck-YYYY.MM.DD/world-packs.json content/world-packs.json
tools/publish_pck_release.sh --world-tag world-pck-YYYY.MM.DD \
  --world-dir ~/.cache/iron-skies/world-pck/world-pck-YYYY.MM.DD
```

Each minimal release package bundles `world-packs.json` and zero-dependency installers
(`install-world-packs.sh` on Linux/Server; `install-world-packs.ps1` +
`install-world-packs.cmd` on Windows) that download, SHA-256 verify, and decompress packs
into `packs/`. Dedicated servers default to `--profile server` (`sim` role packs only),
skipping ~13.5 GiB of client-only visual packs.

To hydrate selected theatre packs directly into a development checkout's `game/` folder
(fetch, SHA-256 verify, and unpack with path-traversal guards):

```bash
tools/launchers/install-world-packs.sh \
  --manifest content/world-packs.json \
  --group solomons-heights --group solomons-visual \
  --unpack-to game
```

### Automated end-user installers (Windows & Linux)

To build the one-click end-user installers attached to GitHub Releases:

```bash
./tools/build_installers.sh
```

This runs `dotnet test tools/installer/IronSkies.Installer.Tests -c Release`, cross-compiles
the self-contained single-file Windows 10/11 GUI wizard (`build/installers/IronSkies-Setup-win-x64.exe`,
~50 MiB, `net10.0-windows` WinForms with `EnableWindowsTargeting=true` and `System.Globalization.UseNls=true`),
and bundles the standalone Linux GUI/CLI installer (`build/installers/iron-skies-setup-linux.sh`,
~98 KiB, embedding `linux_ui.py`, `installer_engine.py`, and `iron-skies.svg`) alongside
`build/installers/SHA256SUMS`. Both installers verify SHA-256 checksums, resume interrupted
HTTP downloads via `Range`, preserve existing `packs/*.pck` across game updates, create native
shortcuts/uninstaller entries without elevated privileges, and preserve player settings and
replays on uninstall by default. Linux installer lifecycle tests live in
`tests/python/test_linux_installer.py`.

Measured locally (2026-12-07, with `normandy-1944/{structures,forests,osm}` present): Linux
**669 MiB** (`701,203,952` B) embedded PCK (**757 MiB** directory with `data_*`), Windows
**105 MiB** (`109,479,424` B) `.exe` + **599 MiB** (`627,531,028` B) sidecar `.pck`
(**789 MiB** directory with `data_*`). The exported Linux binary boots headless and passes
`--headless -- --takeoff-test` (`615 m`, `ADDD460CA5345386`) with Normandy structures,
landmarks, OSM tiles, and forests active. For source checkouts, optional continental
bundles can also be installed into `game/assets/terrain/` with:

```bash
# installer/first-run helper over a local or published manifest
python3 tools/fetch_terrain_bundle.py \
    --manifest content/manifest.json --list
python3 tools/fetch_terrain_bundle.py \
    --manifest content/manifest.json \
    --bundle europe-500m-1944 --bundle europe-250m-1944
```

`fetch_terrain_bundle.py` verifies the SHA-256 and extracts into
`game/assets/terrain/<id>` (or `--dest`); `--source-dir` installs from a local package
directory for an offline installer. The runtime prints a clear fallback when a selected
theatre is not installed and only lists installed start locations.

### Structure bundles

World-structures bundles are optional downloads too (spec 0010 P8). A region's bundle
lives in `game/assets/terrain/<id>/structures/` and is packaged as
`structures-<id>.tar` (or `.tar.xz` when xz pays), with archive paths rooted at `<id>/structures/`:

```bash
# package one region, several regions, or every installed bundle
python3 tools/package_terrain.py --structures normandy-1944 --out build/terrain
python3 tools/package_terrain.py --structures normandy-1944 \
    --structures paris-1944 --out build/terrain
python3 tools/package_terrain.py --structures-all --out build/terrain

# installer/first-run helper: list, then install
python3 tools/fetch_terrain_bundle.py \
    --manifest build/terrain/manifest.json --list
python3 tools/fetch_terrain_bundle.py \
    --manifest build/terrain/manifest.json --source-dir build/terrain \
    --bundle structures-normandy-1944
```

The packager validates the bundle with `tools/check_structures.py` and refuses to package
one that reports issues. Structure archives are deterministic (sorted members, fixed
mtime/uid/gid/mode), so the same bundle bytes always produce the same archive bytes. The
installer verifies the archive SHA-256, extracts only `<id>/structures/` (terrain files
under `<id>/` are left untouched) and then verifies the bundle digest recorded in the
manifest. The optional archive is independent of the region's terrain bundle: installing
one only adds `<id>/structures/` next to the terrain files, and reinstalling with
`--force` replaces that directory alone.

Measured locally: `structures-normandy-1944` is **9.0 MiB** as a plain tar (xz saved only
0.2 %) for 434 cells and 30 blocks.

The full presets (`Linux`, `Windows`, `Linux Server`) include every installed generated
layer (`europe-30m-tiles-1944`, `europe-90m-tiles-1944`, `europe-250m/500m-1944`,
`france-northwest-1944`, 17 mountain patches, `*/structures/*`, `*/forests/*`,
`water-*/water/*`, `europe-geodetic-1944/*`, `europe-geodetic-detail-1944/*`,
`airfield-ortho-1944/*`, `baked-lod-1944/*`; `Linux Server` excludes visual-only
ortho/landcover/forests/RGB geodetic/quays/airfield-ortho/baked-LOD). Measured
uncompressed on-disk payload when all local bundles are present:

| Payload group | Size on disk | Files | Notes |
| --- | --- | --- | --- |
| Base client + Normandy (`Minimal`) | ~0.65 GiB | ~3,900 | `normandy-1944` + structures/forests/OSM + all 26 aircraft, landmarks, shaders |
| Continental + 17 mountain patches | 2.83 GiB | 175 | `europe-500m/250m`, `france-northwest`, 17 × `<range>-1944` |
| Streamed height + ortho tiles | 7.35 GiB | 10,206 | `europe-30m-tiles-1944` (5.42 GiB) + `europe-90m-tiles-1944` (1.93 GiB) |
| World structures (43 regions) | 6.82 GiB | 996,244 | `*/structures/{manifest,landmarks,LICENSE-DATA,cells/*.bin,blocks/*.bin}` |
| Waterways (40 packs) | 3.53 GiB | 98,620 | `water-*/water/{manifest,LICENSE-DATA,*.water,*.quays}` |
| Geodetic terrain + detail | 3.36 GiB | 8,977 | `europe-geodetic-1944` (3.35 GiB) + `europe-geodetic-detail-1944` (6.7 MiB) |
| Forests (`europe-1944/forests`) | 2.06 GiB | 20,725 | `canopy*.png.bin` + `tiles/*.bin.gz` |
| **Full client total (`Linux` / `Windows`)** | **~26.5 GiB** | **~1.14 M** | Sidecar `iron-skies.pck` on Windows; embedded ELF PCK on Linux |

Because GitHub Release assets are capped at **2 GiB** (and monolithic archives above
2–4 GiB hit ZIP/FAT32 limits), public distribution uses the **Minimal** base exports
(`Linux Minimal`, `Windows Minimal`, `Linux Server Minimal`) paired with the shared
modular `.pck` world packs (`ADR-0028`, `tools/build_pck_packs.py`, `content/world-packs.json`),
mounted automatically at startup by `ContentPackLoader`. Windows keeps its sidecar `.pck`
next to the `.exe`; ship both files and the adjacent `data_*` directory.

## CI

`.github/workflows/export.yml` is a manual workflow that installs the templates (cached),
runs both exports and uploads the artifacts. Normal CI does not download the 1.2 GB
template pack; it builds and smoke-tests the project instead.

CI also runs the takeoff sortie with `--telemetry` and
`tools/check_telemetry.py`, which fails on a resident-memory, hitch-count or frame-time
regression. The same log can be captured locally:

```bash
godot --headless --path game scenes/Main.tscn -- --takeoff-test --telemetry \
  > /tmp/telemetry.log
python3 tools/check_telemetry.py /tmp/telemetry.log
```

## Notes

- Windows export from Linux works with the standard templates; Godot 4.7 writes PE
  resources (including `game/assets/ui/icon/iron-skies.ico`) natively without Wine or
  `rcedit`.
- The Linux package was verified locally: it starts headless, loads terrain/aircraft/OSM,
  and renders at ~159 FPS. The Windows package builds but has not been runtime-tested on
  Windows from this Linux environment.
- The exports are unsigned. Code signing is a later distribution concern.
