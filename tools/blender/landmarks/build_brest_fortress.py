"""Brest Fortress — Kholm Gate and barracks-ring segment (spec 0010 R30).

1944 state: a ruin. The June 1941 siege burned and gutted the two-storey
red-brick ring barracks (the Ringkaserne sectors) and damaged the Kholm Gate;
the fortress was never rebuilt and the shells were kept as ruins, which is
what the open-licence photographs of the site show (CC0 2011 barracks shell,
CC BY 3.0 2015 ruin walls, PD 2023 stamp of the gate massing). Modelled:
roofless brick shells with jagged broken parapets, window voids and stone
plinths, and the Kholm Gate with its crenellated round turrets, the north-east
turret and part of the parapet shot away.

Round 2 (orchestrator review of round 1): the round-1 brick read pale
salmon-grey; the shells are now the dark brownish-red of the Uspenski fix
(.36, .15, .11) with the two-storey window voids kept, the grey apron and
courtyard slabs are sunk below the sampled grade so they fill the plan but
never read as slabs from the air, and the Kholm Gate turrets keep their
crenellations at a stronger 1.2 m merlon. Ownership: the fortress centre
cell falls in the poland-east-1944 ownership area (verified with
region_entries/owns_point), so the toml entry lives in
theatres/poland-east-1944/landmarks.toml and the bundle emits it there.

Footprint: the brief scopes the model to the gate plus the ring segment
around it — the east arm of the south sector (way/321923925), the ruined
south sector (way/540236004), the south-east sector (way/321924214) and the
gate house (way/363159726), all from the pinned Belarus extract. The toml
rectangle is the min-area rect of the union of those polylines buffered by
the 12 m barracks depth (475.831 x 110.668 m, heading 76.26 deg), centred on
the rect centre (52.081709, 23.657377). The ground-coloured apron is the
citadel-island ground: parade ground inside the ring segment and the earth
escarpment slopes outside it, at grade, so the terrain hides the seam.

Frame: model space of the manual rectangle, +X along heading 76.26 deg
(east-north-east along the ring segment), origin at the rect centre; the
polylines below are the OSM ways in that frame (dump metres about
52.082821, 23.654821, rotated and shifted by brest_frame.py).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (475.831, 110.668)
BASE = -3.0

# Ring-segment polylines in model frame (metres about the rect centre).
ARM = [(-82.62, -20.38), (-97.50, -15.47), (-148.26, 7.76),
       (-150.31, 8.72), (-152.30, 9.67), (-197.59, 30.05),
       (-216.97, 39.14), (-225.93, 43.35)]
RUIN = [(-60.48, -25.82), (-53.89, -25.35), (-35.38, -24.44),
        (-19.26, -22.17), (-3.14, -19.46), (18.11, -12.15),
        (49.31, -0.84), (55.90, -15.07), (20.73, -28.71),
        (-3.82, -36.25), (-35.95, -41.67), (-64.16, -43.34),
        (-60.48, -25.82)]
SECTOR = [(77.33, -6.15), (81.17, -4.70), (82.96, 1.64), (89.90, 3.32),
          (96.28, 4.99), (105.31, 0.71), (114.48, 2.96), (120.83, 3.10),
          (187.06, 11.24), (198.42, 13.41), (204.23, 15.28),
          (209.80, 18.67), (218.26, 26.45), (225.92, 37.46),
          (210.96, 43.33), (207.26, 37.92), (206.73, 37.14),
          (202.07, 32.80), (195.28, 30.93), (186.17, 28.53),
          (172.81, 27.35), (169.03, 26.74), (165.80, 26.22),
          (160.28, 25.53), (153.80, 24.73), (144.30, 23.54),
          (106.32, 18.30), (102.55, 17.77), (98.79, 17.02),
          (96.29, 16.24), (87.07, 13.61), (73.15, 9.45),
          (72.24, 9.18), (74.53, 1.06), (77.33, -6.15)]
GATE = [(-82.68, -20.35), (-87.02, -37.29), (-80.84, -39.27),
        (-76.21, -40.65), (-64.16, -43.34), (-60.48, -25.82),
        (-72.06, -23.25), (-77.59, -21.84), (-82.68, -20.35)]

# Broken parapet heights per segment (roofless shells: some bays shot away).
ARM_TOP = [8.0, 8.0, 7.4, 8.0, 6.2, 4.6, 5.2]
RUIN_TOP = [6.4, 5.2, 4.1, 3.4, 2.8, 2.2, 2.0, 2.4, 3.0, 4.0, 5.2, 6.2]
SECTOR_TOP = [8.0, 8.0, 7.1, 8.0, 8.0, 6.4, 5.0, 8.0, 8.0, 7.3, 8.0,
              8.0, 8.0, 6.8, 8.0, 8.0, 8.0, 7.5, 8.0, 8.0, 6.0, 4.4,
              8.0, 8.0, 8.0, 7.2, 8.0, 8.0, 8.0, 8.0, 6.6, 8.0, 8.0,
              8.0]

HALF = 6.0  # half the barracks depth


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def quad(m, a, b, c, d, mat):
    m.add([(a[0], a[1], a[2]), (b[0], b[1], b[2]),
           (c[0], c[1], c[2]), (d[0], d[1], d[2])], [(0, 1, 2, 3)], mat)


def dark_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.12):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def offsets(line, w):
    """Left/right offset polylines of an open line (left normal)."""
    n = len(line)
    outs, ins = [], []
    for i in range(n):
        a = line[max(i - 1, 0)]
        b = line[min(i + 1, n - 1)]
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        ux, uy = ux / l, uy / l
        nx, ny = -uy, ux
        p = line[i]
        outs.append((p[0] + nx * w, p[1] + ny * w))
        ins.append((p[0] - nx * w, p[1] - ny * w))
    return outs, ins


def shell(m, line, tops, brick, stone, void, lod):
    """Roofless two-storey shell band around an open polyline."""
    out, inn = offsets(line, HALF)
    n = len(line) - 1
    for i in range(n):
        hi = tops[i]
        a, b = out[i], out[i + 1]
        c, d = inn[i + 1], inn[i]
        # outer and inner wall faces
        quad(m, (a[0], a[1], BASE), (b[0], b[1], BASE),
             (b[0], b[1], hi), (a[0], a[1], hi), brick)
        quad(m, (d[0], d[1], BASE), (c[0], c[1], BASE),
             (c[0], c[1], hi), (d[0], d[1], hi), brick)
        # broken top: sloped slab between the two faces
        quad(m, (a[0], a[1], hi), (b[0], b[1], hi),
             (c[0], c[1], hi - 0.35), (d[0], d[1], hi - 0.35), brick)
        # stone plinth band
        quad(m, (a[0], a[1], BASE), (b[0], b[1], BASE),
             (b[0], b[1], 0.9), (a[0], a[1], 0.9), stone)
        quad(m, (d[0], d[1], BASE), (c[0], c[1], BASE),
             (c[0], c[1], 0.9), (d[0], d[1], 0.9), stone)
        if lod == 0 and hi > 5.0:
            # window voids, two storeys, both faces
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ix, iy = (c[0] + d[0]) / 2, (c[1] + d[1]) / 2
            ux, uy = b[0] - a[0], b[1] - a[1]
            l = math.hypot(ux, uy) or 1.0
            ux, uy = ux / l, uy / l
            nx, ny = -uy, ux
            for side, px, py, s in ((0, mx, my, 1), (1, ix, iy, -1)):
                for z in (1.3, 4.5):
                    if z + 2.2 > hi - 0.6:
                        continue
                    dark_panel(m, px, py, ux, uy, nx * s, ny * s, z, 1.5,
                               2.0, void)
    # end caps
    for end, pt in ((0, (out[0], inn[0])), (1, (out[-1], inn[-1]))):
        o, i = pt
        h = tops[0] if end == 0 else tops[-1]
        quad(m, (o[0], o[1], BASE), (i[0], i[1], BASE),
             (i[0], i[1], h), (o[0], o[1], h), brick)


def merlons(m, ring_pts, z, h, mat, skip=()):
    """Crenellation merlons along a closed polygon edge list."""
    n = len(ring_pts)
    for i in range(n):
        if i in skip:
            continue
        a, b = ring_pts[i], ring_pts[(i + 1) % n]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        ux, uy = ux / l, uy / l
        nx, ny = -uy, ux
        cx, cy = mx + nx * 0.0, my + ny * 0.0
        box(m, cx - ux * 0.55 - nx * 0.35, cy - uy * 0.55 - ny * 0.35,
            cx + ux * 0.55 + nx * 0.35, cy + uy * 0.55 + ny * 0.35,
            z, z + h, mat)


def build(mesh, lod):
    # Round 3: the round-2 (.36,.15,.11) read salmon-pink in game; dark
    # weathered brick, matching the Mir fix (sRGB ~.38/.24/.21 pre-light).
    brick = material("Brest brick", (.12, .05, .035), .95)
    stone = material("Brest plinth", (.55, .53, .50), .95)
    void = material("Window void", (.05, .05, .05), .98, double_sided=True)
    # Round 3: (.38,.43,.25) read as a bright pale slab under the game sun;
    # dark grass-earth like the Nesvizh apron.
    ground = material("Citadel ground", (.08, .085, .05), .97)
    trim = material("Gate dressings", (.84, .82, .76), .88,
                    double_sided=True)
    m = mesh

    # citadel-island apron sunk below the sampled grade (parade ground +
    # escarpment slopes): it fills the plan for the fit check but the terrain
    # hides it, so it never reads as a slab from the air (round 2)
    hx, hy = SIZE[0] / 2, SIZE[1] / 2
    m.add([(-hx, -hy, -.5), (hx, -hy, -.5), (hx, hy, -.5), (-hx, hy, -.5)],
          [(0, 1, 2, 3)], ground)

    shell(m, ARM, ARM_TOP, brick, stone, void, lod)
    shell(m, RUIN, RUIN_TOP, brick, stone, void, lod)
    shell(m, SECTOR, SECTOR_TOP, brick, stone, void, lod)

    # Kholm Gate: extruded OSM ring, passage open on the two long faces
    gx0 = min(p[0] for p in GATE)
    gx1 = max(p[0] for p in GATE)
    gy0 = min(p[1] for p in GATE)
    gy1 = max(p[1] for p in GATE)
    gcx, gcy = (gx0 + gx1) / 2, (gy0 + gy1) / 2
    # local axes of the gate ring (long axis = passage-crossing facade)
    e0 = (GATE[1][0] - GATE[0][0], GATE[1][1] - GATE[0][1])
    l0 = math.hypot(*e0)
    ax = (e0[0] / l0, e0[1] / l0)
    ay = (-ax[1], ax[0])
    ex = (GATE[4][0] - GATE[3][0], GATE[4][1] - GATE[3][1])
    lx = math.hypot(*ex)
    ay = (ay[0] * 0 + (GATE[5][0] - GATE[4][0]) / lx,
          (GATE[5][1] - GATE[4][1]) / lx)
    ax = (ay[1], -ay[0])
    hlx, hly = lx / 2, l0 / 2
    gz = 10.0
    # gate walls: four faces as boxes in the gate's local frame
    def lbox(u0, v0, u1, v1, z0, z1, mat):
        pts = []
        for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1)):
            pts.append((gcx + ax[0] * u + ay[0] * v,
                        gcy + ax[1] * u + ay[1] * v))
        m.add([(p[0], p[1], z0) for p in pts]
              + [(p[0], p[1], z1) for p in pts],
              [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
               (4, 5, 6, 7)], mat)

    # passage: 4.2 m wide along +Y local, open from BASE to 5.4
    pw = 2.1
    lbox(-hlx, -hly, -pw, hly, BASE, gz, brick)
    lbox(pw, -hly, hlx, hly, BASE, gz, brick)
    lbox(-pw, -hly, pw, hly, 5.4, gz, brick)
    # pale arch surrounds on both passage faces
    for s in (-1, 1):
        v = s * hly
        p = (gcx + ay[0] * v, gcy + ay[1] * v)
        u = (ax[0], ax[1])
        dark_panel(m, p[0], p[1], u[0], u[1], ay[0] * s, ay[1] * s,
                   0.0, 4.6, 5.6, void, .25)
        for zs, zh in ((5.4, .5),):
            quad(m, (p[0] - u[0] * 2.6 - ay[0] * s * .08,
                     p[1] - u[1] * 2.6 - ay[1] * s * .08, zs),
                 (p[0] + u[0] * 2.6 - ay[0] * s * .08,
                  p[1] + u[1] * 2.6 - ay[1] * s * .08, zs),
                 (p[0] + u[0] * 2.6 - ay[0] * s * .08,
                  p[1] + u[1] * 2.6 - ay[1] * s * .08, zs + zh),
                 (p[0] - u[0] * 2.6 - ay[0] * s * .08,
                  p[1] - u[1] * 2.6 - ay[1] * s * .08, zs + zh), trim)
    # parapet with merlons; the north-east face shot away (no merlons, low)
    top_ring = [(gcx + ax[0] * u + ay[0] * v, gcy + ax[1] * u + ay[1] * v)
                for u, v in ((-hlx, -hly), (hlx, -hly), (hlx, hly),
                             (-hlx, hly))]
    quad(m, (top_ring[0][0], top_ring[0][1], gz),
         (top_ring[1][0], top_ring[1][1], gz),
         (top_ring[2][0], top_ring[2][1], gz),
         (top_ring[3][0], top_ring[3][1], gz), brick)
    if lod == 0:
        merlons(m, top_ring, gz, 1.1, brick, skip=(1,))
        # damaged north-east corner: broken parapet chunk left standing
        quad(m, (top_ring[1][0], top_ring[1][1], gz),
             (top_ring[2][0], top_ring[2][1], gz),
             ((top_ring[1][0] + top_ring[2][0]) / 2,
              (top_ring[1][1] + top_ring[2][1]) / 2, gz + 1.6),
             (top_ring[1][0], top_ring[1][1], gz + 0.7), brick)
    # two round crenellated turrets on the diagonal corners, north-east
    # turret shot away (stump + jagged top)
    for idx, (u, v, hgt, intact) in enumerate(((-hlx - 0.6, -hly - 0.6,
                                                13.0, True),
                                               (hlx + 0.6, hly + 0.6,
                                                12.0, False))):
        cx = gcx + ax[0] * u + ay[0] * v
        cy = gcy + ax[1] * u + ay[1] * v
        ring = [(cx + math.cos(math.tau * i / 8) * 2.5,
                 cy + math.sin(math.tau * i / 8) * 2.5) for i in range(8)]
        vts = [(p[0], p[1], BASE) for p in ring] \
            + [(p[0], p[1], hgt) for p in ring]
        m.add(vts, [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i)
                    for i in range(8)], brick)
        if intact:
            m.add([(p[0], p[1], hgt) for p in ring[::-1]],
                  [tuple(range(8))], brick)
            if lod < 2:
                merlons(m, ring, hgt, 1.2, brick)
        else:
            # shot-away turret: jagged stump
            jag = [hgt, hgt - 1.8, hgt - 0.6, hgt - 2.6, hgt - 1.2,
                   hgt - 3.0, hgt - 1.6, hgt - 2.2]
            for i in range(8):
                a, b = ring[i], ring[(i + 1) % 8]
                quad(m, (a[0], a[1], hgt), (b[0], b[1], hgt),
                     (b[0], b[1], jag[(i + 1) % 8]),
                     (a[0], a[1], jag[i]), brick)
            m.add([(ring[i][0], ring[i][1], jag[i]) for i in range(8)],
                  [(0, 1, 2, 3, 4, 5, 6, 7)], brick)
    # rubble at the collapsed bays
    if lod == 0:
        for rx, ry, rw in ((-150.0, 8.0, 5.0), (-10.0, -20.0, 6.0),
                           (30.0, -26.0, 4.0), (205.0, 30.0, 5.0)):
            box(m, rx - rw / 2, ry - rw / 3, rx + rw / 2, ry + rw / 3,
                -.4, 1.6, brick)

    # Round 3: the courtyard slab shared the pale plinth stone and read as a
    # second bright slab once the apron darkened; the parade ground is earth.
    court = material("Court parade", (.16, .15, .13), .97)

    # courtyard paving inside the ring segment (parade ground edge), sunk
    # with the apron
    m.add([(-60.0, -18.0, -.3), (70.0, -18.0, -.3),
           (70.0, 30.0, -.3), (-60.0, 30.0, -.3)],
          [(0, 1, 2, 3)], court)


if __name__ == "__main__":
    export("brest-fortress", SIZE, build)