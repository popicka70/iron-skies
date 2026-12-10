"""Saint Sophia Cathedral, Kyiv — mid-1944 state (spec 0010, ukraine-west-1944).

11th-century Rus cathedral (founded 1011/1037) encased in its iconic 1685-1707
Ukrainian Baroque exterior: whitewashed walls with flying buttresses, five
eastern apses, stepped emerald-green sheet-metal roofs, and 13 green-and-gold
Baroque pear domes (the central dome fully gilded, 12 surrounding domes dark
emerald-green with gilded lanterns, cupolas and crosses). Survived WWII intact.

OSM anchor: way/27830282 in pinned ukraine-261204.osm.pbf (area 2,688.17 m2,
envelope 47.236 x 68.312 m, heading 28.8811 deg: +X east toward the five apses,
-X west entrance facade, +Y north, -Y south; GLO-90 ground 193.77 m MSL,
relief 2.01 m). Dome positions cross-checked against OSM building:part records
(way/433842667..433842714).

Wave 43T (model-only): whitewashed plaster is capped at 0.428 linear RGB and
the patinated gilt domes at 0.415 (dark-gold bronze-gilt) against deep green
iron roofs at 0.10-0.17; the stepped 13-dome cluster keeps its exact drum
heights while every drum gains a cornice, pilaster strips and a band of
recessed arched windows; the curvy Baroque gables gain volute shoulders and a
cartouche; the gallery and core walls gain plinths, string courses, pilastered
bays and deeply recessed arched windows with jambs, sills and arch rings; the
five apses get plinth rings, pilaster strips, blind arcading and ribbed
half-cone roofs. No footprint, placement or silhouette datum changes.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_st_sophia_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material

SIZE = (47.236, 68.312)
BASE = -3.2


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _oct_prism(m, cx, cy, rb, rt, z0, z1, mat, n=8, phase=math.pi / 8.0):
    lo = [(cx + rb * math.cos(phase + math.tau * i / n),
           cy + rb * math.sin(phase + math.tau * i / n), z0) for i in range(n)]
    hi = [(cx + rt * math.cos(phase + math.tau * i / n),
           cy + rt * math.sin(phase + math.tau * i / n), z1) for i in range(n)]
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, profile, segs, mat, *, phase=0.0, smooth=True):
    start = len(m.verts)
    for z, r in profile:
        rr = max(0.03, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
    faces = []
    for k in range(len(profile) - 1):
        r0 = k * segs
        r1 = (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    m.add_faces(start, faces, mat, smooth=smooth)
    top = (len(profile) - 1) * segs
    m.add_faces(start, [tuple(reversed(range(segs))), tuple(range(top, top + segs))], mat)


def _hip_roof(m, x0, x1, y0, y1, z0, z1, inset_x, inset_y, mat, seam=None):
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    hi = [(x0 + inset_x, y0 + inset_y, z1), (x1 - inset_x, y0 + inset_y, z1),
          (x1 - inset_x, y1 - inset_y, z1), (x0 + inset_x, y1 - inset_y, z1)]
    m.prism(lo, hi, mat)
    if seam is not None:
        m.beam(hi[0], hi[1], .16, seam)
        m.beam(hi[1], hi[2], .16, seam)
        m.beam(hi[2], hi[3], .16, seam)
        m.beam(hi[3], hi[0], .16, seam)


def _wall_box(m, f, u0, u1, v0, v1, p0, p1, mat):
    lo = [f(u0, v0, p0), f(u1, v0, p0), f(u1, v1, p0), f(u0, v1, p0)]
    hi = [f(u0, v0, p1), f(u1, v0, p1), f(u1, v1, p1), f(u0, v1, p1)]
    m.prism(lo, hi, mat)


def _arch_window(m, f, u, z0, w, h, void, trim, lod, *, depth=.28, jw=.17,
                 segs=5, sill=True, keystone=True):
    """Recessed arched window: dark pane, jamb returns, sill and arch ring."""
    r = w / 2
    spring = h - r
    pts = [(-r, 0.0), (r, 0.0), (r, spring)]
    n = segs if lod == 0 else 3
    pts += [(r * math.cos(math.pi * i / n),
             spring + r * math.sin(math.pi * i / n)) for i in range(1, n)]
    pts.append((-r, spring))
    m.add([f(u + a, z0 + b, .055) for a, b in pts],
          [tuple(range(len(pts)))], void)
    if lod >= 2:
        return
    for s in (-1.0, 1.0):
        uu = s * (r + jw / 2)
        _wall_box(m, f, u + uu - jw / 2, u + uu + jw / 2, z0, z0 + spring + .02,
                  -.06, depth, trim)
    if sill:
        _wall_box(m, f, u - r - jw, u + r + jw, z0 - .16, z0 + .02,
                  -.06, depth * .92, trim)
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        m.beam(f(u + r * math.cos(a0), z0 + spring + r * math.sin(a0),
                 depth * .72),
               f(u + r * math.cos(a1), z0 + spring + r * math.sin(a1),
                 depth * .72), .19, trim)
    if keystone:
        _wall_box(m, f, u - jw * .55, u + jw * .55,
                  z0 + spring + r - jw * .3, z0 + spring + r + jw * .9,
                  -.06, depth + .06, trim)


def _semicircular_apse(m, cx, cy, r, z_bot, z_eave, z_peak, c, lod):
    """Five-sided barrel apse: plinth, pilaster strips, blind arcade, ribbed
    half-cone roof and three recessed arched windows."""
    segs = 12 if lod == 0 else (8 if lod == 1 else 5)
    pts = [(cx - 0.5, cy - r)]
    for i in range(segs + 1):
        a = -math.pi * 0.5 + math.pi * (i / segs)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append((cx - 0.5, cy + r))
    m.prism([(x, y, z_bot) for x, y in pts],
            [(x, y, z_eave) for x, y in pts], c.white)
    # Stone plinth ring and the eaves cornice, each proud of the wall.
    for dz, rr, mat in ((0.0, 0.16, c.plinth), (1.0, 0.16, c.plinth),
                        (0.0, 0.30, c.trim)):
        if rr == 0.16:
            lo_z = z_bot
            hi_z = z_bot + (0.95 if dz == 0.0 else 0.0)
            if dz == 0.0:
                cpts = [(cx - 0.5, cy - (r + rr))]
                for i in range(segs + 1):
                    a = -math.pi * 0.5 + math.pi * (i / segs)
                    cpts.append((cx + (r + rr) * math.cos(a),
                                 cy + (r + rr) * math.sin(a)))
                cpts.append((cx - 0.5, cy + (r + rr)))
                m.prism([(x, y, lo_z) for x, y in cpts],
                        [(x, y, hi_z) for x, y in cpts], mat)
                continue
        cpts = [(cx - 0.5, cy - (r + rr))]
        for i in range(segs + 1):
            a = -math.pi * 0.5 + math.pi * (i / segs)
            cpts.append((cx + (r + rr) * math.cos(a),
                         cy + (r + rr) * math.sin(a)))
        cpts.append((cx - 0.5, cy + (r + rr)))
        m.prism([(x, y, z_eave - 0.50) for x, y in cpts],
                [(x, y, z_eave + 0.14) for x, y in cpts], c.trim)
    # Pilaster strips on the apse curve.
    nstrip = 3 if lod == 0 else 2
    for i in range(nstrip + 1):
        a = -math.pi * 0.5 + math.pi * i / nstrip
        px, py = cx + r * math.cos(a), cy + r * math.sin(a)
        _box(m, px - 0.26, px + 0.26, py - 0.26, py + 0.26, z_bot + 0.95,
             z_eave - 0.5, c.trim)
    # Half-conical green metal roof with radial seams.
    ring = [(cx + (r + 0.24) * math.cos(-math.pi * 0.5 + math.pi * (i / segs)),
             cy + (r + 0.24) * math.sin(-math.pi * 0.5 + math.pi * (i / segs)),
             z_eave + 0.14) for i in range(segs + 1)]
    apex = (cx - 0.3, cy, z_peak)
    st = len(m.verts)
    m.verts.extend(ring)
    m.verts.append(apex)
    ai = segs + 1
    m.add_faces(st, [(i, i + 1, ai) for i in range(segs)] + [(segs, 0, ai)], c.roof)
    for i in range(1, segs):
        m.beam(ring[i], apex, .10, c.seam)
    # Deeply recessed windows on the apse curve.
    if lod < 2:
        for ang in (-0.42, 0.0, 0.42):
            nx, ny = math.cos(ang), math.sin(ang)
            f = face(cx + r * nx, cy + r * ny, 0.0, nx, ny)
            _arch_window(m, f, 0.0, z_bot + 1.9, 1.05, 3.5, c.void, c.trim,
                         lod, depth=.26, jw=.14, segs=4 if lod == 0 else 3)


def _pear_dome(m, cx, cy, z_base, drum_h, drum_r, dome_h, mat_dome, c, lod,
               *, cross_h=2.4):
    """Ukrainian Baroque drum + pear dome + gilded lantern, cupola and cross."""
    segs = 18 if lod == 0 else (13 if lod == 1 else 8)
    n_drum = 12 if drum_r > 4.0 else 8
    phase = math.pi / n_drum
    # Drum: base ring, pilastered wall, arched windows, cornice.
    _oct_prism(m, cx, cy, drum_r + 0.26, drum_r + 0.26, z_base, z_base + 0.50,
               c.trim, n_drum, phase)
    _oct_prism(m, cx, cy, drum_r, drum_r, z_base + 0.50,
               z_base + drum_h - 0.44, c.white, n_drum, phase)
    _oct_prism(m, cx, cy, drum_r + 0.30, drum_r + 0.36,
               z_base + drum_h - 0.44, z_base + drum_h, c.trim, n_drum, phase)
    if lod < 2:
        n_pil = n_drum
        apothem = drum_r * math.cos(math.pi / n_drum)
        for i in range(n_pil):
            a = phase + math.tau * (i + 0.5) / n_pil
            _box(m, cx + (apothem + 0.10) * math.cos(a) - 0.18,
                 cx + (apothem + 0.10) * math.cos(a) + 0.18,
                 cy + (apothem + 0.10) * math.sin(a) - 0.18,
                 cy + (apothem + 0.10) * math.sin(a) + 0.18,
                 z_base + 0.55, z_base + drum_h - 0.5, c.trim)
        n_win = n_drum if lod == 0 else n_drum // 2
        for i in range(n_win):
            a = phase + math.tau * (i + 0.5) / n_win
            nx, ny = math.cos(a), math.sin(a)
            f = face(cx + nx * (drum_r + 0.02), cy + ny * (drum_r + 0.02),
                     0.0, nx, ny)
            _arch_window(m, f, 0.0, z_base + 1.0, drum_r * 0.24,
                         drum_h - 1.9, c.void, c.trim, lod, depth=.24,
                         jw=.13, segs=3, sill=False, keystone=False)
    # Smooth pear-shaped main dome.
    zd = z_base + drum_h
    prof = [
        (zd, drum_r * 1.02),
        (zd + dome_h * 0.15, drum_r * 1.15),
        (zd + dome_h * 0.32, drum_r * 1.16),
        (zd + dome_h * 0.52, drum_r * 0.98),
        (zd + dome_h * 0.72, drum_r * 0.68),
        (zd + dome_h * 0.88, drum_r * 0.44),
        (zd + dome_h, drum_r * 0.34),
    ]
    _lathe(m, cx, cy, prof, segs, mat_dome, phase=phase, smooth=True)
    # Gilded lantern: sill ring, open arcade, cornice, cupola and cross.
    zl = zd + dome_h
    lr = max(0.75, drum_r * 0.34)
    lh = max(1.35, dome_h * 0.38)
    _oct_prism(m, cx, cy, lr * 1.18, lr * 1.18, zl - 0.10, zl + 0.20,
               c.gold_rib, 8, math.pi / 8)
    _oct_prism(m, cx, cy, lr * 0.72, lr * 0.72, zl + 0.20, zl + lh - 0.20,
               c.void, 8, math.pi / 8)
    if lod < 2:
        ncol = 8 if lod == 0 else 4
        for i in range(ncol):
            a = math.pi / 8 + math.tau * i / ncol
            _oct_prism(m, cx + lr * math.cos(a), cy + lr * math.sin(a),
                       0.11, 0.10, zl + 0.22, zl + lh - 0.22, c.gold, 5)
    _oct_prism(m, cx, cy, lr * 1.22, lr * 1.30, zl + lh - 0.20, zl + lh + 0.12,
               c.gold_rib, 8, math.pi / 8)
    zc = zl + lh + 0.08
    ch = max(1.15, dome_h * 0.34)
    cup = [
        (zc, lr * 1.04),
        (zc + ch * 0.28, lr * 1.18),
        (zc + ch * 0.60, lr * 0.82),
        (zc + ch * 0.86, lr * 0.34),
        (zc + ch, 0.12),
    ]
    _lathe(m, cx, cy, cup, 12 if lod == 0 else 8, c.gold, smooth=True)
    zx = zc + ch
    m.beam((cx, cy, zx - 0.12), (cx, cy, zx + cross_h), 0.11, c.gold, sides=4)
    m.beam((cx - cross_h * 0.26, cy, zx + cross_h * 0.68),
           (cx + cross_h * 0.26, cy, zx + cross_h * 0.68), 0.09, c.gold, sides=4)
    if lod == 0:
        m.beam((cx - cross_h * 0.14, cy, zx + cross_h * 0.84),
               (cx + cross_h * 0.14, cy, zx + cross_h * 0.84), 0.07, c.gold,
               sides=4)


def _baroque_pediment_x(m, x_face, y_mid, half_w, z_base, z_peak, c, lod,
                        sgn=-1.0):
    """Curved Ukrainian Baroque fronton with volute shoulders facing +/-X."""
    xs = (x_face - 0.32, x_face + 0.32)
    pts = [
        (-half_w, z_base), (-half_w * 0.72, z_base + (z_peak - z_base) * 0.42),
        (-half_w * 0.35, z_base + (z_peak - z_base) * 0.82), (0.0, z_peak),
        (half_w * 0.35, z_base + (z_peak - z_base) * 0.82),
        (half_w * 0.72, z_base + (z_peak - z_base) * 0.42), (half_w, z_base),
    ]
    for (ya, za), (yb, zb) in zip(pts, pts[1:]):
        lo = [(xs[0], y_mid + ya, z_base), (xs[1], y_mid + ya, z_base),
              (xs[1], y_mid + yb, z_base), (xs[0], y_mid + yb, z_base)]
        hi = [(xs[0], y_mid + ya, za), (xs[1], y_mid + ya, za),
              (xs[1], y_mid + yb, zb), (xs[0], y_mid + yb, zb)]
        m.prism(lo, hi, c.white)
        m.beam((x_face + sgn * 0.16, y_mid + ya, za + 0.14),
               (x_face + sgn * 0.16, y_mid + yb, zb + 0.14), 0.24, c.roof,
               depth=0.32, sides=4)
    if lod < 2:
        # Volute shoulders: rolled blocks at the pediment feet.
        for s in (-1.0, 1.0):
            yy = y_mid + s * half_w * 0.92
            _box(m, x_face - 0.36, x_face + 0.36, yy - 0.55, yy + 0.55,
                 z_base, z_base + (z_peak - z_base) * 0.30, c.trim)
            m.beam((x_face + sgn * 0.40, yy, z_base + 0.55),
                   (x_face + sgn * 0.40, yy - s * 0.85, z_base + 0.95),
                   0.30, c.trim, depth=0.26, sides=5)
        # Central cartouche.
        _box(m, x_face + sgn * 0.30 - 0.24, x_face + sgn * 0.30 + 0.24,
             y_mid - 0.55, y_mid + 0.55, z_peak - 1.5, z_peak - 0.9, c.gold_rib)


def _baroque_pediment_y(m, y_face, x_mid, half_w, z_base, z_peak, c, lod,
                        sgn=1.0):
    """Curved Ukrainian Baroque fronton with volute shoulders facing +/-Y."""
    ys = (y_face - 0.32, y_face + 0.32)
    pts = [
        (-half_w, z_base), (-half_w * 0.72, z_base + (z_peak - z_base) * 0.42),
        (-half_w * 0.35, z_base + (z_peak - z_base) * 0.82), (0.0, z_peak),
        (half_w * 0.35, z_base + (z_peak - z_base) * 0.82),
        (half_w * 0.72, z_base + (z_peak - z_base) * 0.42), (half_w, z_base),
    ]
    for (xa, za), (xb, zb) in zip(pts, pts[1:]):
        lo = [(x_mid + xa, ys[0], z_base), (x_mid + xb, ys[0], z_base),
              (x_mid + xb, ys[1], z_base), (x_mid + xa, ys[1], z_base)]
        hi = [(x_mid + xa, ys[0], za), (x_mid + xb, ys[0], zb),
              (x_mid + xb, ys[1], zb), (x_mid + xa, ys[1], za)]
        m.prism(lo, hi, c.white)
        m.beam((x_mid + xa, y_face + sgn * 0.16, za + 0.14),
               (x_mid + xb, y_face + sgn * 0.16, zb + 0.14), 0.24, c.roof,
               depth=0.32, sides=4)
    if lod < 2:
        for s in (-1.0, 1.0):
            xx = x_mid + s * half_w * 0.92
            _box(m, xx - 0.55, xx + 0.55, y_face - 0.36, y_face + 0.36,
                 z_base, z_base + (z_peak - z_base) * 0.30, c.trim)
            m.beam((xx, y_face + sgn * 0.40, z_base + 0.55),
                   (xx - s * 0.85, y_face + sgn * 0.40, z_base + 0.95),
                   0.30, c.trim, depth=0.26, sides=5)
        _box(m, x_mid - 0.55, x_mid + 0.55,
             y_face + sgn * 0.30 - 0.24, y_face + sgn * 0.30 + 0.24,
             z_peak - 1.5, z_peak - 0.9, c.gold_rib)


def _blind_arcade(m, f, a0, a1, n, z0, z1, c, lod):
    """Shallow blind arcading on a flat wall face (Baroque gallery bays)."""
    width = (a1 - a0) / n
    for i in range(n):
        u = a0 + width * (i + 0.5)
        r = width * 0.30
        spring = z0 + (z1 - z0) - r
        pts = [(-r, z0), (r, z0), (r, spring)]
        nseg = 4 if lod == 0 else 2
        pts += [(r * math.cos(math.pi * k / nseg),
                 spring + r * math.sin(math.pi * k / nseg))
                for k in range(1, nseg)]
        pts.append((-r, spring))
        m.add([f(u + a, b, .04) for a, b in pts],
              [tuple(range(len(pts)))], c.void)
        for k in range(nseg):
            a = math.pi * k / nseg
            b = math.pi * (k + 1) / nseg
            m.beam(f(u + r * math.cos(a), spring + r * math.sin(a), .12),
                   f(u + r * math.cos(b), spring + r * math.sin(b), .12),
                   .14, c.trim)


def build(m, lod):
    class Palette:
        pass

    c = Palette()
    # Whitewashed Ukrainian Baroque plaster capped at 0.428 linear RGB, deep
    # green iron roofs 0.10-0.17, patinated gilt 0.415 (dark gold), stone
    # plinth 0.16-0.22.
    c.plinth = material("St Sophia stone plinth", (.200, .192, .176), .94)
    c.white = material("St Sophia whitewashed stucco", (.424, .416, .396), .86)
    c.trim = material("St Sophia cornice stucco", (.428, .420, .400), .82)
    c.roof = material("St Sophia green iron roof", (.105, .170, .122), .62, .16)
    c.seam = material("St Sophia roof seams", (.150, .215, .160), .58, .18)
    c.green_dome = material("St Sophia emerald Baroque dome", (.100, .165, .118),
                            .50, .20)
    c.gold = material("St Sophia patinated gilt dome", (.415, .330, .128), .34,
                      .70)
    c.gold_rib = material("St Sophia patinated gilt trim", (.395, .312, .120),
                          .40, .66)
    c.void = material("Cathedral window void", (.034, .033, .031), .96,
                      double_sided=True)

    # ------------------------------------------------------------------
    # 1. OUTER LOWER GALLERY (OSM way/27830282: x -20.6..+19.2, y -31.1..+31.6)
    # ------------------------------------------------------------------
    _box(m, -20.75, 19.35, -31.25, 31.75, BASE, 0.95, c.plinth)
    _box(m, -20.6, 19.2, -31.1, 31.6, 0.95, 4.1, c.white)
    _box(m, -20.72, 19.32, -31.22, 31.72, 4.1, 4.5, c.trim)     # string course
    _box(m, -20.6, 19.2, -31.1, 31.6, 4.5, 7.2, c.white)
    _box(m, -20.8, 19.4, -31.3, 31.8, 7.2, 7.9, c.trim)         # eaves cornice
    _hip_roof(m, -20.8, 19.4, -31.3, 31.8, 7.9, 10.6, 4.2, 5.2, c.roof, c.seam)

    # Pilastered bays on the gallery walls.
    if lod < 2:
        for x in (-14.0, -7.0, 0.0, 7.0, 14.0):
            for yf, sgn in ((-31.1, -1.0), (31.6, 1.0)):
                _box(m, x - 0.30, x + 0.30, yf, yf + sgn * 0.26, 0.95, 7.1,
                     c.trim)
        for y in (-24.0, -16.0, -8.0, 0.0, 8.0, 16.0, 24.0):
            _box(m, -20.6, -20.34, y - 0.30, y + 0.30, 0.95, 7.1, c.trim)

    # Five semicircular eastern apses along +X.
    apses = [
        (19.0, 19.6, 3.0, 7.5, 9.2),
        (18.8, 11.8, 3.6, 9.4, 11.4),
        (19.0, 1.6, 4.7, 10.8, 13.0),   # central main sanctuary apse
        (18.8, -9.2, 3.6, 9.4, 11.4),
        (19.2, -18.0, 3.2, 7.5, 9.2),
    ]
    for ax, ay, ar, ae, ap in apses:
        _semicircular_apse(m, ax, ay, ar, BASE, ae, ap, c, lod)

    # External Baroque buttresses around the W, N and S perimeter.
    buttresses = [
        (-21.4, 29.5, 3.0, 2.8, 6.2), (-21.4, 22.3, 3.0, 3.0, 6.2),
        (-21.2, -4.2, 2.2, 3.2, 5.4), (-21.4, -12.2, 3.2, 2.6, 6.2),
        (-21.4, -19.5, 3.2, 2.6, 6.2),
        (-20.4, 32.8, 2.8, 2.6, 6.2), (-7.0, 32.9, 2.5, 2.4, 6.2),
        (2.1, 32.4, 2.5, 2.4, 6.2), (11.9, 32.6, 2.6, 2.6, 6.2),
        (17.1, 32.6, 2.6, 2.6, 6.2), (20.2, 29.8, 3.4, 4.4, 6.2),
        (-7.0, -32.4, 2.8, 3.2, 6.2), (7.1, -32.4, 2.8, 3.2, 6.2),
        (20.4, -30.5, 5.6, 4.8, 6.2),
    ]
    for bx, by, bw, bl, bh in buttresses:
        # Three battered stages with a projecting string course each.
        stages = ((BASE, 2.3, 1.00, 1.00), (2.3, 4.3, 0.86, 0.88),
                  (4.3, bh - 0.5, 0.72, 0.76))
        for z0, z1, sx, sy in stages:
            _box(m, bx - bw * sx / 2, bx + bw * sx / 2,
                 by - bl * sy / 2, by + bl * sy / 2, z0, z1, c.white)
            _box(m, bx - bw * (sx + .16) / 2, bx + bw * (sx + .16) / 2,
                 by - bl * (sy + .16) / 2, by + bl * (sy + .16) / 2,
                 z1 - 0.24, z1, c.trim)
        # Sloping whitewashed weathering cap over the head.
        s, sy = stages[-1][2], stages[-1][3]
        lo = [(bx - bw * s / 2, by - bl * sy / 2, bh - 0.5),
              (bx + bw * s / 2, by - bl * sy / 2, bh - 0.5),
              (bx + bw * s / 2, by + bl * sy / 2, bh - 0.5),
              (bx - bw * s / 2, by + bl * sy / 2, bh - 0.5)]
        hi = [(bx - bw * s * 0.40, by - bl * sy * 0.40, bh + 0.34),
              (bx + bw * s * 0.40, by - bl * sy * 0.40, bh + 0.34),
              (bx + bw * s * 0.40, by + bl * sy * 0.40, bh + 0.34),
              (bx - bw * s * 0.40, by + bl * sy * 0.40, bh + 0.34)]
        m.prism(lo, hi, c.trim)

    # ------------------------------------------------------------------
    # 2. SECOND-TIER UPPER GALLERY and CROSS-IN-SQUARE CORE (z = 7.6..15.2 m)
    # ------------------------------------------------------------------
    _box(m, -16.8, 16.4, -27.5, 27.8, 7.6, 11.2, c.white)
    _box(m, -17.0, 16.6, -27.7, 28.0, 10.4, 11.14, c.trim)      # cornice
    _hip_roof(m, -17.1, 16.7, -27.8, 28.1, 11.2, 14.2, 4.0, 5.0, c.roof, c.seam)

    _box(m, -10.0, 15.2, -13.5, 14.8, 11.0, 15.0, c.white)
    _box(m, -10.25, 15.45, -13.75, 15.05, 14.5, 15.15, c.trim)  # cornice
    _hip_roof(m, -10.3, 15.5, -13.8, 15.1, 15.15, 17.8, 3.2, 3.5, c.roof, c.seam)

    # Ornate Ukrainian Baroque scrolled pediments on the W, N and S facades.
    _baroque_pediment_x(m, -20.5, 0.5, 9.5, 7.9, 13.8, c, lod, sgn=-1.0)
    _baroque_pediment_y(m, 31.5, 1.0, 9.0, 7.9, 13.6, c, lod, sgn=1.0)
    _baroque_pediment_y(m, -31.0, 1.0, 9.0, 7.9, 13.6, c, lod, sgn=-1.0)
    _baroque_pediment_x(m, -16.8, 0.5, 7.0, 11.2, 15.4, c, lod, sgn=-1.0)

    # Facade openings: deeply recessed arched windows on the galleries.
    if lod < 2:
        # West entrance portal and gallery windows.
        fw = face(-20.6, 0.5, 0.0, -1.0, 0.0)
        _arch_window(m, fw, 0.5, 0.95, 2.9, 5.6, c.void, c.trim, lod,
                     depth=.34, jw=.22, segs=4)
        for u in (-24.0, -15.0, -7.0, 8.0, 16.0, 25.0):
            _arch_window(m, fw, -u, 1.9, 1.7, 3.6, c.void, c.trim, lod,
                         depth=.28, jw=.16, segs=4, keystone=False)
        # North and south ground-gallery windows.
        for yf, sgn in ((31.6, 1.0), (-31.1, -1.0)):
            f = face(0.0, yf, 0.0, 0.0, sgn)
            for x in (-15.0, -9.0, -3.0, 3.0, 9.0, 15.0):
                _arch_window(m, f, x, 1.9, 1.7, 3.6, c.void, c.trim, lod,
                             depth=.28, jw=.16, segs=4, keystone=False)
        # Second-tier gallery windows.
        for yf, sgn in ((27.8, 1.0), (-27.5, -1.0)):
            f = face(0.0, yf, 0.0, 0.0, sgn)
            for x in (-12.0, -6.0, 0.0, 6.0, 12.0):
                _arch_window(m, f, x, 8.1, 1.35, 2.3, c.void, c.trim, lod,
                             depth=.24, jw=.14, segs=3, keystone=False)
        # Blind arcading in the west pediment field.
        if lod == 0:
            _blind_arcade(m, face(-20.6, 0.5, 0.0, -1.0, 0.0), -6.0, 7.0, 5,
                          8.4, 10.2, c, lod)

    # ------------------------------------------------------------------
    # 3. THE 13 UKRAINIAN BAROQUE GREEN-AND-GOLD DOMES
    #    Positions from pinned OSM building:parts (way/433842672..433842714)
    # ------------------------------------------------------------------
    # (1) Central main gilded dome (apex ~34.1 m with cross).
    _pear_dome(m, 4.5, 1.3, 15.5, 4.8, 5.5, 6.2, c.gold, c, lod, cross_h=3.0)
    # (2-5) Inner ring of four emerald-green domes with gilded lanterns.
    for dx, dy in [(11.4, 9.3), (-4.3, 7.9), (11.6, -7.5), (-3.3, -7.3)]:
        _pear_dome(m, dx, dy, 15.6, 4.0, 3.0, 4.2, c.green_dome, c, lod,
                   cross_h=2.2)
    # (6-11) Outer ring of six taller emerald-green domes.
    for dx, dy in [(-13.7, 17.3), (-0.2, 23.4), (11.6, 16.6),
                   (-12.8, -17.7), (0.6, -23.0), (10.8, -16.5)]:
        _pear_dome(m, dx, dy, 11.4, 4.2, 3.5, 4.8, c.green_dome, c, lod,
                   cross_h=2.4)
    # (12-13) Western flanking emerald-green domes.
    for dx, dy in [(-14.2, 7.6), (-14.2, -7.2)]:
        _pear_dome(m, dx, dy, 10.6, 3.2, 2.7, 3.8, c.green_dome, c, lod,
                   cross_h=2.0)


if __name__ == "__main__":
    export("kyiv-st-sophia-cathedral", SIZE, build, grade=(-20.0, 0.5))
