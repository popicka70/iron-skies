"""Alexander Nevsky Cathedral, Sofia — mid-1944 state (spec 0010, R28).

Neo-Byzantine memorial cathedral by Alexander Pomerantsev, built 1904-1912,
consecrated 1924. 73.5 x 52.2 m, built-up area 3,170 m2; the gold-plated main
dome is 45 m (46.3 m with the cross) and the west bell tower 53 m
(Wikipedia; sofia.bg; cathedral.bg). The pinned OSM way/155447771 measures an
oriented envelope of 75.97 x 58.90 m at a long-edge bearing of 81.51 deg
(+X toward the east apses).

Mid-1944: the cathedral stood, but the Anglo-American raids (worst on
10 January 1944, then 30 March) riddled the copper roof and NW gallery with
shrapnel, destroyed the mosaic tympana and tore the vault/ dome coverings
(bg.wikipedia "Списък на бомбардирани сгради в София"; BTA). The model keeps the
standing, still gilded cathedral with its weathered copper-green roofs; the
surrounding square was burnt out. No regime insignia.

Colour references (PD, shape/colour only): "Saint Alexander Nevsky Cathedral,
Façade from Northeast.jpg", "Belltower of Saint Alexander Nevsky Cathedral.jpg",
"Dome of Saint Alexander Nevsky Cathedral.jpg" (Wikimedia Commons, public
domain). Model and precinct are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 81.5118):
  +X  bears 81.5 deg (ESE, toward the semicircular east apses)
  +Y  bears 351.5 deg (slightly west of north)
  +Z  up from Grade (flat Sofia ground)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_alexander_nevsky_sofia.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (75.97, 58.90)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=True):
    """levels = [(z, radius), ...] from bottom to top."""
    rings = [[(cx + r * math.cos(math.tau * i / segs),
               cy + r * math.sin(math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi), max(0.06, r * math.cos(phi))))
    levels.append((z0 + height, 0.06))
    _lathe(m, cx, cy, levels, segs, mat)


def _cross(m, x, y, z, height, mat, thick=0.55):
    _box(m, x - thick, x + thick, y - thick * 0.32, y + thick * 0.32,
         z, z + height * 0.62, mat)
    _box(m, x - thick * 1.5, x + thick * 1.5, y - thick * 0.32,
         y + thick * 0.32, z + height * 0.38, z + height * 0.58, mat)


def _arcade(m, x0, x1, y, z0, z1, n, mat_wall, mat_void, depth=0.35):
    """A row of blind arched niches on a wall face at y (normal +Y/-Y by sign)."""
    sgn = 1.0 if y >= 0 else -1.0
    for i in range(n):
        cx = x0 + (x1 - x0) * (i + 0.5) / n
        w = (x1 - x0) / n * 0.58
        z_top = z1 - 1.4
        _box(m, cx - w / 2, cx + w / 2, y - 0.1 * sgn, y + 0.16 * sgn,
             z0, z_top - w / 2, mat_void)
        # semicircular head as a small fan of thin boxes (cheap arch)
        _box(m, cx - w / 2, cx + w / 2, y - 0.1 * sgn, y + 0.16 * sgn,
             z_top - w / 2, z_top, mat_void)


def build(m, lod):
    # Neo-Byzantine palette: warm cream limestone, pale carved trim, gilded main
    # and belfry domes, weathered copper-green roofs and semi-domes, dark voids.
    stone = material("Cream limestone", (0.54, 0.50, 0.42), 0.86)
    stone_dark = material("Weathered limestone", (0.44, 0.41, 0.35), 0.90)
    trim = material("Pale carved stone trim", (0.66, 0.63, 0.56), 0.80)
    gold = material("Gilded dome", (0.86, 0.63, 0.16), 0.34, 0.85)
    copper = material("Weathered copper roof", (0.19, 0.42, 0.33), 0.72)
    copper_dark = material("Dark copper roof", (0.13, 0.30, 0.25), 0.78)
    void = material("Window void", (0.045, 0.045, 0.043), 0.95)
    door = material("Red-brown bronze door", (0.20, 0.09, 0.055), 0.70, 0.15)

    z_eave = 17.5
    z_aisle = 12.5
    z_base = -3.0          # footings; flat Sofia ground (GLO-90 ~550 m MSL)
    segs_hi = 24 if lod == 0 else (14 if lod == 1 else 8)

    # ---- 1. Main massing: cruciform body as OBB-aligned blocks (ring frame) ----
    # Core nave/transept block
    _box(m, -30.0, 16.0, -20.0, 20.0, z_base, z_eave, stone)
    # North and south transept arms (the ring reaches y ~ +/-29)
    _box(m, -2.0, 10.0, 20.0, 28.6, z_base, z_eave, stone)
    _box(m, -2.0, 10.0, -28.6, -20.0, z_base, z_eave, stone)
    # Lower side chapels running back from the transept (ring y ~ +/-27)
    _box(m, -30.0, -6.0, 20.0, 26.6, z_base, z_aisle, stone_dark)
    _box(m, -30.0, -6.0, -26.6, -20.0, z_base, z_aisle, stone_dark)
    # West porch / bell-tower base block
    _box(m, -38.0, -30.0, -10.5, 10.5, z_base, 15.0, stone)
    # East body before the apse
    _box(m, 16.0, 26.0, -24.0, 24.0, z_base, z_eave, stone)
    # East apse (half-octagon prism)
    apse = [(26.0, -20.0), (31.5, -18.0), (35.5, -10.5), (38.0, 0.0),
            (35.5, 10.5), (31.5, 18.0), (26.0, 20.0)]
    m.prism([(x, y, z_base) for x, y in apse],
            [(x, y, z_eave) for x, y in apse], stone)

    # ---- 2. Cornices and string courses ----
    for x0, x1, y0, y1, z in [
            (-30.0, 16.0, -20.0, 20.0, z_eave - 1.1),
            (16.0, 26.0, -24.0, 24.0, z_eave - 1.1),
            (-2.0, 10.0, 20.0, 28.6, z_eave - 1.1),
            (-2.0, 10.0, -28.6, -20.0, z_eave - 1.1)]:
        _box(m, x0 - 0.35, x1 + 0.35, y0 - 0.35, y1 + 0.35, z, z + 0.8, trim)
    _box(m, -38.3, -29.7, -10.8, 10.8, 14.2, 15.0, trim)
    # Attic band and blind arcading above the main cornice
    _box(m, -30.3, 16.3, -20.3, 20.3, z_eave, z_eave + 1.1, trim)
    _box(m, 15.7, 26.3, -24.3, 24.3, z_eave, z_eave + 1.1, trim)

    # ---- 3. Arcaded wall detail (north/south aisle faces) ----
    if lod <= 1:
        for y, sgn in ((26.6, 1), (-26.6, -1)):
            _arcade(m, -29.0, -7.0, y + 0.05 * sgn, z_base + 3.5, z_aisle - 0.8,
                    9, stone_dark, void)
        # upper nave windows over the aisle roofs, with pale surrounds
        for y, sgn in ((20.0, 1), (-20.0, -1)):
            for cx in (-25.0, -18.0, -11.0, -4.0, 3.0, 10.0):
                _box(m, cx - 1.65, cx + 1.65, y - 0.16 * sgn, y + 0.24 * sgn,
                     13.2, z_eave - 1.1, trim)
                _box(m, cx - 1.4, cx + 1.4, y - 0.12 * sgn, y + 0.2 * sgn,
                     14.0, z_eave - 2.0, void)
        # east block windows
        for cy in (-16.0, -8.0, 0.0, 8.0, 16.0):
            _box(m, 25.9 - 0.2, 26.1, cy - 1.2, cy + 1.2, 6.5,
                 z_eave - 2.5, void)
        # west entrance arcade (three arched portals on the tower front)
        for k in (-3.2, 0.0, 3.2):
            _box(m, -38.0, -37.6, k - 1.2, k + 1.2, z_base + 1.0, 8.5, void)
            _box(m, -38.1, -37.5, k - 1.5, k + 1.5, 8.5, 10.4, trim)

    # ---- 4. Central drum and gilded main dome (45 m apex) ----
    dx, dy = 2.0, 0.0
    _cyl(m, dx, dy, 10.6, z_eave, z_eave + 1.4, segs_hi, trim)
    _cyl(m, dx, dy, 9.6, z_eave + 1.4, 30.4, segs_hi, stone)
    _cyl(m, dx, dy, 10.1, 30.4, 31.6, segs_hi, trim)
    # twelve tall arched drum windows, split by slim colonnettes
    if lod <= 1:
        n = 12
        for i in range(n):
            a = math.tau * i / n
            ca, sa = math.cos(a), math.sin(a)
            wx, wy = dx + 9.62 * ca, dy + 9.62 * sa
            tx, ty = -sa, ca
            hw = 1.15
            m.add([(wx - tx * hw, wy - ty * hw, z_eave + 2.8),
                   (wx + tx * hw, wy + ty * hw, z_eave + 2.8),
                   (wx + tx * hw, wy + ty * hw, 28.2),
                   (wx - tx * hw, wy - ty * hw, 28.2)],
                  [(0, 1, 2, 3)], void)
            if lod == 0:
                for da in (-0.14, 0.14):
                    aa = a + da
                    _cyl(m, dx + 9.9 * math.cos(aa), dy + 9.9 * math.sin(aa),
                         0.28, z_eave + 1.6, 30.0, 6, trim)
    # gilded hemispherical dome, 31.6 -> 45.0 m, plus cross to 46.5
    _dome(m, dx, dy, 9.8, 31.6, 13.4, segs_hi, 10 if lod == 0 else 6, gold)
    _cross(m, dx, dy, 45.0, 1.6, gold, thick=0.45)

    # ---- 5. Green copper semi-domes and roofs ----
    # East apse conch
    _dome(m, 30.0, 0.0, 13.0, z_eave - 0.4, 7.0, segs_hi,
          6 if lod == 0 else 4, copper_dark)
    # Transept conches
    _dome(m, 4.0, 26.0, 7.8, z_eave - 0.3, 5.0, segs_hi,
          6 if lod == 0 else 4, copper)
    _dome(m, 4.0, -26.0, 7.8, z_eave - 0.3, 5.0, segs_hi,
          6 if lod == 0 else 4, copper)
    # Ridged copper roofs over the nave and blocks
    _box(m, -29.0, 15.0, -19.0, 19.0, z_eave, z_eave + 2.6, copper_dark,
         top=(22.0, 4.0))
    _box(m, 17.0, 25.0, -22.0, 22.0, z_eave, z_eave + 2.2, copper_dark,
         top=(10.0, 10.0))
    _box(m, -1.5, 9.5, 20.0, 28.0, z_eave, z_eave + 1.8, copper,
         top=(6.0, 6.0))
    _box(m, -1.5, 9.5, -28.0, -20.0, z_eave, z_eave + 1.8, copper,
         top=(6.0, 6.0))

    # ---- 6. West bell tower (53 m) ----
    tx, ty = -32.6, 0.0
    _box(m, tx - 5.2, tx + 5.2, ty - 5.2, ty + 5.2, z_base, 31.0, stone)
    _box(m, tx - 5.5, tx + 5.5, ty - 5.5, ty + 5.5, 15.0, 15.9, trim)
    _box(m, tx - 5.5, tx + 5.5, ty - 5.5, ty + 5.5, 30.2, 31.0, trim)
    # belfry stage with tall arched openings on four faces
    _box(m, tx - 5.0, tx + 5.0, ty - 5.0, ty + 5.0, 31.0, 41.0, stone)
    if lod <= 1:
        for face in range(4):
            for k in (-2.0, 2.0):
                if face < 2:
                    y = ty + (5.02 if face == 0 else -5.02)
                    _box(m, tx + k - 1.5, tx + k + 1.5, y - 0.2, y + 0.2,
                         32.5, 39.8, void)
                else:
                    x = tx + (5.02 if face == 2 else -5.02)
                    _box(m, x - 0.2, x + 0.2, ty + k - 1.5, ty + k + 1.5,
                         32.5, 39.8, void)
    _box(m, tx - 5.5, tx + 5.5, ty - 5.5, ty + 5.5, 40.4, 41.4, trim)
    _cyl(m, tx, ty, 4.6, 41.4, 42.4, 8, trim)
    _dome(m, tx, ty, 4.6, 42.4, 10.2, 12 if lod == 0 else 8,
          7 if lod == 0 else 4, gold)
    _cross(m, tx, ty, 52.6, 1.3, gold, thick=0.36)

    # ---- 7. Doors and west entrance ----
    _box(m, -30.2, -29.6, -3.0, 3.0, z_base + 1.0, 9.0, door)
    _box(m, -27.0, -20.0, 19.5, 20.2, z_base + 1.0, 10.0, door)


if __name__ == "__main__":
    export("alexander-nevsky-sofia", SIZE, build, grade=(0.0, 0.0))
