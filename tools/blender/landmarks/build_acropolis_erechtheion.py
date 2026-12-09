"""Erechtheion, Acropolis of Athens — mid-1944 state (spec 0010 R26, greece-1944).

Mnesikles / Philokles, 421-406 BC (Pentelic marble Ionic temple with dark
Eleusinian limestone frieze band; restored by Nikolaos Balanos 1902-1909, so
standing in its iconic restored form throughout mid-1944).

Features matching OSM way/910010334 (29.68 x 25.71 m, bearing 68.60 deg):
  - Main rectangular Ionic temple body (x in [-10.5 .. +14.8], y in [-8.6 .. +5.4],
    roofless open ashlar interior, walls rising to the entablature):
    - East hexastyle Ionic portico (+X, 6 slender 24-flute Ionic columns with
      Attic torus-scotia bases, spiral volute capitals and a dentilled pediment);
    - West facade (-X, tall closed podium carrying 4 engaged Ionic half-columns
      framing 3 open window bays with bronze grilles, matching CC BY ref).
  - North Tetrastyle Ionic Porch (+Y): seated ~2.6 m lower on the north terrace
    with 4+2 tall Ionic columns carrying a coffered marble roof; richly moulded
    marble doorway with a recessed bronze/dark void in its south wall.
  - South Porch of the Caryatids (-Y): raised marble podium with six draped
    maiden-statue pilasters supporting the dentilled marble entablature and roof.
  - Continuous dark Eleusinian limestone frieze course (~0.62 m) with pale
    sculptural blocks running round the main body.
  - Deep -14.0 m Acropolis poros limestone foundation skirt for ground_fit =
    "max_skirt" (GLO-90 H_c = 138.42 m, H_ring = 133.73..142.11 m, span 8.38 m).

Round 43 (wave 43A, model-only polish) rebuilds the temple within the unchanged
29.68 x 25.71 m frame, Grade (14.84, -12.86), -14.0 m poros footings and 68.599 deg
heading, and keeps the +10.40 m apex.  The poros foundation is left cleanly seated
(no black skirt); every added detail is colour-only PBR (no textures).

Protected project asset (ADR-0015).  Photos consulted (none embedded):
  - File:Erechtheion, Acropolis of Athens, 20240531 1308 9630.jpg (CC BY 4.0)
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (29.684, 25.710)
BASE = -14.0
APEX = 10.40


def make_materials():
    return {
        "marble": material("ErechMarble", (0.400, 0.305, 0.185), 0.84),
        "marble_hi": material("ErechLight", (0.462, 0.360, 0.226), 0.82),
        "marble_dk": material("ErechWeathered", (0.286, 0.215, 0.126), 0.89),
        "marble_vein": material("ErechVeined", (0.352, 0.265, 0.155), 0.86),
        "frieze": material("EleusinianStone", (0.135, 0.130, 0.122), 0.90),
        "frieze_lt": material("EleusinianRelief", (0.325, 0.275, 0.196), 0.87),
        "stone": material("AcropolisPoros", (0.268, 0.208, 0.132), 0.93),
        "stone_lt": material("AcropolisPorosLight", (0.318, 0.252, 0.166), 0.91),
        "stone_dk": material("AcropolisFoundation", (0.204, 0.158, 0.098), 0.95),
        "bronze": material("ErechBronzeGrille", (0.108, 0.082, 0.052), 0.52, metallic=0.66),
        "void": material("ErechVoid", (0.028, 0.030, 0.034), 0.90),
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


def ionic_column(m, cx, cy, z0, h, r, mats, lod, *, engaged=False):
    """Slender Attic-Ionic column: torus-scotia base, 24-flute shaft, volute capital."""
    marble = mats["marble"]
    hi = mats["marble_hi"]
    dk = mats["marble_dk"]
    vein = mats["marble_vein"]
    # Square plinth + Attic torus/scotia base (skipped for engaged half-columns).
    if not engaged:
        m.block(cx, cy, z0, r * 2.85, r * 2.85, 0.18, hi)
    section(m, cx, cy, [(z0 + 0.18, r * 1.22), (z0 + 0.30, r * 1.31),
                        (z0 + 0.40, r * 1.14), (z0 + 0.49, r * 1.01),
                        (z0 + 0.60, r * 1.10)], vein, (18, 12, 8)[lod],
            phase=math.pi / 18)
    # Fluted shaft with slight entasis.
    section(m, cx, cy, [(z0 + 0.60, r * 1.00), (z0 + h - 0.55, r * 0.855),
                        (z0 + h - 0.42, r * 0.82)], marble, (18, 12, 8)[lod])
    if lod < 2:
        ribs = 24 if lod == 0 else 12
        zz0, zz1 = z0 + 0.72, z0 + h - 0.62
        for i in range(ribs):
            a = math.tau * (i + 0.5) / ribs
            rr = r * 0.925
            m.beam((cx + rr * math.cos(a), cy + rr * math.sin(a), zz0),
                   (cx + rr * math.cos(a), cy + rr * math.sin(a), zz1),
                   0.040 if lod == 0 else 0.060, dk, depth=0.040)
    # Necking ring, echinus and abacus.
    section(m, cx, cy, [(z0 + h - 0.44, r * 0.86), (z0 + h - 0.32, r * 1.03),
                        (z0 + h - 0.23, r * 1.10)], hi, (18, 12, 8)[lod])
    m.block(cx, cy, z0 + h - 0.23, r * 2.9, r * 2.9, 0.23, hi)
    # Scrolled volutes on the front/rear faces (axis along X).
    if lod < 2:
        for sy in (-1, 1):
            cyl_x(m, cx + r * 0.08, cy + sy * r * 1.02, z0 + h - 0.16,
                  r * 0.82, r * 1.18, hi, (14, 9, 6)[lod])
            cyl_x(m, cx + r * 0.08, cy + sy * r * 1.02, z0 + h - 0.16,
                  r * 0.34, r * 1.28, dk, (10, 6, 4)[lod])
    return z0 + h


def add_caryatid(m, cx, cy, z0, h, mats, lod):
    """Draped Attic maiden support: chiton folds, bust, head and kalathos basket."""
    hi = mats["marble_hi"]
    marble = mats["marble"]
    dk = mats["marble_dk"]
    segs = (14, 9, 6)[lod]
    # Plinth under the feet, then the draped chiton silhouette with a narrow
    # waist, a fuller bust and a distinct neck.
    m.block(cx, cy, z0 - 0.12, 0.94, 0.94, 0.14, mats["marble_dk"])
    section(m, cx, cy, [
        (z0 + 0.02, 0.37), (z0 + h * 0.24, 0.40), (z0 + h * 0.44, 0.34),
        (z0 + h * 0.60, 0.27), (z0 + h * 0.70, 0.31), (z0 + h * 0.79, 0.35),
        (z0 + h * 0.83, 0.27), (z0 + h * 0.86, 0.13),
    ], hi, segs)
    # Head, hair and the flared basket capital (kalathos) that carries the roof.
    section(m, cx, cy, [(z0 + h * 0.86, 0.14), (z0 + h * 0.91, 0.20),
                        (z0 + h * 0.95, 0.19), (z0 + h * 0.97, 0.12)],
            hi, (12, 8, 6)[lod])
    m.block(cx, cy, z0 + h - 0.15, 0.62, 0.62, 0.15, dk)       # necking
    m.block(cx, cy, z0 + h - 0.05, 0.88, 0.88, 0.10, hi)       # basket rim
    m.block(cx, cy, z0 + h - 0.28, 0.58, 0.58, 0.16, hi, top=(0.84, 0.84))
    # Drapery folds down the front and back plus the two free arms.
    if lod < 2:
        folds = 6 if lod == 0 else 4
        for i in range(folds):
            u = (i + 0.5) / folds - 0.5
            m.beam((cx + u * 0.58, cy - 0.31, z0 + 0.10),
                   (cx + u * 0.38, cy - 0.27, z0 + h * 0.70), 0.070, dk, depth=0.05)
            m.beam((cx + u * 0.50, cy + 0.28, z0 + 0.12),
                   (cx + u * 0.32, cy + 0.25, z0 + h * 0.66), 0.065, dk, depth=0.05)
        for s in (-1, 1):
            m.beam((cx + s * 0.30, cy - 0.06, z0 + h * 0.80),
                   (cx + s * 0.36, cy - 0.20, z0 + h * 0.44), 0.11, marble, depth=0.10)
            m.beam((cx + s * 0.36, cy - 0.20, z0 + h * 0.44),
                   (cx + s * 0.20, cy - 0.30, z0 + h * 0.40), 0.10, hi, depth=0.09)
        # shoulder mantle
        m.block(cx, cy, z0 + h * 0.77, 0.80, 0.46, 0.12, marble, top=(0.62, 0.40))
    return z0 + h


def ashlar_courses(m, cx, cy, z0, z1, w0, l0, mat_a, mat_b, joints, lod, *, batter=0.0):
    """Stacked poros courses with alternating tone and offset vertical joints."""
    n = max(3, int(round((z1 - z0) / 1.5)))
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        za, zb = z0 + (z1 - z0) * t0, z0 + (z1 - z0) * t1
        w = w0 - batter * t0
        ln = l0 - batter * 0.62 * t0
        m.block(cx, cy, za, w, ln, zb - za + 0.01, mat_a if k % 2 == 0 else mat_b)
    if lod < 2:
        # shallow vertical joint grooves on the north/south faces of the exposed courses
        for k in range(n):
            za = z0 + (z1 - z0) * k / n
            zb = z0 + (z1 - z0) * (k + 1) / n
            w = w0 - batter * (k / n)
            for i in range(joints):
                u = -w / 2 + w * (i + 0.5 + (0.5 if k % 2 else 0.0)) / joints
                if -w / 2 + 0.4 < u < w / 2 - 0.4:
                    m.block(cx + u, cy + l0 / 2 + 0.015, za + 0.05, 0.05, 0.04, zb - za - 0.1, mat_b)
                    m.block(cx + u, cy - l0 / 2 - 0.015, za + 0.05, 0.05, 0.04, zb - za - 0.1, mat_b)


def build(m, lod):
    mats = make_materials()
    marble = mats["marble"]
    hi = mats["marble_hi"]
    dk = mats["marble_dk"]
    vein = mats["marble_vein"]
    frieze = mats["frieze"]
    frieze_lt = mats["frieze_lt"]
    stone = mats["stone"]
    stone_lt = mats["stone_lt"]
    stone_dk = mats["stone_dk"]
    bronze = mats["bronze"]
    void = mats["void"]

    # ================= 1. Deep Acropolis poros foundation (no black skirt) =================
    ashlar_courses(m, 2.15, -1.60, BASE, 0.58, 25.30, 14.00,
                   stone, stone_lt, 6, lod, batter=0.55)
    # Projecting poros euthynteria course under the marble krepis.
    m.block(2.15, -1.60, 0.42, 25.62, 14.32, 0.30, stone_dk)
    m.block(2.15, -1.60, 0.58, 25.34, 14.04, 0.16, stone)

    # ================= 2. Three-course marble stereobate / stylobate =================
    z_fl = 1.55
    steps = ((0.58, 0.86, 26.20, 14.90, dk), (0.86, 1.20, 25.75, 14.45, vein),
             (1.20, z_fl, 25.30, 14.00, hi))
    for za, zb, w, ln, mat in steps:
        m.block(2.15, -1.60, za, w, ln, zb - za, mat)
    if lod < 2:
        # ashlar joints on the three risers
        for k, (za, zb, w, ln, mat) in enumerate(steps):
            n = 9 - k
            for i in range(n):
                u = 2.15 - w / 2 + w * (i + 1) / (n + 1)
                m.block(u, -1.60 + ln / 2 + 0.02, za + 0.02, 0.045, 0.05, zb - za - 0.03, dk)

    # ================= 3. Main cella ashlar walls =================
    wall_h = 6.55
    wall_top = z_fl + wall_h          # 8.10
    # North / south walls
    for sy in (1, -1):
        y = 4.55 if sy > 0 else -7.75
        m.block(0.70, y, z_fl, 21.8, 1.02, wall_h, marble)
        if lod < 2:
            for k in range(5):
                m.block(0.70, y, z_fl + 0.35 + k * 1.28, 21.82, 1.06, 0.07, vein)
            for i in range(7):
                u = -9.6 + i * 2.95
                m.block(u, y + sy * 0.535, z_fl + 0.1, 0.05, 0.04, wall_h - 0.2, dk)
    # East cella wall with a central doorway gap
    for yy in (-5.0, 2.2):
        m.block(10.8, yy, z_fl, 1.02, 5.4, wall_h - 0.55, marble)
    m.block(10.8, -1.4, z_fl + 4.7, 1.02, 3.2, 1.30, vein)   # door lintel course
    if lod < 2:
        m.block(10.8, -1.40, z_fl + 2.8, 1.06, 3.0, 0.20, dk)
        m.block(10.8, -1.40, z_fl + 3.1, 1.02, 2.6, 1.7, void)
        # bronze double doors / grille in the eastern doorway
        for i in range(5):
            m.block(10.79, -2.5 + i * 0.55, z_fl + 3.2, 0.06, 0.06, 1.5, bronze)
        m.block(10.78, -1.4, z_fl + 4.15, 0.07, 2.5, 0.10, bronze)

    # West facade: high closed podium, 3 window bays with bronze grilles and
    # four engaged Ionic half-columns above it.
    m.block(-9.95, -1.60, z_fl, 1.02, 13.3, 3.05, marble)          # closed lower podium
    m.block(-9.95, -1.60, z_fl + 3.05, 1.02, 13.3, 0.18, dk)       # podium cornice
    # three tall window bays with deep voids and bronze grilles
    for wy in (-5.35, -1.6, 2.15):
        m.block(-10.44, wy, z_fl + 0.55, 0.10, 1.55, 2.20, void)
        if lod < 2:
            for i in range(4):
                m.block(-10.50, wy - 0.60 + i * 0.40, z_fl + 0.62, 0.06, 0.05, 2.05, bronze)
            m.block(-10.50, wy, z_fl + 1.60, 0.06, 1.45, 0.07, bronze)
    # upper wall plane behind the engaged columns
    m.block(-9.95, -1.60, z_fl + 3.23, 0.80, 13.3, wall_h - 3.23, marble)
    # four engaged half-columns centred on the outer wall plane
    for k in range(4):
        wy = -5.9 + k * (8.4 / 3.0)
        ionic_column(m, -10.39, wy, z_fl + 3.23, wall_h - 3.23, 0.40, mats, lod, engaged=True)
    # corner antae
    for wy in (-7.70, 4.50):
        m.block(-9.95, wy, z_fl + 3.05, 1.02, 1.35, wall_h - 3.05, marble)

    # internal cross-wall stub (roofless cella)
    m.block(1.2, -1.60, z_fl, 0.95, 11.4, 3.2, dk)

    # ================= 4. Continuous Eleusinian frieze + sculpted blocks + cornice =================
    z_fr = wall_top              # 8.10
    fr_h = 0.62
    # frieze bands around north, south, west and east walls
    m.block(0.70, 4.55, z_fr, 22.20, 1.14, fr_h, frieze)
    m.block(0.70, -7.75, z_fr, 22.20, 1.14, fr_h, frieze)
    m.block(-9.95, -1.60, z_fr, 1.16, 13.6, fr_h, frieze)
    m.block(10.80, -1.40, z_fr, 1.16, 12.0, fr_h, frieze)
    if lod < 2:
        for sx, sy, span, along in ((0.70, 4.55, 21.0, 1), (0.70, -7.75, 21.0, 1),
                                    (-9.95, -1.60, 12.6, 0), (10.80, -1.40, 11.2, 0)):
            n = 7 if lod == 0 else 5
            for i in range(n):
                t = (i + 0.5) / n - 0.5
                u = t * span
                if along:
                    m.block(sx + u, sy + (0.02 if sy > 0 else -0.02), z_fr + 0.10,
                            0.70, 0.12, 0.42, frieze_lt if i % 2 else hi)
                else:
                    m.block(sx + (0.02 if sx > 0 else -0.02), -1.60 + u, z_fr + 0.10,
                            0.12, 0.70, 0.42, frieze_lt if i % 2 else hi)
    # dentilled marble cornice
    z_cor = z_fr + fr_h        # 8.72
    for sx, sy, w, ln in ((0.70, 4.55, 22.6, 1.55), (0.70, -7.75, 22.6, 1.55),
                          (-9.95, -1.60, 1.58, 14.1), (10.80, -1.40, 1.58, 12.6)):
        m.block(sx, sy, z_cor, w, ln, 0.38, hi)
    if lod < 2:
        for sx, sy, span, along in ((0.70, 4.55, 21.4, 1), (0.70, -7.75, 21.4, 1),
                                    (-9.95, -1.60, 12.8, 0), (10.80, -1.40, 11.4, 0)):
            n = 14 if lod == 0 else 10
            for i in range(n):
                t = (i + 0.5) / n - 0.5
                u = t * span
                if along:
                    m.block(sx + u, sy + (0.0 if sy > 0 else 0.0), z_cor - 0.10,
                            0.18, 0.22, 0.12, dk)
                else:
                    m.block(sx, -1.60 + u, z_cor - 0.10, 0.22, 0.18, 0.12, dk)

    # ================= 5. East hexastyle Ionic portico + pediment (apex 10.40) =================
    h_east = 6.58
    for k in range(6):
        ey = -7.65 + k * (12.10 / 5.0)
        ionic_column(m, 14.05, ey, z_fl, h_east, 0.40, mats, lod)
    z_ea = z_fl + h_east       # 8.13
    # three-fascia architrave
    for k, (dz, grow, mat) in enumerate(((0.0, 0.0, marble), (0.11, 0.09, vein), (0.22, 0.18, hi))):
        m.block(14.05, -1.60, z_ea + dz, 1.18 + grow, 13.40 + grow, 0.115, mat)
    m.block(14.05, -1.60, z_ea + 0.33, 1.22, 13.44, 0.58, frieze)
    m.block(14.05, -1.60, z_ea + 0.91, 1.40, 13.62, 0.32, hi)
    if lod < 2:
        for i in range(14 if lod == 0 else 8):
            m.block(14.05, -7.6 + i * (12.0 / (13 if lod == 0 else 7)), z_ea + 0.80,
                    1.42, 0.18, 0.14, dk)
    # return entablature beams back to the cella corners
    for ry in (-7.75, 4.55):
        m.block(12.5, ry, z_ea, 3.6, 1.06, 0.33, marble)
        m.block(12.5, ry, z_ea + 0.33, 3.6, 1.10, 0.58, frieze)
        m.block(12.5, ry, z_ea + 0.91, 3.8, 1.30, 0.32, hi)
    # open raking marble pediment: apex exactly at APEX
    z_ped = z_ea + 1.23         # 9.36
    for sx in (0,):
        x = 14.05
        m.beam((x, -8.10, z_ped), (x, 0.0, APEX - 0.13), 0.26, hi, depth=0.24)
        m.beam((x, 8.10, z_ped), (x, 0.0, APEX - 0.13), 0.26, hi, depth=0.24)
        m.beam((x, -8.10, z_ped), (x, 8.10, z_ped), 0.24, vein, depth=0.22)
    m.block(14.05, 0.0, APEX - 0.20, 0.42, 0.80, 0.20, hi)
    # shallow tympanum wall behind the raking cornice
    m.block(13.88, 0.0, z_ped, 0.22, 15.2, 0.55, marble, top=(0.22, 10.2))

    # Weathered west pediment stub (older temple, well below the east apex)
    m.block(-9.95, 2.4, z_cor + 0.38, 1.20, 4.4, 0.55, hi)
    m.block(-9.95, 2.4, z_cor + 0.93, 1.20, 3.0, 0.55, hi, top=(1.2, 1.4))

    # ================= 6. North Tetrastyle Ionic Porch =================
    # lower terrace foundation (poros), stylobate at z = -0.80
    ashlar_courses(m, -7.90, 7.80, BASE, -1.40, 13.80, 10.10,
                   stone, stone_lt, 4, lod, batter=0.35)
    for za, zb, w, ln, mat in ((-1.40, -1.10, 13.62, 9.92, dk),
                               (-1.10, -0.80, 13.36, 9.66, hi)):
        m.block(-7.90, 7.80, za, w, ln, zb - za, mat)
    z_np = -0.80
    h_np = 7.63
    nx_cols = [-14.0, -9.9, -5.8, -1.7]
    for nx in nx_cols:
        ionic_column(m, nx, 12.15, z_np, h_np, 0.46, mats, lod)
    for nx in (-14.0, -1.7):
        ionic_column(m, nx, 8.65, z_np, h_np, 0.46, mats, lod)
    z_nt = z_np + h_np          # 6.83
    for k, (dz, grow, mat) in enumerate(((0.0, 0.0, marble), (0.11, 0.09, vein), (0.22, 0.18, hi))):
        m.block(-7.85, 8.85, z_nt + dz, 13.5 + grow, 7.8 + grow, 0.115, mat)
    m.block(-7.85, 8.85, z_nt + 0.33, 13.5, 7.8, 0.55, frieze)
    m.block(-7.85, 8.85, z_nt + 0.88, 13.9, 8.2, 0.34, hi)
    if lod < 2:
        for i in range(12 if lod == 0 else 7):
            m.block(-14.0 + i * (12.1 / (11 if lod == 0 else 6)), 12.75, z_nt + 0.78,
                    0.18, 0.22, 0.12, dk)
    # flat coffered marble roof slab over the porch
    m.block(-7.85, 8.85, z_nt + 1.22, 14.1, 8.4, 0.30, marble)
    if lod < 2:
        for i in range(6):
            for j in range(4):
                m.block(-13.3 + i * 2.15, 6.2 + j * 1.85, z_nt + 1.10, 1.15, 0.95, 0.10, dk)
    # richly moulded doorway with a recessed bronze/dark void in the south wall
    m.block(-7.9, 4.60, z_np, 3.9, 0.55, 4.15, hi)
    m.block(-7.9, 4.33, z_np + 0.15, 2.85, 0.20, 3.55, vein)
    m.block(-7.9, 4.24, z_np + 0.35, 2.20, 0.16, 3.15, void)
    m.block(-7.9, 4.18, z_np + 3.85, 3.30, 0.30, 0.42, hi)       # moulded lintel
    for sy in (-1.15, 1.15):
        m.block(-7.9 + sy, 4.22, z_np + 0.38, 0.24, 0.20, 3.10, hi, top=(0.18, 0.18))
    if lod < 2:
        for i in range(7):
            m.block(-8.8 + i * 0.30, 4.11, z_np + 0.45, 0.055, 0.06, 2.95, bronze)
        m.block(-7.9, 4.11, z_np + 2.20, 2.05, 0.06, 0.06, bronze)

    # ================= 7. South Porch of the Caryatids =================
    ashlar_courses(m, -7.02, -10.70, BASE, 1.32, 7.45, 4.30,
                   stone, stone_lt, 3, lod, batter=0.30)
    m.block(-7.02, -10.70, 1.32, 7.28, 4.16, 2.30, marble)        # high solid podium
    m.block(-7.02, -10.70, 3.52, 7.52, 4.38, 0.23, hi)            # podium cornice
    z_cp = 3.75
    cx_list = [-10.1, -8.05, -6.0, -3.95]
    for cx in cx_list:
        add_caryatid(m, cx, -12.35, z_cp, 2.30, mats, lod)
    for cx in (-10.1, -3.95):
        add_caryatid(m, cx, -10.25, z_cp, 2.30, mats, lod)
    z_ct = z_cp + 2.30            # 6.05
    for k, (dz, grow, mat) in enumerate(((0.0, 0.0, marble), (0.10, 0.08, vein), (0.20, 0.16, hi))):
        m.block(-7.02, -10.70, z_ct + dz, 7.35 + grow, 4.35 + grow, 0.105, mat)
    m.block(-7.02, -10.70, z_ct + 0.30, 7.40, 4.40, 0.42, frieze)
    m.block(-7.02, -10.70, z_ct + 0.72, 7.70, 4.70, 0.30, hi)
    if lod < 2:
        for i in range(10 if lod == 0 else 6):
            m.block(-10.7 + i * 0.80, -12.94, z_ct + 0.64, 0.18, 0.22, 0.12, dk)
    # flat marble roof slabs over the caryatid porch
    m.block(-7.02, -10.70, z_ct + 1.02, 7.80, 4.80, 0.34, marble)
    if lod < 2:
        for i in range(3):
            for j in range(2):
                m.block(-9.6 + i * 2.35, -12.0 + j * 2.2, z_ct + 0.92, 1.3, 1.1, 0.12, dk)


if __name__ == "__main__":
    # Grade at highest uphill SE GLO-90 point (14.84, -12.86 m -> 143.33 m MSL).
    export("acropolis-erechtheion", SIZE, build, grade=(14.84, -12.86))
