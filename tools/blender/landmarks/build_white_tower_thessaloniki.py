"""White Tower of Thessaloniki (Lefkos Pyrgos) — mid-1944 state (spec 0010 R26, greece-1944).

Ottoman coastal fortification tower (c. 1535) on the Thessaloniki waterfront
promenade; outer low chemise wall demolished in 1917, leaving the iconic
freestanding cylindrical tower intact throughout mid-1944 (plain historic
masonry exterior; no flagpole or regime banners).

Dimensions & features (verified against CC BY 2.0 `White Tower, Thessaloniki
2013.jpg` and OSM way/730026417, 24.23 x 24.16 m, height 33.9 m):
  - Battered stone plinth base (r = 12.05 m -> 11.45 m, z = -6.0..+2.8 m)
    matching the 24.2 m OSM footprint ring cleanly.
  - Lower cylindrical stone drum (z = 2.8..14.5 m, r = 11.45..11.25 m) divided
    by the projecting horizontal stone torus stringcourse at z = 14.5 m.
  - Upper weathered buff-limestone & limewash drum (z = 14.5..25.4 m) pierced
    by staggered recessed arched embrasure windows.
  - Projecting ring of arched machicolation corbels (z = 25.0..27.2 m) carrying
    the hollow crenellated brick-and-stone parapet with 24 rectangular merlons
    (z = 27.2..29.0 m) around the circular main fighting deck.
  - Concentric cylindrical upper lookout turret (r = 6.0 m, z = 27.5..33.9 m)
    with small arched windows and its own crenellated crown.

Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 2.77 m MSL,
H_ring = 2.30..3.30 m, span 1.00 m).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (24.231, 24.156)
BASE = -6.0


def make_materials():
    # Warm ochre-buff Ottoman stone and muted terracotta brick calibrated
    # against the in-game noon waterfront capture.
    return {
        "plinth": material("WTPinth", (0.23, 0.185, 0.125), 0.94),
        "lower": material("WTLowerStone", (0.30, 0.24, 0.16), 0.91),
        "upper": material("WTUpperBuff", (0.38, 0.31, 0.215), 0.89),
        "trim": material("WTTrimStone", (0.34, 0.275, 0.185), 0.90),
        "light": material("WTAshlarLight", (0.43, 0.355, 0.245), 0.87),
        "brick": material("WTBattlementBrick", (0.31, 0.175, 0.105), 0.91),
        "brick_dk": material("WTBrickLacing", (0.24, 0.13, 0.08), 0.93),
        "deck": material("WTDeckStone", (0.21, 0.175, 0.13), 0.93),
        "wet": material("WTWaterlineStone", (0.16, 0.14, 0.115), 0.96),
        "dark": material("WTEmbrasure", (0.04, 0.038, 0.042), 0.86),
    }


def _radial_box(m, r_center, ang, z0, z1, width_t, thick_r, mat):
    """Box oriented radially outward at angle ang."""
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa * (width_t * 0.5), ca * (width_t * 0.5)
    r0 = r_center - thick_r * 0.5
    r1 = r_center + thick_r * 0.5
    lo = [
        (r0 * ca - tx, r0 * sa - ty, z0),
        (r1 * ca - tx, r1 * sa - ty, z0),
        (r1 * ca + tx, r1 * sa + ty, z0),
        (r0 * ca + tx, r0 * sa + ty, z0),
    ]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _hollow_cyl(m, z0, z1, r_out, r_in, mat, segs):
    lo_o = [(r_out * math.cos(math.tau * i / segs), r_out * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi_o = [(r_out * math.cos(math.tau * i / segs), r_out * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    lo_i = [(r_in * math.cos(math.tau * i / segs), r_in * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi_i = [(r_in * math.cos(math.tau * i / segs), r_in * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    verts = lo_o + hi_o + lo_i + hi_i
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
        faces.append((segs + i, segs + j, 3 * segs + j, 3 * segs + i))
        faces.append((2 * segs + j, 2 * segs + i, 3 * segs + i, 3 * segs + j))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat)


def _drum_radius(z):
    """Outer radius of the main drum, used to seat bands and openings."""
    if z <= 2.8:
        return 11.45 + (2.8 - z) * 0.60 / 8.8
    if z <= 14.3:
        return 11.45 - (z - 2.8) * 0.20 / 11.5
    if z <= 14.55:
        return 11.40
    if z <= 15.05:
        return 11.32
    if z <= 25.4:
        return 11.22 - (z - 15.05) * 0.14 / 10.35
    return 11.08


def _band(m, z0, z1, extra, mat, segs):
    section(m, 0.0, 0.0, [
        (z0, _drum_radius(z0) + extra),
        (z1, _drum_radius(z1) + extra),
    ], mat, segs)


def _window(m, ang, z0, h, w, r, mats, lod, framed=True):
    _radial_box(m, r - 0.02, ang, z0, z0 + h, w, 0.26, mats["dark"])
    if not framed or lod == 2:
        return
    # Dressed stone sill, lintel and jambs around the recessed opening.
    _radial_box(m, r + 0.03, ang, z0 - 0.14, z0, w + 0.34, 0.32, mats["trim"])
    _radial_box(m, r + 0.03, ang, z0 + h, z0 + h + 0.20, w + 0.34, 0.32, mats["trim"])
    half = 0.5 * w + 0.10
    for side in (-1.0, 1.0):
        _radial_box(m, r + 0.03, ang + side * half / r,
                    z0, z0 + h + 0.06, 0.20, 0.32, mats["trim"])
    if lod == 0:
        # Three stepped voussoirs read as a shallow arched head at LOD0.
        for k, (dz, ww) in enumerate(((0.22, w * 0.72), (0.40, w * 0.44), (0.55, w * 0.22))):
            _radial_box(m, r + 0.03, ang, z0 + h + dz, z0 + h + dz + 0.16,
                        ww, 0.30, mats["light"])


def _machicolation(m, segs, mats, lod):
    """Corbelled collar, main parapet walk, pointed merlons and embrasures."""
    # Stepped corbel table carrying the overhanging fighting gallery.
    section(m, 0.0, 0.0, [
        (25.40, _drum_radius(25.40)),
        (25.75, 11.26),
        (26.25, 11.55),
        (26.75, 11.78),
        (27.15, 11.86),
        (27.30, 11.78),
    ], mats["trim"], segs)

    if lod == 0:
        n_corb = 36
        for k in range(n_corb):
            a = math.tau * k / n_corb
            # Bracket block and dark shadow under each machicolation arch.
            _radial_box(m, 11.40, a, 24.75, 26.95, 0.62, 0.86, mats["trim"])
            a_mid = a + math.pi / n_corb
            _radial_box(m, 11.36, a_mid, 25.45, 26.70, 1.00, 0.42, mats["dark"])

    # Paved circular fighting deck and outer walk.
    section(m, 0.0, 0.0, [(27.08, 11.42), (27.36, 11.42)], mats["deck"], segs)
    if lod < 2:
        for k in range(24):
            a = math.tau * (k + 0.5) / 24
            _radial_box(m, 9.74, a, 27.36, 27.39, 0.10, 3.36, mats["trim"])

    # Hollow brick-and-stone parapet breastwork with a dressed stone coping.
    _hollow_cyl(m, 27.30, 28.28, 11.78, 10.85, mats["brick"], segs)
    _band(m, 28.26, 28.46, 0.72, mats["trim"], segs)

    # Deep stepped / pointed merlons with terracotta caps.
    n_merl = (24, 16, 12)[lod]
    for k in range(n_merl):
        a = math.tau * k / n_merl
        _radial_box(m, 11.34, a, 28.44, 28.86, 2.00, 0.98, mats["brick"])
        _radial_box(m, 11.34, a, 28.86, 29.18, 1.42, 0.98, mats["brick_dk"])
        _radial_box(m, 11.34, a, 29.18, 29.35, 0.78, 0.98, mats["trim"])

    # Arched cannon / musket embrasures between the merlons at the main walk.
    if lod < 2:
        n_emb = (16, 10, 0)[lod]
        for k in range(n_emb):
            a = math.tau * (k + 0.5) / n_emb
            _radial_box(m, 11.72, a, 27.50, 28.22, 1.10, 0.28, mats["dark"])
            _radial_box(m, 11.74, a, 28.22, 28.36, 0.76, 0.28, mats["dark"])
            if lod == 0:
                _radial_box(m, 11.76, a, 27.36, 27.52, 1.42, 0.34, mats["trim"])
                _radial_box(m, 11.76, a, 28.34, 28.46, 1.06, 0.34, mats["trim"])


def _upper_turret(m, segs, mats, lod):
    """Stepped lookout turret with radial loopholes and a conical stone roof."""
    t_segs = (24, 16, 10)[lod]
    section(m, 0.0, 0.0, [
        (27.30, 6.15),
        (30.90, 5.98),
        (31.35, 6.05),
        (31.65, 5.92),
        (31.95, 6.24),   # corbelled gallery cornice
        (32.12, 6.08),
    ], mats["upper"], t_segs)

    # Recessed loopholes on the turret drum.
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8.0 + 0.12
            _radial_box(m, 6.00, a, 29.25, 31.05, 0.92, 0.24, mats["dark"])
            if lod == 0:
                _radial_box(m, 6.02, a, 29.08, 29.24, 1.22, 0.28, mats["trim"])
                _radial_box(m, 6.02, a, 31.04, 31.18, 1.10, 0.28, mats["trim"])

    # Stepped stone conical roof covering the whole turret, closing at 33.9 m.
    section(m, 0.0, 0.0, [
        (32.08, 6.05),
        (32.55, 5.15),
        (33.05, 3.65),
        (33.50, 1.85),
        (33.78, 0.70),
        (33.92, 0.10),
    ], mats["trim"], (20, 14, 10)[lod])
    if lod < 2:
        for zz, rr in ((32.45, 5.35), (32.95, 3.85), (33.45, 1.95)):
            section(m, 0.0, 0.0, [(zz, rr + 0.05), (zz + 0.09, rr + 0.05)],
                    mats["brick_dk"], (20, 14, 10)[lod])
    # Small stone finial.
    section(m, 0.0, 0.0, [(33.88, 0.24), (33.95, 0.06)], mats["light"], (10, 8, 6)[lod])


def build(m, lod):
    mats = make_materials()
    segs = (36, 24, 14)[lod]

    # --- 1. Battered Plinth Footing (z = -6.0 .. +2.8, r = 12.05 .. 11.45 m) ---
    section(m, 0.0, 0.0, [
        (BASE, 12.05),
        (-4.60, 12.02),
        (-2.20, 11.92),
        (0.0, 11.78),
        (2.8, 11.45),
    ], mats["plinth"], segs)
    # Stepped rock-cut footing rings and a dark sea-washed waterline band.
    _band(m, -5.55, -5.25, 0.02, mats["trim"], segs)
    _band(m, -4.25, -4.00, 0.015, mats["trim"], segs)
    _band(m, -1.55, -0.55, 0.01, mats["wet"], segs)
    if lod == 0:
        # Vertical rock-cut striations and weathering patches around the base.
        for k in range(24):
            a = math.tau * (k + 0.35) / 24
            _radial_box(m, 11.82, a, -5.8, -0.9, 0.26, 0.34, mats["plinth"])
        for k, (a, z0, z1, w) in enumerate((
                (0.9, -3.8, -1.4, 2.2), (2.4, -4.9, -3.1, 1.8),
                (4.3, -2.6, -0.7, 2.6), (5.6, -5.4, -4.0, 1.6))):
            _radial_box(m, 11.90, a, z0, z1, w, 0.16, mats["wet"])

    # --- 2. Lower Stone Drum (z = 2.8 .. 14.4) + Mid-Height Stone Torus Stringcourse ---
    section(m, 0.0, 0.0, [
        (2.8, 11.45),
        (14.3, 11.25),
    ], mats["lower"], segs)
    if lod < 2:
        # Alternate dressed ashlar courses and thin brick lacing bands.
        for z0, z1, mat, extra in (
                (4.55, 4.72, mats["trim"], 0.04),
                (6.35, 6.49, mats["brick_dk"], 0.05),
                (8.05, 8.22, mats["trim"], 0.04),
                (9.95, 10.09, mats["brick_dk"], 0.05),
                (11.85, 12.02, mats["trim"], 0.04),
                (13.25, 13.39, mats["brick_dk"], 0.05)):
            _band(m, z0, z1, extra, mat, segs)
    section(m, 0.0, 0.0, [
        (14.3, 11.25),
        (14.55, 11.62),
        (14.85, 11.62),
        (15.05, 11.22),
    ], mats["trim"], segs)

    # --- 3. Upper Weathered Buff-Limestone Drum (z = 15.05 .. 25.4 m) ---
    section(m, 0.0, 0.0, [
        (15.05, 11.22),
        (25.4, 11.08),
    ], mats["upper"], segs)
    if lod < 2:
        for z0, z1, mat, extra in (
                (16.35, 16.48, mats["brick_dk"], 0.045),
                (18.10, 18.26, mats["trim"], 0.04),
                (19.75, 19.88, mats["brick_dk"], 0.045),
                (21.45, 21.61, mats["trim"], 0.04),
                (23.15, 23.28, mats["brick_dk"], 0.045),
                (24.65, 24.81, mats["trim"], 0.04)):
            _band(m, z0, z1, extra, mat, segs)
        # Irregular weathered repair patches, seated on the drum surface.
        for a, z0, z1, w in (
                (0.75, 16.6, 19.4, 2.4), (2.75, 20.1, 22.8, 3.0),
                (4.20, 15.8, 18.2, 2.0), (5.35, 22.7, 24.7, 2.3)):
            _radial_box(m, _drum_radius(0.5 * (z0 + z1)) - 0.02,
                        a, z0, z1, w, 0.16, mats["light"])

    # Recessed arched embrasure windows in 4 staggered tiers around the drum (LODO/1)
    if lod < 2:
        tiers = [
            (9.2, 1.35, 1.85, 11.35, 8, 0.0),
            (16.8, 1.25, 1.75, 11.22, 10, 0.31),
            (20.6, 1.25, 1.75, 11.16, 10, 0.0),
            (23.5, 1.20, 1.55, 11.12, 10, 0.31),
        ]
        for z_w, ww, wh, rw, nw, ph in tiers:
            for k in range(nw):
                a = ph + math.tau * k / nw
                _window(m, a, z_w, wh, ww, rw + 0.08, mats, lod)

        # Larger cannon embrasures below the machicolation collar.
        for k in range(6):
            a = math.tau * k / 6.0 + 0.22
            _window(m, a, 24.15, 1.30, 1.55, 11.10, mats, lod)

    # --- 3b. Recessed arched waterfront portal with stone voussoirs ---
    portal_a = 0.5
    threshold_z = 0.0
    _radial_box(m, 11.66, portal_a, threshold_z, 2.70, 2.30, 0.50, mats["dark"])
    for dz, ww in ((2.70, 1.90), (3.02, 1.42), (3.30, 0.86), (3.52, 0.34)):
        _radial_box(m, 11.66, portal_a, dz, dz + 0.32, ww, 0.50, mats["dark"])
    # Stone jambs, threshold and radiating voussoir blocks.
    for side in (-1.0, 1.0):
        _radial_box(m, 11.70, portal_a + side * 1.20 / 11.66,
                    0.0, 3.05, 0.34, 0.54, mats["trim"])
    _radial_box(m, 11.70, portal_a, -0.02, 0.24, 2.90, 0.60, mats["trim"])
    if lod < 2:
        for k in range(9):
            t = math.pi * (k + 0.5) / 9.0
            off = 1.38 * math.cos(t) / 11.66
            zz = 2.72 + 1.15 * math.sin(t)
            _radial_box(m, 11.70, portal_a + off, zz, zz + 0.30, 0.34, 0.54,
                        mats["light"])

    # --- 4. Machicolation Corbel Ring & Crenellated Main Parapet ---
    _machicolation(m, segs, mats, lod)

    # --- 5. Upper Lookout Turret ---
    _upper_turret(m, segs, mats, lod)


if __name__ == "__main__":
    export("white-tower-thessaloniki", SIZE, build)
