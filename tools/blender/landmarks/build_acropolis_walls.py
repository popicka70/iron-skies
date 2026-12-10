"""Acropolis Fortification Walls (Kimonian & Themistoclean Circuit), Athens.

Round 43Q model-only polish (spec 0010 R26, greece-1944).  The OSM ring, every
GLO-90 per-vertex cliff height, the -14 m footings, the hollow plateau interior
and the 14 m wall height envelope are preserved exactly; only the authored
stonework inside that shell changes.  Battered limestone ashlar courses with
weathered tone variation, projecting Classical/medieval buttresses, stepped
coping capstones, recessed drainage spouts and a band of embedded Classical
marble column-drum spolia along the north Themistoclean wall.

Colour-only PBR, no textures; every light stone tone is <= 0.43 linear RGB.
Applied detail sits proud of the wall planes so no two same-facing faces share
a plane, and the four separately placed Acropolis temples are untouched.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (361.55, 144.98)

# Simplified 50-vertex perimeter of relation/4423249 in OBB-centred metres,
# with exact local GLO-90 terrain offset dh = h(x,y) - H_ref (H_ref = 152.01 m).
WALL_PTS = [
    (167.89, -38.22, -33.19),
    (169.44, -43.03, -34.62),
    (165.36, -44.33, -33.94),
    (163.82, -39.54, -32.48),
    (146.09, -43.29, -29.06),
    (143.11, -48.15, -29.67),
    (142.24, -44.12, -28.35),
    (135.62, -45.59, -27.15),
    (136.35, -49.01, -28.33),
    (132.56, -46.27, -26.61),
    (115.48, -50.06, -23.67),
    (115.78, -53.47, -24.90),
    (113.38, -50.52, -23.32),
    (103.34, -55.81, -22.89),
    (93.05, -54.99, -21.84),
    (93.72, -58.07, -23.05),
    (77.81, -58.22, -21.98),
    (78.65, -63.14, -23.90),
    (74.89, -58.77, -21.98),
    (25.69, -72.44, -23.74),
    (25.08, -69.23, -22.50),
    (3.07, -72.49, -24.14),
    (-128.91, -41.50, -23.25),
    (-149.63, -41.59, -26.67),
    (-149.54, -30.73, -23.92),
    (-173.71, -37.73, -30.31),
    (-172.65, -21.34, -26.85),
    (-178.09, -22.96, -28.44),
    (-180.78, -13.91, -29.91),
    (-161.84, -6.76, -26.47),
    (-164.20, 7.66, -30.20),
    (-148.39, 11.65, -27.51),
    (-146.39, 19.79, -29.09),
    (-126.68, 28.30, -27.40),
    (-121.29, 37.02, -28.74),
    (-118.73, 33.65, -27.34),
    (-95.90, 43.18, -25.64),
    (-86.87, 49.07, -25.58),
    (-86.10, 58.09, -27.99),
    (-14.96, 72.49, -22.03),
    (-3.35, 63.22, -18.04),
    (37.71, 72.49, -19.29),
    (47.77, 60.78, -16.16),
    (66.60, 50.72, -13.67),
    (92.97, 50.56, -14.28),
    (111.53, 36.57, -14.15),
    (147.64, 34.36, -23.19),
    (150.31, 29.78, -22.77),
    (146.08, 27.33, -20.95),
    (180.65, -32.05, -35.14),
]

WALL_T_TOP = 4.2
WALL_T_BOT = 6.2


def _signed_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i][0], pts[i][1]
        x1, y1 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        a += x0 * y1 - x1 * y0
    return 0.5 * a


def _wall_top_z(x, y, dh):
    """Parapet height above H_ref; exactly the audited GLO-90 envelope."""
    if x < -155.0:
        return dh + 5.5
    if x < -120.0:
        return min(max(dh + 9.5, -13.5), -11.5)
    if y < -20.0:
        return max(dh + 13.5, -9.0)
    return max(dh + 11.5, -10.5)


def _quad(m, a, b, c, d, mat, out):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ox, oy, oz = out[0], out[1], (out[2] if len(out) > 2 else 0.0)
    if nx * ox + ny * oy + nz * oz < 0:
        a, b, c, d = a, d, c, b
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _obox(m, cx, cy, z0, length, width, height, ux, uy, mat):
    vx, vy = -uy, ux
    hl, hw = length * .5, width * .5
    lo = [(cx - ux * hl - vx * hw, cy - uy * hl - vy * hw, z0),
          (cx + ux * hl - vx * hw, cy + uy * hl - vy * hw, z0),
          (cx + ux * hl + vx * hw, cy + uy * hl + vy * hw, z0),
          (cx - ux * hl + vx * hw, cy - uy * hl + vy * hw, z0)]
    m.prism(lo, [(x, y, z0 + height) for x, y, _ in lo], mat)


def _hash(i, n):
    return ((i * 1103515245 + 12345) >> 9) % n


class Acropolis:
    def __init__(self, mesh, lod):
        self.m = mesh
        self.lod = lod
        self.stone = material("Acropolis weathered limestone", (.255, .205, .130), .94)
        self.stone_lt = material("Sunlit limestone course", (.290, .238, .155), .93)
        self.stone_dk = material("Shadowed limestone course", (.205, .165, .103), .95)
        self.capstone = material("Stepped coping capstone", (.320, .262, .168), .91)
        self.buttress = material("Projecting limestone buttress", (.225, .180, .112), .94)
        self.marble = material("Classical marble column-drum spolia", (.400, .382, .352), .88)
        self.marble_lt = material("Weathered marble drum", (.360, .345, .318), .89)
        self.dark = material("Recessed spout and embrasure", (.030, .027, .024), .98,
                             double_sided=True)

    def shell(self, pts, normals):
        m = self.m
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            x0, y0, dh0 = pts[i]
            x1, y1, dh1 = pts[j]
            nx0, ny0 = normals[i]
            nx1, ny1 = normals[j]
            zt0 = _wall_top_z(x0, y0, dh0)
            zt1 = _wall_top_z(x1, y1, dh1)
            zb0, zb1 = dh0 - 14.0, dh1 - 14.0
            lo0 = (x0 + nx0 * 1.4, y0 + ny0 * 1.4, zb0)
            lo1 = (x1 + nx1 * 1.4, y1 + ny1 * 1.4, zb1)
            li1 = (x1 - nx1 * (WALL_T_BOT - 1.4), y1 - ny1 * (WALL_T_BOT - 1.4), zb1)
            li0 = (x0 - nx0 * (WALL_T_BOT - 1.4), y0 - ny0 * (WALL_T_BOT - 1.4), zb0)
            hi0 = (x0, y0, zt0)
            hi1 = (x1, y1, zt1)
            jit = .12 + (i % 5) * .03
            hi_i1 = (x1 - nx1 * WALL_T_TOP, y1 - ny1 * WALL_T_TOP, zt1 - jit)
            hi_i0 = (x0 - nx0 * WALL_T_TOP, y0 - ny0 * WALL_T_TOP, zt0 - jit)
            out = ((nx0 + nx1) / 2, (ny0 + ny1) / 2)
            _quad(m, lo0, lo1, hi1, hi0, self.stone, out)
            _quad(m, li0, li1, hi_i1, hi_i0, self.stone, (-out[0], -out[1]))
            _quad(m, hi0, hi1, hi_i1, hi_i0, self.stone, (0, 0, 1))
            _quad(m, lo0, lo1, li1, li0, self.stone, (0, 0, -1))
            # continuous stepped coping course; tops at the original +0.85
            # envelope so the audited height stays -1.32 m
            co0 = (x0, y0, zt0 + .42)
            co1 = (x1, y1, zt1 + .42)
            cu0 = (x0, y0, zt0 + .85)
            cu1 = (x1, y1, zt1 + .85)
            ci1 = (x1 - nx1 * WALL_T_TOP, y1 - ny1 * WALL_T_TOP, zt1 + .85 - jit)
            ci0 = (x0 - nx0 * WALL_T_TOP, y0 - ny0 * WALL_T_TOP, zt0 + .85 - jit)
            _quad(m, hi0, hi1, co1, co0, self.capstone, out)
            _quad(m, co0, co1, cu1, cu0, self.capstone, out)
            _quad(m, hi_i0, hi_i1, ci1, ci0, self.stone, (-out[0], -out[1]))
            _quad(m, cu0, cu1, ci1, ci0, self.capstone, (0, 0, 1))

    def slab(self, x0, y0, x1, y1, nx, ny, o0a, o0b, o1a, o1b,
             z0, z1, thick, mat):
        """Open-backed plate following the battered wall face exactly."""
        A0 = (x0 + nx * o0a, y0 + ny * o0a, z0)
        A1 = (x1 + nx * o1a, y1 + ny * o1a, z0)
        B1 = (x1 + nx * o1b, y1 + ny * o1b, z1)
        B0 = (x0 + nx * o0b, y0 + ny * o0b, z1)
        C0 = (A0[0] + nx * thick, A0[1] + ny * thick, z0)
        C1 = (A1[0] + nx * thick, A1[1] + ny * thick, z0)
        D1 = (B1[0] + nx * thick, B1[1] + ny * thick, z1)
        D0 = (B0[0] + nx * thick, B0[1] + ny * thick, z1)
        _quad(self.m, C0, C1, D1, D0, mat, (nx, ny, .2))
        _quad(self.m, B0, B1, D1, D0, mat, (nx * .3, ny * .3, 1))
        _quad(self.m, A0, A1, C1, C0, mat, (nx * .3, ny * .3, -1))
        tx, ty = (x1 - x0), (y1 - y0)
        ln = max(1e-6, math.hypot(tx, ty))
        _quad(self.m, A0, C0, D0, B0, mat, (-tx / ln, -ty / ln, 0))
        _quad(self.m, A1, C1, D1, B1, mat, (tx / ln, ty / ln, 0))

    def courses(self, x0, y0, x1, y1, nx, ny, zb0, zb1, zt0, zt1, holes=(), seg=0):
        m, lod = self.m, self.lod
        if lod == 2:
            return
        zlo = max(zb0, zb1) + 1.2 + (seg % 7) * .043
        zhi = min(zt0, zt1) - 1.35
        if zhi <= zlo:
            return
        step = 1.28 if lod == 0 else 2.56
        ch = .62
        rows = int((zhi - zlo) / step)
        ln = max(1e-6, math.hypot(x1 - x0, y1 - y0))
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        inset = .18
        spans = [(inset, ln - inset)]
        for h0, h1 in holes:
            nxt = []
            for a, b in spans:
                if h1 <= a or h0 >= b:
                    nxt.append((a, b))
                    continue
                if a < h0:
                    nxt.append((a, h0))
                if h1 < b:
                    nxt.append((h1, b))
            spans = nxt
        north = (y0 + y1) / 2 > 4.0
        if north and ln >= 9.0:
            return  # the marble spolia band replaces the rubble courses here
        zs0 = (zt0 + zb0) / 2 - 1.05
        zs1 = (zt1 + zb1) / 2 - 1.05
        for row in range(rows):
            z = zlo + row * step
            z2 = z + ch
            if north and not (z2 < min(zs0, zs1) - 2.4 or
                              z > max(zs0, zs1) + 2.0):
                continue
            tone = (self.stone_lt, self.stone, self.stone_dk)[row % 3]
            for a, b in spans:
                if b - a < .35:
                    continue
                fa, fb = a / ln, b / ln
                xa, ya = x0 + (x1 - x0) * fa, y0 + (y1 - y0) * fa
                xb, yb = x0 + (x1 - x0) * fb, y0 + (y1 - y0) * fb
                zta = zt0 + (zt1 - zt0) * fa
                zba = zb0 + (zb1 - zb0) * fa
                ztb = zt0 + (zt1 - zt0) * fb
                zbb = zb0 + (zb1 - zb0) * fb
                ztm = (zt0 + zt1) / 2
                zbm = (zb0 + zb1) / 2
                oaa = 1.4 * (ztm - z) / (ztm - zbm)
                oab = 1.4 * (ztm - z2) / (ztm - zbm)
                oba = oaa
                obb = oab
                self.slab(xa, ya, xb, yb, nx, ny, oaa, oab, oba, obb,
                          z, z2, .14, tone)

    def buttresses(self, x0, y0, x1, y1, nx, ny, zb0, zb1, zt0, zt1, ln, seg):
        cap_off = (seg % 5) * -.045
        m, lod = self.m, self.lod
        mid_y = (y0 + y1) / 2
        mid_x = (x0 + x1) / 2
        if ln < 11.0:
            return
        if not (mid_y < -18.0 or mid_y > 18.0 or mid_x > 130.0):
            return
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        count = max(1, int(ln // 19.0))
        for k in range(count):
            t = (k + .5) / count
            bx = x0 + (x1 - x0) * t
            by = y0 + (y1 - y0) * t
            zt = zt0 + (zt1 - zt0) * t
            zb = zb0 + (zb1 - zb0) * t
            z0 = zb + 1.5
            z1 = zt - 1.25
            if z1 - z0 < 3.0:
                continue
            fo = 1.4 * (zt - (z0 + z1) / 2) / (zt - zb)
            wx, wy = bx + nx * (fo - .30), by + ny * (fo - .30)
            w0, p0 = 2.55, 3.4
            w1, p1 = 1.55, 1.0
            lo = [(wx - ux * w0, wy - uy * w0, z0),
                  (wx + ux * w0, wy + uy * w0, z0),
                  (wx + ux * w0 + nx * p0, wy + uy * w0 + ny * p0, z0),
                  (wx - ux * w0 + nx * p0, wy - uy * w0 + ny * p0, z0)]
            hi = [(wx - ux * w1, wy - uy * w1, z1),
                  (wx + ux * w1, wy + uy * w1, z1),
                  (wx + ux * w1 + nx * p1, wy + uy * w1 + ny * p1, z1),
                  (wx - ux * w1 + nx * p1, wy - uy * w1 + ny * p1, z1)]
            m.prism(lo, hi, self.buttress)
            if lod == 0:
                _obox(m, wx + nx * (p1 + .42), wy + ny * (p1 + .42), z1 - .12 + cap_off,
                      w1 * 2.2, .95, .55, ux, uy, self.capstone)
                _obox(m, wx + nx * (p1 + .18), wy + ny * (p1 + .18), z1 + .31 + cap_off,
                      w1 * 1.45, .72, .38, ux, uy, self.stone_lt)

    def coping(self, x0, y0, x1, y1, nx, ny, zt0, zt1, seg=0):
        m, lod = self.m, self.lod
        if lod == 2:
            return
        dz = (seg % 7) * .043
        z0, z1 = zt0 - .34 - dz, zt1 - .34 - dz
        a = (x0 + nx * .06, y0 + ny * .06, z0)
        b = (x1 + nx * .06, y1 + ny * .06, z1)
        m.beam(a, b, .58, self.capstone, depth=.44)
        if lod == 0:
            a2 = (x0 - nx * 1.2, y0 - ny * 1.2, z0 + .10)
            b2 = (x1 - nx * 1.2, y1 - ny * 1.2, z1 + .10)
            m.beam(a2, b2, .34, self.stone_dk, depth=.26)

    def spouts(self, x0, y0, x1, y1, nx, ny, zt0, zt1, zb0, zb1, ln):
        m = self.m
        if self.lod != 0 or ln < 12.0:
            return
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        count = max(1, int(ln // 14.0))
        for k in range(count):
            t = (k + .5) / count
            bx = x0 + (x1 - x0) * t
            by = y0 + (y1 - y0) * t
            zt = zt0 + (zt1 - zt0) * t
            zb = zb0 + (zb1 - zb0) * t
            z = zt - 2.3
            o = 1.4 * (zt - z) / (zt - zb)
            px, py = bx + nx * o, by + ny * o
            o2 = 1.4 * (zt - (z + .58)) / (zt - zb)
            xa, ya = px - ux * .42, py - uy * .42
            xb, yb = px + ux * .42, py + uy * .42
            self.slab(xa, ya, xb, yb, nx, ny, o, o2, o, o2,
                      z, z + .58, .22, self.dark)
            self.slab(xa, ya, xb, yb, nx, ny, o2, o2, o2, o2,
                      z + .58, z + .74, .30, self.stone_lt)

    def spolia(self, x0, y0, x1, y1, nx, ny, zt0, zt1, zb0, zb1, ln):
        m, lod = self.m, self.lod
        if lod == 2 or ln < 9.0 or (y0 + y1) / 2 < 4.0:
            return
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        count = max(1, int(ln // 2.0))
        for k in range(count):
            t = (k + .5) / count
            bx = x0 + (x1 - x0) * t
            by = y0 + (y1 - y0) * t
            zt = zt0 + (zt1 - zt0) * t
            zb = zb0 + (zb1 - zb0) * t
            z = (zt + zb) / 2 - 1.0
            o = 1.4 * (zt - z) / (zt - zb)
            px, py = bx + nx * (o - .06), by + ny * (o - .06)
            tone = self.marble_lt if k % 3 == 0 else self.marble
            zz = z + (k % 4) * .035
            section(m, px, py, [(zz, .33), (zz + .56 + (k % 3) * .03, .33)],
                    tone, 8, k * .3)
        # (no stone backing band: the drums themselves read as the spolia course)


def build(m, lod):
    a = Acropolis(m, lod)
    pts = list(WALL_PTS)
    if _signed_area(pts) < 0:
        pts.reverse()
    if lod == 2:
        pts = pts[::2]
    n = len(pts)
    normals = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        dx1, dy1 = p_curr[0] - p_prev[0], p_curr[1] - p_prev[1]
        l1 = max(1e-4, math.hypot(dx1, dy1))
        n1x, n1y = dy1 / l1, -dx1 / l1
        dx2, dy2 = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
        l2 = max(1e-4, math.hypot(dx2, dy2))
        n2x, n2y = dy2 / l2, -dx2 / l2
        nx, ny = n1x + n2x, n1y + n2y
        ln = max(1e-4, math.hypot(nx, ny))
        normals.append((nx / ln, ny / ln))

    a.shell(pts, normals)

    for i in range(n):
        j = (i + 1) % n
        x0, y0, dh0 = pts[i]
        x1, y1, dh1 = pts[j]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < .2:
            continue
        nx, ny = -dy / ln, dx / ln
        zt0 = _wall_top_z(x0, y0, dh0)
        zt1 = _wall_top_z(x1, y1, dh1)
        zb0, zb1 = dh0 - 14.0, dh1 - 14.0
        mid_y = (y0 + y1) / 2
        mid_x = (x0 + x1) / 2
        holes = []
        if ln >= 11.0 and (mid_y < -18.0 or mid_y > 18.0 or mid_x > 130.0):
            count = max(1, int(ln // 19.0))
            for k in range(count):
                t = (k + .5) / count
                c = t * ln
                holes.append((c - 3.05, c + 3.05))
        a.courses(x0, y0, x1, y1, nx, ny, zb0, zb1, zt0, zt1, holes, i)
        a.buttresses(x0, y0, x1, y1, nx, ny, zb0, zb1, zt0, zt1, ln, i)
        a.coping(x0, y0, x1, y1, nx, ny, zt0, zt1, i)
        a.spouts(x0, y0, x1, y1, nx, ny, zt0, zt1, zb0, zb1, ln)
        a.spolia(x0, y0, x1, y1, nx, ny, zt0, zt1, zb0, zb1, ln)


if __name__ == "__main__":
    export("acropolis-walls", SIZE, build)
