"""Rochester Castle: the 1127 Norman keep and surviving curtain above the Medway.

Round 43Q model-only polish.  The placement frame, 318.05 deg heading, origin,
Grade marker, keep apex (34.0 m) and footing depth stay exactly as set; only the
authored stonework inside that frame changes.  Battered Kentish ragstone rubble
with pale Caen ashlar quoins, three square corner turrets and the taller round
SE forebuilding, deeply recessed Norman windows, open forebuilding steps, the
roofless crenellated keep and the river curtain.

Colour-only PBR, no textures; every light stone tone is <= 0.43 linear RGB.
Every applied detail sits on a fixed depth ladder so no two same-facing faces
share a plane.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (162.588, 127.267)
GRADE = (-58.64, 32.84)
BASE = -10.0
APEX = 34.0

P_GLASS = 0.050
P_COURSE = 0.095
P_QUOIN = 0.150
P_FRAME = 0.210
P_HOOD = 0.270
P_TRIM = 0.330


def _open_box(m, f, u0, u1, z0, z1, p0, p1, mat):
    v = [f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
         f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1)]
    m.add(v, ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
              (3, 0, 4, 7)), mat)


def _obox(m, cx, cy, z0, length, width, height, ux, uy, mat):
    vx, vy = -uy, ux
    hl, hw = length * .5, width * .5
    lo = [(cx - ux * hl - vx * hw, cy - uy * hl - vy * hw, z0),
          (cx + ux * hl - vx * hw, cy + uy * hl - vy * hw, z0),
          (cx + ux * hl + vx * hw, cy + uy * hl + vy * hw, z0),
          (cx - ux * hl + vx * hw, cy - uy * hl + vy * hw, z0)]
    m.prism(lo, [(x, y, z0 + height) for x, y, _ in lo], mat)


def _quad(m, a, b, c, d, mat, out):
    """Add a quad whose normal is forced to point along ``out``."""
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ox, oy, oz = out[0], out[1], (out[2] if len(out) > 2 else 0.0)
    if nx * ox + ny * oy + nz * oz < 0:
        a, b, c, d = a, d, c, b
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _poly(m, pts, mat, out):
    n = len(pts)
    a, b, c = pts[0], pts[1], pts[2]
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ox, oy, oz = out[0], out[1], (out[2] if len(out) > 2 else 0.0)
    if nx * ox + ny * oy + nz * oz < 0:
        pts = pts[::-1]
    m.add(list(pts), [tuple(range(n))], mat)


def _hash(i, n):
    return ((i * 1103515245 + 12345) >> 9) % n


class Castle:
    def __init__(self, mesh, lod):
        self.m = mesh
        self.lod = lod
        self.stone = material("Kentish ragstone rubble", (.225, .198, .155), .96)
        self.stone_lt = material("Sunlit ragstone course", (.262, .232, .183), .95)
        self.stone_dk = material("Weathered ragstone course", (.178, .155, .120), .97)
        self.flint = material("Exposed rubble core", (.150, .140, .120), .98)
        self.caen = material("Caen limestone ashlar", (.400, .372, .312), .90)
        self.trim = material("Moulded stone string courses", (.372, .344, .286), .90)
        self.dark = material("Deep window reveals", (.028, .026, .023), .98,
                             double_sided=True)
        self.glass = material("Unlit window voids", (.040, .044, .048), .55,
                              double_sided=True)

    # --------------------------------------------------------------- stonework
    def courses(self, f, u0, u1, z0, z1, *, ch=.82, gap=.12, plen=4.0,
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
            u = u0 + .09 + off
            while u < u1 - .14:
                a = max(u, u0 + .09)
                b = min(u + plen, u1 - .09)
                if b - a > .55:
                    tone = (self.stone, self.stone_lt, self.stone,
                            self.stone_dk)[_hash(n + row, 7) % 4]
                    _open_box(m, f, a, b, z, z + ch, -.03, P_COURSE, tone)
                    n += 1
                u += plen + .07

    def quoins(self, f, u0, z0, z1, *, w=.72, ch=.64):
        m = self.m
        z = z0
        k = 0
        while z < z1 - .45:
            _open_box(m, f, u0, u0 + (w if k % 2 == 0 else w * .62), z,
                      z + ch, -.03, P_QUOIN, self.caen)
            z += ch + .09
            k += 1

    def round_window(self, f, u, z, w, h, *, lights=2, sill=True):
        m, lod = self.m, self.lod
        r = w / 2
        rise = r
        spring = z + h - rise
        n = (8, 5, 3)[lod]
        arc = [(r * math.cos(math.pi * i / n),
                spring + rise * math.sin(math.pi * i / n)) for i in range(n + 1)]
        prof = [(-r, z), (r, z), (r, spring)] + arc + [(-r, spring)]
        m.add([f(uu + u, zz, P_GLASS) for uu, zz in prof],
              [tuple(range(len(prof)))], self.dark)
        if lod == 2:
            return
        head = [(u + (r + .17) * math.cos(math.pi * i / n),
                 spring + (rise + .12) * math.sin(math.pi * i / n))
                for i in range(n + 1)]
        for a, b in zip(head, head[1:]):
            m.beam(f(a[0], a[1], P_HOOD), f(b[0], b[1], P_HOOD),
                   max(.14, w * .09), self.caen, depth=.12)
        for s in (-1, 1):
            _open_box(m, f, u + s * r - .10, u + s * r + .10, z, spring,
                      -.03, P_FRAME, self.caen)
        if sill:
            _open_box(m, f, u - r - .18, u + r + .18, z - .22, z + .05,
                      -.03, P_TRIM, self.caen)
        if lights > 1 and lod == 0:
            for i in range(1, lights):
                mu = u + w * (i / lights - .5)
                m.beam(f(mu, z, P_FRAME), f(mu, spring, P_FRAME), .12,
                       self.caen, depth=.09)

    def blind_arcade(self, f, u0, u1, z, h, *, pitch=1.35, r=.48):
        m, lod = self.m, self.lod
        if lod == 2:
            return
        n = max(1, int((u1 - u0) / pitch))
        for i in range(n):
            u = u0 + (i + .5) * (u1 - u0) / n
            arc = [(r * math.cos(math.pi * k / 6),
                    z + h - r + r * math.sin(math.pi * k / 6))
                   for k in range(7)]
            m.add([f(uu + u, zz, P_GLASS) for uu, zz in arc],
                  [tuple(range(len(arc)))], self.dark)
            if lod == 0:
                for a, b in zip(arc, arc[1:]):
                    m.beam(f(u + a[0], a[1], P_FRAME),
                           f(u + b[0], b[1], P_FRAME), .10, self.caen,
                           depth=.08)
            _open_box(m, f, u - r - .05, u - r + .05, z, z + h - r,
                      -.03, P_FRAME, self.caen)
            _open_box(m, f, u + r - .05, u + r + .05, z, z + h - r,
                      -.03, P_FRAME, self.caen)

    def slit(self, f, u, z, h, w=.26):
        m = self.m
        _open_box(m, f, u - w / 2, u + w / 2, z, z + h, -.03, P_GLASS,
                  self.dark)
        if self.lod == 0:
            _open_box(m, f, u - w / 2 - .10, u + w / 2 + .10, z - .10,
                      z + .08, -.03, P_QUOIN, self.caen)
            _open_box(m, f, u - w / 2 - .10, u + w / 2 + .10, z + h - .08,
                      z + h + .10, -.03, P_QUOIN, self.caen)

    def battlement(self, cx, cy, z, length, ux, uy, *, merlon=.95, gap=.74,
                   mh=1.05, coping=.18, outward=0.0):
        m, lod = self.m, self.lod
        if lod == 2:
            return
        vx, vy = -uy, ux
        n = max(1, int((length + gap) / (merlon + gap)))
        span = n * (merlon + gap) - gap
        base = -span / 2 + merlon / 2
        for i in range(n):
            u = base + i * (merlon + gap)
            _obox(m, cx + ux * u + vx * outward, cy + uy * u + vy * outward,
                  z - .06, merlon, .62, mh, ux, uy, self.stone)
            _obox(m, cx + ux * u + vx * outward, cy + uy * u + vy * outward,
                  z + mh - .02, merlon + .20, .80, coping, ux, uy, self.caen)

    def coping_band(self, cx, cy, z, length, ux, uy, width, *, height=.30):
        m, lod = self.m, self.lod
        if lod == 2:
            return
        _obox(m, cx, cy, z, length, width + .22, height, ux, uy, self.trim)

    # ------------------------------------------------------------------- keep
    def keep_wall(self, cx, cy, length, yaw, height, *, windows, inner=False,
                  base=BASE):
        m, lod = self.m, self.lod
        c, s = math.cos(yaw), math.sin(yaw)
        ux, uy = c, s
        vx, vy = -s, c
        half = 1.65
        m.block(cx, cy, base, length if abs(c) > .5 else 3.3,
                3.3 if abs(c) > .5 else length, height - base, self.stone)
        of = face(cx + vx * half, cy + vy * half, 0, vx, vy)
        inf = face(cx - vx * half, cy - vy * half, 0, -vx, -vy)
        skip = [(z - .12, z + h + .12) for _, z, _, h, _ in windows]
        skip += [(13.2, 14.1), (height - 1.5, height - .7), (3.3, 5.05)]
        if lod < 2:
            self.courses(of, -length / 2 + .10, length / 2 - .10, 2.6,
                         height - 1.35, skip_z=skip)
            # inner faces stay plain rubble (read from above through the open top)
            sl = length
            for z in (13.4,):
                _obox(m, cx, cy, z, sl + .20, 3.3 + .34, .48, ux, uy,
                      self.trim)
        for u, z, w, h, lights in windows:
            self.round_window(of, u, z, w, h, lights=lights)
        if inner and lod == 0:
            for u, z, w, h in ((-3.4, 4.5, 1.6, 2.6), (3.4, 4.5, 1.6, 2.6)):
                self.round_window(inf, u, z, w, h, lights=1)
        self.coping_band(cx, cy, height - .22, length - .5, ux, uy, 3.3)
        self.battlement(cx + vx * half, cy + vy * half, height + .12, length,
                        ux, uy, outward=.10)
        if lod < 2:
            _obox(m, cx, cy, height - 1.55, length - .30, 3.3 + .50, .42,
                  ux, uy, self.caen)

    def keep(self):
        m, lod = self.m, self.lod
        self.keep_wall(0, 10.0, 13.6, 0.0, 26.1,
                       windows=((-4.9, 9.6, 2.4, 5.2, 2),
                                (4.9, 9.6, 2.4, 5.2, 2),
                                (0.0, 17.4, 2.7, 4.8, 3)), base=-10.30)
        self.keep_wall(0, -10.0, 13.6, math.pi, 24.7,
                       windows=((-4.9, 9.6, 2.4, 5.2, 2),
                                (4.9, 9.6, 2.4, 5.2, 2),
                                (0.0, 17.4, 2.7, 4.8, 3)), inner=True, base=-10.12)
        self.keep_wall(10.0, 0, 15.8, -math.pi / 2, 25.6,
                       windows=((-4.9, 9.6, 2.4, 5.2, 2),
                                (4.9, 9.6, 2.4, 5.2, 2),
                                (0.0, 17.4, 2.7, 4.8, 3)), inner=True, base=-10.22)
        self.keep_wall(-10.0, 0, 15.8, math.pi / 2, 25.2,
                       windows=((-4.9, 9.6, 2.4, 5.2, 2),
                                (4.9, 9.6, 2.4, 5.2, 2),
                                (0.0, 17.4, 2.7, 4.8, 3)), base=-10.06)
        # Norman blind arcade band low on every outer face
        if lod == 0:
            for cx, cy, yaw in ((0, 11.65, 0), (0, -11.65, math.pi),
                                (11.65, 0, -math.pi / 2),
                                (-11.65, 0, math.pi / 2)):
                vx, vy = -math.sin(yaw), math.cos(yaw)
                self.blind_arcade(face(cx, cy, 0, vx, vy), -6.2, 6.2, 3.4,
                                  1.55)
        # broken internal cross-wall hint at the top, open and jagged
        m.block(0, 0, -3.0, 16.4, 1.1, 15.5, self.stone)
        if lod < 2:
            for u, h in ((-6.4, 2.2), (-3.6, 1.1), (-1.0, 2.6), (2.0, 1.4),
                         (5.0, 2.0), (7.2, .8)):
                _obox(m, u, 0, 12.5, 1.15, 1.35, 1.4 + h, 1, 0, self.stone)
        for sx, sy, top in ((-1, 1, 31.6), (-1, -1, 30.8), (1, 1, 32.2)):
            self.square_turret(sx * 9.1, sy * 10.2, top)
        self.round_turret(9.3, -10.4)
        self.forebuilding_steps(9.3, -10.4)

    def square_turret(self, x, y, top):
        m, lod = self.m, self.lod
        m.block(x, y, BASE - .38, 4.96, 4.96, 2.2 - (BASE - .38), self.stone_dk)
        m.block(x, y, BASE - .24, 4.60, 4.60, top - (BASE - .24), self.stone)
        m.block(x, y, 2.2, 4.84, 4.84, .45, self.caen)
        for z in (13.0, top - 2.4):
            m.block(x, y, z, 4.74, 4.74, .40, self.trim)
        if lod < 2:
            for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                f = face(x + nx * 2.3, y + ny * 2.3, 0, nx, ny)
                for u, z, h in ((-.85, 6.2, 2.4), (.85, 6.2, 2.4),
                                (0.0, 12.0, 2.2)):
                    self.slit(f, u, z, h)
        if lod == 0:
            # pale Caen quoins on the two outward corners of each turret
            for nx, ny in ((1 if x > 0 else -1, 0), (0, 1 if y > 0 else -1)):
                f = face(x + nx * 2.3, y + ny * 2.3, 0, nx, ny)
                self.quoins(f, -2.25, 3.0, 12.85)
                self.quoins(f, -2.25, 13.55, top - 2.95)
        # corbelled battlement crown
        m.block(x, y, top - 2.1, 4.90, 4.90, .42, self.caen)
        m.block(x, y, top - .52, 4.90, 4.90, .34, self.trim)
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ux, uy = (0, 1) if nx else (1, 0)
            self.battlement(x + nx * 2.4, y + ny * 2.4, top, 4.4, ux, uy,
                            outward=0.10, merlon=.80, gap=.62, mh=.90)

    def round_turret(self, x, y):
        m, lod = self.m, self.lod
        r = 3.35
        section(m, x, y, [(BASE - .30, r + .35), (-2.0, r + .30), (0.0, r + .16),
                          (13.0, r), (APEX - 1.45, r - .05)], self.stone, 16)
        for z, rr in ((2.0, r + .28), (13.0, r + .07), (APEX - 1.75, r)):
            section(m, x, y, [(z, rr), (z + .34, rr + .10)], self.caen, 16)
        section(m, x, y, [(APEX - 1.45, r), (APEX - .70, r - .02)],
                self.stone, 16)
        rf = r * math.cos(math.pi / 16)
        if lod < 2:
            for k in range(8):
                a = math.tau * (k + .5) / 8
                f = face(x + math.cos(a) * rf, y + math.sin(a) * rf, 0,
                         math.cos(a), math.sin(a))
                if lod == 0 or k % 2 == 0:
                    self.round_window(f, 0, 16.2, 1.35, 3.5, lights=1)
                    self.round_window(f, 0, 23.2, 1.35, 3.4, lights=1)
                self.slit(f, 0, 6.2, 2.6)
        # roofless crenellated crown; merlons stay under their copings
        if lod < 2:
            n = 14
            for k in range(n):
                a = math.tau * k / n
                ux, uy = -math.sin(a), math.cos(a)
                cx = x + math.cos(a) * (r + .02)
                cy = y + math.sin(a) * (r + .02)
                _obox(m, cx, cy, APEX - .72, .74, .56, .50, ux, uy, self.stone)
                _obox(m, cx, cy, APEX - .24, .90, .70, .24, ux, uy, self.caen)

    def forebuilding_steps(self, x, y):
        m, lod = self.m, self.lod
        ang = -math.pi / 2 + .12
        ux, uy = math.cos(ang), math.sin(ang)
        vx, vy = -uy, ux
        steps = 9
        for i in range(steps):
            z = .15 + i * .52
            rr = 3.45 + i * .24
            _obox(m, x + vx * rr + ux * (i * .07),
                  y + vy * rr + uy * (i * .07), -.60 - i * .05, 2.25, .80,
                  z + 1.15 + i * .05, ux, uy, self.stone)
        for s in (-1, 1):
            cx = x + vx * (3.9 + steps * .11) + ux * s * 1.5
            cy = y + vy * (3.9 + steps * .11) + uy * s * 1.5
            _obox(m, cx, cy, -.60, .55, 3.4, 2.9 + (.4 if s > 0 else 0.0),
                  ux, uy, self.stone)
        f = face(x + math.cos(ang) * (3.35 * math.cos(math.pi / 16)),
                 y + math.sin(ang) * (3.35 * math.cos(math.pi / 16)), 0,
                 math.cos(ang), math.sin(ang))
        self.round_window(f, 0, 5.1, 1.5, 2.7, lights=1)

    # ---------------------------------------------------------------- curtain
    def curtain_shell(self, points):
        """Continuous mitred wall shell, so segment solids never overlap."""
        m = self.m
        n = len(points)
        dirs, ns = [], []
        for i in range(n - 1):
            dx = points[i + 1][0] - points[i][0]
            dy = points[i + 1][1] - points[i][1]
            ln = math.hypot(dx, dy)
            dirs.append((dx / ln, dy / ln))
            ns.append((-dy / ln, dx / ln))
        vn = []
        for i in range(n):
            if i == 0:
                v = ns[0]
            elif i == n - 1:
                v = ns[-1]
            else:
                ax, ay = ns[i - 1]
                bx, by = ns[i]
                sx, sy = ax + bx, ay + by
                ln = math.hypot(sx, sy)
                if ln < 1e-4:
                    v = ns[i]
                else:
                    ux, uy = sx / ln, sy / ln
                    dot = max(.35, ax * ux + ay * uy)
                    scale = min(1.9, 1.0 / dot)
                    v = (ux * scale, uy * scale)
            vn.append(v)
        half, foot, footz, midz = 1.10, 1.32, -15.0, .8
        O, I = [], []
        for (x, y, z), (nx, ny) in zip(points, vn):
            O.append(((x + nx * foot, y + ny * foot, footz),
                      (x + nx * half, y + ny * half, midz),
                      (x + nx * half, y + ny * half, z)))
            I.append(((x - nx * half, y - ny * half, footz),
                      (x - nx * half, y - ny * half, z)))
        for i in range(n - 1):
            ob0, om0, ot0 = O[i]
            ob1, om1, ot1 = O[i + 1]
            ib0, it0 = I[i]
            ib1, it1 = I[i + 1]
            out = ((vn[i][0] + vn[i + 1][0]) / 2,
                   (vn[i][1] + vn[i + 1][1]) / 2)
            _quad(m, ob0, ob1, om1, om0, self.stone, out)
            _quad(m, om0, om1, ot1, ot0, self.stone, out)
            _quad(m, ib0, ib1, it1, it0, self.stone, (-out[0], -out[1]))
            _quad(m, ot0, ot1, it1, it0, self.stone, (0, 0, 1))
            _quad(m, ob0, ob1, ib1, ib0, self.stone, (0, 0, -1))
        for idx, (ob, om, ot) in ((0, O[0]), (n - 1, O[-1])):
            ib, it = I[idx]
            tangent = dirs[0] if idx == 0 else dirs[-1]
            out = (-tangent[0], -tangent[1], 0) if idx == 0 else (tangent[0], tangent[1], 0)
            _poly(m, [ob, om, ot, it, ib], self.stone, out)

    def curtain(self, points):
        self.curtain_shell(points)
        m, lod = self.m, self.lod
        n = len(points)
        for i in range(n - 1):
            x0, y0, z0 = points[i]
            x1, y1, z1 = points[i + 1]
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln < .2:
                continue
            ux, uy = dx / ln, dy / ln
            nx, ny = -uy, ux
            half = 1.10
            if lod == 2:
                continue
            zavg = (z0 + z1) / 2
            count = max(1, int(ln / 12.0))
            slits = [z0 + (z1 - z0) * ((k + .5) / count) - 3.6
                     for k in range(count)]
            skip = [(z - .2, z + 1.85) for z in slits]
            # outer face, anchored at a; u runs backward to b
            of = face(x0 + nx * half, y0 + ny * half, 0, nx, ny)
            self.courses(of, -ln + .14, -.14, 1.2, zavg - .9, skip_z=skip)
            # inner face reversed, anchored at b (segment end)
            inf = face(x1 - nx * half, y1 - ny * half, 0, -nx, -ny)
            self.courses(inf, -ln + .14, -.14, 1.2, zavg - .9)
            self.coping_band((x0 + x1) / 2, (y0 + y1) / 2, zavg - .18, ln,
                             ux, uy, 2 * half)
            self.battlement((x0 + x1) / 2 + nx * 1.02,
                            (y0 + y1) / 2 + ny * 1.02, zavg + .10, ln,
                            ux, uy, outward=.12, merlon=1.05, gap=.85,
                            mh=1.0)
            if lod == 0:
                for k in range(count):
                    t = (k + .5) / count
                    bx = x0 + (x1 - x0) * t + nx * half
                    by = y0 + (y1 - y0) * t + ny * half
                    f = face(bx, by, 0, nx, ny)
                    self.slit(f, 0, slits[k], 1.6)

    def towers(self):
        for x, y, z in ((-78, 48, 11.70), (-73, -39, 7.3),
                        (73, -43, 4.1), (75, -54, 3.3)):
            section(self.m, x, y, [(-14, 2.95), (z - 1.2, 2.65),
                                   (z - .35, 2.55)], self.stone, 10)
            section(self.m, x, y, [(z - .45, 2.72), (z - .05, 2.68)], self.trim, 10)
            if self.lod < 2:
                for k in range(6):
                    a = math.tau * (k + .5) / 6
                    f = face(x + math.cos(a) * 2.75, y + math.sin(a) * 2.75, 0,
                             math.cos(a), math.sin(a))
                    self.slit(f, 0, z - 4.5, 1.5)
                for k in range(8):
                    a = math.tau * k / 8
                    _obox(self.m, x + math.cos(a) * 2.55,
                          y + math.sin(a) * 2.55, z - .10, .62, .48, .72,
                          -math.sin(a), math.cos(a), self.stone)
                    _obox(self.m, x + math.cos(a) * 2.55,
                          y + math.sin(a) * 2.55, z + .60, .78, .62, .18,
                          -math.sin(a), math.cos(a), self.caen)


CURTAIN = [(-73.6, -34, 3), (-76, -16, 4.5), (-76, 1, 6.5),
           (-77, 43, 9), (-79, 49, 10.3), (-74, 50, 9.5), (-57, 54, 9),
           (-24, 61.5, 5.1), (-7, 57, 4.2), (3, 50, 2.8), (24, 30, 1),
           (40, 9, 1.7), (54, -13, 1.5), (68.5, -36, 1.2), (76, -49, 2.0)]
SPUR = [(-73, -34, 3), (-72, -40, 4.2), (-67, -42, 2.8), (-54, -61, 1.6)]


def build(m, lod):
    a = Castle(m, lod)
    a.keep()
    c, s = math.cos(.206), math.sin(.206)
    m.verts[:] = [(GRADE[0] + x * c - y * s, GRADE[1] + x * s + y * c, z)
                  for x, y, z in m.verts]
    a.curtain(CURTAIN)
    a.curtain(SPUR)
    a.towers()


if __name__ == "__main__":
    export("rochester-castle", SIZE, build, grade=GRADE)
