"""Chapel of St George (Agios Georgios), Mount Lycabettus, Athens — mid-1944 state (spec 0010 R26, greece-1944).

19th-century Greek Orthodox summit chapel crowning the 277 m limestone cone of
Mount Lycabettus (standing intact throughout mid-1944; plain historic exterior
with no post-war radio masts, floodlights, funicular station or flags).

Round 41 (wave 41A, model-only polish) adds an irregular polygonal Attic
limestone retaining bastion with coursed bands, rock outcrops and a stone
balustrade wall; whitewashed rough-plaster church walls with ochre stone quoins
and plinth trim; a terracotta barrel-vault roof with tile ribs and a tiled apse;
twin drummed domes with arched clerestory windows and wrought-iron crosses; an
arched side portico with oak doors; a flagstone forecourt; and a detached banded
stone kampanario with an open arched bell-cote and a suspended bronze bell.
The Grade marker, -12 m bastion envelope, 10.5 m chapel / 14.1 m bell-tower
heights and 236 deg heading are unchanged.  No post-1965 additions.

Features verified against CC0 / CC BY reference photographs
(`Acropolis View of Mount Lycabettus & Chapel of St. George`, CC0;
`Lascar St George church at the top of Mount Lycabettus`, CC BY 2.0):
  - Rugged dry-stone limestone summit retaining terrace bastion (z = -12.0..+2.8 m)
    seating cleanly on the GLO-90 hilltop peak (H_c = 251.36 m, H_ring =
    250.03..252.91 m, span 2.88 m; ground_fit = "max_skirt").
  - Off-white limewashed vaulted chapel body (~10.4 x 7.4 m, curved barrel-vault
    roof and semicircular east apse) calibrated in linear RGB so it reads sunlit
    Greek whitewash without midday glare.
  - Twin whitewashed cylindrical roof domes (slightly larger nave dome + slender
    companion drum dome) topped with small crosses (smooth, non-folding profiles).
  - Iconic banded tan-ochre stone bell tower (kampanario) with arched belfry
    openings, small white dome and cross rising to ~14.1 m above the terrace.

OSM anchor: way/391814751 in pinned greece-261204.osm.pbf (11.20 x 9.80 m
envelope, bearing 236.10 deg).

Protected project asset (ADR-0015).  Photos consulted (none embedded):
  - File:Lascar St George church at the top of Mount Lycabettus (4519076418).jpg (CC BY 2.0)
  - File:Acropolis View of Mount Lycabettus & Chapel of St. George (27826939504).jpg (CC0)
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (11.204, 9.800)
BASE = -12.0
Z_T = 2.93

# Irregular polygonal retaining ring, inscribed in the 11.204 x 9.800 m envelope.
RING = [
    (-5.58, -4.00), (-4.90, -4.84), (2.90, -4.89), (5.58, -4.78),
    (5.60, -2.00), (5.60, 1.80), (5.35, 4.60), (2.00, 4.88),
    (-2.00, 4.88), (-5.30, 4.65), (-5.60, 2.00), (-5.58, -1.50),
]


def make_materials():
    return {
        "white": material("LycWhitewash", (0.50, 0.47, 0.41), 0.88),
        "white_sh": material("LycWhiteShade", (0.39, 0.365, 0.315), 0.90),
        "plaster": material("LycPlaster", (0.45, 0.425, 0.37), 0.90),
        "bell_st": material("LycBellStone", (0.34, 0.26, 0.16), 0.89),
        "bell_band": material("LycBellTrim", (0.26, 0.195, 0.12), 0.91),
        "terrace": material("LycLimestoneWall", (0.25, 0.20, 0.13), 0.94),
        "terrace_lt": material("LycLimestoneCourse", (0.315, 0.255, 0.172), 0.92),
        "rock": material("LycRockFoot", (0.20, 0.16, 0.105), 0.96),
        "rock_dk": material("LycRockShade", (0.135, 0.108, 0.072), 0.97),
        "terracotta": material("LycTerracotta", (0.53, 0.265, 0.140), 0.90),
        "terracotta_dk": material("LycTerracottaRib", (0.40, 0.185, 0.095), 0.92),
        "timber": material("LycOak", (0.155, 0.100, 0.058), 0.90),
        "bronze": material("LycBronzeBell", (0.175, 0.120, 0.052), 0.46, metallic=0.70),
        "dark": material("LycOpening", (0.040, 0.040, 0.048), 0.85),
        "metal": material("LycCross", (0.12, 0.115, 0.11), 0.55, metallic=0.65),
    }


def ccw(ring):
    a2 = sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
             - ring[(i + 1) % len(ring)][0] * ring[i][1] for i in range(len(ring)))
    return ring if a2 > 0 else list(reversed(ring))


def poly_lathe(m, ring, levels, mat):
    n = len(ring)
    verts = []
    for z, s in levels:
        verts.extend([(x * s, y * s, z) for x, y in ring])
    faces = []
    for k in range(len(levels) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    faces.append(tuple(reversed(range(n))))
    top = (len(levels) - 1) * n
    faces.append(tuple(top + i for i in range(n)))
    m.add(verts, faces, mat)


def poly_band(m, ring, z0, z1, s_in, s_out, mat):
    poly_lathe(m, ring, [(z0, s_in), (z0 + 0.02, s_out),
                         (z1 - 0.02, s_out), (z1, s_in)], mat)


def face_of(ring, i):
    p0, p1 = ring[i], ring[(i + 1) % len(ring)]
    mx, my = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    nx, ny = dy / length, -dx / length
    if nx * mx + ny * my < 0:
        nx, ny = -nx, -ny
    return mx, my, nx, ny, -ny, nx, length


def add_smooth_dome(m, cx, cy, z0, r, h, mat, lod):
    """Smooth hemispherical dome (zero apex folding)."""
    segs = (18, 12, 8)[lod]
    rings = (8, 5, 3)[lod]
    levels = []
    for k in range(rings + 1):
        t = (math.pi * 0.5) * (k / rings)
        levels.append((z0 + h * math.sin(t), max(0.06, r * math.cos(t))))
    verts = []
    for zz, rr in levels:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(levels) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(levels) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat, smooth=True)


def add_cross(m, cx, cy, z0, h, mat, lod):
    m.block(cx, cy, z0, 0.14, 0.14, h, mat)
    m.block(cx, cy, z0 + h * 0.65, 0.72, 0.11, 0.11, mat)
    if lod == 0:
        m.block(cx, cy, z0 + h * 0.86, 0.42, 0.08, 0.08, mat)


def arched_frame(m, cx, cy, nx, ny, tx, ty, z0, w, h, off, fill, frame):
    hw = w * 0.5
    outline = [(-hw, 0.0), (hw, 0.0), (hw, h * 0.62), (hw * 0.55, h * 0.90),
               (0.0, h), (-hw * 0.55, h * 0.90), (-hw, h * 0.62)]
    m.add([(cx + tx * u + nx * off, cy + ty * u + ny * off, z0 + v)
           for u, v in outline], [tuple(range(len(outline)))], fill)
    for a, b in zip(outline, outline[1:] + outline[:1]):
        m.beam((cx + tx * a[0] + nx * (off + 0.02), cy + ty * a[0] + ny * (off + 0.02),
                z0 + a[1]),
               (cx + tx * b[0] + nx * (off + 0.02), cy + ty * b[0] + ny * (off + 0.02),
                z0 + b[1]), 0.16, frame, depth=0.16)


def build(m, lod):
    mats = make_materials()
    white = mats["white"]
    white_sh = mats["white_sh"]
    plaster = mats["plaster"]
    bell_st = mats["bell_st"]
    bell_band = mats["bell_band"]
    terrace = mats["terrace"]
    terrace_lt = mats["terrace_lt"]
    rock = mats["rock"]
    rock_dk = mats["rock_dk"]
    terracotta = mats["terracotta"]
    terracotta_dk = mats["terracotta_dk"]
    timber = mats["timber"]
    bronze = mats["bronze"]
    dark = mats["dark"]
    metal = mats["metal"]

    ring = ccw(RING)

    # --- 1. Irregular polygonal Attic limestone retaining bastion (-12.0 .. +2.2 m) ---
    poly_lathe(m, ring, [(BASE, 1.000), (0.0, 0.996), (1.4, 0.991), (2.2, 0.986)],
               rock_dk if lod >= 2 else rock)
    if lod < 2:
        for z, mat in ((-8.0, rock_dk), (-5.0, terrace_lt), (-2.0, rock),
                       (0.4, terrace_lt), (1.5, rock)):
            rr = 0.996 - 0.004 * max(0.0, z) / 2.2
            poly_band(m, ring, z, z + 0.32, rr - 0.02, rr + 0.008, mat)
        # Rock outcrops bedded into the foot of the bastion.
        for k, (i, t, zc, w, h) in enumerate((
                (0, 0.30, -3.2, 0.70, 0.70), (1, 0.60, -4.6, 0.60, 0.55),
                (2, 0.35, -2.4, 0.62, 0.60), (3, 0.55, -5.2, 0.72, 0.75),
                (5, 0.40, -3.8, 0.55, 0.55), (7, 0.65, -4.4, 0.66, 0.65),
                (9, 0.45, -2.8, 0.56, 0.58), (10, 0.35, -5.0, 0.64, 0.62))):
            mx, my, nx, ny, tx, ty, length = face_of(ring, i)
            cx = mx + tx * (t - 0.5) * length - nx * 0.34
            cy = my + ty * (t - 0.5) * length - ny * 0.34
            m.block(cx, cy, zc, w, w, h, rock if k % 2 else rock_dk,
                    top=(w * 0.78, w * 0.78))

    # Dressed stone terrace slab and flagstone forecourt (top z = 2.93).
    poly_lathe(m, ring, [(2.20, 0.990), (2.45, 0.975), (Z_T, 0.972)], terrace)
    if lod < 2:
        for i in range(12):
            mx, my, nx, ny, tx, ty, length = face_of(ring, i)
            step = 0.55 if lod == 0 else 1.10
            n = max(1, int(length / step))
            for k in range(n):
                t = (k + 0.5) / n - 0.5
                cx = (mx + tx * t * length) * 0.93
                cy = (my + ty * t * length) * 0.93
                # Skip the chapel and bell-tower footprints.
                if (-5.45 < cx < 4.35 and -2.40 < cy < 4.50) or (
                        2.35 < cx < 5.35 and -4.85 < cy < -1.90):
                    continue
                m.block(cx, cy, Z_T - 0.03, 0.48, 0.48, 0.07,
                        terrace_lt if (i + k) % 3 else terrace)

    # Stone balustrade wall around the terrace rim (posts + coping).
    poly_lathe(m, ring, [(Z_T, 0.966), (Z_T + 0.34, 0.966)], terrace_lt)
    poly_lathe(m, ring, [(Z_T + 0.34, 0.958), (Z_T + 0.48, 0.958)], terrace)
    if lod < 2:
        for i in range(12):
            mx, my, nx, ny, tx, ty, length = face_of(ring, i)
            for t in (-0.28, 0.18):
                cx = (mx + tx * t * length) * 0.962
                cy = (my + ty * t * length) * 0.962
                m.block(cx, cy, Z_T + 0.34, 0.30, 0.30, 0.42, terrace)

    # --- 2. Whitewashed Chapel of St George (nave + barrel vault + east apse) ---
    m.block(-0.55, +1.05, Z_T, 9.60, 6.70, 4.35, white)
    # Ochre stone plinth trim and stringcourse.
    m.block(-0.55, +1.05, Z_T, 9.72, 6.82, 0.34, bell_st)
    m.block(-0.55, +1.05, Z_T + 4.22, 9.76, 6.86, 0.20, bell_band)
    # Quoins on the four corners.
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k in range(7 if lod == 0 else 4):
                    z = Z_T + 0.42 + k * 0.54
                    m.block(-0.55 + sx * 4.72, 1.05 + sy * 3.30, z,
                            0.42, 0.42, 0.48, bell_st if k % 2 else bell_band)

    # Terracotta barrel-vault roof running along X, with tile ribs.
    segs_v = (12, 8, 4)[lod]
    vy0 = 1.05
    vr = 2.95
    vz0 = Z_T + 4.55
    arc = [(vy0 + vr * math.cos(math.pi * k / segs_v),
            vz0 + 1.15 * math.sin(math.pi * k / segs_v))
           for k in range(segs_v + 1)]
    m.prism([(-5.25, y, z) for y, z in arc], [(4.15, y, z) for y, z in arc],
            terracotta)
    if lod < 2:
        ribs = 12 if lod == 0 else 7
        for k in range(ribs):
            x = -5.15 + k * (9.2 / ribs)
            m.prism([(x, y, z - 0.03) for y, z in arc],
                    [(x + 0.10, y, z) for y, z in arc], terracotta_dk)

    # Semicircular East Apse (-X end) with a tiled semi-dome.
    section(m, -4.65, 1.05, [(Z_T, 1.85), (Z_T + 3.85, 1.85)], white,
            (16, 10, 6)[lod])
    section(m, -4.65, 1.05, [(Z_T + 3.85, 1.85), (Z_T + 4.25, 1.55),
                             (Z_T + 4.75, 0.55)], terracotta,
            (16, 10, 6)[lod])
    if lod < 2:
        for k in range(6):
            a = math.tau * (k + 0.5) / 6
            m.beam((-4.65 + 1.55 * math.cos(a), 1.05 + 1.55 * math.sin(a), Z_T + 3.86),
                   (-4.65 + 0.55 * math.cos(a), 1.05 + 0.55 * math.sin(a), Z_T + 4.70),
                   0.10, terracotta_dk, depth=0.08)

    # Recessed arched side windows and the east entrance.
    if lod < 2:
        for wx, wy in ((-2.6, -2.31), (0.0, -2.31), (2.2, -2.31)):
            arched_frame(m, wx, wy, 0.0, -1.0, 1.0, 0.0, Z_T + 1.60, 0.86, 1.55,
                         0.10, dark, bell_st)
        for wx, wy in ((-2.6, 4.41), (0.0, 4.41), (2.2, 4.41)):
            arched_frame(m, wx, wy, 0.0, 1.0, 1.0, 0.0, Z_T + 1.60, 0.86, 1.55,
                         0.10, dark, bell_st)
        arched_frame(m, 4.28, 1.05, 1.0, 0.0, 0.0, 1.0, Z_T + 0.10, 1.35, 2.45,
                     0.10, dark, timber)

    # Arched south side portico with oak doors.
    px, py = -3.2, -2.31
    for sx in (-1, 1):
        m.block(px + sx * 1.35, py - 0.65, Z_T, 0.42, 0.42, 2.95, bell_st)
    m.block(px, py - 0.65, Z_T + 2.70, 3.20, 0.50, 0.32, bell_band)
    if lod < 2:
        m.block(px, py - 0.66, Z_T + 3.00, 3.40, 0.90, 0.24, terracotta)
        m.block(px, py - 0.66, Z_T + 3.24, 3.20, 0.70, 0.10, terracotta_dk)
        # Oak double doors set into the shadowed south opening.
        for side in (-1, 1):
            m.block(px + side * 0.34, py - 0.02, Z_T + 0.08, 0.62, 0.14, 2.30, timber)
        m.block(px, py - 0.02, Z_T + 2.38, 1.38, 0.16, 0.22, bell_band)
        for k in range(3):
            m.block(px - 0.45, py - 0.30, Z_T + 0.36 + k * 0.52, 1.90, 0.36, 0.10,
                    terrace_lt)

    # --- 3. Twin whitewashed roof domes with drum windows and iron crosses ---
    z_d0 = Z_T + 5.30
    section(m, -0.70, 1.05, [(z_d0, 1.38), (z_d0 + 1.75, 1.32), (z_d0 + 1.95, 1.46)],
            white, (16, 10, 6)[lod])
    add_smooth_dome(m, -0.70, 1.05, z_d0 + 1.95, 1.32, 1.18, white, lod)
    add_cross(m, -0.70, 1.05, z_d0 + 3.05, 0.95, metal, lod)
    if lod < 2:
        for k in range(6 if lod == 0 else 4):
            a = math.tau * k / (6 if lod == 0 else 4) + math.pi / 6.0
            rx, ry = -0.70 + 1.34 * math.cos(a), 1.05 + 1.34 * math.sin(a)
            m.block(rx, ry, z_d0 + 0.55, 0.34, 0.34, 0.95, dark)

    # Secondary slender drum/dome.
    section(m, +1.85, 1.05, [(z_d0, 0.96), (z_d0 + 2.05, 0.92), (z_d0 + 2.22, 1.04)],
            white, (14, 10, 6)[lod])
    add_smooth_dome(m, +1.85, 1.05, z_d0 + 2.22, 0.92, 0.85, white, lod)
    add_cross(m, +1.85, 1.05, z_d0 + 3.02, 0.82, metal, lod)
    if lod < 2:
        for k in range(4):
            a = math.tau * k / 4.0 + math.pi / 4.0
            rx, ry = 1.85 + 0.92 * math.cos(a), 1.05 + 0.92 * math.sin(a)
            m.block(rx, ry, z_d0 + 0.55, 0.28, 0.28, 0.85, dark)

    # --- 4. Detached banded stone kampanario with an open arched bell-cote ---
    bx, by = +3.85, -3.35
    # Banded lower shaft (z = Z_T .. Z_T + 4.4)
    for k in range(9 if lod == 0 else 6):
        z = Z_T + k * 4.4 / (9 if lod == 0 else 6)
        m.block(bx, by, z, 2.78 if k % 2 else 2.70, 2.78 if k % 2 else 2.70,
                4.4 / (9 if lod == 0 else 6) + 0.02,
                bell_band if k % 2 else bell_st)
    m.block(bx, by, Z_T, 3.02, 3.02, 0.32, bell_band)
    m.block(bx, by, Z_T + 4.40, 3.00, 3.00, 0.35, bell_band)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k in range(6 if lod == 0 else 3):
                    m.block(bx + sx * 1.27, by + sy * 1.27, Z_T + 0.45 + k * 0.66,
                            0.30, 0.30, 0.55, bell_st if k % 2 else bell_band)

    # Open belfry stage: four piers, arched heads, yoke and suspended bronze bell.
    pz0, pz1 = Z_T + 4.75, Z_T + 8.35
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(bx + sx * 1.05, by + sy * 1.05, pz0, 0.52, 0.52, pz1 - pz0,
                    bell_st if lod < 2 else bell_band)
    if lod < 2:
        for side in range(4):
            ang = side * math.pi / 2.0
            nx, ny = math.cos(ang), math.sin(ang)
            tx, ty = -ny, nx
            for t0, t1, z0, z1 in ((-0.79, 0.0, pz1 - 0.55, pz1 - 0.28),
                                   (0.0, 0.79, pz1 - 0.28, pz1 - 0.55)):
                m.beam((bx + nx * 1.05 + tx * t0, by + ny * 1.05 + ty * t0, z0),
                       (bx + nx * 1.05 + tx * t1, by + ny * 1.05 + ty * t1, z1),
                       0.16, bell_band, depth=0.16)
        # Yoke beam and suspended bell.
        m.block(bx, by, pz1 - 1.05, 2.10, 0.20, 0.20, timber)
        section(m, bx, by, [(pz1 - 1.62, 0.30), (pz1 - 1.52, 0.52),
                            (pz1 - 1.20, 0.58), (pz1 - 0.90, 0.46),
                            (pz1 - 0.82, 0.30)], bronze, 10)
    m.block(bx, by, Z_T + 8.35, 2.85, 2.85, 0.42, bell_band)
    add_smooth_dome(m, bx, by, Z_T + 8.77, 1.18, 1.25, white, lod)
    add_cross(m, bx, by, Z_T + 9.95, 1.25, metal, lod)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8
            m.block(bx + 1.10 * math.cos(a), by + 1.10 * math.sin(a),
                    Z_T + 8.77, 0.12, 0.12, 0.86, dark)


if __name__ == "__main__":
    # Grade at highest GLO-90 peak vertex (5.60, 4.82 m -> 252.91 m MSL).
    export("lycabettus-st-george", SIZE, build, grade=(5.60, 4.82))
