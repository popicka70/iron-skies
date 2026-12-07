# Building and packaging

## Development build

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
godot --path game
```

Requirements: .NET SDK 10, Godot 4.7.2 .NET build. The simulation library builds without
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
build/linux/iron-skies.x86_64
build/linux/data_IronSkies.Game_linuxbsd_x86_64/
build/windows/iron-skies.exe
build/windows/iron-skies.pck
build/windows/data_IronSkies.Game_windows_x86_64/
build/server/iron-skies-server.x86_64
build/server/data_IronSkies.Game_linuxbsd_x86_64/
```

The dedicated server package and container are described in
[dedicated-server.md](dedicated-server.md).

Linux and the dedicated server embed the PCK. Windows uses a sidecar
`iron-skies.pck` because Godot refuses to embed a PCK of 4 GiB or more; keep the `.exe`
and `.pck` together. The .NET assemblies live in the `data_*` directory next to the
executable, so ship that too. With all generated terrain layers installed the packages
are ~11 GB each; the minimal preset is ~450 MB and a clean clone without generated
bundles is smaller still.

`export_presets.cfg` lists the plain terrain and aircraft files explicitly, because
`.r16`, `.json` and `.bin` are not imported resources. The orthophoto and
landcover are stored as raw `.jpg.bin` / `.png.bin` buffers because Godot does not ship
imported image originals in the PCK; the runtime decodes them with `LoadJpgFromBuffer` /
`LoadPngFromBuffer`.

`.csv` is different: Godot's built-in `csv_translation` importer claims the file and the
PCK would contain only the imported `Translation` plus the `.import` sidecar, so
`FileAccess.GetFileAsString("res://assets/aircraft/<id>/aero.csv")` returned an empty
string and the exported game silently flew with the default aero table (spec 0008).
The aircraft `aero.csv.import` files therefore select Godot's **Keep File** importer
(`importer="keep"`), which packs the raw CSV. Keep those `.import` files tracked, and
verify an export with the takeoff test: the exported run must match the editor's
distance (currently 612 m for the Spitfire).

### Minimal package

The `Linux Minimal` and `Windows Minimal` presets (generated by
`tools/gen_export_presets.py`) include only the committed Normandy sample plus the
aircraft/water files. They are the installer/first-run package:

```bash
./tools/export_builds.sh --minimal
```

Measured locally: Linux ~450 MB embedded PCK, Windows ~105 MB `.exe` + ~379 MB
`.pck`. The exported Linux binary boots headless and completes the takeoff test on the
Normandy sample (the terrain profile differs from the full Europe set). The optional
continental bundles are installed separately:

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

The full presets still include every generated layer; the measured Linux full export is
~11 GB and boots headless. Windows keeps its sidecar `.pck` next to the `.exe`; ship both
files and the adjacent `data_*` directory.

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
