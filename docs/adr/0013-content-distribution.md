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
   release per content version, separate from game-binary releases. A pack is one archive
   per terrain bundle / tile set / structures region, split into parts below 1.9 GiB where
   needed (the 30 m tile set: 5.5 GB). Releases are created as drafts, checked, then
   published.
2. **The repository pins the content version.** `content/manifest.json` (written by the
   publish script, committed through a normal PR) lists every pack: id, kind, parts with
   size and SHA-256, the structures digest, and the release `repo`/`tag`. A commit therefore
   names the exact content it was tested with (build once, deploy many). Old releases are
   kept so old commits stay reproducible.
3. **Archives are reproducible**: sorted USTAR members, uid/gid 0, mtime 0, mode 0644.
   Compression is chosen per bundle by measurement: `xz` where it pays (raw `.r16`
   heights shrink ~46×), plain `tar` where members are already compressed (`.r16z`,
   JPEG ortho: < 10 % gain for an hour of CPU).
4. **One bootstrap command** after `git clone`:
   `python3 tools/fetch_assets.py --profile minimal|normandy|europe` reads
   `content/manifest.json` and `content/profiles.toml`, downloads with `gh release
   download` (private repo) or plain HTTPS (public), verifies SHA-256 per part and the
   structures digest, and installs into `game/assets/terrain/` through the existing
   `fetch_terrain_bundle.py` code.
5. **Publishing is local and gated**: `tools/publish_content.sh --tag <tag> [--dry-run]`
   packages into `~/.cache/iron-skies/content/<tag>/`, runs `check_licenses.py` and the
   structures checker (refuses on any issue), round-trips an install of every pack into a
   scratch directory, and only without `--dry-run` creates the draft release, uploads, and
   writes `content/manifest.json`.
6. **Aircraft stay in the repository** (small, needed for a playable clone, reviewed with
   their snapshots). The repository setting "Include Git LFS objects in archives" must be
   on so ZIP downloads contain real models. If the LFS quota becomes a constraint as the
   roster grows (spec 0011), built `.glb`/texture outputs move into a content pack and only
   `.blend` sources stay in LFS — a follow-up decision, not now.

## Consequences

- A new machine needs `git clone`, `git lfs install` (or the ZIP with LFS objects) and one
  `fetch_assets.py` call; `gh auth login` while the repository is private.
- Each content change (new region, rebuilt tiles) is a new tag; unchanged packs are
  re-uploaded under the new tag (simple, no cross-release references). Release storage is
  not quota-limited, so duplication is acceptable.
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

## Alternatives considered

- **Everything in Git LFS:** quota and bandwidth bound, ~10 GB per content version, every
  clone pays for it. Rejected.
- **Object storage (S3/R2) with a CDN:** better for a public launch and partial (per-tile)
  downloads, but adds an account, cost and secrets now. Revisit when the game is public or
  when per-tile streaming is needed; the manifest format keeps `url` per part so the host
  can change without a format change.
- **Rebuild on each machine:** hours per region and pinned extracts of ~10 GB; not a
  distribution method.
