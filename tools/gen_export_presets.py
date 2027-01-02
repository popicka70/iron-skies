#!/usr/bin/env python3
"""Generate all export presets in game/export_presets.cfg.

Presets:
  0: Linux                (full installed terrain, structures, forests, water, geodetic)
  1: Windows              (same content with sidecar iron-skies.pck)
  2: Linux Server         (dedicated server; omits visual-only ortho/forests/quays)
  3: Linux Minimal        (Normandy sample + Normandy structures/forests/OSM only)
  4: Windows Minimal      (same minimal content with sidecar iron-skies.pck)
  5: Linux Server Minimal (dedicated server minimal; mounts modular world .pck packs)

Run after adding a theatre directory under ``theatres/`` or changing preset
rules:

    python3 tools/gen_export_presets.py
    python3 tools/gen_export_presets.py --check
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "game" / "export_presets.cfg"
THEATRES = ROOT / "theatres"

MOUNTAIN_PATCHES = (
    "alps-1944",
    "pyrenees-1944",
    "scandes-south-1944",
    "scandes-north-1944",
    "carpathians-west-1944",
    "carpathians-east-1944",
    "apennines-north-1944",
    "apennines-south-1944",
    "dinarides-1944",
    "pindus-1944",
    "iberia-central-1944",
    "cantabrian-1944",
    "sierra-nevada-1944",
    "massif-central-1944",
    "uk-highlands-1944",
    "wales-lake-district-1944",
    "iceland-1944",
)

# Plain data files read via FileAccess / DirAccess that are not Godot-native
# imported resources (plus explicit .json runtime catalogs so every preset is
# self-documenting and future-proof against export_filter changes).
COMMON_DATA_INCLUDE = (
    "assets/ai/formations.json",
    "assets/ai/policies/*.ispn",
    "assets/ai/policies/LICENSE",
    "assets/airfields/airfields.json",
    "assets/clutter/*.png",
    "assets/clutter/LICENSE",
    "assets/combat/*.json",
    "assets/forest/species.json",
    "assets/forest/textures/*.png",
    "assets/geodesy/egm2008-europe.gz",
    "assets/geodesy/egm2008-global.gz",
    "assets/geodesy/egm2008-solomons.gz",
    "assets/geodesy/etopo1-global-coarse.gz",
    "assets/terrain/earth-globe/meta.json",
    "assets/terrain/solomons-1942/meta.json",
    "assets/terrain/solomons-1942/LICENSE-DATA.txt",
    "assets/liveries/*.json",
    "assets/liveries/LICENSE",
    "assets/locale/*.json",
    "assets/missions/*.json",
    "assets/online_operations/*.json",
    "assets/starts/start_locations.json",
    "assets/starts/start_locations_landmarks.json",
    "assets/starts/nav_gazetteer.json",
    "assets/stores/stores.json",
    "assets/structures/dams.json",
    "assets/structures/destruction.json",
    "assets/structures/hazard_properties.json",
    "assets/structures/kits/*.json",
    "assets/structures/palettes/*.json",
    "assets/structures/strategic_facilities.json",
    "assets/terrain/cliffs/coastal_cliffs.json",
    "assets/terrain/cliffs/LICENSE",
    "assets/terrain/rock/mountain_lithology.json",
    "assets/terrain/rock/LICENSE",
    "assets/traffic/*.json",
    "assets/traffic/maritime_ports.json",
    "assets/traffic/*.isrd",
    "assets/traffic/*.isrn",
    "assets/vehicles/*.json",
    "assets/vehicles/ground/*.glb",
    "assets/vehicles/ground/LICENSE",
    "assets/vehicles/trains/*.glb",
    "assets/vehicles/trains/LICENSE",
    "assets/vehicles/vessels/*.glb",
    "assets/vehicles/vessels/LICENSE",
    "assets/vfx/explosions/LICENSE",
    "assets/water/europe-rivers.json",
    "assets/water/polder-mask.json",
    "assets/water/LICENSE",
    "assets/weapons/ammunition.json",
    "assets/weather/*.json",
    "assets/weather/catalog/*.json",
    "assets/weather/catalog/*.gz",
    "assets/weather/climate/*.json",
    "assets/weather/presets/*.json",
    "assets/weather/presets/monthly/*.json",
    "assets/weather/situations/*.json",
    "assets/aircraft/*/aircraft.json",
    "assets/aircraft/*/aero.csv",
    "assets/aircraft/*/bombing.json",
    "assets/aircraft/*/damage.json",
    "assets/aircraft/*/gear.json",
    "assets/aircraft/*/loadouts.json",
    "assets/aircraft/*/gunners.json",
    "assets/aircraft/*/livery.json",
    "assets/aircraft/*/camo/LICENSE",
)

NORMANDY_INCLUDE = (
    "assets/terrain/normandy-1944/heightmap.r16",
    "assets/terrain/normandy-1944/meta.json",
    "assets/terrain/normandy-1944/ortho.jpg.bin",
    "assets/terrain/normandy-1944/landcover.png.bin",
    "assets/terrain/normandy-1944/osm.json",
    "assets/terrain/normandy-1944/LICENSE-DATA.txt",
    "assets/terrain/normandy-1944/structures/manifest.json",
    "assets/terrain/normandy-1944/structures/LICENSE-DATA.txt",
    "assets/terrain/normandy-1944/structures/landmarks.json",
    "assets/terrain/normandy-1944/structures/cells/*.bin",
    "assets/terrain/normandy-1944/structures/blocks/*.bin",
    "assets/terrain/normandy-1944/forests/manifest.json",
    "assets/terrain/normandy-1944/forests/canopy*.png.bin",
    "assets/terrain/normandy-1944/forests/tiles/*.bin.gz",
    "assets/terrain/normandy-1944/osm/manifest.json",
    "assets/terrain/normandy-1944/osm/tile_*.json",
)


def _patch_entries(patch_id: str) -> tuple[str, ...]:
    base = f"assets/terrain/{patch_id}"
    return (
        f"{base}/heightmap.r16",
        f"{base}/meta.json",
        f"{base}/ortho.jpg.bin",
        f"{base}/landcover.png.bin",
        f"{base}/LICENSE-DATA.txt",
    )


def build_full_include() -> str:
    entries: list[str] = list(COMMON_DATA_INCLUDE) + list(NORMANDY_INCLUDE)
    entries.extend((
        "assets/terrain/france-northwest-1944/heightmap.r16",
        "assets/terrain/france-northwest-1944/meta.json",
        "assets/terrain/france-northwest-1944/ortho.jpg.bin",
        "assets/terrain/france-northwest-1944/landcover.png.bin",
        "assets/terrain/france-northwest-1944/osm.json",
        "assets/terrain/france-northwest-1944/LICENSE-DATA.txt",
        "assets/terrain/europe-1944/heightmap.r16",
        "assets/terrain/europe-1944/meta.json",
        "assets/terrain/europe-1944/ortho.jpg.bin",
        "assets/terrain/europe-1944/landcover.png.bin",
        "assets/terrain/europe-1944/LICENSE-DATA.txt",
    ))
    for patch in MOUNTAIN_PATCHES:
        entries.extend(_patch_entries(patch))
    entries.extend((
        "assets/terrain/europe-500m-1944/heightmap.r16",
        "assets/terrain/europe-500m-1944/meta.json",
        "assets/terrain/europe-500m-1944/ortho.jpg.bin",
        "assets/terrain/europe-500m-1944/landcover.png.bin",
        "assets/terrain/europe-500m-1944/LICENSE-DATA.txt",
        "assets/terrain/europe-250m-1944/heightmap.r16",
        "assets/terrain/europe-250m-1944/meta.json",
        "assets/terrain/europe-250m-1944/LICENSE-DATA.txt",
        "assets/terrain/europe-90m-tiles-1944/catalog.json",
        "assets/terrain/europe-90m-tiles-1944/LICENSE-DATA.txt",
        "assets/terrain/europe-90m-tiles-1944/tiles/*.r16",
        "assets/terrain/europe-30m-tiles-1944/catalog.json",
        "assets/terrain/europe-30m-tiles-1944/LICENSE-DATA.txt",
        "assets/terrain/europe-30m-tiles-1944/tiles/*.r16z",
        "assets/terrain/europe-30m-tiles-1944/ortho/*.jpg.bin",
        # Installed optional world-structures, forests, waterways, and geodetic packs
        "assets/terrain/*/structures/manifest.json",
        "assets/terrain/*/structures/LICENSE-DATA.txt",
        "assets/terrain/*/structures/landmarks.json",
        "assets/terrain/*/structures/cells/*.bin",
        "assets/terrain/*/structures/blocks/*.bin",
        "assets/terrain/*/traffic/*.isrd",
        "assets/terrain/*/traffic/*.isrn",
        "assets/terrain/*/forests/manifest.json",
        "assets/terrain/*/forests/canopy*.png.bin",
        "assets/terrain/*/forests/tiles/*.bin.gz",
        "assets/terrain/water-*/water/manifest.json",
        "assets/terrain/water-*/water/LICENSE-DATA.txt",
        "assets/terrain/water-*/water/*.water",
        "assets/terrain/water-*/water/*.quays",
        "assets/terrain/europe-geodetic-1944/catalog.json",
        "assets/terrain/europe-geodetic-1944/LICENSE-DATA.txt",
        "assets/terrain/europe-geodetic-1944/h*/*.bin",
        "assets/terrain/europe-geodetic-1944/rgb*/*.bin",
        "assets/terrain/europe-geodetic-detail-1944/catalog.json",
        "assets/terrain/europe-geodetic-detail-1944/LICENSE-DATA.txt",
        "assets/terrain/europe-geodetic-detail-1944/rgb3600/*.jpg.bin",
        "assets/terrain/solomons-geodetic-1942/catalog.json",
        "assets/terrain/solomons-geodetic-1942/LICENSE-DATA.txt",
        "assets/terrain/solomons-geodetic-1942/h*/*.bin",
        "assets/terrain/solomons-geodetic-1942/rgb*/*.bin",
        "assets/terrain/solomons-geodetic-detail-1942/catalog.json",
        "assets/terrain/solomons-geodetic-detail-1942/LICENSE-DATA.txt",
        "assets/terrain/solomons-geodetic-detail-1942/rgb3600/*.jpg.bin",
        "assets/terrain/pacific-geodetic-1942/catalog.json",
        "assets/terrain/pacific-geodetic-1942/LICENSE-DATA.txt",
        "assets/terrain/pacific-geodetic-1942/h*/*.bin",
        "assets/terrain/pacific-geodetic-1942/rgb*/*.bin",
        "assets/terrain/pacific-geodetic-detail-1942/catalog.json",
        "assets/terrain/pacific-geodetic-detail-1942/LICENSE-DATA.txt",
        "assets/terrain/pacific-geodetic-detail-1942/rgb3600/*.jpg.bin",
        "assets/terrain/airfield-ortho-1944/manifest.json",
        "assets/terrain/airfield-ortho-1944/LICENSE-DATA.txt",
        "assets/terrain/airfield-ortho-1944/*.jpg.bin",
        "assets/terrain/baked-lod-1944/manifest.json",
        "assets/terrain/baked-lod-1944/LICENSE-DATA.txt",
        "assets/terrain/baked-lod-1944/tiles/*.jpg.bin",
    ))
    return ",".join(dict.fromkeys(entries))


def build_minimal_include() -> str:
    return ",".join(COMMON_DATA_INCLUDE + NORMANDY_INCLUDE)


# The painted masters the Blender builders write next to each model. The game uses the copies that Godot
# extracts from the GLB; without this every package carries about 300 MB nobody reads (spec 0114). The two
# canopy reflection textures in the same folders are used, so do not exclude the whole folder.
AIRCRAFT_MASTERS = (
    "assets/aircraft/*/model/textures/*_paint_albedo.png",
    "assets/aircraft/*/model/textures/*_camo_*.png",
)


def build_minimal_exclude(theatres_dir: Path = THEATRES) -> str:
    """Exclude every optional terrain/region bundle except normandy-1944 and rock.

    Godot's ``export_filter="all_resources"`` otherwise packs imported textures
    and ``manifest.json``/``catalog.json`` files from local optional terrain
    bundles even when their binary tiles are not in ``include_filter``.
    """
    patterns = [
        "tests/*",
        *AIRCRAFT_MASTERS,
        "assets/terrain/airfield-ortho-1944/*",
        "assets/terrain/baked-lod-1944/*",
        "assets/terrain/europe-*/*",
        "assets/terrain/earth-globe/forests/*",
        "assets/terrain/earth-globe/structures/*",
        "assets/terrain/solomons-1942/forests/*",
        "assets/terrain/solomons-1942/structures/*",
        "assets/terrain/solomons-geodetic-*/*",
        "assets/terrain/pacific-geodetic-*/*",
        "assets/terrain/water-*/*",
        "assets/terrain/normandy-1944/ortho.jpg",
        "assets/terrain/normandy-1944/landcover.png",
    ]
    if theatres_dir.is_dir():
        for path in sorted(theatres_dir.iterdir()):
            if not path.is_dir():
                continue
            name = path.name
            if name in {"normandy-1944", "solomons-1942", "earth-globe"} or name.startswith("europe-"):
                continue
            patterns.append(f"assets/terrain/{name}/*")
    return ",".join(dict.fromkeys(patterns))


# Terrain ortho & landcover are decoded from raw .jpg.bin / .png.bin via FileAccess;
# excluding the raw .jpg/.png siblings drops ~6.3 GiB of unused Godot .ctex duplicates.
FULL_EXCLUDE = ",".join((
    "tests/*",
    *AIRCRAFT_MASTERS,
    "assets/terrain/europe-30m-tiles-1944/ortho/*.jpg",
    "assets/terrain/*/ortho.jpg",
    "assets/terrain/*/landcover.png",
))

SERVER_EXCLUDE = ",".join((
    "tests/*",
    "assets/terrain/*/forests/*",
    "assets/terrain/europe-30m-tiles-1944/ortho/*",
    "assets/terrain/europe-geodetic-1944/rgb*/*",
    "assets/terrain/europe-geodetic-detail-1944/*",
    "assets/terrain/solomons-geodetic-1942/rgb*/*",
    "assets/terrain/solomons-geodetic-detail-1942/*",
    "assets/terrain/pacific-geodetic-1942/rgb*/*",
    "assets/terrain/pacific-geodetic-detail-1942/*",
    "assets/terrain/water-*/water/*.quays",
    "assets/terrain/airfield-ortho-1944/*",
    "assets/terrain/baked-lod-1944/*",
    "assets/terrain/*/ortho.jpg*",
    "assets/terrain/*/landcover.png*",
    "assets/aircraft/*/model/*",
    "assets/aircraft/*/camo/*",
    "assets/liveries/markings/*",
    "assets/landmarks/*",
    "assets/airfields/models/*",
    "assets/audio/*",
    "assets/vfx/*",
))


def build_minimal_server_exclude(theatres_dir: Path = THEATRES) -> str:
    """Exclude both visual-only assets and non-Normandy optional terrain bundles."""
    combined = SERVER_EXCLUDE.split(",") + build_minimal_exclude(theatres_dir).split(",")
    return ",".join(dict.fromkeys(p for p in combined if p))


def split_presets(text: str) -> tuple[str, dict[int, str]]:
    parts = re.split(r"(?=\[preset\.\d+\])", text)
    header = parts[0]
    blocks: dict[int, str] = {}
    for part in parts[1:]:
        match = re.match(r"\[preset\.(\d+)\]", part)
        if match:
            blocks[int(match.group(1))] = part
    return header, blocks


def set_filters(block: str, include_filter: str, exclude_filter: str) -> str:
    block = re.sub(
        r'^include_filter=".*"$',
        lambda _: f'include_filter="{include_filter}"',
        block,
        flags=re.MULTILINE,
    )
    block = re.sub(
        r'^exclude_filter=".*"$',
        lambda _: f'exclude_filter="{exclude_filter}"',
        block,
        flags=re.MULTILINE,
    )
    return block


def clone(
    block: str,
    source: int,
    number: int,
    name: str,
    path: str,
    include_filter: str,
    exclude_filter: str,
) -> str:
    block = block.replace(f"[preset.{source}]", f"[preset.{number}]")
    block = block.replace(
        f"[preset.{source}.options]", f"[preset.{number}.options]")
    block = re.sub(r'^name=".*"$', f'name="{name}"', block, flags=re.MULTILINE)
    block = re.sub(
        r'^export_path=".*"$', f'export_path="{path}"', block,
        flags=re.MULTILINE)
    return set_filters(block, include_filter, exclude_filter)


def render_config(existing_text: str, theatres_dir: Path = THEATRES) -> str:
    header, blocks = split_presets(existing_text)
    if 0 not in blocks or 1 not in blocks or 2 not in blocks:
        raise SystemExit("full Linux/Windows/Server presets (0, 1, 2) not found")

    full_include = build_full_include()
    minimal_include = build_minimal_include()
    minimal_exclude = build_minimal_exclude(theatres_dir)
    minimal_server_exclude = build_minimal_server_exclude(theatres_dir)

    blocks[0] = set_filters(blocks[0], full_include, FULL_EXCLUDE)
    blocks[1] = set_filters(blocks[1], full_include, FULL_EXCLUDE)
    blocks[2] = set_filters(blocks[2], full_include, SERVER_EXCLUDE)
    blocks[3] = clone(
        blocks[0], 0, 3, "Linux Minimal",
        "build/minimal/linux/iron-skies.x86_64",
        minimal_include, minimal_exclude,
    )
    blocks[4] = clone(
        blocks[1], 1, 4, "Windows Minimal",
        "build/minimal/windows/iron-skies.exe",
        minimal_include, minimal_exclude,
    )
    blocks[5] = clone(
        blocks[2], 2, 5, "Linux Server Minimal",
        "build/minimal/server/iron-skies-server.x86_64",
        minimal_include, minimal_server_exclude,
    )
    output = header + "".join(blocks[number] for number in sorted(blocks))
    return output.rstrip("\n") + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify game/export_presets.cfg matches the generator without writing",
    )
    args = parser.parse_args(argv)

    existing = CONFIG.read_text(encoding="utf-8")
    rendered = render_config(existing)
    if args.check:
        if existing != rendered:
            print(
                f"{CONFIG} is out of date; run python3 tools/gen_export_presets.py",
                file=sys.stderr,
            )
            return 1
        print(f"{CONFIG} is up to date")
        return 0

    CONFIG.write_text(rendered, encoding="utf-8")
    print(f"Wrote {CONFIG} (presets 0-5)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
