"""Temple of Athena Nike & Pyrgos Bastion, Acropolis — mid-1944 state (spec 0010 R26, greece-1944).

Callicrates, c. 427-424 BC (Pentelic marble Ionic amphiprostyle tetrastyle
temple, 8.27 x 5.44 m stylobate, 4.07 m Ionic columns, perched atop the
monumental ~8 m battered limestone Pyrgos bastion overlooking the western
approach to the Propylaia). Dismantled and rebuilt on its reinforced bastion by
Nikolaos Balanos & Anastasios Orlandos in 1935-1940, so standing intact in 1944.

Round 41 (wave 41A, model-only polish) adds ashlar coursing and block relief to
the battered Pyrgos bastion and its west approach, a stepped marble krepis,
Attic column bases with fluted shafts and scrolled Ionic volute capitals, a
three-fascia architrave, sculpted Relief Frieze, dentil cornice, an open raking
pediment, antae, and veined ivory-ochre Pentelic marble tone variation.  The
Grade marker (-4.54, -3.01), -12.0 m bastion envelope and 258 deg heading are
unchanged.

OSM anchor: relation/12352554 in pinned greece-261204.osm.pbf (9.08 x 6.03 m
envelope, bearing 257.61 deg: +X WSW overlooking Philopappos/ramp, -X ENE
facing Propylaia).
Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 128.29 m,
H_ring = 126.64..129.99 m, span 3.36 m) -> placed with ground_fit = "max_skirt".
The Pyrgos bastion rises from z = -12.0 m footing to z = +13.8 m (+7.8 m above
the ~130 m local GLO-90 slope), seating the temple at ~137.8 m MSL right beside
the Propylaia SW wing (matching historical photographs).

Protected project asset (ADR-0015).  Photos consulted (none embedded):
  - File:Acropolis. Beulé Gate. Propylaea. Temple Nike.jpg (PD)
  - File:Athens Acropolis Propylaea (27827079703).jpg (CC0)
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (9.08, 6.03)
BASE = -12.0
Z_BAST = 13.80
Z_STY = Z_BAST + 0.74
Z_ENT = Z_STY + 4.07
H_COL = 4.07


def make_materials():
    return {
        "marble": material("NikeMarble", (0.40, 0.305, 0.18), 0.84),
        "marble_hi": material("NikeLight", (0.47, 0.365, 0.225), 0.82),
        "marble_dk": material("NikeWeathered", (0.28, 0.21, 0.125), 0.88),
        "marble_vein": material("NikeVeined", (0.35, 0.262, 0.150), 0.86),
        "bastion": material("PyrgosLimestone", (0.27, 0.21, 0.135), 0.92),
        "bastion_lt": material("PyrgosAshlar", (0.325, 0.258, 0.170), 0.90),
        "bastion_dk": material("PyrgosFoot", (0.21, 0.165, 0.105), 0.95),
        "shadow": material("NikeShadow", (0.055, 0.045, 0.030), 0.95),
    }


def cyl_x(m, cx, cy, cz, r, length, mat, sides=10):
    """Horizontal cylinder with its axis along X (an Ionic volute roll)."""
    verts = []
    for sx in (-0.5, 0.5):
        for i in range(sides):
            a = math.tau * i / sides
            verts.append((cx + sx * length, cy + r * math.cos(a), cz + r * math.sin(a)))
    faces = []
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, sides + j, sides + i))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple(sides + i for i in range(sides)))
    m.add(verts, faces, mat)


def cyl_y(m, cx, cy, cz, r, length, mat, sides=10):
    """Horizontal cylinder with its axis along Y."""
    verts = []
    for sy in (-0.5, 0.5):
        for i in range(sides):
            a = math.tau * i / sides
            verts.append((cx + r * math.cos(a), cy + sy * length, cz + r * math.sin(a)))
    faces = []
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, sides + j, sides + i))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple(sides + i for i in range(sides)))
    m.add(verts, faces, mat)


def ionic_column(m, cx, cy, z0, h, r, mats, lod):
    marble = mats["marble"]
    hi = mats["marble_hi"]
    dk = mats["marble_dk"]
    vein = mats["marble_vein"]
    # Attic base: square plinth, lower torus, scotia, upper torus.
    m.block(cx, cy, z0, r * 3.0, r * 3.0, 0.16, hi)
    section(m, cx, cy, [(z0 + 0.16, r * 1.22), (z0 + 0.28, r * 1.30),
                        (z0 + 0.36, r * 1.16), (z0 + 0.44, r * 1.02),
                        (z0 + 0.56, r * 1.12)], vein, (16, 12, 8)[lod],
            phase=math.pi / 16)
    # Fluted shaft with a slight entasis.
    section(m, cx, cy, [(z0 + 0.56, r * 1.00), (z0 + h - 0.52, r * 0.86),
                        (z0 + h - 0.38, r * 0.82)], marble, (20, 14, 8)[lod])
    if lod < 2:
        ribs = 14 if lod == 0 else 9
        zz0, zz1 = z0 + 0.68, z0 + h - 0.56
        for i in range(ribs):
            a = math.tau * (i + 0.5) / ribs
            rr = r * 0.93
            m.beam((cx + rr * math.cos(a), cy + rr * math.sin(a), zz0),
                   (cx + rr * math.cos(a), cy + rr * math.sin(a), zz1),
                   0.045 if lod == 0 else 0.06, dk, depth=0.045)
    # Necking ring, echinus and abacus.
    section(m, cx, cy, [(z0 + h - 0.40, r * 0.88), (z0 + h - 0.30, r * 1.04),
                        (z0 + h - 0.22, r * 1.10)], hi, (16, 12, 8)[lod])
    m.block(cx, cy, z0 + h - 0.22, r * 2.9, r * 2.9, 0.20, hi)
    # Scrolled volutes on the front/rear faces (axis along X).
    if lod < 2:
        for sy in (-1, 1):
            cyl_x(m, cx + r * 0.10, cy + sy * r * 1.05, z0 + h - 0.14,
                  r * 0.80, r * 1.15, hi, (12, 8, 6)[lod])
            cyl_x(m, cx + r * 0.10, cy + sy * r * 1.05, z0 + h - 0.14,
                  r * 0.34, r * 1.25, dk, (10, 6, 4)[lod])
    return z0 + h


def bastion(m, mats, lod):
    stone = mats["bastion"]
    lt = mats["bastion_lt"]
    dk = mats["bastion_dk"]
    hi = mats["marble_dk"]
    # Battered coursed limestone mass: 16 overlapping courses, each slightly
    # smaller than the one below, with alternating ashlar tones and a proud base.
    courses = 16
    for k in range(courses):
        t0 = k / courses
        t1 = (k + 1) / courses
        z0 = BASE + (Z_BAST - 0.42 - BASE) * t0
        z1 = BASE + (Z_BAST - 0.42 - BASE) * t1
        w0 = 9.05 - 0.30 * t0 + (0.02 if k else 0.0)
        l0 = 6.00 - 0.18 * t0 + (0.02 if k else 0.0)
        w1 = 9.05 - 0.30 * t1
        l1 = 6.00 - 0.18 * t1
        mat = lt if k % 3 == 0 else (stone if k % 3 == 1 else dk if k < 4 else stone)
        m.block(0.0, 0.0, z0, w0, l0, z1 - z0, mat, top=(w1, l1))
    # Projecting coping and upper ashlar course.
    m.block(0.0, 0.0, Z_BAST - 0.42, 8.82, 5.87, 0.24, stone, top=(8.78, 5.84))
    m.block(0.0, 0.0, Z_BAST - 0.18, 8.86, 5.90, 0.20, lt, top=(8.82, 5.87))

    # Staggered ashlar block relief on the exposed west and south flanks.
    if lod < 2:
        for row in range(8 if lod == 0 else 5):
            z = 0.6 + row * 1.55
            w = 9.05 - 0.30 * (z - BASE) / (Z_BAST - 0.42 - BASE)
            for col in range(3 if lod == 0 else 2):
                y = -2.2 + col * 1.6 + (0.35 if row % 2 else 0.0)
                m.block(-w * 0.5 + 0.04, y, z, 0.10, 1.10, 0.62,
                        lt if (row + col) % 2 else dk)
                m.block(w * 0.5 - 0.04, y, z, 0.10, 1.10, 0.62,
                        lt if (row + col + 1) % 2 else dk)
        # Vertical joint grooves on the west face.
        if lod == 0:
            for y in (-2.4, -1.2, 0.0, 1.2, 2.4):
                m.block(-4.44, y, 1.2, 0.08, 0.07, 11.4, dk)

    # Stepped western stair/approach relief on the bastion face (visible from WSW).
    for k in range(9 if lod == 0 else 6):
        z0 = 4.9 + k * (13.55 - 4.9) / (9 if lod == 0 else 6)
        z1 = 4.9 + (k + 1) * (13.55 - 4.9) / (9 if lod == 0 else 6)
        w = 0.10 + 0.012 * k
        cx = -4.525 + 0.02 - w * 0.5
        m.block(cx, 0.0, z0, w, 1.65, z1 - z0 + 0.02, lt if k % 2 else dk)
        if lod < 2:
            m.block(cx - w * 0.5 + 0.03, 0.0, z0 + 0.02, 0.05, 1.75, 0.10, hi)

    # Dressed upper bastion parapet course + projecting coping cornice.
    m.block(0.0, 0.0, Z_BAST - 0.02, 8.78, 5.84, 0.16, stone)


def build(m, lod):
    mats = make_materials()
    marble = mats["marble"]
    hi = mats["marble_hi"]
    dk = mats["marble_dk"]
    vein = mats["marble_vein"]

    # --- 1. Monumental battered limestone Pyrgos bastion (z = -12.0 .. +13.8 m) ---
    bastion(m, mats, lod)

    # --- 2. Three-step Pentelic Marble Crepidoma (stylobate 8.27 x 5.44 m) ---
    z = Z_BAST
    for i, (w, l, mat) in enumerate(((8.88, 5.84, dk), (8.56, 5.63, vein),
                                     (8.27, 5.44, hi))):
        m.block(0.0, 0.0, z, w, l, 0.24, mat)
        z += 0.24

    # --- 3. Solid Ashlar Marble Cella (4.10 x 4.20 m, open east entrance) ---
    m.block(0.0, +1.85, Z_STY, 4.10, 0.56, H_COL, marble)      # South wall
    m.block(0.0, -1.85, Z_STY, 4.10, 0.56, H_COL, marble)      # North wall
    m.block(+1.75, 0.0, Z_STY, 0.56, 3.80, H_COL, vein)         # West rear wall
    # East anta piers + 2 slender pillars framing the cella entrance (-X)
    m.block(-1.75, +1.65, Z_STY, 0.56, 0.90, H_COL, marble)
    m.block(-1.75, -1.65, Z_STY, 0.56, 0.90, H_COL, marble)
    m.block(-1.75, +0.55, Z_STY, 0.36, 0.36, H_COL, hi)
    m.block(-1.75, -0.55, Z_STY, 0.36, 0.36, H_COL, hi)
    # Anta capitals and a shallow interior roof slab framing the open pediment.
    for cx, cy, w, l in ((-1.75, 1.65, 0.72, 1.00), (-1.75, -1.65, 0.72, 1.00),
                         (1.75, 0.0, 0.72, 3.95)):
        m.block(cx, cy, Z_STY + H_COL, w, l, 0.18, hi)
    m.block(0.0, 0.0, Z_ENT - 0.18, 4.6, 4.2, 0.20, vein)

    # --- 4. Amphiprostyle Tetrastyle Ionic Porticos (4 columns +X and 4 columns -X) ---
    ys = [-2.22, -0.74, +0.74, +2.22]
    for sx in (-3.62, +3.62):
        for cy in ys:
            ionic_column(m, sx, cy, Z_STY, H_COL, 0.26, mats, lod)

    # --- 5. Three-fascia architrave, Relief Frieze, dentil cornice and open pediment ---
    # Architrave (three fascias of increasing projection).
    for face in range(4):
        x, y, w, l = ((0.0, +2.22, 8.05, 0.68), (0.0, -2.22, 8.05, 0.68),
                      (+3.62, 0.0, 0.68, 5.10), (-3.62, 0.0, 0.68, 5.10))[face]
        for k, (dz, grow, mat) in enumerate(((0.00, 0.00, marble),
                                             (0.11, 0.10, vein),
                                             (0.22, 0.20, hi))):
            m.block(x, y, Z_ENT + dz, w + grow, l + grow, 0.115, mat)
    z_fri = Z_ENT + 0.34
    # Relief frieze band.
    for x, y, w, l in ((0.0, +2.22, 8.05, 0.68), (0.0, -2.22, 8.05, 0.68),
                       (+3.62, 0.0, 0.68, 5.10), (-3.62, 0.0, 0.68, 5.10)):
        m.block(x, y, z_fri, w * 0.99, l * 0.99, 0.36, marble)
        if lod < 2:
            span = (w if abs(y) > 1 else l)
            n = 12 if lod == 0 else 7
            for i in range(n):
                t = (i + 0.5) / n - 0.5
                if abs(y) > 1:
                    cx, cy = x + t * span, y
                    ww, ll = span / n * 0.58, 0.12
                else:
                    cx, cy = x, y + t * span
                    ww, ll = 0.12, span / n * 0.58
                m.block(cx + (0.05 if x > 0 else -0.05 if x < 0 else 0.0),
                        cy + (0.05 if y > 0 else -0.05 if y < 0 else 0.0),
                        z_fri + 0.05, ww, ll, 0.26, hi if i % 2 else vein)
    z_cor = z_fri + 0.36
    # Dentil cornice.
    for x, y, w, l in ((0.0, +2.22, 8.05, 0.68), (0.0, -2.22, 8.05, 0.68),
                       (+3.62, 0.0, 0.68, 5.10), (-3.62, 0.0, 0.68, 5.10)):
        m.block(x, y, z_cor, w + 0.20, l + 0.20, 0.18, hi)
        if lod < 2:
            span = (w if abs(y) > 1 else l)
            n = 16 if lod == 0 else 9
            for i in range(n):
                t = (i + 0.5) / n - 0.5
                if abs(y) > 1:
                    cx, cy = x + t * span, y
                    ww, ll = 0.16, 0.30
                else:
                    cx, cy = x, y + t * span
                    ww, ll = 0.30, 0.16
                m.block(cx + (0.08 if x > 0 else -0.08 if x < 0 else 0.0),
                        cy + (0.08 if y > 0 else -0.08 if y < 0 else 0.0),
                        z_cor - 0.02, ww, ll, 0.12, dk)
    # Open raking pediment over each short end (only the cornice frame, no tympanum).
    z_top = z_cor + 0.18
    for sx in (-1, 1):
        x = sx * 3.62
        apex_z = z_top + 0.24
        m.beam((x, -2.55, z_top), (x, 0.0, apex_z), 0.22, hi, depth=0.20)
        m.beam((x, +2.55, z_top), (x, 0.0, apex_z), 0.22, hi, depth=0.20)
        m.beam((x, -2.55, z_top), (x, +2.55, z_top), 0.22, vein, depth=0.20)
        m.block(x + sx * 0.10, 0.0, apex_z - 0.08, 0.28, 0.55, 0.18, hi)


if __name__ == "__main__":
    # Grade at highest east ring vertex (-4.54, -3.01 m -> 129.99 m MSL).
    export("acropolis-athena-nike", SIZE, build, grade=(-4.54, -3.01))
