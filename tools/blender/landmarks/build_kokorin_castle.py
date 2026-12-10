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


def band_walls(m, outer, inner, z0, z1, mat, batter=0.0):
    v, f = [], []

    def quad(a, b, c, d):
        base = len(v)
        v.extend([a, b, c, d])
        f.append((base, base+1, base+2, base+3))

    outer_z0 = offset_ring(outer, batter) if batter else outer
    for i in range(len(outer)):
        p, q = outer_z0[i], outer_z0[(i+1) % len(outer)]
        pt, qt = outer[i], outer[(i+1) % len(outer)]
        quad((p[0], p[1], z0), (q[0], q[1], z0),
             (qt[0], qt[1], z1), (pt[0], pt[1], z1))
    n = len(inner)
    for i in range(n):
        p, q = inner[i], inner[(i+1) % n]
        quad((q[0], q[1], z0), (p[0], p[1], z0),
             (p[0], p[1], z1), (q[0], q[1], z1))
    m.add(v, f, mat)


def ashlar_courses(m, ring, z0, z1, batter, mat, *, course=1.15, lod=0):
    """Thin proud ashlar course bands on the battered outer wall face."""
    if lod >= 2:
        return
    n = len(ring)
    z = z0 + course
    while z < z1 - 0.4:
        t = (z - z0) / (z1 - z0)
        d = batter * (1.0 - t) + 0.055
        loop = offset_ring(ring, d)
        v, f = [], []
        for i in range(n):
            p, q = loop[i], loop[(i+1) % n]
            base = len(v)
            v.extend([(p[0], p[1], z), (q[0], q[1], z),
                      (q[0], q[1], z + 0.16), (p[0], p[1], z + 0.16)])
            f.append((base, base+1, base+2, base+3))
        m.add(v, f, mat)
        z += course


def wall_buttresses(m, ring, z0, z1, mat, *, step=4, width=1.05, proud=0.38):
    """Dressed ashlar buttress tabs on selected bays of the curtain wall."""
    n = len(ring)
    for i in range(0, n, step):
        p = ring[i]
        q = ring[(i+1) % n]
        dx, dy = q[0]-p[0], q[1]-p[1]
        ln = math.hypot(dx, dy)
        if ln < 3.0:
            continue
        nx, ny = -dy / ln, dx / ln
        ux, uy = dx / ln, dy / ln
        cx = p[0] + ux * ln * 0.5 + nx * proud * 0.5
        cy = p[1] + uy * ln * 0.5 + ny * proud * 0.5
        # axis-aligned approximation is fine for the short tab; use a tangent box
        lo = [(cx + ux * s * width/2 + nx * e * proud/2,
               cy + uy * s * width/2 + ny * e * proud/2) for s, e in
              ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        m.prism([(x, y, z0) for x, y in lo], [(x, y, z1) for x, y in lo], mat)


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


def timber_gallery(m, p, q, z, depth, timber, roof_mat, lod):
    """Hanging timber/stone defensive gallery on one curtain-wall edge."""
    dx, dy = q[0]-p[0], q[1]-p[1]
    ln = math.hypot(dx, dy)
    if ln < 3.0:
        return
    ux, uy = dx / ln, dy / ln
    nx, ny = -uy, ux

    def at(s, t, dz=0.0):
        return (p[0] + ux * s + nx * t, p[1] + uy * s + ny * t, z + dz)

    # cantilevered floor
    lo = [at(0, 0), at(ln, 0), at(ln, depth), at(0, depth)]
    m.prism([(x, y, zz) for x, y, zz in lo],
            [(x, y, zz + 0.16) for x, y, zz in lo], timber)
    # posts and rails
    bays = max(2, round(ln / 2.1))
    for k in range(bays + 1):
        s = ln * k / bays
        m.beam(at(s, depth * 0.88, 0.16), at(s, depth * 0.70, 2.35),
               0.15, timber, sides=4)
        m.beam(at(s, 0.02, 0.20), at(s, depth * 0.86, 2.30), 0.11, timber, sides=4)
    m.beam(at(0, depth * 0.84, 1.02), at(ln, depth * 0.84, 1.02), 0.10, timber, sides=4)
    m.beam(at(0, depth * 0.84, 1.68), at(ln, depth * 0.84, 1.68), 0.10, timber, sides=4)
    # lean-to shingle roof
    ro = [at(0, -0.05, 2.52), at(ln, -0.05, 2.52),
          at(ln, depth + 0.10, 2.16), at(0, depth + 0.10, 2.16)]
    m.prism([(x, y, zz) for x, y, zz in ro],
            [(x, y, zz + 0.16) for x, y, zz in ro], roof_mat)
    if lod == 0:
        for k in range(1, bays):
            s = ln * k / bays
            m.beam(at(s, 0.02, 2.48), at(s, depth + 0.08, 2.13), 0.08,
                   roof_mat, depth=0.20, sides=4)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.28, .25, .21), trim=(.32, .28, .21),
                     roof=(.22, .08, .05))
    tile = material("Kokorin weathered red tile", (.26, .085, .048), .92,
                    double_sided=True)
    slate = material("Kokorin dark slate helm", (.12, .13, .15), .62, .12,
                     double_sided=True)
    timber = material("Kokorin tarred timber gallery", (.20, .13, .075), .88)
    rock = material("Kokorin sandstone crag", (.27, .215, .155), .95)
    rock_dark = material("Kokorin weathered crag bed", (.19, .15, .11), .96)
    court = material("Kokorin court paving", (.24, .21, .17), .95)
    shell = material("Kokorin dressed ashlar shell", (.28, .25, .21), .93,
                     double_sided=True)
    render, dressing = shell, a.trim

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.4))[lod]
    inner = smooth_loop(offset_ring(ring, -DEPTH))

    # ---- layered sandstone crag the castle stands on ----------------------
    # Three stepped, slightly offset strata bands read as the natural outcrop
    # under the battered curtain wall.  Mesh.prism wants a CCW lower ring, and
    # the model ring is CW, so reverse it.
    for z0, z1, off, mat in (
        (BASE, -10.0, -0.95, rock_dark),
        (-10.0, -5.0, -0.58, rock),
        (-5.0, -1.4, -0.32, rock_dark),
        (-1.4, 0.0, -0.14, rock),
    ):
        loop = list(reversed(offset_ring(ring, off)))
        m.prism([(x, y, z0) for x, y in loop],
                [(x, y, z1) for x, y in loop], mat)

    # ---- battered dressed-ashlar curtain wall clinging to the plinth ------
    band_walls(m, ring, inner, -2, WALL_TOP, render, batter=0.55)
    plinth = list(reversed(offset_ring(ring, 0.62)))
    m.prism([(x, y, -2.0) for x, y in plinth],
            [(x, y, -0.55) for x, y in plinth], dressing)
    ashlar_courses(m, ring, -2.0, WALL_TOP, 0.55, dressing, lod=lod)
    wall_buttresses(m, ring, -2.0, 5.2, dressing, step=4)
    m.prism([(x, y, WALL_TOP - .95) for x, y in offset_ring(ring, .34)],
            [(x, y, WALL_TOP - .55) for x, y in offset_ring(ring, .34)],
            dressing)
    m.prism([(x, y, WALL_TOP - .6) for x, y in offset_ring(ring, .25)],
            [(x, y, WALL_TOP + .05) for x, y in offset_ring(ring, .25)],
            dressing)
    if lod < 2:
        ring_merlons(m, offset_ring(ring, .25), WALL_TOP + .05, render)
        # hanging timber/stone defensive galleries on the long curtain runs
        for p, q in (((30.0, -12.0), (12.5, -6.7)),
                     ((-22.5, -11.5), (-8.0, -4.6)),
                     ((18.5, 11.6), (30.5, 7.0))):
            if lod == 0 or math.dist(p, q) > 12.0:
                timber_gallery(m, p, q, 4.75, 1.62, timber, tile, lod)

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
    # parapet and dark slate helm (the aerial photos put the keep at the east
    # tip) -------------------------------------------------------------------
    kx, ky = -30.5, -1.5
    ksides = (16, 12, 8)[lod]
    a.round_stage(kx, ky, [(BASE, 5.6), (24, 4.9), (27, 4.7)], render, ksides)
    for zc in (7.5, 15.0, 22.0):
        a.round_stage(kx, ky, [(zc, 4.95), (zc + 0.32, 4.95)], dressing, ksides)
    a.round_stage(kx, ky, [(27, 4.7), (29.0, 5.3)], dressing, ksides)   # corbel
    a.round_stage(kx, ky, [(29.0, 4.7), (31.4, 4.7)], render, ksides)
    if lod < 2:
        for i in range(10):                    # parapet merlons on the crown
            ang = math.tau * i / 10
            m.block(kx + 4.4 * math.cos(ang), ky + 4.4 * math.sin(ang), 31.4,
                    .7, .7, 1.3, render)
    a.round_stage(kx, ky, [(31.4, 4.6), (38.3, .10)], slate, ksides)  # slate helm
    m.beam((kx, ky, 38.1), (kx, ky, 39.2), 0.11, a.metal, sides=4)
    if lod == 0:
        # slit windows and a small entrance on the keep faces
        for nx, ny in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            kf = face(kx + nx * 4.75, ky + ny * 4.75, 0, nx, ny)
            for zz in (5.0, 9.5, 14.0, 18.5, 23.0):
                a.arch(kf, 0, zz, 0.85, 1.7, pane=a.dark)
        kf = face(kx, ky - 4.75, 0, 0, -1)
        a.arch(kf, 0, 0.4, 1.8, 3.2, pane=a.dark)

    # ---- palace range at the +X (west/WSW) end: a long pitched red-tile
    # wing and a square slate-capped tower (the aerial photos put the palace
    # at the west tip) -------------------------------------------------------
    a.stage(28.0, -1.0, 14.0, 9.0, -2, 12.0, window=(4.5, 2.6, 2),
            bands=(6.5,), stone=render)
    a.gable(20.8, 35.2, -1.0, 9.8, 12.0, 17.8, mat=tile)
    a.stage(17.8, -2.0, 6.8, 6.8, -2, 16.0, window=(5.5, 2.4, 2),
            bands=(8.5, 12.5), stone=render)
    pyramid(m, 17.8, -2.0, 7.6, 7.6, 16.0, 23.2, slate)
    m.beam((17.8, -2.0, 23.0), (17.8, -2.0, 24.1), 0.10, a.metal, sides=4)
    for sy in (-1, 1):                              # east-end roof gablets
        a.stage(34.1, -1.0 + sy * 3.95, 2.0, 2.0, 11.0, 14.2, stone=render)
        pyramid(m, 34.1, -1.0 + sy * 3.95, 2.4, 2.4, 14.2, 17.4, tile)
    if lod == 0:
        pf = face(28.0, -1.0 - 4.5, 0, 0, -1)
        for u in (-5.0, -1.7, 1.7, 5.0):
            a.arch(pf, u, 3.0, 1.3, 2.8, pane=a.glass)
            a.arch(pf, u, 7.6, 1.3, 2.4, pane=a.glass)
        tf = face(17.8, -2.0 - 3.4, 0, 0, -1)
        a.arch(tf, 0, 8.0, 1.2, 2.6, pane=a.glass)
        a.arch(tf, 0, 12.0, 1.2, 2.2, pane=a.glass)
        a.arch(tf, 0, 1.0, 1.6, 3.4, pane=a.dark)

    # ---- small round turret with red cone mid-castle -----------------------
    ts = (12, 8, 6)[lod]
    a.round_stage(6.0, 0.0, [(BASE, 2.0), (9.5, 1.8)], render, ts)
    a.round_stage(6.0, 0.0, [(9.5, 1.8), (10.3, 2.1)], dressing, ts)
    a.round_stage(6.0, 0.0, [(10.3, 1.7), (14.5, .1)], tile, ts)

    # ---- barbican gatehouse on the valley side (game +Y) -------------------
    # Inner gate body, projecting outer forebuilding and two flanking towers,
    # all keyed into the curtain wall so the entrance reads as a barbican.
    m.block(-12.0, 8.2, -2, 6.4, 4.6, 11.0, render)
    m.block(-12.0, 8.2, 8.6, 6.9, 5.1, .55, dressing)
    m.block(-12.0, 11.8, -2, 7.2, 3.4, 8.4, render)
    m.block(-12.0, 11.8, 7.6, 7.7, 3.9, .55, dressing)
    for cx in (-15.4, -8.6):
        ts = (12, 8, 6)[lod]
        a.round_stage(cx, 11.8, [(BASE, 1.55), (11.6, 1.40)], render, ts)
        a.round_stage(cx, 11.8, [(11.6, 1.40), (12.2, 1.65)], dressing, ts)
        a.round_stage(cx, 11.8, [(12.2, 1.32), (15.8, .10)], slate, ts)
        if lod < 2:
            for i in range(8):
                ang = math.tau * i / 8
                m.block(cx + 1.30 * math.cos(ang), 11.8 + 1.30 * math.sin(ang),
                        12.0, .45, .45, .9, render)
    if lod < 2:
        for i in range(4):
            m.block(-14.6 + i * 1.75, 11.8, 8.2, .9, 1.0, 1.05, render)
        for i in range(3):
            m.block(-13.6 + i * 1.6, 8.2, 8.9, .9, 1.0, 1.05, render)
    if lod == 0:
        gf = face(-12.0, 13.5, 0, 0, 1)
        a.arch(gf, 0, .2, 2.6, 4.6, pane=a.dark)
        a.arch(face(-12.0, 10.4, 0, 0, 1), 0, .2, 2.2, 4.0, pane=a.dark)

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
