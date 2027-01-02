#!/usr/bin/env python3
"""Build modular Godot 4.7.2 PCK v4 world content packs for GitHub Releases (ADR-0028).

Packages all optional Europe, North Africa & Solomon Islands terrain, structure, waterway,
forest, geodetic, airfield-ortho, and baked-LOD layers (everything outside the Minimal base
presets) into deterministic, platform-independent Godot ``.pck`` packs strictly under
GitHub's 2 GiB release asset limit. Raw high-compressibility layers (``.r16`` heightmaps,
``.water`` polygons) are wrapped in deterministic ``gzip`` (``.pck.gz``) for upload;
already-compressed layers (``.r16z``, ``.jpg.bin``, zlib structure ``.bin``, ``.bin.gz``
forests, geodetic ``.bin`` tiles) ship directly as plain ``.pck`` files.

Usage:
    python3 tools/build_pck_packs.py --tag world-pck-2026.12.19 --dry-run
    python3 tools/build_pck_packs.py --tag world-pck-2026.12.19 --out ~/.cache/iron-skies/world-pck/world-pck-2026.12.19
    python3 tools/build_pck_packs.py --tag world-pck-2027.01.01 --previous content/world-packs.json --only-groups solomons-heights,solomons-visual
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import gzip
import hashlib
import json
import os
import struct
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gen_export_presets as presets  # noqa: E402

PCK_MAGIC = b"GDPC"
PCK_VERSION = 4
ENGINE_VERSION = (4, 7, 2)
PCK_FLAGS_REL_FILEBASE = 0x2
PCK_FILE_BASE = 112
PCK_ALIGN = 16
CHUNK_SIZE = 4 * 1024 * 1024

# Hard ceiling per raw .pck (counting PCK directory table overhead) safely below
# GitHub's 2 GiB (2,147,483,648 B) release asset limit.
DEFAULT_MAX_PACK_BYTES = 1_850_000_000
GITHUB_ASSET_LIMIT_BYTES = 2 * 1024 * 1024 * 1024

CONTINENTAL_PATCH_DIRS = (
    ("europe-1944", "europe-500m-1944", "europe-250m-1944", "france-northwest-1944")
    + presets.MOUNTAIN_PATCHES
)

HEIGHT_SIM_NAMES = frozenset({"heightmap.r16", "meta.json", "osm.json", "LICENSE-DATA.txt"})
VISUAL_PATCH_NAMES = frozenset({"ortho.jpg.bin", "landcover.png.bin"})

GROUP_ORDER: tuple[str, ...] = (
    "continental-heights",
    "europe-90m",
    "europe-30m-heights",
    "geodetic-heights",
    "structures",
    "water",
    "solomons-heights",
    "pacific-heights",
    "pacific-structures",
    "continental-ortho",
    "europe-30m-ortho",
    "geodetic-rgb",
    "geodetic-detail",
    "forests",
    "baked-lod",
    "solomons-visual",
    "pacific-visual",
)


@dataclass(frozen=True)
class SourceEntry:
    rel_path: str  # Godot project-relative path without res://, e.g. assets/terrain/...
    src_path: Path
    size: int


@dataclass(frozen=True)
class PackSpec:
    pack_id: str
    group: str
    role: str  # "sim" (client + server) or "visual" (client only)
    description: str
    compress: str  # "none" or "gzip"
    entries: tuple[SourceEntry, ...]


def _estimate_entry_pck_bytes(rel_path: str, size: int) -> int:
    aligned_data = (size + PCK_ALIGN - 1) & ~(PCK_ALIGN - 1)
    plen = (len(rel_path.encode("utf-8")) + 3) & ~3
    dir_entry = 4 + plen + 8 + 8 + 16 + 4
    return aligned_data + dir_entry


def write_pck_v4(
    out_path: Path,
    entries: list[SourceEntry] | tuple[SourceEntry, ...],
    engine_version: tuple[int, int, int] = ENGINE_VERSION,
) -> tuple[int, str]:
    """Write a deterministic Godot 4.7.2 PCK v4 archive; returns ``(bytes, sha256)``."""
    ordered = sorted(entries, key=lambda e: e.rel_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")

    index_rows: list[tuple[str, int, int, bytes]] = []
    try:
        with tmp_path.open("wb") as f:
            f.write(b"\x00" * PCK_FILE_BASE)
            for item in ordered:
                pos = f.tell()
                pad = (-pos) & (PCK_ALIGN - 1)
                if pad:
                    f.write(b"\x00" * pad)
                    pos += pad
                ofs = pos - PCK_FILE_BASE
                md5 = hashlib.md5()
                written = 0
                with item.src_path.open("rb") as src:
                    while True:
                        buf = src.read(CHUNK_SIZE)
                        if not buf:
                            break
                        f.write(buf)
                        md5.update(buf)
                        written += len(buf)
                index_rows.append((item.rel_path, ofs, written, md5.digest()))

            dir_base = f.tell()
            f.write(struct.pack("<I", len(index_rows)))
            for rel_path, ofs, size, digest in index_rows:
                raw_path = rel_path.encode("utf-8")
                plen = (len(raw_path) + 3) & ~3
                f.write(struct.pack("<I", plen))
                f.write(raw_path)
                if plen > len(raw_path):
                    f.write(b"\x00" * (plen - len(raw_path)))
                f.write(struct.pack("<QQ", ofs, size))
                f.write(digest)
                f.write(struct.pack("<I", 0))

            f.seek(0)
            maj, minor, patch = engine_version
            header = struct.pack(
                "<4sIIIIIQQ",
                PCK_MAGIC,
                PCK_VERSION,
                maj,
                minor,
                patch,
                PCK_FLAGS_REL_FILEBASE,
                PCK_FILE_BASE,
                dir_base,
            ) + (b"\x00" * 64)
            assert len(header) == 104
            f.write(header)

        sha = hashlib.sha256()
        total_size = 0
        with tmp_path.open("rb") as f:
            while True:
                buf = f.read(CHUNK_SIZE)
                if not buf:
                    break
                sha.update(buf)
                total_size += len(buf)
        os.replace(tmp_path, out_path)
        return total_size, sha.hexdigest()
    finally:
        tmp_path.unlink(missing_ok=True)


def read_pck_v4_index(pck_path: Path) -> list[tuple[str, int, int, str]]:
    """Read a PCK v4 index; returns ``[(rel_path, abs_offset, size, md5_hex), ...]``."""
    with pck_path.open("rb") as f:
        hdr = f.read(40)
        magic, ver, _maj, _min, _patch, flags, file_base, dir_base = struct.unpack(
            "<4sIIIIIQQ", hdr
        )
        if magic != PCK_MAGIC or ver != PCK_VERSION:
            raise ValueError(f"Unsupported PCK header: magic={magic!r} ver={ver}")
        f.seek(dir_base)
        count = struct.unpack("<I", f.read(4))[0]
        rows: list[tuple[str, int, int, str]] = []
        for _ in range(count):
            plen = struct.unpack("<I", f.read(4))[0]
            raw_path = f.read(plen)
            rel_path = raw_path.rstrip(b"\x00").decode("utf-8")
            ofs, size = struct.unpack("<QQ", f.read(16))
            md5 = f.read(16).hex()
            _eflags = struct.unpack("<I", f.read(4))[0]
            abs_ofs = (file_base + ofs) if (flags & PCK_FLAGS_REL_FILEBASE) else ofs
            rows.append((rel_path, abs_ofs, size, md5))
        return rows


def _gzip_deterministic(src_pck: Path, dst_gz: Path) -> tuple[int, str]:
    """Compress ``src_pck`` to deterministic gzip (mtime=0); returns ``(bytes, sha256)``."""
    tmp = dst_gz.with_suffix(dst_gz.suffix + ".tmp")
    try:
        with src_pck.open("rb") as fin, tmp.open("wb") as raw_out:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, compresslevel=6, mtime=0) as gz:
                while True:
                    buf = fin.read(CHUNK_SIZE)
                    if not buf:
                        break
                    gz.write(buf)
        sha = hashlib.sha256()
        total = 0
        with tmp.open("rb") as f:
            while True:
                buf = f.read(CHUNK_SIZE)
                if not buf:
                    break
                sha.update(buf)
                total += len(buf)
        os.replace(tmp, dst_gz)
        return total, sha.hexdigest()
    finally:
        tmp.unlink(missing_ok=True)


def _scan_dir(
    game_root: Path,
    directory: Path,
    predicate,
) -> list[SourceEntry]:
    if not directory.is_dir():
        return []
    entries: list[SourceEntry] = []
    for root_str, dirs, files in os.walk(directory):
        dirs.sort()
        files.sort()
        root_p = Path(root_str)
        for name in files:
            full = root_p / name
            if not predicate(full):
                continue
            rel = full.relative_to(game_root).as_posix()
            entries.append(SourceEntry(rel, full, full.stat().st_size))
    entries.sort(key=lambda e: e.rel_path)
    return entries


def _pacific_structure_zone_ids() -> tuple[str, ...]:
    reg_path = ROOT / "theatres" / "pacific-structures-regions.toml"
    if not reg_path.is_file():
        return ()
    data = tomllib.loads(reg_path.read_text(encoding="utf-8"))
    return tuple(str(r) for r in data.get("regions", ()))


def _scan_structure_dir(game_root: Path, sdir: Path) -> list[SourceEntry]:
    return _scan_dir(
        game_root,
        sdir,
        lambda p: (
            (p.parent.name == "structures" and p.name in {"manifest.json", "LICENSE-DATA.txt", "landmarks.json"})
            or (p.parent.name in {"cells", "blocks"} and p.suffix == ".bin")
        ),
    )


def _shard_entries(
    base_id: str,
    group: str,
    role: str,
    description: str,
    compress: str,
    entries: list[SourceEntry],
    max_pack_bytes: int,
) -> list[PackSpec]:
    if not entries:
        return []
    chunks: list[list[SourceEntry]] = []
    current: list[SourceEntry] = []
    cur_bytes = PCK_FILE_BASE + 16
    for entry in entries:
        est = _estimate_entry_pck_bytes(entry.rel_path, entry.size)
        if current and cur_bytes + est > max_pack_bytes:
            chunks.append(current)
            current = []
            cur_bytes = PCK_FILE_BASE + 16
        current.append(entry)
        cur_bytes += est
    if current:
        chunks.append(current)

    if len(chunks) == 1:
        return [PackSpec(base_id, group, role, description, compress, tuple(chunks[0]))]
    return [
        PackSpec(
            f"{base_id}-{idx:02d}",
            group,
            role,
            f"{description} (part {idx}/{len(chunks)})",
            compress,
            tuple(chunk),
        )
        for idx, chunk in enumerate(chunks, 1)
    ]


def _shard_grouped_units(
    base_id: str,
    group: str,
    role: str,
    description: str,
    compress: str,
    units: list[tuple[str, list[SourceEntry]]],
    max_pack_bytes: int,
) -> list[PackSpec]:
    """Pack logical units (e.g. structure regions or water packs) keeping each intact where possible."""
    chunks: list[list[SourceEntry]] = []
    current: list[SourceEntry] = []
    cur_bytes = PCK_FILE_BASE + 16

    for _unit_name, items in units:
        if not items:
            continue
        unit_est = sum(_estimate_entry_pck_bytes(e.rel_path, e.size) for e in items)
        if unit_est + PCK_FILE_BASE + 16 > max_pack_bytes:
            # Oversized single unit: flush current and split this unit cleanly by sorted file.
            if current:
                chunks.append(current)
                current = []
                cur_bytes = PCK_FILE_BASE + 16
            for entry in items:
                est = _estimate_entry_pck_bytes(entry.rel_path, entry.size)
                if current and cur_bytes + est > max_pack_bytes:
                    chunks.append(current)
                    current = []
                    cur_bytes = PCK_FILE_BASE + 16
                current.append(entry)
                cur_bytes += est
            continue
        if current and cur_bytes + unit_est > max_pack_bytes:
            chunks.append(current)
            current = []
            cur_bytes = PCK_FILE_BASE + 16
        current.extend(items)
        cur_bytes += unit_est

    if current:
        chunks.append(current)

    if not chunks:
        return []
    if len(chunks) == 1:
        return [PackSpec(base_id, group, role, description, compress, tuple(sorted(chunks[0], key=lambda e: e.rel_path)))]
    return [
        PackSpec(
            f"{base_id}-{idx:02d}",
            group,
            role,
            f"{description} (part {idx}/{len(chunks)})",
            compress,
            tuple(sorted(chunk, key=lambda e: e.rel_path)),
        )
        for idx, chunk in enumerate(chunks, 1)
    ]


def plan_packs(
    game_root: Path,
    max_pack_bytes: int = DEFAULT_MAX_PACK_BYTES,
    only_groups: set[str] | frozenset[str] | None = None,
) -> list[PackSpec]:
    """Discover all optional terrain layers and partition them into <= max_pack_bytes PCK specs."""
    terrain = game_root / "assets" / "terrain"
    packs: list[PackSpec] = []

    def want(group: str) -> bool:
        return only_groups is None or group in only_groups

    # 1. Continental & mountain heightmaps + metadata (sim)
    cont_height_units: list[tuple[str, list[SourceEntry]]] = []
    cont_visual_entries: list[SourceEntry] = []
    if want("continental-heights") or want("continental-ortho"):
        for name in CONTINENTAL_PATCH_DIRS:
            d = terrain / name
            if not d.is_dir():
                continue
            if want("continental-heights"):
                sim_files: list[SourceEntry] = []
                for fn in sorted(HEIGHT_SIM_NAMES):
                    p = d / fn
                    if p.is_file():
                        sim_files.append(SourceEntry(p.relative_to(game_root).as_posix(), p, p.stat().st_size))
                if sim_files:
                    cont_height_units.append((name, sim_files))
            if want("continental-ortho"):
                for fn in sorted(VISUAL_PATCH_NAMES):
                    p = d / fn
                    if p.is_file():
                        cont_visual_entries.append(SourceEntry(p.relative_to(game_root).as_posix(), p, p.stat().st_size))

    if want("continental-heights"):
        packs.extend(_shard_grouped_units(
            "world-continental-heights",
            "continental-heights",
            "sim",
            "Continental Europe, France NW & 17 mountain range heightmaps",
            "gzip",
            cont_height_units,
            max_pack_bytes,
        ))

    # 2. Europe 90m tiles (sim, gzip)
    if want("europe-90m"):
        e90_entries = _scan_dir(
            game_root,
            terrain / "europe-90m-tiles-1944",
            lambda p: p.name in {"catalog.json", "LICENSE-DATA.txt"} or p.suffix == ".r16",
        )
        packs.extend(_shard_entries(
            "world-europe-90m",
            "europe-90m",
            "sim",
            "Europe 90 m GLO-90 streamed height tiles",
            "gzip",
            e90_entries,
            max_pack_bytes,
        ))

    # 3. Europe 30m height tiles (sim, plain .pck — already .r16z compressed)
    if want("europe-30m-heights"):
        e30h_entries = _scan_dir(
            game_root,
            terrain / "europe-30m-tiles-1944",
            lambda p: (
                (p.parent.name == "europe-30m-tiles-1944" and p.name in {"catalog.json", "LICENSE-DATA.txt"})
                or (p.parent.name == "tiles" and p.suffix == ".r16z")
            ),
        )
        packs.extend(_shard_entries(
            "world-europe-30m-heights",
            "europe-30m-heights",
            "sim",
            "Europe 30 m GLO-30 streamed height tiles",
            "none",
            e30h_entries,
            max_pack_bytes,
        ))

    # 4. Geodetic heights (sim, plain .pck — h*/*.bin are already internally compressed)
    if want("geodetic-heights"):
        geo_h_entries = _scan_dir(
            game_root,
            terrain / "europe-geodetic-1944",
            lambda p: (
                (p.parent.name == "europe-geodetic-1944" and p.name in {"catalog.json", "LICENSE-DATA.txt"})
                or (p.parent.name.startswith("h") and p.suffix == ".bin")
            ),
        )
        packs.extend(_shard_entries(
            "world-geodetic-heights",
            "geodetic-heights",
            "sim",
            "WGS84 --globe geodetic elevation tiles (Europe & North Africa)",
            "none",
            geo_h_entries,
            max_pack_bytes,
        ))

    # 5. World structures for all non-Normandy Europe/North Africa regions (sim, plain .pck — already zlib .bin)
    pacific_struct_ids = set(_pacific_structure_zone_ids())
    if want("structures"):
        struct_units: list[tuple[str, list[SourceEntry]]] = []
        if terrain.is_dir():
            for region_dir in sorted(terrain.iterdir()):
                if (
                    not region_dir.is_dir()
                    or region_dir.name == "normandy-1944"
                    or region_dir.name in pacific_struct_ids
                ):
                    continue
                sdir = region_dir / "structures"
                if not sdir.is_dir():
                    continue
                items = _scan_structure_dir(game_root, sdir)
                if items:
                    struct_units.append((region_dir.name, items))
        packs.extend(_shard_grouped_units(
            "world-structures",
            "structures",
            "sim",
            "1944 OSM world structures, networks & landmarks (Europe & North Africa)",
            "none",
            struct_units,
            max_pack_bytes,
        ))

    # 5b. Pacific OSM world structures, networks & landmarks (sim, plain .pck — additive)
    if want("pacific-structures"):
        pac_struct_units: list[tuple[str, list[SourceEntry]]] = []
        for zone_id in _pacific_structure_zone_ids():
            sdir = terrain / zone_id / "structures"
            if not sdir.is_dir():
                continue
            items = _scan_structure_dir(game_root, sdir)
            if items:
                pac_struct_units.append((zone_id, items))
        packs.extend(_shard_grouped_units(
            "world-pacific-structures",
            "pacific-structures",
            "sim",
            "1941-42 OSM world structures, networks & landmarks (Pacific & Solomons)",
            "none",
            pac_struct_units,
            max_pack_bytes,
        ))

    # 6. Waterways (sim, gzip) + collect visual .quays for continental-ortho
    water_units: list[tuple[str, list[SourceEntry]]] = []
    quays_entries: list[SourceEntry] = []
    if (want("water") or want("continental-ortho")) and terrain.is_dir():
        for wdir in sorted(terrain.glob("water-*")):
            inner = wdir / "water"
            if not inner.is_dir():
                continue
            if want("water"):
                sim_items = _scan_dir(
                    game_root,
                    inner,
                    lambda p: p.name in {"manifest.json", "LICENSE-DATA.txt"} or p.suffix == ".water",
                )
                if sim_items:
                    water_units.append((wdir.name, sim_items))
            if want("continental-ortho"):
                quays_entries.extend(_scan_dir(game_root, inner, lambda p: p.suffix == ".quays"))
    if want("water"):
        packs.extend(_shard_grouped_units(
            "world-water",
            "water",
            "sim",
            "Continental bank-bounded waterways & coastlines",
            "gzip",
            water_units,
            max_pack_bytes,
        ))

    # 7. Solomon Islands geodetic heights (sim, plain .pck — h*/*.bin already compressed)
    # Note: assets/terrain/solomons-1942/{meta.json, LICENSE-DATA.txt} are committed and
    # shipped in Minimal base exports (tools/gen_export_presets.py), so omit them here.
    if want("solomons-heights"):
        sol_h_entries = _scan_dir(
            game_root,
            terrain / "solomons-geodetic-1942",
            lambda p: (
                (p.parent.name == "solomons-geodetic-1942" and p.name in {"catalog.json", "LICENSE-DATA.txt"})
                or (p.parent.name.startswith("h") and p.suffix == ".bin")
            ),
        )
        packs.extend(_shard_entries(
            "world-solomons-heights",
            "solomons-heights",
            "sim",
            "WGS84 --globe geodetic elevation tiles (Solomon Islands 1942)",
            "none",
            sol_h_entries,
            max_pack_bytes,
        ))

    # 7b. Wider Pacific sparse geodetic heights (sim, plain .pck — h*/*.bin already compressed)
    if want("pacific-heights"):
        pac_h_entries = _scan_dir(
            game_root,
            terrain / "pacific-geodetic-1942",
            lambda p: (
                (p.parent.name == "pacific-geodetic-1942" and p.name in {"catalog.json", "LICENSE-DATA.txt"})
                or (p.parent.name.startswith("h") and p.suffix == ".bin")
            ),
        )
        packs.extend(_shard_entries(
            "world-pacific-heights",
            "pacific-heights",
            "sim",
            "WGS84 universal-globe sparse geodetic elevation tiles (Pacific Theatre 1942: Singapore to Hawaii)",
            "none",
            pac_h_entries,
            max_pack_bytes,
        ))

    # 8. Visual continental orthos + landcover + airfield-ortho + water quays (visual, plain .pck)
    if want("continental-ortho"):
        airfield_ortho = _scan_dir(
            game_root,
            terrain / "airfield-ortho-1944",
            lambda p: p.name in {"manifest.json", "LICENSE-DATA.txt"} or p.name.endswith(".jpg.bin"),
        )
        visual_extras = sorted(
            cont_visual_entries + airfield_ortho + quays_entries,
            key=lambda e: e.rel_path,
        )
        packs.extend(_shard_entries(
            "world-continental-ortho",
            "continental-ortho",
            "visual",
            "Continental/mountain orthos, landcover, airfield orthos & canal quays",
            "none",
            visual_extras,
            max_pack_bytes,
        ))

    # 9. Europe 30m ortho tiles (visual, plain .pck)
    if want("europe-30m-ortho"):
        e30o_entries = _scan_dir(
            game_root,
            terrain / "europe-30m-tiles-1944" / "ortho",
            lambda p: p.name.endswith(".jpg.bin"),
        )
        packs.extend(_shard_entries(
            "world-europe-30m-ortho",
            "europe-30m-ortho",
            "visual",
            "Europe 30 m Sentinel-2 streamed ortho imagery",
            "none",
            e30o_entries,
            max_pack_bytes,
        ))

    # 10. Geodetic RGB imagery (visual, plain .pck)
    if want("geodetic-rgb"):
        geo_rgb_entries = _scan_dir(
            game_root,
            terrain / "europe-geodetic-1944",
            lambda p: p.parent.name.startswith("rgb") and p.suffix == ".bin",
        )
        packs.extend(_shard_entries(
            "world-geodetic-rgb",
            "geodetic-rgb",
            "visual",
            "WGS84 --globe geodetic base imagery",
            "none",
            geo_rgb_entries,
            max_pack_bytes,
        ))

    # 11. Geodetic detail imagery (visual, plain .pck)
    if want("geodetic-detail"):
        geo_det_entries = _scan_dir(
            game_root,
            terrain / "europe-geodetic-detail-1944",
            lambda p: (
                (p.parent.name == "europe-geodetic-detail-1944" and p.name in {"catalog.json", "LICENSE-DATA.txt"})
                or (p.parent.name == "rgb3600" and p.name.endswith(".jpg.bin"))
            ),
        )
        packs.extend(_shard_entries(
            "world-geodetic-detail",
            "geodetic-detail",
            "visual",
            "WGS84 --globe 0.5 deg Sentinel-2 detail imagery",
            "none",
            geo_det_entries,
            max_pack_bytes,
        ))

    # 12. Continental forests (visual, plain .pck — already .bin.gz)
    if want("forests"):
        forest_entries = _scan_dir(
            game_root,
            terrain / "europe-1944" / "forests",
            lambda p: (
                (p.parent.name == "forests" and (p.name == "manifest.json" or p.name.endswith(".png.bin")))
                or (p.parent.name == "tiles" and p.name.endswith(".bin.gz"))
            ),
        )
        packs.extend(_shard_entries(
            "world-forests",
            "forests",
            "visual",
            "Europe satellite-fused forest canopy & tiles (43 regions)",
            "none",
            forest_entries,
            max_pack_bytes,
        ))

    # 13. World-baked distant-LOD urban imagery (visual, plain .pck — already .jpg.bin)
    if want("baked-lod"):
        baked_entries = _scan_dir(
            game_root,
            terrain / "baked-lod-1944",
            lambda p: (
                (p.parent.name == "baked-lod-1944" and p.name in {"manifest.json", "LICENSE-DATA.txt"})
                or (p.parent.name == "tiles" and p.name.endswith(".jpg.bin"))
            ),
        )
        packs.extend(_shard_entries(
            "world-baked-lod",
            "baked-lod",
            "visual",
            "World-baked 8 km distant-LOD urban blocks (17,716 tiles)",
            "none",
            baked_entries,
            max_pack_bytes,
        ))

    # 14. Solomon Islands visual bundle: geodetic RGB + detail RGB + tropical forests (visual, plain .pck)
    if want("solomons-visual"):
        sol_rgb_entries = _scan_dir(
            game_root,
            terrain / "solomons-geodetic-1942",
            lambda p: p.parent.name.startswith("rgb") and p.suffix == ".bin",
        )
        sol_det_entries = _scan_dir(
            game_root,
            terrain / "solomons-geodetic-detail-1942",
            lambda p: (
                (p.parent.name == "solomons-geodetic-detail-1942" and p.name in {"catalog.json", "LICENSE-DATA.txt"})
                or (p.parent.name == "rgb3600" and p.name.endswith(".jpg.bin"))
            ),
        )
        sol_forest_entries = _scan_dir(
            game_root,
            terrain / "solomons-1942" / "forests",
            lambda p: (
                (
                    p.parent.name == "forests"
                    and (p.name in {"manifest.json", "LICENSE-DATA.txt"} or p.name.endswith(".png.bin"))
                )
                or (p.parent.name == "tiles" and p.name.endswith(".bin.gz"))
            ),
        )
        sol_visual_entries = sorted(
            sol_rgb_entries + sol_det_entries + sol_forest_entries,
            key=lambda e: e.rel_path,
        )
        packs.extend(_shard_entries(
            "world-solomons-visual",
            "solomons-visual",
            "visual",
            "Solomon Islands 1942 geodetic imagery, detail imagery & tropical forests",
            "none",
            sol_visual_entries,
            max_pack_bytes,
        ))

    # 15. Wider Pacific sparse visual bundle: geodetic RGB + 30 m detail RGB (visual, plain .pck)
    if want("pacific-visual"):
        pac_rgb_entries = _scan_dir(
            game_root,
            terrain / "pacific-geodetic-1942",
            lambda p: p.parent.name.startswith("rgb") and p.suffix == ".bin",
        )
        pac_det_entries = _scan_dir(
            game_root,
            terrain / "pacific-geodetic-detail-1942",
            lambda p: (
                (p.parent.name == "pacific-geodetic-detail-1942" and p.name in {"catalog.json", "LICENSE-DATA.txt"})
                or (p.parent.name == "rgb3600" and p.name.endswith(".jpg.bin"))
            ),
        )
        pac_forest_entries: list[SourceEntry] = []
        pac_zones_cfg = ROOT / "theatres" / "pacific-1942" / "forest_zones.json"
        if pac_zones_cfg.is_file():
            for z in json.loads(pac_zones_cfg.read_text(encoding="utf-8")).get("zones", []):
                z_dir = terrain / z["id"] / "forests"
                pac_forest_entries.extend(_scan_dir(
                    game_root,
                    z_dir,
                    lambda p: (
                        (
                            p.parent.name == "forests"
                            and (p.name in {"manifest.json", "LICENSE-DATA.txt"} or p.name.endswith(".png.bin"))
                        )
                        or (p.parent.name == "tiles" and p.name.endswith(".bin.gz"))
                    ),
                ))
        pac_visual_entries = sorted(
            pac_rgb_entries + pac_det_entries + pac_forest_entries,
            key=lambda e: e.rel_path,
        )
        packs.extend(_shard_entries(
            "world-pacific-visual",
            "pacific-visual",
            "visual",
            "Pacific Theatre 1942 geodetic imagery, 30 m Sentinel-2 detail imagery & tropical forests (Singapore to Hawaii)",
            "none",
            pac_visual_entries,
            max_pack_bytes,
        ))

    return packs


def _build_one_pack(
    spec: PackSpec,
    out_dir: Path,
    repo: str,
    tag: str,
    keep_raw_pck: bool,
) -> dict:
    t0 = time.monotonic()
    pck_name = f"{spec.pack_id}.pck"
    pck_path = out_dir / pck_name
    pck_bytes, pck_sha = write_pck_v4(pck_path, spec.entries)
    if pck_bytes >= GITHUB_ASSET_LIMIT_BYTES:
        raise RuntimeError(f"{pck_name} is {pck_bytes:,} B (>= 2 GiB GitHub limit)")

    if spec.compress == "gzip":
        asset_name = f"{pck_name}.gz"
        gz_path = out_dir / asset_name
        dl_bytes, dl_sha = _gzip_deterministic(pck_path, gz_path)
        if not keep_raw_pck:
            pck_path.unlink()
    elif spec.compress == "none":
        asset_name = pck_name
        dl_bytes, dl_sha = pck_bytes, pck_sha
    else:
        raise ValueError(f"Unsupported compression: {spec.compress}")

    if dl_bytes >= GITHUB_ASSET_LIMIT_BYTES:
        raise RuntimeError(f"{asset_name} is {dl_bytes:,} B (>= 2 GiB GitHub limit)")

    elapsed = time.monotonic() - t0
    print(
        f"  built {asset_name:44s} role={spec.role:6s} files={len(spec.entries):7,d} "
        f"pck={pck_bytes / 2**20:7.1f} MiB dl={dl_bytes / 2**20:7.1f} MiB ({elapsed:.1f}s)",
        flush=True,
    )
    return {
        "id": spec.pack_id,
        "group": spec.group,
        "role": spec.role,
        "description": spec.description,
        "pckFile": pck_name,
        "pckBytes": pck_bytes,
        "pckSha256": pck_sha,
        "asset": asset_name,
        "compression": spec.compress,
        "downloadBytes": dl_bytes,
        "downloadSha256": dl_sha,
        "files": len(spec.entries),
        "tag": tag,
        "url": f"https://github.com/{repo}/releases/download/{tag}/{asset_name}",
    }


def _apply_previous_reuse(
    built_packs: list[dict],
    previous_manifest: dict | None,
) -> tuple[list[dict], list[dict]]:
    if not previous_manifest:
        return built_packs, list(built_packs)

    prev_by_asset = {
        p["asset"]: p for p in previous_manifest.get("packs", []) if "asset" in p
    }
    final_packs: list[dict] = []
    to_upload: list[dict] = []
    for pack in built_packs:
        prev = prev_by_asset.get(pack["asset"])
        if (
            prev is not None
            and prev.get("pckSha256") == pack["pckSha256"]
            and prev.get("downloadSha256") == pack["downloadSha256"]
            and prev.get("downloadBytes") == pack["downloadBytes"]
            and prev.get("tag")
            and prev.get("url")
        ):
            reused = dict(pack, tag=prev["tag"], url=prev["url"])
            final_packs.append(reused)
        else:
            final_packs.append(pack)
            to_upload.append(pack)
    return final_packs, to_upload


def _merge_additive_groups(
    built_packs: list[dict],
    previous_manifest: dict,
    only_groups: set[str] | frozenset[str],
) -> tuple[list[dict], list[dict]]:
    """Preserve all non-selected groups verbatim from ``previous_manifest`` and merge built groups deterministically."""
    kept_packs = [
        dict(p)
        for p in previous_manifest.get("packs", [])
        if p.get("group") not in only_groups
    ]
    resolved_built, to_upload = _apply_previous_reuse(built_packs, previous_manifest)

    group_rank = {g: idx for idx, g in enumerate(GROUP_ORDER)}
    combined: list[tuple[tuple[int, int], dict]] = []
    for idx, pack in enumerate(kept_packs):
        rank = group_rank.get(pack.get("group", ""), len(GROUP_ORDER))
        combined.append(((rank, idx), pack))
    offset = len(kept_packs)
    for idx, pack in enumerate(resolved_built):
        rank = group_rank.get(pack.get("group", ""), len(GROUP_ORDER))
        combined.append(((rank, offset + idx), pack))

    combined.sort(key=lambda item: item[0])
    final_packs = [pack for _key, pack in combined]

    seen_ids: set[str] = set()
    seen_assets: set[str] = set()
    for pack in final_packs:
        pid = pack["id"]
        asset = pack["asset"]
        if pid in seen_ids:
            raise RuntimeError(f"Duplicate pack id after additive merge: {pid}")
        if asset in seen_assets:
            raise RuntimeError(f"Duplicate pack asset after additive merge: {asset}")
        seen_ids.add(pid)
        seen_assets.add(asset)

    return final_packs, to_upload


def verify_no_overlap(packs: list[PackSpec]) -> int:
    seen: dict[str, str] = {}
    for spec in packs:
        for entry in spec.entries:
            if entry.rel_path in seen:
                raise RuntimeError(
                    f"Duplicate file {entry.rel_path} in both {seen[entry.rel_path]} and {spec.pack_id}"
                )
            seen[entry.rel_path] = spec.pack_id
    return len(seen)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-root", type=Path, default=ROOT / "game")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--repo", default="popicka70/iron-skies")
    parser.add_argument("--tag", required=True, help="Release tag, e.g. world-pck-2026.12.19")
    parser.add_argument("--previous", type=Path, default=None, help="Previous world-packs.json for pack reuse")
    parser.add_argument(
        "--only-groups",
        default=None,
        help="Comma-separated pack group names to build additively (requires --previous); other groups stay verbatim",
    )
    parser.add_argument("--jobs", type=int, default=min(6, os.cpu_count() or 4))
    parser.add_argument("--max-pack-bytes", type=int, default=DEFAULT_MAX_PACK_BYTES)
    parser.add_argument("--keep-raw-pck", action="store_true", help="Keep uncompressed .pck alongside .pck.gz")
    parser.add_argument("--dry-run", action="store_true", help="Print pack plan and exit without writing")
    args = parser.parse_args(argv)

    only_groups: set[str] | None = None
    if args.only_groups is not None:
        parsed_groups = [g.strip() for g in args.only_groups.split(",") if g.strip()]
        if not parsed_groups:
            parser.error("--only-groups must specify at least one group name")
        if args.previous is None or not args.previous.is_file():
            parser.error("--only-groups requires an existing --previous world-packs.json")
        unknown_groups = sorted(set(parsed_groups) - set(GROUP_ORDER))
        if unknown_groups:
            parser.error(
                f"--only-groups contains unknown group(s): {', '.join(unknown_groups)} "
                f"(known: {', '.join(GROUP_ORDER)})"
            )
        only_groups = set(parsed_groups)

    prev_manifest = (
        json.loads(args.previous.read_text(encoding="utf-8"))
        if (args.previous and args.previous.is_file())
        else None
    )

    t_start = time.monotonic()
    specs = plan_packs(args.game_root, max_pack_bytes=args.max_pack_bytes, only_groups=only_groups)
    if only_groups is not None:
        missing_groups = sorted(only_groups - {s.group for s in specs})
        if missing_groups:
            print(
                f"error: no source files found for requested --only-groups: {', '.join(missing_groups)}",
                file=sys.stderr,
            )
            return 2

    total_files = verify_no_overlap(specs)
    raw_total = sum(sum(e.size for e in s.entries) for s in specs)
    sim_total = sum(sum(e.size for e in s.entries) for s in specs if s.role == "sim")

    kept_count = (
        sum(1 for p in prev_manifest.get("packs", []) if p.get("group") not in only_groups)
        if (only_groups is not None and prev_manifest is not None)
        else 0
    )
    suffix = f" (+ {kept_count} pack(s) preserved verbatim from {args.previous})" if only_groups else ""
    print(
        f"Planned {len(specs)} modular PCK pack(s): {total_files:,} files, "
        f"{raw_total / 2**30:.2f} GiB raw ({sim_total / 2**30:.2f} GiB sim / "
        f"{(raw_total - sim_total) / 2**30:.2f} GiB visual){suffix}"
    )
    for spec in specs:
        sz = sum(e.size for e in spec.entries)
        print(
            f"  {spec.pack_id:34s} role={spec.role:6s} comp={spec.compress:4s} "
            f"files={len(spec.entries):7,d} raw={sz / 2**20:7.1f} MiB"
        )

    if args.dry_run:
        return 0

    out_dir = args.out or (Path.home() / ".cache" / "iron-skies" / "world-pck" / args.tag)
    out_dir.mkdir(parents=True, exist_ok=True)

    built_by_id: dict[str, dict] = {}
    print(f"\nBuilding {len(specs)} pack(s) into {out_dir} with {args.jobs} worker(s)...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        future_map = {
            pool.submit(_build_one_pack, spec, out_dir, args.repo, args.tag, args.keep_raw_pck): spec.pack_id
            for spec in specs
        }
        for fut in concurrent.futures.as_completed(future_map):
            rec = fut.result()
            built_by_id[rec["id"]] = rec

    ordered_packs = [built_by_id[s.pack_id] for s in specs]
    if only_groups is not None:
        assert prev_manifest is not None
        final_packs, to_upload = _merge_additive_groups(ordered_packs, prev_manifest, only_groups)
    else:
        final_packs, to_upload = _apply_previous_reuse(ordered_packs, prev_manifest)

    manifest = {
        "version": 1,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "engine": ".".join(str(v) for v in ENGINE_VERSION),
        "pckFormat": PCK_VERSION,
        "release": {
            "repo": args.repo,
            "tag": args.tag,
        },
        "profiles": {
            "full": {
                "description": "Full Europe, North Africa & Solomon Islands desktop client (all sim + visual packs)",
                "roles": ["sim", "visual"],
            },
            "server": {
                "description": "Dedicated server (heights, structures, waterways, geodetic heights)",
                "roles": ["sim"],
            },
        },
        "packs": final_packs,
    }

    manifest_path = out_dir / "world-packs.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    sha_lines = [f"{p['downloadSha256']}  {p['asset']}" for p in final_packs]
    sha_path = out_dir / "SHA256SUMS"
    sha_path.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    upload_assets = {p["asset"] for p in to_upload}
    upload_plan = {
        "tag": args.tag,
        "repo": args.repo,
        "upload": [{"asset": p["asset"], "bytes": p["downloadBytes"], "sha256": p["downloadSha256"]} for p in to_upload],
        "reused": [{"asset": p["asset"], "tag": p["tag"], "bytes": p["downloadBytes"]} for p in final_packs if p["asset"] not in upload_assets],
        "uploadBytes": sum(p["downloadBytes"] for p in to_upload),
        "reusedBytes": sum(p["downloadBytes"] for p in final_packs if p["asset"] not in upload_assets),
        "totalPckBytes": sum(p["pckBytes"] for p in final_packs),
        "totalDownloadBytes": sum(p["downloadBytes"] for p in final_packs),
    }
    (out_dir / "upload-plan.json").write_text(json.dumps(upload_plan, indent=2) + "\n", encoding="utf-8")

    elapsed = time.monotonic() - t_start
    print(
        f"\nDone in {elapsed:.1f}s: {len(final_packs)} packs, "
        f"{upload_plan['totalPckBytes'] / 2**30:.2f} GiB installed, "
        f"{upload_plan['totalDownloadBytes'] / 2**30:.2f} GiB download "
        f"({len(to_upload)} to upload / {upload_plan['uploadBytes'] / 2**30:.2f} GiB)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
