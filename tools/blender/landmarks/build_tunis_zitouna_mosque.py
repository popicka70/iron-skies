"""Al-Zaytuna Mosque (Grand Mosque of Tunis) - mid-1944 (tunisia-1944).

Round 43Q model-only polish.  The placement frame, Grade marker, -7 m plinth,
18 m courtyard/prayer-hall envelope and the 43 m minaret apex (44.697 m with the
jamur finial) are preserved; only the authored stonework inside that frame
changes.  Warm Tunisian limestone with dark ochre-red and green-glazed accents,
the marble-paved sahn framed by horseshoe-arcade riwaqs, hipped terracotta
portico roofs, ribbed domes, and the 1894 square minaret with ablaq quoins,
sebka blind-arcade panels, a crenellated gallery, square domed lantern and the
three-sphere bronze jamur.

Colour-only PBR, no textures; every light stone tone is <= 0.43 linear RGB.
Applied detail sits on a fixed depth ladder so no two same-facing faces share a
plane.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (75.940, 79.678)
GRADE = (-27.41, 35.02)

BASE = -7.0
APEX = 44.697

P_GLASS = 0.050
P_COURSE = 0.100
P_QUOIN = 0.150
P_FRAME = 0.210
P_HOOD = 0.270
P_TRIM = 0.330

OUTER_RING = (
    (-36.95, 34.65), (-37.97, 18.22), (-31.41, 17.66), (-33.45, -39.84),
    (37.70, -37.50), (37.97, -31.09), (33.16, -30.57), (37.97, 28.54),
    (0.33, 35.18), (0.81, 39.00), (-5.60, 39.64), (-6.00, 36.19),
    (-23.02, 39.64), (-31.63, 39.84), (-31.71, 35.41),
)


def _open_box(m, f, u0, u1, z0, z1, p0, p1, mat):
    v = [f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
         f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1)]
    m.add(v, ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
              (3, 0, 4, 7)), mat)


def _obox(m, cx, cy, z0, length, width, height, ux, uy, mat, *, taper=1.0):
    vx, vy = -uy, ux
    hl, hw = length * .5, width * .5
    lo = [(cx - ux * hl - vx * hw, cy - uy * hl - vy * hw, z0),
          (cx + ux * hl - vx * hw, cy + uy * hl - vy * hw, z0),
          (cx + ux * hl + vx * hw, cy + uy * hl + vy * hw, z0),
          (cx - ux * hl + vx * hw, cy - uy * hl + vy * hw, z0)]
    hl2, hw2 = hl * taper, hw * taper
    hi = [(cx - ux * hl2 - vx * hw2, cy - uy * hl2 - vy * hw2, z0 + height),
          (cx + ux * hl2 - vx * hw2, cy + uy * hl2 - vy * hw2, z0 + height),
          (cx + ux * hl2 + vx * hw2, cy + uy * hl2 + vy * hw2, z0 + height),
          (cx - ux * hl2 + vx * hw2, cy - uy * hl2 + vy * hw2, z0 + height)]
    m.prism(lo, hi, mat)


def _quad(m, a, b, c, d, mat, out):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ox, oy, oz = out[0], out[1], (out[2] if len(out) > 2 else 0.0)
    if nx * ox + ny * oy + nz * oz < 0:
        a, b, c, d = a, d, c, b
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


def _horseshoe(r, spring, n=8, flare=.52):
    """Horseshoe arch centreline (left -> apex -> right), drooping ends."""
    a0, a1 = math.pi + flare, -flare
    return [(r * math.cos(a0 + (a1 - a0) * i / n),
             spring + r * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]


def _hash(i, n):
    return ((i * 1103515245 + 12345) >> 9) % n


class Zitouna:
    def __init__(self, mesh, lod):
        self.m = mesh
        self.lod = lod
        self.stone = material("Tunis Medina warm limestone", (.360, .315, .245), .93)
        self.stone_lt = material("Pale Tunisian sandstone", (.410, .365, .295), .91)
        self.stone_dk = material("Weathered limestone course", (.255, .215, .165), .95)
        self.marble = material("Sahn marble paving and dressings", (.400, .382, .350), .85)
        self.tile = material("Tunisian terracotta portico roof", (.300, .105, .060), .88)
        self.green = material("Green-glazed ridge and dome tile", (.100, .200, .120), .62)
        self.ablaq = material("Ablaq dark corner stone", (.180, .150, .110), .93)
        self.dark = material("Recessed arcade and window void", (.025, .022, .020), .98,
                             double_sided=True)
        self.bronze = material("Bronze jamur finial", (.300, .220, .080), .45, .55)
        self.timber = material("Dark cedar doors", (.120, .080, .045), .92)

    # ------------------------------------------------------------------ shell
    def ring_shell(self, ring, z0, z1, half, mat):
        m = self.m
        n = len(ring)
        normals = []
        for i in range(n):
            x0, y0 = ring[(i - 1) % n]
            x1, y1 = ring[i]
            x2, y2 = ring[(i + 1) % n]
            dx1, dy1 = x1 - x0, y1 - y0
            l1 = max(1e-4, math.hypot(dx1, dy1))
            n1 = (dy1 / l1, -dx1 / l1)
            dx2, dy2 = x2 - x1, y2 - y1
            l2 = max(1e-4, math.hypot(dx2, dy2))
            n2 = (dy2 / l2, -dx2 / l2)
            sx, sy = n1[0] + n2[0], n1[1] + n2[1]
            ln = max(1e-4, math.hypot(sx, sy))
            normals.append((sx / ln, sy / ln))
        for i in range(n):
            j = (i + 1) % n
            x0, y0 = ring[i]
            x1, y1 = ring[j]
            nx0, ny0 = normals[i]
            nx1, ny1 = normals[j]
            out = ((nx0 + nx1) / 2, (ny0 + ny1) / 2)
            o0 = (x0 + nx0 * half, y0 + ny0 * half)
            o1 = (x1 + nx1 * half, y1 + ny1 * half)
            i0 = (x0 - nx0 * half, y0 - ny0 * half)
            i1 = (x1 - nx1 * half, y1 - ny1 * half)
            _quad(m, (o0[0], o0[1], z0), (o1[0], o1[1], z0),
                  (o1[0], o1[1], z1), (o0[0], o0[1], z1), mat, out)
            _quad(m, (i0[0], i0[1], z0), (i1[0], i1[1], z0),
                  (i1[0], i1[1], z1), (i0[0], i0[1], z1), mat,
                  (-out[0], -out[1]))
            _quad(m, (o0[0], o0[1], z1), (o1[0], o1[1], z1),
                  (i1[0], i1[1], z1), (i0[0], i0[1], z1), mat, (0, 0, 1))
            _quad(m, (o0[0], o0[1], z0), (o1[0], o1[1], z0),
                  (i1[0], i1[1], z0), (i0[0], i0[1], z0), mat, (0, 0, -1))
        return normals

    def merlons(self, cx, cy, z, length, ux, uy, *, outward=.0, merlon=.72,
                gap=.58, mh=.62):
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
                  z - .05, merlon, .46, mh, ux, uy, self.stone)
            _obox(m, cx + ux * u + vx * outward, cy + uy * u + vy * outward,
                  z + mh - .02, merlon + .16, .60, .14, ux, uy, self.stone_lt)

    def arcade(self, f, u0, u1, z_floor, spring, r, *, bay_pitch=4.6):
        """Horseshoe arcade on a courtyard face: columns, voids and arch rings."""
        m, lod = self.m, self.lod
        p0 = f(0, 0, 0)
        q0 = f(1, 0, 0)
        r0 = f(0, 0, 1)
        tx, ty = q0[0] - p0[0], q0[1] - p0[1]
        tl = max(1e-6, math.hypot(tx, ty))
        tx, ty = tx / tl, ty / tl
        n = max(1, int((u1 - u0) / bay_pitch))
        pitch = (u1 - u0) / n
        for i in range(n + 1):
            u = u0 + i * pitch
            wx, wy = f(u, 0, 0)[0], f(u, 0, 0)[1]
            _obox(m, wx, wy, z_floor - .12, .62, .62, spring - z_floor + .27,
                  tx, ty, self.stone)
            if lod < 2:
                _obox(m, wx, wy, spring + .08, .82, .82, .22, tx, ty,
                      self.stone_lt)
                _obox(m, wx, wy, z_floor - .20, .80, .80, .40, tx, ty,
                      self.stone_lt)
        if lod == 2:
            return
        for i in range(n):
            u = u0 + (i + .5) * pitch
            rr = min(r, pitch * .43)
            pts = _horseshoe(rr, spring, 10 if lod == 0 else 6)
            poly = [(u + a, b) for a, b in pts]
            m.add([f(x, z, P_GLASS) for x, z in poly],
                  [tuple(range(len(poly)))], self.dark)
            for a, b in zip(poly, poly[1:]):
                m.beam(f(a[0], a[1], P_FRAME), f(b[0], b[1], P_FRAME),
                       .26, self.stone_lt, depth=.11)
            for s in (-1, 1):
                _open_box(m, f, u + s * rr * .86 - .09, u + s * rr * .86 + .09,
                          z_floor, spring + .05, -.03, P_FRAME, self.stone)
            if lod == 0:
                m.beam(f(u - rr, spring - .16, P_HOOD),
                       f(u + rr, spring - .16, P_HOOD),
                       .22, self.stone_lt, depth=.09)
                _open_box(m, f, u - .14, u + .14, spring + rr - .10,
                          spring + rr + .26, -.03, P_HOOD, self.stone_lt)

    def hip_roof(self, x, y, w, d, eave, rise, mat):
        m = self.m
        self.m.block(x, y, eave, w, d, rise, mat,
                     top=(max(.2, w * .30), max(.2, d * .72)))
        if self.lod == 0:
            self.m.block(x, y, eave + rise, w * .30, d * .72, .12,
                         self.green)

    # ------------------------------------------------------------- components
    def outer_wall(self):
        normals = self.ring_shell(OUTER_RING, BASE, 9.2, 1.10, self.stone)
        n = len(OUTER_RING)
        # plinth band, cornice, merlons and blind niches
        for i in range(n):
            j = (i + 1) % n
            x0, y0 = OUTER_RING[i]
            x1, y1 = OUTER_RING[j]
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln < .2:
                continue
            ux, uy = dx / ln, dy / ln
            nx, ny = uy, -ux
            # plain parapet: the crenellated gallery belongs to the minaret

    def prayer_hall(self):
        m, lod = self.m, self.lod
        m.block(21.75, -3.5, -2.0, 27.5, 65.0, 11.5, self.stone)
        # flat roof with a simple raised edge
        # west front arcade facing the sahn
        self.arcade(face(8.0, -3.5, 0, -1, 0), -30.0, 24.0, .2, 4.9, 1.7,
                    bay_pitch=4.8)
        if lod == 0:
            # qibla-wall blind arcade
            for k in range(9):
                v = -30.0 + k * 6.6
                f = face(35.5, -3.5, 0, 1, 0)
                pts = _horseshoe(1.45, 6.4, 8)
                poly = [(v + a, b) for a, b in pts]
                m.add([f(x, z, P_GLASS) for x, z in poly],
                      [tuple(range(len(poly)))], self.dark)
                for a, b in zip(poly, poly[1:]):
                    m.beam(f(a[0], a[1], P_FRAME), f(b[0], b[1], P_FRAME),
                           .24, self.stone_lt, depth=.10)
        # raised central nave, hipped tile roof and the two domes
        m.block(21.6, -2.0, 9.0, 26.8, 12.0, 2.6, self.stone)
        self.hip_roof(21.5, -2.0, 28.0, 13.0, 11.3, 2.1, self.tile)
        self.dome(9.5, -2.0, 11.2, 4.5, 5.2, self.green, ribs=True)
        self.dome(31.5, -2.0, 11.2, 4.1, 4.6, self.stone_lt, ribs=True)
        # small courtyard fountain basin
        m.block(-12.0, 1.0, -.35, 7.0, 7.0, .90, self.marble)
        m.block(-12.0, 1.0, .40, 5.2, 5.2, .26, self.green)

    def dome(self, x, y, z, radius, height, mat, *, ribs=False, sides=16):
        m, lod = self.m, self.lod
        section(m, x, y, [(z - .35, radius * 1.02), (z + 1.6, radius * 1.00),
                          (z + 2.2, radius * 1.05)], self.stone, sides)
        if lod < 2:
            n = 8 if lod == 0 else 5
            for k in range(n):
                a = math.tau * k / n
                f = face(x + math.cos(a) * radius,
                         y + math.sin(a) * radius, 0, math.cos(a), math.sin(a))
                _open_box(m, f, -.35, .35, z + .55, z + 1.45, -.03, P_FRAME,
                          self.dark)
        z0 = z + 2.2
        n_lat = (6, 4, 3)[lod]
        prof = [(z0 + height * math.sin(t), max(.10, radius * math.cos(t)))
                for t in (math.pi * .5 * i / n_lat for i in range(n_lat))]
        prof.append((z0 + height, .06))
        section(m, x, y, prof, mat, sides)
        if ribs and lod == 0:
            for k in range(12):
                a = math.tau * k / 12
                for (p0, r0), (p1, r1) in zip(prof[:-2], prof[1:-1]):
                    m.beam((x + (r0 + .06) * math.cos(a),
                            y + (r0 + .06) * math.sin(a), p0),
                           (x + (r1 + .06) * math.cos(a),
                            y + (r1 + .06) * math.sin(a), p1),
                           .10, self.stone_lt, depth=.08)
        self.finial(x, y, z0 + height, .9 if radius > 4 else .7)

    def riwaq(self, x, y, length, width, yaw, eave, *, courtyard_face, face_sign=1):
        m, lod = self.m, self.lod
        c, s = math.cos(yaw), math.sin(yaw)
        ux, uy = c, s
        vx, vy = -s, c
        _obox(m, x, y, -1.0, length, width, eave + 1.0, ux, uy, self.stone)
        _obox(m, x, y, eave - .35, length + .3, width + .3, .42, ux, uy,
              self.stone_dk)
        # hipped terracotta roof
        m.block(x, y, eave, length if abs(c) > .5 else width,
                width if abs(c) > .5 else length, 1.9, self.tile,
                top=((length if abs(c) > .5 else width) * .55,
                     (width if abs(c) > .5 else length) * .82))
        if lod == 0:
            _obox(m, x, y, eave + 1.90,
                  (length if abs(c) > .5 else width) * .55, .18, .12, ux, uy,
                  self.green)
        # courtyard arcade
        if courtyard_face is not None:
            n, r, spring = (length, 1.65, 4.6)
            f = face(x + vx * face_sign * (width / 2 + .04),
                     y + vy * face_sign * (width / 2 + .04), 0,
                     vx * face_sign, vy * face_sign)
            self.arcade(f, -n / 2 + 1.0, n / 2 - 1.0, .2, spring, r,
                        bay_pitch=4.7)

    def minaret(self):
        m, lod = self.m, self.lod
        x, y = -27.41, 35.02
        # base and main shaft
        m.block(x, y, -4.0, 9.4, 9.4, 4.6, self.stone_dk)
        m.block(x, y, .6, 8.6, 8.6, 29.4, self.stone)
        # ablaq corner quoins and ashlar bands
        if lod < 2:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    cx, cy = x + sx * 4.45, y + sy * 4.45
                    for k in range(26):
                        z = 1.2 + k * 1.06
                        if 6.2 < z + .92 and z < 6.85:
                            continue
                        if 28.35 < z + .92 and z < 29.0:
                            continue
                        tone = self.stone_lt if k % 2 == 0 else self.ablaq
                        _obox(m, cx, cy, z, .70, .70, .92, 1, 0, tone)
            for z in (6.3, 28.5):
                _obox(m, x, y, z, 8.95, 8.95, .34, 1, 0, self.stone_lt)
        # sebka diamond blind-arcade panels on all four faces
        if lod == 0:
            for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                f = face(x + nx * 4.30, y + ny * 4.30, 0, nx, ny)
                self.sebka(f, 0, 9.2, 27.0, 7.0)
        # projecting gallery with merlons under coping
        m.block(x, y, 29.8, 9.6, 9.6, .55, self.stone_dk)
        _obox(m, x, y, 30.35, 9.9, 9.9, .40, 1, 0, self.stone_lt)
        for k, (nx, ny) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
            ux, uy = (0, 1) if nx else (1, 0)
            self.merlons(x + nx * 4.80, y + ny * 4.80, 30.75 + k * .045,
                         9.0, ux, uy, outward=.10, merlon=.70, gap=.56,
                         mh=.70)
        # square lantern stage with open arches and a square ribbed dome
        m.block(x, y, 30.75, 6.4, 6.4, 5.6, self.stone)
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            f = face(x + nx * 3.2, y + ny * 3.2, 0, nx, ny)
            for u in (-1.55, 1.55):
                _open_box(m, f, u - .62, u + .62, 32.2, 34.9, -.03, P_GLASS,
                          self.dark)
                if lod < 2:
                    for s in (-1, 1):
                        _open_box(m, f, u + s * .62 - .09, u + s * .62 + .09,
                                  32.2, 34.9, -.03, P_FRAME, self.stone_lt)
        m.block(x, y, 36.35, 7.2, 7.2, .55, self.stone_dk)
        m.block(x, y, 36.9, 5.6, 5.6, 1.0, self.stone)
        # ribbed green dome
        section(m, x, y, [(37.9, 3.0), (38.6, 3.25), (41.4, 1.85),
                          (43.0, .10)], self.green, 12)
        if lod < 2:
            for k in range(8):
                a = math.tau * k / 8
                m.beam((x + 3.05 * math.cos(a), y + 3.05 * math.sin(a), 38.5),
                       (x + .08 * math.cos(a), y + .08 * math.sin(a), 43.0),
                       .12, self.stone_lt, depth=.09)
        # three-sphere bronze jamur; apex exactly 44.697
        m.beam((x, y, 42.90), (x, y, APEX), .20, self.bronze, sides=6)
        for z, r in ((43.15, .32), (43.75, .25), (44.25, .18)):
            section(m, x, y, [(z - r * .7, r * .5), (z, r), (z + r * .7, r * .5)],
                    self.bronze, 10)
        if lod < 2:
            m.beam((x - .38, y, APEX - .35), (x + .38, y, APEX - .35),
                   .09, self.bronze, sides=4)

    def sebka(self, f, u, z0, z1, w):
        """Diamond sebka blind arcade: dark panel, stone lattice, cusped heads."""
        m, lod = self.m, self.lod
        _open_box(m, f, u - w / 2, u + w / 2, z0, z1, -.03, P_GLASS, self.dark)
        n = 4
        step = (z1 - z0) / n
        for i in range(n):
            zc = z0 + step * (i + .5)
            h = step * .46
            _open_box(m, f, u - w / 2, u + w / 2, zc - h, zc + h - .10,
                      P_GLASS + .01, P_COURSE, self.stone_dk)
            for s in (-1, 1):
                for k in range(3):
                    uu = u + s * w * (.17 + .11 * k)
                    m.beam(f(uu, zc - h + .1, P_FRAME),
                           f(uu, zc + h - .1, P_FRAME), .075, self.stone_lt,
                           depth=.06)
            for k in range(3):
                a = (k + .5) / 3
                m.beam(f(u - w / 2 + .12, zc - h + .2 * a, P_FRAME),
                       f(u + w / 2 - .12, zc - h + .2 * a, P_FRAME),
                       .070, self.stone_lt, depth=.06)
        for s in (-1, 1):
            _open_box(m, f, u + s * w / 2 - .10, u + s * w / 2 + .10, z0, z1,
                      -.03, P_FRAME, self.stone_lt)
        _open_box(m, f, u - w / 2, u + w / 2, z1 - .12, z1 + .06, -.03,
                  P_FRAME, self.stone_lt)

    def finial(self, x, y, z, h):
        section(self.m, x, y, [(z - .2, .36), (z + h * .55, .22),
                               (z + h, .05)], self.green, 8)


def build(m, lod):
    a = Zitouna(m, lod)
    # plinth and sunken marble sahn
    m.block(1.0, -1.5, -6.90, 68.0, 72.0, 7.10, a.stone, top=(67.0, 71.0))
    m.block(-12.0, -2.0, -.50, 36.0, 48.0, .85, a.marble)
    a.outer_wall()
    a.prayer_hall()
    # riwaqs framing the sahn
    a.riwaq(-7.0, 29.0, 30.0, 7.6, 0.0, 8.8, courtyard_face=True,
            face_sign=-1)
    a.riwaq(-12.6, -34.0, 40.8, 7.6, 0.0, 9.5, courtyard_face=True,
            face_sign=1)
    a.riwaq(-28.0, -2.0, 54.0, 7.6, math.pi / 2, 8.6, courtyard_face=True,
            face_sign=-1)
    a.minaret()


if __name__ == "__main__":
    export("tunis-zitouna-mosque", SIZE, build, grade=GRADE)
