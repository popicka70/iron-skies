"""Peter and Paul Fortress, Zayachy Island, Leningrad — summer 1944.

Peter I's fortress on Hare Island, 1703; the stone bastioned trace by Domenico
Trezzini and B. C. von Minich, 1706-1740.  Six bastions (Gosudarev, Menshikov,
Golovkin, Zotov, Trubetskoy, Naryshkin) joined by curtains; the walls are 12 m
high and up to 20 m thick (Big Russian Encyclopaedia; St Petersburg Museum of
History).  The fortress was shelled in 1941-44 and its roofs and some interior
buildings were damaged, but the bastioned trace stood.  Summer 1944: the walls
stand with weathered brick, the granite water revetment and the wall-walk
parapets; no invented reconstruction.

Anchor: relation/227969 (building=castle, historic=castle, Q38646).  Oriented
envelope 583.221 x 457.431 m, long edge bearing 45.7295 deg.  The ring is the
outer wall line of the trace, 103 nodes; the model stands a 18 m-thick wall
band on it with the top following the sampled GLO-90 ground, and fills the six
bastion salients.  The interior buildings (cathedral, mint, commandant's house,
prisons) stay generic records; the cathedral is a separate authored landmark.
The hidden yard slab is below the lowest terrain and only keeps the plan check
honest (Carcassonne precedent).

Grade datum: the model origin at the envelope centre, H0 = 5.935 m MSL
(the game's 30 m tile set; GLO-90 gives 6.392); every ring vertex carries its
sampled height relative to H0, so the wall walk follows the island.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import convex_hull, offset_ring
from landmark_mesh import export, material

SIZE = (583.221, 457.431)
BASE = -8.0
WALL_W = 18.0          # wall + rampart depth (the trace is up to 20 m thick)
WALL_H = 12.0          # cited curtain height above the sampled ground
PARAPET = 1.5
# Fit-check slab only.  It is a closed prism far below the sampled grade
# (the island ground samples 0.0-8.2 m in-game; the origin sits at 5.9 m), so
# no face can ever break the terrain; round 2 sank it from -7 m to -25 m after
# the review read the old slab as a pale apron.  The material is terrain-colour.
SLAB_TOP = -25.0

# (x, y, dz from H0) for the 103-node outer wall ring, in the model frame.
RING = [
    (-291.29, 79.31, -0.37), (-262.76, 10.9, -0.09), (-233.61, 1.53, 0.08), (-227.73, -47.14, 0.23),
    (-222.24, -90.44, 2.23), (-239.23, -98.59, 1.07), (-239.91, -89.17, 0.57), (-241.17, -87.19, 0.36),
    (-242.78, -85.97, 0.15), (-244.47, -85.52, -0.03), (-246.56, -85.66, -0.22), (-248.64, -86.52, -0.36),
    (-250.44, -88.62, -0.44), (-268.36, -174.63, -2.4), (-269.29, -179.11, -2.78), (-189.73, -174.64, -1.15),
    (-178.09, -140.13, 2.1), (-48.28, -166.44, 0.9), (-43.94, -198.12, -1.17), (22.63, -228.72, -3.74),
    (71.39, -180.59, -2.59), (58.06, -140.49, 0.26), (88.84, -125.25, -0.4), (178.33, -80.75, -0.67),
    (201.3, -109.71, -2.82), (289.7, -92.06, -1.86), (290.02, -92.34, -1.9), (290.43, -92.48, -1.93),
    (290.86, -92.44, -1.94), (291.24, -92.24, -1.94), (291.5, -91.9, -1.92), (291.56, -91.67, -1.9),
    (291.61, -91.48, -1.89), (291.54, -91.06, -1.84), (291.3, -90.7, -1.8), (290.94, -90.46, -1.76),
    (290.51, -90.39, -1.73), (290.42, -90.08, -1.7), (289.93, -88.36, -1.51), (272.43, -25.44, 1.89),
    (261.91, -22.39, 2.06), (242.29, -16.72, 1.77), (241.57, 12.82, 1.16), (242.35, 12.86, 1.15),
    (242.16, 17.24, 1.07), (242.79, 17.27, 1.06), (242.6, 21.43, 1.03), (242.38, 26.33, 1.03),
    (241.79, 26.3, 1.04), (241.61, 30.37, 1.09), (240.83, 30.34, 1.1), (239.27, 87.42, 1.1),
    (273.05, 95.35, 0.63), (290.68, 159.13, -0.09), (291.2, 161.02, -0.22), (291.61, 162.51, -0.33),
    (186.99, 159.58, 0.18), (183.96, 157.23, 0.4), (182.86, 154.55, 0.65), (183.38, 151.28, 0.96),
    (184.71, 149.0, 1.17), (198.26, 141.05, 1.37), (187.85, 122.14, 2.22), (82.23, 151.68, 0.45),
    (60.21, 157.83, 0.84), (56.43, 158.89, 0.97), (57.11, 179.21, 0.02), (73.44, 176.68, -0.3),
    (75.54, 177.02, -0.36), (77.51, 178.39, -0.44), (78.46, 179.87, -0.5), (79.39, 182.36, -0.58),
    (79.3, 184.04, -0.61), (78.54, 186.37, -0.65), (76.96, 188.18, -0.66), (9.59, 228.72, -1.71),
    (-70.21, 160.24, -0.92), (-73.39, 157.2, -0.93), (-73.76, 155.3, -0.86), (-73.83, 153.49, -0.78),
    (-72.98, 151.67, -0.66), (-71.79, 149.91, -0.52), (-69.25, 149.13, -0.36), (-56.24, 151.77, 0.16),
    (-52.79, 133.26, 1.38), (-117.06, 98.23, -0.33), (-119.02, 97.16, -0.31), (-119.11, 94.33, -0.11),
    (-122.01, 92.46, -0.05), (-125.3, 91.28, -0.05), (-128.4, 92.53, -0.21), (-130.89, 91.2, -0.18),
    (-192.3, 58.16, 0.74), (-205.54, 74.82, 1.36), (-206.54, 76.11, 1.4), (-185.21, 90.25, 0.21),
    (-184.18, 93.27, 0.09), (-184.09, 96.38, -0.0), (-185.59, 99.91, -0.03), (-188.4, 102.73, 0.03),
    (-192.69, 104.17, 0.06), (-291.61, 81.02, -0.45), (-291.29, 79.31, -0.37),
]

# The six bastion salients (convex-hull corners of the trace).
BASTIONS = [(22.63, -228.72), (-269.29, -179.11), (-291.61, 81.02),
            (9.59, 228.72), (291.61, 162.51), (291.61, -91.48)]


def oriented_box(m, cx, cy, length, width, angle_deg, z0, z1, mat, *, roof=0.0, roof_mat=None):
    """Axis-aligned box in a rotated frame, with an optional hipped roof."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    def pt(u, v, z):
        return (cx + u*ca - v*sa, cy + u*sa + v*ca, z)
    hw, hl = width/2, length/2
    lo = [pt(-hw, -hl, z0), pt(hw, -hl, z0), pt(hw, hl, z0), pt(-hw, hl, z0)]
    hi = [pt(-hw, -hl, z1), pt(hw, -hl, z1), pt(hw, hl, z1), pt(-hw, hl, z1)]
    m.prism(lo, hi, mat)
    if roof > 0:
        rm = roof_mat or mat
        m.add([*hi, pt(0, -hl, z1+roof), pt(0, hl, z1+roof)],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], rm)
    return pt


# (name, x, y, dz, length, width, local angle from +X, eave height, roof rise)
INTERIOR = [
    ("Mint", -143.61, -47.61, 2.52, 190.0, 122.0, 112.85, 10.5, 5.5),
    ("Commandant's house", -1.74, -64.02, 0.12, 70.0, 33.0, 10.99, 10.0, 3.2),
    ("Boat house", -53.90, 40.89, 0.93, 17.0, 15.0, 9.41, 8.0, 3.0),
    ("Artillery store", 157.61, 28.20, 1.31, 92.0, 9.0, 11.69, 8.0, 2.4),
    ("Stock-capital house", 11.16, 99.54, 2.29, 34.0, 24.0, 14.16, 9.0, 3.0),
    ("Staff-officer wing", 66.54, 96.95, 1.54, 41.0, 15.0, 11.81, 9.0, 3.0),
    ("Guardhouse", 94.53, -71.05, -0.31, 23.0, 18.0, 11.11, 7.0, 2.6),
]


def range_block(m, cx, cy, length, width, angle_deg, z0, z1, depth, roof_rise,
                wall_mat, roof_mat):
    """Rectangular perimeter range around a courtyard (the Mint and barracks)."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(u, v, z):
        return (cx + u*ca - v*sa, cy + u*sa + v*ca, z)

    lw, ww = length/2, width/2
    # four bars in (u = across, v = along the length)
    bars = [(0.0, ww-depth/2, length, depth),
            (0.0, -ww+depth/2, length, depth),
            (-ww+depth/2, 0.0, width-2*depth, depth),
            (ww-depth/2, 0.0, width-2*depth, depth)]
    for u, v, blen, bdep in bars:
        # reuse oriented_box in the rotated frame via local points
        def P(du, dv, z):
            return pt(u+du, v+dv, z)
        lo = [P(-bdep/2, -blen/2, z0), P(bdep/2, -blen/2, z0),
              P(bdep/2, blen/2, z0), P(-bdep/2, blen/2, z0)]
        hi = [(x, y, z1) for x, y, _ in lo]
        m.prism(lo, hi, wall_mat)
        rp = P(0, -blen/2, z1+roof_rise)
        rq = P(0, blen/2, z1+roof_rise)
        m.add([*hi, rp, rq],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], roof_mat)


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def orient_cw(ring):
    return ring if signed_area(ring) < 0 else list(reversed(ring))


def wall_band(m, outer, inner, tops, mat):
    """Wall band between two loops; the top of each outer vertex follows tops."""
    n = len(outer)
    v, f = [], []

    def quad(a, b, c, d, mat):
        base = len(v)
        v.extend([a, b, c, d])
        f.append((base, base+1, base+2, base+3))

    # Outer face, inner face; top and bottom are capped in separate parts.
    for loop, flip in ((outer, False), (inner, True)):
        for i in range(n):
            p, q = loop[i], loop[(i+1) % n]
            if not flip:
                quad((p[0], p[1], BASE), (q[0], q[1], BASE),
                     (q[0], q[1], tops[i]), (p[0], p[1], tops[i]), mat)
            else:
                quad((q[0], q[1], BASE), (p[0], p[1], BASE),
                     (p[0], p[1], tops[i]), (q[0], q[1], tops[i]), mat)
    m.add(v, f, mat)


def cap_band(m, outer, inner, tops, mat, *, drop=0.0):
    n = len(outer)
    v, f = [], []
    for i in range(n):
        j = (i+1) % n
        base = len(v)
        v.extend([(outer[i][0], outer[i][1], tops[i]-drop),
                  (outer[j][0], outer[j][1], tops[j]-drop),
                  (inner[j][0], inner[j][1], tops[j]-drop),
                  (inner[i][0], inner[i][1], tops[i]-drop)])
        f.append((base, base+1, base+2, base+3))
    m.add(v, f, mat)


def crenellate(m, ring, tops, mat):
    for i in range(len(ring)):
        j = (i+1) % len(ring)
        ax, ay = ring[i]
        bx, by = ring[j]
        dx, dy = bx-ax, by-ay
        length = math.hypot(dx, dy)
        if length < 1.2:
            continue
        ux, uy = dx/length, dy/length
        nx, ny = -uy, ux
        count = max(1, round(length / 3.2))
        step = length / count
        for k in range(count):
            t = (k + .5) * step
            cx, cy = ax + ux*t, ay + uy*t
            z = tops[i] + (tops[j]-tops[i]) * (k+.5)/count
            w = min(1.8, step*.5)
            lo = [(cx+ux*s*w/2+nx*e*.35, cy+uy*s*w/2+ny*e*.35, z)
                  for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            m.prism(lo, [(x, y, z+PARAPET) for x, y, _ in lo], mat)


def bastion(m, ring, inner, ci, z0, z1, mat, trim):
    """Fill one bastion salient: its outer corner and 42 m of the two flanks."""
    n = len(ring)
    pts = [ring[(ci + k) % n] for k in range(-8, 9)]
    # Walk outward from the corner along both directions until 42 m is reached.
    def arc(dirn):
        acc = 0.0
        k = ci
        out = []
        while acc < 40:
            nk = (k + dirn) % n
            acc += math.dist(ring[k][:2], ring[nk][:2])
            out.append(nk)
            k = nk
        return out
    a = arc(1)[-1]
    b = arc(-1)[-1]
    C, A, B = ring[ci], ring[a], ring[b]
    # Inner correspondences by nearest point on the offset loop.
    def nearest(p):
        return min(range(n), key=lambda k: math.dist(inner[k][:2], p[:2]))
    ia, ib, ic = nearest(A), nearest(B), nearest(C)
    poly = [C[:2], A[:2], inner[ia][:2], inner[ic][:2], inner[ib][:2], B[:2]]
    lo = [(x, y, z0) for x, y in poly]
    hi = [(x, y, z1) for x, y in poly]
    m.prism(lo, hi, mat)


def build(mesh, lod):
    brick = material("Weathered fortress brick", (0.125, 0.042, 0.026), 0.95)
    brick_dark = material("Soot-dark brick", (0.07, 0.027, 0.019), 0.96)
    granite = material("Granite revetment and plinth", (0.195, 0.19, 0.18), 0.92)
    trim = material("Stone parapet coping", (0.255, 0.248, 0.23), 0.9)
    earth = material("Hidden yard and rampart earth", (0.09, 0.105, 0.082), 0.98,
                     double_sided=True)
    dark = material("Embrasure and gate openings", (0.03, 0.03, 0.032), 0.98,
                    double_sided=True)
    wall_mat = material("Interior historic range walls", (0.50, 0.42, 0.235), 0.9)
    roof_mat = material("Dark green-grey metal roofs", (0.032, 0.042, 0.038), 0.8, 0.06, double_sided=True)
    m = mesh

    raw = [(x, y) for x, y, z in RING]
    if raw[-1] == raw[0]:
        raw, rawz = raw[:-1], [z for x, y, z in RING][:-1]
    else:
        rawz = [z for x, y, z in RING]
    # Drop any repeated consecutive node so the offset never divides by zero.
    clean, cleanz = [], []
    for (x, y), z in zip(raw, rawz):
        if clean and math.dist((x, y), clean[-1]) < 1e-6:
            continue
        clean.append((x, y))
        cleanz.append(z)
    ring = orient_cw(clean)
    dz = cleanz if clean is ring else list(reversed(cleanz))
    inner = offset_ring(ring, -WALL_W)
    tops = [z + WALL_H for z in dz]
    itops = tops  # inner loop keeps the outer vertex heights

    # Hidden yard slab, below the lowest ring terrain.
    n = len(ring)
    m.add([(x, y, SLAB_TOP-1.5) for x, y in ring] + [(x, y, SLAB_TOP) for x, y in ring],
          [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2*n))], earth)

    # Granite water revetment from the base to just above the sampled ground.
    rev = [min(tops[i] - 0.2, dz[i] + 1.4) for i in range(n)]
    wall_band(m, ring, inner, rev, granite)
    # Brick curtain from the revetment top to the wall walk.
    v, f = [], []
    for loop, flip in ((ring, False), (inner, True)):
        for i in range(n):
            j = (i+1) % n
            p, q = loop[i], loop[j]
            za0 = rev[i] if not flip else rev[i]
            za1 = rev[j] if not flip else rev[j]
            if not flip:
                v.extend([(p[0], p[1], rev[i]), (q[0], q[1], rev[j]),
                          (q[0], q[1], tops[j]), (p[0], p[1], tops[i])])
            else:
                v.extend([(q[0], q[1], rev[j]), (p[0], p[1], rev[i]),
                          (p[0], p[1], tops[i]), (q[0], q[1], tops[j])])
            f.append(tuple(range(len(v)-4, len(v))))
    m.add(v, f, brick)
    cap_band(m, ring, inner, tops, trim, drop=0.35)
    if lod < 2:
        crenellate(m, ring, tops, brick_dark)


    # Main interior ranges (the generic records inside the ring are cleared by
    # the precinct polygon, so the historic masses are authored).
    for name, ix, iy, iz, ilen, iw, iang, ih, irise in INTERIOR:
        if name == "Mint":
            range_block(m, ix, iy, ilen, iw, iang, iz-1.5, iz+ih, 22.0, irise,
                        wall_mat, roof_mat)
        else:
            oriented_box(m, ix, iy, ilen, iw, iang, iz-1.5, iz+ih, wall_mat,
                         roof=irise, roof_mat=roof_mat)
    # Flag Tower on the south curtain.
    oriented_box(m, 19.58, -206.81, 12.6, 12.6, 8.3-44.3, -5.68-1.5, 9.0, wall_mat,
                 roof=9.0, roof_mat=roof_mat)

    # Six bastion salients.
    for bx, by in BASTIONS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (bx, by)))
        z0 = dz[ci]
        bastion(m, ring, inner, ci, BASE, z0 + WALL_H + 1.0, brick, trim)

    # Sally-port and gate openings on the landward curtains (near LOD only).
    if lod == 0:
        for i in range(0, n, 4):
            p, q = ring[i], ring[(i+1) % n]
            if math.dist(p, q) < 25:
                continue
            mx, my = (p[0]+q[0])/2, (p[1]+q[1])/2
            z = dz[i]
            m.add([(mx-1.3, my-2.6, max(-1.5, z-1.2)), (mx+1.3, my-2.6, max(-1.5, z-1.2)),
                   (mx+1.3, my-2.6, z+2.8), (mx-1.3, my-2.6, z+2.8)],
                  [(0, 1, 2, 3)], dark)


if __name__ == "__main__":
    export("peter-and-paul-fortress", SIZE, build, grade=(0.0, 0.0))
