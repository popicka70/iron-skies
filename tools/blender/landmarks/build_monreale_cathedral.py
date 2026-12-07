"""Monreale Cathedral (Duomo di Santa Maria Nuova), Sicily — mid-1944 state (spec 0010).

1174-1182 Arab-Norman-Byzantine royal abbey cathedral founded by King William II of
Sicily perched on Monte Caputo (~310 m MSL) above Palermo and the Conca d'Oro:
- Unmistakable asymmetrical twin-tower west facade (ref CC0 Monreale-bjs-1.jpg):
  * North (+Y) stocky Norman tower (~27 m) crowned by a four-arch crenellated open
    bell-cot (campanile a vela, ~31 m) with hanging bronze bells.
  * South (-Y) taller two-stage open-arched Norman bell tower (~39.5 m) with corner
    pinnacles and flat top (original stone spire destroyed by lightning in 1807).
  * Central 1770 pale-stone triple-arched classical West Portico with balustrade,
    below the warm honey-ochre Norman blind-arcaded triangular gable.
- Long Renaissance arcaded North Portico (1547-69, Gagini) along the north flank.
- High terracotta-roofed basilica nave (~25 m) and taller broad eastern Norman
  sanctuary/transept block (~30.5 m; no crossing dome).
- Iconic Arab-Norman triple semicircular east apses (ref PD Monreale_photo_ru_Sibeaster05.jpg)
  decorated with three tiers of dark volcanic lava-stone and honey-limestone interlacing
  pointed blind arches and circular medallions.
- Mid-1944 state: stood intact through 1943 Operation Husky.

OSM anchor: way/82665029 ('Duomo di Monreale') in isole-261204.osm.pbf (4,058.7 m2,
oriented envelope 98.384 x 46.664 m, long edge bearing 61.5641 deg: -X WSW main facade
facing Piazza Guglielmo II, +X ENE triple east apses, +Y NNW Piazza Vittorio Emanuele
with North Portico, -Y SSE Benedictine Cloister).
Height source: europe-30m-tiles-1944 (303.63..309.71 m MSL, 6.08 m hilltop slope;
Grade marker at H_max (9.52, 21.43) with -12 m footings — no black max_skirt).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_monreale_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import pediment, section

SIZE = (98.384, 46.664)
BASE = -12.0  # covers the 6.08 m Monte Caputo slope (303.63..309.71 m MSL) with margin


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


def _gable_roof_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 1, 2), (3, 5, 4), (1, 0, 3, 4)], mat_gable)
    m.add_faces(start, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)


def _build_west_facade(m, lod, stone, stone_dark, trim, pale_marble, lava, bronze, void):
    """Asymmetrical twin-tower Norman west facade & 1770 triple-arch portico (ref monreale_bjs_cc0.jpg)."""
    xf = -49.10
    xb = -35.80

    # 1. North (+Y, left) Stocky Norman Tower (x = -49.1..-36.0, y = +8.8..+22.4, wall to 24.5 m)
    _box(m, xf, xb, 8.8, 22.4, BASE, 0.0, stone_dark)
    _box(m, xf, xb, 8.8, 22.4, 0.0, 24.5, stone)
    _box(m, xf - 0.35, xb + 0.35, 8.5, 22.7, 13.8, 14.5, trim)
    # 4-arch open crenellated bell-cot (campanile a vela) crowning the west rim of north tower!
    _box(m, xf, xf + 2.8, 9.2, 22.0, 24.5, 29.2, stone)
    if lod < 2:
        # 4 arched bell openings + hanging bells + crenellated merlons on top
        for i in range(4):
            by = 10.9 + i * 3.1
            _box(m, xf - 0.15, xf + 2.95, by - 0.85, by + 0.85, 25.0, 28.0, void)
            if lod == 0:
                section(m, xf + 1.4, by, [(26.1, 0.45), (27.1, 0.25)], bronze, 6)
        # Stepped merlons along top of north bell-cot & taller corner turret on far-left (+Y)
        _box(m, xf - 0.1, xf + 3.0, 20.0, 22.2, 29.0, 32.8, trim)
        for i in range(6):
            my = 9.8 + i * 2.0
            _box(m, xf + 0.2, xf + 2.5, my - 0.45, my + 0.45, 29.2, 30.6, trim)
        # Single narrow tall lancet window on lower shaft
        _box(m, xf - 0.15, xf + 0.25, 14.6, 16.4, 15.6, 20.4, void)

    # 2. South (-Y, right) Taller Truncated Norman Bell Tower (x = -49.1..-36.0, y = -21.8..-8.8)
    # Lower fortress base (z = 0..23.5 m, 13.1 x 13.0 m)
    _box(m, xf, xb, -21.8, -8.8, BASE, 0.0, stone_dark)
    _box(m, xf, xb, -21.8, -8.8, 0.0, 23.5, stone)
    _box(m, xf - 0.35, xb + 0.35, -22.1, -8.5, 23.1, 23.9, trim)
    # Upper stepped-in two-tier belfry shaft (z = 23.9..39.2 m, 10.4 x 10.4 m; flat top after 1807 lightning!)
    sx0, sx1, sy0, sy1 = -47.8, -37.4, -20.5, -10.1
    _box(m, sx0, sx1, sy0, sy1, 23.9, 39.2, stone)
    _box(m, sx0 - 0.3, sx1 + 0.3, sy0 - 0.3, sy1 + 0.3, 31.2, 31.9, trim)
    _box(m, sx0 - 0.35, sx1 + 0.35, sy0 - 0.35, sy1 + 0.35, 38.8, 39.6, trim)
    if lod < 2:
        # Lower open pointed arches (z = 25.0..30.2) & upper mullioned twin-lancet arches (z = 32.8..37.6)
        scx, scy = 0.5 * (sx0 + sx1), 0.5 * (sy0 + sy1)
        for z0, z1, hw in ((25.0, 30.2, 1.8), (32.8, 37.6, 2.1)):
            _box(m, sx0 - 0.15, sx1 + 0.15, scy - hw, scy + hw, z0, z1, void)
            _box(m, scx - hw, scx + hw, sy0 - 0.15, sy1 + 0.15, z0, z1, void)
        # 4 corner truncated pinnacles around flat 1807-lightning top (ref monreale_bjs_cc0.jpg!)
        for px in (sx0 + 0.9, sx1 - 0.9):
            for py in (sy0 + 0.9, sy1 - 0.9):
                _box(m, px - 0.85, px + 0.85, py - 0.85, py + 0.85, 39.4, 42.4, trim)

    # 3. Central Facade Bay & 1770 Triple-Arch Classical West Portico (y = -8.8..+8.8)
    # Recessed Norman facade wall behind portico (x = -41.5..-35.8, z = 0..22.5 m)
    _box(m, -41.5, xb, -8.8, 8.8, BASE, 22.5, stone)
    # Central triangular Norman gable (z = 22.5..27.4 m) with lava-stone blind-arcade banding
    f_w = lambda u, v, p: (-41.5 - p, u, v)
    pediment(m, f_w, 8.8, 22.5, 4.9, stone, trim, depth=0.55)
    if lod < 2:
        # Central pointed window above portico + dark lava interlacing band
        _box(m, -41.7, -41.2, -2.0, 2.0, 15.8, 21.0, void)
        _box(m, -41.65, -41.3, -8.4, 8.4, 17.5, 18.4, lava)
        _box(m, -41.65, -41.3, -8.4, 8.4, 21.2, 22.0, lava)

    # 1770 Classical Triple-Arched West Portico in pale limestone/marble (x = -49.0..-41.5, z = 0..13.8 m)
    _box(m, xf, -41.5, -8.8, 8.8, BASE, 0.5, stone_dark)
    # Portico roof & entablature + balustraded parapet (z = 11.4..14.4 m)
    _box(m, xf - 0.4, -41.4, -9.0, 9.0, 11.4, 13.0, pale_marble)
    _box(m, xf - 0.2, -41.5, -8.8, 8.8, 13.0, 14.3, trim)
    # Four classical portico piers/columns framing the 3 round open arches (ref monreale_bjs_cc0.jpg!)
    for py in (-8.0, -2.8, 2.8, 8.0):
        _box(m, xf, xf + 1.8, py - 0.85, py + 0.85, 0.5, 11.4, pale_marble)
    # Shaded vaulted portico interior behind the 3 open arches
    _box(m, xf + 2.2, -41.4, -8.2, 8.2, 0.5, 11.2, void)


def _build_nave_sanctuary_and_apses(m, lod, stone, stone_dark, trim, pale_marble, lava, roof_tile, void):
    """Basilica nave, Gagini North Portico, towering eastern sanctuary, and triple inlaid east apses."""
    # 1. Central Basilica Nave (x = -36.0..+8.5, y = -9.2..+9.2, wall 21.8 m, pitched terracotta roof to 25.6 m)
    _box(m, -36.0, 8.5, -9.2, 9.2, BASE, 0.0, stone_dark)
    _box(m, -36.0, 8.5, -9.2, 9.2, 0.0, 21.8, stone)
    _gable_roof_x(m, -36.0, 8.6, -9.3, 9.3, 21.6, 25.6, roof_tile, stone)

    # 2. Lower Side Aisles (south y = -21.2..-9.2, north y = +9.2..+18.4, wall 12.8 m, shed terracotta roof)
    _box(m, -36.0, 8.5, -21.2, -9.2, BASE, 12.6, stone)
    _box(m, -36.0, 8.5, -21.2, -9.2, 12.6, 13.6, roof_tile)
    _box(m, -36.0, 8.5,   9.2, 18.4, BASE, 12.6, stone)
    _box(m, -36.0, 8.5,   9.2, 18.4, 12.6, 13.6, roof_tile)

    # 3. Gagini Renaissance North Portico (1547-69: +Y = +18.4..+22.8, x = -35.8..+9.5, low arcaded gallery!)
    _box(m, -35.8, 9.5, 18.4, 22.8, BASE, 0.0, stone_dark)
    _box(m, -35.8, 9.5, 18.4, 22.8, 7.6, 8.8, pale_marble)
    _box(m, -35.8, 9.5, 18.4, 22.8, 8.8, 9.8, roof_tile)
    if lod < 2:
        _box(m, -35.4, 9.0, 18.4, 21.6, 0.0, 7.6, void)
        for i in range(11):
            px = -34.5 + i * 4.3
            _box(m, px - 0.45, px + 0.45, 21.8, 22.8, 0.0, 7.8, pale_marble)
        # Nave clerestory pointed windows
        for i in range(7):
            wx = -31.0 + i * 6.0
            for sgn in (-1, 1):
                _box(m, wx - 0.9, wx + 0.9, sgn * 9.1, sgn * 9.4, 15.2, 19.6, void)

    # 4. Towering Eastern Norman Transept & Royal Sanctuary Block (x = +8.5..+40.0, y = -23.1..+22.1)
    # Taller than the nave (no dome!) — walls to 26.8 m, terracotta gable roofs to 30.8 m!
    # Main central sanctuary & transept arm (x = +8.5..+40.0, y = -14.5..+14.5, wall 26.8 m)
    _box(m, 8.5, 40.0, -14.5, 14.5, BASE, 0.0, stone_dark)
    _box(m, 8.5, 40.0, -14.5, 14.5, 0.0, 26.8, stone)
    _gable_roof_x(m, 8.5, 40.1, -14.6, 14.6, 26.6, 30.8, roof_tile, stone)
    # Projecting south & north transept wings (x = +8.5..+39.8 south to y=-23.1, x = +8.5..+36.8 north to y=+22.1)
    _box(m, 8.5, 39.8, -23.1, -14.5, BASE, 24.2, stone)
    _box(m, 8.5, 36.8,  14.5,  22.1, BASE, 24.2, stone)
    _gable_roof_y(m, 8.5, 36.8, -23.1, 22.1, 24.0, 27.6, roof_tile, stone)
    # Small turret/bell-cupola above central sanctuary roof edge (visible top right of monreale_pd.jpg!)
    if lod < 2:
        section(m, 39.2, 2.5, [(26.8, 1.45), (31.5, 1.30), (33.0, 0.15)], trim, 8)
        section(m, 39.2, 2.5, [(28.0, 1.35), (30.4, 1.35)], void, 8)

    # 5. World-Famous Triple Semicircular Arab-Norman East Apses (+X = +39..+49.2 m; ref monreale_pd.jpg!)
    # Central towering semicircular apse matching OSM v08..v14 (centred at x=40.4, y=+2.8, r=8.7 m, z=0..26.5 m)
    c_sides = (20, 12, 8)[lod]
    section(m, 40.4, 2.8, [
        (BASE, 8.8), (0.0, 8.8), (26.2, 8.8), (27.0, 9.1),
    ], stone, c_sides)
    section(m, 40.4, 2.8, [(27.0, 8.9), (29.4, 0.5)], roof_tile, c_sides)
    # Three bold horizontal tiers of dark volcanic lava-stone & limestone geometric Arab-Norman inlay!
    if lod < 2:
        for zb in (6.2, 13.8, 21.4):
            section(m, 40.4, 2.8, [(zb, 8.95), (zb + 1.35, 8.95)], lava, c_sides)
            section(m, 40.4, 2.8, [(zb + 1.35, 8.92), (zb + 2.0, 8.92)], trim, c_sides)

    # Flanking semicircular side apses (south y=-8.2, north y=+13.2, r=5.2 m, height 19.8 m)
    for ay in (-8.2, 13.2):
        s_sides = (14, 10, 6)[lod]
        section(m, 39.2, ay, [
            (BASE, 5.2), (0.0, 5.2), (19.6, 5.2), (20.2, 5.45),
        ], stone, s_sides)
        section(m, 39.2, ay, [(20.2, 5.3), (22.0, 0.35)], roof_tile, s_sides)
        if lod < 2:
            for zb in (6.2, 13.8):
                section(m, 39.2, ay, [(zb, 5.34), (zb + 1.15, 5.34)], lava, s_sides)


def build(mesh, lod):
    # Warm golden-ochre Sicilian limestone calibrated in linear RGB for noon sun + dark lava inlay + terracotta tiles
    stone = material("Monreale honey-ochre limestone", (0.42, 0.29, 0.14), 0.89)
    stone_dark = material("Weathered plinth limestone", (0.27, 0.19, 0.09), 0.93)
    trim = material("Carved Norman cornice stone", (0.50, 0.36, 0.19), 0.85)
    pale_marble = material("Classical portico limestone", (0.50, 0.44, 0.34), 0.84)
    lava = material("Arab-Norman lava-stone inlay", (0.16, 0.13, 0.10), 0.92)
    roof_tile = material("Sicilian terracotta roof", (0.31, 0.12, 0.05), 0.86)
    bronze = material("Hanging bronze bells", (0.15, 0.18, 0.14), 0.58, 0.40)
    void = material("Unlit arch and lancet recess", (0.045, 0.040, 0.035), 0.96, double_sided=True)

    _build_west_facade(mesh, lod, stone, stone_dark, trim, pale_marble, lava, bronze, void)
    _build_nave_sanctuary_and_apses(mesh, lod, stone, stone_dark, trim, pale_marble, lava, roof_tile, void)


if __name__ == "__main__":
    export("monreale-cathedral", SIZE, build, grade=(9.52, 21.43))
