"""Frauenkirche Dresden, Saxony (spec 0010 R22, germany-central-1944).

George Baehr, 1726-1743 (Lutheran High Baroque Elbe sandstone; 50.02 x 41.96 m
footprint, 26.15 m diameter 'Steinerne Glocke' stone bell dome, four corner
stair towers, semicircular eastern choir apse, total height 91.23 m to the
gilded cross).

Mid-1944 state: standing completely intact (destroyed in the 13-15 February 1945
firestorm). Coloured as soot-darkened 18th-century Saxon Elbe sandstone per the
pre-war Dresden Elbe panorama photochrom (darkened grey-ochre / warm soot-grey
stone, not the pale honey sandstone of the 2005 reconstruction). Plain
architectural exterior only.

OSM anchor: way/23040893 in the pinned Saxony extract (sachsen-261201.osm.pbf),
1,828.4 m2 footprint, oriented envelope 51.570 x 44.087 m with +X bearing
90.0527 deg (+X east out the semicircular choir apse, -X west toward Neumarkt,
square church and Stone Bell dome centered at x = -3.6 m).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 118.26 m MSL,
local urban DSM span 13.86 m). Deep -14.0 m stone footings with no flat apron.

Wave 43G (model-only): inside the unchanged 51.570 x 44.087 m frame, 90.0527 deg
heading, -14.0 m footings, 51.8 m tower and 91.23 m cross the soot-darkened
Elbe sandstone block gains a rusticated plinth, giant-order pilasters, moulded
string courses and a dentilled cornice, tall round-headed traceried nave
windows with keystones and pediments, scalloped volute gables with oculi, a
semicircular east choir apse with pilasters and windows, four 51.8 m corner
stair towers with concave ogee copper hoods and finials, and the ribbed
'Steinerne Glocke' bell dome with dormer lucarnes, an open columned stone
lantern, a copper cupola and the gilded cross. Stone stays <= 0.43 linear RGB;
0 textures.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (51.570, 44.087)
BASE = -14.0
CX = -3.60  # Center of square body and Stone Bell dome inside way/23040893


def make_materials():
    return {
        # Soot-darkened 1944 Elbe sandstone (per pre-1945 photochroms & photos)
        "stone": material("DresdenSootStone", (0.330, 0.310, 0.268), 0.92),
        "stone_dark": material("DresdenBellSoot", (0.285, 0.268, 0.230), 0.94),
        "trim": material("DresdenTrimStone", (0.370, 0.350, 0.305), 0.90),
        "plinth": material("DresdenPlinth", (0.255, 0.235, 0.200), 0.96),
        "copper": material("DresdenPatinaCopper", (0.090, 0.195, 0.160), 0.56,
                           metallic=0.35),
        "copper_dark": material("DresdenCopperRib", (0.060, 0.135, 0.110), 0.54,
                                metallic=0.40),
        "gold": material("DresdenGiltCross", (0.560, 0.430, 0.160), 0.34,
                         metallic=0.78),
        "dark": material("DresdenWindow", (0.035, 0.038, 0.045), 0.82),
    }


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _radial_window(m, cx, cy, r, ang, z0, z1, w, mat_void, mat_trim, lod,
                   *, head=0.0):
    """Tall window applied to a faceted circular apse wall."""
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa * (w / 2.0), ca * (w / 2.0)
    ox, oy = cx + r * ca, cy + r * sa
    n = (12, 8, 6)[lod]
    if head <= 0.0:
        pts = [(ox - tx, oy - ty, z0), (ox - tx, oy - ty, z1),
               (ox + tx, oy + ty, z1), (ox + tx, oy + ty, z0)]
        m.add(pts, [(0, 1, 2, 3)], mat_void)
    else:
        pts = [(ox - tx, oy - ty, z0), (ox + tx, oy + ty, z0),
               (ox + tx, oy + ty, z1 - head)]
        for i in range(1, n + 1):
            a = math.pi * i / n
            pts.append((ox + tx * math.cos(a), oy + ty * math.cos(a),
                        z1 - head + head * math.sin(a)))
        m.add(pts, [tuple(range(len(pts)))], mat_void)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        ax = a[0] + ca * 0.20
        ay = a[1] + sa * 0.20
        bx = b[0] + ca * 0.20
        by = b[1] + sa * 0.20
        dx, dy = bx - ax, by - ay
        ll = math.hypot(dx, dy) or 1.0
        s_ = min(0.07, ll * 0.25)
        m.beam((ax + dx / ll * s_, ay + dy / ll * s_, a[2] + 0.02),
               (bx - dx / ll * s_, by - dy / ll * s_, b[2] + 0.02),
               0.16, mat_trim, sides=4)
    if lod == 0:
        m.beam((ox + ca * 0.22, oy + sa * 0.22, z0 + 0.1),
               (ox + ca * 0.22, oy + sa * 0.22, z1 - head + 0.2),
               0.11, mat_trim, sides=4)


def _arched_window(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod,
                   *, keystone=True, pediment=None, tracery=True):
    """Round-headed multi-pane window with stone surround and keystone."""
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw * 0.86
    spring = z0 + h - r
    off = 0.12
    n = (9, 7, 5)[lod]
    pts = [(cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring)]
    for i in range(1, n + 1):
        a = math.pi * i / n
        pts.append((cx + nx * off + tx * hw * math.cos(a),
                    cy + ny * off + ty * hw * math.cos(a),
                    spring + r * math.sin(a)))
    m.add(pts, [tuple(range(len(pts)))], mat_void)
    outline = pts
    for a, b in zip(outline, outline[1:] + outline[:1]):
        ax, ay, az = a[0] + nx * 0.07, a[1] + ny * 0.07, a[2] + 0.02
        bx, by, bz = b[0] + nx * 0.07, b[1] + ny * 0.07, b[2] + 0.02
        dx, dy, dz = bx - ax, by - ay, bz - az
        ll = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        s_ = min(0.07, ll * 0.22)
        m.beam((ax + dx / ll * s_, ay + dy / ll * s_, az + dz / ll * s_),
               (bx - dx / ll * s_, by - dy / ll * s_, bz - dz / ll * s_),
               0.18, mat_trim, sides=4)
    # sill
    if abs(nx) >= abs(ny):
        _box(m, cx + nx * 0.12 - 0.10, cx + nx * 0.12 + 0.10,
             cy - (w + 0.5) / 2, cy + (w + 0.5) / 2, z0 - 0.16, z0, mat_trim)
    else:
        _box(m, cx - (w + 0.5) / 2, cx + (w + 0.5) / 2,
             cy + ny * 0.12 - 0.10, cy + ny * 0.12 + 0.10, z0 - 0.16, z0,
             mat_trim)
    if keystone:
        if abs(nx) >= abs(ny):
            _box(m, cx + nx * 0.14 - 0.13, cx + nx * 0.14 + 0.13,
                 cy - 0.27, cy + 0.27, spring + r - 0.02, spring + r + 0.60,
                 mat_trim)
        else:
            _box(m, cx - 0.27, cx + 0.27, cy + ny * 0.14 - 0.13,
                 cy + ny * 0.14 + 0.13, spring + r - 0.02, spring + r + 0.60,
                 mat_trim)
    if lod == 0 and tracery:
        m.beam((cx + nx * 0.15, cy + ny * 0.15, z0 + 0.1),
               (cx + nx * 0.15, cy + ny * 0.15, spring + r * 0.7),
               0.12, mat_trim, sides=4)
        m.beam((cx - tx * hw + nx * 0.15, cy - ty * hw + ny * 0.15,
                z0 + h * 0.45),
               (cx + tx * hw + nx * 0.15, cy + ty * hw + ny * 0.15,
                z0 + h * 0.45), 0.10, mat_trim, sides=4)
    if pediment is not None:
        pw = w + 0.95
        top_z = spring + r + 0.36
        if abs(nx) >= abs(ny):
            _box(m, cx + nx * 0.14 - 0.17, cx + nx * 0.14 + 0.17,
                 cy - pw / 2, cy + pw / 2, top_z, top_z + 0.28, mat_trim)
            if pediment == "segment":
                levels = [(top_z + 0.28, pw * 0.50),
                          (top_z + 0.60, pw * 0.34),
                          (top_z + 0.98, pw * 0.16)]
            else:
                levels = [(top_z + 0.28, pw * 0.50),
                          (top_z + 1.00, pw * 0.04)]
            for k in range(len(levels) - 1):
                z0a, w0 = levels[k]
                z1a, w1 = levels[k + 1]
                _box(m, cx + nx * 0.14 - 0.17, cx + nx * 0.14 + 0.17,
                     cy - w0 / 2, cy + w0 / 2, z0a, z0a + 0.16, mat_trim)
                _box(m, cx + nx * 0.14 - 0.17, cx + nx * 0.14 + 0.17,
                     cy - w1 / 2, cy + w1 / 2, z0a + 0.16, z1a, mat_trim)
        else:
            _box(m, cx - pw / 2, cx + pw / 2,
                 cy + ny * 0.14 - 0.17, cy + ny * 0.14 + 0.17, top_z,
                 top_z + 0.28, mat_trim)
            if pediment == "segment":
                levels = [(top_z + 0.28, pw * 0.50),
                          (top_z + 0.60, pw * 0.34),
                          (top_z + 0.98, pw * 0.16)]
            else:
                levels = [(top_z + 0.28, pw * 0.50),
                          (top_z + 1.00, pw * 0.04)]
            for k in range(len(levels) - 1):
                z0a, w0 = levels[k]
                z1a, w1 = levels[k + 1]
                _box(m, cx - w0 / 2, cx + w0 / 2,
                     cy + ny * 0.14 - 0.17, cy + ny * 0.14 + 0.17, z0a,
                     z0a + 0.16, mat_trim)
                _box(m, cx - w1 / 2, cx + w1 / 2,
                     cy + ny * 0.14 - 0.17, cy + ny * 0.14 + 0.17,
                     z0a + 0.16, z1a, mat_trim)


def _radial_box(m, cx, cy, r, ang, z0, h, depth, width, mat):
    """Box in the radial frame of a circular wall."""
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa, ca
    px, py = cx + r * ca, cy + r * sa

    def ring(z):
        return [(px + ca * a * depth / 2 + tx * b * width / 2,
                 py + sa * a * depth / 2 + ty * b * width / 2, z)
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    m.prism(ring(z0), ring(z0 + h), mat)


def _pilaster(m, cx, cy, z0, z1, w, nx, ny, mat, mat_cap, lod):
    """Giant-order pilaster projecting from a face (nx,ny normal)."""
    depth = 0.34
    if abs(nx) >= 0.5:
        _box(m, cx - depth / 2, cx + depth / 2, cy - w / 2, cy + w / 2,
             z0, z1 - 0.10, mat)
        _box(m, cx - depth / 2 - 0.05, cx + depth / 2 + 0.05,
             cy - w / 2 - 0.10, cy + w / 2 + 0.10, z0 - 0.12, z0 + 0.32,
             mat_cap)
        _box(m, cx - depth / 2 - 0.05, cx + depth / 2 + 0.05,
             cy - w / 2 - 0.12, cy + w / 2 + 0.12, z1 - 0.38, z1 + 0.10,
             mat_cap)
    else:
        _box(m, cx - w / 2, cx + w / 2, cy - depth / 2, cy + depth / 2,
             z0, z1 - 0.10, mat)
        _box(m, cx - w / 2 - 0.10, cx + w / 2 + 0.10,
             cy - depth / 2 - 0.05, cy + depth / 2 + 0.05, z0 - 0.12,
             z0 + 0.32, mat_cap)
        _box(m, cx - w / 2 - 0.12, cx + w / 2 + 0.12,
             cy - depth / 2 - 0.05, cy + depth / 2 + 0.05, z1 - 0.38,
             z1 + 0.10, mat_cap)


def _volute_gable(m, cx, cy, z0, half_w, height, nx, ny, mat, mat_cap, lod):
    """Scalloped Baroque volute gable with an oculus."""
    steps = 5
    for k in range(steps):
        t0 = k / steps
        t1 = (k + 1) / steps
        w0 = half_w * (1.0 - t0) ** 0.72
        w1 = half_w * (1.0 - t1) ** 0.72
        z0a = z0 + height * t0
        z1a = z0 + height * t1
        if abs(nx) >= 0.5:
            m.block(cx, cy, z0a, 0.60, 2 * w0, z1a - z0a, mat_cap,
                    top=(0.52, 2 * w1) if w1 > 0.02 else (0.52, 0.02))
        else:
            m.block(cx, cy, z0a, 2 * w0, 0.60, z1a - z0a, mat_cap,
                    top=(2 * w1, 0.52))
    # oculus in the gable (dark plate with a stone ring)
    if lod < 2:
        r = half_w * 0.24
        n = (12, 8, 6)[lod]
        tx, ty = -ny, nx
        cz = z0 + height * 0.55
        pts = [(cx + nx * 0.34 + tx * r * math.cos(math.tau * i / n),
                cy + ny * 0.34 + ty * r * math.cos(math.tau * i / n),
                cz + r * math.sin(math.tau * i / n)) for i in range(n)]
        m.add(pts, [tuple(range(n))], mat_cap)
        if lod == 0:
            for i in range(n):
                a0 = math.tau * i / n
                a1 = math.tau * (i + 1) / n
                p = (cx + nx * 0.40 + tx * (r + 0.22) * math.cos(a0),
                     cy + ny * 0.40 + ty * (r + 0.22) * math.cos(a0),
                     cz + (r + 0.22) * math.sin(a0))
                q = (cx + nx * 0.40 + tx * (r + 0.22) * math.cos(a1),
                     cy + ny * 0.40 + ty * (r + 0.22) * math.cos(a1),
                     cz + (r + 0.22) * math.sin(a1))
                m.beam(p, q, 0.12, mat, sides=4)


def _balustrade(m, x0, x1, y0, y1, z, mat_rail, mat_post, lod, *, step=1.5):
    _box(m, x0, x1, y0, y1, z, z + 0.14, mat_rail)
    _box(m, x0, x1, y0, y1, z + 0.58, z + 0.72, mat_rail)
    if lod == 0:
        if x1 - x0 >= y1 - y0:
            m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z + 0.14,
                    x1 - x0 - 0.1, (y1 - y0) * 0.55, 0.44, mat_post)
        else:
            m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z + 0.14,
                    (x1 - x0) * 0.55, y1 - y0 - 0.1, 0.44, mat_post)


def _bell_dome(m, cx, cy, z0, z_neck, r_base, r_neck, mat, mat_rib, mat_win,
               lod):
    """George Baehr's concave-to-convex 'Steinerne Glocke' stone bell dome."""
    segs = (32, 22, 14)[lod]
    rings = (15, 11, 7)[lod]
    h = z_neck - z0
    profile = []
    for k in range(rings + 1):
        t = k / rings
        zz = z0 + h * t
        rr = r_neck + (r_base - r_neck) * (math.cos(t * math.pi / 2.0) ** 0.55)
        # slight outward flare near the base (the bell skirt)
        rr *= 1.0 + 0.055 * math.exp(-((t - 0.10) / 0.11) ** 2)
        profile.append((zz, rr))
    verts = []
    for zz, rr in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top = (len(profile) - 1) * segs
    faces.append(tuple(range(top, top + segs)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)

    # eight stone ribs following the curve
    for j in range(8):
        a = math.tau * j / 8
        ca, sa = math.cos(a), math.sin(a)
        pts = [(cx + (rr + 0.06) * ca, cy + (rr + 0.06) * sa, zz)
               for zz, rr in profile[:-1]]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, 0.34 if lod == 0 else 0.46, mat_rib, depth=0.28,
                   sides=4)

    # eight dormer lucarnes around the lower bell
    if lod < 2:
        for j in range(8):
            a = math.tau * j / 8 + math.pi / 8.0
            t = 0.38
            zz = z0 + h * t
            rr = r_neck + (r_base - r_neck) * (math.cos(t * math.pi / 2.0)
                                               ** 1.45)
            ca, sa = math.cos(a), math.sin(a)
            _radial_box(m, cx, cy, rr - 0.35, a, zz - 1.7, 3.1, 1.4, 2.1, mat)
            _radial_box(m, cx, cy, rr + 0.05, a, zz + 1.4, 0.85, 1.7, 1.7,
                        mat_rib)
            if lod == 0:
                _radial_window(m, cx, cy, rr + 0.38, a, zz - 0.9, zz + 1.1,
                               1.15, mat_win, mat_rib, lod)


def _corner_tower(m, cx, cy, mats, lod):
    """51.8 m Baroque corner stair tower with a concave ogee copper hood."""
    stone = mats["stone"]
    trim = mats["trim"]
    trim_d = mats["trim"]
    copper = mats["copper"]
    copper_d = mats["copper_dark"]
    gold = mats["gold"]
    dark = mats["dark"]

    _box(m, cx - 3.84, cx + 3.84, cy - 3.84, cy + 3.84, BASE + 0.4, 3.2,
         mats["plinth"])
    _box(m, cx - 3.65, cx + 3.65, cy - 3.65, cy + 3.65, 3.2, 27.4, stone)
    _box(m, cx - 3.95, cx + 3.95, cy - 3.95, cy + 3.95, 27.0, 27.6, trim)
    for zz in (10.0,):
        _box(m, cx - 3.78, cx + 3.78, cy - 3.78, cy + 3.78, zz, zz + 0.45,
             trim_d)
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _arched_window(m, cx + nx * 3.74, cy + ny * 3.74, 14.0, 1.4, 4.6,
                           nx, ny, dark, trim, lod, keystone=False,
                           tracery=False)
    # octagonal belfry stage
    n_s = (10, 10, 8)[lod]
    section(m, cx, cy, [(27.6, 3.55), (33.6, 3.35), (41.3, 3.2)], stone, n_s)
    section(m, cx, cy, [(33.6, 3.75), (34.3, 3.75)], trim, n_s)
    section(m, cx, cy, [(40.9, 3.65), (41.6, 3.65)], trim, n_s)
    if lod < 2:
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 8.0
            _radial_window(m, cx, cy, 3.42, a, 35.0, 39.8, 1.45, dark, trim,
                           lod, head=0.7)
    # concave ogee copper hood
    hood = [(41.6, 3.45), (43.0, 3.25), (44.4, 2.40), (45.8, 1.60),
            (47.4, 0.95), (48.9, 0.42), (50.4, 0.20)]
    verts = []
    for zz, rr in hood:
        for i in range(n_s):
            a = math.tau * i / n_s
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(hood) - 1):
        for i in range(n_s):
            j = (i + 1) % n_s
            faces.append((k * n_s + i, k * n_s + j,
                          (k + 1) * n_s + j, (k + 1) * n_s + i))
    top = (len(hood) - 1) * n_s
    faces.append(tuple(range(top, top + n_s)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, copper, smooth=True)
    if lod == 0:
        for j in range(8):
            a = math.tau * j / 8
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.04) * ca, cy + (rr + 0.04) * sa, zz)
                   for zz, rr in hood[:-1]]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.10, copper_d, depth=0.07, sides=4)
    m.beam((cx, cy, 50.2), (cx, cy, 51.8), 0.20, gold, sides=6, end_width=0.06)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    copper_d = mats["copper_dark"]
    gold = mats["gold"]
    dark = mats["dark"]

    half = 20.8

    # --- 1. Rusticated plinth, square body, giant-order pilasters ---
    _box(m, CX - half - 0.62, CX + half + 0.62, -half - 0.62, half + 0.62,
         BASE, 1.6, plinth)
    _box(m, CX - half - 0.40, CX + half + 0.40, -half - 0.40, half + 0.40,
         1.6, 3.4, plinth)
    _box(m, CX - half, CX + half, -half, half, 3.34, 26.5, stone)
    # giant pilasters on all four faces
    for off in (-12.4, -4.13, 4.13, 12.4):
        _pilaster(m, CX - (half + 0.14), off, 3.4, 25.6, 1.35, -1.0, 0.0,
                  trim, trim, lod)
        for sgn in (-1, 1):
            _pilaster(m, CX + off, sgn * (half + 0.14), 3.4, 25.6, 1.35,
                      0.0, sgn, trim, trim, lod)
    # moulded string courses and the dentilled cornice
    for zz, out in ((3.32, 0.30), (14.6, 0.20)):
        _box(m, CX - half - out, CX + half + out, -half - out, half + out,
             zz - 0.35, zz, trim)
    _box(m, CX - half - 0.55, CX + half + 0.55, -half - 0.55, half + 0.55,
         26.15, 26.9, trim)
    _box(m, CX - half - 0.30, CX + half + 0.30, -half - 0.30, half + 0.30,
         26.9, 27.5, dark_st)
    if lod == 0:
        for i in range(12):
            u = -half + 0.6 + i * (2 * half - 1.2) / 11
            for sgn in (-1, 1):
                m.block(CX + u, sgn * (half + 0.52), 26.2, 0.36, 0.5, 0.55,
                        trim)
                m.block(CX + sgn * (half + 0.52), u, 26.2, 0.5, 0.36, 0.55,
                        trim)
    # attic balustrade above the cornice
    z_att = 27.5
    for x0, x1, y0, y1 in ((CX - half - 0.2, CX + half + 0.2,
                            -half - 0.2, -half + 0.05),
                           (CX - half - 0.2, CX + half + 0.2,
                            half - 0.05, half + 0.2),
                           (CX - half - 0.2, CX - half + 0.05,
                            -half + 0.06, half - 0.06),
                           (CX + half - 0.05, CX + half + 0.2,
                            -half + 0.06, half - 0.06)):
        _balustrade(m, x0, x1, y0, y1, z_att, trim, dark_st, lod)

    # --- 2. Tall round-headed nave windows on all four faces ---
    if lod < 2:
        for i, off in enumerate((-8.2, 0.0, 8.2)):
            _arched_window(m, CX - (half + 0.02), off, 4.4, 3.1, 8.6,
                           -1.0, 0.0, dark, trim, lod,
                           pediment="segment" if i % 2 == 0 else None)
            _arched_window(m, CX - (half + 0.02), off, 15.0, 3.1, 8.4,
                           -1.0, 0.0, dark, trim, lod, pediment=None)
            for sgn in (-1, 1):
                _arched_window(m, CX + off, sgn * (half + 0.02), 4.4, 3.1, 8.6,
                               0.0, sgn, dark, trim, lod,
                               pediment="segment" if i % 2 == 0 else None)
                _arched_window(m, CX + off, sgn * (half + 0.02), 15.0, 3.1, 8.4,
                               0.0, sgn, dark, trim, lod, pediment=None)
    # --- 3. Scalloped volute gables at the four facade midpoints ---
    _volute_gable(m, CX - half - 0.30, 0.0, 28.32, 10.5, 6.0, -1.0, 0.0,
                  stone, trim, lod)
    _volute_gable(m, CX + half + 0.30, 0.0, 28.32, 10.5, 6.0, 1.0, 0.0,
                  stone, trim, lod)
    _volute_gable(m, CX, -half - 0.30, 28.32, 10.5, 6.0, 0.0, -1.0,
                  stone, trim, lod)
    _volute_gable(m, CX, half + 0.30, 28.32, 10.5, 6.0, 0.0, 1.0,
                  stone, trim, lod)

    # --- 4. Semicircular eastern choir apse (+X) ---
    apse_cx, apse_r = CX + 20.1, 8.8
    n_ap = (16, 12, 10)[lod]
    _box(m, apse_cx - 7.0, CX + 25.6, -8.2, 8.2, BASE + 0.4, 3.2, plinth)
    section(m, apse_cx, 0.0, [(BASE + 0.6, apse_r + 0.35), (3.46, apse_r + 0.35)],
            plinth, n_ap)
    section(m, apse_cx, 0.0, [(3.3, apse_r), (25.2, apse_r)], stone, n_ap)
    for k in range(4):
        a = -math.pi / 2 + math.pi * k / 3.0
        _radial_window(m, apse_cx, 0.0, apse_r + 0.12, a, 5.6, 13.0, 1.9,
                       dark, trim, lod, head=1.2)
        _radial_window(m, apse_cx, 0.0, apse_r + 0.12, a, 16.0, 23.0, 1.9,
                       dark, trim, lod, head=1.2)
    if lod == 0:
        for k in range(4):
            a = -math.pi / 2 + math.pi * k / 3.0 + math.pi / 6.0
            m.beam((apse_cx + (apse_r + 0.22) * math.cos(a),
                    (apse_r + 0.22) * math.sin(a), 3.4),
                   (apse_cx + (apse_r + 0.22) * math.cos(a),
                    (apse_r + 0.22) * math.sin(a), 25.0), 0.5, trim)
    section(m, apse_cx, 0.0, [(25.0, apse_r + 0.55), (25.9, apse_r + 0.55)],
            trim, n_ap)
    # conical apse roof
    section(m, apse_cx, 0.0, [(25.9, apse_r * 0.97), (29.2, 6.4),
                              (31.2, 0.9)], dark_st, n_ap)

    # --- 5. Four corner stair towers ---
    for sx in (-1, 1):
        for sy in (-1, 1):
            _corner_tower(m, CX + sx * 17.5, sy * 17.5, mats, lod)

    # --- 6. Roof deck and the 'Steinerne Glocke' bell dome ---
    m.block(CX, 0.0, 27.2, 38.8, 38.8, 1.0, dark_st, top=(34.4, 34.4))
    _box(m, CX - 13.3, CX + 13.3, -13.3, 13.3, 28.2, 29.4, trim)
    _box(m, CX - 12.9, CX + 12.9, -12.9, 12.9, 29.4, 30.0, dark_st)
    _bell_dome(m, CX, 0.0, 30.0, 62.0, 13.0, 4.55, dark_st, trim, dark, lod)
    # balustrade ring at the dome foot
    if lod == 0:
        for k in range(16):
            a = math.tau * k / 16
            m.block(CX + 13.0 * math.cos(a), 13.0 * math.sin(a), 29.5,
                    0.28, 0.28, 1.0, trim)

    # --- 7. Open columned stone lantern, copper cupola, gilded cross ---
    n_l = (16, 14, 10)[lod]
    section(m, CX, 0.0, [(61.8, 5.3), (63.2, 5.6), (64.4, 4.9)], trim, n_l)
    section(m, CX, 0.0, [(64.4, 3.9), (76.9, 3.9)], dark_st, n_l)
    for k in range(8):
        a = math.tau * k / 8 + math.pi / 8.0
        px = CX + 4.35 * math.cos(a)
        py = 4.35 * math.sin(a)
        _box(m, px - 0.34, px + 0.34, py - 0.34, py + 0.34, 64.4, 76.4, stone)
        if lod == 0:
            _box(m, px - 0.42, px + 0.42, py - 0.42, py + 0.42, 64.3, 64.9,
                 trim)
            _box(m, px - 0.42, px + 0.42, py - 0.42, py + 0.42, 75.9, 76.5,
                 trim)
    section(m, CX, 0.0, [(76.9, 5.9), (78.2, 5.9)], trim, n_l)
    cup = [(78.2, 4.55), (79.4, 4.35), (80.9, 3.30), (82.3, 2.10),
           (83.6, 1.05), (85.0, 0.42)]
    verts = []
    for zz, rr in cup:
        for i in range(n_l):
            a = math.tau * i / n_l
            verts.append((CX + rr * math.cos(a), rr * math.sin(a), zz))
    faces = []
    for k in range(len(cup) - 1):
        for i in range(n_l):
            j = (i + 1) % n_l
            faces.append((k * n_l + i, k * n_l + j,
                          (k + 1) * n_l + j, (k + 1) * n_l + i))
    top = (len(cup) - 1) * n_l
    faces.append(tuple(range(top, top + n_l)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, copper, smooth=True)
    if lod == 0:
        for j in range(8):
            a = math.tau * j / 8
            ca, sa = math.cos(a), math.sin(a)
            pts = [(CX + (rr + 0.04) * ca, (rr + 0.04) * sa, zz)
                   for zz, rr in cup[:-1]]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.10, copper_d, depth=0.07, sides=4)
    # obelisk finial, gilded orb and cross reaching exactly 91.23 m
    section(m, CX, 0.0, [(84.9, 0.62), (86.2, 0.34), (87.0, 0.78),
                         (88.0, 0.24), (89.4, 0.12)], gold, (12, 8, 6)[lod])
    m.block(CX, 0.0, 88.1, 0.30, 0.30, 1.1, gold)
    m.block(CX, 0.0, 89.2, 1.9, 0.26, 0.28, gold)
    m.block(CX, 0.0, 89.48, 0.30, 0.30, 1.75, gold)


if __name__ == "__main__":
    export("frauenkirche-dresden", SIZE, build)
