"""Bratislava Castle, the roofless royal palace ruin (spec 0010 R24).

way/8160490 in the pinned Slovakia extract ("Kralovsky palace na
Bratislavskom hrade", historic=castle; the ring is the palace footprint,
a ~95 x 79 m rectangle bearing 79.6 deg with mapped annex jags on the
south face).  1944 state: a roofless ruin.  The great fire of 28 May
1811 destroyed the roofs and interiors (Maria Theresa rebuilt the palace
1760-66 and it burned again in 1811); the castle stayed a shell for over
a century and was only roofed again in the 1953-68 restoration
(Wikipedia, Bratislava Castle).  So the model is the standing wall band
with open courts, window voids instead of floors, broken parapets and
the four corner tower stumps -- no roofs, no floors above grade.

The pre-fire palace was a four-wing range around two courts; after 1811
only the external walls and corner towers survived, which is what the
PD photochrome (c. 1870, File:Bratislava hrad ~1870) shows: high blank
wall faces with window rows and four corner stubs, the south-west
Crown Tower the tallest.  Tower stump heights (18-23 m) are read off
that photograph; the restored towers reach 47 m only after 1953-68.

Round 39 (wave 39A, model-only polish): weathered pale warm limestone
plaster/ashlar replaces the chalky shell; carved window architraves,
sills and soot-stained reveals; a heavier corbelled cornice; an inner
courtyard arcade of piers and arches; richer jagged parapet crests with
charred copings; larger fallen-masonry heaps; and a deep -20 m battered
hill retaining skirt with a 0.30 m proud weathered plinth at grade.  No
roofs, dormers or cupolas of any kind are added.

Ground: the sampled terrain (HeightSource, hungary-slovakia-1944) is
flat (+/-5 m) across the castle plateau, so the walls seat on footings
20 m below the centre grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import (band_walls, convex_hull, dedupe,
                                  offset_ring, simplify, smooth_loop)
from landmark_mesh import export, material

SIZE = (95.4, 79.4)          # the ring's oriented envelope (model_placement)
BASE = -20.0                 # deep hill footings; sampled ground +/-5 m on the plateau
WALL_TOP = 15.0              # surviving wall band height (photochrome read)

# way/8160490 in the ring's oriented-envelope frame (origin = envelope
# centre, +X along the long edge, bearing 79.6 deg), metres, rounded.
RING = [(-47.7, -39.7), (-47.5, -29.1), (-46.9, -28.8), (-41.6, 31.6),
        (-40.9, 39.0), (-40.8, 39.7), (-33.1, 38.4), (-19.6, 36.4),
        (2.0, 32.7), (10.1, 31.4), (13.4, 30.9), (14.4, 30.8),
        (15.2, 38.6), (16.3, 39.7), (29.1, 37.6), (42.7, 35.4),
        (43.4, 33.9), (42.1, 26.2), (43.4, 25.9), (46.6, 25.4),
        (47.7, 25.2), (46.4, 17.9), (38.4, -28.9), (37.3, -35.4),
        (29.9, -35.6), (7.7, -36.2), (7.6, -37.0), (2.2, -37.2),
        (2.2, -38.1), (-0.1, -38.0), (-0.1, -38.3), (-3.8, -38.4),
        (-9.1, -38.5), (-9.2, -37.3), (-13.0, -37.1), (-13.0, -37.4),
        (-14.8, -37.4), (-14.8, -36.5), (-37.2, -36.9), (-37.8, -39.5)]

# The four corner tower stumps: centre, footprint, stump top.  The
# south-west Crown Tower stands tallest (photochrome c. 1870); the
# restored 47 m Crown Tower dates to 1953-68 and is NOT modelled.
TOWERS = [((-43.0, -35.0), 10.0, 23.0),    # SW, the Crown Tower stub
          ((-37.0, 35.5), 9.5, 19.5),      # NW
          ((39.5, 31.5), 9.5, 20.5),       # NE
          ((35.0, -30.0), 9.0, 18.0)]      # SE


def _hash(i):
    """Deterministic 0..1 jitter per bucket index (no RNG state)."""
    return (math.sin(i * 12.9898) * 43758.5453) % 1.0


def _signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring)))


def inner_of(ring):
    """The courtyard-side wall face: miter offset inward, smoothed."""
    return smooth_loop(offset_ring(smooth_loop(ring, 5, .35), -2.4), 3, .5)


def _nearest_on_ring(ring, px, py):
    """Closest point on the ring boundary; returns (x, y, ux, uy)."""
    best, bx, by = float("inf"), ring[0][0], ring[0][1]
    bdx, bdy = 1.0, 0.0
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i]
        dx, dy = ring[(i + 1) % n][0] - ax, ring[(i + 1) % n][1] - ay
        l2 = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2)) if l2 \
            else 0.0
        qx, qy = ax + dx * t, ay + dy * t
        d2 = (px - qx) ** 2 + (py - qy) ** 2
        if d2 < best:
            best, bx, by = d2, qx, qy
            l = math.sqrt(l2) or 1.0
            bdx, bdy = dx / l, dy / l
    return bx, by, bdx, bdy


def _wall_block(m, cx, cy, u0, u1, ux, uy, nx, ny, off0, off1, z0, z1, mat):
    plan = [(cx + ux * u + nx * o, cy + uy * u + ny * o)
            for u, o in ((u0, off0), (u1, off0), (u1, off1), (u0, off1))]
    m.prism([(x, y, z0) for x, y in plan], [(x, y, z1) for x, y in plan], mat)


def _ring_band(m, ring, d_out, d_in, z0, z1, mat):
    """Narrow annular ledge (cornice/plinth), never a full interior slab."""
    outer = offset_ring(ring, d_out)
    inner = offset_ring(ring, d_in)
    band_walls(m, outer, inner, z0, z1, mat)
    n = len(outer)
    v, f = [], []
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        c, d = inner[(i + 1) % n], inner[i]
        base = len(v)
        v.extend([(a[0], a[1], z1), (b[0], b[1], z1),
                  (c[0], c[1], z1), (d[0], d[1], z1)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def _ruin_window(m, cx, cy, ux, uy, nx, ny, z, w, h, void, trim, soot, lod, *,
                 arched=True):
    """Carved architrave, sill and soot-stained reveal round a dark opening."""
    hw = w * 0.5
    if arched:
        r = hw
        spring = z + h - r
        n = 4 if lod == 0 else 3
        arc = [(hw * math.cos(math.pi * i / n), spring + r * math.sin(math.pi * i / n))
               for i in range(n + 1)]
        outline = [(-hw, z), (hw, z)] + arc
    else:
        outline = [(-hw, z), (hw, z), (hw, z + h), (-hw, z + h)]
    # Dark opening, set just proud of the face.
    pts = [(cx + ux * u + nx * 0.035, cy + uy * u + ny * 0.035, zz)
           for u, zz in outline]
    m.add(pts, [tuple(range(len(pts)))], void)
    if lod >= 2:
        return
    # Reveal jambs give the void real depth (soot-stained).
    _wall_block(m, cx, cy, -hw - 0.34, -hw, ux, uy, nx, ny, 0.02, 0.30,
                z, spring if arched else z + h, soot)
    _wall_block(m, cx, cy, hw, hw + 0.34, ux, uy, nx, ny, 0.02, 0.30,
                z, spring if arched else z + h, soot)
    _wall_block(m, cx, cy, -hw - 0.48, hw + 0.48, ux, uy, nx, ny, 0.02, 0.58,
                z - 0.32, z, trim)
    if lod == 1:
        return
    # Carved architrave / lintel.
    if arched:
        for a, b in zip(arc, arc[1:]):
            m.beam((cx + ux * a[0] + nx * 0.33, cy + uy * a[0] + ny * 0.33, a[1]),
                   (cx + ux * b[0] + nx * 0.33, cy + uy * b[0] + ny * 0.33, b[1]),
                   0.30, trim)
    else:
        m.beam((cx - ux * (hw + 0.2) + nx * 0.33, cy - uy * (hw + 0.2) + ny * 0.33, z + h),
               (cx + ux * (hw + 0.2) + nx * 0.33, cy + uy * (hw + 0.2) + ny * 0.33, z + h),
               0.32, trim)


def _corbel_table(m, ring, z0, mat, lod):
    """Projecting corbel blocks under the crowning cornice."""
    if lod >= 2:
        return
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 2.0:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux
        count = max(1, int(length / (2.2 if lod == 0 else 4.0)))
        for k in range(count):
            t = (k + .5) / count
            x, y = ax + dx * t, ay + dy * t
            m.block(x + nx * 0.28, y + ny * 0.28, z0,
                    0.38, 0.38, 0.55, mat, top=(0.50, 0.50))


def _arcade(m, inner, court, shell, trim, soot, lod):
    """Inner-court arcade: piers, round arches and a walk band."""
    if lod >= 2:
        return
    cx0 = sum(p[0] for p in inner) / len(inner)
    cy0 = sum(p[1] for p in inner) / len(inner)
    n = len(inner)
    for i in range(n):
        ax, ay = inner[i]
        bx, by = inner[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 3.5:
            continue
        ux, uy = dx / length, dy / length
        # Inward (court-side) normal: pick the sign pointing at the centroid.
        nx, ny = -uy, ux
        mx, my = 0.5 * (ax + bx), 0.5 * (ay + by)
        if (cx0 - mx) * nx + (cy0 - my) * ny < 0:
            nx, ny = -nx, -ny
        bays = max(1, int(length / (6.5 if lod == 0 else 9.0)))
        bw = length / bays
        for k in range(bays):
            u0 = k * bw
            u1 = (k + 1) * bw
            uc = 0.5 * (u0 + u1)
            # Oriented pier at the bay boundary.
            if k == 0:
                _wall_block(m, ax, ay, u0 - 0.36, u0 + 0.36, ux, uy, nx, ny,
                            -0.10, 0.62, 0.0, 5.4, trim)
            _wall_block(m, ax, ay, u1 - 0.36, u1 + 0.36, ux, uy, nx, ny,
                        -0.10, 0.62, 0.0, 5.4, trim)
            # Round-arched dark bay on the wall face.
            r = min(bw * 0.36, 1.85)
            spring = 3.2
            nseg = 6 if lod == 0 else 3
            pts = [(uc - r, 0.75), (uc + r, 0.75)]
            for j in range(nseg + 1):
                a = math.pi * j / nseg
                pts.append((uc + r * math.cos(a), spring + r * math.sin(a)))
            panel = [(ax + ux * u + nx * 0.045, ay + uy * u + ny * 0.045, zz)
                     for u, zz in pts]
            m.add(panel, [tuple(range(len(panel)))], soot)
            if lod == 0:
                for a, b in zip(pts[2:], pts[3:]):
                    m.beam((ax + ux * a[0] + nx * 0.20, ay + uy * a[0] + ny * 0.20, a[1]),
                           (ax + ux * b[0] + nx * 0.20, ay + uy * b[0] + ny * 0.20, b[1]),
                           0.24, trim)
            # Spandrel wall band over the arcade.
            _wall_block(m, ax, ay, u0, u1, ux, uy, nx, ny, 0.02, 0.30,
                        spring + r, 5.6, shell)


def ruin_band(m, ring, detail, shell, trim, soot, dark, ledge, lod):
    """The standing wall band: constant eave, open court, void windows."""
    base_outer = offset_ring(ring, 0.45)
    base_low = offset_ring(ring, -5.0)
    m.prism([(x, y, BASE) for x, y in base_low],
            [(x, y, 0.0) for x, y in base_outer], shell)
    band_walls(m, ring, inner_of(ring), BASE, WALL_TOP, shell)
    # Battered weathered plinth at grade (a 0.30 m ledge, not a floor slab).
    _ring_band(m, ring, 0.30, 0.0, 0.0, 2.4, ledge)
    # String courses and a deep crowning cornice following the outer face.
    for z, d, h in ((4.9, .20, .55), (10.0, .22, .60), (13.7, .38, 1.0)):
        _ring_band(m, ring, d, max(0.0, d - 0.35), z, z + h, ledge)
    _corbel_table(m, ring, 13.55, trim, lod)
    if lod >= 2:
        return
    # Window rows follow the ideal facade lines (the convex hull of the
    # ring) but are projected onto the true ring boundary, so every void
    # sits on a real wall face even across the jagged mapped annex bays.
    hull = convex_hull(detail)
    n = len(hull)
    for i in range(n):
        ax, ay = hull[i]
        bx, by = hull[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 8.0:
            continue
        count = max(1, round(length / 7.0))
        for k in range(count):
            t = (k + .5) / count
            if t < .10 or t > .90:
                continue                      # keep clear of the corner towers
            px, py = ax + dx * t, ay + dy * t
            qx, qy, ux, uy = _nearest_on_ring(ring, px, py)
            nx, ny = -uy, ux                  # outward for the CW ring
            rows = (2.1, 5.9, 11.1) if lod == 0 else (5.9, 11.1)
            for z in rows:
                _ruin_window(m, qx, qy, ux, uy, nx, ny, z, 1.5, 2.9,
                             dark, trim, soot, lod)
            if lod == 0:
                # Pilaster rib between the bays, full wall height.
                tb = (k + 1) / count
                if tb <= .92:
                    bx2, by2 = ax + dx * tb, ay + dy * tb
                    rx, ry, ux2, uy2 = _nearest_on_ring(ring, bx2, by2)
                    nx2, ny2 = -uy2, ux2
                    m.block(rx + nx2 * 0.24, ry + ny2 * 0.24, 0.0,
                            0.70, 0.70, WALL_TOP - 2.4, trim)
    if lod == 0:
        # Broken parapet remnants: irregular chunks standing on the eave,
        # missing entirely over some bays where the wall crumbled away.
        nd = len(detail)
        for i in range(nd):
            ax, ay = detail[i]
            bx, by = detail[(i + 1) % nd]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            if length < 3.0 or _hash(i * 3 + 1) < .30:
                continue
            ux, uy = dx / length, dy / length
            nx, ny = -uy, ux
            cut = .30 + .40 * _hash(i * 7 + 2)
            rise = 1.0 + 2.2 * _hash(i * 5 + 3)
            t0, t1 = (1 - cut) / 2, (1 + cut) / 2
            corners = [(t0, -1), (t1, -1), (t1, 1), (t0, 1)]
            lower = [(ax + ux * length * t + nx * .12,
                      ay + uy * length * t + ny * .12, WALL_TOP - .3)
                     for t, _ in corners]
            upper = [(x + nx * e * 1.0, y + ny * e * 1.0,
                      WALL_TOP + rise * (.6 + .5 * _hash(i * 11 + int(e + 1))))
                     for (x, y, _), (t, e) in zip(lower, corners)]
            m.prism(lower, upper, shell)


def tower_stumps(m, lod, shell, trim, soot, dark):
    """Four square corner towers with broken, un-roofed tops."""
    for k, ((cx, cy), w, top) in enumerate(TOWERS):
        hw = w / 2
        mid = BASE + (top - BASE) * .58
        lower = [(cx - hw, cy - hw, BASE), (cx + hw, cy - hw, BASE),
                 (cx + hw, cy + hw, BASE), (cx - hw, cy + hw, BASE)]
        m.prism(lower, [(x, y, mid) for x, y, _ in lower], shell)
        hw2 = hw * .93
        upper = [(cx - hw2, cy - hw2, mid), (cx + hw2, cy - hw2, mid),
                 (cx + hw2, cy + hw2, mid), (cx - hw2, cy + hw2, mid)]
        jag = (2.6, 1.4)[min(lod, 1)]
        crest = [(cx + (x - cx) * .97, cy + (y - cy) * .97,
                  top + jag * (_hash(k * 4 + i) - .5))
                 for i, (x, y, _) in enumerate(upper)]
        m.prism(upper, crest, shell)
        if lod == 0:
            for i in range(4):
                a, b = crest[i], crest[(i + 1) % 4]
                m.beam(a, b, 0.30, soot)
        if lod >= 2:
            continue
        # Corner pilaster strips, string courses and a battered plinth.
        for z in (4.0, 9.0, 14.0):
            m.prism([(cx - hw - .18, cy - hw - .18, z), (cx + hw + .18, cy - hw - .18, z),
                     (cx + hw + .18, cy + hw + .18, z), (cx - hw - .18, cy + hw + .18, z)],
                    [(cx - hw - .18, cy - hw - .18, z + .45),
                     (cx + hw + .18, cy - hw - .18, z + .45),
                     (cx + hw + .18, cy + hw + .18, z + .45),
                     (cx - hw - .18, cy + hw + .18, z + .45)], trim)
        if lod == 0:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    m.block(cx + sx * (hw - .45), cy + sy * (hw - .45), BASE,
                            1.3, 1.3, mid - BASE, trim)
        # Soot-stained openings on the outer faces.
        for face_i, (nx, ny) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
            if _hash(k * 9 + face_i) < .5:
                continue
            fx, fy = cx + nx * (hw + .06), cy + ny * (hw + .06)
            for z in (3.2, 8.2, 13.2, top - 6.5):
                _ruin_window(m, fx, fy, -ny, nx, nx, ny, z, 1.0, 1.9,
                             dark, trim, soot, lod)


def court_floor(m, inner, court, base=None):
    """Open courts floored at grade (centroid fan, Hluboka precedent)."""
    base = BASE if base is None else base
    ccx = sum(p[0] for p in inner) / len(inner)
    ccy = sum(p[1] for p in inner) / len(inner)
    v, f = [], []

    def tri(a, b, c):
        base = len(v)
        v.extend([a, b, c])
        f.append((base, base + 1, base + 2))
    n = len(inner)
    for i in range(n):
        p, q = inner[i], inner[(i + 1) % n]
        tri((ccx, ccy, .3), (q[0], q[1], .3), (p[0], p[1], .3))
        tri((p[0], p[1], base), (q[0], q[1], base), (q[0], q[1], .3))
        tri((p[0], p[1], base), (q[0], q[1], .3), (p[0], p[1], .3))
    m.add(v, f, court)


def rubble(m, lod, rock, trim, shell, soot):
    """Fallen masonry heaps inside the courts near the south wall."""
    if lod >= 2:
        return
    count = 40 if lod == 0 else 14
    for i in range(count):
        x = -30.0 + 62.0 * _hash(i * 11 + 5)
        y = -27.0 + 40.0 * _hash(i * 13 + 7)
        w = 1.4 + 4.2 * _hash(i * 17 + 3)
        h = .6 + 2.6 * _hash(i * 19 + 9)
        ang = math.tau * _hash(i * 23 + 1)
        ca, sa = math.cos(ang), math.sin(ang)
        plan = [(x + dx * ca - dy * sa, y + dx * sa + dy * ca)
                for dx, dy in ((-w / 2, -w / 3), (w / 2, -w / 3),
                               (w / 2, w / 3), (-w / 2, w / 3))]
        heap_mat = rock if i % 4 else soot
        m.prism([(px, py, .30) for px, py in plan],
                [(px, py, .30 + h) for px, py in plan], heap_mat)
        if lod == 0 and i % 3 == 0:
            # A tumbled ashlar block at the heap edge.
            m.block(x + w * .35, y - w * .15, .30 + h * .55,
                    w * .45, w * .30, h * .40, trim)
    if lod == 0:
        # Two fallen columns lying in the court.
        for i, (x, y, ang) in enumerate(((-12.0, -22.0, .5), (8.0, -19.0, -.9))):
            a = (x - 2.2 * math.cos(ang), y - 2.2 * math.sin(ang), .85)
            b = (x + 2.2 * math.cos(ang), y + 2.2 * math.sin(ang), .85)
            m.beam(a, b, .72, shell, sides=8)
            m.block(a[0], a[1], .3, .95, .95, .75, trim)
            m.block(b[0], b[1], .3, .95, .95, .75, trim)
        # Charred roof beams and broken slab fragments on the court floor.
        for j in range(7):
            x = -26.0 + 50.0 * _hash(j * 29 + 7)
            y = -24.0 + 38.0 * _hash(j * 31 + 11)
            ang = math.tau * _hash(j * 37 + 3)
            ln = 2.5 + 5.0 * _hash(j * 41 + 5)
            p0 = (x - math.cos(ang) * ln / 2, y - math.sin(ang) * ln / 2, .55)
            p1 = (x + math.cos(ang) * ln / 2, y + math.sin(ang) * ln / 2, .55)
            m.beam(p0, p1, .30, soot)
        for j in range(5):
            x = -20.0 + 44.0 * _hash(j * 43 + 9)
            y = -22.0 + 36.0 * _hash(j * 47 + 13)
            ang = math.tau * _hash(j * 53 + 1)
            ca, sa = math.cos(ang), math.sin(ang)
            plan = [(x + u * ca - v * sa, y + u * sa + v * ca)
                    for u, v in ((-2.0, -1.4), (2.0, -1.4), (2.0, 1.4), (-2.0, 1.4))]
            m.prism([(px, py, .32) for px, py in plan],
                    [(px, py, .55) for px, py in plan], trim)


def court_stubs(m, shell, trim, soot, lod):
    """Broken inner partition-wall stubs and cross walls in the open court."""
    if lod >= 2:
        return
    stubs = [(-24.0, -12.0, 0.35, 7.0, 3.6),
             (-6.0, -18.0, -0.20, 5.0, 2.4),
             (11.0, -12.0, 0.55, 8.0, 5.5),
             (21.0, 6.0, -0.45, 6.0, 2.8),
             (-12.0, 10.0, 0.15, 7.0, 4.6),
             (-29.0, 2.0, -0.60, 5.0, 2.2)]
    for i, (x, y, ang, length, height) in enumerate(stubs):
        ca, sa = math.cos(ang), math.sin(ang)
        hw = 0.72
        plan = [(x + u * ca - v * sa, y + u * sa + v * ca)
                for u, v in ((-length / 2, -hw), (length / 2, -hw),
                             (length / 2, hw), (-length / 2, hw))]
        lo = [(px, py, 0.30) for px, py in plan]
        hi = [(px, py, max(0.9, height + 0.9 * (_hash(i * 7 + 2) - 0.5)))
              for px, py in plan]
        m.prism(lo, hi, shell)
        if lod == 0:
            m.prism([(px, py, hi[i2][2] - 0.16) for i2, (px, py) in enumerate(plan)],
                    [(px, py, hi[i2][2]) for i2, (px, py) in enumerate(plan)], soot)


def build(mesh, lod):
    shell = material("Ruin limestone", (.455, .415, .335), .93)
    trim = material("Ruin carved stone", (.390, .350, .285), .90)
    soot = material("Ruin soot stone", (.180, .162, .138), .96)
    dark = material("Window void", (.035, .033, .031), .98, double_sided=True)
    court = material("Courtyard earth", (.120, .108, .086), .97, double_sided=True)
    rock = material("Fallen masonry", (.325, .300, .255), .96)
    ledge = material("Ruin cornice ledge", (.390, .350, .285), .90, double_sided=True)

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.6))[lod]
    # Clockwise for offset_ring (outward positive).
    if _signed_area(ring) > 0:
        ring = ring[::-1]
    detail = ring if _signed_area(simplify(base_ring, 3.2)) < 0 else \
        simplify(base_ring, 3.2)[::-1]

    ruin_band(mesh, ring, detail, shell, trim, soot, dark, ledge, lod)
    tower_stumps(mesh, lod, shell, trim, soot, dark)
    court_floor(mesh, inner_of(ring), court)
    _arcade(mesh, inner_of(ring), court, shell, trim, soot, lod)
    court_stubs(mesh, shell, trim, soot, lod)
    rubble(mesh, lod, rock, trim, shell, soot)


if __name__ == "__main__":
    export("bratislava-ruin", SIZE, build, grade=(0, -30))
