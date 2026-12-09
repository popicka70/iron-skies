"""Bojnice Castle crowning its travertine knoll, 1944 state (spec 0010).

way/117683843 in the pinned Slovakia extract: the irregular castle
compound outline, a ~107 x 86 m oriented envelope bearing 179.3 deg.
Count Jan Ferenc Palffy's romantic rebuild of 1888-1910 turned the
medieval fortress into an imitation of the Loire chateaux (Wikipedia,
Bojnice Castle); that neo-Gothic/neo-Renaissance silhouette is the 1944
state -- the fire that destroyed the towers broke out on 9 May 1950 and
the towers were rebuilt to the same design by autumn 1951, so the
modelled intact form is also the 1944 form.

Checked photographs (docs/art/landmark-references.md): warm cream
travertine masonry with darker dressings, crenellated and machicolated
parapets, slender round towers with steep conical copper roofs, corbelled
bartizans, steep Loire roofs with dormers and tall chimneys, and a
courtyard loggia with a pointed two-tier arcade.  No published tower
heights were found, so the silhouette heights (curtain 11 m, wing eaves
14-18 m, main tower spire apex 46 m, keep_m in the toml) are read off the
photographs and the 107 x 86 m footprint.

Showcase pass: the palace ranges stand on the outer ring itself (the
curtain only closes the gaps between them), every wall rises from a
battered ashlar plinth, and the whole compound sits on a stepped,
stratified travertine crag that steps down to the sampled terrain.

Ground: model z = 0 is the terrain at GRADE (5, -24).  _DEM is the
installed 30 m height stack (tools/mapgen HeightSource,
hungary-slovakia-1944) sampled on a 10 m grid in this frame relative to
the grade; the courtyard plateau sits at +2.2 m (above the highest ground
inside the ring), the rock top at most +1.5 m, and every crag foot,
plinth and stair is buried >= 2.5 m below the sampled ground, so nothing
floats.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import (convex_hull, dedupe, offset_ring, simplify,
                                  smooth_loop)
from czech_masonry import rotated
from gothic import face
from landmark_mesh import export, material

SIZE = (107.2, 86.2)         # the ring's oriented envelope (model_placement)
GRADE = (5, -24)             # placement contact, inside the SW range
BASE = -14.0                 # footings, always below the sampled ground
COURT = 2.2                  # courtyard plateau
CURTAIN = 11.0               # crenellated curtain-wall walkway
ROCK_TOP = 1.5               # highest travertine ledge

# way/117683843 in the ring's oriented-envelope frame (origin = envelope
# centre, +X along the long edge at bearing 179.3 deg, +Y = bearing
# 89.3 deg), metres, rounded; clockwise.  (8.5, -41.94) is a collinear
# split on the west edge where the SW range meets the curtain.
RING = [[-38.5, -39.4], [-39.4, -37.6], [-40.1, -36.1], [-41.6, -33.1],
        [-34.3, -29.7], [-30.9, -28.1], [-38.8, -0.1], [-45.3, -1.0],
        [-49.3, -1.5], [-53.6, 4.9], [-48.6, 11.0], [-44.8, 10.0],
        [-42.9, 11.1], [-14.4, 40.6], [-5.7, 43.1], [-4.9, 40.2],
        [24.4, 35.2], [34.2, 26.6], [35.1, 25.9], [42.4, 36.9],
        [53.6, 31.8], [50.4, 19.2], [50.6, 11.9], [50.8, 8.6],
        [53.1, -1.3], [53.6, -14.1], [49.1, -18.5], [47.9, -17.9],
        [44.7, -24.1], [39.3, -30.1], [34.0, -36.2], [33.4, -38.8],
        [31.8, -41.0], [29.5, -42.2], [26.6, -42.2], [24.5, -41.3],
        [8.5, -41.94], [-20.5, -43.1], [-27.6, -37.4], [-37.1, -42.2]]

# Sampled ground minus the grade (324.1 m MSL), x = -110..110 by 10 m
# (columns), y = -100..100 by 10 m (rows).
_DEM_X0, _DEM_Y0, _DEM_STEP = -110.0, -100.0, 10.0
_DEM = (
    (-2.2, -3.2, -4.3, -5.3, -5.8, -5.6, -5.3, -5.1, -5.1, -5.1, -5.1, -5.1, -5.1, -5.4, -6.4, -7.4, -8.2, -8.6, -8.9, -9.4, -10.0, -10.7, -11.5),
    (-3.5, -4.4, -5.3, -6.1, -6.5, -6.1, -5.7, -5.3, -5.0, -4.7, -4.5, -4.5, -4.5, -4.9, -6.2, -7.5, -8.6, -9.2, -9.7, -10.3, -10.7, -11.2, -11.6),
    (-4.8, -5.7, -6.3, -6.9, -7.2, -6.6, -6.1, -5.5, -4.9, -4.3, -3.8, -3.8, -3.8, -4.3, -6.0, -7.6, -9.0, -9.8, -10.6, -11.2, -11.4, -11.6, -11.8),
    (-6.1, -6.9, -7.3, -7.7, -7.8, -7.2, -6.5, -5.8, -4.8, -3.9, -3.2, -3.2, -3.1, -3.7, -5.7, -7.7, -9.4, -10.4, -11.4, -12.1, -12.1, -12.1, -12.0),
    (-7.0, -7.7, -8.1, -8.4, -8.5, -7.8, -7.2, -6.4, -5.2, -4.0, -3.0, -2.4, -1.9, -2.0, -3.8, -5.5, -7.3, -8.9, -10.6, -11.8, -11.8, -11.8, -11.6),
    (-7.7, -8.4, -8.7, -9.1, -9.2, -8.5, -7.8, -7.0, -5.6, -4.1, -2.8, -1.7, -0.7, -0.3, -1.8, -3.3, -5.1, -7.4, -9.7, -11.4, -11.4, -11.4, -11.2),
    (-8.4, -9.1, -9.4, -9.7, -9.8, -9.2, -8.5, -7.6, -6.0, -4.3, -2.7, -1.1, 0.6, 1.5, 0.2, -1.2, -2.9, -5.9, -8.9, -11.1, -11.1, -11.1, -10.9),
    (-9.4, -10.0, -10.3, -10.7, -10.7, -9.9, -9.0, -7.9, -6.1, -4.2, -2.4, -0.9, 0.7, 1.6, 0.2, -1.1, -2.8, -5.6, -8.3, -10.5, -10.7, -10.9, -10.9),
    (-10.4, -11.0, -11.3, -11.7, -11.7, -10.6, -9.6, -8.3, -6.2, -4.1, -2.1, -0.7, 0.8, 1.6, 0.3, -1.1, -2.7, -5.2, -7.8, -9.9, -10.3, -10.8, -10.9),
    (-11.4, -12.0, -12.3, -12.7, -12.7, -11.4, -10.1, -8.6, -6.3, -3.9, -1.8, -0.5, 0.8, 1.6, 0.3, -1.1, -2.6, -4.9, -7.3, -9.3, -9.9, -10.6, -10.9),
    (-12.7, -13.2, -13.6, -13.9, -13.9, -12.4, -10.9, -9.1, -6.3, -3.5, -1.1, -0.4, 0.2, 0.3, -1.1, -2.6, -4.2, -6.2, -8.2, -9.9, -10.5, -11.0, -11.3),
    (-14.1, -14.6, -14.9, -15.3, -15.2, -13.5, -11.8, -9.7, -6.3, -2.9, -0.2, -0.4, -0.6, -1.0, -2.6, -4.1, -5.7, -7.4, -9.1, -10.5, -11.0, -11.4, -11.6),
    (-15.5, -15.9, -16.2, -16.6, -16.5, -14.6, -12.6, -10.3, -6.4, -2.4, 0.6, -0.3, -1.2, -2.3, -4.0, -5.7, -7.3, -8.7, -10.0, -11.2, -11.6, -11.9, -12.0),
    (-15.8, -16.2, -16.7, -17.2, -17.4, -15.8, -14.2, -12.3, -8.8, -5.3, -2.6, -3.4, -4.3, -5.2, -6.7, -8.2, -9.6, -10.9, -12.1, -13.2, -13.4, -13.7, -13.7),
    (-15.7, -16.2, -17.0, -17.7, -18.1, -17.0, -15.8, -14.4, -11.5, -8.6, -6.2, -6.8, -7.4, -8.1, -9.4, -10.7, -11.9, -13.1, -14.2, -15.2, -15.3, -15.4, -15.4),
    (-15.6, -16.2, -17.2, -18.2, -18.9, -18.2, -17.5, -16.5, -14.1, -11.8, -9.8, -10.2, -10.6, -11.1, -12.1, -13.2, -14.2, -15.3, -16.3, -17.2, -17.2, -17.2, -17.0),
    (-15.4, -16.2, -17.1, -18.0, -18.8, -18.4, -18.0, -17.5, -15.8, -14.2, -12.9, -13.0, -13.2, -13.4, -14.4, -15.3, -16.2, -17.1, -18.0, -18.8, -18.6, -18.4, -18.0),
    (-15.2, -16.2, -17.0, -17.8, -18.5, -18.4, -18.4, -18.3, -17.4, -16.6, -15.8, -15.8, -15.7, -15.7, -16.6, -17.4, -18.2, -19.0, -19.8, -20.4, -20.0, -19.6, -19.1),
    (-15.0, -16.2, -16.9, -17.5, -18.2, -18.5, -18.8, -19.0, -18.9, -18.9, -18.8, -18.5, -18.2, -18.1, -18.8, -19.5, -20.2, -20.8, -21.5, -22.1, -21.4, -20.8, -20.1),
    (-15.2, -16.4, -17.0, -17.6, -18.2, -18.7, -19.2, -19.7, -19.8, -19.9, -20.0, -19.7, -19.3, -19.1, -19.8, -20.5, -21.2, -21.8, -22.5, -23.1, -22.7, -22.3, -21.8),
    (-15.5, -16.7, -17.2, -17.7, -18.2, -18.9, -19.7, -20.4, -20.6, -20.8, -21.0, -20.7, -20.4, -20.1, -20.8, -21.5, -22.1, -22.8, -23.5, -24.1, -23.9, -23.7, -23.5),
)


def terrain_z(x, y):
    """Bilinear sample of the baked ground grid, clamped at its edges."""
    fx = min(max((x - _DEM_X0) / _DEM_STEP, 0.0), 22.0)
    fy = min(max((y - _DEM_Y0) / _DEM_STEP, 0.0), 20.0)
    ix, iy = min(int(fx), 21), min(int(fy), 19)
    tx, ty = fx - ix, fy - iy
    r0, r1 = _DEM[iy], _DEM[iy + 1]
    b0 = r0[ix] * (1 - tx) + r0[ix + 1] * tx
    b1 = r1[ix] * (1 - tx) + r1[ix + 1] * tx
    return b0 * (1 - ty) + b1 * ty


def _hash(i):
    return (math.sin(i * 12.9898 + 78.233) * 43758.5453) % 1.0


# ---------------------------------------------------------------- primitives

def _newell(pts):
    nx = ny = nz = 0.0
    for i, (x1, y1, z1) in enumerate(pts):
        x2, y2, z2 = pts[(i + 1) % len(pts)]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return nx, ny, nz


def poly(m, pts, mat, want=None):
    """One polygon; reversed when its normal disagrees with `want`."""
    pts = list(pts)
    if want is not None:
        n = _newell(pts)
        if n[0] * want[0] + n[1] * want[1] + n[2] * want[2] < 0:
            pts.reverse()
    m.add(pts, [tuple(range(len(pts)))], mat)


def fdir(f, du, dv, dp):
    a, b = f(0, 0, 0), f(du, dv, dp)
    return (b[0] - a[0], b[1] - a[1], b[2] - a[2])


def fbox(m, f, u0, u1, z0, z1, p0, p1, mat, sides="fblrt"):
    """Face-local box; `sides` picks front/back/left/right/top/(d)own."""
    c = f
    if "f" in sides:
        poly(m, [c(u0, z0, p1), c(u1, z0, p1), c(u1, z1, p1), c(u0, z1, p1)],
             mat, fdir(f, 0, 0, 1))
    if "b" in sides:
        poly(m, [c(u0, z0, p0), c(u1, z0, p0), c(u1, z1, p0), c(u0, z1, p0)],
             mat, fdir(f, 0, 0, -1))
    if "l" in sides:
        poly(m, [c(u0, z0, p0), c(u0, z0, p1), c(u0, z1, p1), c(u0, z1, p0)],
             mat, fdir(f, -1, 0, 0))
    if "r" in sides:
        poly(m, [c(u1, z0, p0), c(u1, z0, p1), c(u1, z1, p1), c(u1, z1, p0)],
             mat, fdir(f, 1, 0, 0))
    if "t" in sides:
        poly(m, [c(u0, z1, p0), c(u1, z1, p0), c(u1, z1, p1), c(u0, z1, p1)],
             mat, fdir(f, 0, 1, 0))
    if "d" in sides:
        poly(m, [c(u0, z0, p0), c(u1, z0, p0), c(u1, z0, p1), c(u0, z0, p1)],
             mat, fdir(f, 0, -1, 0))


def lathe(m, x, y, prof, mats, sides, phase=0.0, cap=None):
    """Surface of revolution through (z, r) points; one material per band.
    Profiles run bottom-to-top on the outside so normals face outward."""
    rings = [[(x + r * math.cos(phase + math.tau * i / sides),
               y + r * math.sin(phase + math.tau * i / sides), z)
              for i in range(sides)] for z, r in prof]
    for k in range(len(prof) - 1):
        mat = mats[k] if isinstance(mats, (list, tuple)) else mats
        if mat is None:
            continue
        faces = [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i)
                 for i in range(sides)]
        m.add(rings[k] + rings[k + 1], faces, mat)
    if cap is not None:
        poly(m, rings[-1], cap, (0, 0, 1))


def arch_outline(w, h, n=2, rise=None):
    """Pointed (two-centred) arch opening, CCW from the bottom-left corner."""
    r = w / 2
    rise = min(.80 * w, h * .62) if rise is None else rise
    spring = h - rise
    big = (r * r + rise * rise) / (2 * r)
    cx = r - big
    top = math.atan2(rise, -cx)
    right = [(cx + big * math.cos(top * i / n), spring + big * math.sin(top * i / n))
             for i in range(n)]
    return ([(-r, 0.0), (r, 0.0)] + right + [(0.0, h)]
            + [(-u, v) for u, v in reversed(right)])


def subdivide(ring, step):
    out = []
    for i, p in enumerate(ring):
        q = ring[(i + 1) % len(ring)]
        n = max(1, math.ceil(math.dist(p, q) / step))
        out.extend((p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n)
                   for k in range(n))
    return out


def signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring))) / 2


# ---------------------------------------------------------------- kit

class Kit:
    def __init__(self, mesh, lod):
        self.m, self.lod = mesh, lod
        self.wall = material("Bojnice cream-ochre travertine ashlar", (.60, .53, .40), .90)
        self.trim = material("Bojnice carved sandstone dressings", (.42, .34, .22), .86)
        self.plinth = material("Bojnice weathered ashlar plinth", (.29, .26, .21), .95)
        self.rock = material("Bojnice travertine crag ledges", (.36, .33, .27), .97)
        self.strata = material("Bojnice travertine crag strata", (.21, .19, .16), .98)
        self.dark = material("Bojnice deep reveals", (.06, .06, .08), .98, double_sided=True)
        self.copper = material("Bojnice verdigris copper", (.14, .29, .23), .62, .15,
                               double_sided=True)
        self.slate = material("Bojnice dark Loire slate", (.085, .095, .105), .78, .05,
                              double_sided=True)
        self.gold = material("Bojnice gilded finials", (.62, .42, .12), .40, .55)
        self.court = material("Bojnice courtyard gravel", (.40, .36, .29), .96)
        self.timber = material("Bojnice bridge timber", (.17, .11, .065), .90)
        self.iron = material("Bojnice wrought iron", (.05, .05, .055), .55, .60)
        self.solids = []         # (kind, data) footprints for merlon culling

    # ---- occupancy (skip hidden curtain detail inside solid masses)
    def occupy_rect(self, ox, oy, yaw, x0, x1, y0, y1):
        self.solids.append(("rect", (ox, oy, math.cos(yaw), math.sin(yaw), x0, x1, y0, y1)))

    def occupy_disc(self, x, y, r):
        self.solids.append(("disc", (x, y, r)))

    def occupied(self, x, y, margin=0.0):
        for kind, d in self.solids:
            if kind == "disc":
                if math.hypot(x - d[0], y - d[1]) < d[2] + margin:
                    return True
            else:
                ox, oy, co, si, x0, x1, y0, y1 = d
                lx = (x - ox) * co + (y - oy) * si
                ly = -(x - ox) * si + (y - oy) * co
                if x0 - margin <= lx <= x1 + margin and y0 - margin <= ly <= y1 + margin:
                    return True
        return False

    # ---- ornaments
    def finial(self, x, y, z, h=2.2, r=.26):
        if self.lod == 2:
            return
        if self.lod == 1:
            lathe(self.m, x, y, [(z - .3, r * .5), (z + h, .02)], self.gold, 4)
            return
        lathe(self.m, x, y, [(z - .35, r * .55), (z + h * .30, r * .42),
                             (z + h * .36, r), (z + h * .52, r), (z + h * .58, r * .3),
                             (z + h, .02)], self.gold, 6)

    def window(self, f, u, z, w, h, *, deep=True, mullion=True, transom=False,
               jw=None, depth=None, rise=None):
        """Pointed window: dark pane sunk inside a projecting stone surround
        whose inner reveal reads as a deep recess."""
        m, lod = self.m, self.lod
        if lod == 2:
            return
        inner = [(u + a, z + b) for a, b in arch_outline(w, h, rise=rise)]
        if lod == 1:
            poly(m, [f(a, b, .07) for a, b in inner], self.dark, fdir(f, 0, 0, 1))
            return
        jw = (.22 if w < 2 else .34) if jw is None else jw
        d = (.26 if deep else .14) if depth is None else depth
        orise = None if rise is None else rise + jw
        outer = [(u + a, z - .16 + b)
                 for a, b in arch_outline(w + 2 * jw, h + jw + .16, rise=orise)]
        n = len(inner)
        out_n = fdir(f, 0, 0, 1)
        for i in range(n):
            j = (i + 1) % n
            poly(m, [f(*outer[i], d), f(*outer[j], d), f(*inner[j], d), f(*inner[i], d)],
                 self.trim, out_n)
        if deep:
            cu = sum(p[0] for p in inner) / n
            cz = sum(p[1] for p in inner) / n
            for i in range(n):
                j = (i + 1) % n
                mu, mz = (inner[i][0] + inner[j][0]) / 2, (inner[i][1] + inner[j][1]) / 2
                poly(m, [f(*inner[i], d), f(*inner[j], d), f(*inner[j], .05),
                         f(*inner[i], .05)], self.trim, fdir(f, cu - mu, cz - mz, 0))
        poly(m, [f(a, b, .05) for a, b in inner], self.dark, out_n)
        if mullion and w >= 1.1:
            spring = inner[2][1]
            fbox(m, f, u - .07, u + .07, z, spring + (h - (spring - z)) * .35,
                 .05, d - .04, self.trim, "flrt")
        if transom:
            tz = z + (inner[2][1] - z) * .58
            fbox(m, f, u - w / 2, u + w / 2, tz, tz + .14, .05, d - .04, self.trim, "fdt")

    def hip_roof(self, cx, cy, yaw, length, width, eave, ridge, mat, *,
                 cresting=None, finials=True):
        """Steep hipped Loire roof in a local frame rotated by yaw (deg)."""
        m, lod = self.m, self.lod
        start = len(m.verts)
        hl, hw = length / 2, width / 2
        hips = min(hw, hl * .46)
        lo = [(-hl, -hw, eave), (hl, -hw, eave), (hl, hw, eave), (-hl, hw, eave)]
        ra, rb = (-hl + hips, 0, ridge), (hl - hips, 0, ridge)
        poly(m, [lo[0], lo[1], rb, ra], mat, (0, -1, 1))
        poly(m, [lo[1], lo[2], rb], mat, (1, 0, 1))
        poly(m, [lo[2], lo[3], ra, rb], mat, (0, 1, 1))
        poly(m, [lo[3], lo[0], ra], mat, (-1, 0, 1))
        if lod < 2 and hl - hips > .5:
            m.beam((ra[0] - .2, 0, ridge + .05), (rb[0] + .2, 0, ridge + .05), .26,
                   cresting or self.trim, depth=.34 if lod == 0 else .26)
        rotated(m, start, cx, cy, yaw)
        if finials and lod < 2:
            co, si = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
            for px in (ra[0], rb[0]):
                self.finial(cx + px * co, cy + px * si, ridge + .1, 2.0, .22)
        return hips

    def dormer(self, f, u, eave, slope, mat, roof_mat, *, w=2.0, tall=False):
        """Wall dormer standing on the wall plane, cutting the eave cornice."""
        m, lod = self.m, self.lod
        if lod == 2:
            return
        a = w / 2
        zb = eave - (1.4 if tall else .9)
        zt = eave + (2.6 if tall else 1.7)
        zp = zt + a * (1.5 if tall else 1.15)
        front = .45
        dd = max(1.2, (zp + .4 - eave) / slope - .2)
        poly(m, [f(u - a, zb, front), f(u + a, zb, front), f(u + a, zt, front),
                 f(u, zp, front), f(u - a, zt, front)], mat, fdir(f, 0, 0, 1))
        for s in (-1, 1):
            poly(m, [f(u + s * a, zb, front), f(u + s * a, zb, -dd),
                     f(u + s * a, zt, -dd), f(u + s * a, zt, front)], mat, fdir(f, s, 0, 0))
            poly(m, [f(u + s * (a + .2), zt - .14, front + .22), f(u, zp + .08, front + .22),
                     f(u, zp + .08, -dd), f(u + s * (a + .2), zt - .14, -dd)],
                 roof_mat, fdir(f, s * (zp - zt), a, 0))
        poly(m, [f(u - a, zb, 0), f(u + a, zb, 0), f(u + a, zb, front),
                 f(u - a, zb, front)], mat, fdir(f, 0, -1, 0))
        pw = a - .32
        poly(m, [f(u - pw, zb + .45, front + .05), f(u + pw, zb + .45, front + .05),
                 f(u + pw, zt - .2, front + .05), f(u - pw, zt - .2, front + .05)],
             self.dark, fdir(f, 0, 0, 1))
        if lod == 0:
            fbox(m, f, u - .06, u + .06, zb + .45, zt - .2, front + .05, front + .14,
                 self.trim, "f")
            mz = (zb + zt) / 2 + .3
            fbox(m, f, u - pw, u + pw, mz, mz + .12, front + .05, front + .14,
                 self.trim, "f")
            px, py, pz = f(u, zp, front - .1)
            if tall:
                self.finial(px, py, pz, 1.6, .18)
            else:
                lathe(m, px, py, [(pz - .1, .16), (pz + .9, .02)], self.trim, 4)

    def chimney(self, x, y, z0, top):
        m = self.m
        m.block(x, y, z0, .95, 1.7, top - z0, self.wall)
        if self.lod < 2:
            m.block(x, y, top - .55, 1.25, 2.0, .3, self.trim)
            m.block(x, y, top - .25, .7, 1.35, .55, self.trim)

    def corbel(self, f, u, z0, z1, depth, width=.46):
        """Tapered machicolation corbel on face f (back buried in the wall)."""
        a = width / 2
        m = self.m
        pts = {(s, t): f(u + s * a, (z0, z1)[t], (.18, depth)[t]) for s in (-1, 1) for t in (0, 1)}
        back = {(s, t): f(u + s * a, (z0, z1)[t], -.25) for s in (-1, 1) for t in (0, 1)}
        poly(m, [pts[-1, 0], pts[1, 0], pts[1, 1], pts[-1, 1]], self.trim,
             fdir(f, 0, -(depth - .18), z1 - z0))
        poly(m, [back[-1, 0], back[1, 0], pts[1, 0], pts[-1, 0]], self.trim, fdir(f, 0, -1, 0))
        for s in (-1, 1):
            poly(m, [back[s, 0], pts[s, 0], pts[s, 1], back[s, 1]], self.trim,
                 fdir(f, s, 0, 0))

    def merlon(self, f, u, z, w=1.15, h=1.25, p0=-.55, p1=0.0, mat=None):
        fbox(self.m, f, u - w / 2, u + w / 2, z, z + h, p0, p1, mat or self.wall, "fblrt")

    def ring_corbels(self, x, y, r, z0, z1, depth, count, phase=0.0):
        for i in range(count):
            a = phase + math.tau * (i + .5) / count
            f = face(x + r * math.cos(a), y + r * math.sin(a), 0, math.cos(a), math.sin(a))
            self.corbel(f, 0, z0, z1, depth, width=min(.55, r * 2.4 / count))

    def ring_merlons(self, x, y, r, z, count, thick=.5, h=1.15, phase=0.0):
        w = math.tau * r / count * .5
        for i in range(count):
            a = phase + math.tau * i / count
            f = face(x + r * math.cos(a), y + r * math.sin(a), 0, math.cos(a), math.sin(a))
            self.merlon(f, 0, z, w, h, -thick, 0.0)

    def profile_extrude(self, f, u0, u1, prof, mat):
        """Extrude a (p, z) profile polygon along u; the p=0 back is buried."""
        m = self.m
        poly(m, [f(u0, z, p) for p, z in prof], mat, fdir(f, -1, 0, 0))
        poly(m, [f(u1, z, p) for p, z in prof], mat, fdir(f, 1, 0, 0))
        cp = sum(p for p, _ in prof) / len(prof)
        cz = sum(z for _, z in prof) / len(prof)
        for i, (pa, za) in enumerate(prof):
            pb, zb = prof[(i + 1) % len(prof)]
            if pa < .02 and pb < .02:
                continue
            nz, np_ = pa - pb, zb - za          # perpendicular to the edge
            if nz * ((za + zb) / 2 - cz) + np_ * ((pa + pb) / 2 - cp) < 0:
                nz, np_ = -nz, -np_
            poly(m, [f(u0, za, pa), f(u1, za, pa), f(u1, zb, pb), f(u0, zb, pb)],
                 mat, fdir(f, 0, nz, np_))


# ---------------------------------------------------------------- towers

def round_tower(k, x, y, r, shaft_top, cone_top, *, windows=(), corbels=True,
                bartizans=0, gallery_windows=True):
    """Slender round tower: battered plinth, machicolated chamber, bellcast
    verdigris cone and gilded finial."""
    m, lod = k.m, k.lod
    sides = (16, 10, 7)[lod]
    mc = shaft_top - 2.2
    top = shaft_top + 1.0
    if lod == 2:
        lathe(m, x, y, [(BASE, r + 1.2), (3.0, r + .45), (shaft_top, r + .1),
                        (top, r + .6)], [k.plinth, k.wall, k.wall], sides)
        lathe(m, x, y, [(top, r + 1.0), (cone_top, .05)], k.copper, sides)
        return
    lathe(m, x, y, [(BASE, r + 1.25), (3.0, r + .45), (3.0, r + .7), (3.6, r + .7),
                    (3.6, r), (mc, r), (mc + 1.1, r + .62), (top, r + .62),
                    (top + .35, r + .85)],
          [k.plinth, k.trim, k.trim, k.trim, k.wall, k.trim, k.wall, k.trim], sides)
    lathe(m, x, y, [(top + .35, r + 1.05), (top + 1.0, r + .62),
                    (cone_top, .04)], k.copper, sides)
    k.finial(x, y, cone_top - .15, 2.4, .28)
    k.occupy_disc(x, y, r + .5)
    if lod == 0:
        if corbels:
            k.ring_corbels(x, y, r, mc - .9, mc + 1.25, .62, sides)
        lathe(m, x, y, [(mc + 2.0, r + .62), (mc + 2.4, r + .74)], k.trim, sides)
    for ang, z in windows:
        a = math.radians(ang)
        f = face(x + r * .98 * math.cos(a), y + r * .98 * math.sin(a), 0,
                 math.cos(a), math.sin(a))
        k.window(f, 0, z, .8, 2.1, mullion=False)
    if gallery_windows:
        for ang in (windows[0][0] - 40, windows[0][0] + 40) if windows else ():
            a = math.radians(ang)
            f = face(x + (r + .6) * math.cos(a), y + (r + .6) * math.sin(a), 0,
                     math.cos(a), math.sin(a))
            k.window(f, 0, mc + 1.45, .55, 1.15, mullion=False, deep=False, depth=.1)
    for i in range(bartizans):
        a = math.tau * i / bartizans + math.pi / 4
        bartizan(k, x + (r + .3) * math.cos(a), y + (r + .3) * math.sin(a),
                 mc - 2.6, top + 2.0)


def bartizan(k, x, y, z0, z1, r=1.05):
    """Corbelled bartizan with a slim witch-hat spire."""
    m, lod = k.m, k.lod
    if lod == 2:
        return
    sides = (8, 6)[lod]
    lathe(m, x, y, [(z0, .12), (z0 + 1.0, r * .62), (z0 + 2.0, r), (z1, r),
                    (z1 + .3, r + .16)], [k.trim, k.trim, k.wall, k.trim], sides)
    lathe(m, x, y, [(z1 + .3, r + .3), (z1 + .8, r + .05), (z1 + 5.0, .03)],
          k.copper, sides)
    k.finial(x, y, z1 + 4.9, 1.3, .16)


def keep(k, x, y):
    """Main tower: battered drum, string courses, machicolated crenellated
    gallery with four corbelled bartizans, recessed upper drum, verdigris
    spire with an open lantern stage and a gilded spike (apex 46 m)."""
    m, lod = k.m, k.lod
    sides = (20, 12, 8)[lod]
    k.occupy_disc(x, y, 6.6)
    if lod == 2:
        lathe(m, x, y, [(BASE, 7.4), (3.0, 6.6), (28.0, 6.2), (30.4, 7.1),
                        (35.2, 5.4)], [k.plinth, k.wall, k.wall, k.wall], sides)
        lathe(m, x, y, [(35.2, 6.0), (46.0, .05)], k.copper, sides)
        return
    lathe(m, x, y, [(BASE, 7.5), (3.0, 6.75), (3.0, 7.0), (3.6, 7.0), (3.6, 6.4),
                    (17.2, 6.3), (17.2, 6.56), (17.65, 6.56), (17.65, 6.25),
                    (27.0, 6.15), (28.5, 7.2), (30.3, 7.2), (30.3, 6.62),
                    (29.6, 6.62), (29.6, 5.25), (35.0, 5.25), (35.0, 5.5),
                    (35.5, 5.75)],
          [k.plinth, k.trim, k.trim, k.trim, k.wall, k.trim, k.trim, k.trim,
           k.wall, k.trim, k.wall, k.trim, k.wall, k.plinth, k.wall, k.trim,
           k.trim], sides)
    lathe(m, x, y, [(35.5, 6.05), (36.6, 5.15), (41.4, 1.55)], k.copper, sides)
    lathe(m, x, y, [(41.4, 1.25), (43.0, 1.25)], k.dark, (8, 6)[lod])
    lathe(m, x, y, [(43.0, 1.6), (43.4, 1.6)], k.trim, (8, 6)[lod])
    lathe(m, x, y, [(43.4, 1.55), (46.0, .04)], k.copper, (8, 6)[lod])
    k.finial(x, y, 45.9, 2.6, .32)
    if lod == 0:
        k.ring_corbels(x, y, 6.15, 26.3, 28.65, 1.05, sides)
        for i in range(8):
            a = math.tau * (i + .5) / 8
            lathe(m, x + 1.32 * math.cos(a), y + 1.32 * math.sin(a),
                  [(41.4, .14), (43.0, .14)], k.trim, 4)
    k.ring_merlons(x, y, 7.2, 30.3, sides, thick=.55, h=1.2, phase=math.pi / sides)
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        f = face(x + 6.27 * math.cos(a), y + 6.27 * math.sin(a), 0, math.cos(a), math.sin(a))
        k.window(f, 0, 20.5, 1.1, 2.9)
        f2 = face(x + 5.22 * math.cos(a), y + 5.22 * math.sin(a), 0, math.cos(a), math.sin(a))
        k.window(f2, 0, 31.0, 1.0, 2.6, mullion=False)
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        bartizan(k, x + 7.0 * math.cos(a), y + 7.0 * math.sin(a), 26.6, 33.4, 1.25)


# ---------------------------------------------------------------- curtain & rock

def curtain(k, ring, skip):
    """Battered, machicolated and crenellated curtain on the open ring edges."""
    m, lod = k.m, k.lod
    C = CURTAIN
    if lod == 2:
        prof = [(.9, BASE), (.0, 3.0), (.0, C + .45), (-2.4, C + .45), (-2.4, COURT - .4)]
        mats = [k.plinth, k.wall, k.wall, k.wall]
    else:
        prof = [(1.0, BASE), (.3, 3.0), (.55, 3.0), (.55, 3.5), (.0, 3.5), (.0, C - 1.6),
                (.8, C - 1.0), (.8, C + .45), (.2, C + .45), (.2, C), (-2.4, C),
                (-2.4, COURT - .4)]
        mats = [k.plinth, k.trim, k.trim, k.trim, k.wall, k.trim, k.wall, k.trim,
                k.wall, k.plinth, k.wall]
    loops = [offset_ring(ring, off) for off, _ in prof]
    n = len(ring)
    for i in range(n):
        if skip[i]:
            continue
        j = (i + 1) % n
        for b in range(len(prof) - 1):
            zl, zh = prof[b][1], prof[b + 1][1]
            pl, ql = loops[b][i], loops[b][j]
            ph, qh = loops[b + 1][i], loops[b + 1][j]
            m.add([(ql[0], ql[1], zl), (pl[0], pl[1], zl), (ph[0], ph[1], zh),
                   (qh[0], qh[1], zh)], [(0, 1, 2, 3)], mats[b])
        # close the section where the run meets a range
        ex, ey = ring[j][0] - ring[i][0], ring[j][1] - ring[i][1]
        for v, end, sgn in ((i, skip[i - 1], -1), (j, skip[j], 1)):
            if end:
                poly(m, [(loops[b][v][0], loops[b][v][1], prof[b][1])
                         for b in range(len(prof))], k.wall, (sgn * ex, sgn * ey, 0))
        if lod == 2:
            continue
        length = math.hypot(ex, ey)
        tx, ty = ex / length, ey / length
        nx, ny = -ty, tx
        f = face(ring[i][0], ring[i][1], 0, nx, ny)
        fu = lambda u, v, p: f(-u, v, p)   # u along +t (face() runs u left)
        count = max(1, round(length / 2.6))
        for c in range(count):
            s = (c + .5) * length / count
            if s < .7 or s > length - .7:
                continue
            px, py = ring[i][0] + tx * s, ring[i][1] + ty * s
            if k.occupied(px, py, .4):
                continue
            k.merlon(fu, s, C + .45, min(1.25, length / count * .5), 1.25, .2, .8)
        if lod == 0:
            cc = max(1, round(length / 1.45))
            for c in range(cc):
                s = (c + .5) * length / cc
                px, py = ring[i][0] + tx * s, ring[i][1] + ty * s
                if s < .4 or s > length - .4 or k.occupied(px, py, .3):
                    continue
                k.corbel(fu, s, C - 2.9, C - .95, .78)
            if length > 11:
                nb = max(1, int(length // 9))
                for c in range(nb):
                    s = (c + .5) * length / nb
                    px, py = ring[i][0] + tx * s, ring[i][1] + ty * s
                    if k.occupied(px, py, 2.0):
                        continue
                    k.profile_extrude(fu, s - .75, s + .75,
                                      [(0, BASE), (2.1, BASE), (2.1, -.6), (1.2, 1.0),
                                       (1.2, 5.8), (.25, 7.3), (0, 7.3)], k.plinth)
    # courtyard plateau inside the curtain's inner face
    inner = smooth_loop(offset_ring(ring, -2.4), 2, .5)
    poly(m, [(x, y, COURT) for x, y in inner], k.court, (0, 0, 1))


def rock(k, ring, gates):
    """Stepped, stratified travertine crag from the wall foot to the ground."""
    m, lod = k.m, k.lod
    base = subdivide(ring, (4.5, 8.0, 99.0)[lod])
    smooth = smooth_loop(base, 4, .5)
    unit = offset_ring(smooth, 1.0)
    normals = []
    for (sx, sy), (ux, uy) in zip(smooth, unit):
        nx, ny = ux - sx, uy - sy
        ln = math.hypot(nx, ny)
        s = min(ln, 1.5) / ln
        normals.append((nx * s, ny * s))
    plan = ((.1, 0.0), (.6, .16), (.7, .22), (.9, .40), (1.0, .48), (1.1, .68),
            (1.2, .76), (1.4, 1.0))
    zfrac = (0.0, None, .30, .36, .62, .68, .86, 1.0)
    keep_k = ((0, 1, 2, 3, 4, 5, 6, 7), (0, 1, 2, 4, 6, 7), (0, 1, 4, 7))[lod]
    loops = [[] for _ in keep_k]
    for i, ((x, y), (nx, ny)) in enumerate(zip(base, normals)):
        ground = terrain_z(x, y)
        zt = min(ROCK_TOP, ground + 8.0)
        for gx, gy, gr in gates:
            if math.hypot(x - gx, y - gy) < gr:
                zt = min(zt, ground + .4)
        drop0 = zt - (ground - 2.5)
        d = min(14.0, max(3.0, 1.0 + .85 * drop0))
        offs, zs = [], []
        for kk in range(8):
            a, b = plan[kk]
            off = a + b * d
            if 2 <= kk <= 6:
                off += (_hash(i * 7 + kk) - .5) * 1.1
            if offs:
                off = max(off, offs[-1] + .3)
            offs.append(off)
        zb = terrain_z(x + nx * offs[-1], y + ny * offs[-1]) - 2.5
        zb = min(zb, zt - 1.0)
        for kk in range(8):
            if kk == 0:
                z = zt
            elif kk == 1:
                z = zt - .25 - _hash(i * 3 + 1) * .3
            else:
                z = zt - zfrac[kk] * (zt - zb)
                if 2 <= kk <= 6:
                    z += (_hash(i * 13 + kk) - .5) * 1.3
                z = min(z, zs[-1] - .1)
            zs.append(z)
        for slot, kk in enumerate(keep_k):
            loops[slot].append((x + nx * offs[kk], y + ny * offs[kk], zs[kk]))
    mats = [k.rock if keep_k[s + 1] in (1, 3, 5, 7) else k.strata
            for s in range(len(keep_k) - 1)]
    if lod == 2:
        mats = [k.rock] * (len(keep_k) - 1)
    n = len(base)
    for s in range(len(keep_k) - 1):
        inner, outer = loops[s], loops[s + 1]
        faces, verts = [], []
        for i in range(n):
            j = (i + 1) % n
            b = len(verts)
            verts.extend([outer[j], outer[i], inner[i], inner[j]])
            faces.append((b, b + 1, b + 2, b + 3))
        m.add(verts, faces, mats[s])
    if lod == 0:
        foot = loops[-2]
        for i in range(0, n, 3):
            x, y, z = foot[i]
            g = terrain_z(x, y)
            if z - g < 1.2:
                continue
            size = 1.3 + _hash(i * 3.1) * 1.6
            start = len(m.verts)
            m.block(0, 0, g - .8, size, size * (.7 + _hash(i * 5.3) * .5),
                    .8 + size * .65, k.strata if i % 2 else k.rock,
                    top=(size * .45, size * .4))
            rotated(m, start, x + (_hash(i) - .5) * 2, y + (_hash(i + 9) - .5) * 2,
                    _hash(i * 1.7) * 180)
    if lod == 2:
        return
    # dry-moat revetment: a coped retaining wall on the counterscarp of the
    # deep north and east sides, on the ring's convex hull so it never
    # folds into the bastion notches
    hull = convex_hull([tuple(p) for p in ring])[::-1]
    edge = subdivide(offset_ring(hull, 19.0), (5.0, 9.0)[lod])
    for i in range(len(edge)):
        a, b = edge[i], edge[(i + 1) % len(edge)]
        if terrain_z(*a) > -7.0 or terrain_z(*b) > -7.0:
            continue
        za, zb = terrain_z(a[0], a[1]) + 1.1, terrain_z(b[0], b[1]) + 1.1
        ex, ey = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(ex, ey)
        if ln < .5:
            continue
        ox, oy = -ey / ln * .45, ex / ln * .45
        outline = [(a[0] - ox, a[1] - oy), (b[0] - ox, b[1] - oy),
                   (b[0] + ox, b[1] + oy), (a[0] + ox, a[1] + oy)]
        tops = [za, zb, zb, za]
        if signed_area(outline) < 0:
            outline.reverse()
            tops.reverse()
        low = min(za, zb) - 3.6
        m.prism([(x, y, low) for x, y in outline],
                [(x, y, z) for (x, y), z in zip(outline, tops)], k.plinth)
        if lod == 0:
            m.beam((a[0], a[1], za + .1), (b[0], b[1], zb + .1), 1.15, k.trim, depth=.22)


# ---------------------------------------------------------------- ranges

def edge_frame(a, b, ext_a, ext_b, push):
    ex, ey = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(ex, ey)
    tx, ty = ex / ln, ey / ln
    nx, ny = -ty, tx
    mid = (ln + ext_b - ext_a) / 2
    ox, oy = a[0] + tx * mid + nx * push, a[1] + ty * mid + ny * push
    return ox, oy, math.degrees(math.atan2(ty, tx)), ln + ext_a + ext_b


# name, A, B, depth, eave, rise, ext_a, ext_b, push, oriels (u), floor offset
WINGS = (
    ("nw", (-30.9, -28.1), (-38.8, -0.1), 11.0, 15.4, 9.8, 1.5, 1.5, .3, (-5.0,), 0.0),
    ("ne", (-42.9, 11.1), (-14.4, 40.6), 12.5, 16.6, 11.2, 1.5, -.6, .3, (-9.0, 8.0), .3),
    ("e", (-4.9, 40.2), (24.4, 35.2), 10.5, 15.0, 9.4, -2.4, 1.5, .3, (3.0,), .6),
    ("s", (50.8, 8.6), (53.6, -14.1), 10.0, 14.2, 8.8, 1.2, 1.0, 1.4, (), .9),
    ("sw", (8.5, -41.94), (-20.5, -43.1), 11.0, 15.8, 9.8, .6, 1.5, .3, (-7.0,), 1.2),
)


def wing_frames():
    out = []
    for name, a, b, depth, eave, rise, ea, eb, push, oriels, off in WINGS:
        ox, oy, yaw, length = edge_frame(a, b, ea, eb, push)
        out.append((name, ox, oy, yaw, length, depth, eave, rise, oriels, off))
    return out


def wing(k, ox, oy, yaw, length, depth, eave, rise, oriels, off):
    """One palace range standing on the ring: local +y is the outer face."""
    m, lod = k.m, k.lod
    start = len(m.verts)
    hl = length / 2
    yc = -depth / 2
    m.block(0, yc, BASE, length + 2.5, depth + 2.5, 3.0 - BASE, k.plinth,
            top=(length + .9, depth + .9))
    m.block(0, yc, 2.8, length, depth, eave - 2.8, k.wall)
    if lod < 2:
        m.block(0, yc, 3.0, length + 1.2, depth + 1.2, .8, k.trim)
        m.block(0, yc, eave - .6, length + .75, depth + .75, .6, k.trim)
        for z in (7.6 + off, 11.9 + off):
            if z < eave - 1.5:
                m.block(0, yc, z, length + .38, depth + .38, .32, k.trim)
    rows = [z + off for z in (4.4, 8.7, 12.9)]
    ext = face(0, 0, 0, 0, 1)
    yard = face(0, -depth, 0, 0, -1)
    bays = max(2, round((length - 4) / 4.4))
    if lod < 2:
        for bi in range(bays):
            u = (length - 4.5) * ((bi + .5) / bays - .5)
            for z in rows:
                h = min(2.6, eave - 1.15 - z)
                if h < 1.6:
                    continue
                if not any(abs(-u - ou) < 2.2 for ou in oriels) or z < 7.0:
                    k.window(ext, u, z, 1.35, h, transom=lod == 0)
                k.window(yard, u, z, 1.25, h, deep=False, mullion=False)
    if lod == 0:
        # alternating long-and-short quoins on the two outer corners
        for sx in (-1, 1):
            z, c = 3.9, 0
            while z + .85 < eave - .7:
                along, across = (1.1, .65) if c % 2 == 0 else (.65, 1.1)
                m.block(sx * (hl + .06 - along / 2), (.12 - across) / 2, z,
                        along + .12, across + .12, .85, k.trim)
                z += .95
                c += 1
    # oriels: hexagonal bays on corbels with small spires
    for ou in oriels:
        if lod == 2:
            break
        z0, z1 = 7.0 + off, min(eave - .4, 13.4 + off)
        lathe(m, ou, 0, [(z0, .25), (z0 + 1.6, 1.55), (z1, 1.55), (z1 + .35, 1.75)],
              [k.trim, k.wall, k.trim], 6, math.pi / 3)
        lathe(m, ou, 0, [(z1 + .35, 1.85), (z1 + 4.4, .04)], k.copper, 6, math.pi / 3)
        for ang in (30, 90, 150):
            a = math.radians(ang)
            fo = face(ou + 1.34 * math.cos(a), 1.34 * math.sin(a), 0, math.cos(a), math.sin(a))
            k.window(fo, 0, z0 + 2.3, .8, min(2.6, z1 - z0 - 3.0), mullion=False, deep=False)
    rw = depth + 1.1
    slope = rise / (rw / 2)
    k.hip_roof(0, yc, 0, length + 1.1, rw, eave, eave + rise, k.slate,
               cresting=k.copper, finials=False)
    if lod < 2:
        nd = max(1, int(length // 8.5))
        for d in range(nd):
            u = (length - 9) * ((d + .5) / nd - .5)
            k.dormer(ext, u, eave, slope, k.wall, k.copper, tall=(d % 2 == 0))
            if lod == 0:
                k.dormer(yard, u, eave, slope, k.wall, k.copper)
        hips = min(rw / 2, (length + 1.1) / 2 * .46)
        span = (length + 1.1) / 2 - hips
        for cx in (-span * .6, span * .55):
            k.chimney(cx, yc + 1.1, eave + rise - slope * 1.1 - .8, eave + rise + 2.4)
    rotated(m, start, ox, oy, yaw)
    if lod < 2:
        hips = min(rw / 2, (length + 1.1) / 2 * .46)
        co, si = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        for px in (-(length + 1.1) / 2 + hips, (length + 1.1) / 2 - hips):
            k.finial(ox + px * co - yc * si, oy + px * si + yc * co, eave + rise + .1,
                     2.0, .22)
    k.occupy_rect(ox, oy, math.radians(yaw), -hl - .3, hl + .3, -depth - .3, 1.4)


def main_block(k):
    """Gothic palace in the middle of the compound, with the loggia."""
    m, lod = k.m, k.lod
    x0, x1, y0, y1 = -2.0, 18.0, 5.0, 19.0
    cx, cy, L, W = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    eave, ridge = 18.4, 29.6
    m.block(cx, cy, BASE, L, W, eave - BASE, k.wall)
    k.occupy_rect(cx, cy, 0, -L / 2, L / 2, -W / 2, W / 2)
    if lod < 2:
        m.block(cx, cy, COURT - .5, L + .5, W + .5, 1.9, k.plinth)
        m.block(cx, cy, eave - .65, L + .8, W + .8, .65, k.trim)
        for z in (8.1, 13.85):
            m.block(cx, cy, z, L + .4, W + .4, .34, k.trim)
    rw = W + 1.2
    slope = (ridge - eave) / (rw / 2)
    k.hip_roof(cx, cy, 0, L + 1.2, rw, eave, ridge, k.copper, cresting=k.gold)
    faces = {"w": (face(x0, cy, 0, -1, 0), W, 3), "n": (face(cx, y1, 0, 0, 1), L, 4),
             "e": (face(x1, cy, 0, 1, 0), W, 3)}
    for key, (f, span, bays) in faces.items():
        for bi in range(bays):
            u = (span - 4) * ((bi + .5) / bays - .5)
            k.window(f, u, 4.4, 1.4, 2.7)
            k.window(f, u, 9.4, 1.75, 3.7, transom=True)
            k.window(f, u, 14.75, 1.4, 2.35)
        if lod == 0:
            for bi in range(bays + 1):
                u = (span - 4) * (bi / bays - .5)
                k.profile_extrude(f, u - .45, u + .45,
                                  [(0, COURT - .4), (1.3, COURT - .4), (1.3, 6.5),
                                   (.8, 8.0), (.8, 13.0), (.3, 14.4), (0, 14.4)],
                                  k.trim)
    if lod < 2:
        ns = face(cx, y1, 0, 0, 1)
        ss = face(cx, y0, 0, 0, -1)
        for u in (-5.0, 5.0):
            k.dormer(ns, u, eave, slope, k.wall, k.copper, w=2.2, tall=True)
            k.dormer(ss, u, eave, slope, k.wall, k.copper, w=2.2, tall=True)
        for xx in (cx - 4.0, cx + 4.5):
            k.chimney(xx, cy - 1.3, ridge - slope * 1.3 - .8, ridge + 2.8)
    loggia(k)


def loggia(k):
    """Two-tier pointed arcade against the palace's courtyard face."""
    m, lod = k.m, k.lod
    xa, xb, yf, yb = -.9, 16.9, -.6, 5.0
    eave = 12.8
    cx = (xa + xb) / 2
    for ex in (xa + .4, xb - .4):
        m.block(ex, (yf + yb) / 2, COURT - .5, .8, yb - yf, eave - (COURT - .5), k.wall)
    if lod < 2:
        m.block(cx, (yf + yb) / 2, 12.3, xb - xa + .4, yb - yf + .4, .5, k.trim)
        m.block(cx, (yf + yb) / 2 + .2, 7.4, xb - xa - 1.6, yb - yf - .4, .6, k.trim)
        poly(m, [(xa + .8, yb - .08, COURT), (xb - .8, yb - .08, COURT),
                 (xb - .8, yb - .08, 12.3), (xa + .8, yb - .08, 12.3)], k.dark, (0, -1, 0))
    else:
        m.block(cx, (yf + yb) / 2, COURT - .5, xb - xa, yb - yf, eave - COURT + .5, k.wall)
    k.hip_roof(cx, 1.95, 0, xb - xa + .8, 6.9, eave, 18.2, k.copper, cresting=k.gold)
    if lod == 2:
        return
    f = face(cx, yf, 0, 0, -1)
    fu = lambda u, v, p: f(-u, v, p)
    span = xb - xa - 1.6
    bays, hp = 5, .36
    pitch = span / bays
    for z0, zs, za, ztop, zent in ((COURT, 5.3, 6.9, 7.4, 8.0),
                                   (8.0, 10.4, 11.9, 12.3, 12.8)):
        fbox(m, fu, -span / 2 - .45, span / 2 + .45, ztop, zent, -.1, .66, k.trim, "flrtd")
        for i in range(bays + 1):
            u = -span / 2 + pitch * i
            fbox(m, fu, u - hp, u + hp, z0, zs, -.1, .5, k.trim, "flr")
            if lod == 0:
                fbox(m, fu, u - hp - .1, u + hp + .1, zs - .3, zs, -.1, .6, k.trim, "flrd")
        r = pitch / 2 - hp
        for i in range(bays):
            uc = -span / 2 + pitch * (i + .5)
            ua, ub = uc - pitch / 2, uc + pitch / 2
            nseg = 3 if lod == 0 else 2
            arc = arch_outline(2 * r, za - zs, n=nseg, rise=za - zs)
            right = arc[2:3 + nseg]                         # spring .. apex
            curve = [(uc - u, zs + v) for u, v in right] + \
                    [(uc + u, zs + v) for u, v in reversed(right[:-1])]
            front = [(ua, zs)] + curve + [(ub, zs), (ub, ztop), (ua, ztop)]
            poly(m, [fu(u, v, .5) for u, v in front], k.trim, fdir(fu, 0, 0, 1))
            for (ua_, va), (ub_, vb) in zip(curve, curve[1:]):
                mu, mv = (ua_ + ub_) / 2, (va + vb) / 2
                poly(m, [fu(ua_, va, .5), fu(ub_, vb, .5), fu(ub_, vb, -.1),
                         fu(ua_, va, -.1)], k.trim, fdir(fu, uc - mu, zs - mv, 0))
            if z0 > COURT:
                fbox(m, fu, ua + hp, ub - hp, z0, z0 + 1.0, .05, .42, k.trim, "fbt")
    for ex in (xa + .4, xb - .4):
        lathe(m, ex, yf, [(COURT - .3, .55), (eave, .55), (eave, .74), (eave + .5, .74),
                          (eave + .5, .52), (eave + 4.6, .03)],
              [k.trim, k.trim, k.trim, k.trim, k.trim], 8, math.pi / 8)


# ---------------------------------------------------------------- chapel

def chapel(k):
    """Castle chapel dividing the upper and lower courts: buttressed nave,
    polygonal apse and a slender copper fleche with an open lantern."""
    m, lod = k.m, k.lod
    x0, x1, y0, y1 = -28.5, -7.0, -4.0, 3.0
    cx, cy, L, W = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    eave, ridge = 12.4, 20.4
    m.block(cx, cy, BASE, L, W, eave - BASE, k.wall)
    k.occupy_rect(cx, cy, 0, -L / 2, L / 2 + 3.6, -W / 2, W / 2)
    sides = (8, 8, 6)[lod]
    lathe(m, x1, cy, [(COURT - .5, 3.6), (eave - .5, 3.6), (eave, 3.85)],
          [k.wall, k.trim], sides, math.pi / 8)
    lathe(m, x1, cy, [(eave, 3.95), (eave + .5, 3.6), (eave + 6.2, .05)], k.slate,
          sides, math.pi / 8)
    if lod < 2:
        m.block(cx, cy, COURT - .5, L + .5, W + .5, 1.8, k.plinth)
        m.block(cx, cy, eave - .55, L + .7, W + .7, .55, k.trim)
    k.hip_roof(cx - .4, cy, 0, L + .3, W + 1.1, eave, ridge, k.slate, cresting=k.gold,
               finials=False)
    fx = cx - 1.5
    if lod < 2:
        lathe(m, fx, cy, [(ridge - 1.2, 1.0), (ridge + 1.6, 1.0), (ridge + 1.9, 1.2)],
              [k.copper, k.trim], 8, math.pi / 8)
        lathe(m, fx, cy, [(ridge + 1.9, .85), (ridge + 3.6, .85)], k.dark, 8, math.pi / 8)
    lathe(m, fx, cy, [(ridge + 3.6, 1.15), (ridge + 4.1, .95), (ridge + 11.5, .03)],
          k.copper, (8, 8, 6)[lod], math.pi / 8)
    k.finial(fx, cy, ridge + 11.4, 1.8, .2)
    south = face(cx, y0, 0, 0, -1)
    north = face(cx, y1, 0, 0, 1)
    bays = 4
    for bi in range(bays):
        u = (L - 5) * ((bi + .5) / bays - .5)
        k.window(south, u, 4.6, 1.5, 5.4, transom=True)
        k.window(north, u, 4.6, 1.5, 5.4, transom=True)
    if lod == 0:
        for bi in range(bays + 1):
            u = (L - 5) * (bi / bays - .5)
            for f in (south, north):
                k.profile_extrude(f, u - .4, u + .4,
                                  [(0, COURT - .4), (1.2, COURT - .4), (1.2, 6.0),
                                   (.7, 7.5), (.7, 10.4), (.25, 11.6), (0, 11.6)], k.trim)
        for ang in (-45, 0, 45):
            a = math.radians(ang)
            ap = 3.6 * math.cos(math.pi / 8)
            f = face(x1 + ap * math.cos(a), cy + ap * math.sin(a), 0, math.cos(a), math.sin(a))
            k.window(f, 0, 5.2, 1.0, 4.6, mullion=False)
    west = face(x0, cy, 0, -1, 0)
    k.window(west, 0, 6.0, 2.0, 4.4, transom=True)


# ---------------------------------------------------------------- gates

def gatehouse(k, ox, oy, yaw, *, width=8.4, front=1.6, back=-5.0, top=15.0,
              pw=3.3, ph=5.2):
    """Gate tower with arched portal, machicolated crenellated parapet,
    steep slate roof and twin corbelled flank turrets with copper cones."""
    m, lod = k.m, k.lod
    start = len(m.verts)
    d = front - back
    yc = (front + back) / 2
    m.block(0, yc, BASE, width + 2.5, d + 2.5, 3.0 - BASE, k.plinth,
            top=(width + .9, d + .9))
    m.block(0, yc, 2.8, width, d, top - 2.8, k.wall)
    if lod < 2:
        m.block(0, yc, 3.0, width + 1.2, d + 1.2, .8, k.trim)
        m.block(0, yc, 9.2, width + .38, d + .38, .32, k.trim)
        m.block(0, yc, top - .9, width + 1.4, d + 1.4, 1.5, k.wall)
        m.block(0, yc, top + .6, width + 1.5, d + 1.5, .2, k.trim)
    ff = face(0, front, 0, 0, 1)
    fu = lambda u, v, p: ff(-u, v, p)
    k.window(ff, 0, COURT, pw, ph, mullion=False, jw=.55, depth=.6)
    if lod < 2:
        k.window(ff, -1.5, top - 4.6, .9, 2.4, mullion=False)
        k.window(ff, 1.5, top - 4.6, .9, 2.4, mullion=False)
    if lod == 0:
        fbox(m, ff, -.95, .95, COURT + ph + 1.0, COURT + ph + 3.1, 0, .2, k.trim, "flrtd")
        fbox(m, ff, -.5, .5, COURT + ph + 1.5, COURT + ph + 2.6, .2, .3, k.gold, "flrtd")
        for s in range(9):
            u = -width / 2 + (s + .5) * width / 9
            k.corbel(fu, u, top - 2.6, top - .8, .7)
        for sx in (-1, 1):
            fs = face(sx * width / 2, yc, 0, sx, 0)
            for s in range(6):
                u = -d / 2 + (s + .5) * d / 6
                k.corbel(fs, u, top - 2.6, top - .8, .7)
    if lod < 2:
        W2, D2 = width + 1.4, d + 1.4
        for s in range(5):
            u = -W2 / 2 + (s + .5) * W2 / 5
            k.merlon(face(-u, yc + D2 / 2, 0, 0, 1), 0, top + .8, .95, 1.1, -.5, 0)
            k.merlon(face(-u, yc - D2 / 2, 0, 0, -1), 0, top + .8, .95, 1.1, -.5, 0)
        for s in range(4):
            u = -D2 / 2 + (s + .5) * D2 / 4
            for sx in (-1, 1):
                k.merlon(face(sx * W2 / 2, yc + u, 0, sx, 0), 0, top + .8, .95, 1.1, -.5, 0)
    rotated(m, start, ox, oy, yaw)
    co, si = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cxw, cyw = ox - yc * si, oy + yc * co
    k.hip_roof(cxw, cyw, yaw, width - .8, d - .8, top + .8, top + 8.4, k.slate,
               cresting=k.copper)
    for sx in (-1, 1):
        lx, ly = sx * (width / 2 + .2), front - .5
        tx, ty = ox + lx * co - ly * si, oy + lx * si + ly * co
        round_tower(k, tx, ty, 1.75, top + 2.4, top + 10.8, corbels=lod == 0,
                    windows=((yaw + 90 + sx * 30, 7.5), (yaw + 90 + sx * 30, 12.5)),
                    gallery_windows=False)
    k.occupy_rect(ox, oy, math.radians(yaw), -width / 2 - .7, width / 2 + .7,
                  back - .7, front + .7)


def ramp(k, ox, oy, yaw, y0, length, width=4.2):
    """Stone causeway down from the south portal with a timber drawbridge."""
    m, lod = k.m, k.lod
    co, si = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))

    def w(lx, ly):
        return ox + lx * co - ly * si, oy + lx * si + ly * co

    n = 5
    ys = [y0 + length * i / n for i in range(n + 1)]
    end = terrain_z(*w(0, ys[-1])) + .25
    deck = [COURT + (end - COURT) * i / n for i in range(n + 1)]
    rail = .95 if lod < 2 else .6
    for i in range(n):
        ya, yb, za, zb = ys[i], ys[i + 1], deck[i], deck[i + 1]
        lo = min(terrain_z(*w(sx * width / 2, yy)) for sx in (-1, 1)
                 for yy in (ya, yb)) - 2.5
        for sx in (-1, 1):
            xa, xb = sorted((sx * width / 2, sx * (width / 2 + .6)))
            pts = [(xa, ya, za), (xb, ya, za), (xb, yb, zb), (xa, yb, zb)]
            m.prism([(*w(px, py), lo) for px, py, _ in pts],
                    [(*w(px, py), pz + rail) for px, py, pz in pts], k.wall)
        poly(m, [(*w(-width / 2, ya), za + .02), (*w(width / 2, ya), za + .02),
                 (*w(width / 2, yb), zb + .02), (*w(-width / 2, yb), zb + .02)],
             k.timber if i == 0 else k.court, (0, 0, 1))
    # spandrel faces closing the causeway under its deck at both ends
    lo = min(terrain_z(*w(0, yy)) for yy in ys) - 2.5
    for yy, zz, sgn in ((ys[1], deck[1], -1), (ys[-1], deck[-1], 1)):
        poly(m, [(*w(-width / 2, yy), lo), (*w(width / 2, yy), lo),
                 (*w(width / 2, yy), zz), (*w(-width / 2, yy), zz)], k.plinth,
             (-si * sgn, co * sgn, 0))
    if lod == 0:
        for sx in (-1, 1):
            a = (*w(sx * 1.7, y0 + .2), COURT + 7.4)
            b = (*w(sx * 1.7, ys[1]), deck[1] + .3)
            m.beam(a, b, .09, k.iron)


def stair(k, ox, oy, yaw, x0, y0, run, width=2.2, steps=18):
    """Stepped stair cut down the rock beside the north gate."""
    m, lod = k.m, k.lod
    co, si = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))

    def w(lx, ly):
        return ox + lx * co - ly * si, oy + lx * si + ly * co

    gx, gy = w(x0 + run, y0)
    bottom = terrain_z(gx, gy) + .2
    n = steps if lod == 0 else max(4, steps // 3)
    drop = COURT - bottom
    start = len(m.verts)
    for s in range(n):
        lx = x0 + run * s / n
        tread = COURT - drop * (s + 1) / n
        wx, wy = w(lx + run / n / 2, y0)
        low = min(terrain_z(wx, wy), tread) - 2.5
        m.block(lx + run / n / 2, y0, low, run / n + .05, width, tread - low, k.trim)
    if lod < 2:
        for s in range(n):
            lx = x0 + run * s / n
            tread = COURT - drop * (s + 1) / n
            wx, wy = w(lx + run / n / 2, y0 + width / 2 + .3)
            low = min(terrain_z(wx, wy), tread) - 2.5
            m.block(lx + run / n / 2, y0 + width / 2 + .3, low, run / n + .05, .6,
                    tread + 1.0 - low, k.wall)
    land_lo = min(terrain_z(*w(x0, y0)), terrain_z(*w(0, y0)), COURT) - 2.5
    y_hi = y0 + width / 2 + .6
    m.block((x0 - 2.3) / 2, (.3 + y_hi) / 2, land_lo, x0 + 2.3, y_hi - .3,
            COURT - .02 - land_lo, k.trim)
    rotated(m, start, ox, oy, yaw)


# ---------------------------------------------------------------- assembly

def build(mesh, lod):
    k = Kit(mesh, lod)
    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.6))[lod]
    if signed_area(ring) > 0:
        ring = ring[::-1]

    frames = wing_frames()
    # gates: south portal on the west edge, north portal on the NE jog
    syaw = edge_frame((24.5, -41.3), (8.5, -41.94), 0, 0, 0)[2]
    sx, sy = 16.0, -41.64
    nx_, ny_, nyaw, _ = edge_frame((-14.4, 40.6), (-5.7, 43.1), 0, 0, 0)

    for name, ox, oy, yaw, length, depth, eave, rise, oriels, off in frames:
        wing(k, ox, oy, yaw, length, depth, eave, rise, oriels, off)
    gatehouse(k, sx, sy, syaw)
    gatehouse(k, nx_, ny_, nyaw, front=.8, back=-6.0, top=14.2)
    main_block(k)
    chapel(k)
    keep(k, -5.0, 24.0)

    # corner and bastion towers: (x, y, r, shaft top, cone apex, outward deg)
    towers = ((-38.6, -37.2, 3.4, 19.0, 28.5, 225), (-50.2, 4.6, 3.8, 20.5, 31.0, 180),
              (49.8, 31.0, 3.8, 20.0, 30.0, 45), (50.6, -15.2, 3.3, 18.0, 26.5, -45),
              (29.8, -38.8, 3.2, 18.5, 27.0, -90), (23.2, 32.8, 3.0, 17.6, 26.0, 60))
    for x, y, r, st, ct, out in towers:
        round_tower(k, x, y, r, st, ct, bartizans=0,
                    windows=((out, 8.0), (out, 12.6), (out + 70, 10.3), (out - 70, 10.3)))
    # courtyard stair turret beside the palace
    st = (-2.6, 3.9)
    sides = (6, 6, 6)[lod]
    lathe(mesh, *st, [(COURT - .5, 2.25), (21.6, 2.15), (22.0, 2.4)],
          [k.wall, k.trim], sides, math.pi / 6)
    lathe(mesh, *st, [(22.0, 2.6), (22.7, 2.2), (28.6, .04)], k.copper, sides, math.pi / 6)
    k.finial(*st, 28.5, 1.8, .22)
    if lod < 2:
        for i, z in enumerate((5.5, 9.8, 14.1, 18.2)):
            a = math.radians(180 + 60 * (i % 2))
            f = face(st[0] + 1.9 * math.cos(a), st[1] + 1.9 * math.sin(a), 0,
                     math.cos(a), math.sin(a))
            k.window(f, 0, z, .6, 1.6, mullion=False, deep=False, depth=.12)
    # courtyard well
    if lod == 0:
        wx, wy = 24.0, -16.0
        lathe(mesh, wx, wy, [(COURT - .2, 1.45), (COURT + .85, 1.45), (COURT + .85, 1.6),
                             (COURT + 1.05, 1.6)], [k.trim, k.trim, k.trim], 10)
        poly(mesh, [(wx + 1.3 * math.cos(math.tau * i / 10), wy + 1.3 * math.sin(math.tau * i / 10),
                     COURT + .6) for i in range(10)], k.dark, (0, 0, 1))
        for sxw in (-1, 1):
            mesh.block(wx + sxw * 1.2, wy, COURT + 1.0, .22, .22, 2.4, k.timber)
        k.hip_roof(wx, wy, 0, 3.2, 2.6, COURT + 3.3, COURT + 5.0, k.copper, finials=False)

    # ring edges covered by a range are not walled again
    n = len(ring)
    skip = []
    for i in range(n):
        p, q = ring[i], ring[(i + 1) % n]
        mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        covered = False
        for name, ox, oy, yaw, length, depth, *_ in frames:
            a = math.radians(yaw)
            lx = (mx - ox) * math.cos(a) + (my - oy) * math.sin(a)
            ly = -(mx - ox) * math.sin(a) + (my - oy) * math.cos(a)
            if abs(lx) <= length / 2 + .2 and -depth <= ly <= 1.6:
                covered = True
        skip.append(covered)
    curtain(k, ring, skip)
    rock(k, ring, ((sx, sy, 9.0),))
    ramp(k, sx, sy, syaw, 1.6, 17.0)
    stair(k, nx_, ny_, nyaw, 2.0, 4.6, 13.0)


if __name__ == "__main__":
    export("bojnice-castle", SIZE, build, grade=GRADE)
