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

Ground: the sampled terrain (HeightSource, hungary-slovakia-1944) is
flat (+/-5 m) across the castle plateau, so the walls seat on footings
6 m below the centre grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import (band_walls, convex_hull, dedupe,
                                  offset_ring, simplify, smooth_loop)
from landmark_mesh import export, material

SIZE = (95.4, 79.4)          # the ring's oriented envelope (model_placement)
BASE = -6.0                  # footings; sampled ground +/-5 m on the plateau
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
    """The courtyard-side wall face: miter offset inward, smoothed.

    The ring is smoothed first: a miter offset of the jagged mapped south
    face inverts at its deep concave bays, which would fold the courtyard
    floor fan and the inner wall across the court."""
    return smooth_loop(offset_ring(smooth_loop(ring, 5, .35), -2.4), 3, .5)


def _nearest_on_ring(ring, px, py):
    """Closest point on the ring boundary; returns (x, y, ux, uy) with the
    edge unit direction so the caller can derive the face normal."""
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


def _void(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, *, depth=.12):
    """One dark window void: a panel straddling the wall face."""
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism([(x, y, z) for x, y in plan],
            [(x, y, z + h) for x, y in plan], mat)


def ruin_band(m, ring, detail, shell, trim, dark, lod):
    """The standing wall band: constant eave, open court, void windows.

    Windows and parapet remnants are laid out on `detail`, a coarsely
    simplified copy of the ring: the true ring's jagged south face (mapped
    annex bays, every segment under 4.5 m) would otherwise carry no
    window rows on the river facade."""
    band_walls(m, ring, inner_of(ring), BASE, WALL_TOP, shell)
    # String course and cornice strips following the outer face.
    for z in (5.0, 10.2, WALL_TOP - .8):
        m.prism([(x, y, z) for x, y in offset_ring(ring, .12)],
                [(x, y, z + .55) for x, y in offset_ring(ring, .12)], trim)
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
            for z in (5.9, 11.1):
                _void(m, qx, qy, ux, uy, nx, ny, z, 1.5, 2.9, dark)
                if lod == 0:
                    # Stone lintel over each void.
                    _void(m, qx, qy, ux, uy, nx, ny, z + 2.9, 2.1, .45, trim,
                          depth=.22)
            if lod == 0:
                # Pilaster rib between the bays, full wall height.
                tb = (k + 1) / count
                if tb <= .92:
                    bx2, by2 = ax + dx * tb, ay + dy * tb
                    rx, ry, ux2, uy2 = _nearest_on_ring(ring, bx2, by2)
                    nx2, ny2 = -uy2, ux2
                    _void(m, rx, ry, ux2, uy2, nx2, ny2, 1.0, 1.0,
                          WALL_TOP - 2.6, trim, depth=.30)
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


def tower_stumps(m, lod, shell, trim, dark):
    """Four square corner towers with broken, un-roofed tops.

    Two stacked stages: the lower shaft to ~60% of the stump, then a
    slightly inset upper stage whose top ring is jagged per corner, so
    no tower reads as an intact box (photochrome c. 1870)."""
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
        m.prism(upper, [(cx + (x - cx) * .97, cy + (y - cy) * .97,
                         top + jag * (_hash(k * 4 + i) - .5))
                        for i, (x, y, _) in enumerate(upper)], shell)
        if lod >= 2:
            continue
        # Corner pilaster strips on the lower stage and a cornice band.
        if lod == 0:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    m.block(cx + sx * (hw - .45), cy + sy * (hw - .45), BASE,
                            1.3, 1.3, mid - BASE, trim)
        m.prism([(cx - hw - .2, cy - hw - .2, mid - .6),
                 (cx + hw + .2, cy - hw - .2, mid - .6),
                 (cx + hw + .2, cy + hw + .2, mid - .6),
                 (cx - hw - .2, cy + hw + .2, mid - .6)],
                [(x, y, mid + .1) for x, y, _ in
                 [(cx - hw - .2, cy - hw - .2, 0), (cx + hw + .2, cy - hw - .2, 0),
                  (cx + hw + .2, cy + hw + .2, 0), (cx - hw - .2, cy + hw + .2, 0)]],
                trim)
        # Slit voids on the outer two faces of each tower.
        for face_i, (nx, ny) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
            if _hash(k * 9 + face_i) < .5:
                continue
            fx, fy = cx + nx * (hw + .06), cy + ny * (hw + .06)
            for z in (7.0, 12.5, top - 6.5):
                _void(m, fx, fy, -ny, nx, nx, ny, z, 1.0, 1.9, dark)


def court_floor(m, inner, court):
    """Open courts floored at grade (centroid fan, Hluboka precedent)."""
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
        tri((ccx, ccy, .3), (p[0], p[1], .3), (q[0], q[1], .3))
        tri((p[0], p[1], BASE), (q[0], q[1], BASE), (q[0], q[1], .3))
        tri((p[0], p[1], BASE), (q[0], q[1], .3), (p[0], p[1], .3))
    m.add(v, f, court)


def rubble(m, lod, rock):
    """Fallen masonry inside the courts near the south wall."""
    if lod >= 2:
        return
    for i in range(9):
        x = -20.0 + 44.0 * _hash(i * 11 + 5)
        y = -22.0 - 9.0 * _hash(i * 13 + 7)
        w = 1.2 + 2.4 * _hash(i * 17 + 3)
        h = .7 + 1.6 * _hash(i * 19 + 9)
        ang = math.tau * _hash(i * 23 + 1)
        ca, sa = math.cos(ang), math.sin(ang)
        plan = [(x + dx * ca - dy * sa, y + dx * sa + dy * ca)
                for dx, dy in ((-w / 2, -w / 3), (w / 2, -w / 3),
                               (w / 2, w / 3), (-w / 2, w / 3))]
        m.prism([(px, py, .1) for px, py in plan],
                [(px, py, .1 + h) for px, py in plan], rock)


def build(mesh, lod):
    shell = material("Ruin wall shell", (.76, .73, .66), .93, double_sided=True)
    trim = material("Ruin cornice", (.64, .60, .52), .92)
    dark = material("Window void", (.10, .09, .08), .95)
    court = material("Courtyard grade", (.48, .45, .38), .96)
    rock = material("Fallen masonry", (.60, .57, .50), .95)

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.6))[lod]
    # Clockwise for offset_ring (outward positive).
    if _signed_area(ring) > 0:
        ring = ring[::-1]
    detail = ring if _signed_area(simplify(base_ring, 3.2)) < 0 else \
        simplify(base_ring, 3.2)[::-1]

    ruin_band(mesh, ring, detail, shell, trim, dark, lod)
    tower_stumps(mesh, lod, shell, trim, dark)
    court_floor(mesh, inner_of(ring), court)
    rubble(mesh, lod, rock)


if __name__ == "__main__":
    export("bratislava-ruin", SIZE, build, grade=(0, -30))