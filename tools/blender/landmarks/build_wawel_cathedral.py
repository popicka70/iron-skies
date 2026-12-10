"""Wawel Cathedral (Archcathedral Basilica of SS. Stanislaus & Wenceslaus), Krakow
(spec 0010 R16b, poland-west-1944).

Gothic royal coronation cathedral (1320-1364) surrounded by 18 royal chapels
including Bartolomeo Berrecci's Renaissance Sigismund Chapel (Kaplica
Zygmuntowska, 1519-1533) with its iconic gilded gold dome, the adjacent
dark-green-patinated Vasa Chapel (1664-1676), and three unequal towers:
  - Clock Tower (Wieza Zegarowa, NW corner, ~65 m to gilded finial, multi-tier
    green patinated copper Baroque helmet of 1716);
  - Sigismund Tower (Wieza Zygmuntowska, north flank, ~50 m, housing the 1520
    Sigismund Bell in a timber-framed bell loft under a green copper Baroque cupola);
  - Silver Bells' Tower (Wieza Srebrnych Dzwonow, SW corner, ~39 m, 12th-c.
    Romanesque limestone lower block, Gothic brick upper belfry, weathered
    hipped shingle cap).

Mid-1944 state: standing intact (plain architectural exterior, no regime flags).

Wave 33A model-only polish (no placement changes): the warm Gothic brick nave
and choir carry full-height stepped buttresses with limestone weatherings and
gablets, deeply recessed traceried pointed lancets, and a copper ridge cresting
on the steep roof; the Clock Tower gets a ribbed/tiered Baroque copper helmet
and clock dials; the Silver Bells' Tower gets a weathered hipped shingle cap with
shingle courses; the Sigismund Tower gets a dark timber-framed, louvred bell loft
under its copper cupola; the Sigismund Chapel dome is ribbed gilded gold on a
sandstone drum with pilasters, oculi and a balustrade; the Vasa Chapel dome is
patinated green; and a continuous stepped limestone foundation skirt reaches
-12 m under the whole cathedral.

OSM anchor: way/85151350 in pinned malopolskie-261201.osm.pbf; oriented envelope
80.931 x 40.803 m, +X bearing 56.8918 deg (ENE toward east choir/castle),
+Y bearing 326.89 deg (NNW). Includes abutting Sigismund Tower (way/396000369,
suppressed via precincts.tres).

Height source: flat europe-1944 uses carpathians-west-1944 (50 m Copernicus
GLO-30 mountain patch; centre 232.27 m, range 228.90..232.98 m MSL, 4.08 m
relief). Uses ground_fit = "max_skirt" with -12.0 m footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (80.931, 40.803)
BASE = -12.0


def make_materials():
    return {
        "limestone": material("WawelCatLimestone", (0.385, 0.36, 0.30), 0.90),
        "sandstone": material("WawelCatSandstone", (0.35, 0.30, 0.225), 0.91),
        "brick": material("WawelCatBrick", (0.235, 0.082, 0.052), 0.91),
        "brick_dark": material("WawelCatBrickDark", (0.17, 0.058, 0.038), 0.93),
        "slate": material("WawelCatSlate", (0.10, 0.115, 0.13), 0.74),
        "shingle": material("WawelCatShingle", (0.135, 0.105, 0.082), 0.86),
        "copper": material("WawelCatCopper", (0.072, 0.235, 0.175), 0.48, metallic=0.38),
        "copper_dark": material("WawelCatCopperDark", (0.052, 0.16, 0.122), 0.56, metallic=0.30),
        # Muted warm gilt (weathered Renaissance leaf over copper), max 0.40 linear
        "gold": material("SigismundGiltGold", (0.40, 0.285, 0.075), 0.34, metallic=0.78),
        # Dark green patina of the Vasa Chapel dome
        "patina": material("VasaPatinaGreen", (0.075, 0.185, 0.135), 0.50, metallic=0.34),
        "timber": material("WawelCatTimber", (0.105, 0.066, 0.045), 0.93),
        "dark": material("WawelCatWindow", (0.028, 0.032, 0.042), 0.72, double_sided=True),
    }


def _quad_prism(m, quad, cx, cy, n0, n1, nx, ny, tx, ty, mat):
    lo = [(cx + tx * u + nx * n0, cy + ty * u + ny * n0, z) for u, z in quad]
    hi = [(cx + tx * u + nx * n1, cy + ty * u + ny * n1, z) for u, z in quad]
    m.add([*lo, *hi], [tuple(reversed(range(4))), tuple(range(4, 8)),
                       *((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4))], mat)


def _face_box(m, cx, cy, u0, u1, z0, z1, nx, ny, tx, ty, mat, *, n0=0.0, n1=0.28):
    _quad_prism(m, [(u0, z0), (u1, z0), (u1, z1), (u0, z1)],
                cx, cy, n0, n1, nx, ny, tx, ty, mat)


def _courses(m, axis, plane, a0, a1, zs, mat, *, thick=0.10, h=0.16):
    """Proud brick course strips along an axis-aligned wall face."""
    for z in zs:
        if axis == "x":
            m.beam((a0, plane, z), (a1, plane, z), thick, mat, depth=h)
        else:
            m.beam((plane, a0, z), (plane, a1, z), thick, mat, depth=h)


def _corbelett(m, axis, plane, a0, a1, z, mat, *, step=1.6, size=0.34):
    """Corbel table of small dressed blocks under an eave."""
    n = max(2, int(abs(a1 - a0) / step))
    for i in range(n):
        t = a0 + (a1 - a0) * (i + 0.5) / n
        if axis == "x":
            m.block(t, plane, z, size * 0.8, size, size, mat)
        else:
            m.block(plane, t, z, size, size * 0.8, size, mat)


def _quoins_face(m, axis, plane, a0, a1, z0, z1, mat, *, step=0.9):
    """Alternating dressed corner stones down a vertical arris."""
    z = z0
    i = 0
    while z < z1:
        h = min(step, z1 - z)
        w = 0.75 if i % 2 == 0 else 0.55
        if axis == "x":
            m.block(a0, plane, z, w, w, h, mat)
            m.block(a1, plane, z, w, w, h, mat)
        else:
            m.block(plane, a0, z, w, w, h, mat)
            m.block(plane, a1, z, w, w, h, mat)
        z += step
        i += 1


def _arch_opening(m, cx, cy, z0, w, h, nx, ny, mat_void, lod, *, off=0.06):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    n = (7, 4, 3)[lod]
    pts = [(cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring)]
    for i in range(1, n):
        a = i * math.pi / n
        pts.append((cx + tx * r * math.cos(a) + nx * off,
                    cy + ty * r * math.cos(a) + ny * off,
                    spring + r * math.sin(a)))
    pts.append((cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring))
    m.add(pts, [tuple(range(len(pts)))], mat_void)


def _arch_frame(m, cx, cy, z0, w, h, nx, ny, mat, lod, *, off=0.10, t=0.24):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    for u0, u1 in ((-hw - t, -hw), (hw, hw + t)):
        _quad_prism(m, [(u0, z0 - t), (u1, z0 - t), (u1, spring), (u0, spring)],
                    cx, cy, off, off + t * 0.55, nx, ny, tx, ty, mat)
    n = (7, 4, 3)[lod]
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        quad = [
            (r * math.cos(a0), spring + r * math.sin(a0)),
            ((r + t) * math.cos(a0), spring + (r + t) * math.sin(a0)),
            ((r + t) * math.cos(a1), spring + (r + t) * math.sin(a1)),
            (r * math.cos(a1), spring + r * math.sin(a1)),
        ]
        _quad_prism(m, quad, cx, cy, off, off + t * 0.55, nx, ny, tx, ty, mat)


def _pointed_opening(m, cx, cy, z0, w, h, nx, ny, mat_void, lod, *, off=0.05):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = 2.0 * hw
    spring = z0 + max(0.2, h - 0.62 * w)
    n = (7, 4, 3)[lod]
    pts = [(cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring)]
    for i in range(1, n):
        a = (math.pi / 3.0) * i / n
        pts.append((cx + tx * (-hw + r * math.cos(a)) + nx * off,
                    cy + ty * (-hw + r * math.cos(a)) + ny * off,
                    spring + r * math.sin(a)))
    for i in range(n - 1, -1, -1):
        a = (math.pi / 3.0) * i / n
        pts.append((cx + tx * (hw - r * math.cos(a)) + nx * off,
                    cy + ty * (hw - r * math.cos(a)) + ny * off,
                    spring + r * math.sin(a)))
    pts.append((cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring))
    m.add(pts, [tuple(range(len(pts)))], mat_void)


def _pointed_frame(m, cx, cy, z0, w, h, nx, ny, mat, lod, *, off=0.08, t=0.24):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = 2.0 * hw
    spring = z0 + max(0.2, h - 0.62 * w)
    for u0, u1 in ((-hw - t, -hw), (hw, hw + t)):
        _quad_prism(m, [(u0, z0 - t), (u1, z0 - t), (u1, spring), (u0, spring)],
                    cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
    n = (7, 4, 3)[lod]
    for side in (-1, 1):
        for i in range(n):
            a0 = (math.pi / 3.0) * i / n
            a1 = (math.pi / 3.0) * (i + 1) / n
            if side < 0:
                p0 = (-hw + r * math.cos(a0), spring + r * math.sin(a0))
                p1 = (-hw + r * math.cos(a1), spring + r * math.sin(a1))
            else:
                p0 = (hw - r * math.cos(a0), spring + r * math.sin(a0))
                p1 = (hw - r * math.cos(a1), spring + r * math.sin(a1))
            quad = [(p0[0], p0[1]),
                    (p0[0] + side * t, p0[1] + t * 0.5),
                    (p1[0] + side * t, p1[1] + t * 0.5),
                    (p1[0], p1[1])]
            _quad_prism(m, quad, cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
    if lod < 2:
        _quad_prism(m, [(-0.09, z0), (0.09, z0), (0.09, spring + 0.55), (-0.09, spring + 0.55)],
                    cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
        _quad_prism(m, [(-hw * 0.7, spring + 0.25), (hw * 0.7, spring + 0.25),
                        (hw * 0.7, spring + 0.38), (-hw * 0.7, spring + 0.38)],
                    cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
        n_o = 8
        oy = spring + 0.78
        pts = [((tx * 0.28 * math.cos(math.tau * i / n_o) + nx * (off + 0.05)),
                (ty * 0.28 * math.cos(math.tau * i / n_o) + ny * (off + 0.05)),
                oy + 0.28 * math.sin(math.tau * i / n_o)) for i in range(n_o)]
        m.add([(cx + a, cy + b, c) for a, b, c in pts], [tuple(range(n_o))], mat)


def add_smooth_revolve(m, cx, cy, z0, profile, mat, segs):
    """Smooth revolved dome/helmet from [(dz, r), ...] profile with zero folding."""
    verts = []
    for dz, r in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z0 + dz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(profile) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)


def _helmet_ribs(m, cx, cy, z0, profile, segs, ribs, mat, lod):
    """Raised copper ribs following a Baroque helmet profile."""
    if lod == 2:
        return
    for k in range(ribs):
        a = math.tau * k / ribs
        path = [(cx + max(0.06, r) * 1.012 * math.cos(a),
                 cy + max(0.06, r) * 1.012 * math.sin(a), z0 + dz)
                for dz, r in profile]
        for p, q in zip(path, path[1:]):
            m.beam(p, q, 0.14 if lod == 0 else 0.18, mat, depth=0.14, sides=4)


def add_gable_prism(m, x0, x1, cy, z0, w, rise, mat):
    """Triangular-prism pitched roof spanning x0..x1 centred at cy."""
    hw = w / 2.0
    p0 = [(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)]
    p1 = [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)]
    m.prism(p0, p1, mat)


def add_cross_gable_prism(m, cx, y0, y1, z0, w, rise, mat):
    """Triangular-prism pitched roof spanning y0..y1 centred at cx."""
    hw = w / 2.0
    p0 = [(cx - hw, y0, z0), (cx + hw, y0, z0), (cx, y0, z0 + rise)]
    p1 = [(cx - hw, y1, z0), (cx + hw, y1, z0), (cx, y1, z0 + rise)]
    m.prism(p0, p1, mat)


def _ridge_crest(m, x0, x1, y, z, mat, lod, *, step=1.35):
    """Copper ridge tiles and a repeating fleuron crest along a steep ridge."""
    m.beam((x0, y, z + 0.04), (x1, y, z + 0.04), 0.34, mat, depth=0.46, sides=4)
    if lod < 2:
        n = max(2, int((x1 - x0) / step))
        for i in range(n):
            x = x0 + (x1 - x0) * (i + 0.5) / n
            m.block(x, y, z + 0.18, 0.30, 0.20, 0.70, mat)
            if lod == 0:
                # little trefoil / fleuron head
                m.block(x, y - 0.16, z + 0.88, 0.16, 0.16, 0.30, mat)
                m.block(x, y + 0.16, z + 0.88, 0.16, 0.16, 0.30, mat)


def _roof_seams(m, x0, x1, cy, z_eave, z_ridge, half_w, mat, lod, *, n=3):
    """Raised course seams on both slopes of a long gable roof."""
    if lod != 0:
        return
    for side in (-1, 1):
        for k in range(1, n + 1):
            t = k / (n + 1)
            y = cy + side * half_w * (1.0 - t)
            z = z_eave + (z_ridge - z_eave) * t
            m.beam((x0, y, z + 0.02), (x1, y, z + 0.02), 0.10, mat, depth=0.10,
                   sides=4)


def _hip_cap(m, x0, y0, x1, y1, z, rise, mat, lod, *, ridge=0.30, courses=4):
    """Hipped shingle cap: four slopes with a short ridge and course seams."""
    w, l = x1 - x0, y1 - y0
    if l >= w:
        r0 = (x0 + w / 2, y0 + l * ridge, z + rise)
        r1 = (x0 + w / 2, y1 - l * ridge, z + rise)
    else:
        r0 = (x0 + w * ridge, y0 + l / 2, z + rise)
        r1 = (x1 - w * ridge, y0 + l / 2, z + rise)
    base = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    m.add([*base, r0, r1],
          [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)], mat)


def add_chapel_dome(m, cx, cy, z0, size_xy, wall_h, drum_h, dome_h,
                    wall_mat, dome_mat, lantern_mat, dark, lod, *, gilded_lantern=False):
    """Renaissance/Baroque square chapel + sandstone drum + ribbed dome + lantern."""
    # Square sandstone chapel body with plinth, cornice and corner pilasters
    m.block(cx, cy, BASE, size_xy, size_xy, -BASE + wall_h, wall_mat)
    m.block(cx, cy, -2.4, size_xy + 0.35, size_xy + 0.35, 0.55, wall_mat)
    m.block(cx, cy, wall_h - 0.55, size_xy + 0.75, size_xy + 0.75, 0.75, wall_mat)
    if lod < 2:
        hs = size_xy / 2.0 - 0.10
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(cx + sx * hs, cy + sy * hs, 0.0, 0.90, 0.90, wall_h, wall_mat)
                m.block(cx + sx * hs, cy + sy * hs, wall_h - 0.55, 1.10, 1.10, 0.55, wall_mat)
        # shallow roundel relief panels on the free faces
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tx, ty = -ny, nx
            px = cx + nx * (size_xy * 0.5 - 0.02)
            py = cy + ny * (size_xy * 0.5 - 0.02)
            for u in (-1.55, 0.0, 1.55):
                ppx = px + tx * u
                ppy = py + ty * u
                section(m, ppx, ppy, [(5.0, 0.40), (5.18, 0.46), (5.55, 0.40)],
                        wall_mat, 8, math.pi / 8)
    # Limestone balustrade ring on the chapel cornice (Renaissance attic)
    if lod < 2:
        hs = size_xy / 2.0 + 0.45
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k in range(5):
                    t = (k + 0.5) / 5
                    if sx == -1 or sy == -1:
                        px = cx + sx * hs
                        py = cy + sy * (size_xy / 2.0) * (2 * t - 1)
                        m.block(px, py, wall_h - 0.05, 0.22, 0.22, 0.62, wall_mat)
                    if sy == -1 or sx == -1:
                        px = cx + sx * (size_xy / 2.0) * (2 * t - 1)
                        py = cy + sy * hs
                        m.block(px, py, wall_h - 0.05, 0.22, 0.22, 0.62, wall_mat)
            m.block(cx + sx * hs, cy, wall_h + 0.57, 0.26, size_xy + 0.9, 0.18, wall_mat)
            m.block(cx, cy + sx * hs, wall_h + 0.57, size_xy + 0.9, 0.26, 0.18, wall_mat)

    # Octagonal sandstone drum with pilasters and oculus windows
    drum_r = size_xy * 0.44
    z_drum = wall_h + 0.2
    section(m, cx, cy, [(z_drum, drum_r), (z_drum + 0.45, drum_r + 0.16),
                        (z_drum + drum_h - 0.45, drum_r + 0.16),
                        (z_drum + drum_h, drum_r + 0.30)],
            wall_mat, 8, math.pi / 8)
    if lod < 2:
        for k in range(8):
            a = math.pi / 8 + math.tau * k / 8
            px, py = cx + drum_r * 0.98 * math.cos(a), cy + drum_r * 0.98 * math.sin(a)
            section(m, px, py, [(z_drum + 0.35, 0.34), (z_drum + drum_h - 0.35, 0.30)],
                    wall_mat, 4, a)
            # oculus in each face
            aa = math.tau * k / 8
            nx, ny = math.cos(aa), math.sin(aa)
            _arch_opening(m, cx + nx * (drum_r * 0.96 + 0.10),
                          cy + ny * (drum_r * 0.96 + 0.10),
                          z_drum + drum_h * 0.48, drum_r * 0.32, drum_r * 0.46,
                          nx, ny, dark, lod, off=0.04)
        # dentil cornice (placed on the octagon faces so every block touches the drum)
        if lod == 0:
            ap = drum_r * math.cos(math.pi / 8)
            for k in range(8):
                a = math.tau * k / 8
                m.block(cx + (ap + 0.10) * math.cos(a),
                        cy + (ap + 0.10) * math.sin(a),
                        z_drum + drum_h - 0.36, 0.26, 0.26, 0.26, wall_mat)
    # Smooth ribbed Renaissance/Baroque dome
    z_dome = z_drum + drum_h + 0.18
    n_rings = (12, 8, 5)[lod]
    n_segs = (28, 18, 12)[lod]
    r_base = drum_r * 0.98
    prof = []
    for k in range(n_rings + 1):
        t = k / n_rings
        ang = t * math.pi * 0.5
        dz = dome_h * math.sin(ang)
        rr = max(0.32, r_base * (math.cos(ang) ** 0.88))
        prof.append((dz, rr))
    add_smooth_revolve(m, cx, cy, z_dome, prof, dome_mat, n_segs)
    if lod < 2:
        for k in range(8):
            a = math.pi / 8 + math.tau * k / 8
            path = [(cx + max(0.30, rr) * 1.012 * math.cos(a),
                     cy + max(0.30, rr) * 1.012 * math.sin(a), z_dome + dz)
                    for dz, rr in prof]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.13 if lod == 0 else 0.17, lantern_mat, depth=0.12, sides=4)
    # Neck ring seated in the dome cap, lantern stage and finial cross. The
    # neck starts below the cap top and the finial starts inside the cap, so
    # the lantern is one welded solid at every LOD.
    z_cap = z_dome + dome_h
    lan_r = r_base * 0.28
    neck = [(z_cap - 0.85, lan_r * 0.92), (z_cap - 0.55, lan_r * 0.86),
            (z_cap + 0.10, lan_r * 0.80), (z_cap + 0.35, lan_r * 0.80)]
    section(m, cx, cy, neck, dome_mat if gilded_lantern else wall_mat,
            8, math.pi / 8)
    z_lan = z_cap + 0.35
    lan_h = max(1.2, dome_h * 0.58 - 0.5)
    section(m, cx, cy, [(z_lan, lan_r + 0.06), (z_lan + 0.25, lan_r + 0.12),
                        (z_lan + lan_h - 0.25, lan_r), (z_lan + lan_h, lan_r + 0.08)],
            dome_mat if gilded_lantern else wall_mat, 8, math.pi / 8)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            m.block(cx + lan_r * math.cos(a), cy + lan_r * math.sin(a),
                    z_lan + 0.30, 0.18, 0.18, lan_h - 0.75,
                    dome_mat if gilded_lantern else wall_mat)
    add_smooth_revolve(m, cx, cy, z_lan + lan_h, [
        (0.0, lan_r * 1.12), (0.6, lan_r * 0.88), (1.3, lan_r * 0.34), (1.8, 0.08),
    ], dome_mat, (14, 10, 6)[lod])
    # Finial starts inside the cap and keeps the previous chapel apex.
    z_top = z_lan + lan_h + 1.05
    m.beam((cx, cy, z_top), (cx, cy, z_top + 3.0), 0.14, lantern_mat, sides=4,
           end_width=0.06)
    m.beam((cx - 0.55, cy, z_top + 1.95), (cx + 0.55, cy, z_top + 1.95), 0.12,
           lantern_mat, sides=4)


def _nave_buttress(m, bx, by, sy, stone, brick, lod):
    """Stepped full-height Gothic buttress with limestone weatherings and gablet."""
    y0 = by if sy > 0 else by - 0.95
    _face_box(m, bx, by, -0.85, 0.85, BASE, 9.0, 0, sy, 1, 0, stone, n0=0.0, n1=1.15)
    _face_box(m, bx, by, -0.72, 0.72, 9.0, 13.5, 0, sy, 1, 0, brick, n0=0.0, n1=0.95)
    _face_box(m, bx, by, -0.60, 0.60, 13.5, 18.0, 0, sy, 1, 0, stone, n0=0.0, n1=0.78)
    # sloping weatherings
    if lod == 0:
        for z0, z1 in ((9.0, 9.9), (13.5, 14.4), (18.0, 18.9)):
            m.block(bx, by + sy * 0.55, z0, 1.60, 0.50, z1 - z0, stone, top=(1.1, 0.5))
        # gablet / pinnacle
        m.block(bx, by + sy * 0.40, 18.9, 1.10, 1.10, 1.30, stone, top=(0.55, 0.55))
        section(m, bx, by + sy * 0.40, [(20.2, 0.52), (21.4, 0.34), (22.2, 0.04)],
                stone, 4, math.pi / 4)


def build(m, lod):
    mats = make_materials()
    stone = mats["limestone"]
    sand = mats["sandstone"]
    brick = mats["brick"]
    brick_dark = mats["brick_dark"]
    slate = mats["slate"]
    shingle = mats["shingle"]
    copper = mats["copper"]
    copper_dark = mats["copper_dark"]
    gold = mats["gold"]
    patina = mats["patina"]
    timber = mats["timber"]
    dark = mats["dark"]

    # --- 1. Main Gothic brick Nave & Choir (x=-33.3..+22.5, y=-9.8..+7.2) ---
    # Limestone plinth and warm brick clerestory to z = 18.0 m; steep slate roof.
    m.block(-5.4, -1.3, BASE, 55.8, 16.4, -BASE + 13.2, stone)
    m.block(-5.4, -1.3, 1.2, 56.0, 16.6, 17.2, brick)
    m.block(-5.4, -1.3, 17.6, 56.6, 17.0, 0.7, stone)
    add_gable_prism(m, -33.5, 22.8, -1.3, 18.3, 17.0, 10.6, slate)
    # foundation skirt courses
    for z, w in ((-11.0, 56.3), (-9.4, 56.1)):
        m.block(-5.4, -1.3, z, w, 16.9, 0.5, stone)
    # roof seams and copper ridge cresting
    _roof_seams(m, -33.3, 22.6, -1.3, 18.3, 28.8, 8.5, copper_dark, lod)
    _ridge_crest(m, -33.3, 22.6, -1.3, 28.8, copper, lod)

    # Proud brick course bands and a limestone corbel table give the long
    # Gothic walls their coursed, layered read (Wave 43W).
    if lod == 0:
        for yface, sgn in ((-9.5, -1), (6.9, 1)):
            _courses(m, "x", yface + sgn * 0.02, -32.6, 22.0,
                     (3.6, 7.2, 11.0, 14.6, 17.0), brick_dark,
                     thick=0.12, h=0.18)
            _corbelett(m, "x", yface + sgn * 0.08, -32.6, 22.0,
                       18.05, stone, step=2.2)
            _courses(m, "x", yface + sgn * 0.02, -32.6, 22.0,
                     (1.45,), sand, thick=0.16, h=0.28)

    # Tall red-brick Gothic West Front Gable (x = -33.6, visible in all views)
    m.block(-33.4, -1.3, 17.5, 1.4, 16.4, 11.8, brick, top=(1.4, 0.8))
    m.block(-33.6, -1.3, 17.4, 1.8, 16.8, 0.55, stone)
    # Gothic pointed west portal & lancet window
    _pointed_opening(m, -34.12, -1.3, 1.0, 4.2, 7.0, -1, 0, dark, lod, off=0.04)
    _pointed_frame(m, -34.12, -1.3, 1.0, 4.2, 7.0, -1, 0, stone, lod, off=0.06, t=0.34)
    _pointed_opening(m, -34.12, -1.3, 9.2, 3.6, 7.2, -1, 0, dark, lod, off=0.04)
    _pointed_frame(m, -34.12, -1.3, 9.2, 3.6, 7.2, -1, 0, stone, lod, off=0.06, t=0.30)
    # limestone corner pinnacles on the west gable
    if lod == 0:
        for sy in (-1, 1):
            section(m, -33.5, -1.3 + sy * 8.1, [(18.5, 0.50), (20.8, 0.30), (22.0, 0.04)],
                    stone, 4, math.pi / 4)

    # Gothic clerestory buttresses & tall traceried lancet windows
    if lod < 2:
        for bx in (-29.0, -23.0, -17.0, -11.0, 2.0, 8.0, 14.0, 20.0):
            for sy in (-1, 1):
                _nave_buttress(m, bx, -1.3 + sy * 8.2, sy, stone, brick, lod)
        for bx in (-26.0, -20.0, -14.0, 5.0, 11.0, 17.0):
            for sy in (-1, 1):
                _pointed_opening(m, bx, -1.3 + sy * 8.34, 11.2, 1.8, 5.5,
                                 0, sy, dark, lod, off=0.04)
                _pointed_frame(m, bx, -1.3 + sy * 8.34, 11.2, 1.8, 5.5,
                               0, sy, stone, lod, off=0.06, t=0.20)
        # smaller aisle lancets below the clerestory

    # --- 2. Transept (x=-11.2..+0.2, y=-12.6..+10.3) & Crossing Fleche ---
    m.block(-5.5, -1.2, BASE, 11.4, 22.8, -BASE + 13.0, stone)
    m.block(-5.5, -1.2, 1.0, 11.6, 23.0, 17.2, brick)
    add_cross_gable_prism(m, -5.5, -12.8, 10.5, 18.2, 11.8, 10.6, slate)
    # Iconic Gothic red-brick south transept gable with white tracery strips
    m.block(-5.5, -12.6, 17.8, 11.4, 1.2, 11.4, brick, top=(0.9, 1.2))
    _pointed_opening(m, -5.5, -13.22, 10.0, 3.0, 6.8, 0, -1, dark, lod, off=0.04)
    _pointed_frame(m, -5.5, -13.22, 10.0, 3.0, 6.8, 0, -1, stone, lod, off=0.06, t=0.24)
    for sy in (-1, 1):
        section(m, -10.4, -1.2 + sy * 10.2, [(18.6, 0.55), (21.0, 0.34), (22.2, 0.04)],
                stone, 4, math.pi / 4)
    # Slender Gothic crossing ridge turret / fleche (z = 27.5 .. 35.5)
    section(m, -5.5, -1.2, [(27.2, 1.35), (31.0, 1.15), (35.5, 0.12)], copper,
            (8, 6, 4)[lod])
    if lod == 0:
        for k in range(6):
            a = math.tau * k / 6
            m.beam((-5.5 + 1.2 * math.cos(a), -1.2 + 1.2 * math.sin(a), 27.4),
                   (-5.5 + 0.12 * math.cos(a), -1.2 + 0.12 * math.sin(a), 35.4),
                   0.10, copper_dark, depth=0.10)

    # --- 3. Lower Ambulatory, Eastern & Side Chapels (exact OSM way/85151350 plan) ---
    # Eastern ambulatory & behind-choir chapels (x=+22..+39.5, y=-17.5..+14.8)
    m.block(28.5, -1.5, BASE, 13.0, 31.5, -BASE + 13.0, stone)
    m.block(28.5, -1.5, 1.0, 13.2, 31.7, 10.2, brick)
    add_gable_prism(m, 22.0, 34.8, -1.5, 11.2, 31.8, 4.8, slate)
    # East axial chapel projecting to x = +40.4
    m.block(36.8, -1.2, BASE, 7.2, 11.2, -BASE + 10.5, stone)
    add_gable_prism(m, 33.2, 40.4, -1.2, 10.5, 11.4, 3.6, slate)
    # pointed chapel windows and buttresses on the east range
    if lod < 2:
        for wy in (-13.5, -7.5, -1.5, 4.5, 10.5):
            _pointed_opening(m, 35.14, wy, 4.0, 1.5, 5.0, 1, 0, dark, lod, off=0.04)
            _pointed_frame(m, 35.14, wy, 4.0, 1.5, 5.0, 1, 0, stone, lod, off=0.06, t=0.18)
        for wy in (-15.5, -9.5, -3.5, 2.5, 8.5):
            _face_box(m, 35.05, wy, -0.55, 0.55, BASE, 9.6, 1, 0, 0, 1, stone,
                      n0=0.0, n1=0.80)

    # South choir chapels east of Sigismund Chapel (x=+3.5..+32.6, y=-19.0..-9.5)
    m.block(18.0, -14.2, BASE, 29.0, 9.6, -BASE + 13.0, stone)
    m.block(18.0, -14.2, 1.0, 29.2, 9.8, 9.2, brick)
    m.block(18.0, -14.2, 10.4, 29.6, 10.2, 0.6, sand)
    add_gable_prism(m, 3.6, 32.6, -14.2, 11.0, 9.8, 3.4, slate)
    if lod < 2:
        for wx in (8.0, 13.5, 19.0, 24.5, 29.5):
            m.block(wx - 2.6, -19.0, 0.0, 0.8, 0.5, 10.6, sand)
            _pointed_opening(m, wx, -19.14, 3.2, 1.5, 5.2, 0, -1, dark, lod, off=0.04)
            _pointed_frame(m, wx, -19.14, 3.2, 1.5, 5.2, 0, -1, sand, lod, off=0.06, t=0.18)

    # North aisle & chapels (x=-31.5..+21.0, y=+7.0..+18.5)
    m.block(-5.5, 12.8, BASE, 52.5, 11.5, -BASE + 13.0, stone)
    m.block(-5.5, 12.8, 1.0, 52.7, 11.7, 9.6, brick)
    add_gable_prism(m, -31.5, 20.8, 12.8, 10.6, 11.6, 3.6, slate)
    if lod < 2:
        for wx in (-15.0, -8.5, -2.0, 4.5, 11.0, 17.5):
            _pointed_opening(m, wx, 18.69, 3.2, 1.4, 5.0, 0, 1, dark, lod, off=0.04)
            _pointed_frame(m, wx, 18.69, 3.2, 1.4, 5.0, 0, 1, stone, lod, off=0.06, t=0.18)

    # West entrance chapels (x=-40.4..-31.5, y=-14.3..+13.2):
    # SW Holy Cross Chapel (x=-40.4..-31.5, y=-14.3..-2.0) with small green copper cupola
    m.block(-36.2, -8.2, BASE, 8.6, 12.2, -BASE + 11.0, brick)
    m.block(-36.2, -8.2, -2.2, 8.9, 12.5, 0.55, stone)
    add_smooth_revolve(m, -36.2, -8.2, 11.0, [
        (0.0, 4.0), (1.4, 3.6), (2.8, 2.2), (3.8, 0.7), (4.6, 0.15),
    ], copper, (16, 10, 6)[lod])
    _helmet_ribs(m, -36.2, -8.2, 11.0, [
        (0.0, 4.0), (1.4, 3.6), (2.8, 2.2), (3.8, 0.7), (4.6, 0.15),
    ], (20, 12, 8)[lod], 8, copper_dark, lod)
    # NW Chapel of Queen Sophia (x=-40.4..-31.5, y=+2.1..+13.2)
    m.block(-36.2, 7.6, BASE, 8.5, 11.0, -BASE + 10.8, stone)
    m.block(-36.2, 7.6, -2.2, 8.8, 11.3, 0.55, brick)
    add_gable_prism(m, -40.4, -31.8, 7.6, 10.8, 11.2, 3.5, slate)
    if lod == 0:
        for wy, z0, h in ((-10.2, 3.4, 4.6), (-5.6, 3.4, 4.6)):
            _pointed_opening(m, -40.48, wy, z0, 1.5, h, -1, 0, dark, lod, off=0.04)
            _pointed_frame(m, -40.48, wy, z0, 1.5, h, -1, 0, stone, lod,
                           off=0.06, t=0.18)
        _quoins_face(m, "y", -40.42, -14.2, 13.1, 1.0, 10.6, stone)
        for wz, h in ((5.0, 4.4), (9.0, 2.6)):
            _pointed_opening(m, -36.2, 13.12, wz, 1.3, h, 0, 1, dark, lod,
                             off=0.04)
            _pointed_frame(m, -36.2, 13.12, wz, 1.3, h, 0, 1, stone, lod,
                           off=0.06, t=0.16)

    # West entry porch connecting the two west chapels
    m.block(-34.2, 0.2, BASE, 3.2, 5.2, -BASE + 7.5, stone)
    if lod < 2:
        _pointed_opening(m, -35.85, 0.2, 1.0, 2.4, 5.6, -1, 0, dark, lod, off=0.04)
        _pointed_frame(m, -35.85, 0.2, 1.0, 2.4, 5.6, -1, 0, stone, lod, off=0.06, t=0.24)

    # Flat slate decks at the wall head close the slots where the crossing
    # chapel/ambulatory roofs meet (they show as black wedges from above).
    m.block(18.0, -14.2, 10.92, 29.2, 9.9, 0.16, slate)
    m.block(28.3, -1.5, 11.10, 12.8, 31.4, 0.16, slate)

    # --- 4. ICONIC SOUTH ROYAL CHAPELS: VASA + GILDED SIGISMUND CHAPEL ---
    # 4a. Vasa Chapel (Kaplica Wazow, x=-14.4, y=-15.4) — patinated green dome
    add_chapel_dome(m, -14.4, -15.4, 0.0, 9.8, 11.4, 4.2, 5.4,
                    sand, patina, gold, dark, lod, gilded_lantern=False)
    # 4b. Sigismund Chapel (Kaplica Zygmuntowska, x=-1.0, y=-15.5) — GLEAMING GILDED GOLD DOME!
    add_chapel_dome(m, -1.0, -15.5, 0.0, 9.7, 11.8, 4.4, 5.8,
                    sand, gold, gold, dark, lod, gilded_lantern=True)

    # --- 5. THREE UNEQUAL CATHEDRAL TOWERS ---
    # 5a. Clock Tower (Wieza Zegarowa, NW corner, x=-25.8, y=+14.8, tallest ~65 m!)
    cx, cy = -25.8, 14.8
    # Heavy medieval limestone & red-brick lower shaft (0 .. 31.0 m)
    m.block(cx, cy, BASE, 12.2, 11.2, -BASE + 14.0, stone)
    m.block(cx, cy, 14.0, 11.6, 10.8, 17.2, brick)
    m.block(cx, cy, 31.0, 12.6, 11.8, 1.1, stone)
    for z in (-10.5, -8.0, 0.0, 14.0, 31.0):
        m.block(cx, cy, z, 12.45, 11.45, 0.45, stone)
    # corner buttresses
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(cx + sx * 5.7, cy + sy * 5.2, BASE, 0.85, 0.85,
                        29.0, brick, top=(0.55, 0.55))
    if lod == 0:
        for xface, sgn in ((cx - 6.1, -1), (cx + 6.1, 1)):
            _courses(m, "y", xface, cy - 5.6, cy + 5.6, (17.0, 24.0),
                     brick_dark, thick=0.12, h=0.16)
            _corbelett(m, "y", xface + sgn * 0.06, cy - 5.6, cy + 5.6,
                       30.6, stone, step=1.5, size=0.30)
        for xface in (cx - 6.1, cx + 6.1):
            _quoins_face(m, "y", xface, cy - 5.5, cy + 5.5, 15.0, 30.4, stone)

    # Upper Baroque clock stage (32.1 .. 41.5 m)
    m.block(cx, cy, 32.1, 10.4, 10.0, 9.4, stone)
    m.block(cx, cy, 41.3, 11.4, 11.0, 1.0, stone)
    # Four clock dials on the stone stage
    if lod < 2:
        for dx, dy, nx, ny in ((0, -5.0, 0, -1), (0, 5.0, 0, 1),
                               (-5.3, 0, -1, 0), (5.3, 0, 1, 0)):
            px, py = cx + dx, cy + dy
            tx, ty = -ny, nx
            section(m, px + nx * 0.10, py + ny * 0.10,
                    [(34.2, 1.55), (34.55, 1.62), (35.9, 1.55)], stone, 12,
                    math.atan2(ny, nx))
            section(m, px + nx * 0.14, py + ny * 0.14,
                    [(34.12, 1.58), (34.20, 1.68), (34.30, 1.58)], dark, 12,
                    math.atan2(ny, nx))
            section(m, px + nx * 0.14, py + ny * 0.14,
                    [(35.80, 1.58), (35.90, 1.68), (35.98, 1.58)], dark, 12,
                    math.atan2(ny, nx))
            section(m, px + nx * 0.16, py + ny * 0.16,
                    [(35.9, 1.72), (36.10, 1.62)], stone, 12,
                    math.atan2(ny, nx))
            m.beam((px + nx * 0.22, py + ny * 0.22, 35.0),
                   (px + nx * 0.22 + tx * 0.80, py + ny * 0.22 + ty * 0.80, 35.0),
                   0.12, stone, depth=0.12)
            m.beam((px + nx * 0.22, py + ny * 0.22, 35.0),
                   (px + nx * 0.22, py + ny * 0.22, 35.65), 0.10, stone, depth=0.12)
    # Multi-tier ribbed green-patinated copper Baroque helmet (42.3 .. 63.0 m) + finial
    n_c = (20, 14, 8)[lod]
    helmet = [
        (0.0, 5.6), (1.8, 5.8), (3.8, 4.4), (5.4, 2.7),
        (7.5, 3.2), (10.5, 2.9), (12.0, 3.4), (13.8, 2.2),
        (16.2, 1.6), (18.4, 0.7), (20.4, 0.16),
    ]
    add_smooth_revolve(m, cx, cy, 42.3, helmet, copper, n_c)
    _helmet_ribs(m, cx, cy, 42.3, helmet, n_c, 8, copper_dark, lod)
    if lod == 0:
        # tiered crown bands
        for dz, rr in ((7.5, 3.25), (12.0, 3.45), (16.2, 1.65)):
            section(m, cx, cy, [(42.3 + dz - 0.10, rr * 0.99),
                                (42.3 + dz, rr * 1.05),
                                (42.3 + dz + 0.10, rr * 0.99)],
                    copper_dark, 16, math.pi / 16)
    m.beam((cx, cy, 61.9), (cx, cy, 65.5), 0.16, gold, sides=4, end_width=0.05)

    # 5b. Silver Bells' Tower (Wieza Srebrnych Dzwonow, SW corner, x=-23.5, y=-13.5, ~39 m)
    sx, sy = -23.5, -13.5
    # 12th-c. Romanesque pale limestone lower block (0..13.5 m)
    m.block(sx, sy, BASE, 10.0, 10.0, -BASE + 13.5, stone)
    m.block(sx, sy, -2.0, 10.3, 10.3, 0.55, stone)
    # Gothic red-brick upper shaft (13.5..28.5 m)
    m.block(sx, sy, 13.5, 9.5, 9.5, 15.0, brick)
    m.block(sx, sy, 28.2, 10.2, 10.2, 0.7, stone)
    # limestone quoins
    if lod == 0:
        for k in range(5):
            for sxx in (-1, 1):
                for syy in (-1, 1):
                    m.block(sx + sxx * 4.65, sy + syy * 4.65, 14.0 + k * 2.9,
                            0.7, 0.7, 1.25, stone)
    # Paired arched belfry openings on all 4 faces
    if lod < 2:
        for k in (-1.8, 1.8):
            for dx, dy, nx, ny in ((k, -4.85, 0, -1), (k, 4.85, 0, 1),
                                   (-4.85, k, -1, 0), (4.85, k, 1, 0)):
                px, py = sx + dx, sy + dy
                m.block(px, py, 23.0, 1.6 if nx == 0 else 0.3,
                        1.6 if ny == 0 else 0.3, 4.2, dark)
                _arch_opening(m, px + nx * 0.08, py + ny * 0.08, 23.0, 1.6, 4.2,
                              nx, ny, dark, lod, off=0.02)
                _arch_frame(m, px + nx * 0.08, py + ny * 0.08, 23.0, 1.6, 4.2,
                            nx, ny, stone, lod, off=0.02, t=0.16)
    # Weathered hipped shingle cap (28.9 .. 37.5 m)
    _hip_cap(m, sx - 5.2, sy - 5.2, sx + 5.2, sy + 5.2, 28.9, 8.6, shingle, lod)
    # course bands on the cap (projecting square rings following the slope)
    if lod < 2:
        for k in range(1, 5):
            t = k / 5.0
            zz = 28.9 + 8.6 * t
            hw = 5.2 * (1 - t) + 0.06
            for (x0, y0, x1, y1) in ((sx - hw, sy - hw, sx + hw, sy - hw),
                                     (sx - hw, sy + hw, sx + hw, sy + hw),
                                     (sx - hw, sy - hw, sx - hw, sy + hw),
                                     (sx + hw, sy - hw, sx + hw, sy + hw)):
                m.beam((x0, y0, zz), (x1, y1, zz), 0.14, shingle, depth=0.14)
    m.beam((sx, sy, 37.4), (sx, sy, 39.0), 0.12, gold, sides=4, end_width=0.04)

    # 5c. Sigismund Tower (Wieza Zygmuntowska, North flank, x=+14.6, y=+25.0, ~50 m)
    zx, zy = 14.6, 25.0
    m.block(zx, zy, BASE, 12.6, 12.6, -BASE + 30.5, brick)
    m.block(zx, zy, -2.0, 12.9, 12.9, 0.55, stone)
    m.block(zx, zy, 30.2, 13.4, 13.4, 1.0, stone)
    for z in (0.0, 9.0, 18.0, 27.0, 30.2):
        m.block(zx, zy, z, 12.8, 12.8, 0.35, stone)
    # corner pilasters
    if lod < 2:
        for sxx in (-1, 1):
            for syy in (-1, 1):
                m.block(zx + sxx * 5.6, zy + syy * 5.6, BASE, 0.9, 0.9,
                        30.2, stone)
    # Dark timber-framed, louvred bell loft (23.5 .. 30.0 m)
    if lod < 2:
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tx, ty = -ny, nx
            px, py = zx + nx * 6.32, zy + ny * 6.32
            for zz in (23.6, 26.7, 29.7):
                _face_box(m, px, py, -4.4, 4.4, zz, zz + 0.28, nx, ny, tx, ty,
                          timber, n0=0.0, n1=0.30)
            for u in (-4.0, -1.35, 1.35, 4.0):
                _face_box(m, px, py, u - 0.12, u + 0.12, 23.5, 30.0, nx, ny,
                          tx, ty, timber, n0=0.0, n1=0.28)
            for u0, u1 in ((-3.8, -1.5), (-1.2, 1.2), (1.5, 3.8)):
                _face_box(m, px, py, u0, u1, 24.2, 26.4, nx, ny, tx, ty,
                          dark, n0=0.04, n1=0.18)
                _face_box(m, px, py, u0, u1, 27.3, 29.5, nx, ny, tx, ty,
                          dark, n0=0.04, n1=0.18)
    # Tall verdigris-copper bulbous Baroque cupola + slender lantern + spire (31.2 .. 48.5 m)
    cupola = [
        (0.0, 6.2), (1.8, 6.4), (4.2, 4.8), (6.2, 2.3),
        (8.8, 2.5), (11.2, 2.2), (13.0, 1.2), (15.5, 0.35), (17.2, 0.12),
    ]
    add_smooth_revolve(m, zx, zy, 31.2, cupola, copper, (18, 12, 8)[lod])
    _helmet_ribs(m, zx, zy, 31.2, cupola, (18, 12, 8)[lod], 8, copper_dark, lod)
    m.beam((zx, zy, 47.5), (zx, zy, 50.5), 0.15, gold, sides=4, end_width=0.05)


if __name__ == "__main__":
    export("wawel-cathedral", SIZE, build, grade=(0.0, 0.0))
