#!/usr/bin/env python3
"""Generate the procedural forest textures (spec 0017).

The near tree meshes (game/scripts/World/ForestAssets.cs) use one alpha-tested
leaf-card atlas; the mid cross billboards use a two-view impostor atlas baked
from the same species parameters. Both are drawn here, deterministically, from
``game/assets/forest/species.json``. No third-party image is used.

    python3 tools/textures/gen_forest_textures.py
    python3 tools/textures/gen_forest_textures.py --preview out.png

Outputs (CC BY 4.0, in-house procedural):
    game/assets/forest/textures/leaf_atlas.png       1024x1024 RGBA, 4x4 cells
    game/assets/forest/textures/impostor_atlas.png   1536x1024 RGBA, 6x2 cells
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
ASSET = ROOT / "game" / "assets" / "forest"
SPECIES_PATH = ASSET / "species.json"

# Leaf atlas cells: 0-3 broadleaf, 4-7 needle, 8-11 birch. Cell 12-15 spare.
ATLAS_CELL = 256
IMPOSTOR_CELL_W, IMPOSTOR_CELL_H = 256, 512


def leaf_cell(draw: ImageDraw.ImageDraw, x: int, y: int, kind: str,
              palette: tuple[int, int, int], seed: int) -> None:
    rng = random.Random(seed)
    size = ATLAS_CELL
    if kind == "broadleaf":
        for _ in range(78):
            cx = x + rng.uniform(28, size - 28)
            cy = y + rng.uniform(28, size - 28)
            rx = rng.uniform(12, 26)
            ry = rx * rng.uniform(0.55, 0.9)
            shade = rng.uniform(0.82, 1.12)
            colour = tuple(min(255, int(c * shade)) for c in palette) + (rng.randint(210, 255),)
            draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=colour)
        # A darker centre vein network to read at 2 km.
        for _ in range(10):
            cx = x + rng.uniform(40, size - 40)
            cy = y + rng.uniform(40, size - 40)
            draw.line((cx, cy, cx + rng.uniform(-30, 30), cy + rng.uniform(-24, 24)),
                      fill=(*[int(c * 0.55) for c in palette], 170),
                      width=rng.randint(2, 4))
    elif kind == "needle":
        for _ in range(520):
            cx = x + rng.uniform(18, size - 18)
            cy = y + rng.uniform(18, size - 18)
            length = rng.uniform(14, 32)
            angle = rng.uniform(0, math.tau)
            shade = rng.uniform(0.72, 1.05)
            colour = tuple(min(255, int(c * shade)) for c in palette) + (rng.randint(200, 245),)
            draw.line((cx, cy, cx + math.cos(angle) * length,
                       cy + math.sin(angle) * length), fill=colour,
                      width=rng.randint(2, 3))
    else:  # birch: small light leaves on thin twigs
        for _ in range(150):
            cx = x + rng.uniform(20, size - 20)
            cy = y + rng.uniform(20, size - 20)
            draw.line((cx, cy, cx + rng.uniform(-18, 18), cy + rng.uniform(-18, 18)),
                      fill=(90, 74, 52, 150), width=1)
        for _ in range(110):
            cx = x + rng.uniform(24, size - 24)
            cy = y + rng.uniform(24, size - 24)
            rx = rng.uniform(8, 15)
            shade = rng.uniform(0.85, 1.1)
            colour = tuple(min(255, int(c * shade)) for c in palette) + (rng.randint(200, 250),)
            draw.ellipse((cx - rx, cy - rx * 0.7, cx + rx, cy + rx * 0.7), fill=colour)


def build_leaf_atlas(species: list[dict]) -> Image.Image:
    image = Image.new("RGBA", (ATLAS_CELL * 4, ATLAS_CELL * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    palettes = {
        "broadleaf": [(64, 110, 42), (84, 126, 48), (48, 92, 36), (104, 138, 58)],
        "needle": [(38, 76, 44), (52, 94, 52), (30, 62, 38), (62, 104, 58)],
        "birch": [(126, 158, 70), (148, 172, 82), (108, 146, 62), (166, 184, 92)],
    }
    cells = species and [s["leaf"] for s in species] or ["broadleaf"]
    cell_index = 0
    for row in range(4):
        for column in range(4):
            if cell_index < 12:
                kind = ["broadleaf"] * 4 + ["needle"] * 4 + ["birch"] * 4
                palette = palettes[kind[cell_index]][cell_index % 4]
                leaf_kind = kind[cell_index]
            else:
                kind = cells[(cell_index) % len(cells)]
                palette = palettes[kind][0]
                leaf_kind = kind
            leaf_cell(draw, column * ATLAS_CELL, row * ATLAS_CELL,
                      leaf_kind, palette, seed=1700 + cell_index)
            cell_index += 1
    # Soften the alpha edge by a pixel and force a transparent border.
    alpha = image.getchannel("A").filter(ImageFilter.GaussianBlur(0.7))
    image.putalpha(alpha)
    return image


def build_impostor_atlas(species: list[dict]) -> Image.Image:
    """A front and a side projection of each species' crown/trunk mass."""
    width = IMPOSTOR_CELL_W * len(species)
    height = IMPOSTOR_CELL_H * 2
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for index, item in enumerate(species):
        for view in (0, 1):
            ox = index * IMPOSTOR_CELL_W
            oy = view * IMPOSTOR_CELL_H
            trunk_w = item["trunkRadius"] * 2.0 * 6.0
            # Ground line at the bottom of the cell; 1 m = cell height / height.
            metres_to_px = (IMPOSTOR_CELL_H - 10) / item["height"]
            base_y = oy + IMPOSTOR_CELL_H - 6
            trunk_h = item["height"] * item.get("trunkFraction", 0.45)
            draw.rectangle((ox + IMPOSTOR_CELL_W / 2 - trunk_w / 2,
                            base_y - trunk_h * metres_to_px,
                            ox + IMPOSTOR_CELL_W / 2 + trunk_w / 2, base_y),
                           fill=(70, 54, 38, 255))
            # Branches and crown lobes from the same tier count as the mesh.
            tiers = item.get("tiers", 5)
            crown_h = item["height"] - trunk_h
            crown_w = item["crownWidth"] * metres_to_px * (0.72 if view else 1.0)
            palette = item.get("palette", [64, 110, 42])
            for tier in range(tiers):
                t = (tier + 0.6) / tiers
                y = base_y - trunk_h * metres_to_px - crown_h * t * metres_to_px
                radius = crown_w * (0.5 + 0.55 * (1.0 - t))
                if item["leaf"] == "needle":
                    radius *= 0.7
                y += math.sin(tier * 1.7 + index) * 5
                for lobe in range(5):
                    angle = lobe / 5 * math.tau + tier * 0.9
                    dx = math.cos(angle) * radius * 0.42
                    dy = math.sin(angle) * radius * 0.22
                    rx = radius * (0.42 + 0.12 * math.sin(lobe))
                    ry = rx * (0.75 if item["leaf"] != "needle" else 0.55)
                    shade = 0.82 + 0.18 * ((lobe + tier) % 3)
                    colour = tuple(min(255, int(c * shade)) for c in palette) + (245,)
                    draw.ellipse((ox + IMPOSTOR_CELL_W / 2 + dx - rx,
                                  y + dy - ry,
                                  ox + IMPOSTOR_CELL_W / 2 + dx + rx,
                                  y + dy + ry), fill=colour)
            # A few transparent holes so the billboard reads as foliage.
            for hole in range(20):
                hx = ox + IMPOSTOR_CELL_W / 2 + math.sin(hole * 2.4 + index) * crown_w * 0.35
                hy = base_y - trunk_h * metres_to_px - crown_h * metres_to_px * (0.35 + 0.05 * hole)
                r = 2.0 + (hole % 3)
                draw.ellipse((hx - r, hy - r, hx + r, hy + r), fill=(0, 0, 0, 0))
    return image


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path, default=None)
    args = parser.parse_args(argv)
    species = json.loads(SPECIES_PATH.read_text(encoding="utf-8"))["species"]
    textures = ASSET / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    leaf = build_leaf_atlas(species)
    impostor = build_impostor_atlas(species)
    leaf.save(textures / "leaf_atlas.png", optimize=True)
    impostor.save(textures / "impostor_atlas.png", optimize=True)
    print(f"leaf_atlas.png {leaf.size}, impostor_atlas.png {impostor.size}")
    if args.preview is not None:
        preview = Image.new("RGB", (1400, 900), (24, 26, 28))
        preview.paste(leaf.convert("RGB").resize((700, 700), Image.LANCZOS), (0, 100))
        preview.paste(impostor.convert("RGB").resize((700, 467), Image.LANCZOS), (700, 100))
        preview.save(args.preview, quality=88)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv[1:]))
