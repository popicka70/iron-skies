# ADR-0013: Generated content is distributed as versioned GitHub Release packs

- **Status:** Accepted
- **Date:** 2026-12-01
- **Area:** build, distribution, licensing

## Context

A fresh clone (or a GitHub ZIP download) of the repository is not playable beyond the
Normandy sample:

| Content | Size (2026-12-01) | Where it lives today |
| --- | --- | --- |
| Normandy sample + `europe-1944` overview | ~50 MB | plain git |
| Aircraft `.glb` / `.blend` | ~100 MB in the working tree | Git LFS (ZIP downloads get pointer stubs) |
| Continental height/ortho tiles (`europe-30m-tiles-1944`, `europe-90m-tiles-1944`) | 7.5 GB | only on the build machine |
| Continental layers + mountain patches (`europe-250m/500m-1944`, 18 × `<range>-1944`) | ~2.9 GB | only on the build machine |
| World-structures bundles (13 regions, spec 0010) | 1.9 GB | only on the build machine |

ADR-0003 already decided that generated bundles stay out of git ("bundles belong in
release artifacts"), and `tools/package_terrain.py` / `tools/fetch_terrain_bundle.py`
exist, but nothing was ever published: the documented base URL is
`https://example.invalid/...`. The 30 m and 90 m tile sets have no `meta.json` and were
not even recognised by the packager. The generated content exists on one machine only.

Constraints:

- The content cannot be rebuilt in CI (pinned Geofabrik PBFs, Copernicus/Sentinel
  downloads, hours of compute and tens of GB of RAM), so publishing is a local step.
- GitHub Release assets: ≤ 2 GiB per file, no repository-size or bandwidth quota. Git LFS:
  storage and bandwidth quota per account; every aircraft rebuild adds 45–230 MB of LFS
  history.
- The repository is **private**: release assets need an authenticated download
  (`gh release download`) until it is made public.
- Every layer's licence allows redistribution with attribution (Copernicus DEM, Copernicus
  Sentinel data, NOAA ETOPO1 PD, NASA PD, Poly Haven CC0, GHSL CC BY 4.0); the structures
  bundles are an ODbL 1.0 Derivative Database and must be offered under ODbL. Each bundle
  carries its `LICENSE-DATA.txt`.

## Decision

1. **Content packs are GitHub Release assets** on tags `content-YYYY.MM.DD[.N]`, one
   release per content version, separate from game-binary releases. A pack is a set of
   reproducible **spatial shards** whose membership depends only on file names, so a
   rebuild changes only the shards whose files changed: tile sets shard by tile grid
   (4 × 4 tiles for 30 m, 8 × 8 for raw 90 m), large structures regions by 64 km
   super-blocks (a block and its 2 km cells stay together), and everything else goes to a
   `meta` shard. Small packs (a mountain patch, 250/500 m layer, structures region under
   ~100 MiB) stay one archive. A 1.8 GiB part limit remains a safety net below GitHub's
   2 GiB asset limit. Releases are created as drafts, checked, then published.
2. **The repository pins the content version.** `content/manifest.json` (written by the
   publish script, committed through a normal PR) lists every pack: id, kind, parts with
   size and SHA-256, the structures digest, and the release `repo`/`tag`. Manifest version 3
   also records `tag` and `url` **per part**, so one pack can reference shards on several
   releases. A commit therefore names the exact content it was tested with (build once,
   deploy many). **A release referenced by any committed manifest is never deleted**, because
   a newer manifest reuses its parts by tag/URL; old commits stay reproducible.
3. **Archives are reproducible**: sorted USTAR members, uid/gid 0, mtime 0, mode 0644.
   Compression is chosen per shard by measurement: `xz` where it pays (raw `.r16`
   heights shrink ~46×), plain `tar` where members are already compressed (`.r16z`,
   JPEG ortho: < 10 % gain for an hour of CPU). A byte-identical `*.jpg.bin` / `*.jpg`
   pair is packed once; the manifest lists the recreated path and the installer copies it.
4. **One bootstrap command** after `git clone`:
   `python3 tools/fetch_assets.py --profile minimal|normandy|europe` reads
   `content/manifest.json` and `content/profiles.toml`, downloads each part from its own
   tag with `gh release download` (private repo) or plain HTTPS (public), verifies SHA-256
   per shard, the sorted member list and the structures digest, and installs into
   `game/assets/terrain/` through the existing `fetch_terrain_bundle.py` code. Re-running
   with a newer manifest is incremental: `.installed.json` records each shard and its
   members; only changed shards are downloaded, changed shards remove stale members, and
   removed shards delete theirs. `--force` reinstalls everything.
5. **Publishing is local and gated**: `tools/publish_content.sh --tag <tag> [--dry-run]
   [--previous <manifest>]` packages into `~/.cache/iron-skies/content/<tag>/`, runs
   `check_licenses.py` and the structures checker (refuses on any issue), reuses parts whose
   SHA-256 and size match the previous manifest (`content/manifest.json` by default), checks
   that every reused part still exists on its release, round-trips an install of every pack
   into a scratch directory, and only without `--dry-run` creates the draft release, uploads
   the new/changed shards with `UPLOAD_JOBS` parallel calls (smallest first), and writes
   `content/manifest.json`.
6. **Aircraft stay in the repository** (small, needed for a playable clone, reviewed with
   their snapshots). The repository setting "Include Git LFS objects in archives" must be
   on so ZIP downloads contain real models. If the LFS quota becomes a constraint as the
   roster grows (spec 0011), built `.glb`/texture outputs move into a content pack and only
   `.blend` sources stay in LFS — a follow-up decision, not now.

## Consequences

- A new machine needs `git clone`, `git lfs install` (or the ZIP with LFS objects) and one
  `fetch_assets.py` call; `gh auth login` while the repository is private.
- Each content change (new region, rebuilt tiles) is a new tag, but only the shards whose
  bytes changed are uploaded; unchanged shards are referenced from the release that already
  holds them. Release storage is not quota-limited, but the uplink is ~1 MB/s, so the saving
  matters. Releases referenced by a committed manifest must not be deleted.
- ODbL: the structures packs are public offers of the Derivative Database once the
  repository is public; until then distribution is limited to collaborators. The packs carry
  the licence text; `docs/assets-and-licensing.md` links the release.
- `export.yml` game packages stay small (minimal preset); the installer/first-run helper
  reads the same manifest.

## Dry run (2026-12-01, `content-2026.12.01`, not uploaded)

35 packs in 39 release files, **8.32 GiB**, largest part 1.76 GiB; 868 s with 4 jobs
(1 GB RSS); every pack installed into a scratch directory and compared byte for byte with
the source: 0 mismatches; every structures digest verified. The 30 m tile set stays a
plain tar (5.41 GiB in 4 parts: `.r16z` and JPEG gain < 1 % from xz); the 90 m set packs to
25 % with xz; structures regions are plain tar (+3–9 % tar headers).

Open points before the first upload:

- The 30 m ortho tiles are stored twice (`tile.jpg` for the Godot importer and the
  identical `tile.jpg.bin` the runtime decodes, ~290 MB). Packing only `.bin` and
  re-creating `.jpg` on install would save that; left as a follow-up.
- Structures `R01`/`R07` were rebuilt after the dry run (the merged `historic=bunker` →
  `fort` reclassification); the first real publish packs the current bundles.

## First publish (2026-12-02, `content-2026.12.01`)

Published from the same packs as the dry run plus the rebuilt R01/R07 structures:
35 packs in 39 files (8.32 GiB) and `manifest.json`, all 40 release assets checked
against the manifest sizes before the draft was published. Upload took 6.5 h at
~1 MB/s, so later content versions should re-upload only when a pack changed or
when the uplink allows. Verified from a clean directory: `fetch_assets.py
--profile normandy` (1 pack, 1.7 s) and the two-part `europe-90m-tiles-1944`
(1 min) installed with SHA-256 and digest checks and matched the build machine
byte for byte. The tag points at `517e41c`; `content/manifest.json` pins it.

## Incremental, sharded packs (2026-12-03)

The first publish re-uploaded every pack for every tag and took 6.5 h at ~1 MB/s. Archives
are reproducible, so an unchanged pack has the same bytes; the fix is to make the release
content-addressed and to cut large packs at stable spatial boundaries.

**Decision.** Manifest version 3 lists `tag` and `url` per part. `publish_content.sh
--previous <manifest>` (default `content/manifest.json`) reuses a part when its SHA-256,
size and asset name match, and uploads only new/changed shards. Before writing the manifest,
a real publish checks every reused part with `gh release view <tag> --json assets` (size
match); a dry run warns instead, since its previous tag may never have been uploaded. The
installer downloads each part from its own tag and is incremental through `.installed.json`.

**Shards.** A shard's membership depends only on file names: `(tile_x // G, tile_y // G)`
with G = 4 for the 30 m set and G = 8 for the raw 90 m set, so a tile's height file and
ortho image stay together; structures cells map to their 8 km block and blocks to 8 × 8
(64 km) super-blocks; unmatched files (catalog, licence, manifest, landmarks) form a small
`meta` shard. Names are `<bundle-id>.<shard-key>.tar[.xz]` and
`structures-<region>.<shard-key>.tar[.xz]`. A byte-identical `*.jpg.bin` / `*.jpg` pair is
packed once: 2,043 pairs, **281.9 MiB** saved on the 30 m set; the installer re-creates the
`.bin` copy.

**Dry run (2026-12-03, `content-2026.12.03`, not uploaded).** 36 packs in **468 shards,
8.37 GiB** (8,573.9 MiB), largest shard 99.3 MiB (the reused one-archive
`structures-pas-de-calais-1944.tar`; the largest newly cut shard is 87.2 MiB), manifest
**330 KB**. 30 m: 172 shards, median 30.3 MiB, max 87.2 MiB. 90 m: 50 shards, median
10.7 MiB, max 23.7 MiB. Structures: 226 shards (5 small regions stay one archive), median
6.2 MiB, max 58.5 MiB for the sharded ones. The full round trip installed 36 packs /
**159,921 files with 0 mismatches** and verified every structures digest. Packaging took
928 s, the whole run 18:57, peak RSS **0.97 GiB**, with `JOBS=2`.

Against the published v2 manifest **462 new files / 8,568,149,912 B (7.98 GiB)** would be
uploaded; 6 parts (250 m + 5 small structures regions) are reused from
`content-2026.12.01`, 0.39 GiB. Re-running with tag `content-2026.12.04` and the dry run's
manifest as `--previous` plans **0 bytes** (468 parts reused, 8.37 GiB). That second run
used a frozen, git-aware hard-link copy of the same 36-pack source: the concurrent R10
build added `germany-south-austria-1944` between the two runs (a live-source repeat would
have uploaded its 68 shards / 0.60 GiB), so the copy excludes that still-changing region.
Replacing one 30 m tile + ortho pair and one structures cell in a hard-linked scratch tree
(never the real files) changes exactly two shards: **6,973,440 B**
(`europe-30m-tiles-1944.s01_14.tar` 143,360 B and
`structures-loire-1944.b-3_-4.tar` 6,830,080 B). An incremental install of that manifest
fetches only those two shards and matches the changed source byte for byte.

**Migration.** Manifest versions 1 and 2 still install. An existing install without a v3
`.installed.json` is skipped unless `--force` (one full reinstall), then later updates are
incremental. The 468 assets stay below GitHub's 1,000
assets per release; the part limit remains 1.8 GiB. `content/manifest.json` is not changed
by this dry run (it still pins `content-2026.12.01`).

## Alternatives considered

- **Everything in Git LFS:** quota and bandwidth bound, ~10 GB per content version, every
  clone pays for it. Rejected.
- **Object storage (S3/R2) with a CDN:** better for a public launch and partial (per-tile)
  downloads, but adds an account, cost and secrets now. Revisit when the game is public or
  when per-tile streaming is needed; the manifest format keeps `url` per part so the host
  can change without a format change.
- **Rebuild on each machine:** hours per region and pinned extracts of ~10 GB; not a
  distribution method.
