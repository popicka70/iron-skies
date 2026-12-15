#!/usr/bin/env python3
"""Generate the procedural forest textures (spec 0017).

The near volumetric tree meshes (game/scripts/World/ForestAssets.cs) use a
4x4 per-species foliage-cluster atlas (2 dedicated cells per species, cells
0..11, plus 4 canopy-core variants); the mid 3-plane + top-cap billboards use
a colour-matched 3-view impostor atlas (2 side projections + 1 top-down crown
view per species) built by compositing the exact same foliage clusters so near
and mid tiers share identical per-species hue, saturation and foliage grain.

    python3 tools/textures/gen_forest_textures.py
    python3 tools/textures/gen_forest_textures.py --winter-only
    python3 tools/textures/gen_forest_textures.py --preview out.png

Outputs (in-house procedural, LICENSE-ASSETS.md):
    game/assets/forest/textures/leaf_atlas.png          1024x1024 RGBA, 4x4 cells
    game/assets/forest/textures/impostor_atlas.png      1792x1280 RGBA, 7 cols x (512+512+256)
    game/assets/forest/textures/leaf_winter_atlas.png   1024x1024 RGBA, 4x4 cells (leaf-off broadleaf + evergreen conifers)
    game/assets/forest/textures/impostor_winter_atlas.png 1792x1280 RGBA, 7 cols (winter bare branches + evergreen conifers)
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ASSET = ROOT / "game" / "assets" / "forest"
SPECIES_PATH = ASSET / "species.json"

ATLAS_CELL = 256
IMPOSTOR_CELL_W = 256
IMPOSTOR_SIDE_H = 512
IMPOSTOR_TOP_H = 256


def _clamp_rgb(r: float, g: float, b: float) -> tuple[int, int, int]:
    return (
        max(0, min(255, int(round(r)))),
        max(0, min(255, int(round(g)))),
        max(0, min(255, int(round(b)))),
    )


def _vary_colour(palette: tuple[int, int, int], shade: float,
                 rng: random.Random, alpha: int) -> tuple[int, int, int, int]:
    # Natural chlorophyll hue micro-variation: warmer highlights, cooler shadows.
    warm = (shade - 0.92) * 14.0
    r = palette[0] * shade + warm + rng.uniform(-5.0, 5.0)
    g = palette[1] * shade + warm * 0.4 + rng.uniform(-5.0, 5.0)
    b = palette[2] * shade - warm * 0.3 + rng.uniform(-4.0, 4.0)
    return _clamp_rgb(r, g, b) + (alpha,)


def _rotated_leaf_poly(cx: float, cy: float, length: float, width: float,
                       angle: float) -> list[tuple[float, float]]:
    ca, sa = math.cos(angle), math.sin(angle)
    pts = [
        (-length * 0.50, 0.0),
        (-length * 0.16, -width * 0.48),
        (length * 0.22, -width * 0.40),
        (length * 0.54, 0.0),
        (length * 0.22, width * 0.40),
        (-length * 0.16, width * 0.48),
    ]
    return [(cx + px * ca - py * sa, cy + px * sa + py * ca) for px, py in pts]


def render_leaf_cell(kind: str, palette: tuple[int, int, int],
                     seed: int, dense_core: bool = False) -> Image.Image:
    """Render one isolated 256x256 organic foliage cluster with guaranteed margin."""
    rng = random.Random(seed)
    size = ATLAS_CELL
    half = size * 0.5
    max_r = size * 0.425   # >= 19 px transparent border on every side
    cell = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(cell)

    bark = (74, 58, 42, 220) if kind != "birch" else (168, 162, 150, 210)
    # 1. Subtle interior woody twigs radiating from centre.
    twig_count = 9 if kind != "needle" else 12
    for i in range(twig_count):
        ang = (i + rng.uniform(-0.3, 0.3)) / twig_count * math.tau
        length = max_r * rng.uniform(0.45, 0.80)
        ex = half + math.cos(ang) * length
        ey = half + math.sin(ang) * length
        draw.line((half, half, ex, ey), fill=bark, width=rng.randint(2, 4))
        # Secondary fork
        fork_t = rng.uniform(0.4, 0.72)
        fx = half + math.cos(ang) * length * fork_t
        fy = half + math.sin(ang) * length * fork_t
        ang2 = ang + rng.choice((-1, 1)) * rng.uniform(0.4, 0.85)
        fl = length * rng.uniform(0.28, 0.46)
        draw.line((fx, fy, fx + math.cos(ang2) * fl, fy + math.sin(ang2) * fl),
                  fill=bark, width=2)

    if kind == "broadleaf":
        # Back-to-front layered organic leaves: dark interior core, lighter rim.
        total = 340 if dense_core else 270
        leaves = []
        for _ in range(total):
            # Bias density toward the core so silhouette breaks up organically at rim.
            u = rng.random()
            r = max_r * (u ** 0.62)
            ang = rng.uniform(0.0, math.tau)
            cx = half + math.cos(ang) * r
            cy = half + math.sin(ang) * r
            leaf_len = rng.uniform(18.0, 34.0) * (1.0 - 0.20 * (r / max_r))
            leaf_w = leaf_len * rng.uniform(0.55, 0.78)
            orient = ang + rng.uniform(-1.1, 1.1)
            # Soft spherical-like radial AO: inner slightly darker, outer brighter.
            radial_t = r / max_r
            shade = (0.76 + 0.30 * radial_t) * rng.uniform(0.86, 1.12)
            # Small directional light cue inside cluster for crisp micro-relief.
            shade *= 1.0 + (-math.sin(ang) * 0.06)
            alpha = 255 if r < max_r * 0.82 else rng.randint(225, 255)
            leaves.append((radial_t + rng.uniform(-0.15, 0.15), cx, cy,
                           leaf_len, leaf_w, orient, shade, alpha))
        leaves.sort(key=lambda item: item[0])
        for _, cx, cy, l_len, l_w, orient, shade, alpha in leaves:
            poly = _rotated_leaf_poly(cx, cy, l_len, l_w, orient)
            draw.polygon(poly, fill=_vary_colour(palette, shade, rng, alpha))

    elif kind == "needle":
        # Radiating conifer bough sprays: dense herringbone needles along boughs.
        boughs = 14 if dense_core else 11
        for b in range(boughs):
            base_ang = (b + rng.uniform(-0.35, 0.35)) / boughs * math.tau
            b_len = max_r * rng.uniform(0.62, 0.96)
            steps = 22
            for s in range(steps):
                t = (s + 0.3) / steps
                bx = half + math.cos(base_ang) * b_len * t
                by = half + math.sin(base_ang) * b_len * t
                fan_len = (16.0 + 18.0 * (1.0 - 0.45 * t)) * rng.uniform(0.85, 1.15)
                # Dense dark-green needle core + fanned herringbone needles.
                for side in (-1.0, 1.0):
                    for k in range(4):
                        na = base_ang + side * rng.uniform(0.35, 1.22)
                        nl = fan_len * rng.uniform(0.65, 1.05)
                        shade = (0.72 + 0.34 * t) * rng.uniform(0.84, 1.14)
                        col = _vary_colour(palette, shade, rng, rng.randint(230, 255))
                        draw.line((bx, by,
                                   bx + math.cos(na) * nl,
                                   by + math.sin(na) * nl),
                                  fill=col, width=rng.randint(3, 5))
        # Extra soft core tufts so there are no empty pinholes at the bough hub.
        for _ in range(120):
            r = max_r * (rng.random() ** 0.72) * 0.78
            ang = rng.uniform(0.0, math.tau)
            cx = half + math.cos(ang) * r
            cy = half + math.sin(ang) * r
            nl = rng.uniform(14.0, 26.0)
            na = ang + rng.uniform(-0.8, 0.8)
            shade = (0.78 + 0.28 * (r / max_r)) * rng.uniform(0.85, 1.12)
            draw.line((cx, cy, cx + math.cos(na) * nl, cy + math.sin(na) * nl),
                      fill=_vary_colour(palette, shade, rng, 250), width=4)

    else:  # birch: airy clusters of small pointed birch leaves on fine pale twigs
        total = 420 if dense_core else 340
        leaves = []
        for _ in range(total):
            r = max_r * (rng.random() ** 0.65)
            ang = rng.uniform(0.0, math.tau)
            cx = half + math.cos(ang) * r
            cy = half + math.sin(ang) * r
            leaf_len = rng.uniform(12.0, 22.0)
            leaf_w = leaf_len * rng.uniform(0.60, 0.80)
            orient = ang + rng.uniform(-1.3, 1.3)
            radial_t = r / max_r
            shade = (0.78 + 0.28 * radial_t) * rng.uniform(0.86, 1.12)
            alpha = 255 if r < max_r * 0.80 else rng.randint(220, 255)
            leaves.append((radial_t + rng.uniform(-0.15, 0.15), cx, cy,
                           leaf_len, leaf_w, orient, shade, alpha))
        leaves.sort(key=lambda item: item[0])
        for _, cx, cy, l_len, l_w, orient, shade, alpha in leaves:
            poly = _rotated_leaf_poly(cx, cy, l_len, l_w, orient)
            draw.polygon(poly, fill=_vary_colour(palette, shade, rng, alpha))

    # Slight alpha softening for clean alpha-tested / A2C silhouettes.
    alpha_ch = cell.getchannel("A").filter(ImageFilter.GaussianBlur(0.6))
    cell.putalpha(alpha_ch)
    return cell


def build_leaf_atlas(species: list[dict]) -> tuple[Image.Image, list[list[Image.Image]]]:
    """Build 1024x1024 4x4 leaf atlas (2 dedicated cells per species + 4 core fills).

    Returns both the atlas image and per-species cluster images so the impostor
    atlas composites the exact same foliage brushwork and albedo.
    """
    atlas = Image.new("RGBA", (ATLAS_CELL * 4, ATLAS_CELL * 4), (0, 0, 0, 0))
    clusters_by_species: list[list[Image.Image]] = []
    for idx, item in enumerate(species):
        kind = item["leaf"]
        palette = tuple(int(c) for c in item["palette"])
        pair: list[Image.Image] = []
        for variant in range(2):
            cell_idx = idx * 2 + variant
            col = cell_idx % 4
            row = cell_idx // 4
            cell = render_leaf_cell(kind, palette, seed=1700 + idx * 31 + variant * 7,
                                    dense_core=(variant == 0))
            atlas.paste(cell, (col * ATLAS_CELL, row * ATLAS_CELL))
            pair.append(cell)
        clusters_by_species.append(pair)

    # Cells 12..15: extra dense core variants (broadleaf, oak, needle, birch).
    extras = [
        ("broadleaf", tuple(int(c) for c in species[0]["palette"]), 1901),
        ("broadleaf", tuple(int(c) for c in species[1]["palette"]), 1902),
        ("needle", tuple(int(c) for c in species[2]["palette"]), 1903),
        ("birch", tuple(int(c) for c in species[5]["palette"]), 1904),
    ]
    for offset, (kind, palette, seed) in enumerate(extras):
        cell_idx = 12 + offset
        cell = render_leaf_cell(kind, palette, seed=seed, dense_core=True)
        atlas.paste(cell, ((cell_idx % 4) * ATLAS_CELL, (cell_idx // 4) * ATLAS_CELL))
    return atlas, clusters_by_species


def _tint_cluster(cluster: Image.Image, brightness: float) -> Image.Image:
    if abs(brightness - 1.0) < 1e-3:
        return cluster
    r, g, b, a = cluster.split()
    lut = [max(0, min(255, int(round(i * brightness)))) for i in range(256)]
    return Image.merge("RGBA", (r.point(lut), g.point(lut), b.point(lut), a))


def _stamp_cluster(canvas: Image.Image, cluster: Image.Image,
                   cx: float, cy: float, diameter: float,
                   angle_deg: float, brightness: float) -> None:
    d = max(14, int(round(diameter)))
    # Keep every stamp strictly inside the cell with >= 4 px margin so there are
    # never straight rectangular clip edges.
    w, h = canvas.size
    cx = max(d * 0.45 + 3.0, min(w - d * 0.45 - 3.0, cx))
    cy = max(d * 0.45 + 3.0, min(h - d * 0.45 - 3.0, cy))
    stamp = _tint_cluster(cluster, brightness)
    stamp = stamp.rotate(angle_deg, resample=Image.Resampling.BILINEAR)
    stamp = stamp.resize((d, d), Image.Resampling.LANCZOS)
    canvas.alpha_composite(stamp, (int(round(cx - d * 0.5)), int(round(cy - d * 0.5))))


POPLAR_SPEC: dict = {
    "id": "poplar",
    "leaf": "broadleaf",
    "height": 25.0,
    "crownWidth": 4.2,
    "trunkRadius": 0.34,
    "trunkFraction": 0.14,
    "palette": [88, 124, 48],
}


def _trunk_colour(species_id: str) -> tuple[int, int, int]:
    if species_id == "birch":
        return (176, 170, 158)
    if species_id == "pine":
        return (112, 74, 48)
    if species_id in ("spruce", "fir"):
        return (72, 54, 40)
    if species_id == "poplar":
        return (76, 68, 56)
    return (80, 64, 48)


def _render_impostor_side(item: dict, clusters: list[Image.Image],
                          species_idx: int, view: int) -> Image.Image:
    """Render one isolated 256x512 side projection matched to the near 3D tree."""
    w, h = IMPOSTOR_CELL_W, IMPOSTOR_SIDE_H
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    rng = random.Random(3100 + species_idx * 97 + view * 29)

    tree_h = float(item["height"])
    crown_w_m = float(item["crownWidth"])
    # Match BuildMid width formula so horizontal/vertical proportions match 1:1.
    quad_w_m = 6.0 if item["id"] == "poplar" else max(crown_w_m * 1.15, tree_h * 0.46)
    px_per_m_y = (h - 14.0) / tree_h
    px_per_m_x = (w - 14.0) / quad_w_m
    base_y = h - 4.0
    trunk_h_m = tree_h * float(item["trunkFraction"])
    crown_h_m = tree_h - trunk_h_m

    # Tapered trunk + primary limbs entering the lower crown.
    trunk_col = _trunk_colour(item["id"])
    r0 = max(2.2, float(item["trunkRadius"]) * px_per_m_x * 1.15)
    r1 = max(1.2, r0 * 0.45)
    trunk_top_y = base_y - (trunk_h_m + crown_h_m * 0.35) * px_per_m_y
    cx_mid = w * 0.5
    draw.polygon([
        (cx_mid - r0, base_y),
        (cx_mid + r0, base_y),
        (cx_mid + r1, trunk_top_y),
        (cx_mid - r1, trunk_top_y),
    ], fill=trunk_col + (255,))
    # Subtle dark shadow edge on one side of trunk.
    dark_trunk = tuple(int(c * 0.72) for c in trunk_col) + (255,)
    draw.polygon([
        (cx_mid, base_y),
        (cx_mid + r0, base_y),
        (cx_mid + r1, trunk_top_y),
        (cx_mid, trunk_top_y),
    ], fill=dark_trunk)
    if item["id"] == "birch":
        # Dark horizontal birch bark dashes.
        for b in range(10):
            by = base_y - (b + 0.5) / 10.0 * (trunk_h_m * px_per_m_y)
            draw.line((cx_mid - r0 * 0.7, by, cx_mid + r0 * 0.7, by),
                      fill=(55, 48, 42, 230), width=2)

    # Crown foliage: composite the exact species leaf clusters bottom-to-top.
    kind = item["leaf"]
    if kind == "needle" and item["id"] in ("spruce", "fir"):
        # Continuous tapering evergreen spire (zero gaps all the way to the apex).
        layers = 28
        for layer in range(layers):
            t = layer / (layers - 1)   # 0 = bottom skirt, 1 = apex tip
            y = base_y - (trunk_h_m + crown_h_m * (0.04 + 0.94 * t)) * px_per_m_y
            half_span = crown_w_m * 0.52 * px_per_m_x * ((1.0 - 0.90 * t) ** 0.92)
            stamps = 1 if t > 0.72 else max(2, int(round(2 + 4 * (1.0 - t))))
            for s in range(stamps):
                u = 0.0 if stamps == 1 else (s / (stamps - 1) * 2.0 - 1.0)
                sx = cx_mid + u * half_span * 0.78 + rng.uniform(-2.5, 2.5)
                sy = y + abs(u) * 6.0 * (1.0 - t) + rng.uniform(-2.0, 2.0)
                diam = max(24.0, half_span * 0.96 + 28.0 * (1.0 - 0.55 * t))
                bright = (0.78 + 0.28 * t) * rng.uniform(0.92, 1.06)
                _stamp_cluster(canvas, clusters[rng.randrange(len(clusters))],
                               sx, sy, diam, rng.uniform(0.0, 360.0), bright)
    elif item["id"] == "pine":
        # Scots pine: gnarled spreading umbrella crown atop tall reddish trunk.
        for b in range(3):
            by = base_y - (trunk_h_m + crown_h_m * 0.12) * px_per_m_y
            side = -1 if b == 0 else (1 if b == 1 else 0)
            draw.line((cx_mid, by + 22, cx_mid + side * crown_w_m * 0.28 * px_per_m_x, by - 16),
                      fill=trunk_col + (255,), width=max(2, int(r1 * 1.5)))
        # Asymmetric umbrella sub-lobes rather than a uniform sphere.
        lobes = [
            (-0.34, 0.26, 0.46, 0.84),
            (0.32, 0.30, 0.46, 0.86),
            (0.00, 0.38, 0.50, 0.88),
            (-0.18, 0.54, 0.52, 0.94),
            (0.20, 0.58, 0.50, 0.96),
            (0.02, 0.78, 0.48, 1.04),
            (-0.26, 0.72, 0.40, 1.00),
            (0.24, 0.74, 0.38, 1.02),
        ]
        for lx, lt, lrad, lshade in lobes:
            flip = -1.0 if view == 1 else 1.0
            cx_l = cx_mid + flip * lx * crown_w_m * px_per_m_x + rng.uniform(-5.0, 5.0)
            cy_l = base_y - (trunk_h_m + crown_h_m * lt) * px_per_m_y + rng.uniform(-5.0, 5.0)
            diam = max(42.0, crown_w_m * lrad * px_per_m_x)
            for _ in range(3):
                _stamp_cluster(canvas, clusters[rng.randrange(len(clusters))],
                               cx_l + rng.uniform(-10, 10), cy_l + rng.uniform(-8, 8),
                               diam * rng.uniform(0.84, 1.08),
                               rng.uniform(0.0, 360.0), lshade * rng.uniform(0.92, 1.06))
    elif item["id"] == "poplar":
        # Lombardy poplar (Populus nigra 'Italica'): tall, narrow fastigiate flame silhouette.
        for side in (-1, 1):
            by = base_y - trunk_h_m * px_per_m_y
            draw.line((cx_mid, by + 10,
                       cx_mid + side * crown_w_m * 0.16 * px_per_m_x,
                       by - crown_h_m * 0.18 * px_per_m_y),
                      fill=trunk_col + (255,), width=max(2, int(r1 * 1.4)))
        flip = -1.0 if view == 1 else 1.0
        layers = 22
        for layer in range(layers):
            t = layer / (layers - 1)   # 0 = lower skirt, 1 = spire apex
            y = base_y - (trunk_h_m + crown_h_m * (0.02 + 0.96 * t)) * px_per_m_y
            profile = (math.sin(math.pi * (0.14 + 0.84 * t)) ** 0.72) * (1.0 - 0.30 * t * t)
            half_span = crown_w_m * 0.48 * px_per_m_x * profile
            stamps = 1 if t > 0.78 or t < 0.08 else 3
            for s in range(stamps):
                u = 0.0 if stamps == 1 else (s / (stamps - 1) * 2.0 - 1.0)
                sx = cx_mid + flip * u * half_span * 0.62 + rng.uniform(-3.0, 3.0)
                sy = y + rng.uniform(-3.0, 3.0)
                diam = max(24.0, half_span * 1.35 + 22.0 * (1.0 - 0.45 * t))
                bright = (0.80 + 0.28 * t) * rng.uniform(0.92, 1.06)
                _stamp_cluster(canvas, clusters[rng.randrange(len(clusters))],
                               sx, sy, diam, rng.uniform(0.0, 360.0), bright)
    else:
        # Broadleaf (beech, oak, birch): irregular organic multi-lobe crown.
        for side in (-1, 1):
            by = base_y - trunk_h_m * px_per_m_y
            draw.line((cx_mid, by + 16,
                       cx_mid + side * crown_w_m * 0.24 * px_per_m_x,
                       by - crown_h_m * 0.24 * px_per_m_y),
                      fill=trunk_col + (255,), width=max(2, int(r1 * 1.5)))
        flip = -1.0 if view == 1 else 1.0
        # Multi-lobe billowing structure: wider irregular lower/mid boughs + rounded crest.
        lobes = [
            (-0.34, 0.20, 0.46, 0.78),
            (0.32, 0.22, 0.48, 0.80),
            (0.00, 0.28, 0.50, 0.82),
            (-0.36, 0.46, 0.50, 0.88),
            (0.36, 0.44, 0.48, 0.90),
            (-0.12, 0.54, 0.54, 0.94),
            (0.16, 0.56, 0.52, 0.96),
            (-0.22, 0.74, 0.44, 1.02),
            (0.20, 0.76, 0.42, 1.02),
            (-0.02, 0.86, 0.44, 1.06),
        ]
        for lx, lt, lrad, lshade in lobes:
            w_scale = 0.88 if item["id"] == "birch" else 1.0
            cx_l = cx_mid + flip * lx * crown_w_m * w_scale * px_per_m_x + rng.uniform(-6.0, 6.0)
            cy_l = base_y - (trunk_h_m + crown_h_m * lt) * px_per_m_y + rng.uniform(-6.0, 6.0)
            diam = max(40.0, crown_w_m * w_scale * lrad * px_per_m_x)
            for _ in range(3):
                _stamp_cluster(canvas, clusters[rng.randrange(len(clusters))],
                               cx_l + rng.uniform(-11, 11), cy_l + rng.uniform(-9, 9),
                               diam * rng.uniform(0.84, 1.08),
                               rng.uniform(0.0, 360.0), lshade * rng.uniform(0.92, 1.06))

    return canvas


def _render_impostor_top(item: dict, clusters: list[Image.Image],
                         species_idx: int) -> Image.Image:
    """Render one isolated 256x256 top-down crown view for steep viewing angles."""
    size = IMPOSTOR_TOP_H
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rng = random.Random(5100 + species_idx * 71)
    half = size * 0.5
    max_r = size * (0.23 if item["id"] == "poplar" else 0.34)
    # Outer ring first (slightly darker), inner apex second (slightly brighter).
    outer_n = 7 if item["leaf"] != "needle" else 8
    for i in range(outer_n):
        ang = (i + rng.uniform(-0.25, 0.25)) / outer_n * math.tau
        rad = max_r * rng.uniform(0.58, 0.82)
        sx = half + math.cos(ang) * rad
        sy = half + math.sin(ang) * rad
        diam = size * rng.uniform(0.32 if item["id"] == "poplar" else 0.42, 0.42 if item["id"] == "poplar" else 0.54)
        _stamp_cluster(canvas, clusters[rng.randrange(len(clusters))],
                       sx, sy, diam, rng.uniform(0.0, 360.0), rng.uniform(0.84, 0.96))
    for i in range(4):
        ang = (i + rng.uniform(-0.3, 0.3)) / 4.0 * math.tau
        rad = max_r * rng.uniform(0.12, 0.34)
        sx = half + math.cos(ang) * rad
        sy = half + math.sin(ang) * rad
        diam = size * rng.uniform(0.34 if item["id"] == "poplar" else 0.44, 0.44 if item["id"] == "poplar" else 0.56)
        _stamp_cluster(canvas, clusters[rng.randrange(len(clusters))],
                       sx, sy, diam, rng.uniform(0.0, 360.0), rng.uniform(0.96, 1.08))
    return canvas


def build_impostor_atlas(species: list[dict],
                         clusters_by_species: list[list[Image.Image]]) -> Image.Image:
    """Build 1792x1280 RGBA impostor atlas: 6 forest species + Lombardy poplar (col 6)."""
    poplar_palette = tuple(int(c) for c in POPLAR_SPEC["palette"])
    poplar_clusters = [
        render_leaf_cell("broadleaf", poplar_palette, seed=1799, dense_core=True),
        render_leaf_cell("broadleaf", poplar_palette, seed=1806, dense_core=False),
    ]
    all_species = list(species) + [POPLAR_SPEC]
    all_clusters = list(clusters_by_species) + [poplar_clusters]
    width = IMPOSTOR_CELL_W * len(all_species)
    height = IMPOSTOR_SIDE_H * 2 + IMPOSTOR_TOP_H
    atlas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for idx, item in enumerate(all_species):
        ox = idx * IMPOSTOR_CELL_W
        clusters = all_clusters[idx]
        side0 = _render_impostor_side(item, clusters, idx, view=0)
        side1 = _render_impostor_side(item, clusters, idx, view=1)
        top = _render_impostor_top(item, clusters, idx)
        atlas.paste(side0, (ox, 0))
        atlas.paste(side1, (ox, IMPOSTOR_SIDE_H))
        atlas.paste(top, (ox, IMPOSTOR_SIDE_H * 2))
    return atlas


def render_winter_twig_cell(kind: str, seed: int, dense_core: bool = False) -> Image.Image:
    """Render one isolated 256x256 bare winter twig/branch cluster (leaf-off deciduous)."""
    rng = random.Random(seed + 9001)
    size = ATLAS_CELL
    half = size * 0.5
    max_r = size * 0.425
    cell = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(cell)

    if kind == "birch":
        inner_col = (146, 140, 130, 255)
        outer_col = (72, 60, 52, 255)
        bud_col = (84, 70, 56, 240)
    else:
        inner_col = (68, 58, 44, 255)
        outer_col = (58, 52, 40, 255)
        bud_col = (86, 68, 44, 235)

    def branch(x0: float, y0: float, ang: float, length: float, width: float, depth: int) -> None:
        if depth <= 0 or length < 6.0:
            return
        x1 = x0 + math.cos(ang) * length
        y1 = y0 + math.sin(ang) * length
        col = inner_col if depth >= 3 else outer_col
        draw.line((x0, y0, x1, y1), fill=col, width=max(2, int(round(width))))
        if depth == 1 and rng.random() < 0.40:
            # Tiny forked terminal winter spur instead of a circular dot.
            spur_ang = ang + rng.choice((-1.0, 1.0)) * rng.uniform(0.45, 0.90)
            spur_len = rng.uniform(4.5, 8.0)
            draw.line((x1, y1, x1 + math.cos(spur_ang) * spur_len, y1 + math.sin(spur_ang) * spur_len),
                      fill=bud_col, width=2)
        forks = 2
        for k in range(forks):
            side = -1.0 if k == 0 else 1.0
            child_ang = ang + side * rng.uniform(0.32, 0.78) + rng.uniform(-0.12, 0.12)
            child_len = length * rng.uniform(0.58, 0.80)
            # Fork from either midpoint or tip for natural branching
            t_orig = 1.0 if k == 0 or rng.random() < 0.55 else rng.uniform(0.52, 0.82)
            fx = x0 + (x1 - x0) * t_orig
            fy = y0 + (y1 - y0) * t_orig
            branch(fx, fy, child_ang, child_len, max(2.0, width * 0.70), depth - 1)

    primary_count = 12 if dense_core else 10
    for i in range(primary_count):
        ang = (i + rng.uniform(-0.28, 0.28)) / primary_count * math.tau
        length = max_r * rng.uniform(0.40, 0.58)
        branch(half, half, ang, length, 5.8 if dense_core else 4.6, depth=3)

    # Small central woody hub so volumetric lobes do not show pinpoint pinholes.
    hub_r = 9.0 if dense_core else 6.0
    draw.ellipse((half - hub_r, half - hub_r, half + hub_r, half + hub_r), fill=inner_col)
    return cell


def build_winter_leaf_atlas(
        species: list[dict],
        summer_clusters: list[list[Image.Image]]) -> tuple[Image.Image, list[list[Image.Image]]]:
    """Build 1024x1024 4x4 winter leaf atlas: bare twigs for deciduous, green needles for conifers."""
    atlas = Image.new("RGBA", (ATLAS_CELL * 4, ATLAS_CELL * 4), (0, 0, 0, 0))
    clusters_by_species: list[list[Image.Image]] = []
    for idx, item in enumerate(species):
        kind = item["leaf"]
        pair: list[Image.Image] = []
        for variant in range(2):
            cell_idx = idx * 2 + variant
            col = cell_idx % 4
            row = cell_idx // 4
            if kind == "needle":
                cell = summer_clusters[idx][variant]
            else:
                cell = render_winter_twig_cell(kind, seed=1700 + idx * 31 + variant * 7,
                                               dense_core=(variant == 0))
            atlas.paste(cell, (col * ATLAS_CELL, row * ATLAS_CELL))
            pair.append(cell)
        clusters_by_species.append(pair)

    extras = [
        ("broadleaf", tuple(int(c) for c in species[0]["palette"]), 1901),
        ("broadleaf", tuple(int(c) for c in species[1]["palette"]), 1902),
        ("needle", tuple(int(c) for c in species[2]["palette"]), 1903),
        ("birch", tuple(int(c) for c in species[5]["palette"]), 1904),
    ]
    for offset, (kind, palette, seed) in enumerate(extras):
        cell_idx = 12 + offset
        cell = (render_leaf_cell(kind, palette, seed=seed, dense_core=True)
                if kind == "needle"
                else render_winter_twig_cell(kind, seed=seed, dense_core=True))
        atlas.paste(cell, ((cell_idx % 4) * ATLAS_CELL, (cell_idx // 4) * ATLAS_CELL))
    return atlas, clusters_by_species


def _render_impostor_winter_side(item: dict, twig_clusters: list[Image.Image],
                                 species_idx: int, view: int) -> Image.Image:
    """Render one 256x512 winter bare-branching side projection for a deciduous tree."""
    w, h = IMPOSTOR_CELL_W, IMPOSTOR_SIDE_H
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    rng = random.Random(4100 + species_idx * 97 + view * 29)

    tree_h = float(item["height"])
    crown_w_m = float(item["crownWidth"])
    quad_w_m = 6.0 if item["id"] == "poplar" else max(crown_w_m * 1.15, tree_h * 0.46)
    px_per_m_y = (h - 14.0) / tree_h
    px_per_m_x = (w - 14.0) / quad_w_m
    base_y = h - 4.0
    trunk_h_m = tree_h * float(item["trunkFraction"])
    crown_h_m = tree_h - trunk_h_m

    trunk_col = _trunk_colour(item["id"])
    # Mute bark slightly for overcast/winter dormancy while preserving birch contrast.
    if item["id"] == "birch":
        bark_main = (158, 152, 142, 255)
        twig_col = (72, 62, 52, 255)
    else:
        bark_main = (int(trunk_col[0] * 0.88), int(trunk_col[1] * 0.90), int(trunk_col[2] * 0.90), 255)
        twig_col = (64, 58, 46, 255)
    dark_trunk = (int(bark_main[0] * 0.72), int(bark_main[1] * 0.72), int(bark_main[2] * 0.72), 255)

    r0 = max(2.4, float(item["trunkRadius"]) * px_per_m_x * 1.15)
    r1 = max(1.2, r0 * 0.42)
    trunk_top_frac = 0.92 if item["id"] == "poplar" else 0.52
    trunk_top_y = base_y - (trunk_h_m + crown_h_m * trunk_top_frac) * px_per_m_y
    cx_mid = w * 0.5
    draw.polygon([
        (cx_mid - r0, base_y),
        (cx_mid + r0, base_y),
        (cx_mid + r1, trunk_top_y),
        (cx_mid - r1, trunk_top_y),
    ], fill=bark_main)
    draw.polygon([
        (cx_mid, base_y),
        (cx_mid + r0, base_y),
        (cx_mid + r1, trunk_top_y),
        (cx_mid, trunk_top_y),
    ], fill=dark_trunk)
    if item["id"] == "birch":
        for b in range(10):
            by = base_y - (b + 0.5) / 10.0 * (trunk_h_m * px_per_m_y)
            draw.line((cx_mid - r0 * 0.7, by, cx_mid + r0 * 0.7, by),
                      fill=(52, 46, 40, 235), width=2)

    flip = -1.0 if view == 1 else 1.0

    def draw_limb(x0: float, y0: float, ang_from_up: float, length_px: float,
                  width_px: float, depth: int, spread_bias: float, stamp_twig: bool = True) -> None:
        if depth <= 0 or length_px < 6.5:
            return
        dx = math.sin(ang_from_up) * length_px
        dy = -math.cos(ang_from_up) * length_px
        x1 = max(12.0, min(w - 12.0, x0 + dx))
        y1 = max(16.0, min(base_y - 6.0, y0 + dy))
        col = bark_main if depth >= 3 else twig_col
        draw.line((x0, y0, x1, y1), fill=col, width=max(2, int(round(width_px))))
        if stamp_twig and depth == 2 and twig_clusters:
            diam = max(20.0, min(42.0, length_px * 0.95))
            mx = x0 + (x1 - x0) * 0.72
            my = y0 + (y1 - y0) * 0.72
            _stamp_cluster(canvas, twig_clusters[rng.randrange(len(twig_clusters))],
                           mx, my, diam, rng.uniform(0.0, 360.0), rng.uniform(0.84, 1.02))
        for side in (-1.0, 1.0):
            child_ang = ang_from_up + side * rng.uniform(0.24, 0.54) * spread_bias
            child_len = length_px * rng.uniform(0.56, 0.74)
            t_fork = 1.0 if side > 0 or rng.random() < 0.6 else rng.uniform(0.52, 0.82)
            fx = x0 + (x1 - x0) * t_fork
            fy = y0 + (y1 - y0) * t_fork
            draw_limb(fx, fy, child_ang, child_len, max(1.6, width_px * 0.62),
                      depth - 1, spread_bias, stamp_twig)

    if item["id"] == "poplar":
        # Fastigiate winter Lombardy poplar: slender tapering central leader + steeply ascending branches.
        tiers = 14
        for i in range(tiers):
            t = i / (tiers - 1)
            by = base_y - (trunk_h_m + crown_h_m * (0.04 + 0.84 * t)) * px_per_m_y
            profile = (math.sin(math.pi * (0.14 + 0.84 * t)) ** 0.72) * (1.0 - 0.30 * t * t)
            for side in (-1.0, 1.0):
                ang = flip * side * rng.uniform(0.11, 0.22)
                limb_len = max(14.0, crown_h_m * px_per_m_y * (0.11 + 0.14 * profile) * (1.0 - 0.42 * t))
                draw_limb(cx_mid, by, ang, limb_len, max(2.6, r1 * 1.45 * (1.0 - 0.3 * t)),
                          depth=2, spread_bias=0.38, stamp_twig=False)
    else:
        # Broadleaf scaffold limbs (beech, oak, birch).
        w_scale = 0.88 if item["id"] == "birch" else 1.0
        scaffolds = [
            (-0.78, 0.08, 0.42),
            (0.74, 0.12, 0.42),
            (-0.48, 0.28, 0.45),
            (0.50, 0.32, 0.44),
            (-0.24, 0.44, 0.36),
            (0.22, 0.46, 0.35),
            (0.02, 0.50, 0.32),
        ]
        for ang, lt, len_frac in scaffolds:
            by = base_y - (trunk_h_m + crown_h_m * lt) * px_per_m_y
            limb_len = max(26.0, crown_w_m * w_scale * len_frac * px_per_m_x)
            draw_limb(cx_mid, by, flip * ang + rng.uniform(-0.08, 0.08), limb_len,
                      max(2.6, r1 * 1.8), depth=3, spread_bias=0.92, stamp_twig=True)
    return canvas


def _render_impostor_winter_top(item: dict, twig_clusters: list[Image.Image],
                                species_idx: int) -> Image.Image:
    """Render one 256x256 top-down winter bare-branching skeleton for a deciduous tree."""
    size = IMPOSTOR_TOP_H
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    rng = random.Random(6100 + species_idx * 71)
    half = size * 0.5
    max_r = size * (0.21 if item["id"] == "poplar" else 0.33)
    bark_col = (146, 140, 130, 255) if item["id"] == "birch" else (68, 60, 48, 255)
    twig_col = (72, 62, 52, 255) if item["id"] == "birch" else (58, 52, 42, 255)

    draw.ellipse((half - 5, half - 5, half + 5, half + 5), fill=bark_col)
    spokes = 6 if item["id"] == "poplar" else 7
    for i in range(spokes):
        ang = (i + rng.uniform(-0.25, 0.25)) / spokes * math.tau
        rad = max_r * rng.uniform(0.65, 0.92)
        ex = half + math.cos(ang) * rad
        ey = half + math.sin(ang) * rad
        draw.line((half, half, ex, ey), fill=bark_col, width=4 if item["id"] != "birch" else 3)
        for side in (-1.0, 1.0):
            ang2 = ang + side * rng.uniform(0.35, 0.72)
            l2 = rad * rng.uniform(0.38, 0.58)
            fx = half + math.cos(ang) * rad * rng.uniform(0.45, 0.75)
            fy = half + math.sin(ang) * rad * rng.uniform(0.45, 0.75)
            tx = fx + math.cos(ang2) * l2
            ty = fy + math.sin(ang2) * l2
            draw.line((fx, fy, tx, ty), fill=twig_col, width=2)
        if twig_clusters:
            diam = size * (0.24 if item["id"] == "poplar" else 0.34)
            _stamp_cluster(canvas, twig_clusters[rng.randrange(len(twig_clusters))],
                           half + math.cos(ang) * rad * 0.62,
                           half + math.sin(ang) * rad * 0.62,
                           diam, rng.uniform(0.0, 360.0), rng.uniform(0.86, 1.04))
    return canvas


def build_winter_impostor_atlas(
        species: list[dict],
        summer_impostor: Image.Image,
        winter_clusters: list[list[Image.Image]]) -> Image.Image:
    """Build 1792x1280 RGBA winter impostor atlas: bare deciduous + green conifers."""
    poplar_twigs = [
        render_winter_twig_cell("broadleaf", seed=1799, dense_core=True),
        render_winter_twig_cell("broadleaf", seed=1806, dense_core=False),
    ]
    all_species = list(species) + [POPLAR_SPEC]
    all_clusters = list(winter_clusters) + [poplar_twigs]
    width = IMPOSTOR_CELL_W * len(all_species)
    height = IMPOSTOR_SIDE_H * 2 + IMPOSTOR_TOP_H
    atlas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for idx, item in enumerate(all_species):
        ox = idx * IMPOSTOR_CELL_W
        if item["leaf"] == "needle":
            col_crop = summer_impostor.crop((ox, 0, ox + IMPOSTOR_CELL_W, height))
            atlas.paste(col_crop, (ox, 0))
            continue
        clusters = all_clusters[idx]
        side0 = _render_impostor_winter_side(item, clusters, idx, view=0)
        side1 = _render_impostor_winter_side(item, clusters, idx, view=1)
        top = _render_impostor_winter_top(item, clusters, idx)
        atlas.paste(side0, (ox, 0))
        atlas.paste(side1, (ox, IMPOSTOR_SIDE_H))
        atlas.paste(top, (ox, IMPOSTOR_SIDE_H * 2))
    return atlas


def build_foliage_normal_map(
        rgba_img: Image.Image,
        strength: float = 5.5,
        blur_sigma: float = 0.85,
        dilate_iters: int = 10) -> Image.Image:
    """Synthesize matched tangent-space normal (RG) + canopy thickness (B) map from foliage RGBA.

    R, G encode Sobel surface relief derived from alpha silhouette dome + leaf luminance;
    B encodes normalized canopy optical thickness (255 = dense interior/bark, ~70 = thin sunlit rim)
    for backlit subsurface translucency. RGB values are dilated outward across alpha-clipped margins
    so bilinear/mipmap filtering never bleeds flat grey edges.
    """
    arr = np.asarray(rgba_img.convert("RGBA"), dtype=np.float32) / 255.0
    rgb = arr[..., :3]
    alpha = arr[..., 3]
    luma = 0.24 * rgb[..., 0] + 0.66 * rgb[..., 1] + 0.10 * rgb[..., 2]

    # Smooth alpha silhouette dome using PIL Gaussian blur (fast C path, zero scipy dep).
    alpha_blur_img = Image.fromarray(np.clip(alpha * 255.0 + 0.5, 0, 255).astype(np.uint8), mode="L")
    dome_img = alpha_blur_img.filter(ImageFilter.GaussianBlur(radius=4.5))
    dome = np.asarray(dome_img, dtype=np.float32) / 255.0

    # Combine fine leaf luminance with macro cluster dome, lightly smoothed before Sobel.
    height = (0.68 * luma + 0.32 * dome) * np.clip(alpha * 2.5, 0.0, 1.0)
    h_img = Image.fromarray(np.clip(height * 255.0 + 0.5, 0, 255).astype(np.uint8), mode="L")
    if blur_sigma > 0.05:
        h_img = h_img.filter(ImageFilter.GaussianBlur(radius=blur_sigma))
    h = np.asarray(h_img, dtype=np.float32) / 255.0

    hl = np.roll(h, 1, axis=1)
    hr = np.roll(h, -1, axis=1)
    hu = np.roll(h, 1, axis=0)
    hd = np.roll(h, -1, axis=0)
    hul = np.roll(hu, 1, axis=1)
    hur = np.roll(hu, -1, axis=1)
    hdl = np.roll(hd, 1, axis=1)
    hdr = np.roll(hd, -1, axis=1)

    gx = ((hur + 2.0 * hr + hdr) - (hul + 2.0 * hl + hdl)) * (0.125 * strength)
    gy = ((hdl + 2.0 * hd + hdr) - (hul + 2.0 * hu + hur)) * (0.125 * strength)
    nx = -gx
    ny = -gy
    nz = np.ones_like(nx)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)

    # Interior thickness: dense core leaves + dark bark twigs -> higher B; thin outer leaf edge -> lower B.
    is_leaf = np.clip((rgb[..., 1] - rgb[..., 0] * 0.95) / 0.04, 0.0, 1.0)
    interior = np.clip(dome * 0.65 + (1.0 - luma) * 0.35, 0.0, 1.0)
    thickness = np.where(alpha > 0.05, np.clip(0.32 + 0.64 * interior * (1.0 - 0.35 * is_leaf), 0.25, 0.98), 0.35)

    out = np.stack([
        nx * inv * 0.5 + 0.5,
        ny * inv * 0.5 + 0.5,
        thickness,
    ], axis=-1)

    # Iterative edge dilation into transparent margin so mipmaps don't blend neutral grey.
    mask = alpha > 0.12
    for _ in range(dilate_iters):
        if np.all(mask):
            break
        acc = np.zeros_like(out)
        wsum = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sm = np.roll(mask, (dy, dx), axis=(0, 1))
            so = np.roll(out, (dy, dx), axis=(0, 1))
            w = sm.astype(np.float32)
            acc += so * w[..., None]
            wsum += w
        fill = (~mask) & (wsum > 0.5)
        if not np.any(fill):
            break
        out[fill] = acc[fill] / wsum[fill, None]
        mask = mask | fill

    u8 = np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(u8, mode="RGB")


def _self_test_normals(textures_dir: Path) -> int:
    """Validate leaf_normal_atlas.png and impostor_normal_atlas.png."""
    expected = [
        ("leaf_normal_atlas.png", (1024, 1024)),
        ("impostor_normal_atlas.png", (1792, 1280)),
    ]
    for filename, exp_size in expected:
        p = textures_dir / filename
        if not p.is_file():
            print(f"FAIL: missing {p}")
            return 1
        img = Image.open(p)
        if img.size != exp_size:
            print(f"FAIL: {filename} size {img.size} != {exp_size}")
            return 1
        arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
        nx_std = float(arr[..., 0].std())
        ny_std = float(arr[..., 1].std())
        b_mean = float(arr[..., 2].mean())
        if nx_std < 0.04 or ny_std < 0.04:
            print(f"FAIL: {filename} normal variance too flat ({nx_std:.4f}, {ny_std:.4f})")
            return 1
        if not (0.28 <= b_mean <= 0.85):
            print(f"FAIL: {filename} thickness channel out of range ({b_mean:.3f})")
            return 1
        print(f"OK {filename}: size={img.size} nx_std={nx_std:.3f} ny_std={ny_std:.3f} thickness_mean={b_mean:.3f}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path, default=None)
    parser.add_argument("--winter-only", action="store_true",
                        help="Generate only winter atlases without modifying summer leaf/impostor atlases.")
    parser.add_argument("--normals-only", action="store_true",
                        help="Generate leaf_normal_atlas.png and impostor_normal_atlas.png from existing summer atlases.")
    parser.add_argument("--self-test", action="store_true",
                        help="Verify foliage normal/thickness atlases.")
    args = parser.parse_args(argv)
    textures = ASSET / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    if args.normals_only:
        leaf_img = Image.open(textures / "leaf_atlas.png")
        imp_img = Image.open(textures / "impostor_atlas.png")
        leaf_nrm = build_foliage_normal_map(leaf_img, strength=5.8, blur_sigma=0.80)
        imp_nrm = build_foliage_normal_map(imp_img, strength=5.2, blur_sigma=0.85)
        leaf_nrm.save(textures / "leaf_normal_atlas.png", optimize=True)
        imp_nrm.save(textures / "impostor_normal_atlas.png", optimize=True)
        print(f"leaf_normal_atlas.png {leaf_nrm.size}, impostor_normal_atlas.png {imp_nrm.size}")
        return _self_test_normals(textures) if args.self_test else 0

    if args.self_test and args.winter_only is False and not args.preview:
        # Still run self-test after full generation below unless only self-test was wanted;
        # allow standalone validation if files exist? Always generate unless --normals-only or check below.
        pass

    species = json.loads(SPECIES_PATH.read_text(encoding="utf-8"))["species"]
    leaf, clusters = build_leaf_atlas(species)
    impostor = build_impostor_atlas(species, clusters)
    if not args.winter_only:
        leaf.save(textures / "leaf_atlas.png", optimize=True)
        impostor.save(textures / "impostor_atlas.png", optimize=True)
        leaf_nrm = build_foliage_normal_map(leaf, strength=5.8, blur_sigma=0.80)
        imp_nrm = build_foliage_normal_map(impostor, strength=5.2, blur_sigma=0.85)
        leaf_nrm.save(textures / "leaf_normal_atlas.png", optimize=True)
        imp_nrm.save(textures / "impostor_normal_atlas.png", optimize=True)
        print(f"leaf_atlas.png {leaf.size}, impostor_atlas.png {impostor.size}, normals OK")

    winter_leaf, winter_clusters = build_winter_leaf_atlas(species, clusters)
    winter_impostor = build_winter_impostor_atlas(species, impostor, winter_clusters)
    winter_leaf.save(textures / "leaf_winter_atlas.png", optimize=True)
    winter_impostor.save(textures / "impostor_winter_atlas.png", optimize=True)
    print(f"leaf_winter_atlas.png {winter_leaf.size}, impostor_winter_atlas.png {winter_impostor.size}")

    if args.preview is not None:
        preview = Image.new("RGB", (1400, 900), (24, 26, 28))
        preview.paste(leaf.convert("RGB").resize((700, 700), Image.Resampling.LANCZOS), (0, 100))
        preview.paste(impostor.convert("RGB").resize((700, 583), Image.Resampling.LANCZOS), (700, 100))
        preview.save(args.preview, quality=88)
    return _self_test_normals(textures) if args.self_test else 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv[1:]))
