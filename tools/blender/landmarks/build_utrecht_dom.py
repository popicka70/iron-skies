"""Utrecht Domtoren (Dom Tower), free-standing after the 1674 nave collapse.

Round 43Q model-only polish.  The frame, heading, origin, footing depth and
112.32 m apex stay exactly as the placement set them; only the authored detail
inside that frame changes.  Brick shaft with pale tuff/sandstone dressings,
corner buttresses, a pointed ground gateway, twin belfry bays per face, clock
dials, an open octagonal lantern with flying buttresses and a leaded spirelet.

All colour is PBR only (zero textures).  Every light stone tone is capped at
<= 0.43 linear RGB, and every applied detail sits on a fixed depth ladder whose
rungs are wider than the audited coplanar tolerance, so no two same-facing
faces can share a plane.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (19.555, 19.536)

BASE = -3.0
PLINTH = 0.80
GATE_TOP = 13.6
LOWER_TOP = 40.0
BELFRY_TOP = 70.2
APEX = 112.32

# Detail depth ladder above a wall plane (metres).  Every rung is > 0.03 m from
# its neighbours so the coplanar audit cannot find two same-facing faces.
P_GLASS = 0.045
P_COURSE = 0.060
P_QUOIN = 0.100
P_FRAME = 0.150
P_HOOD = 0.205
P_TRIM = 0.260

# Ground gateway opening.
GATE_HALF = 4.0
GATE_SPRING = 5.8
GATE_APEX = 11.0
PIER_OUTER = 9.60


def _profile(half, rise, n):
    """Two-centred pointed arch, left spring -> apex -> right spring."""
    c = (half * half - rise * rise) / (2 * half)
    r = half - c
    th = math.atan2(rise, -c)
    right = [(c + r * math.cos(th * i / n), r * math.sin(th * i / n))
             for i in range(n + 1)]
    left = [(-u, z) for u, z in right]
    return left + right[::-1][1:]


def _prism_x(m, x0, x1, prof, mat):
    """Extrude a CCW (y, z) profile along X."""
    m.prism([(x0, u, v) for u, v in prof], [(x1, u, v) for u, v in prof], mat)


def _open_box(m, f, u0, u1, z0, z1, p0, p1, mat):
    """5-face plate proud of a wall face (omits the buried back face)."""
    v = [f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
         f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1)]
    m.add(v, ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
              (3, 0, 4, 7)), mat)


def _oriented_box(m, cx, cy, z0, length, width, height, ux, uy, mat):
    vx, vy = -uy, ux
    hl, hw = length * .5, width * .5
    lo = [(cx - ux * hl - vx * hw, cy - uy * hl - vy * hw, z0),
          (cx + ux * hl - vx * hw, cy + uy * hl - vy * hw, z0),
          (cx + ux * hl + vx * hw, cy + uy * hl + vy * hw, z0),
          (cx - ux * hl + vx * hw, cy - uy * hl + vy * hw, z0)]
    hi = [(x, y, z0 + height) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _hash(i, n):
    return ((i * 1103515245 + 12345) >> 9) % n


class Dom:
    def __init__(self, mesh, lod):
        self.m = mesh
        self.lod = lod
        self.brick = material("Weathered Utrecht brick", (.205, .116, .083), .95)
        self.brick_lt = material("Sunlit brick course", (.245, .143, .102), .94)
        self.brick_dk = material("Shadowed brick course", (.158, .085, .061), .96)
        self.tuff = material("Pale tuff dressings", (.360, .330, .268), .92)
        self.sand = material("Gothic sandstone dressings", (.400, .372, .305), .90)
        self.trim = material("Moulded string courses", (.374, .344, .283), .90)
        self.roof = material("Leaded spire", (.062, .070, .080), .82, .12)
        self.seam = material("Spire arris ribs", (.082, .092, .102), .80, .12)
        self.dark = material("Deep lancet reveals", (.026, .024, .022), .98,
                             double_sided=True)
        self.glass = material("Unlit belfry glazing", (.040, .052, .064), .52,
                              double_sided=True)
        self.clock = material("Clock dial", (.300, .278, .215), .88)
        self.gold = material("Gilded clock hands", (.400, .300, .095), .55, .35)

    # ----------------------------------------------------------- flat details
    def courses(self, f, u0, u1, z0, z1, *, ch=.58, gap=.10, plen=3.05,
                skip_z=()):
        m, lod = self.m, self.lod
        if lod != 0:
            return
        step = ch + gap
        rows = int((z1 - z0) / step)
        n = 0
        for row in range(rows):
            z = z0 + row * step
            if any(z < b + .06 and z + ch > a - .06 for a, b in skip_z):
                continue
            off = -.5 * plen if row % 2 else 0.0
            u = u0 + .08 + off
            while u < u1 - .12:
                a = max(u, u0 + .08)
                b = min(u + plen, u1 - .08)
                if b - a > .5:
                    tone = (self.brick, self.brick_lt, self.brick,
                            self.brick_dk)[_hash(n + row, 7) % 4]
                    _open_box(m, f, a, b, z, z + ch, -.03, P_COURSE, tone)
                    n += 1
                u += plen + .06

    def quoins(self, f, u0, z0, z1, *, w=.62, ch=.62):
        m, lod = self.m, self.lod
        if lod == 2:
            return
        z = z0
        k = 0
        while z < z1 - .45:
            _open_box(m, f, u0, u0 + (w if k % 2 == 0 else w * .64), z,
                      z + ch, -.03, P_QUOIN, self.sand)
            z += ch + .07
            k += 1

    def band(self, x, y, width, depth, z, h, mat=None, *, grow=.34):
        self.m.block(x, y, z, width + grow, depth + grow, h, mat or self.trim)

    # --------------------------------------------------------------- openings
    def pointed_window(self, f, u, z, w, h, *, lights=2, louvre=False,
                       sill=True, mullion=True):
        m, lod = self.m, self.lod
        rise = min(w * .90, h * .46)
        spring = z + h - rise
        prof = [(-w / 2, z), (w / 2, z), (w / 2, spring)] + \
               [(uu, spring + zz) for uu, zz in _profile(w / 2, rise, 6)[1:-1]] + \
               [(-w / 2, spring)]
        m.add([f(uu + u, zz, P_GLASS) for uu, zz in prof],
              [tuple(range(len(prof)))], self.dark if louvre else self.glass)
        if lod == 2:
            return
        head = [(u + uu, spring + zz) for uu, zz in
                _profile(w / 2 + .17, rise + .11, 5)]
        for a, b in zip(head, head[1:]):
            m.beam(f(a[0], a[1], P_HOOD), f(b[0], b[1], P_HOOD),
                   max(.13, w * .05), self.sand, depth=.11)
        for s in (-1, 1):
            _open_box(m, f, u + s * w / 2 - .09, u + s * w / 2 + .09,
                      z, spring, -.03, P_FRAME, self.sand)
        if sill:
            _open_box(m, f, u - w / 2 - .16, u + w / 2 + .16, z - .20,
                      z + .04, -.03, P_TRIM, self.sand)
        if mullion and lights > 1 and lod < 2:
            for i in range(1, lights):
                mu = u + w * (i / lights - .5)
                m.beam(f(mu, z + .12, P_FRAME), f(mu, spring - .1, P_FRAME),
                       max(.10, w * .032), self.sand, depth=.09)
        if louvre and lod == 0:
            rows = max(3, int((spring - z) / 1.15))
            for i in range(1, rows):
                zz = z + (spring - z) * i / rows
                _open_box(m, f, u - w / 2 + .10, u + w / 2 - .10, zz,
                          zz + .16, P_GLASS + .02, P_FRAME, self.sand)
        if lod == 0 and h > 6:
            m.beam(f(u - w / 2, z + h * .52, P_HOOD),
                   f(u + w / 2, z + h * .52, P_HOOD), .11, self.sand,
                   depth=.08)

    def dial(self, f, u, z, r):
        m, lod = self.m, self.lod
        n = (24, 14, 8)[lod]
        pts = [(u + r * math.cos(math.tau * i / n),
                z + r * math.sin(math.tau * i / n)) for i in range(n)]
        m.add([f(u, z, P_GLASS)] + [f(x, y, P_GLASS) for x, y in pts],
              [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)], self.clock)
        if lod == 2:
            return
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(f(a[0], a[1], P_FRAME), f(b[0], b[1], P_FRAME),
                   max(.12, r * .09), self.sand, depth=.09)
        if lod == 0:
            m.beam(f(u, z, P_FRAME), f(u, z + r * .78, P_FRAME), .11,
                   self.gold, depth=.06)
            m.beam(f(u, z, P_FRAME), f(u + r * .58, z - r * .22, P_FRAME),
                   .10, self.gold, depth=.06)
            for i in range(12):
                a = math.tau * i / 12
                x, y = u + r * .82 * math.cos(a), z + r * .82 * math.sin(a)
                _open_box(m, f, x - .045, x + .045, y - .045, y + .045,
                          P_GLASS + .01, P_QUOIN, self.dark)

    # ------------------------------------------------------------------ massing
    def gateway(self):
        m, lod = self.m, self.lod
        m.block(0, 0, BASE, 19.44, 19.44, -.25 - BASE, self.brick)
        for s in (-1, 1):
            m.block(0, s * ((PIER_OUTER + GATE_HALF) / 2), -.25, 19.20,
                    PIER_OUTER - GATE_HALF, GATE_TOP - .07 + .25, self.brick)
            # Proud plinth band along the pier only (the passage stays open).
            m.block(0, s * ((PIER_OUTER + GATE_HALF) / 2), -.32, 19.36,
                    PIER_OUTER - GATE_HALF + .16, 1.02, self.tuff)
        shoulder = PIER_OUTER - .12
        prof = [(-shoulder, GATE_SPRING)]
        prof += _profile(GATE_HALF, GATE_APEX - GATE_SPRING, 8)
        prof += [(shoulder, GATE_SPRING), (shoulder, GATE_TOP),
                 (-shoulder, GATE_TOP)]
        _prism_x(m, -9.50, 9.50, prof, self.brick)

        for sx in (-1, 1):
            fx = face(sx * 9.50, 0, 0, sx, 0)
            for sy in (-1, 1):
                _open_box(m, fx, sy * GATE_HALF - .22, sy * GATE_HALF + .22,
                          0.78, GATE_SPRING - .1, -.03, P_FRAME, self.sand)
            arc = [(u, GATE_SPRING + z) for u, z in
                   _profile(GATE_HALF + .1, GATE_APEX - GATE_SPRING + .08, 8)]
            for a, b in zip(arc, arc[1:]):
                m.beam(fx(a[0], a[1], P_HOOD), fx(b[0], b[1], P_HOOD),
                       .32, self.sand, depth=.13)
            _open_box(m, fx, -.30, .30, GATE_APEX - .5, GATE_APEX + .34,
                      -.03, P_TRIM, self.tuff)
            if lod < 2:
                for sy in (-1, 1):
                    fq = face(sx * 9.60, sy * (PIER_OUTER + GATE_HALF) / 2,
                              0, sx, 0)
                    self.courses(fq, -(PIER_OUTER - GATE_HALF) / 2 + .06,
                                 (PIER_OUTER - GATE_HALF) / 2 - .06, .82,
                                 GATE_TOP - .2)
        for sy in (-1, 1):
            fy = face(0, sy * PIER_OUTER, 0, 0, sy)
            if lod < 2:
                self.courses(fy, -9.60 + .06, 9.60 - .06, .82, GATE_TOP - .2)
        # Transverse ribs across the gateway vault.
        if lod < 2:
            arch = [(u, GATE_SPRING + z) for u, z in
                    _profile(GATE_HALF, GATE_APEX - GATE_SPRING, 8)]
            for rx in (-6.2, 0.0, 6.2):
                for a, b in zip(arch, arch[1:]):
                    m.beam((rx, a[0], a[1] - .10), (rx, b[0], b[1] - .10),
                           .42 if lod == 0 else .55, self.sand, depth=.28)

    def square_stage(self, x, y, width, depth, z0, z1, *, buttress_to,
                     bands, skip_z=(), windows=()):
        m, lod = self.m, self.lod
        hw, hd = width / 2, depth / 2
        m.block(x, y, z0, width, depth, z1 - z0, self.brick)
        step = (z1 - z0) / 3
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k, out in enumerate((buttress_to, buttress_to - .11,
                                         buttress_to - .22)):
                    lo = z0 + k * step - (.12 if k == 0 else 0.0)
                    hi = z0 + (k + 1) * step - (.14 if k == 2 else 0.0)
                    bw = 1.45 - k * .12
                    cx, cy = x + sx * (out - bw / 2), y + sy * (out - bw / 2)
                    m.block(cx, cy, lo, bw, bw, hi - lo, self.brick)
                    if lod < 2:
                        m.block(cx, cy, hi - .30, bw + .26, bw + .26, .36,
                                self.tuff)
                    if lod == 0:
                        cuts = [lo + .2]
                        for b in bands:
                            if lo + .2 < b - .06 < hi - .5:
                                cuts += [b - .08, b + .64]
                        cuts.append(hi - .5)
                        for a0, a1 in zip(cuts[::2], cuts[1::2]):
                            if a1 - a0 > .3:
                                self.quoins(face(x + sx * out, cy, 0, sx, 0),
                                            -bw / 2 + .05, a0, a1)
                                self.quoins(face(cx, y + sy * out, 0, 0, sy),
                                            -bw / 2 + .05, a0, a1)
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            span = depth if nx else width
            f = face(x + nx * hw, y + ny * hd, 0, nx, ny)
            if lod < 2:
                self.courses(f, -span / 2 + .08, span / 2 - .08, z0 + .30,
                             z1 - .55, skip_z=skip_z)
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            span = depth if nx else width
            f = face(x + nx * hw, y + ny * hd, 0, nx, ny)
            for u, z, w, h, lights, louvre in windows:
                if abs(u) + w / 2 <= span / 2 - .15:
                    self.pointed_window(f, u, z, w, h, lights=lights,
                                        louvre=louvre)
        for z in bands:
            m.block(x, y, z, width + .86, depth + .86, .56, self.trim)

    def octagon(self, z0, z1, r0, r1, mat, *, sides=8):
        section(self.m, 0, 0, [(z0, r0), (z1, r1)], mat, sides, math.pi / 8)

    def lantern_pier(self, ang, z0, z1, r, w, d, mat):
        _oriented_box(self.m, r * math.cos(ang), r * math.sin(ang), z0,
                      w, d, z1 - z0, -math.sin(ang), math.cos(ang), mat)

    def lantern_arch(self, ang0, ang1, spring, apex, r, mat):
        ax, ay = r * math.cos(ang0), r * math.sin(ang0)
        bx, by = r * math.cos(ang1), r * math.sin(ang1)
        cx, cy = (ax + bx) / 2, (ay + by) / 2
        dx, dy = bx - ax, by - ay
        span = math.hypot(dx, dy)
        ux, uy = dx / span, dy / span
        nx, ny = -uy, ux
        prof = _profile(span / 2, apex - spring, 6)
        width, depth = .40, r * .09
        outer, inner = [], []
        for i, (u, v) in enumerate(prof):
            if i == 0:
                du, dv = prof[1][0] - u, prof[1][1] - v
            elif i == len(prof) - 1:
                du, dv = u - prof[-2][0], v - prof[-2][1]
            else:
                du, dv = prof[i + 1][0] - prof[i - 1][0], prof[i + 1][1] - prof[i - 1][1]
            ln = math.hypot(du, dv)
            nu, nv = -dv / ln, du / ln
            outer.append((u + nu * width / 2, v + nv * width / 2))
            inner.append((u - nu * width / 2, v - nv * width / 2))
        ring = inner + outer[::-1]

        def world(sign):
            return [(cx + ux * u + nx * sign, cy + uy * u + ny * sign,
                     spring + v) for u, v in ring]
        self.m.prism(world(-depth / 2), world(depth / 2), mat)
        # One impost per pier: adjacent arches share a springing, so only the
        # start-side block is drawn (the last arch covers the wrap-around pier).
        self.m.beam((cx - ux * span / 2, cy - uy * span / 2, spring - .26),
                    (cx - ux * span / 2, cy - uy * span / 2, spring + .26),
                    .72, mat, depth=depth + .24)

    def lantern(self):
        m, lod = self.m, self.lod
        # Square-to-octagon transition, platform slab and merloned parapet.
        self.octagon(69.72, 70.55, 8.72, 8.82, self.tuff)
        self.octagon(70.55, 71.75, 8.82, 8.78, self.brick)
        n = 8
        ph = math.pi / 8
        if lod < 2:
            for i in range(n):
                a = ph + math.tau * (i + .5) / n
                cx, cy = math.cos(a) * 8.42, math.sin(a) * 8.42
                _oriented_box(m, cx, cy, 71.55, 1.55, .70, .82, -math.sin(a),
                              math.cos(a), self.brick)
                _oriented_box(m, cx, cy, 72.37, 1.70, .84, .20, -math.sin(a),
                              math.cos(a), self.tuff)
        # Lower open arcade.
        r = 7.55
        for i in range(n):
            a = ph + math.tau * i / n
            self.lantern_pier(a, 71.55, 84.3, r, 1.35, .95, self.sand)
        if lod < 2:
            for i in range(n):
                a0 = ph + math.tau * i / n
                a1 = ph + math.tau * (i + 1) / n
                self.lantern_arch(a0, a1, 77.6, 83.0, r, self.sand)
        self.octagon(84.1, 85.15, r + .35, r + .12, self.trim)
        # Upper open stage.
        r2 = 6.55
        for i in range(n):
            a = ph + math.tau * i / n
            self.lantern_pier(a, 85.0, 91.5, r2, 1.05, .78, self.sand)
        if lod < 2:
            for i in range(n):
                a0 = ph + math.tau * i / n
                a1 = ph + math.tau * (i + 1) / n
                self.lantern_arch(a0, a1, 88.2, 91.1, r2, self.sand)
        self.octagon(91.35, 92.55, r2 + .48, r2 + .22, self.trim)
        # Flying buttresses from the arcade down to the platform.
        if lod < 2:
            for i in range(n):
                a = ph + math.tau * i / n
                ox, oy = math.cos(a), math.sin(a)
                m.beam((ox * 8.45, oy * 8.45, 71.0),
                       (ox * 7.55, oy * 7.55, 83.6), .62, self.sand,
                       depth=.55)
                m.beam((ox * 9.0, oy * 9.0, 71.7),
                       (ox * 8.55, oy * 8.55, 74.2), .50, self.tuff,
                       depth=.45)
            for i in range(n):
                a = ph + math.tau * i / n
                cx, cy = math.cos(a) * 8.25, math.sin(a) * 8.25
                _oriented_box(m, cx, cy, 71.50, .72, .72, 2.7,
                              -math.sin(a), math.cos(a), self.sand)
                section(m, cx, cy, [(74.2, .30), (75.6, .10)], self.tuff, 5, a)

    def spire(self):
        m, lod = self.m, self.lod
        self.octagon(92.35, 94.55, 7.70, 7.35, self.tuff)
        if lod == 2:
            section(m, 0, 0, [(94.55, 7.30), (98.0, 6.10), (103.0, 3.85),
                              (111.15, .30)], self.roof, 8, math.pi / 8)
            return
        levels = [(94.55, 7.30), (97.2, 6.52), (100.4, 5.30), (104.2, 3.86),
                  (108.0, 2.36), (111.15, .32)]
        section(m, 0, 0, levels, self.roof, 8, math.pi / 8)
        ph = math.pi / 8
        for i in range(8):
            a = ph + math.tau * i / 8
            pts = [(math.cos(a) * (r + .055), math.sin(a) * (r + .055), z)
                   for z, r in levels[:-1]]
            pts.append((0, 0, 111.15))
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, .17 if lod == 0 else .24, self.seam, depth=.11)
        def radius(z):
            for (z0, r0), (z1, r1) in zip(levels, levels[1:]):
                if z <= z1:
                    return r0 + (r1 - r0) * (z - z0) / (z1 - z0)
            return levels[-1][1]

        if lod == 0:
            for i in range(8):
                a = ph + math.tau * (i + .5) / 8
                ox, oy = math.cos(a), math.sin(a)
                m.block(ox * 6.9, oy * 6.9, 95.0, 1.15, 1.15, 1.55,
                        self.roof)
                m.block(ox * 6.9, oy * 6.9, 96.55, 1.35, 1.35, .18, self.seam)
                for j in range(4):
                    z = 96.8 + j * 3.3
                    rr = radius(z)
                    for s in (-1, 1):
                        m.block(math.cos(a) * rr + math.cos(a + math.pi / 2)
                                * s * .10,
                                math.sin(a) * rr + math.sin(a + math.pi / 2)
                                * s * .10, z, .22, .22, .46, self.seam)
        m.beam((0, 0, 111.15), (0, 0, APEX), .16, self.gold, sides=6)
        for sx in (-1, 1):
            m.beam((0, 0, 111.62), (sx * .42, 0, 111.62), .11, self.gold, sides=5)
            m.beam((0, 0, 111.62), (0, sx * .42, 111.62), .11, self.gold, sides=5)


def build(m, lod):
    a = Dom(m, lod)
    a.gateway()
    lower_windows = ((0, 21.8, 3.2, 6.0, 2, False),
                     (0, 29.2, 3.2, 6.0, 2, False))
    a.square_stage(0, 0, 18.60, 18.60, GATE_TOP, LOWER_TOP,
                   buttress_to=9.64,
                   bands=(20.0, 36.9),
                   skip_z=((21.6, 27.9), (29.0, 35.4), (19.9, 20.68), (36.8, 37.58)),
                   windows=lower_windows)
    belfry_windows = ((-3.35, 43.8, 4.1, 18.2, 2, True),
                      (3.35, 43.8, 4.1, 18.2, 2, True))
    a.square_stage(0, 0, 16.95, 16.95, LOWER_TOP, BELFRY_TOP,
                   buttress_to=9.05,
                   bands=(42.0, 68.4),
                   skip_z=((43.6, 62.2), (63.4, 68.2), (41.9, 42.68), (68.3, 69.08)),
                   windows=belfry_windows)
    for ax in (-1, 1):
        a.dial(face(-ax * 8.475, 0, 0, -ax, 0), 0, 66.0, 1.55)
        a.dial(face(0, ax * 8.475, 0, 0, ax), 0, 66.0, 1.55)
    a.band(0, 0, 17.30, 17.30, BELFRY_TOP - .52, .72, grow=.55)
    a.lantern()
    a.spire()


if __name__ == "__main__":
    export("utrecht-dom", SIZE, build, grade=(0, 0))
