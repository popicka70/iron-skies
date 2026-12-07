"""Palermo Cathedral (Cattedrale di Palermo), Sicily — mid-1944 state (spec 0010, med-islands-1944).

1185 Arab-Norman cathedral founded by Archbishop Walter Ophamil (Gualtiero Offamilio),
enriched with the 1453 Catalan-Gothic South Porch (Portico Meridionale), four slender
medieval-Gothic corner towers (~42 m), crenellated Arab-Norman rooflines, three inlaid
Norman east apses, and Ferdinando Fuga's monumental 1781-1801 Neoclassical crossing dome
(~56.8 m apex) and flanking majolica-tiled side-chapel cupolas.

Published dimensions & mid-1944 state:
- Footprint: 111.07 x 47.97 m (way/49750033, 4,461.9 m2; published ~102 x 40 m main church).
- Crenellated nave/transept ~24-26 m; four corner towers ~42 m; Fuga crossing dome ~56.8 m.
- Mid-1944 state: Palermo was heavily bombed in spring/summer 1943 before Operation Husky
  and taken by US 7th Army on 22 July 1943; unlike the Chiesa del Gesu, Palermo Cathedral
  escaped structural collapse with minor blast/shrapnel damage, modelled standing in warm
  golden-ochre Sicilian limestone with unlit dark windows.

OSM anchor: way/49750033 in isole-261204.osm.pbf (oriented envelope 111.067 x 47.973 m,
long edge bearing 45.3491 deg: -X WSW west front, +X ENE east apse, -Y SSE Piano della
Cattedrale with the projecting Catalan-Gothic South Porch, +Y NNW Via Incoronazione).
Height source: europe-30m-tiles-1944 (33.61..40.27 m MSL, 6.66 m slope; Grade marker at
H_max (3.40, 23.99) with -10 m limestone footings — no black max_skirt).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_palermo_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import dome, pediment, section

SIZE = (111.067, 47.973)
BASE = -10.0  # covers the 6.66 m slope across the 111 m cathedral (33.61..40.27 m MSL)


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], mat_gable)
    m.add_faces(start, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


def _crenellation_row_x(m, x0, x1, y, z0, mat, lod, *, step=2.8):
    """Characteristic Arab-Norman pointed triangular/stepped merlons along roofline."""
    if lod == 2:
        _box(m, x0, x1, y - 0.35, y + 0.35, z0, z0 + 1.0, mat)
        return
    n = max(2, int((x1 - x0) / step))
    dx = (x1 - x0) / n
    for i in range(n):
        cx = x0 + (i + 0.5) * dx
        m.block(cx, y, z0, dx * 0.58, 0.65, 1.35, mat, top=(dx * 0.14, 0.35))


def _crenellation_row_y(m, x, y0, y1, z0, mat, lod, *, step=2.8):
    if lod == 2:
        _box(m, x - 0.35, x + 0.35, y0, y1, z0, z0 + 1.0, mat)
        return
    n = max(2, int((y1 - y0) / step))
    dy = (y1 - y0) / n
    for i in range(n):
        cy = y0 + (i + 0.5) * dy
        m.block(x, cy, z0, 0.65, dy * 0.58, 1.35, mat, top=(0.35, dy * 0.14))


def _corner_tower(m, cx, cy, z_base, h_parapet, h_spire, stone, stone_dark, trim, void, lod, *, clock_south=False):
    """Slender Arab-Norman / Gothic corner tower with mullioned belfry and 4 spirelets + central spire."""
    # Lower square shaft (z_base -> z_base + 23 m, 7.6 x 7.6 m)
    _box(m, cx - 3.8, cx + 3.8, cy - 3.8, cy + 3.8, BASE, 0.0, stone_dark)
    _box(m, cx - 3.8, cx + 3.8, cy - 3.8, cy + 3.8, 0.0, 23.0, stone)
    _box(m, cx - 4.1, cx + 4.1, cy - 4.1, cy + 4.1, 22.6, 23.5, trim)
    # Recessed gothic belfry stage (23.5 -> h_parapet, 6.2 x 6.2 m)
    _box(m, cx - 3.1, cx + 3.1, cy - 3.1, cy + 3.1, 23.5, h_parapet, stone)
    _box(m, cx - 3.4, cx + 3.4, cy - 3.4, cy + 3.4, h_parapet - 0.5, h_parapet + 0.5, trim)
    if lod < 2:
        # Mullioned belfry windows on all 4 faces
        _box(m, cx - 3.25, cx + 3.25, cy - 1.15, cy + 1.15, 25.5, h_parapet - 2.0, void)
        _box(m, cx - 1.15, cx + 1.15, cy - 3.25, cy + 3.25, 25.5, h_parapet - 2.0, void)
        # Circular clock on SE tower (ref palermo_10_ccby.jpg!)
        if clock_south:
            pts_c = [(cx + 1.55 * math.cos(a), cy - 3.92, 18.8 + 1.55 * math.sin(a))
                     for a in (math.tau * i / 12 for i in range(12))]
            m.prism([(x, cy - 3.70, z) for x, _, z in pts_c], pts_c, trim)
        # 4 corner Gothic spirelets framing the central spire (ref palermo_ml_ccby.jpg!)
        for dx_s in (-2.55, 2.55):
            for dy_s in (-2.55, 2.55):
                section(m, cx + dx_s, cy + dy_s, [
                    (h_parapet + 0.3, 0.65),
                    (h_parapet + 2.4, 0.52),
                    (h_parapet + 5.6, 0.10),
                ], trim, 4, math.pi / 4)
    # Central octagonal Gothic spire rising to h_spire (~42.5 m)
    section(m, cx, cy, [
        (h_parapet + 0.4, 2.15),
        (h_parapet + 3.0, 1.85),
        (h_spire, 0.12),
    ], trim if lod < 2 else stone, (8, 6, 4)[lod], math.pi / 8)


def _side_cupola(m, cx, cy, z0, stone, trim, tile_mat, void, lod):
    """Small baroque majolica-tiled side-chapel cupola with pale lantern (ref palermo_ml_ccby.jpg)."""
    if lod == 2:
        return
    sides = (12, 8, 6)[lod]
    # Low tiled saucer dome
    section(m, cx, cy, [
        (z0, 3.1), (z0 + 1.4, 2.7), (z0 + 2.6, 1.5), (z0 + 3.0, 1.1),
    ], tile_mat, sides)
    # Pale lantern drum + mini-cupola
    section(m, cx, cy, [
        (z0 + 2.9, 1.15), (z0 + 4.4, 1.15), (z0 + 5.3, 0.72), (z0 + 5.8, 0.12),
    ], trim, 8, math.pi / 8)
    if lod == 0:
        section(m, cx, cy, [(z0 + 3.2, 1.18), (z0 + 4.1, 1.18)], void, 8, math.pi / 8)


def build(mesh, lod):
    # Warm golden-ochre Sicilian limestone/calcarenite calibrated in linear RGB for noon sun
    stone = material("Palermo golden calcarenite", (0.42, 0.28, 0.14), 0.89)
    stone_dark = material("Weathered plinth limestone", (0.27, 0.18, 0.09), 0.93)
    trim = material("Carved Arab-Norman trim", (0.50, 0.35, 0.19), 0.85)
    lava = material("Volcanic lava-stone inlay", (0.16, 0.13, 0.10), 0.92)
    roof_tile = material("Sicilian terracotta roof", (0.30, 0.11, 0.05), 0.86)
    lead_dome = material("Fuga lead-zinc cupola", (0.32, 0.34, 0.35), 0.62, 0.28)
    majolica = material("Majolica green-ochre cupola", (0.24, 0.28, 0.17), 0.72)
    bronze = material("Iron-bronze cross finial", (0.14, 0.13, 0.12), 0.55, 0.45)
    void = material("Unlit Gothic lancet recess", (0.045, 0.040, 0.035), 0.96, double_sided=True)

    # 1. Main Nave & Choir spine (centred at y = +2.2 m matching east apse axis!)
    # x = -50.0..+42.5, y = -7.2..+11.6, wall 22.8 m, terracotta pitched roof to 25.8 m
    _box(mesh, -50.0, 42.5, -7.2, 11.6, BASE, 0.0, stone_dark)
    _box(mesh, -50.0, 42.5, -7.2, 11.6, 0.0, 22.8, stone)
    _gable_roof_x(mesh, -49.5, 42.0, -7.0, 11.4, 22.6, 25.8, roof_tile, stone)
    _crenellation_row_x(mesh, -48.5, 41.5, -7.1, 22.8, trim, lod)
    _crenellation_row_x(mesh, -48.5, 41.5, 11.5, 22.8, trim, lod)

    # 2. West Front projecting portal gable (-X = -55.4..-49.4, y = -4.9..+13.4, ref OSM v02..v05)
    _box(mesh, -55.4, -49.4, -4.9, 13.4, BASE, 21.8, stone)
    _box(mesh, -55.5, -49.3, -5.0, 13.5, 21.6, 22.4, trim)
    if lod < 2:
        # Pointed Gothic west portal + rose/lancet window above
        _box(mesh, -55.55, -55.1, 0.4, 5.2, 0.0, 8.2, void)
        _box(mesh, -55.55, -55.1, 1.2, 4.4, 11.5, 17.6, void)
        # West front triangular gable
        f_w = lambda u, v, p: (-55.4 - p, 2.8 + u, v)
        pediment(mesh, f_w, 7.2, 22.2, 5.2, stone, trim, depth=0.6)

    # 3. Side Chapel Aisles (south y = -20.5..-7.2, north y = +11.6..+23.8, z = 0..13.5 m)
    # South aisle (-Y, facing Piano della Cattedrale, x = -49.6..+52.0)
    _box(mesh, -49.6, 42.6, -20.5, -7.2, BASE, 0.0, stone_dark)
    _box(mesh, -49.6, 42.6, -20.5, -7.2, 0.0, 13.4, stone)
    _crenellation_row_x(mesh, -49.0, 42.0, -20.4, 13.4, trim, lod)
    # SE Sacristy extension matching OSM v13..v16 (x = 42.6..55.4, y = -22.5..-14.4)
    _box(mesh, 42.6, 55.4, -22.5, -14.4, BASE, 12.6, stone)
    _crenellation_row_x(mesh, 42.8, 55.2, -22.4, 12.6, trim, lod)
    # North aisle (+Y, x = -51.6..+30.4, y = +11.6..+23.8; steps in at NE x = 30.4..41.7, y = +11.6..+18.4)
    _box(mesh, -51.6, 30.4, 11.6, 23.8, BASE, 0.0, stone_dark)
    _box(mesh, -51.6, 30.4, 11.6, 23.8, 0.0, 13.4, stone)
    _crenellation_row_x(mesh, -51.0, 30.0, 23.7, 13.4, trim, lod)
    _box(mesh, 30.4, 41.7, 11.6, 18.4, BASE, 13.4, stone)

    # 4. Famous Catalan-Gothic South Porch (Portico Meridionale, 1453: x = -38.7..-19.9, y = -23.9..-20.4)
    _box(mesh, -38.7, -19.9, -23.9, -20.2, BASE, 14.2, trim)
    # Three grand pointed Catalan-Gothic arches facing -Y onto Piano della Cattedrale (ref palermo_10_ccby.jpg!)
    if lod < 2:
        for ax in (-35.2, -29.3, -23.4):
            _box(mesh, ax - 1.9, ax + 1.9, -24.05, -20.8, 0.0, 10.6, void)
    # Carved triangular porch pediment gable (z = 14.2..20.5 m)
    f_south = lambda u, v, p: (-29.3 + u, -23.9 - p, v)
    pediment(mesh, f_south, 9.4, 14.2, 6.2, trim, stone, depth=0.65)

    # 5. Crenellated Transept Block (x = +13.5..+31.5, y = -21.8..+23.6, rising to 24.4 m!)
    _box(mesh, 13.5, 31.5, -21.8, 23.6, BASE, 24.4, stone)
    _crenellation_row_x(mesh, 13.8, 31.2, -21.7, 24.4, trim, lod)
    _crenellation_row_x(mesh, 13.8, 31.2,  23.5, 24.4, trim, lod)
    _crenellation_row_y(mesh, 13.6, -21.5, 23.3, 24.4, trim, lod)
    _crenellation_row_y(mesh, 31.4, -21.5, 23.3, 24.4, trim, lod)
    if lod < 2:
        # Arab-Norman blind arcade piers & dark recessed lancets on N/S transept ends (ref palermo_ml_ccby.jpg)
        for ty_tr, sgn in ((-21.8, -1), (23.6, 1)):
            for tx_p in (14.6, 19.8, 25.2, 30.4):
                _box(mesh, tx_p - 0.5, tx_p + 0.5, ty_tr - 0.35, ty_tr + 0.35, 10.0, 23.8, trim)
            for tx_w in (17.2, 22.5, 27.8):
                _box(mesh, tx_w - 1.1, tx_w + 1.1, ty_tr + sgn * 0.05, ty_tr + sgn * 0.28, 12.5, 18.8, void)
            _box(mesh, 13.4, 31.6, ty_tr - 0.30, ty_tr + 0.30, 10.0, 10.7, trim)

    # 6. Small Majolica-Tiled Side-Chapel Cupolas lining both aisles (ref palermo_ml_ccby.jpg!)
    for cx_cup in (-42.0, -34.0, -14.0, -5.5, 3.0, 9.5):
        _side_cupola(mesh, cx_cup, -13.8, 13.4, stone, trim, majolica, void, lod)
        _side_cupola(mesh, cx_cup,  17.6, 13.4, stone, trim, majolica, void, lod)

    # 7. Three Semicircular Arab-Norman East Apses (+X = +42.5..+51.0 m, matching OSM v18..v22!)
    # Central main apse (centred at x=42.5, y=+2.5, r=8.4 m, height 23.5 m with lava-stone inlay bands!)
    apse_sides = (16, 10, 6)[lod]
    section(mesh, 42.5, 2.5, [(BASE, 8.45), (0.0, 8.45), (23.2, 8.45), (24.0, 8.70)], stone, apse_sides)
    section(mesh, 42.5, 2.5, [(24.0, 8.50), (26.2, 0.4)], roof_tile, apse_sides)
    if lod < 2:
        # Dark volcanic lava-stone Arab-Norman geometric inlay rings on east apse
        for zb in (8.0, 14.5, 20.5):
            section(mesh, 42.5, 2.5, [(zb, 8.58), (zb + 1.2, 8.58)], lava, apse_sides)
    # Flanking smaller side apses (NE y=+13.5, SE y=-8.5)
    for ay in (-8.5, 13.5):
        section(mesh, 41.5, ay, [(BASE, 4.4), (16.5, 4.4), (17.2, 4.6)], stone, (12, 8, 6)[lod])
        section(mesh, 41.5, ay, [(17.2, 4.5), (18.8, 0.3)], roof_tile, (12, 8, 6)[lod])

    # 8. Four Iconic Slender Arab-Norman / Gothic Corner Towers (h_parapet = 33.5 m, spire = 42.8 m)
    _corner_tower(mesh, -47.2,  19.8, 0.0, 33.5, 42.8, stone, stone_dark, trim, void, lod)
    _corner_tower(mesh, -45.6, -16.6, 0.0, 33.5, 42.8, stone, stone_dark, trim, void, lod)
    _corner_tower(mesh,  37.6,  14.8, 0.0, 33.5, 42.8, stone, stone_dark, trim, void, lod)
    _corner_tower(mesh,  38.6, -17.4, 0.0, 33.5, 42.8, stone, stone_dark, trim, void, lod, clock_south=True)

    # 9. Ferdinando Fuga's Monumental Neoclassical Crossing Dome (1781-1801, 56.8 m apex!)
    dx, dy = 22.5, 2.2
    # Tall ochre cylindrical drum (z = 24.0..39.0 m, r = 9.2 m)
    drum_sides = (24, 16, 10)[lod]
    section(mesh, dx, dy, [
        (24.0, 9.7),
        (25.2, 9.2),
        (37.6, 9.2),
        (38.4, 10.0),  # bold projecting Neoclassical cornice
        (39.4, 9.6),
    ], stone, drum_sides)
    if lod < 2:
        # 8 pedimental rectangular drum windows + paired Corinthian pilasters (ref palermo_ml_ccby.jpg!)
        for i in range(8):
            a = math.tau * i / 8.0
            ca, sa = math.cos(a), math.sin(a)
            wx, wy = dx + 9.28 * ca, dy + 9.28 * sa
            mesh.beam((wx, wy, 28.0), (wx, wy, 34.4), 2.2, void, depth=0.35, sides=4)
            # Paired pilasters between windows
            pa = a + math.pi / 8.0
            pca, psa = math.cos(pa), math.sin(pa)
            for off in (-0.08, 0.08):
                px = dx + 9.48 * math.cos(pa + off)
                py = dy + 9.48 * math.sin(pa + off)
                mesh.beam((px, py, 25.4), (px, py, 37.8), 0.72, trim, depth=0.65, sides=4)

    # Smooth silvery-grey ribbed lead/zinc Neoclassical cupola (z = 39.2..49.6 m, 12 ribs!)
    dome(mesh, dx, dy, 39.2, 8.85, 10.4, lead_dome, trim, lod, ogive=0.88, ribs=12)

    # Golden-ochre circular lantern (z = 49.0..54.5 m) + copper bulb & cross (56.8 m)
    section(mesh, dx, dy, [
        (49.0, 2.55),
        (49.8, 2.25),
        (53.0, 2.25),
        (53.5, 2.65),
        (54.5, 1.35),
        (55.2, 0.25),
    ], trim, (12, 8, 6)[lod])
    if lod < 2:
        section(mesh, dx, dy, [(50.2, 2.29), (52.7, 2.29)], void, (12, 8, 6)[lod])
        section(mesh, dx, dy, [(55.1, 0.55), (55.7, 0.55), (56.0, 0.14)], roof_tile, 8)
        mesh.beam((dx, dy, 55.9), (dx, dy, 57.6), 0.14, bronze, sides=4)
        mesh.beam((dx, dy - 0.65, 56.9), (dx, dy + 0.65, 56.9), 0.12, bronze, sides=4)

    # South aisle blind arcade & small windows (LOD0)
    if lod == 0:
        for wx in (-44.0, -39.0, -15.0, -10.0, -5.0, 0.0, 5.0, 10.0):
            _box(mesh, wx - 0.75, wx + 0.75, -20.6, -20.3, 6.2, 9.8, void)
            _box(mesh, wx - 0.75, wx + 0.75,  23.7,  24.0, 6.2, 9.8, void)


if __name__ == "__main__":
    export("palermo-cathedral", SIZE, build, grade=(3.40, 23.99))
