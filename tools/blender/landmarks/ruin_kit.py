"""Shared geometry kit for the Spis and Devin castle ruins (spec 0010 R24).

Both builders loft in the oriented-envelope frame of their OSM ring (metres, model z = 0 at
the grade point) and share these primitives:

* ``Ground``      -- the baked 10 m height grid (+ an optional authored uplift) as ``g(x, y)``;
* ``rock_field``  -- a stepped, stratified limestone/travertine heightfield that carries the
                     castle: it stands >= 0.6 m above the sampled ground inside the walls,
                     falls to the ground in terraced faces outside and is buried 0.9 m
                     under it at its fringe, so nothing floats and nothing pokes through;
* ``prism_poly``  -- an OSM wall footprint extruded with a broken, ragged crest that follows
                     the ground;
* ``shell``       -- roofless masonry shells (palaces, chapel, towers, keeps) built as straight
                     wall strips with real through-openings (stepped round/pointed arches),
                     charred beam sockets and ragged crests;
* ``strip_wall``  -- one such strip on its own (gate arches, arcades);
* ``rubble``, ``merlons`` -- fallen masonry heaps and surviving crenellation stubs.

Everything is plain colour-only PBR; no textures, photographs or third-party meshes.
"""

import math

from mathutils import Vector
from mathutils.geometry import tessellate_polygon


# ------------------------------------------------------------------ numerics

def hash01(i):
    return (math.sin(i * 12.9898 + 78.233) * 43758.5453) % 1.0


def _lattice(ix, iy, seed):
    return hash01(ix * 127.1 + iy * 311.7 + seed * 74.7)


def vnoise(x, y, scale, seed=0):
    """Smooth 2-D value noise in 0..1 (period-free, deterministic)."""
    fx, fy = x / scale, y / scale
    ix, iy = math.floor(fx), math.floor(fy)
    tx, ty = fx - ix, fy - iy
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    a, b = _lattice(ix, iy, seed), _lattice(ix + 1, iy, seed)
    c, d = _lattice(ix, iy + 1, seed), _lattice(ix + 1, iy + 1, seed)
    return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def signed_area(ring):
    n = len(ring)
    return sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
               for i in range(n)) / 2


def ccw(ring):
    ring = [tuple(p) for p in ring]
    return ring if signed_area(ring) > 0 else ring[::-1]


def subdivide(ring, step, closed=True):
    out = []
    n = len(ring)
    last = n if closed else n - 1
    for i in range(last):
        p, q = ring[i], ring[(i + 1) % n]
        k = max(1, math.ceil(math.dist(p, q) / step))
        out.extend((p[0] + (q[0] - p[0]) * j / k, p[1] + (q[1] - p[1]) * j / k)
                   for j in range(k))
    if not closed:
        out.append(tuple(ring[-1]))
    return out


def ring_distance(ring, x, y):
    """(distance to the ring boundary, inside?) for a closed polygon."""
    best = 1e18
    inside = False
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
        d = (x - ax - dx * t) ** 2 + (y - ay - dy * t) ** 2
        if d < best:
            best = d
        if (ay > y) != (by > y) and x < ax + (y - ay) * dx / (by - ay):
            inside = not inside
    return math.sqrt(best), inside


def centroid(ring):
    return (sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring))


def offset_inward(ring, d):
    """Mitred inward offset of a CCW ring by d (negative d offsets outward)."""
    n = len(ring)
    out = []
    for i in range(n):
        p0, p1, p2 = ring[i - 1], ring[i], ring[(i + 1) % n]
        e1 = (p1[0] - p0[0], p1[1] - p0[1])
        e2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1, l2 = math.hypot(*e1) or 1.0, math.hypot(*e2) or 1.0
        n1 = (-e1[1] / l1, e1[0] / l1)       # left normal = inward for CCW
        n2 = (-e2[1] / l2, e2[0] / l2)
        k = 1 + n1[0] * n2[0] + n1[1] * n2[1]
        k = max(k, 0.45)                       # clamp very sharp mitres
        out.append((p1[0] + (n1[0] + n2[0]) * d / k, p1[1] + (n1[1] + n2[1]) * d / k))
    return out


# ------------------------------------------------------------------ polygons

def _newell(pts):
    nx = ny = nz = 0.0
    for i, (x1, y1, z1) in enumerate(pts):
        x2, y2, z2 = pts[(i + 1) % len(pts)]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return nx, ny, nz


def poly(m, pts, mat, want=None):
    """One polygon; reversed when its normal disagrees with ``want``."""
    pts = list(pts)
    if want is not None:
        n = _newell(pts)
        if n[0] * want[0] + n[1] * want[1] + n[2] * want[2] < 0:
            pts.reverse()
    m.add(pts, [tuple(range(len(pts)))], mat)


def fill_top(m, ring, zs, mat):
    """Triangulate a (possibly concave) planar ring and lift each vertex to zs[i]."""
    if len(ring) < 3:
        return
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring]])
    for a, b, c in tris:
        area = ((ring[b][0] - ring[a][0]) * (ring[c][1] - ring[a][1])
                - (ring[c][0] - ring[a][0]) * (ring[b][1] - ring[a][1])) / 2
        if abs(area) < 2e-3:
            continue            # collinear plan vertices at different heights: a vertical sliver
        poly(m, [(ring[a][0], ring[a][1], zs[a]), (ring[b][0], ring[b][1], zs[b]),
                 (ring[c][0], ring[c][1], zs[c])], mat, (0, 0, 1))


class Ground:
    """Bilinear sample of a baked height grid plus an optional authored uplift."""

    def __init__(self, x0, y0, step, rows, uplift=None):
        self.x0, self.y0, self.step, self.rows = x0, y0, step, rows
        self.nx, self.ny = len(rows[0]), len(rows)
        self.uplift = uplift

    def dem(self, x, y):
        fx = min(max((x - self.x0) / self.step, 0.0), self.nx - 1.0)
        fy = min(max((y - self.y0) / self.step, 0.0), self.ny - 1.0)
        ix, iy = min(int(fx), self.nx - 2), min(int(fy), self.ny - 2)
        tx, ty = fx - ix, fy - iy
        r0, r1 = self.rows[iy], self.rows[iy + 1]
        b0 = r0[ix] * (1 - tx) + r0[ix + 1] * tx
        b1 = r1[ix] * (1 - tx) + r1[ix + 1] * tx
        return b0 * (1 - ty) + b1 * ty

    def __call__(self, x, y):
        return self.dem(x, y) + (self.uplift(x, y) if self.uplift else 0.0)


# ------------------------------------------------------------------ rock

def terrace(p, quant=1.5, amount=0.55):
    """Pull a plate thickness towards the nearest ledge (stratified, stepped faces)."""
    if p <= 0.9 or quant <= 0:
        return max(p, 0.0)
    return p + (round(p / quant) * quant - p) * amount


def rock_field(m, ground, plate, bounds, step, mats, lod, *, salt=0):
    """Stepped limestone/travertine heightfield.

    ``plate(x, y)`` is the authored (already terraced) rock thickness above the sampled
    ground; the surface sits at ``ground + plate - 0.9``, so the platform stays >= 0.6 m
    proud wherever the plate is >= 1.5 m and goes under the terrain where the plate fades
    out.  ``mats`` is (turf, ledge, strata_light, strata_dark).
    """
    turf, ledge, light, dark = mats
    x0, x1, y0, y1 = bounds
    nx, ny = int((x1 - x0) / step) + 1, int((y1 - y0) / step) + 1
    top, pl = {}, {}
    for j in range(ny):
        for i in range(nx):
            x, y = x0 + i * step, y0 + j * step
            pl[i, j] = max(plate(x, y), 0.0)
            top[i, j] = ground(x, y) + pl[i, j] - 0.9
    for j in range(ny - 1):
        for i in range(nx - 1):
            corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            if max(pl[c] for c in corners) <= 0.9:
                continue
            zs = [top[c] for c in corners]
            ps = [pl[c] for c in corners]
            pslope = (max(ps) - min(ps)) / step          # the authored crag, not the hill
            tslope = (max(zs) - min(zs)) / step          # the finished surface
            avg_plate = sum(ps) / 4
            zavg = sum(zs) / 4
            h = hash01(i * 13 + j * 7 + salt)
            if tslope > 1.0:
                mat = dark if h < 0.14 else light          # crevices in sheer faces
            elif tslope > 0.55 or pslope > 0.45:
                mat = light if h < 0.28 else ledge
            elif avg_plate > 1.0:
                mat = turf
            else:
                mat = ledge
            pts = [(x0 + c[0] * step, y0 + c[1] * step, top[c]) for c in corners]
            m.add(pts, [(0, 1, 2, 3)], mat)


# ------------------------------------------------------------------ walls

def _box(m, cx, cy, ang, w, d, z0, z1, mat):
    """Axis-aligned-in-local box (w along the wall, d across), rotated by ang."""
    co, si = math.cos(ang), math.sin(ang)

    def p(u, v, z):
        return (cx + u * co - v * si, cy + u * si + v * co, z)

    a, b = p(-w / 2, -d / 2, 0), p(w / 2, -d / 2, 0)
    c, e = p(w / 2, d / 2, 0), p(-w / 2, d / 2, 0)
    low = [(q[0], q[1], z0) for q in (a, b, c, e)]
    high = [(q[0], q[1], z1) for q in (a, b, c, e)]
    for k in range(4):
        k2 = (k + 1) % 4
        poly(m, [low[k], low[k2], high[k2], high[k]], mat,
             ((low[k2][1] - low[k][1]), -(low[k2][0] - low[k][0]), 0))
    poly(m, high, mat, (0, 0, 1))


def merlons(m, ring, top_fn, mat, *, spacing=2.6, w=1.15, h=1.1, d=0.62, keep=0.65,
            seed=0, min_height=3.0, ground=None, min_edge=3.0, avoid=()):
    """Surviving merlon stubs along a CCW wall ring's edges (LOD0 only).

    A stub is only placed when its four footing corners lie inside the wall footprint, and it
    is keyed 0.7 m below the lowest wall-head height under it, so it is always seated in the
    masonry and never overhangs or floats.
    """
    pts = subdivide(ring, 99.0)
    n = len(pts)
    placed = []
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        L = math.hypot(bx - ax, by - ay)
        if L < min_edge:
            continue
        tx, ty = (bx - ax) / L, (by - ay) / L
        ang = math.atan2(ty, tx)
        cnt = max(1, int(L // spacing))
        for k in range(cnt):
            s = (k + 0.5) * L / cnt
            if hash01(i * 53 + k * 7 + seed) > keep:
                continue
            # left of travel is inward for a CCW ring: seat the stub inside the wall head.
            px, py = ax + tx * s - ty * (d / 2 + 0.32), ay + ty * s + tx * (d / 2 + 0.32)
            co, si = tx, ty
            corners = [(px + u * co - v * si, py + u * si + v * co)
                       for u in (-w / 2, w / 2) for v in (-d / 2, d / 2)]
            if any(not ring_distance(ring, cx_, cy_)[1] or ring_distance(ring, cx_, cy_)[0] < 0.06
                   for cx_, cy_ in corners):
                continue
            if any(ring_distance(a_, px, py)[0] < 1.2 or ring_distance(a_, px, py)[1] for a_ in avoid):
                continue                      # inside / against a taller shell
            if any(math.hypot(px - qx, py - qy) < w * 0.95 for qx, qy in placed):
                continue                      # one row of stubs: no two ever overlap
            z = min(top_fn(cx_, cy_) for cx_, cy_ in corners)
            if ground is not None and z - ground(px, py) < min_height:
                continue
            placed.append((px, py))
            _box(m, px, py, ang, w, d, z - 0.7, z + h, mat)


def pick(mat, i):
    """A face material, or one of several weathering tints chosen deterministically."""
    if isinstance(mat, (list, tuple)):
        return mat[int(hash01(i * 3.7 + 1.3) * len(mat)) % len(mat)]
    return mat


def pick_at(mat, x, y):
    """Weathering tint by position: patches ~10 m across instead of per-segment stripes."""
    if isinstance(mat, (list, tuple)):
        v = vnoise(x, y, 9.0, 3)
        return mat[min(len(mat) - 1, max(0, int((v - 0.2) / 0.6 * len(mat))))]
    return mat


def prism_poly(m, ring, base_fn, top_fn, mat_wall, mat_top, *, step=2.6, mat_inner=None):
    """Extrude a wall footprint with a ragged crest: base_fn/top_fn give world z."""
    pts = subdivide(ccw(ring), step)
    zt = [top_fn(x, y) for x, y in pts]
    zb = [base_fn(x, y) for x, y in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        a, b = pts[i], pts[j]
        poly(m, [(a[0], a[1], zb[i]), (b[0], b[1], zb[j]), (b[0], b[1], zt[j]),
                 (a[0], a[1], zt[i])], pick_at(mat_wall, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2),
             (b[1] - a[1], -(b[0] - a[0]), 0))
    fill_top(m, pts, zt, mat_top)


def _diff(a, b):
    """Intervals of a not covered by b (both lists of (lo, hi))."""
    out = []
    for lo, hi in a:
        cur = lo
        for blo, bhi in sorted(b):
            if bhi <= cur or blo >= hi:
                continue
            if blo > cur:
                out.append((cur, blo))
            cur = max(cur, bhi)
        if cur < hi:
            out.append((cur, hi))
    return [(lo, hi) for lo, hi in out if hi - lo > 1e-3]


def arch_head(kind, w, rise, du):
    """Soffit height above the springing for an arch of span w at offset du from the axis."""
    r = w / 2
    t = min(abs(du), r)
    if kind == "round":
        return math.sqrt(max(r * r - t * t, 0.0)) * (rise / r if r else 1.0)
    if kind == "pointed":
        v = math.sqrt(max(w * w - (t + r) ** 2, 0.0))
        return v * (rise / (0.866 * w) if w else 1.0)
    return 0.0


def strip_wall(m, oa, ob, ia, ib, base_fn, top_fn, mats, *, openings=(), lod=0, seed=0,
               sockets=(), max_col=4.0, solid_cap=False):
    """One masonry strip between an outer edge oa->ob and an inner edge ia->ib.

    mats = (face, top, trim).  Openings are dicts: u (centre, metres from oa), w, sill and
    head (world z), kind rect/round/pointed, rise (arch rise above the springing, default
    0.55 w) and lintel (False leaves an open notch).  Columns are cut so every opening is a
    true through-hole with reveals, sill top and soffit.  ``sockets`` are world z levels
    that get charred beam stubs on the inner face (LOD0).
    """
    face_mats, topm, trim = mats
    L = math.dist(oa, ob)
    if L < 0.3:
        return
    ox, oy = (ob[0] - oa[0]) / L, (ob[1] - oa[1]) / L
    # outward normal = right of travel for a CCW ring (outer edge on the right).
    out_n = (oy, -ox, 0.0)
    in_n = (-oy, ox, 0.0)

    def lerp(a, b, u):
        return (a[0] + (b[0] - a[0]) * u / L, a[1] + (b[1] - a[1]) * u / L)

    def _tops_at(u):
        po, pi = lerp(oa, ob, min(max(u, 0.0), L)), lerp(ia, ib, min(max(u, 0.0), L))
        return max(top_fn(po[0], po[1]), top_fn(pi[0], pi[1]))

    fixed = []
    for op in openings:
        u0, u1 = op["u"] - op["w"] / 2, op["u"] + op["w"] / 2
        probes = (u0 - 0.7, u0 - 0.1, op["u"], u1 + 0.1, u1 + 0.7)
        if op.get("lintel", True) and min(_tops_at(u) for u in probes) < op["head"] + 0.6:
            op = dict(op, lintel=False)        # a head with no wall beside it would hang in air
        fixed.append(op)
    openings = fixed
    cuts = {0.0, L}
    k = max(1, math.ceil(L / max_col))
    cuts.update(L * i / k for i in range(1, k))
    spans = []                                  # (u0, u1, opening|None, [(ua, ub, head)])
    for op in openings:
        u0, u1 = op["u"] - op["w"] / 2, op["u"] + op["w"] / 2
        if u0 < 0.35 or u1 > L - 0.35:
            continue
        cuts.update((u0, u1))
        if op.get("kind", "rect") != "rect" and lod == 0:
            n = op.get("cols", 6)
            cuts.update(u0 + (u1 - u0) * i / n for i in range(1, n))
    cuts = sorted(cuts)
    merged = [cuts[0]]
    for c in cuts[1:]:
        if c - merged[-1] > 0.12:
            merged.append(c)
    cuts = merged
    cols = []
    for ua, ub in zip(cuts, cuts[1:]):
        um = (ua + ub) / 2
        op = next((o for o in openings if o["u"] - o["w"] / 2 - 1e-6 <= um
                   <= o["u"] + o["w"] / 2 + 1e-6 and o["u"] - o["w"] / 2 >= 0.35
                   and o["u"] + o["w"] / 2 <= L - 0.35), None)
        cols.append((ua, ub, op))

    def z_at(u, fn):
        po, pi = lerp(oa, ob, u), lerp(ia, ib, u)
        return fn(po[0], po[1]), fn(pi[0], pi[1])

    def tops(u):
        return max(z_at(u, top_fn))

    def intervals(ua, ub, op, u):
        zb = min(min(z_at(ua, base_fn)), min(z_at(ub, base_fn)))
        top = max(tops(u), zb + 0.6)
        if op is None or min(tops(ua), tops(ub)) < op["sill"] + 0.45:
            return [(zb, top)], zb
        kind = op.get("kind", "rect")
        um = (ua + ub) / 2
        head = op["head"]
        if kind != "rect" and lod == 0:
            rise = min(op.get("rise", 0.55 * op["w"]), op["head"] - op["sill"] - 0.3)
            spring = op["head"] - rise
            head = spring + arch_head(kind, op["w"], rise, um - op["u"])
        res = [(zb, op["sill"])]
        lintel = op.get("lintel", True)
        if lintel:
            res.append((head, max(top, head + 0.5)))
        return res, zb

    def pt(u, side, z):
        a, b = (oa, ob) if side == "o" else (ia, ib)
        p = lerp(a, b, u)
        return (p[0], p[1], z)

    prev_right = None
    for ci, (ua, ub, op) in enumerate(cols):
        left, zb = intervals(ua, ub, op, ua)
        right, _ = intervals(ua, ub, op, ub)
        # front (outer) and back (inner) faces and top / soffit per solid chunk
        um_ = (ua + ub) / 2
        cp = lerp(oa, ob, um_)
        face = pick_at(face_mats, cp[0], cp[1])
        for k, ((llo, lhi), (rlo, rhi)) in enumerate(zip(left, right)):
            lo_a = llo
            lo_b = rlo
            if max(lhi - llo, rhi - rlo) < 0.03:
                continue
            poly(m, [pt(ua, "o", lo_a), pt(ub, "o", lo_b), pt(ub, "o", rhi), pt(ua, "o", lhi)],
                 face, out_n)
            poly(m, [pt(ua, "i", lo_a), pt(ub, "i", lo_b), pt(ub, "i", rhi), pt(ua, "i", lhi)],
                 face, in_n)
            poly(m, [pt(ua, "o", lhi), pt(ub, "o", rhi), pt(ub, "i", rhi), pt(ua, "i", lhi)],
                 topm if (op is None or k == len(left) - 1) else trim, (0, 0, 1))
            if k > 0 or (op is not None and k == 1):
                # soffit of the lintel chunk / underside, facing down
                poly(m, [pt(ua, "o", lo_a), pt(ub, "o", lo_b), pt(ub, "i", lo_b),
                         pt(ua, "i", lo_a)], trim, (0, 0, -1))
        # column side faces against the previous column
        if prev_right is not None:
            pr = prev_right
            for lo, hi in _diff(pr, left):
                poly(m, [pt(ua, "o", lo), pt(ua, "i", lo), pt(ua, "i", hi), pt(ua, "o", hi)],
                     trim, (ox, oy, 0))
            for lo, hi in _diff(left, pr):
                poly(m, [pt(ua, "o", lo), pt(ua, "i", lo), pt(ua, "i", hi), pt(ua, "o", hi)],
                     trim, (-ox, -oy, 0))
        prev_right = right
    if solid_cap:
        # close the two free ends of an open (non-ring) strip
        first, _ = intervals(cols[0][0], cols[0][1], cols[0][2], cols[0][0])
        for lo, hi in first:
            poly(m, [pt(0.0, "o", lo), pt(0.0, "i", lo), pt(0.0, "i", hi), pt(0.0, "o", hi)],
                 face, (-ox, -oy, 0))
        for lo, hi in prev_right:
            poly(m, [pt(L, "o", lo), pt(L, "i", lo), pt(L, "i", hi), pt(L, "o", hi)],
                 face, (ox, oy, 0))
    if lod == 0:
        for z in sockets:
            n = max(1, int(L // 2.6))
            for q in range(n):
                u = (q + 0.5) * L / n
                if hash01(ci * 7 + q * 3 + seed + z) > 0.62:
                    continue
                pi_ = lerp(ia, ib, u)
                base = z_at(u, base_fn)
                if z > tops(u) - 0.6 or z < min(base) + 1.0:
                    continue
                if any(abs(u - o["u"]) < o["w"] / 2 + 0.3 and o["sill"] - 0.4 < z < o["head"] + 0.4
                       for o in openings):
                    continue
                _box(m, pi_[0] + in_n[0] * 0.45, pi_[1] + in_n[1] * 0.45,
                     math.atan2(oy, ox), 0.34, 0.9, z - 0.17, z + 0.17, trim)


def shell(m, ring, thick, base_fn, top_fn, mats, *, floor_z, storeys=(), lod=0, seed=0,
          extra=None, sockets=(), min_edge=5.0, skip_edges=()):
    """A roofless masonry shell on a footprint ring (outer face on the ring).

    ``storeys``: tuples (sill, head, kind, w, pitch, skip_p) with sill/head as heights above
    ``floor_z``; ``extra`` maps an edge index -> list of explicit opening dicts (world z).
    """
    ring = ccw(ring)
    inner = offset_inward(ring, thick)
    n = len(ring)
    for i in range(n):
        if i in skip_edges:
            continue
        j = (i + 1) % n
        L = math.dist(ring[i], ring[j])
        ops = []
        if lod < 2:
            for s, (sill, head, kind, w, pitch, skip_p) in enumerate(storeys if lod == 0 else ()):
                if L < min_edge:
                    break
                cnt = int((L - 2.0 * (w / 2 + 1.0)) // pitch) + 1
                if cnt < 1:
                    continue
                span = (cnt - 1) * pitch
                u0 = L / 2 - span / 2
                for k in range(cnt):
                    if hash01(i * 91 + k * 13 + s * 5 + seed) < skip_p:
                        continue
                    ops.append({"u": u0 + k * pitch, "w": w, "sill": floor_z + sill,
                                "head": floor_z + head, "kind": kind,
                                "lintel": hash01(i * 17 + k * 29 + s * 3 + seed) > 0.18})
            if extra and i in extra:
                ops = [o for o in ops
                       if all(abs(o["u"] - e["u"]) > (o["w"] + e["w"]) / 2 + 0.6 for e in extra[i])]
                ops.extend(extra[i])
        strip_wall(m, ring[i], ring[j], inner[i], inner[j], base_fn, top_fn, mats,
                   openings=ops, lod=lod, seed=seed + i, sockets=sockets)


# ------------------------------------------------------------------ fallen masonry

def rubble(m, cx, cy, r, h, base_fn, mat, mat2, *, seed=0, lod=0):
    """A heap of fallen masonry: an irregular 7-sided truncated pyramid with block tops."""
    n = 7
    pts_lo, pts_hi = [], []
    for k in range(n):
        a = math.tau * k / n + hash01(seed + k) * 0.5
        rr = r * (0.7 + 0.5 * hash01(seed * 3 + k * 7))
        x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
        pts_lo.append((x, y, base_fn(x, y) - 0.6))
        pts_hi.append((cx + rr * 0.42 * math.cos(a), cy + rr * 0.42 * math.sin(a),
                       base_fn(cx, cy) + h * (0.75 + 0.5 * hash01(seed + k * 5))))
    m.prism([p for p in pts_lo], [p for p in pts_hi], mat)
    if lod == 0 and r > 1.4:
        a0 = hash01(seed + 5) * math.tau
        for q in range(2 if r >= 2.2 else 1):
            a = a0 + q * math.pi            # opposite sides of the heap, never overlapping
            bx, by = cx + 0.32 * r * math.cos(a), cy + 0.32 * r * math.sin(a)
            z0 = base_fn(cx, cy) + h * 0.55  # seated inside the heap, whose crown is >= 0.75 h
            _box(m, bx, by, a, 0.9 + 0.3 * hash01(seed + q), 0.7, z0, z0 + 0.9 + 0.4 * q, mat2)


# ------------------------------------------------------------------ plan helpers

def clean(ring, tol=0.4):
    """Drop vertices closer than ``tol`` to their predecessor (closed ring)."""
    out = [tuple(ring[0])]
    for p in ring[1:]:
        if math.dist(p, out[-1]) >= tol:
            out.append(tuple(p))
    while len(out) > 3 and math.dist(out[0], out[-1]) < tol:
        out.pop()
    return out


def _dp(pts, tol):
    if len(pts) < 3:
        return list(pts)
    (ax, ay), (bx, by) = pts[0], pts[-1]
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy) or 1e-9
    best, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs((pts[i][0] - ax) * dy - (pts[i][1] - ay) * dx) / L
        if d > best:
            best, idx = d, i
    if best <= tol:
        return [pts[0], pts[-1]]
    return _dp(pts[:idx + 1], tol)[:-1] + _dp(pts[idx:], tol)


def simplify_ring(ring, tol):
    """Douglas-Peucker for a closed ring (split at the vertex farthest from vertex 0)."""
    ring = [tuple(p) for p in ring]
    if tol <= 0 or len(ring) < 6:
        return ring
    far = max(range(len(ring)), key=lambda i: math.dist(ring[i], ring[0]))
    a = _dp(ring[:far + 1], tol)
    b = _dp(ring[far:] + [ring[0]], tol)
    out = a[:-1] + b[:-1]
    return out if len(out) >= 3 else ring


def grow(ring, d):
    """CCW copy of ``ring`` pushed outward by d (mitred; keeps thin walls from collapsing)."""
    ring = ccw(clean(ring))
    return offset_inward(ring, -d) if d else ring


def buffer_line(pts, width):
    """A thin CCW polygon around an open polyline (flat caps, mitred joints)."""
    n = len(pts)
    left, right = [], []
    for i, p in enumerate(pts):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, n - 1)]
        d1 = (p[0] - a[0], p[1] - a[1]) if i > 0 else (b[0] - p[0], b[1] - p[1])
        d2 = (b[0] - p[0], b[1] - p[1]) if i < n - 1 else d1
        l1, l2 = math.hypot(*d1) or 1.0, math.hypot(*d2) or 1.0
        n1 = (-d1[1] / l1, d1[0] / l1)
        n2 = (-d2[1] / l2, d2[0] / l2)
        k = max(1 + n1[0] * n2[0] + n1[1] * n2[1], 0.45)
        ox, oy = (n1[0] + n2[0]) * width / 2 / k, (n1[1] + n2[1]) * width / 2 / k
        left.append((p[0] + ox, p[1] + oy))
        right.append((p[0] - ox, p[1] - oy))
    return ccw(left + right[::-1])


def memo(fn, q=0.25):
    cache = {}

    def f(x, y):
        key = (round(x / q), round(y / q))
        v = cache.get(key)
        if v is None:
            v = cache[key] = fn(x, y)
        return v

    return f


def make_crest(surf, height, seed, *, broken=0.5, ragged=0.9, scale=17.0, min_h=0.9):
    """Crest height function: ground + a nominal height eaten away by low-frequency
    collapse zones and a ragged high-frequency edge."""

    def f(x, y):
        s = max(surf(x, y), surf(x + 2.0, y), surf(x - 2.0, y), surf(x, y + 2.0),
                surf(x, y - 2.0))
        b = smooth((vnoise(x, y, scale, seed) - 0.42) / 0.38)
        h = height * (1.0 - broken * b)
        r = (vnoise(x, y, 2.4, seed + 7) - 0.5) * 2.0 * ragged
        return s + max(h + r, min_h)

    return f


def passage_openings(ring, other_edges, w=3.4, sill=None, head=None, kind="round"):
    """Gate passage: two openings on the ring edges that face along the passage axis.

    The axis is perpendicular to the nearest other wall edge (curtain tangent).  Returns
    {edge_index: [opening dict (world z set by the caller via ``sill``/``head``)]}.
    """
    ring = ccw(ring)
    cx, cy = centroid(ring)
    best, tx, ty = 1e18, 1.0, 0.0
    for (ax, ay), (bx, by) in other_edges:
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        if l2 < 1e-6:
            continue
        t = max(0.0, min(1.0, ((cx - ax) * dx + (cy - ay) * dy) / l2))
        d = math.hypot(cx - ax - dx * t, cy - ay - dy * t)
        if d < best and d > 1e-6:
            best, tx, ty = d, dx / math.sqrt(l2), dy / math.sqrt(l2)
    px, py = -ty, tx
    n = len(ring)
    scores = []
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        L = math.dist(a, b)
        if L < 3.0:
            continue
        nx_, ny_ = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
        scores.append((nx_ * px + ny_ * py, i, L))
    out = {}
    if len(scores) >= 2:
        for _, i, L in (max(scores), min(scores)):
            out[i] = [{"u": L / 2, "w": min(w, L - 1.4), "sill": sill, "head": head,
                       "kind": kind, "lintel": True, "rise": min(w, L - 1.4) * 0.5}]
    return out


# ------------------------------------------------------------------ site

class Site:
    """Ground, authored rock and the wall/shell recipes of one castle.

    ``data`` is the baked ``*_castle_data`` module; ``plate_fn(x, y)`` the raw (un-terraced)
    rock thickness above the sampled ground; ``uplift`` an optional authored lift of the hill
    itself where the 30 m height stack smears a narrow crag away.
    """

    def __init__(self, data, plate_fn, uplift=None, quant=1.5):
        self.D = data
        self.ground = Ground(data.DEM_X0, data.DEM_Y0, data.DEM_STEP, data.DEM)
        self.uplift = uplift
        self.plate = memo(lambda x, y: terrace(plate_fn(x, y), quant))
        # ``lifted`` is the hill under the rock plate: the authored uplift only acts where
        # the plate exists and fades out as the plate goes under the terrain, so the rock
        # fringe is always buried and never a floating rim.
        self.lifted = memo(lambda x, y: self.ground.dem(x, y) + (
            uplift(x, y) * smooth((self.plate(x, y) - 0.9) / 1.5) if uplift else 0.0))
        self.surf = memo(lambda x, y: self.lifted(x, y) + max(self.plate(x, y) - 0.9, 0.0))

    # footing is always 3.5 m under the *sampled* ground (not the authored crag)
    def base_fn(self, x, y):
        return self.ground.dem(x, y) - 3.5

    def way(self, wid):
        closed, pts = self.D.WAYS[wid]
        return pts, closed

    def ring_of(self, wid, d=0.0, line_w=1.3):
        pts, closed = self.way(wid)
        if not closed:
            return buffer_line(pts, line_w + 2 * d)
        return grow(pts, d)

    def plain_ring(self, wid):
        return ccw(clean(self.way(wid)[0]))

    def edges_of(self, ids):
        out = []
        for wid in ids:
            pts, closed = self.way(wid)
            for i in range(len(pts) if closed else len(pts) - 1):
                out.append((tuple(pts[i]), tuple(pts[(i + 1) % len(pts)])))
        return out

    def floor_of(self, ring):
        zs = sorted(self.surf(x, y) for x, y in ring)
        return zs[len(zs) // 2] + 0.1

    def rock(self, k, bounds, mats, steps=(6.0, 12.0, 24.0), salt=0):
        rock_field(k.m, self.lifted, self.plate, bounds, steps[k.lod], mats, k.lod, salt=salt)

    def prisms(self, k, ids, H, g, broken, ragged, mer, seed, *, steps=(2.6, 5.0, 9.0),
               min_lod2=4.0, line_w=1.3, tols=(0.0, 0.7, 1.8), avoid=()):
        if k.lod == 2 and H < min_lod2:
            return
        for wid in ids:
            ring = simplify_ring(self.ring_of(wid, g, line_w), tols[k.lod])
            if len(ring) < 3:
                continue
            # one crest function per group: overlapping footprints of a group then share the
            # very same crest plane (identical colour and shading, nothing to fight over)
            top = make_crest(self.surf, H, seed, broken=broken, ragged=ragged)
            tf = top
            prism_poly(k.m, ring, self.base_fn, tf, k.wall, k.top, step=steps[k.lod])
            if mer and k.lod == 0:
                merlons(k.m, ring, tf, k.top, seed=wid % 97, ground=self.surf,
                        min_height=H * 0.55, avoid=avoid)

    def shell_at(self, k, wid, thick, H, storeys, seed, *, broken=0.5, ragged=1.0,
                 extra=None, sockets=(), grow_by=0.0, scale=14.0, min_edge=5.0, ring=None):
        ring = ring if ring is not None else (
            self.ring_of(wid, grow_by) if grow_by else self.plain_ring(wid))
        fz = self.floor_of(ring)
        top = make_crest(self.surf, H, seed, broken=broken, ragged=ragged, scale=scale)
        shell(k.m, ring, thick, self.base_fn, top, k.mats, floor_z=fz, storeys=storeys,
              lod=k.lod, seed=seed, extra=extra, sockets=sockets, min_edge=min_edge)
        return ring, fz, top

    def gate_shell(self, k, wid, thick, H, seed, wall_ids, *, w=3.4, broken=0.45, ring=None,
                   head=4.4, rise=1.7):
        ring = ring if ring is not None else self.plain_ring(wid)
        fz = self.floor_of(ring)
        top = make_crest(self.surf, H, seed, broken=broken, ragged=0.9)
        extra = None
        if k.lod < 2:
            ops = passage_openings(ring, self.edges_of(wall_ids), w=w)
            extra = {}
            for i, lst in ops.items():
                for o in lst:
                    o["sill"], o["head"], o["rise"] = fz + 0.02, fz + head, rise
                extra[i] = lst
        storeys = () if k.lod == 2 else ((H * 0.55, H * 0.55 + 1.5, "rect", 0.55, 4.0, 0.2),)
        shell(k.m, ring, thick, self.base_fn, top, k.mats, floor_z=fz, storeys=storeys,
              lod=k.lod, seed=seed, extra=extra, min_edge=3.4)
        return ring, fz, top

    def low_prism(self, k, wid, H, seed, *, broken=0.4, ragged=0.5, min_h=0.7, lift=0.0,
                  steps=(2.2, 4.0, 8.0), top_mat=None, grow_by=0.0, plain=True):
        ring = self.ring_of(wid, grow_by) if (grow_by or not plain) else self.plain_ring(wid)
        top = make_crest(self.surf, H, seed, broken=broken, ragged=ragged, min_h=min_h)
        prism_poly(k.m, ring, self.base_fn, lambda x, y: top(x, y) + lift, k.wall,
                   top_mat or k.top, step=steps[k.lod])

    def piers(self, k, ring, count, seed):
        """Charred free-standing piers inside a roofless shell (LOD0/1)."""
        cx, cy = centroid(ring)
        spots = [(cx + dx, cy + dy) for dx, dy in ((-7, -2), (0, 3), (7, -1), (-3, 7), (4, -7),
                                                    (-8, 6), (9, 5))]
        placed = 0
        for q, (px, py) in enumerate(spots):
            if placed >= count:
                break
            dd, ins = ring_distance(ring, px, py)
            if not ins or dd < 3.5:
                continue
            placed += 1
            h = 4.2 + 4.5 * hash01(q * 7 + seed)
            z = self.surf(px, py)
            _box(k.m, px, py, 0.3 * q, 1.7, 1.7, self.base_fn(px, py), z + h, pick(k.wall, q))
            _box(k.m, px, py, 0.3 * q, 2.25, 2.25, z + h - 0.32, z + h, k.soot)

    def rubble_in(self, k, ring, count, seed, avoid=(), r0=1.6, r1=2.8):
        if k.lod == 2:
            return
        count = count if k.lod == 0 else max(2, count // 3)
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        placed, i = 0, 0
        taken = []
        while placed < count and i < 800:
            i += 1
            x = min(xs) + (max(xs) - min(xs)) * hash01(i * 3 + seed)
            y = min(ys) + (max(ys) - min(ys)) * hash01(i * 5 + seed * 2)
            dd, ins = ring_distance(ring, x, y)
            if not ins or dd < 2.0:
                continue
            if any(ring_distance(o, x, y)[1] for o in avoid):
                continue
            placed += 1
            r = r0 + (r1 - r0) * hash01(i * 7 + seed)
            rubble(k.m, x, y, r, 0.9 + 1.5 * hash01(i * 11 + seed), self.surf, k.rubble,
                   k.trim, seed=i * 3 + seed, lod=k.lod)
