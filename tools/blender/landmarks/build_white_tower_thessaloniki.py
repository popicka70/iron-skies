"""White Tower of Thessaloniki (Lefkos Pyrgos) — mid-1944 state (spec 0010 R26, greece-1944).

Ottoman coastal fortification tower (c. 1535) on the Thessaloniki waterfront
promenade; outer low chemise wall demolished in 1917, leaving the iconic
freestanding cylindrical tower intact throughout mid-1944 (plain historic
masonry exterior; no flagpole or regime banners).

Dimensions & features (verified against CC BY 2.0 `White Tower, Thessaloniki
2013.jpg` and OSM way/730026417, 24.23 x 24.16 m, height 33.9 m):
  - Battered stone plinth base (r = 12.0 m -> 11.45 m, z = -6.0..+2.8 m)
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
        "brick": material("WTBattlementBrick", (0.31, 0.175, 0.105), 0.91),
        "deck": material("WTDeckStone", (0.21, 0.175, 0.13), 0.93),
        "dark": material("WTEmbrasure", (0.04, 0.038, 0.042), 0.86),
    }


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


def build(m, lod):
    mats = make_materials()
    segs = (36, 24, 14)[lod]

    # --- 1. Battered Plinth Footing (z = -6.0 .. +2.8, r = 12.05 .. 11.45 m) ---
    section(m, 0.0, 0.0, [
        (BASE, 12.05),
        (0.0, 12.00),
        (2.8, 11.45),
    ], mats["plinth"], segs)

    # --- 2. Lower Stone Drum (z = 2.8 .. 14.4) + Mid-Height Stone Torus Stringcourse ---
    section(m, 0.0, 0.0, [
        (2.8, 11.45),
        (14.3, 11.25),
    ], mats["lower"], segs)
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

    # Recessed arched embrasure windows in 4 staggered tiers around the drum (LOD0/1)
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
                _radial_box(m, rw + 0.08, a, z_w, z_w + wh, ww, 0.24, mats["dark"])
        # Ground-level arched entrance portal on the landward side
        _radial_box(m, 11.65, 0.5, 0.0, 3.6, 2.2, 0.45, mats["dark"])

    # --- 4. Projecting Machicolation Corbel Ring & Crenellated Main Parapet (z = 25.0 .. 29.0) ---
    # Corbelled overhang ledge (z = 25.4 .. 27.3, stepping out from r = 11.08 to r = 11.78)
    section(m, 0.0, 0.0, [
        (25.4, 11.08),
        (26.4, 11.58),
        (27.3, 11.78),
    ], mats["trim"], segs)

    # Individual arched machicolation corbel brackets & dark shadow arches between them (LOD0)
    if lod == 0:
        n_corb = 36
        for k in range(n_corb):
            a = math.tau * k / n_corb
            _radial_box(m, 11.45, a, 24.8, 26.9, 0.55, 0.85, mats["trim"])
            # Dark shadow recess under each machicolation arch
            a_mid = a + math.pi / n_corb
            _radial_box(m, 11.42, a_mid, 25.4, 26.6, 0.95, 0.40, mats["dark"])

    # Paved circular fighting deck at z = 27.3 m
    section(m, 0.0, 0.0, [(27.1, 11.4), (27.35, 11.4)], mats["deck"], segs)

    # Hollow crenellated main parapet breastwork (z = 27.3 .. 28.25 m)
    _hollow_cyl(m, 27.3, 28.25, 11.78, 10.85, mats["brick"], segs)
    # 24 rectangular brick-and-stone merlons rising to z = 29.3 m
    n_merl = (24, 16, 12)[lod]
    for k in range(n_merl):
        a = math.tau * k / n_merl
        _radial_box(m, 11.32, a, 28.25, 29.35, 1.85, 0.94, mats["brick"])

    # --- 5. Concentric Upper Lookout Turret (r = 6.0 m, z = 27.3 .. 33.9 m) ---
    t_segs = (24, 16, 10)[lod]
    section(m, 0.0, 0.0, [
        (27.3, 6.15),
        (32.5, 5.95),
        (32.85, 6.22),
    ], mats["upper"], t_segs)
    # Recessed turret windows (LOD0/1)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8.0
            _radial_box(m, 6.06, a, 29.2, 31.1, 0.95, 0.22, mats["dark"])
    # Upper turret roof deck & crenellated parapet crown to 33.9 m
    section(m, 0.0, 0.0, [(32.6, 5.85), (32.85, 5.85)], mats["deck"], t_segs)
    _hollow_cyl(m, 32.85, 33.45, 6.22, 5.55, mats["brick"], t_segs)
    n_tm = (14, 10, 0)[lod]
    for k in range(n_tm):
        a = math.tau * k / n_tm
        _radial_box(m, 5.88, a, 33.45, 33.95, 1.45, 0.68, mats["brick"])


if __name__ == "__main__":
    export("white-tower-thessaloniki", SIZE, build)
