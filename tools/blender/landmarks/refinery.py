"""Shared industrial-plant primitives for the Ploiești refinery landmarks.

Geometry only: cylinders, storage tanks, earth-bunded tank farms, soot yards,
halls, chimneys, distillation columns, pipe racks, cooling ponds and rail
racks.  All measurements in metres, Z up, ground at 0.  Used by
build_astra_romana.py and build_concordia_vega.py.

Round 2 (orchestrator review): the plants must read as dense, dark bombing
targets from 3-4 km.  Tanks are large (26-40 m diameter, the normal 1940s
Ploiești storage size), each farm is a closed earth bund 2.8 m high around a
dark oil-soaked yard, and the process core stands on dark soot ground instead
of bare field.  Colours are linear albedos calibrated for the game's noon sun;
the tank shells sit near 0.06 linear (~0.27 sRGB) so the in-game capture reads
the oil-stained steel of the 1943 photographs, not pale grey.

The sites fall ~10 m (Astra) and ~5 m (Vega) across their 1.4 x 0.9 km
footprints, while the game seats a landmark GLB on one contact point.  Every
builder therefore carries a baked bilinear height grid sampled from
`europe-geodetic-1944/h75` (75 m Copernicus GLO-90 posts) in the model frame,
and every yard, bund, tank, hall and rack is lifted to its own local ground.
"""
from __future__ import annotations

import math


class Terrain:
    """Bilinear relative ground height over the model frame (metres)."""

    def __init__(self, xs, ys, dz):
        self.xs = xs
        self.ys = ys
        self.dz = dz

    def _index(self, values, v):
        if v <= values[0]:
            return 0, 0.0
        if v >= values[-1]:
            return len(values) - 2, 1.0
        i = 0
        while i < len(values) - 2 and values[i + 1] < v:
            i += 1
        return i, (v - values[i]) / (values[i + 1] - values[i])

    def __call__(self, x, y):
        i, fx = self._index(self.xs, x)
        j, fy = self._index(self.ys, y)
        a = self.dz[j][i] * (1 - fx) + self.dz[j][i + 1] * fx
        b = self.dz[j + 1][i] * (1 - fx) + self.dz[j + 1][i + 1] * fx
        return a * (1 - fy) + b * fy


def cylinder(m, x, y, z, r, h, mat, sides, *, r_top=None):
    n = sides
    lo = [(x + r * math.cos(math.tau * i / n),
           y + r * math.sin(math.tau * i / n), z) for i in range(n)]
    rt = r if r_top is None else r_top
    hi = [(x + rt * math.cos(math.tau * i / n),
           y + rt * math.sin(math.tau * i / n), z + h) for i in range(n)]
    m.prism(lo, hi, mat)


def disc(m, x, y, z, r, mat, sides=16):
    cylinder(m, x, y, z, r, 0.12, mat, sides)


def tank(m, x, y, z, r, h, steel, dark, concrete, lod, *, burnt=False):
    """Cylindrical storage tank with a rim and a flat floating roof.

    Burnt tanks keep the lower shell and a torn, sagging top ring so they read
    as wrecked rather than merely short.
    """
    n = (11, 7, 6)[lod]
    if lod == 0:
        cylinder(m, x, y, z, r + 0.4, 0.6, concrete, n)
    if burnt:
        shell = h * 0.55
        cylinder(m, x, y, z + 0.6, r, shell, dark, n)
        if lod == 0:
            # Torn rim: three leaning shards of the blown-out shell.
            for k in range(3):
                a = math.tau * k / 3.0 + 0.5
                px, py = x + r * 0.72 * math.cos(a), y + r * 0.72 * math.sin(a)
                m.beam((px, py, z + shell + 0.6),
                       (x + r * 0.2 * math.cos(a), y + r * 0.2 * math.sin(a),
                        z + shell - 2.0), 0.6, dark, depth=0.25, sides=4)
        return
    cylinder(m, x, y, z + 0.6, r, h - 0.6, steel, n)
    if lod == 0:
        disc(m, x, y, z + h, r * 0.97, steel, n)


def terrain_sheet(m, x0, y0, x1, y1, tz, mat, *, step=30.0, lod=0,
                  top=1.6):
    """Dark ground sheet whose vertices follow the sampled terrain exactly."""
    st = step * (1.0, 2.0, 4.0)[lod]
    nx = max(1, int(math.ceil((x1 - x0) / st)))
    ny = max(1, int(math.ceil((y1 - y0) / st)))
    verts = []
    for j in range(ny + 1):
        y = y0 + (y1 - y0) * j / ny
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            verts.append((x, y, tz(x, y) + top))
    faces = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    m.add(verts, faces, mat)


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < xin:
                inside = not inside
    return inside


def site_sheet(m, ring, tz, mat, *, step=40.0, lod=0, top=1.6):
    """Dark works ground clipped to the OSM site ring.

    Interior cells are 40 m quads; a cell that straddles the boundary keeps
    its outside corners snapped onto the nearest ring edge, so the sheet
    follows the real site boundary instead of stepping across it.  It covers
    the core, yards and tank farms as one continuous industrial surface and
    never spills into the surrounding town.
    """
    st = step * (1.0, 2.0, 4.0)[lod]
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    nx = max(1, int(math.ceil((x1 - x0) / st)))
    ny = max(1, int(math.ceil((y1 - y0) / st)))
    w = (x1 - x0) / nx
    h = (y1 - y0) / ny
    n = len(ring)

    def nearest_on_ring(x, y):
        best = None
        best_d = math.inf
        for i in range(n):
            ax, ay = ring[i]
            bx, by = ring[(i + 1) % n]
            dx, dy = bx - ax, by - ay
            length2 = dx * dx + dy * dy
            t = 0.0 if length2 == 0 else max(0.0, min(
                1.0, ((x - ax) * dx + (y - ay) * dy) / length2))
            px, py = ax + dx * t, ay + dy * t
            d = (x - px) ** 2 + (y - py) ** 2
            if d < best_d:
                best_d, best = d, (px, py)
        return best

    verts = []
    faces = []
    for j in range(ny):
        for i in range(nx):
            corners = [(x0 + (i + dx) * w, y0 + (j + dy) * h)
                       for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1))]
            inside = [point_in_poly(x, y, ring) for x, y in corners]
            centre = (x0 + (i + 0.5) * w, y0 + (j + 0.5) * h)
            if not any(inside) and not point_in_poly(*centre, ring):
                continue
            snapped = [p if ok else nearest_on_ring(*p)
                       for p, ok in zip(corners, inside)]
            a = len(verts)
            for x, y in snapped:
                verts.append((x, y, tz(x, y) + top))
            faces.append((a, a + 1, a + 2, a + 3))
    m.add(verts, faces, mat)


def dyke(m, x0, y0, x1, y1, tz, mat, *, h=2.8, w=6.0, seg=44.0, lod=0):
    """Closed earth containment bank that steps along the terrain."""
    step = seg * (1.0, 1.6, 2.4)[lod]

    def run(ax, ay, bx, by, horizontal):
        length = math.hypot(bx - ax, by - ay)
        n = max(1, int(math.ceil(length / step)))
        for k in range(n):
            t0, t1 = k / n, (k + 1) / n
            cx = ax + (bx - ax) * (t0 + t1) / 2
            cy = ay + (by - ay) * (t0 + t1) / 2
            z = tz(cx, cy)
            if horizontal:
                m.block(cx, cy, z - 0.8, length / n + 0.1, w, h,
                        mat, top=(length / n + 0.1, w - 2.6))
            else:
                m.block(cx, cy, z - 0.8, w, length / n + 0.1, h,
                        mat, top=(w - 2.6, length / n + 0.1))

    run(x0, y0, x1, y0, True)
    run(x0, y1, x1, y1, True)
    run(x0, y0, x0, y1, False)
    run(x1, y0, x1, y1, False)


def tank_farm(m, x0, y0, nx, ny, dx, dy, r, h, steel, lod, tz, *, dark,
              concrete, earth, soot, steel2=None, burnt=(), sheet=True):
    """Closed earth-bunded farm of large tanks over a dark oil-soaked yard.

    `x0, y0` is the first tank centre; `dx, dy` the row pitch.  The bund is
    2.8 m high with a 6 m bank and a 3.4 m crest, so the shadowed inner face
    reads from altitude; the yard inside is near-black.  Each tank and every
    bund segment is lifted to the local sampled ground.
    """
    xa = x0 - r - 10.0
    xb = x0 + (nx - 1) * dx + r + 10.0
    ya = y0 - r - 10.0
    yb = y0 + (ny - 1) * dy + r + 10.0
    if sheet:
        terrain_sheet(m, xa + 4.0, ya + 4.0, xb - 4.0, yb - 4.0, tz, soot,
                      step=32.0, lod=lod, top=1.6)
    dyke(m, xa, ya, xb, yb, tz, earth, lod=lod)
    for i in range(nx):
        for j in range(ny):
            is_burnt = (i, j) in burnt
            body = steel2 if (steel2 is not None and (i + 2 * j) % 3 == 2) \
                else steel
            tx, ty = x0 + i * dx, y0 + j * dy
            tank(m, tx, ty, tz(tx, ty), r, h,
                 body, dark, concrete, lod, burnt=is_burnt)


def yard(m, x, y, w, l, tz, mat, *, cell=40.0, lod=0):
    """Flat dark service yard (soot / oil-soaked earth) at local grade."""
    terrain_sheet(m, x - w / 2, y - l / 2, x + w / 2, y + l / 2, tz, mat,
                  step=cell, lod=lod)


def cooling_pond(m, x, y, w, l, tz, water, kerb, soot, lod):
    """Rectangular spray-cooling basin with a low concrete kerb."""
    z = max(tz(x - w / 2, y - l / 2), tz(x + w / 2, y - l / 2),
            tz(x - w / 2, y + l / 2), tz(x + w / 2, y + l / 2), tz(x, y))
    terrain_sheet(m, x - w / 2, y - l / 2, x + w / 2, y + l / 2, tz, soot,
                  step=20.0, lod=2, top=1.6)
    m.block(x, y, z + 0.10, w - 2.0, l - 2.0, 0.14, water)
    kw = 1.6
    m.block(x, y - l / 2 + kw / 2, z + 0.10, w, kw, 0.9, kerb)
    m.block(x, y + l / 2 - kw / 2, z + 0.10, w, kw, 0.9, kerb)
    m.block(x - w / 2 + kw / 2, y, z + 0.10, kw, l, 0.9, kerb)
    m.block(x + w / 2 - kw / 2, y, z + 0.10, kw, l, 0.9, kerb)
    if lod == 0:
        n = max(2, int(w // 18))
        for i in range(n):
            px = x - w / 2 + (i + 0.5) * w / n
            m.block(px, y, z + 0.24, 0.5, 0.5, 1.1, kerb)


def gable(m, x, y, z, w, l, h, rise, wall, roof, *, hip=0.0):
    """Gabled or hipped shed; ridge runs along +Y (length l)."""
    m.block(x, y, z, w, l, h, wall)
    if hip > 0.0:
        ra = (x, y - l / 2 + hip, z + h + rise)
        rb = (x, y + l / 2 - hip, z + h + rise)
    else:
        ra = (x, y - l / 2, z + h + rise)
        rb = (x, y + l / 2, z + h + rise)
    base = [(x - w / 2, y - l / 2, z + h), (x + w / 2, y - l / 2, z + h),
            (x + w / 2, y + l / 2, z + h), (x - w / 2, y + l / 2, z + h)]
    m.add([*base, ra, rb],
          [(0, 4, 5, 3), (1, 2, 5, 4), (0, 1, 4), (2, 3, 5)], roof)


def hall(m, x, y, z, w, l, h, rise, wall, roof, lod, *, hip=0.0):
    gable(m, x, y, z, w, l, h, rise, wall, roof, hip=hip)
    if lod == 0:
        n = 3
        for i in range(n):
            yy = y - l / 2 + (i + 0.5) * l / n
            m.block(x + w / 2 + 0.05, yy, z + 1.0, 0.15, l / n * 0.45,
                    h * 0.52, roof)


def chimney(m, x, y, z, r, h, brick, dark, lod):
    n = (10, 9, 8)[lod]
    cylinder(m, x, y, z, r * 1.3, h, brick, n, r_top=r * 0.85)
    if lod == 0:
        cylinder(m, x, y, z + h * 0.78, r * 1.02, h * 0.07, dark, n)
        cylinder(m, x, y, z + h, r * 0.98, 0.8, dark, n)


def column_stack(m, x, y, z, r, h, steel, dark, lod):
    n = (11, 7, 6)[lod]
    cylinder(m, x, y, z, r, h, steel, n)
    for f in ((0.45, 0.8) if lod < 2 else (0.8,)):
        disc(m, x, y, z + h * f, r + 0.55, dark, 8)
    cylinder(m, x, y, z + h, r * 1.4, 0.5, dark, n)
    if lod == 0:
        cylinder(m, x + r + 0.5, y, z, 0.22, h * 0.92, dark, 6)


def pipe_rack(m, x0, y0, x1, y1, z, steel, dark, lod, tz, *, pipes=3):
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    n = max(1, int(length // (18 if lod == 0 else 36 if lod == 1 else 80)))
    for i in range(n + 1):
        t = i / n
        px, py = x0 + dx * t, y0 + dy * t
        pz = z + tz(px, py)
        m.block(px, py, pz - 4.0, 0.7, 0.7, 4.0, steel)
        if lod == 0:
            m.block(px, py, pz - 0.5, 2.6, 0.45, 0.45, steel)
    z0 = z + tz(x0, y0)
    z1 = z + tz(x1, y1)
    for k in range(pipes):
        oy = (k - (pipes - 1) / 2.0) * 0.85
        ox = -dy / length * oy
        oy2 = dx / length * oy
        m.beam((x0 + ox, y0 + oy2, z0), (x1 + ox, y1 + oy2, z1), 0.34, dark,
               sides=6)
    if lod == 0:
        m.beam((x0, y0, z0 - 0.6), (x1, y1, z1 - 0.6), 0.24, steel, sides=4)
