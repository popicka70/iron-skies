"""Brest Fortress — Kholm Gate and barracks-ring segment (spec 0010, R30).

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

Round 35 (Wave 35A, model-only, no bundle rebuild): the shells stay the
gutted roofless ruin of the June 1941 siege — no post-war roofs, no 1971
memorial. The barracks ring gains deeper weathered brick cornice bands,
semicircular-headed two-storey casemate embrasures with stone sills and
brick arch rings, buttress piers between the bays, broken charred first-floor
joists, fallen masonry piers leaning against the shattered walls, shell
craters and brick rubble heaps, and a battered riverfront escarpment skirt.
The Kholm Gate keeps its twin octagonal corner turrets and central arch but
the passage is now a real semicircular arched gateway with a stone archivolt
and quoined jambs, the parapet is a jagged broken pediment and the turrets
carry deep slit embrasures; the NE turret remains shot away.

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
from masonry import section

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


def face_band(m, a, b, nx, ny, z0, z1, out, mat):
    """Projecting masonry band along a wall face (a..b), outward n."""
    ax, ay = a
    bx, by = b
    o0 = (ax + nx * out, ay + ny * out)
    o1 = (bx + nx * out, by + ny * out)
    m.add([(ax, ay, z0), (bx, by, z0), (o1[0], o1[1], z0), (o0[0], o0[1], z0),
           (ax, ay, z1), (bx, by, z1), (o1[0], o1[1], z1), (o0[0], o0[1], z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def bay_embrasure(m, cx, cy, ux, uy, nx, ny, z, w, h, brick, stone, void,
                  lod, *, arch=True):
    """Recessed casemate embrasure: dark reveal, stone sill, brick arch ring."""
    dark_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, void, depth=0.10)
    # weathered stone sill just under the opening, proud of the face
    sill = [(cx + ux * s * (w * 0.5 + 0.16) + nx * e * 0.10,
             cy + uy * s * (w * 0.5 + 0.16) + ny * e * 0.10)
            for s, e in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
    m.add([(x, y, z - 0.13) for x, y in sill] + [(x, y, z) for x, y in sill],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], stone)
    if arch and lod == 0:
        # shallow brick relieving arch over the head (three voussoir blocks)
        r = w * 0.5 + 0.10
        for k in range(3):
            a0 = math.pi * (0.18 + 0.28 * k)
            a1 = math.pi * (0.18 + 0.28 * (k + 1))
            p0 = (cx + ux * r * math.cos(a0) + nx * 0.12,
                  cy + uy * r * math.cos(a0) + ny * 0.12)
            p1 = (cx + ux * r * math.cos(a1) + nx * 0.12,
                  cy + uy * r * math.cos(a1) + ny * 0.12)
            z0 = z + h + r * math.sin(a0)
            z1 = z + h + r * math.sin(a1)
            m.add([(p0[0] - ux * 0.16, p0[1] - uy * 0.16, z0),
                   (p0[0] + ux * 0.16, p0[1] + uy * 0.16, z0),
                   (p1[0] + ux * 0.16, p1[1] + uy * 0.16, z1),
                   (p1[0] - ux * 0.16, p1[1] - uy * 0.16, z1),
                   (p0[0] - ux * 0.16 + nx * 0.20, p0[1] - uy * 0.16 + ny * 0.20, z0),
                   (p0[0] + ux * 0.16 + nx * 0.20, p0[1] + uy * 0.16 + ny * 0.20, z0),
                   (p1[0] + ux * 0.16 + nx * 0.20, p1[1] + uy * 0.16 + ny * 0.20, z1),
                   (p1[0] - ux * 0.16 + nx * 0.20, p1[1] - uy * 0.16 + ny * 0.20, z1)],
                  [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                   (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], brick)


def shell(m, line, tops, brick, stone, void, timber, dressing, lod):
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

        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ix, iy = (c[0] + d[0]) / 2, (c[1] + d[1]) / 2

        # buttress pier at the joint, outer face
        if lod == 0 and hi > 5.2:
            w0 = 0.48
            box(m, a[0] - ux * w0 + nx * 0.02,
                a[1] - uy * w0 + ny * 0.02,
                a[0] + ux * w0 + nx * 0.34,
                a[1] + uy * w0 + ny * 0.34,
                BASE + 1.0, hi - 0.55, brick)
            box(m, a[0] - ux * (w0 + 0.08) + nx * 0.0,
                a[1] - uy * (w0 + 0.08) + ny * 0.0,
                a[0] + ux * (w0 + 0.08) + nx * 0.30,
                a[1] + uy * (w0 + 0.08) + ny * 0.30,
                BASE, BASE + 1.05, dressing)

        if lod < 2 and hi > 5.0:
            # two storeys of semicircular-headed casemate embrasures
            for side, px, py, s in ((0, mx, my, 1), (1, ix, iy, -1)):
                for z in (1.3, 4.55):
                    if z + 2.4 > hi - 0.35:
                        continue
                    bay_embrasure(m, px, py, ux, uy, nx * s, ny * s,
                                  z, 1.45, 1.55, brick, dressing, void, lod)

        # broken charred first-floor joists spanning the wall band
        if lod == 0 and hi > 5.4 and i % 2 == 0:
            jz = 4.32
            p0 = (a[0] + nx * 0.15, a[1] + ny * 0.15)
            p1 = (d[0] - nx * 0.15, d[1] - ny * 0.15)
            frac = 0.55 if i % 4 else 0.82
            p1 = (p0[0] + (p1[0] - p0[0]) * frac, p0[1] + (p1[1] - p0[1]) * frac)
            m.beam((p0[0], p0[1], jz), (p1[0], p1[1], jz - 0.12),
                   0.28, timber, sides=4, end_width=0.16)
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


def crater(m, cx, cy, r, earth, brick, lod):
    """Shallow dark earth crater scar with a low brick/rubble rim."""
    section(m, cx, cy, [(-0.50, r * 0.86), (-0.42, r), (-0.36, r * 0.90)],
            earth, 8 if lod == 0 else 6, math.pi / 8)
    if lod == 0:
        for i in range(7):
            a = math.tau * i / 7 + 0.3
            px = cx + math.cos(a) * r * 1.02
            py = cy + math.sin(a) * r * 1.02
            box(m, px - 0.32, py - 0.26, px + 0.32, py + 0.26,
                -0.48, -0.06 - 0.05 * (i % 3), brick)


def rubble_heap(m, cx, cy, r, brick, stone, lod):
    """Low brick rubble heap against a wall (touches the apron)."""
    section(m, cx, cy, [(-0.50, r), (-0.10, r * 0.78), (0.35, r * 0.42)],
            brick, 7 if lod == 0 else 5, 0.22)
    if lod == 0:
        for i in range(6):
            a = math.tau * i / 6 + 0.15
            px = cx + math.cos(a) * r * 0.85
            py = cy + math.sin(a) * r * 0.85
            box(m, px - 0.30, py - 0.26, px + 0.30, py + 0.26,
                -0.48, 0.28 - 0.05 * (i % 3), stone if i % 4 == 3 else brick)


def build(mesh, lod):
    # Round 3: the round-2 (.36,.15,.11) read salmon-pink in game; dark
    # weathered brick, matching the Mir fix (sRGB ~.38/.24/.21 pre-light).
    brick = material("Brest brick", (.12, .05, .035), .95)
    brick_dark = material("Brest scorched brick", (.075, .032, .024), .97)
    stone = material("Brest plinth", (.125, .118, .108), .96)
    dressing = material("Brest weathered dressing", (.105, .098, .088), .96)
    void = material("Window void", (.05, .05, .05), .98, double_sided=True)
    # Round 3: (.38,.43,.25) read as a bright pale slab under the game sun;
    # dark grass-earth like the Nesvizh apron.
    ground = material("Citadel ground", (.08, .085, .05), .97)
    trim = material("Gate dressings", (.50, .48, .44), .92,
                    double_sided=True)
    timber = material("Charred joist", (.055, .040, .030), .96)
    earth = material("Crater earth", (.045, .042, .035), .99)
    m = mesh

    # citadel-island apron sunk below the sampled grade (parade ground +
    # escarpment slopes): it fills the plan for the fit check but the terrain
    # hides it, so it never reads as a slab from the air (round 2)
    hx, hy = SIZE[0] / 2, SIZE[1] / 2
    m.add([(-hx, -hy, -.5), (hx, -hy, -.5), (hx, hy, -.5), (-hx, hy, -.5)],
          [(0, 1, 2, 3)], ground)

    # riverfront escarpment skirt: a battered earth-and-stone bank inside the
    # apron edge, dropping from the parade grade to the footing base
    if lod < 2:
        sk = 2.4
        for (x0, y0, x1, y1) in ((-hx, -hy, hx, -hy), (hx, -hy, hx, hy),
                                 (hx, hy, -hx, hy), (-hx, hy, -hx, -hy)):
            ix0 = x0 + (sk if x0 < 0 else -sk if x0 > 0 else 0)
            iy0 = y0 + (sk if y0 < 0 else -sk if y0 > 0 else 0)
            ix1 = x1 + (sk if x1 < 0 else -sk if x1 > 0 else 0)
            iy1 = y1 + (sk if y1 < 0 else -sk if y1 > 0 else 0)
            face = [(x0, y0, -0.5), (x1, y1, -0.5),
                    (ix1, iy1, BASE), (ix0, iy0, BASE)]
            m.add(face, [(0, 1, 2, 3)], brick_dark)

    shell(m, ARM, ARM_TOP, brick, stone, void, timber, dressing, lod)
    shell(m, RUIN, RUIN_TOP, brick, stone, void, timber, dressing, lod)
    shell(m, SECTOR, SECTOR_TOP, brick, stone, void, timber, dressing, lod)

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
        # dark passage reveal
        dark_panel(m, p[0], p[1], u[0], u[1], ay[0] * s, ay[1] * s,
                   0.0, 4.6, 5.6, void, .25)
        # semicircular arch head over the opening, drawn on the wall face
        r = pw + 0.12
        for k in range(6):
            a0 = math.pi * (k / 6.0)
            a1 = math.pi * ((k + 1) / 6.0)
            x0 = p[0] + u[0] * r * math.cos(a0) + ay[0] * s * 0.06
            y0 = p[1] + u[1] * r * math.cos(a0) + ay[1] * s * 0.06
            x1 = p[0] + u[0] * r * math.cos(a1) + ay[0] * s * 0.06
            y1 = p[1] + u[1] * r * math.cos(a1) + ay[1] * s * 0.06
            z0 = 5.4 + r * math.sin(a0)
            z1 = 5.4 + r * math.sin(a1)
            m.add([(x0 - u[0] * 0.28, y0 - u[1] * 0.28, z0),
                   (x0 + u[0] * 0.28, y0 + u[1] * 0.28, z0),
                   (x1 + u[0] * 0.28, y1 + u[1] * 0.28, z1),
                   (x1 - u[0] * 0.28, y1 - u[1] * 0.28, z1),
                   (x0 - u[0] * 0.28 + ay[0] * s * 0.24, y0 - u[1] * 0.28 + ay[1] * s * 0.24, z0),
                   (x0 + u[0] * 0.28 + ay[0] * s * 0.24, y0 + u[1] * 0.28 + ay[1] * s * 0.24, z0),
                   (x1 + u[0] * 0.28 + ay[0] * s * 0.24, y1 + u[1] * 0.28 + ay[1] * s * 0.24, z1),
                   (x1 - u[0] * 0.28 + ay[0] * s * 0.24, y1 - u[1] * 0.28 + ay[1] * s * 0.24, z1)],
                  [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                   (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], stone)
        # quoined jambs and a keystone
        for q in (-1, 1):
            qx = p[0] + u[0] * q * (r + 0.45) + ay[0] * s * 0.10
            qy = p[1] + u[1] * q * (r + 0.45) + ay[1] * s * 0.10
            for zz in (0.4, 1.5, 2.6, 3.7, 4.8):
                box(m, qx - u[0] * 0.28 - ay[0] * s * 0.10,
                    qy - u[1] * 0.28 - ay[1] * s * 0.10,
                    qx + u[0] * 0.28 + ay[0] * s * 0.10,
                    qy + u[1] * 0.28 + ay[1] * s * 0.10,
                    zz, zz + 0.72, stone)
        kx, ky = p[0] + ay[0] * s * 0.10, p[1] + ay[1] * s * 0.10
        box(m, kx - u[0] * 0.34, ky - u[1] * 0.34,
            kx + u[0] * 0.34, ky + u[1] * 0.34,
            5.4 + r - 0.12, 5.4 + r + 0.52, stone)

    # gatehouse face articulation: string course, flanking casemates and a
    # blind arcade on the long passage faces, slit windows on the side faces
    if lod < 2:
        lbox(-hlx - 0.10, -hly - 0.10, hlx + 0.10, hly + 0.10,
             7.55, 7.80, trim)
        for s in (-1, 1):
            # front/back faces at v = +/-hly: window voids flanking the arch
            for uu in (-4.6, -3.3, 3.3, 4.6):
                for zz in (1.6, 4.6):
                    px = gcx + ax[0] * uu + ay[0] * s * (hly + 0.02)
                    py = gcy + ax[1] * uu + ay[1] * s * (hly + 0.02)
                    m.add([(px - ax[0] * 0.30, py - ax[1] * 0.30, zz),
                           (px + ax[0] * 0.30, py + ax[1] * 0.30, zz),
                           (px + ax[0] * 0.30, py + ax[1] * 0.30, zz + 1.55),
                           (px - ax[0] * 0.30, py - ax[1] * 0.30, zz + 1.55),
                           (px - ax[0] * 0.30 - ay[0] * s * 0.12,
                            py - ax[1] * 0.30 - ay[1] * s * 0.12, zz),
                           (px + ax[0] * 0.30 - ay[0] * s * 0.12,
                            py + ax[1] * 0.30 - ay[1] * s * 0.12, zz),
                           (px + ax[0] * 0.30 - ay[0] * s * 0.12,
                            py + ax[1] * 0.30 - ay[1] * s * 0.12, zz + 1.55),
                           (px - ax[0] * 0.30 - ay[0] * s * 0.12,
                            py - ax[1] * 0.30 - ay[1] * s * 0.12, zz + 1.55)],
                          [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                           (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], void)
            # side faces at u = +/-hlx: three tall slit windows
            for vv in (-5.6, 0.2, 5.9):
                px = gcx + ax[0] * s * (hlx + 0.02) + ay[0] * vv
                py = gcy + ax[1] * s * (hlx + 0.02) + ay[1] * vv
                for zz in (2.4, 5.9):
                    m.add([(px - ay[0] * 0.22, py - ay[1] * 0.22, zz),
                           (px + ay[0] * 0.22, py + ay[1] * 0.22, zz),
                           (px + ay[0] * 0.22, py + ay[1] * 0.22, zz + 1.15),
                           (px - ay[0] * 0.22, py - ay[1] * 0.22, zz + 1.15),
                           (px - ay[0] * 0.22 - ax[0] * s * 0.12,
                            py - ay[1] * 0.22 - ax[1] * s * 0.12, zz),
                           (px + ay[0] * 0.22 - ax[0] * s * 0.12,
                            py + ay[1] * 0.22 - ax[1] * s * 0.12, zz),
                           (px + ay[0] * 0.22 - ax[0] * s * 0.12,
                            py + ay[1] * 0.22 - ax[1] * s * 0.12, zz + 1.15),
                           (px - ay[0] * 0.22 - ax[0] * s * 0.12,
                            py - ay[1] * 0.22 - ax[1] * s * 0.12, zz + 1.15)],
                          [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                           (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], void)
        # shot-away top deck: brick rubble and a low broken spine
        for uu, vv, rr in ((-3.4, -5.0, 1.5), (2.8, 3.2, 1.2), (1.0, -7.0, 0.9)):
            section(m, gcx + ax[0] * uu + ay[0] * vv,
                    gcy + ax[1] * uu + ay[1] * vv,
                    [(gz - 0.05, rr), (gz + 0.55, rr * 0.55)], brick, 6)
        lbox(-5.2, -0.45, -4.3, 0.45, gz - 0.1, gz + 1.1, brick)

    # parapet with merlons; the north-east face shot away (no merlons, low)
    top_ring = [(gcx + ax[0] * u + ay[0] * v, gcy + ax[1] * u + ay[1] * v)
                for u, v in ((-hlx, -hly), (hlx, -hly), (hlx, hly),
                             (-hlx, hly))]
    quad(m, (top_ring[0][0], top_ring[0][1], gz),
         (top_ring[1][0], top_ring[1][1], gz),
         (top_ring[2][0], top_ring[2][1], gz),
         (top_ring[3][0], top_ring[3][1], gz), brick)
    if lod < 2:
        # stone corbel table under the parapet, both long faces
        for s in (-1, 1):
            for i in range(9 if lod == 0 else 5):
                u = -hlx + (2 * hlx) * (i + 0.5) / (9 if lod == 0 else 5)
                px = gcx + ax[0] * u + ay[0] * s * (hly + 0.18)
                py = gcy + ax[1] * u + ay[1] * s * (hly + 0.18)
                box(m, px - ax[0] * 0.22 - ay[0] * s * 0.20,
                    py - ax[1] * 0.22 - ay[1] * s * 0.20,
                    px + ax[0] * 0.22 + ay[0] * s * 0.20,
                    py + ax[1] * 0.22 + ay[1] * s * 0.20,
                    gz - 0.9, gz, stone)
    if lod == 0:
        merlons(m, top_ring, gz, 1.1, brick, skip=(1,))
        # damaged north-east corner: broken parapet chunk left standing
        quad(m, (top_ring[1][0], top_ring[1][1], gz),
             (top_ring[2][0], top_ring[2][1], gz),
             ((top_ring[1][0] + top_ring[2][0]) / 2,
              (top_ring[1][1] + top_ring[2][1]) / 2, gz + 1.6),
             (top_ring[1][0], top_ring[1][1], gz + 0.7), brick)
        # jagged broken pediment over the passage, both faces
        for s in (-1, 1):
            for k in range(5):
                u = (k - 2) * 1.7
                hgt = gz + 0.2 + (1.4 if k == 2 else 0.9 if k in (1, 3) else 0.3)
                px = gcx + ax[0] * u + ay[0] * s * (hly + 0.05)
                py = gcy + ax[1] * u + ay[1] * s * (hly + 0.05)
                box(m, px - ax[0] * 0.78, py - ax[1] * 0.78,
                    px + ax[0] * 0.78, py + ax[1] * 0.78,
                    gz - 0.1, hgt, brick)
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
        # turret stone base band
        if lod < 2:
            section(m, cx, cy, [(1.0, 2.62), (1.55, 2.58), (1.62, 2.50)],
                    dressing, 8, math.pi / 8)
        if lod == 0:
            # deep slit embrasures around the turret
            for k in range(8):
                a = math.tau * (k + 0.5) / 8
                nx, ny = math.cos(a), math.sin(a)
                tx, ty = -ny, nx
                px = cx + nx * 2.42
                py = cy + ny * 2.42
                for zz in (4.2, 7.4) if intact else (4.0, 6.2):
                    m.add([(px - tx * 0.20, py - ty * 0.20, zz),
                           (px + tx * 0.20, py + ty * 0.20, zz),
                           (px + tx * 0.20, py + ty * 0.20, zz + 1.55),
                           (px - tx * 0.20, py - ty * 0.20, zz + 1.55),
                           (px - tx * 0.20 - nx * 0.18, py - ty * 0.20 - ny * 0.18, zz),
                           (px + tx * 0.20 - nx * 0.18, py + ty * 0.20 - ny * 0.18, zz),
                           (px + tx * 0.20 - nx * 0.18, py + ty * 0.20 - ny * 0.18, zz + 1.55),
                           (px - tx * 0.20 - nx * 0.18, py - ty * 0.20 - ny * 0.18, zz + 1.55)],
                          [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                           (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], void)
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

    # fallen masonry piers leaning against the shattered outer walls
    if lod == 0:
        for (px, py, nx, ny, hgt) in ((-152.0, 11.0, 0.1, -1.0, 2.6),
                                      (-20.0, -26.5, 0.3, 1.0, 2.0),
                                      (30.0, -25.0, -0.2, 1.0, 2.3),
                                      (150.0, 28.0, 0.0, -1.0, 2.8),
                                      (205.0, 36.0, -0.6, -0.8, 2.1),
                                      (96.0, 14.5, 0.2, -1.0, 1.7)):
            m.beam((px, py, -0.45), (px + nx * 2.1, py + ny * 2.1, hgt),
                   1.05, brick, sides=4, end_width=0.70)
            box(m, px - 1.3, py - 1.2, px + 1.3, py + 1.2, -0.48, 0.45, brick_dark)

    # shell craters and brick rubble heaps against the ruined walls
    if lod == 0:
        for (cx, cy, r) in ((-120.0, 24.0, 3.2), (-70.0, -30.0, 2.8),
                            (-10.0, -8.0, 3.6), (40.0, -18.0, 2.4),
                            (128.0, 8.0, 3.0), (180.0, 20.0, 2.6),
                            (210.0, 30.0, 2.2)):
            crater(m, cx, cy, r, earth, brick, lod)
        for (cx, cy, r) in ((-150.0, 8.0, 2.6), (-40.0, -27.0, 2.2),
                            (20.0, -26.0, 2.4), (90.0, 10.0, 2.0),
                            (160.0, 26.0, 2.4), (205.0, 34.0, 2.6)):
            rubble_heap(m, cx, cy, r, brick, stone, lod)

    # Round 3: the courtyard slab shared the pale plinth stone and read as a
    # second bright slab once the apron darkened; the parade ground is earth.
    court = material("Court parade", (.075, .070, .058), .97)

    # courtyard paving inside the ring segment (parade ground edge), sunk
    # with the apron
    m.add([(-60.0, -18.0, -.3), (70.0, -18.0, -.3),
           (70.0, 30.0, -.3), (-60.0, 30.0, -.3)],
          [(0, 1, 2, 3)], court)


if __name__ == "__main__":
    export("brest-fortress", SIZE, build)
