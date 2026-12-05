"""Kokorin castle: pale stone ridge castle - round keep, red-roofed palace.

The wall mass follows the pinned OSM ring of way/27389477 (29 nodes after
closing, oriented envelope 78.2 x 24.8 m with the long edge at bearing
255.1 deg).  Model axes are the game/check_fit placement frame: +X along that
edge (bearing 255.1, WSW), +Y at bearing 165.1; the rock plateau top is z=0
and the sandstone cliff runs down to -16.  The keep stands at the -X end
(east/ENE tip, on the outcrop) and the palace range at the +X end (west tip),
as the checked aerials show.

Checked reference photos (docs/art/landmark-references.md, Commons CC BY 4.0 /
CC BY 2.0 / CC BY 2.5 / PD, 2007-2024) show KOKORIN as a ridge-top castle:
a round keep with a conical zinc roof at one end standing on the natural
sandstone outcrop, a neo-Gothic palace range with steep red tile roofs and a
square tower with a pyramidal roof at the other end (rebuilt 1911-1918 over
the medieval ruin), and a crenellated curtain wall with a small round turret
between them.  The ring is modelled as a curtain-wall band (outer face on the
ring, inner face on a miter offset) over a courtyard floor at grade; the keep,
palace and turret stand inside the band.  Heights: keep cone apex 38.5 m above
the plateau (cs.wikipedia / brief), palace ridge 16.5 m, curtain parapet 8.6 m.
Colours read off the photos: buff irregular stone, sandstone dressing, red
clay tile, grey zinc cone, warm sandstone rock.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export, material

SIZE = (78.2, 24.8)
BASE = -16                       # sandstone cliff down to the valley side
WALL_TOP = 7.5                   # curtain wall parapet walk
DEPTH = 3.5                      # curtain wall band depth
MERLON = 1.4

# Outer ring of way/27389477 in model metres, in the GAME frame: +X along the
# ring's long edge at bearing 255.1 deg, +Y at bearing 165.1 deg (the frame
# check_fit.py and StructureStreamer place models in; the scratch
# model_rings.py dump used the mirrored left-handed frame and was flipped).
# Winding is clockwise after the flip, so an edge (dx, dy) has its outward
# normal (-dy, dx) as the helpers below expect.
RING = [
    (38.9, -4.2), (39.1, -6.5), (38.9, -8.0), (38.1, -9.7), (36.9, -10.9),
    (34.9, -11.9), (33.0, -12.4), (30.0, -12.0), (12.5, -6.7), (9.4, -6.5),
    (3.1, -4.1), (-1.2, -1.8), (-3.5, -5.8), (-8.0, -4.6), (-22.5, -11.5),
    (-28.4, -12.4), (-35.0, -9.8), (-36.5, -8.5), (-38.6, -6.5), (-39.1, -4.1),
    (-38.1, -1.3), (-35.7, 2.4), (-29.7, 5.3), (-6.0, 10.2), (-1.1, 11.5),
    (8.8, 12.4), (18.5, 11.6), (30.5, 7.0), (35.6, 3.9),
]


def dedupe(ring, min_gap=.35):
    out = []
    for p in ring:
        if not out or math.dist(p, out[-1]) >= min_gap:
            out.append(p)
    while len(out) > 1 and math.dist(out[0], out[-1]) < min_gap:
        out.pop()
    return out


def simplify(ring, min_step):
    keep = [ring[0]]
    for p in ring[1:]:
        if math.dist(p, keep[-1]) >= min_step:
            keep.append(p)
    return keep if len(keep) >= 12 else ring


def offset_ring(ring, d):
    """Miter-offset every vertex of the clockwise ring by d metres outward."""
    out = []
    for i in range(len(ring)):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % len(ring)]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        den = max(.3, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den, py + d * (n1y + n2y) / den))
    return out


def smooth_loop(pts, iters=4, w=.5):
    out = list(pts)
    n = len(pts)
    for _ in range(iters):
        nxt = []
        for i in range(n):
            a, b = out[i - 1], out[(i + 1) % n]
            nxt.append((w * pts[i][0] + (1 - w) * .5 * (a[0] + b[0]),
                        w * pts[i][1] + (1 - w) * .5 * (a[1] + b[1])))
        out = nxt
    return out


def band_walls(m, outer, inner, z0, z1, mat):
    v, f = [], []

    def quad(a, b, c, d):
        base = len(v)
        v.extend([a, b, c, d])
        f.append((base, base+1, base+2, base+3))
    for loop, flip in ((outer, False), (inner, True)):
        n = len(loop)
        for i in range(n):
            p, q = loop[i], loop[(i+1) % n]
            if flip:
                quad((q[0], q[1], z0), (p[0], p[1], z0),
                     (p[0], p[1], z1), (q[0], q[1], z1))
            else:
                quad((p[0], p[1], z0), (q[0], q[1], z0),
                     (q[0], q[1], z1), (p[0], p[1], z1))
    m.add(v, f, mat)


def ring_merlons(m, ring, z, mat, *, pitch=2.0, height=MERLON):
    for i in range(len(ring)):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % len(ring)]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < pitch * .8:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux                      # outward for CW winding
        count = max(1, round(length / pitch))
        step = length / count
        w = step * .46
        for k in range(count):
            t = (k + .5) * step
            cx, cy = ax + ux * t + nx * .12, ay + uy * t + ny * .12
            lower = [(cx + ux * s * w / 2 + nx * e * .25,
                      cy + uy * s * w / 2 + ny * e * .25, z)
                     for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            m.prism(lower, [(x, y, z + height) for x, y, _ in lower], mat)


def pyramid(m, x, y, w, d, z, apex, mat):
    """Four-slope roof from a rect eave to a ridge point."""
    corners = [(x - w/2, y - d/2, z), (x + w/2, y - d/2, z),
               (x + w/2, y + d/2, z), (x - w/2, y + d/2, z)]
    m.add([*corners, (x, y, apex)], [(3, 2, 1), (2, 3, 0), (0, 1, 4),
                                     (1, 2, 4), (2, 3, 4), (3, 0, 4)], mat)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.72, .68, .60), trim=(.78, .70, .52),
                     roof=(.45, .13, .07))
    tile = material("Kokorin red tile", (.38, .10, .05), .92, double_sided=True)
    zinc = material("Kokorin zinc cone", (.45, .47, .50), .55, .25,
                    double_sided=True)
    rock = material("Kokorin sandstone rock", (.55, .45, .31), .95)
    court = material("Kokorin court paving", (.50, .46, .38), .95)
    shell = material("Kokorin wall shell", (.72, .68, .60), .93,
                     double_sided=True)
    render, dressing = shell, a.trim

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.4))[lod]
    inner = smooth_loop(offset_ring(ring, -DEPTH))

    # ---- sandstone rock the castle stands on -------------------------------
    # The cliff face sits on the ring line so the white curtain wall reads as
    # masonry rising straight off the outcrop (as in the checked photos); it
    # stays inside the ring so the fit IoU keeps the OSM footprint.  Mesh.prism
    # wants a CCW lower ring, and the model ring is CW, so reverse it.
    cliff = list(reversed(offset_ring(ring, -.4)))
    m.prism([(x, y, BASE) for x, y in cliff],
            [(x, y, 0.0) for x, y in cliff], rock)

    # ---- curtain wall band + crenellated parapet ---------------------------
    band_walls(m, ring, inner, -2, WALL_TOP, render)
    m.prism([(x, y, WALL_TOP - .6) for x, y in offset_ring(ring, .25)],
            [(x, y, WALL_TOP + .05) for x, y in offset_ring(ring, .25)],
            dressing)
    if lod < 2:
        ring_merlons(m, offset_ring(ring, .25), WALL_TOP + .05, render)

    # courtyard floor at grade: centroid fan keeps the projected plan solid
    ccx = sum(p[0] for p in inner) / len(inner)
    ccy = sum(p[1] for p in inner) / len(inner)
    v, f = [], []

    def tri(p, q, r):
        base = len(v)
        v.extend([p, q, r])
        f.append((base, base+1, base+2))
    n = len(inner)
    for i in range(n):
        p, q = inner[i], inner[(i + 1) % n]
        tri((ccx, ccy, .6), (p[0], p[1], .6), (q[0], q[1], .6))
        tri((p[0], p[1], BASE), (q[0], q[1], BASE), (q[0], q[1], .6))
        tri((p[0], p[1], BASE), (q[0], q[1], .6), (p[0], p[1], .6))
    m.add(v, f, court)

    # ---- round keep at the -X (east/ENE) end on the outcrop: shaft, corbel,
    # parapet, zinc cone (the aerial photos put the keep at the east tip) ----
    kx, ky = -30.5, -1.5
    ksides = (16, 12, 8)[lod]
    a.round_stage(kx, ky, [(BASE, 5.6), (24, 4.9), (27, 4.7)], render, ksides)
    a.round_stage(kx, ky, [(27, 4.7), (29.0, 5.3)], dressing, ksides)   # corbel
    a.round_stage(kx, ky, [(29.0, 4.7), (31.4, 4.7)], render, ksides)
    if lod < 2:
        for i in range(10):                    # parapet merlons on the crown
            ang = math.tau * i / 10
            m.block(kx + 4.4 * math.cos(ang), ky + 4.4 * math.sin(ang), 31.4,
                    .7, .7, 1.3, render)
    a.round_stage(kx, ky, [(31.4, 4.6), (38.5, .1)], zinc, ksides)  # cone
    if lod == 0:
        kf = face(kx, ky - 4.7, 0, 0, -1)
        a.arch(kf, 0, 12.0, 1.2, 2.6)
        a.arch(kf, 0, 20.0, 1.2, 2.6)
        a.arch(kf, 0, 24.5, 1.0, 2.0)

    # ---- palace range at the +X (west/WSW) end: block + square tower, red
    # roofs (the aerial photos put the palace at the west tip) ---------------
    a.stage(26.0, -1.0, 18.0, 9.0, -2, 12.0, window=(4.5, 2.6, 2),
            bands=(6.5,), stone=render)
    pyramid(m, 26.0, -1.0, 18.8, 9.8, 12.0, 18.0, tile)
    a.stage(17.5, -2.0, 6.5, 6.5, -2, 16.0, window=(5.5, 2.4, 2),
            bands=(8.5, 12.5), stone=render)
    pyramid(m, 17.5, -2.0, 7.3, 7.3, 16.0, 24.0, tile)
    for sx, sy in ((1, -1), (1, 1), (-1, 1)):       # corner gablets
        a.stage(26.0 + sx * 8.6, -1.0 + sy * 4.2, 2.4, 2.4, 11.0, 14.0,
                stone=render)
        pyramid(m, 26.0 + sx * 8.6, -1.0 + sy * 4.2, 2.9, 2.9, 14.0, 17.5,
                tile)
    if lod == 0:
        pf = face(26.0, -1.0 - 4.5, 0, 0, -1)
        for u in (-6.0, -2.0, 2.0, 6.0):
            a.arch(pf, u, 3.0, 1.3, 2.8, pane=a.glass)
            a.arch(pf, u, 7.6, 1.3, 2.4, pane=a.glass)
        tf = face(17.5, -2.0 - 3.25, 0, 0, -1)
        a.arch(tf, 0, 8.0, 1.2, 2.6, pane=a.glass)
        a.arch(tf, 0, 12.0, 1.2, 2.2, pane=a.glass)
        a.arch(tf, 0, 1.0, 1.6, 3.4, pane=a.dark)

    # ---- small round turret with red cone mid-castle -----------------------
    ts = (12, 8, 6)[lod]
    a.round_stage(6.0, 0.0, [(BASE, 2.0), (9.5, 1.8)], render, ts)
    a.round_stage(6.0, 0.0, [(9.5, 1.8), (10.3, 2.1)], dressing, ts)
    a.round_stage(6.0, 0.0, [(10.3, 1.7), (14.5, .1)], tile, ts)

    # ---- gate house on the valley side (game +Y) ----------------------------
    m.block(-12.0, 8.5, -2, 6.0, 4.0, 10.0, render)
    m.block(-12.0, 8.5, 8.0, 6.4, 4.4, .5, dressing)
    if lod < 2:
        for i in range(3):
            m.block(-14.0 + i * 2.0, 8.5, 8.5, .9, 1.0, 1.0, render)
    if lod == 0:
        gf = face(-12.0, 10.5, 0, 0, 1)
        a.arch(gf, 0, .4, 2.2, 4.6, pane=a.dark)

    # ---- window slits on the curtain wall outer face -----------------------
    if lod < 2:
        for i in range(len(ring)):
            ax, ay = ring[i]
            bx, by = ring[(i + 1) % len(ring)]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            if length < 4:
                continue
            nx, ny = -dy / length, dx / length
            mx, my = (ax + bx) / 2, (ay + by) / 2
            f = face(mx, my, 0, nx, ny)
            bays = max(1, round(length / 7.0))
            for k in range(bays):
                u = length * ((k + .5) / bays - .5)
                a.arch(f, u, 3.2, .8, 1.8)


if __name__ == "__main__":
    export("kokorin-castle", SIZE, build)
