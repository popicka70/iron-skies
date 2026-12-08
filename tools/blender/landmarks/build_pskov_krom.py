"""Pskov Krom (the Pskov Kremlin) — summer 1944.

The citadel on the promontory at the confluence of the Velikaya and Pskova:
stone walls of the twelfth to fifteenth centuries, the Persy (south wall), the
Trinity and Kutekroma towers and the zahab.  Pskov was occupied 8-9 July 1941
and liberated on 23 July 1944 after heavy bombardment; parts of the defensive
walls were destroyed (Big Russian Encyclopaedia; Pskov regional library).  The
model leaves a breach in the river-side curtain and stands the surviving
towers; the Trinity Cathedral and the bell tower are separate authored/generic
buildings inside.

Anchor: relation/4060616 (historic=castle, Q258016), the Krom wall ring.
Oriented envelope 417.651 x 120.571 m, long edge bearing 314.7577 deg.  Wall
walk height set 7.5 m over the yard; the game ground here is the 30 m tile set
(H0 = 49.482 m MSL, not the 43.323 m GLO-90); footings below the lowest
river-side sample.  The hidden yard slab is buried.

Round 3 (wave 13A) keeps the ring, the 1944 river-side breach, the -30 m
hidden slab and the 55 m Trinity belfry, and invents no tower.  The plitnyak
limestone is darkened and dirtied into varied ashlar/rubble courses over a
damp plinth, the outer curtain is re-checked so no wall face is backface
culled from the yard, the Persi walk gains a timber shelter and the merlons,
walk, kerbs and belfry a proper gothic/classical relief.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section
from nw_walls import offset_equal, orient_cw

SIZE = (417.651, 120.571)
BASE = -30.0          # fit-check slab and footings, far below the outer slope
WALL_W = 5.5          # cited 2.5-6 m
WALK_DZ = 7.5         # wall walk: 7.5 m over the citadel yard (cited 6-8 m)
RING = [
    (203.55, 53.87, -17.36), (191.93, 56.28, -16.88), (102.61, 60.29, -11.95), (60.44, 58.93, -12.39),
    (-14.95, 50.94, -9.08), (-52.99, 49.93, -7.01), (-104.97, 49.61, -8.16), (-114.45, 54.04, -9.88),
    (-124.06, 58.01, -11.84), (-140.84, 60.29, -13.29), (-161.44, 56.58, -12.25), (-164.83, 56.31, -12.27),
    (-166.36, 55.27, -12.08), (-166.82, 53.51, -11.72), (-167.76, 48.75, -10.73), (-166.78, 48.63, -10.68),
    (-174.07, 43.27, -9.71), (-186.73, 29.53, -8.01), (-193.78, 31.13, -8.78), (-196.62, 24.78, -8.12),
    (-193.88, 22.72, -7.65), (-199.7, 9.71, -6.66), (-203.95, 10.46, -7.16), (-207.74, -3.92, -6.75),
    (-203.39, -5.05, -6.29), (-202.46, -21.77, -5.41), (-197.57, -29.45, -4.58), (-195.69, -35.44, -4.42),
    (-196.5, -42.72, -4.52), (-208.83, -46.57, -5.09), (-206.88, -50.75, -5.1), (-192.17, -45.44, -4.34),
    (-191.92, -46.35, -4.34), (-191.14, -47.62, -4.32), (-189.81, -48.64, -4.27), (-188.37, -49.05, -4.19),
    (-186.87, -48.95, -4.1), (-184.49, -47.58, -3.94), (-178.08, -49.32, -3.57), (-167.26, -51.43, -3.92),
    (-158.81, -49.62, -4.06), (-151.33, -45.56, -3.8), (-148.28, -43.05, -3.59), (-143.31, -38.48, -3.33),
    (-139.87, -32.42, -3.12), (-136.22, -28.67, -3.05), (-132.4, -27.94, -3.11), (-128.24, -28.47, -3.22),
    (-124.84, -28.9, -3.29), (-126.87, -41.77, -3.92), (-112.11, -43.5, -5.11), (-109.98, -27.95, -3.33),
    (-20.52, -48.31, -6.53), (-22.36, -51.28, -7.58), (-23.26, -54.27, -8.57), (-23.12, -55.67, -8.99),
    (-22.72, -56.9, -9.34), (-21.31, -58.85, -9.84), (-19.99, -59.76, -10.02), (-19.2, -60.1, -10.05),
    (-16.07, -60.29, -9.82), (-13.22, -58.82, -9.06), (-12.35, -57.83, -8.65), (-11.53, -56.18, -8.05),
    (24.73, -49.7, -5.39), (57.26, -47.46, -5.92), (68.98, -48.5, -6.42), (87.95, -49.96, -7.94),
    (98.06, -50.37, -9.12), (115.74, -47.45, -9.83), (132.67, -40.12, -8.94), (143.96, -31.93, -7.73),
    (158.62, -21.49, -8.35), (168.7, -12.87, -8.52), (179.88, -1.68, -8.95), (187.77, 7.76, -9.19),
    (197.55, 24.82, -11.82), (201.65, 32.8, -13.45), (203.76, 36.57, -14.25), (205.93, 39.61, -14.94),
    (205.92, 40.11, -15.02), (207.88, 41.97, -15.49), (208.65, 44.32, -15.96), (208.83, 47.48, -16.55),
    (207.5, 49.94, -16.91), (205.72, 51.18, -17.01), (203.55, 53.87, -17.36),
]

# The Krom's own towers are not mapped as separate building footprints in the
# pinned extract, so none is invented here.
TOWERS = []

# Trinity belfry (relation/4060614, 1803-06, 55 m, 13.3 x 13.2 m) in the model
# frame, built into the east wall.  Its OSM ring includes the wall slot.
BELFRY = (-117.83, -30.92, -3.45)  # 30 m DEM base


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def face(m, pts, mat):
    """One outward-facing planar quad/triangle (CCW as seen from outside)."""
    m.add(pts, [tuple(range(len(pts)))], mat)


def strip(m, ax, ay, bx, by, nx, ny, z0, z1, off, mat):
    """A thin proud band on a wall face (no coplanar double layer)."""
    face(m, [(ax + nx*off, ay + ny*off, z0),
             (ax + nx*off, ay + ny*off, z1),
             (bx + nx*off, by + ny*off, z1),
             (bx + nx*off, by + ny*off, z0)], mat)


def rubble(m, ax, ay, bx, by, nx, ny, z, sx, sz, mat):
    """A small proud stone block for the ashlar/rubble courses."""
    tx, ty = bx - ax, by - ay
    ln = math.hypot(tx, ty) or 1.0
    tx, ty = tx / ln, ty / ln
    w, d = sx / 2, .16
    pts = [(ax - tx*w, ay - ty*w, z), (ax + tx*w, ay + ty*w, z),
           (ax + tx*w + nx*d, ay + ty*w + ny*d, z),
           (ax - tx*w + nx*d, ay - ty*w + ny*d, z)]
    m.prism(pts, [(x, y, z + sz) for x, y, _ in pts], mat)


def merlon(m, cx, cy, tx, ty, nx, ny, z, mat, dress, w=1.25, d=.58, h=1.15):
    """A set-back merlon with a weathered coping."""
    x0, y0 = cx - tx*w/2 - nx*.22, cy - ty*w/2 - ny*.22
    x1, y1 = cx + tx*w/2 - nx*.22, cy + ty*w/2 - ny*.22
    x2, y2 = x1 - nx*d, y1 - ny*d
    x3, y3 = x0 - nx*d, y0 - ny*d
    ring = [(x0, y0), (x3, y3), (x2, y2), (x1, y1)]
    m.prism([(x, y, z) for x, y in ring], [(x, y, z + h) for x, y in ring],
            mat)
    m.prism([(x, y, z + h) for x, y in ring],
            [(x - nx*.04, y - ny*.04, z + h + .18) for x, y in ring], dress)


def window(m, cx, cy, nx, ny, z, w, h, glass, trim, *, arched=True):
    tx, ty = -ny, nx
    r = w / 2
    spring = h - r if arched else h
    outline = [(-r, 0.0), (r, 0.0), (r, spring)]
    if arched:
        outline += [(r*math.cos(math.pi*i/6), spring + r*math.sin(math.pi*i/6))
                    for i in range(1, 6)]
        outline += [(-r, spring)]
    else:
        outline += [(-r, h)]
    pts = [(cx + tx*u + nx*.045, cy + ty*u + ny*.045, z + v)
           for u, v in outline]
    face(m, pts, glass)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m.beam(a, b, .16, trim, depth=.16)


def build(mesh, lod):
    stone = material("Pskov plitnyak limestone", (.128, .121, .108), .95)
    stone_mid = material("Weathered ashlar", (.105, .099, .089), .95)
    stone_dark = material("Damp and soot-dark masonry", (.062, .059, .054), .96)
    rubble_mat = material("Rubble stone courses", (.090, .085, .076), .96)
    trim = material("Stone coping", (.160, .151, .135), .94)
    damp = material("Damp plinth", (.045, .042, .038), .97)
    plaster = material("Belfry lime plaster", (.36, .34, .30), .92)
    roof = material("Weathered tower caps", (.035, .038, .036), .82,
                    double_sided=True)
    dark = material("Open tower tops and breach", (.012, .013, .015), .98,
                    double_sided=True)
    wood = material("Timber wall-walk shelter", (.075, .055, .038), .93)
    earth = material("Hidden yard earth", (.075, .065, .050), .98)
    m = mesh
    raw = [(x, y) for x, y, z in RING]
    rawz = [z for x, y, z in RING]
    if raw[-1] == raw[0]:
        raw, rawz = raw[:-1], rawz[:-1]
    ring = orient_cw(raw)
    dz = rawz if signed_area(raw) < 0 else list(reversed(rawz))
    n = len(ring)
    inner = offset_equal(ring, WALL_W)
    # The wall walk is level round the citadel (the OSM line is the outer foot
    # of the wall, 6-10 m below the yard); the visible height above the outer
    # slope then reaches the cited 17 m on the Persi side.
    tops = [WALK_DZ] * n

    # Hidden yard slab, kept far below the sampled ground.
    m.add([(x, y, BASE-0.5) for x, y in ring] + [(x, y, BASE) for x, y in ring],
          [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2*n))], earth)

    breach = set(range(52, 57))
    for i in range(n):
        if i in breach:
            continue
        j = (i+1) % n
        ax, ay = ring[i]
        bx, by = ring[j]
        ex, ey = bx-ax, by-ay
        ln = math.hypot(ex, ey) or 1.0
        tx, ty = ex/ln, ey/ln
        nx, ny = -ey/ln, ex/ln          # outward for the CW ring
        # Outer face, inner face and the wall-walk cap.  The inner face uses
        # the i->j vertex order so its normal points into the yard (the old
        # j->i order was backface-culled from inside the Krom).
        m.add([(ax, ay, BASE), (bx, by, BASE), (bx, by, tops[j]),
               (ax, ay, tops[i])], [(3, 2, 1, 0)], stone)
        ix, iy = inner[i]
        jx, jy = inner[j]
        m.add([(ix, iy, BASE), (jx, jy, BASE), (jx, jy, tops[j]),
               (ix, iy, tops[i])], [(0, 1, 2, 3)], stone)
        m.add([(ax, ay, tops[i]), (bx, by, tops[j]), (jx, jy, tops[j]),
               (ix, iy, tops[i])], [(3, 2, 1, 0)], trim)

        # Damp plinth, dirty course lines and proud rubble blocks.
        strip(m, ax, ay, bx, by, nx, ny, -8.0, 0.9, .03, damp)
        for zz in (1.6, 2.9, 4.1, 5.2, 6.2):
            strip(m, ax, ay, bx, by, nx, ny, zz - .07, zz + .05, .035,
                  stone_dark)
        seed = (i * 1103515245 + 12345) & 0x7fffffff
        for k in range(3 if lod == 0 else 1):
            t = ((seed >> (k*5)) % 1000) / 1000
            z = 1.2 + ((seed >> (k*7+3)) % 1000) / 1000 * 5.2
            px, py = ax + ex*t, ay + ey*t
            rubble(m, px, py, px + tx*min(.9, ln*.3), py + ty*min(.9, ln*.3),
                   nx, ny, z, .55 + (seed >> (k*3)) % 60 / 100.0,
                   .22 + (seed >> (k*2)) % 18 / 100.0,
                   stone_mid if k % 2 else rubble_mat)
        # Wall-walk kerb and a low inner parapet.
        if lod < 2:
            m.add([(ix + nx*.05, iy + ny*.05, tops[i] + .02),
                   (jx + nx*.05, jy + ny*.05, tops[j] + .02),
                   (jx + nx*.05, jy + ny*.05, tops[j] + .38),
                   (ix + nx*.05, iy + ny*.05, tops[i] + .38)],
                  [(3, 2, 1, 0)], stone_mid)
        # Set-back merlons on the outer edge.
        if lod < 2:
            pitch = 2.9 if lod == 0 else 4.6
            count = max(1, round(ln / pitch))
            for k in range(count):
                t = (k + .5) / count
                merlon(m, ax + ex*t, ay + ey*t, tx, ty, nx, ny, tops[i],
                       stone, trim)
        # Battered pilasters every few segments.
        if lod == 0 and i % 7 == 3 and ln > 3.0:
            p = .65
            lo = [(ax + nx*0, ay + ny*0), (bx + nx*0, by + ny*0),
                  (bx + nx*p, by + ny*p), (ax + nx*p, ay + ny*p)]
            hi = [(x + nx*.30, y + ny*.30, tops[i] - .4) for x, y in lo]
            m.prism([(x, y, BASE) for x, y in lo], hi, stone_mid)

    # Timber wall-walk shelter (a covered gallery) over the Persi run.
    if lod < 2:
        run = range(15, 26)
        for i in run:
            j = (i+1) % n
            ax, ay = ring[i]
            bx, by = ring[j]
            ex, ey = bx-ax, by-ay
            ln = math.hypot(ex, ey) or 1.0
            nx, ny = -ey/ln, ex/ln
            for t in (0.25, 0.75):
                px, py = ax + ex*t, ay + ey*t
                m.block(px - nx*WALL_W*0.72, py - ny*WALL_W*0.72, tops[i],
                        .20, .20, 2.35 if lod == 0 else 1.8, wood)
            if lod == 0:
                m.beam((ax - nx*WALL_W*.72, ay - ny*WALL_W*.72, tops[i]+2.3),
                       (bx - nx*WALL_W*.72, by - ny*WALL_W*.72, tops[j]+2.3),
                       .16, wood, depth=.16)
        # Lean-to shingle roof and its fascia.
        for i in run:
            j = (i+1) % n
            ax, ay = ring[i]
            bx, by = ring[j]
            ex, ey = bx-ax, by-ay
            ln = math.hypot(ex, ey) or 1.0
            nx, ny = -ey/ln, ex/ln
            q0 = (ax - nx*WALL_W*.80, ay - ny*WALL_W*.80, tops[i] + 2.45)
            q1 = (bx - nx*WALL_W*.80, by - ny*WALL_W*.80, tops[j] + 2.45)
            p0 = (ax + nx*.10, ay + ny*.10, tops[i] + 1.85)
            p1 = (bx + nx*.10, by + ny*.10, tops[j] + 1.85)
            low = [q0, q1, p1, p0]
            high = [(x, y, z+.14) for x, y, z in low]
            m.add([*low, *high], [(4, 5, 6, 7), (0, 1, 5, 4),
                                  (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
                  roof)
            if lod == 0:
                m.beam((ax + nx*.06, ay + ny*.06, tops[i] + 1.82),
                       (bx + nx*.06, by + ny*.06, tops[j] + 1.82), .18, wood,
                       depth=.18)

    # Rubble in the breach.
    for k in range(4):
        x = (ring[54][0] + ring[55][0]) / 2 + (k-1.5)*4.0
        y = (ring[54][1] + ring[55][1]) / 2 + (k-1.5)*1.5
        m.block(x, y, dz[54]-3.0, 5.0, 4.0, 2.0 + k % 2, stone_dark)

    for name, tx, ty, apex in TOWERS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (tx, ty)))
        z0 = dz[ci]
        h = 8.0
        m.prism([(tx-h, ty-h, z0-4.0), (tx+h, ty-h, z0-4.0), (tx+h, ty+h, z0-4.0), (tx-h, ty+h, z0-4.0)],
                [(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex), (tx-h, ty+h, z0+apex)],
                stone)
        if lod < 2:
            m.add([(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex),
                   (tx-h, ty+h, z0+apex), (tx, ty, z0+apex+10.0)],
                  [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], roof)

    # Trinity belfry, built into the east wall (relation/4060614).
    bx, by, bz = BELFRY
    bw, bl = 13.3, 13.2
    m.prism([(bx-bw/2, by-bl/2, bz-4.0), (bx+bw/2, by-bl/2, bz-4.0),
             (bx+bw/2, by+bl/2, bz-4.0), (bx-bw/2, by+bl/2, bz-4.0)],
            [(bx-bw/2, by-bl/2, bz+30.0), (bx+bw/2, by-bl/2, bz+30.0),
             (bx+bw/2, by+bl/2, bz+30.0), (bx-bw/2, by+bl/2, bz+30.0)], plaster)
    if lod < 2:
        # Classical string courses and corner quoins.
        for level in (4.0, 9.0, 14.0, 19.0, 24.0, 29.0):
            m.block(bx, by, bz+level, bw+0.28, bl+0.28, .28, trim)
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(bx+sx*(bw/2-.28), by+sy*(bl/2-.28), bz, .56, .56,
                        30.0, trim)
        # Five storeys of small arched windows.
        levels = (5.0, 10.0, 15.0, 20.0, 25.0) if lod == 0 else (8.0, 18.0,
                                                                  25.0)
        for level in levels:
            for face, (nx, ny) in (("S", (0, -1)), ("N", (0, 1)),
                                   ("E", (1, 0)), ("W", (-1, 0))):
                for k in (-3.0, 3.0):
                    cx = bx + (k if nx == 0 else nx*(bw/2 + 0.04))
                    cy = by + (k if ny == 0 else ny*(bl/2 + 0.04))
                    window(m, cx, cy, nx, ny, bz+level, 1.1, 2.2, dark, trim,
                           arched=True)
        # Belfry stage with a pointed opening per face.
        m.block(bx, by, bz+30.0, bw+0.4, bl+0.4, 1.1, trim)
        m.block(bx, by, bz+31.1, bw, bl, 7.0, plaster)
        for face, (nx, ny) in (("S", (0, -1)), ("N", (0, 1)),
                               ("E", (1, 0)), ("W", (-1, 0))):
            for k in (-3.2, 3.2):
                cx = bx + (k if nx == 0 else nx*(bw/2 + 0.06))
                cy = by + (k if ny == 0 else ny*(bl/2 + 0.06))
                window(m, cx, cy, nx, ny, bz+32.0, 2.0, 4.4, dark, trim,
                       arched=True)
        m.block(bx, by, bz+38.1, bw+0.6, bl+0.6, 1.0, trim)
        # Clock faces (the belfry is the Krom's clock tower).
        for face, (nx, ny) in (("S", (0, -1)), ("N", (0, 1)),
                               ("E", (1, 0)), ("W", (-1, 0))):
            cx = bx + nx*6.22
            cy = by + ny*6.22
            tx, ty = -ny, nx
            r = 1.55
            pts = [(cx + tx*r*math.cos(math.tau*i/12) + nx*.02,
                    cy + ty*r*math.cos(math.tau*i/12) + ny*.02,
                    bz + 40.6 + r*math.sin(math.tau*i/12)) for i in range(12)]
            m.add(pts, [tuple(range(12))], dark)
            for i in range(12):
                a = math.tau*i/12
                b = math.tau*(i+1)/12
                m.beam((cx + tx*r*math.cos(a) + nx*.05,
                        cy + ty*r*math.cos(a) + ny*.05,
                        bz+40.6 + r*math.sin(a)),
                       (cx + tx*r*math.cos(b) + nx*.05,
                        cy + ty*r*math.cos(b) + ny*.05,
                        bz+40.6 + r*math.sin(b)), .14, trim)
        # Clock attic (octagon) and the thin early-19th-century spire.
        section(m, bx, by, [(bz+39.1, 6.6), (bz+40.2, 6.7), (bz+45.6, 5.4), (bz+46.4, 4.6)], plaster, 8, math.pi/8)
        for i in range(4):
            a = math.pi/2*i + math.pi/4
            cx, cy = bx + 5.9*math.cos(a), by + 5.9*math.sin(a)
            m.block(cx, cy, bz+41.6, 1.6, 1.6, 2.0, dark)
        section(m, bx, by, [(bz+46.4, 4.4), (bz+47.2, 3.9), (bz+54.2, 0.32), (bz+55.0, 0.18)], roof, 8, math.pi/8)
        m.beam((bx, by, bz+55.0), (bx, by, bz+56.2), 0.22, trim, sides=4)
        # Ribs on the eight spire arrises.
        levels = [(bz+46.4, 4.4), (bz+47.2, 3.9), (bz+54.2, 0.32),
                  (bz+55.0, 0.18)]
        if lod == 0:
            for i in range(8):
                a = math.pi/8 + math.tau*i/8
                pts = [(bx+r*math.cos(a), by+r*math.sin(a), zz)
                       for zz, r in levels]
                for p, q in zip(pts, pts[1:]):
                    m.beam(p, q, .16, trim, depth=.12)


if __name__ == "__main__":
    export("pskov-krom", SIZE, build, grade=(0.0, 0.0))
