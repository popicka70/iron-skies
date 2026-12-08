"""Peter and Paul Cathedral, Peter and Paul Fortress, Leningrad - summer 1944.

Domenico Trezzini, 1712-1733; the 1857-58 metal spire by Konstantin Ton and
Dmitry Zhuravsky.  Model state: the spire's siege camouflage paint and the
angel's burlap cover were removed in 1944 (the gilding was not renewed until
1957, so the spire is weathered gold toned with ochre); the cathedral's
facades were not restored until 1952, so the walls are weathered and the
glazing is dark.

Round 31 (wave 31A, model-only): crisp golden-ochre plastered wall bays with
paired white Corinthian pilasters; two tiers of tall round-arched clerestory
windows with deep reveals, stone sills and keystones; a proper west portal with
pediment, scroll-volute buttresses and a carved tympanum; an articulated belfry
with paired pilasters, tall louvred arched openings on every stage, an open
arched lantern stage and a ribbed, collared gilded spire with its ball, angel
and cross to the unchanged 122.5 m apex; an arcaded east chapel-dome drum with
ribs and lantern; a neo-baroque Grand Ducal Burial Vault drum, ribbed dome,
lantern and pilastered facade on the east annex; standing-seam roofs, white
string courses, and a continuous battered foundation skirt to -8.0 m.  Still
colour-only PBR with 0 textures.

Anchor: relation/2594681 in the pinned 2026-12-04 north-western federal
district extract (building=yes, amenity=place_of_worship, Q736587), the
cathedral plus the Grand Ducal Burial Vault.  Oriented envelope 69.961 x
35.653 m, long edge bearing 34.7055 deg; +X runs west->east along the nave,
+Y is 90 deg left.  Real dimensions: 61 m long, 27.5 m wide, 15 m to the
cornice, 122.5 m to the angel's cross (St Petersburg Encyclopaedia;
spbmuzei.ru).  The mapped ring widens to 30.4 m over the side chapels and
carries the burial-vault annex east of the cathedral; the model keeps the
surveyed 61 m nave inside it.

The plan and colour check uses the public-domain Detroit Publishing
photochrome, 1896-97, Library of Congress (no known restrictions).  No image
is embedded or shipped.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (69.961, 35.653)
BASE = -8.0

# Ring in the model frame (model_placement envelope, origin = envelope centre).
# x -35.0..35.0, y -17.8..17.8; the nave body y -12.6..17.8.
BODY_W = 30.4
BODY_Y = 2.6
NAVE_W = 15.2


def box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    tx0, tx1, ty0, ty1 = top or (x0, x1, y0, y1)
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    hi = [(tx0, ty0, z1), (tx1, ty0, z1), (tx1, ty1, z1), (tx0, ty1, z1)]
    m.prism(lo, hi, mat)


def gable(m, x0, x1, y0, y1, z, rise, mat):
    m.add([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z),
           (x0, (y0+y1)/2, z+rise), (x1, (y0+y1)/2, z+rise)],
          [(0, 1, 5, 4), (2, 3, 4, 5), (0, 3, 4), (2, 1, 5)], mat)


def hip_roof(m, x0, x1, y0, y1, z, rise, mat, *, hip=0.0):
    xm, ym = (x0+x1)/2, (y0+y1)/2
    base = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    if hip:
        a = (xm, y0+hip, z+rise)
        b = (xm, y1-hip, z+rise)
        m.add([*base, a, b], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)
    else:
        a = (x0+hip, ym, z+rise)
        b = (x1-hip, ym, z+rise)
        m.add([*base, a, b], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)


def _arch_outline(w, h, n_arc=6):
    """Round-arched opening outline in (u, z), CCW in the outward-facing frame."""
    r = w * 0.5
    spring = max(0.05, h - r)
    pts = [(-r, 0.0), (r, 0.0), (r, spring)]
    for i in range(1, n_arc):
        a = math.pi * i / n_arc
        pts.append((r * math.cos(a), spring + r * math.sin(a)))
    pts.append((-r, spring))
    return pts


def arch_slab(m, cx, cy, t, n, z0, w, h, off0, off1, mat, n_arc=6):
    """Slab between two n-offsets, capped so its outer face is visible."""
    pts = _arch_outline(w, h, n_arc)
    inner = [(cx + t[0] * u + n[0] * off0,
              cy + t[1] * u + n[1] * off0, z0 + z) for u, z in pts]
    outer = [(cx + t[0] * u + n[0] * off1,
              cy + t[1] * u + n[1] * off1, z0 + z) for u, z in pts]
    rn = (t[1], -t[0])
    if (rn[0] * n[0] + rn[1] * n[1]) > 0:
        m.prism(outer, inner, mat)
    else:
        m.prism(inner, outer, mat)


def arch_window(m, x, y, z0, w, h, trim, dark, lod, *, t, n, out=0.0,
                surround=0.28, sill=True):
    """Deep-revealed arched window with pale stone surround and keystone."""
    if lod > 1:
        return
    arch_slab(m, x, y, t, n, z0, w + surround * 2, h + surround,
              out - 0.26, out + 0.02, trim, 5 if lod == 0 else 4)
    arch_slab(m, x, y, t, n, z0, w, h, out - 0.18, out + 0.09, dark,
              5 if lod == 0 else 4)
    if lod == 0:
        # Projecting keystone and sill.
        kx = x + n[0] * (out + 0.05)
        ky = y + n[1] * (out + 0.05)
        m.beam((kx - t[0] * 0.16, ky - t[1] * 0.16, z0 + h - 0.12),
               (kx + t[0] * 0.16, ky + t[1] * 0.16, z0 + h - 0.12),
               0.26, trim, depth=0.34)
        if sill:
            sx = x + n[0] * (out + 0.02)
            sy = y + n[1] * (out + 0.02)
            m.beam((sx - t[0] * (w * 0.5 + 0.28), sy - t[1] * (w * 0.5 + 0.28),
                    z0 - 0.18),
                   (sx + t[0] * (w * 0.5 + 0.28), sy + t[1] * (w * 0.5 + 0.28),
                    z0 - 0.18), 0.30, trim, depth=0.22)


def pilaster(m, x, y, z0, z1, w, d, mat, trim, lod, *, t, n, base=True,
             capital=True):
    """Paired-order Corinthian pilaster: plinth, shaft, moulded capital."""
    if lod > 2:
        return
    cx = x + n[0] * d * 0.5
    cy = y + n[1] * d * 0.5
    box(m, cx - t[0] * w * 0.5 - n[0] * d * 0.5,
        cx + t[0] * w * 0.5 + n[0] * d * 0.5,
        cy - t[1] * w * 0.5 - n[1] * d * 0.5,
        cy + t[1] * w * 0.5 + n[1] * d * 0.5,
        z0, z1, mat)
    if lod == 0:
        if base:
            bx = x + n[0] * (d + 0.10) * 0.5
            by = y + n[1] * (d + 0.10) * 0.5
            box(m, bx - t[0] * (w * 0.5 + 0.12) - n[0] * (d + 0.10) * 0.5,
                bx + t[0] * (w * 0.5 + 0.12) + n[0] * (d + 0.10) * 0.5,
                by - t[1] * (w * 0.5 + 0.12) - n[1] * (d + 0.10) * 0.5,
                by + t[1] * (w * 0.5 + 0.12) + n[1] * (d + 0.10) * 0.5,
                z0, z0 + 0.55, trim)
        if capital:
            cx2 = x + n[0] * (d + 0.12) * 0.5
            cy2 = y + n[1] * (d + 0.12) * 0.5
            box(m, cx2 - t[0] * (w * 0.5 + 0.14) - n[0] * (d + 0.12) * 0.5,
                cx2 + t[0] * (w * 0.5 + 0.14) + n[0] * (d + 0.12) * 0.5,
                cy2 - t[1] * (w * 0.5 + 0.14) - n[1] * (d + 0.12) * 0.5,
                cy2 + t[1] * (w * 0.5 + 0.14) + n[1] * (d + 0.12) * 0.5,
                z1 - 0.55, z1, trim)


def volute(m, x, y, z0, z1, w, d, mat, trim, lod, *, t, n):
    """Baroque scroll-volute buttress (S-curve) at a belfry corner."""
    if lod > 1:
        return
    segs = 4
    for i in range(segs):
        f0, f1 = i / segs, (i + 1) / segs
        zz0 = z0 + (z1 - z0) * f0
        zz1 = z0 + (z1 - z0) * f1
        k = math.sin(math.pi * f0) * 0.55 + 0.55
        ww = w * k
        dd = d * k
        box(m, x - ww * 0.5, x + ww * 0.5, y - dd * 0.5, y + dd * 0.5, zz0, zz1, mat)
    if lod == 0:
        box(m, x - w * 0.75, x + w * 0.75, y - d * 0.75, y + d * 0.75,
            z1 - 0.3, z1 + 0.25, trim)


def build(mesh, lod):
    wall = material("Weathered Peter-Paul ochre", (0.50, 0.40, 0.225), 0.90)
    wall_dark = material("Weathered shaded wall", (0.405, 0.335, 0.205), 0.90)
    trim = material("White stone dressings", (0.72, 0.70, 0.63), 0.86)
    roof = material("Dark green-grey metal roof", (0.04, 0.05, 0.045), 0.78, 0.1)
    gold = material("Weathered gold spire (1944 ochre-toned)", (0.66, 0.47, 0.14), 0.34, 0.65)
    gold_dark = material("Dull gold crown", (0.48, 0.33, 0.09), 0.42, 0.5)
    dark = material("Dark glazing and openings", (0.025, 0.03, 0.035), 0.95, double_sided=True)
    stone = material("Granite plinth and footings", (0.30, 0.29, 0.27), 0.94)
    m = mesh

    y0, y1 = -12.6, 17.8
    tx, ty = -21.0, 2.6

    # --- Continuous battered foundation skirt following the three masses ---
    box(m, -31.0, 26.3, y0 - 0.45, y1 + 0.45, BASE, -1.2, stone,
        top=(-30.8, 26.1, y0 - 0.12, y1 + 0.12))
    box(m, -35.35, -30.7, -2.25, 6.35, BASE, -1.2, stone,
        top=(-35.0, -30.7, -2.0, 6.1))
    box(m, 25.8, 35.25, -10.5, 13.15, BASE, -1.2, stone,
        top=(26.0, 35.0, -10.2, 12.85))
    box(m, -31.4, 26.6, y0 - 0.5, y1 + 0.5, BASE, 0.8, stone)
    box(m, 26.0, 35.2, -10.4, 13.05, BASE, 0.55, stone)

    # --- Nave body ---
    box(m, -30.7, 26.0, y0, y1, 0.0, 15.0, wall)
    # White string courses and main cornice.
    for zc in (4.6, 9.4, 14.4):
        box(m, -30.9, 26.2, y0 - 0.22, y1 + 0.22, zc, zc + 0.34, trim)
    box(m, -30.9, 26.2, y0 - 0.28, y1 + 0.28, 14.4, 15.6, trim)
    box(m, -12.0, 26.0, y0 + 0.6, y1 - 0.6, 15.0, 16.4, wall_dark)

    # Paired white pilasters framing the nave bays on both long walls.
    if lod <= 1:
        for i in range(9):
            x = -8.0 + i * 3.8
            for yy, nn in ((y0, (0.0, -1.0)), (y1, (0.0, 1.0))):
                for dx in (-0.30, 0.30):
                    px = x + dx
                    pilaster(m, px, yy, 1.0, 14.2, 0.36, 0.26, trim, trim, lod,
                             t=(1.0, 0.0), n=nn)
        # West front pilasters.
        for k in range(4):
            yy = y0 + 2.6 + k * 5.0
            pilaster(m, -30.7, yy, 1.0, 14.2, 0.40, 0.26, trim, trim, lod,
                     t=(0.0, 1.0), n=(-1.0, 0.0))

    # Two tiers of tall arched windows between the pilasters.
    if lod <= 1:
        for i in range(8):
            x = -6.1 + i * 3.8
            for yy, nn in ((y0, (0.0, -1.0)), (y1, (0.0, 1.0))):
                arch_window(m, x, yy, 4.9, 1.55, 4.5, trim, dark, lod,
                            t=(1.0, 0.0), n=nn)
                arch_window(m, x, yy, 10.2, 1.35, 3.4, trim, dark, lod,
                            t=(1.0, 0.0), n=nn)
        # West front windows.
        for k in range(3):
            yy = y0 + 5.0 + k * 5.0
            arch_window(m, -30.7, yy, 6.4, 1.4, 3.2, trim, dark, lod,
                        t=(0.0, 1.0), n=(-1.0, 0.0))

    # Main nave roof with standing seams and cresting.
    gable(m, -12.0, 26.0, y0+0.4, y1-0.4, 15.2, 5.0, roof)
    if lod == 0:
        box(m, -12.0, 26.0, BODY_Y-0.12, BODY_Y+0.12, 19.9, 20.3, trim)
        xm0, xm1 = -12.0, 26.0
        ym = 0.5 * (y0 + y1)
        n_seam = 11
        for k in range(n_seam):
            xx = xm0 + (xm1 - xm0) * (k + 0.5) / n_seam
            for side in (-1.0, 1.0):
                a = (xx, ym + side * 0.4, 20.15)
                b = (xx, ym + side * (y1 - y0 - 0.8) * 0.5, 15.25)
                m.beam(a, b, 0.10, roof, depth=0.10)

    # --- West portico: steps, six Corinthian columns, entablature, pediment ---
    px0, px1 = -35.0, -30.7
    py0, py1 = -1.8, 5.9
    box(m, px0 - 0.3, px1, py0 - 0.4, py1 + 0.4, BASE, 0.4, stone)
    box(m, px0, px1, py0, py1, 0.4, 1.1, trim)
    box(m, px0 + 0.2, px1, py0 + 0.2, py1 - 0.2, 1.1, 10.8, wall)
    for i in range(6):
        cx = px0 + 0.55 + (px1-px0-1.1) * i / 5
        section(m, cx, py0+0.8, ((0.4, 0.62), (1.1, 0.55), (9.4, 0.46), (10.4, 0.60),
                                  (11.0, 0.72)), trim, 8)
    box(m, px0-0.3, px1, py0-0.3, py1+0.3, 10.7, 11.5, trim)
    # Pediment with a raking cornice and a relief tympanum.
    m.add([(px0-0.4, py0-0.4, 11.5), (px0-0.4, py1+0.4, 11.5),
           (px0-0.4, (py0+py1)/2, 14.5)], [(0, 1, 2)], wall_dark)
    m.add([(px0-0.4, py0-0.4, 11.5), (px1, py0-0.4, 11.5), (px1, py1+0.4, 11.5),
           (px0-0.4, py1+0.4, 11.5)], [(0, 1, 2, 3)], wall_dark)
    if lod == 0:
        for a, b in (((px0-0.4, py0-0.4, 11.5), (px0-0.4, (py0+py1)/2, 14.5)),
                     ((px0-0.4, (py0+py1)/2, 14.5), (px0-0.4, py1+0.4, 11.5))):
            m.beam(a, b, 0.36, trim, depth=0.32)
        # Portal arch and scroll-volute buttresses flanking the portico.
        arch_slab(m, px0-0.35, 0.5 * (py0 + py1), (0.0, 1.0), (-1.0, 0.0),
                  1.2, 3.3, 6.0, -0.24, 0.10, dark, 7)
        arch_slab(m, px0-0.32, 0.5 * (py0 + py1), (0.0, 1.0), (-1.0, 0.0),
                  1.2, 3.9, 6.5, -0.24, 0.02, trim, 7)
        for sy in (py0 + 0.2, py1 - 0.2):
            volute(m, px0 - 0.1, sy, 2.0, 10.6, 1.0, 0.8, wall, trim, lod,
                   t=(0.0, 1.0), n=(-1.0, 0.0))

    # --- Buried Grand Ducal Burial Vault annex: flat roof, parapet, drum+dome ---
    ax0, ax1 = 26.0, 35.0
    ay0, ay1 = -10.2, 12.85
    box(m, ax0, ax1, ay0, ay1, 0.0, 10.5, wall)
    box(m, ax0-0.15, ax1+0.15, ay0-0.15, ay1+0.15, 10.2, 10.9, trim)
    # Balustraded parapet instead of the old plain hip roof.
    if lod <= 1:
        for x0b, x1b, y0b, y1b in ((ax0, ax1, ay0, ay0 + 0.3),
                                   (ax0, ax1, ay1 - 0.3, ay1)):
            box(m, x0b, x1b, y0b, y1b, 10.9, 11.9, trim)
        for y0b, y1b, x0b, x1b in ((ay0, ay1, ax0, ax0 + 0.3),
                                   (ay0, ay1, ax1 - 0.3, ax1)):
            box(m, x0b, x1b, y0b, y1b, 10.9, 11.9, trim)
        # Pilastered annex facade.
        if lod == 0:
            for k in range(4):
                yy = ay0 + 2.2 + k * 3.6
                pilaster(m, ax1, yy, 1.0, 9.8, 0.36, 0.24, trim, trim, lod,
                         t=(0.0, 1.0), n=(1.0, 0.0))
                arch_window(m, ax1, yy + 1.7, 3.6, 1.2, 3.2, trim, dark, lod,
                            t=(0.0, 1.0), n=(1.0, 0.0))
    # Neo-baroque vault drum and ribbed dome.
    dx, dy = 30.6, 1.3
    section(m, dx, dy, [(10.6, 4.5), (11.2, 4.7), (15.6, 4.7), (16.2, 4.4)],
            wall, 12)
    if lod <= 1:
        box(m, dx - 4.9, dx + 4.9, dy - 4.9, dy + 4.9, 15.9, 16.5, trim)
        for k in range(8):
            a = k * math.tau / 8 + math.pi / 8
            wx, wy = dx + 4.72 * math.cos(a), dy + 4.72 * math.sin(a)
            t = (-math.sin(a), math.cos(a))
            n = (math.cos(a), math.sin(a))
            arch_window(m, wx, wy, 12.1, 1.2, 3.0, trim, dark, lod, t=t, n=n,
                        surround=0.22)
    # Ribbed ogival dome + lantern and cross.
    section(m, dx, dy, [(16.4, 4.45), (18.2, 4.2), (20.4, 2.9), (22.0, 1.4),
                        (22.8, 0.55)], roof, 12)
    if lod == 0:
        for k in range(8):
            a = k * math.tau / 8 + math.pi / 8
            ca, sa = math.cos(a), math.sin(a)
            for p, q in (((16.5, 4.45), (18.3, 4.2)), ((18.3, 4.2), (20.5, 2.9)),
                         ((20.5, 2.9), (22.1, 1.4))):
                m.beam((dx + ca * p[1], dy + sa * p[1], p[0]),
                       (dx + ca * q[1], dy + sa * q[1], q[0]),
                       0.14, gold_dark, depth=0.12)
    section(m, dx, dy, [(22.7, 0.9), (23.4, 0.75), (24.0, 0.35)], gold_dark, 8)
    m.beam((dx, dy, 24.0), (dx, dy, 25.8), 0.16, gold_dark, sides=5)
    m.beam((dx - 0.45, dy, 25.1), (dx + 0.45, dy, 25.1), 0.10, gold_dark, sides=4)

    # --- Belfry: three diminishing square stages on the west front ---
    # Stage 1 (0-25 m) with paired corner pilasters and a west portal.
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.beam((tx + sx*9.35, ty + sy*9.35, 1.0),
                   (tx + sx*8.25, ty + sy*8.25, 25.0), 1.0, trim, sides=4)
    if lod <= 1:
        for face, (fx, fy, fw) in enumerate(((tx, ty-9.38, 8.8), (tx, ty+9.38, 8.8),
                                             (tx-9.38, ty, 8.8), (tx+9.38, ty, 8.8))):
            if face < 2:
                n = (0.0, -1.0 if face == 0 else 1.0)
                t = (1.0, 0.0)
            else:
                n = (-1.0 if face == 2 else 1.0, 0.0)
                t = (0.0, 1.0)
            arch_window(m, fx, fy, 8.0, 2.4, 8.0, trim, dark, lod, t=t, n=n,
                        surround=0.40, sill=False)
            arch_window(m, fx, fy, 26.5, 2.2, 7.0, trim, dark, lod, t=t, n=n,
                        surround=0.36, sill=False)
    # West portal of the belfry at ground level.
    if lod == 0:
        arch_slab(m, tx - 9.42, ty, (0.0, 1.0), (-1.0, 0.0), 1.0, 4.2, 6.2,
                  -0.3, 0.12, dark, 7)
        arch_slab(m, tx - 9.40, ty, (0.0, 1.0), (-1.0, 0.0), 1.0, 4.9, 6.8,
                  -0.28, 0.02, trim, 7)
    box(m, tx-9.4, tx+9.4, ty-9.4, ty+9.4, 0.0, 25.0, wall)

    # Stage 2 (25-39 m): open louvred belfry bays on every face.
    box(m, tx-8.2, tx+8.2, ty-8.2, ty+8.2, 25.0, 39.0, wall)
    box(m, tx-8.4, tx+8.4, ty-8.4, ty+8.4, 38.4, 39.6, trim)
    if lod <= 1:
        for face, (fx, fy) in enumerate(((tx, ty-8.22), (tx, ty+8.22),
                                         (tx-8.22, ty), (tx+8.22, ty))):
            if face < 2:
                n = (0.0, -1.0 if face == 0 else 1.0)
                t = (1.0, 0.0)
            else:
                n = (-1.0 if face == 2 else 1.0, 0.0)
                t = (0.0, 1.0)
            arch_window(m, fx, fy, 27.6, 4.2, 9.4, trim, dark, lod, t=t, n=n,
                        surround=0.42, sill=False)
            if lod == 0:
                # Louvre slats inside the dark belfry opening.
                for k in range(6):
                    zc = 28.4 + k * 1.35
                    m.beam((fx - t[0] * 1.7, fy - t[1] * 1.7, zc),
                           (fx + t[0] * 1.7, fy + t[1] * 1.7, zc),
                           0.12, trim, depth=0.18)
    # Corner volutes between stage 2 and stage 3.
    if lod <= 1:
        for sx in (-1, 1):
            for sy in (-1, 1):
                volute(m, tx + sx*8.0, ty + sy*8.0, 39.0, 44.0, 1.9, 1.9,
                       wall, trim, lod, t=(1.0, 0.0), n=(sx, 0.0))

    # Stage 3 (39-52 m).
    box(m, tx-7.0, tx+7.0, ty-7.0, ty+7.0, 39.0, 52.0, wall)
    box(m, tx-7.2, tx+7.2, ty-7.2, ty+7.2, 51.4, 52.6, trim)
    if lod <= 1:
        for face, (fx, fy) in enumerate(((tx, ty-7.02), (tx, ty+7.02),
                                         (tx-7.02, ty), (tx+7.02, ty))):
            if face < 2:
                n = (0.0, -1.0 if face == 0 else 1.0)
                t = (1.0, 0.0)
            else:
                n = (-1.0 if face == 2 else 1.0, 0.0)
                t = (0.0, 1.0)
            arch_window(m, fx, fy, 41.5, 3.4, 8.2, trim, dark, lod, t=t, n=n,
                        surround=0.38, sill=False)
            if lod == 0:
                for k in range(4):
                    zc = 42.2 + k * 1.5
                    m.beam((fx - t[0] * 1.35, fy - t[1] * 1.35, zc),
                           (fx + t[0] * 1.35, fy + t[1] * 1.35, zc),
                           0.10, trim, depth=0.16)
        for sx in (-1, 1):
            for sy in (-1, 1):
                volute(m, tx + sx*6.9, ty + sy*6.9, 39.0, 44.5, 1.4, 1.4,
                       wall, trim, lod, t=(1.0, 0.0), n=(sx, 0.0))

    # Stage 3 cornice and an open arched octagonal lantern (52-56.6 m).
    section(m, tx, ty, [(52.0, 6.6), (52.6, 6.75), (56.0, 6.75), (56.6, 6.4)],
            wall, 8, math.pi/8)
    if lod <= 1:
        for k in range(8):
            a = math.pi/8 + k*math.tau/8
            ca, sa = math.cos(a), math.sin(a)
            arch_window(m, tx + 6.68*ca, ty + 6.68*sa, 52.9, 2.3, 3.2, trim,
                        dark, lod, t=(-sa, ca), n=(ca, sa), surround=0.22,
                        sill=False)
        box(m, tx-6.9, tx+6.9, ty-6.9, ty+6.9, 56.2, 56.8, trim)

    # Gilded crown and ribbed needle spire to the unchanged 122.5 m cross.
    section(m, tx, ty, [(56.4, 6.5), (60.0, 5.4), (63.5, 3.2), (66.0, 1.7)],
            gold_dark, 8, math.pi/8)
    if lod == 0:
        for k in range(8):
            a = math.pi/8 + k*math.tau/8
            ca, sa = math.cos(a), math.sin(a)
            m.beam((tx + 6.6*ca, ty + 6.6*sa, 56.5),
                   (tx + 1.75*ca, ty + 1.75*sa, 65.9), 0.16, gold,
                   depth=0.14, sides=4)
    section(m, tx, ty, [(65.8, 2.05), (72.0, 1.75), (100.0, 0.62), (112.6, 0.30)],
            gold, 8, math.pi/8)
    if lod == 0:
        # Eight gilded arris ribs and three collar rings on the needle.
        for k in range(8):
            a = math.pi/8 + k*math.tau/8
            ca, sa = math.cos(a), math.sin(a)
            for p, q in (((65.8, 2.05), (72.0, 1.75)), ((72.0, 1.75), (86.0, 1.05)),
                         ((86.0, 1.05), (100.0, 0.62)), ((100.0, 0.62), (112.6, 0.30))):
                m.beam((tx + ca*p[1], ty + sa*p[1], p[0]),
                       (tx + ca*q[1], ty + sa*q[1], q[0]), 0.11, gold_dark,
                       depth=0.10, sides=4)
        for zc, rr in ((74.0, 1.62), (88.0, 0.98), (101.5, 0.55)):
            section(m, tx, ty, [(zc, rr + 0.06), (zc + 0.28, rr + 0.09),
                                (zc + 0.50, rr + 0.03)], gold_dark, 8, math.pi/8)
    # Ball, angel and cross (silhouette only; 3.2 m figure, 6.5 m cross).
    section(m, tx, ty, [(112.4, 0.34), (113.6, 0.62), (115.0, 0.30)], gold_dark, 8)
    m.beam((tx, ty, 115.0), (tx, ty, 118.6), 0.55, gold_dark, sides=6)
    m.beam((tx-0.9, ty, 117.2), (tx+0.9, ty, 117.2), 0.22, gold_dark, sides=5)
    m.beam((tx, ty, 118.6), (tx, ty, 122.5), 0.26, gold_dark, sides=5)

    # --- East chapel dome: arcaded drum, ribs, lantern ---
    ddx, ddy = 8.0, BODY_Y
    section(m, ddx, ddy, [(20.6, 4.1), (22.0, 4.3), (25.8, 4.3), (26.8, 4.0)],
            wall, 8, math.pi/8)
    if lod < 2:
        box(m, ddx-4.5, ddx+4.5, ddy-4.5, ddy+4.5, 26.2, 26.8, trim)
        for i in range(8):
            a = math.pi/8 + i*math.tau/8
            ca, sa = math.cos(a), math.sin(a)
            arch_window(m, ddx + 4.32*ca, ddy + 4.32*sa, 22.0, 1.5, 3.0, trim,
                        dark, lod, t=(-sa, ca), n=(ca, sa), surround=0.20,
                        sill=False)
    section(m, ddx, ddy, [(26.6, 4.1), (28.4, 3.5), (31.4, 1.7), (33.0, 0.5)],
            roof, 8, math.pi/8)
    if lod == 0:
        for i in range(8):
            a = math.pi/8 + i*math.tau/8
            ca, sa = math.cos(a), math.sin(a)
            for p, q in (((26.7, 4.1), (28.5, 3.5)), ((28.5, 3.5), (31.5, 1.7))):
                m.beam((ddx + ca*p[1], ddy + sa*p[1], p[0]),
                       (ddx + ca*q[1], ddy + sa*q[1], q[0]), 0.12, gold_dark,
                       depth=0.10)
    section(m, ddx, ddy, [(32.8, 0.55), (34.4, 0.42), (36.4, 0.12)], gold_dark, 8)
    m.beam((ddx, ddy, 36.4), (ddx, ddy, 38.2), 0.12, gold_dark, sides=5)


if __name__ == "__main__":
    export("peter-and-paul-cathedral", SIZE, build, grade=(0.0, 0.0))
