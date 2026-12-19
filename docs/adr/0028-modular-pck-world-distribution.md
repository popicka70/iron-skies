# ADR-0028: Modular Godot `.pck` world distribution for GitHub Releases

- **Status:** Accepted
- **Date:** 2026-12-19
- **Area:** build, distribution, runtime, packaging

## Context

With all European and North African terrain, 49 structure regions, 41 waterway packs,
43 ESA WorldCover-fused forest regions, 17 mountain patches, 17,716 world-baked
distant-LOD urban blocks, airfield orthos, and WGS84 `--globe` geodetic bundles
installed locally, the monolithic full export (`./tools/export_builds.sh`) reaches
**39 GiB** for Linux, **39 GiB** for Windows, and **24 GiB** for Linux Server
(**102 GiB** combined across all three targets):

- GitHub Releases caps individual assets at **2 GiB** per file, so monolithic
  24–39 GiB binaries cannot be hosted directly on GitHub Releases.
- Monolithic exports duplicate the exact same ~37 GiB of platform-independent terrain
  data across Linux, Windows, and Linux Server and force players to re-download the full
  39 GiB payload on every small code patch (`v1.0.1`, `v1.0.2`, etc.).
- Previously, `Minimal` exports could not play the full continental Europe/North Africa
  world because most world loaders (`StructureStreamer`, `ForestStreamer`, `WaterwayData`,
  `TiledDetailTerrain`, `Heightmap`) read `res://assets/terrain/...` and the runtime did
  not mount external `.pck` resource packs.
- ADR-0013 solved *source-checkout* content distribution (`.tar[.xz]` archives extracted
  into `game/assets/terrain/` for developers), whereas end-user binary releases need
  pre-packed `.pck` containers that exported executables can mount directly without
  rebuilding or unpacking 1.35M loose files onto the user's filesystem.

## Decision

1. **Runtime auto-mounting (`ContentPackLoader` + `ContentPackDiscovery`):**
   - Register `game/scripts/ContentPackLoader.cs` as the **first** autoload in
     `game/project.godot` so its `_EnterTree()` runs before `Launcher`, `Main`,
     `MultiplayerMain`, or any world catalog inspects `res://assets/terrain/`.
   - Pure engine-free `IronSkies.FlightModel.World.ContentPackDiscovery` resolves pack
     directories in deterministic order:
     1. Explicit `--packs-dir <path>` CLI argument(s) (repeatable; honoured in both
        editor and standalone runs).
     2. `IRON_SKIES_PACKS_DIR` environment variable (`Path.PathSeparator`-delimited).
     3. Standalone defaults (`OS.HasFeature("template")`, not Godot 3's removed `"standalone"`): `<executable-dir>/packs`,
        then `user://packs`.
   - Passing `--no-packs` disables all external pack discovery (minimal Normandy mode).
   - Within each directory, `*.pck` files are sorted lexicographically
     (`StringComparer.Ordinal`), deduplicated by canonical path, and mounted via
     `ProjectSettings.LoadResourcePack(path, replaceFiles: true)`.
   - Editor / dev checkouts (non-standalone without `--packs-dir`) mount nothing so
     loose `game/assets/terrain/` development trees are never shadowed.

2. **Three thin base binary packages (`Minimal` presets):**
   - Keep `Linux Minimal` and `Windows Minimal` and add preset 5 **`Linux Server Minimal`**
     (`tools/gen_export_presets.py`, `./tools/export_builds.sh --minimal`).
   - Each base package ships Normandy + all 26 aircraft + shaders + airfields + missions
     + weather + learned AI policies + weapons (`~670–790 MiB` client, `~120 MiB` server),
     the pinned `world-packs.json` manifest, `packs/README.txt`, licence notices
     (ADR-0015), GC launch wrappers (Spec 0038), and zero-dependency world-pack
     installers (`install-world-packs.sh` on Linux/Server; pure PowerShell/.NET
     `install-world-packs.ps1` + `install-world-packs.cmd` on Windows).

3. **Shared, deterministic modular PCK v4 world packs (`tools/build_pck_packs.py`):**
   - All optional layers outside `Minimal` (continental + 17 mountain patches, 90 m and
     30 m tiles, 48 structure regions, 41 waterway packs, 43 fused forests, geodetic
     heights/RGB/detail, airfield orthos, baked urban LOD) are packed directly into
     platform-independent Godot 4.7.2 **PCK v4** (`GDPC`, `ver=4`, `flags=0x2`,
     16-byte aligned data offsets, 4-byte padded UTF-8 paths) files strictly under
     GitHub's 2 GiB asset cap (`DEFAULT_MAX_PACK_BYTES = 1,850,000,000` B).
   - Each pack carries a `role` (`"sim"` for heights/structures/water/geodetic-heights
     used by both clients and dedicated servers, or `"visual"` for orthos/forests/
     geodetic-RGB/baked-LOD used by desktop clients only).
   - High-compressibility raw layers (`.r16` heightmaps, `.water` polygons, geodetic
     heights) are distributed as deterministic `gzip` (`mtime=0`, `.pck.gz`) and
     decompressed atomically by the installer; already-compressed layers (`.r16z`,
     `.jpg.bin`, zlib structure `.bin`, `.bin.gz` forests) ship directly as plain `.pck`.
   - World packs are published on separate versioned GitHub Release tags
     `world-pck-YYYY.MM.DD[.N]` and pinned in `content/world-packs.json` with per-pack
     `tag`, `url`, `downloadSha256`, and `pckSha256` (supporting incremental pack reuse
     across future content releases).

4. **Resumable publishing (`tools/publish_pck_release.sh`):**
   - Creates or resumes GitHub Releases for both `world-pck-*` and `vX.Y.Z`, skips
     already-uploaded assets matching exact byte size, and retries failed uploads with
     `--clobber`.

## Alternatives Considered

- **Monolithic exports on external object storage (Cloudflare R2 / S3) or BitTorrent:**
  Works for single-file downloads, but requires paid/external hosting accounts,
  duplicates 39 GiB across Linux and Windows, and forces full 39 GiB re-downloads on
  every patch release. Remains compatible as an optional mirror (`url` per pack in
  `world-packs.json`).
- **Multi-part split archives of the monolithic export on GitHub Releases:**
  Still duplicates 102 GiB across Linux/Windows/Server and forces 39 GiB re-downloads
  on every code fix.
- **Unpacking 1.35M loose files into `user://terrain/` at runtime:**
  Slow on Windows NTFS (1.35M small structure cell files) and requires every loader to
  dual-scan `user://` and `res://`. Mounting ~27 `.pck` files takes milliseconds and
  exposes every file identically through `res://`.

## Consequences

- **\$0 GitHub Releases distribution** of the complete Europe + North Africa game for
  Linux, Windows, and Dedicated Server with zero platform duplication.
- **Fast code updates:** patching the simulator ships only the thin platform binary
  (`~120–750 MiB`); players keep their verified `packs/*.pck` directory untouched.
- **Dedicated server bandwidth savings:** `--profile server` downloads only `"sim"`
  packs and skips ~13.5 GiB of client-only visual packs.
- **Immutability invariant:** never delete a `world-pck-*` GitHub Release referenced
  by any published `world-packs.json`.
