"""Olavinlinna (Olaf Castle), Savonlinna (spec 0010 R29, Finland batch).

relation/11335890 in the pinned Finland extract: the 1475-founded
island fortress (start_date 1475 on the relation; the present form dates
from the 1890s restoration under C.L. Engel and nothing in the
photograph record shows it damaged in the 1918 civil war or 1939-44, so
the 1944 state is the standing form).  The ring is the whole island
footprint, 168.9 x 91.4 m bearing 43.7 deg, with six inner holes (the
keep yard, the church yard, the outer bailey and the minor courts); the
bundle places the model on the outer ring only, so the courts are
floored and the plan still round-trips.

Massing read from the museum plan (Olavinlinna_pohjapiorros_EN) and the
CC BY 2025 aerial photograph: a pale granite curtain band along the ring
with the bastion bulges, the three round towers of the north (lake) face
-- Church, Bell and Kijl's tower, circle fits from the ring arcs give
centres (-52.6, 32.8), (-21.3, 32.1), (49.6, 36.8) at r ~9 -- with dark
shingle cones; the gabled keep block in the west yard, the gabled church
with its slender spire in the church yard, low ranges in the south and
east courts, the gate house at the west curtain and the stump of
collapsed Saint Erik's tower in the inner court.  Wall walk ~9.5 m,
tower shafts ~2x the wall.

Round 39 (wave 39A, model-only polish): the pale blocky mass becomes a
heavy battered grey-brown fieldstone fortress -- a stepped boulder-
granite water skirt to -16 m, battered curtain bases, a crenellated
parapet walk with machicolation corbels, three cylindrical keeps with
recessed arrow loops, overhanging corbelled timber hoarding galleries
and weathered-shingle cones, a stone-and-brick Great Hall (Suurtupa)
with stepped courtyard gables, and a richer church, gate house and
Saint Erik stump.  Footprint, origin, heading, shaft heights and the
28.5 m tower-cone apex are unchanged.

Ground: the fortress rock rises straight out of Lake Saimaa; a rock
shelf and footings seat the walls 16 m below the sampled island grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from build_bratislava_ruin import court_floor
from build_hluboka_castle import band_walls, dedupe, offset_ring, smooth_loop
from gothic import face
from landmark_mesh import export, material

SIZE = (168.850, 91.363)   # the ring's oriented envelope (model_placement)
BASE = -16.0               # fortress rock footings
WALL_TOP = 9.5             # curtain-wall walk (2025 aerial read)

# The three round curtain-wall towers, west to east: centre, radius,
# shaft top, cone height (circle fits of the north-face ring arcs).
TOWERS = [((-52.6, 32.8), 8.8, 17.5, 7.0),
          ((-21.3, 32.1), 9.2, 19.0, 7.5),
          ((49.6, 36.8), 8.9, 20.5, 8.0)]

# relation/11335890 outer ring about the envelope centroid in the
# placement frame, clockwise like the other landmark rings.
RING = [
    (-84.4, 38.3), (-80.5, 31.3), (-79.7, 29.9), (-75.5, 30.6),
    (-75.2, 25.7), (-75.1, 23.6), (-75.0, 23.2), (-69.2, 10.1),
    (-75.8, 4.5), (-75.9, -16.8), (-49.2, -16.3), (-37.8, -6.5),
    (-31.5, -13.6), (-14.4, -18.2), (-11.8, -27.0), (-0.7, -45.7),
    (11.7, -35.7), (14.4, -33.4), (19.5, -27.8), (24.2, -29.3),
    (32.5, -20.6), (43.4, -28.9), (65.5, -22.5), (64.7, -12.2),
    (70.4, -11.9), (72.4, -11.8), (83.1, -10.9), (84.4, 4.2),
    (77.3, 6.3), (72.2, 37.0), (63.6, 39.1), (58.0, 40.4),
    (56.5, 42.3), (54.8, 43.9), (52.4, 45.1), (49.9, 45.7),
    (47.3, 45.4), (45.1, 44.6), (44.0, 43.7), (43.0, 42.9),
    (41.9, 40.7), (-13.3, 37.0), (-15.0, 38.8), (-16.7, 40.2),
    (-18.9, 40.9), (-21.2, 41.3), (-23.7, 41.1), (-26.1, 40.2),
    (-28.1, 38.5), (-29.3, 36.4), (-44.6, 36.5), (-45.9, 38.6),
    (-47.8, 40.4), (-50.5, 41.4), (-53.3, 41.6), (-55.5, 41.1),
    (-57.5, 40.1), (-58.9, 39.1), (-59.9, 37.8), (-78.4, 45.7),
]


def clamp_offset(base, off, limit):
    """Pull miter-offset vertices back when a reflex corner explodes them."""
    out = []
    for (bx, by), (x, y) in zip(base, off):
        dx, dy = x - bx, y - by
        d = math.hypot(dx, dy)
        if d > limit:
            x, y = bx + dx * limit / d, by + dy * limit / d
        out.append((x, y))
    return out


def cap_band(m, outer, inner, z, mat):
    """Close a band_walls tube with a flat walk cap at z."""
    v, f = [], []
    n = len(outer)
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        c, d = inner[(i + 1) % n], inner[i]
        base = len(v)
        v.extend([(a[0], a[1], z), (b[0], b[1], z),
                  (c[0], c[1], z), (d[0], d[1], z)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def annulus(m, cx, cy, r_in, r_out, z, thick, mat, segs=16):
    """Horizontal ring deck with top, bottom, inner and outer faces."""
    v, f = [], []
    for i in range(segs):
        a0 = math.tau * i / segs
        a1 = math.tau * (i + 1) / segs
        p = [(cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)),
             (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)),
             (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)),
             (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1))]
        base = len(v)
        v.extend([(x, y, z) for x, y in p])
        v.extend([(x, y, z + thick) for x, y in p])
        f.extend([(base, base + 1, base + 2, base + 3),
                  (base + 7, base + 6, base + 5, base + 4),
                  (base, base + 4, base + 5, base + 1),
                  (base + 1, base + 5, base + 6, base + 2),
                  (base + 2, base + 6, base + 7, base + 3),
                  (base + 3, base + 7, base + 4, base)])
    m.add(v, f, mat)


def cone(m, cx, cy, z, r, h, mat, segs=12, *, ribs=0, rib_mat=None):
    verts = [(cx + math.cos(math.tau * i / segs) * r,
              cy + math.sin(math.tau * i / segs) * r, z)
             for i in range(segs)] + [(cx, cy, z + h)]
    m.add(verts, [[i, (i + 1) % segs, segs] for i in range(segs)], mat)
    # Overhanging eave ring.
    m.prism([(cx + (r + 0.14) * math.cos(math.tau * i / segs),
              cy + (r + 0.14) * math.sin(math.tau * i / segs), z - 0.34)
             for i in range(segs)],
            [(cx + r * math.cos(math.tau * i / segs),
              cy + r * math.sin(math.tau * i / segs), z + 0.10)
             for i in range(segs)], mat)
    if ribs and rib_mat is not None:
        for k in range(0, segs, max(1, segs // 8)):
            a = math.tau * k / segs
            ca, sa = math.cos(a), math.sin(a)
            m.beam((cx + ca * (r - 0.02), cy + sa * (r - 0.02), z + 0.12),
                   (cx, cy, z + h - 0.12), 0.22, rib_mat)
        m.block(cx, cy, z + h - 1.1, 0.34, 0.34, 1.1, rib_mat, top=(0.12, 0.12))


def gable_block(c, a, b, y, w, top, peak):
    c.body(a, b, y, w, top)
    c.gable(a, b, y, w, top, peak)


def stone_panel(m, cx, cy, ang, r, z, w, h, void, trim, *, arch=True):
    """Recessed arrow loop / window on a circular tower face."""
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa, ca
    off = r + 0.06
    hw = w / 2
    if arch:
        spring = z + h - hw
        n = 4
        outline = [(-hw, 0.0), (hw, 0.0)]
        outline += [(hw * math.cos(math.pi * i / n),
                     spring - z + hw * math.sin(math.pi * i / n))
                    for i in range(n + 1)]
    else:
        outline = [(-hw, 0.0), (hw, 0.0), (hw, h), (-hw, h)]
    pts = [(cx + ca * off + tx * u, cy + sa * off + ty * u, z + v)
           for u, v in outline]
    m.add(pts, [tuple(range(len(pts)))], void)
    # Stone surround.
    outer = [(u * 1.55, v) for u, v in outline]
    for a, b in zip(outer, outer[1:] + outer[:1]):
        m.beam((cx + ca * (off + 0.16) + tx * a[0],
                cy + sa * (off + 0.16) + ty * a[0], z + a[1] * 1.0),
               (cx + ca * (off + 0.16) + tx * b[0],
                cy + sa * (off + 0.16) + ty * b[0], z + b[1] * 1.0),
               0.20, trim)
    m.block(cx + ca * (off + 0.10), cy + sa * (off + 0.10), z - 0.28,
            0.75, 0.75, 0.30, trim)


def build(mesh, lod):
    granite = material("Olavinlinna fieldstone", (0.245, 0.230, 0.200), .94)
    ashlar = material("Olavinlinna ashlar", (0.335, 0.310, 0.265), .90)
    dark = material("Olavinlinna dark fieldstone", (0.155, 0.146, 0.132), .96)
    boulder = material("Olavinlinna water boulder", (0.205, 0.200, 0.185), .97)
    wet = material("Olavinlinna wet rock", (0.135, 0.137, 0.130), .96)
    shingle = material("Olavinlinna shingle", (0.090, 0.072, 0.058), .88)
    timber = material("Olavinlinna hoarding timber", (0.170, 0.120, 0.080), .92)
    brick = material("Olavinlinna brick", (0.325, 0.105, 0.065), .93)
    court = material("Olavinlinna court earth", (0.190, 0.175, 0.145), .97, double_sided=True)
    void = material("Olavinlinna arrow loop", (0.030, 0.029, 0.028), .98,
                    double_sided=True)
    m = mesh

    ring = dedupe(RING)
    wall_ring = list(reversed(smooth_loop(ring, 9, .5)))
    pre = smooth_loop(wall_ring, 4, .35)
    inner = smooth_loop(clamp_offset(pre, offset_ring(pre, -4.0), 4.6), 6, .5)

    # --- 1. Stepped boulder-granite water skirt into Lake Saimaa ---
    low = offset_ring(wall_ring, -2.4)
    shelf0 = offset_ring(wall_ring, 2.0)
    shelf1 = offset_ring(wall_ring, 1.35)
    shelf2 = offset_ring(wall_ring, 0.75)
    edge = offset_ring(wall_ring, 0.30)
    m.prism([(x, y, BASE) for x, y in low],
            [(x, y, -11.5) for x, y in shelf0], wet)
    m.prism([(x, y, -11.5) for x, y in shelf0],
            [(x, y, -6.0) for x, y in shelf1], boulder)
    m.prism([(x, y, -6.0) for x, y in shelf1],
            [(x, y, -1.0) for x, y in shelf2], dark)
    m.prism([(x, y, -1.0) for x, y in shelf2],
            [(x, y, 0.0) for x, y in edge], boulder)
    # Loose shoreline boulders.
    if lod < 2:
        bn = len(wall_ring)
        for i in range(bn):
            ax, ay = wall_ring[i]
            bx, by = wall_ring[(i + 1) % bn]
            dx, dy = bx - ax, by - ay
            seg = math.hypot(dx, dy)
            if seg < 2.5:
                continue
            ux, uy = dx / seg, dy / seg
            nx, ny = -uy, ux
            n_b = 2 if lod == 0 else 1
            for k in range(n_b):
                t = (k + 0.5) / n_b
                px, py = ax + dx * t, ay + dy * t
                wob = 1.0 + 1.6 * ((math.sin(i * 7.3 + k * 3.1) * .5 + .5))
                m.block(px + nx * (1.0 + wob * .5), py + ny * (1.0 + wob * .5),
                        -1.4, wob, wob * .8, 1.5 + wob * .4, boulder,
                        top=(wob * .7, wob * .55))
                if lod == 0:
                    m.block(px + nx * (2.0 + wob * .8), py + ny * (2.0 + wob * .8),
                            -2.6, wob * .7, wob * .55, 1.9, wet)

    # --- 2. Battered curtain wall, walk, parapet and machicolation ---
    batter_outer = offset_ring(wall_ring, 0.62)
    batter_inner = offset_ring(wall_ring, 0.10)
    band_walls(m, batter_outer, batter_inner, 0.0, 2.5, dark)
    cap_band(m, batter_outer, batter_inner, 2.5, dark)
    band_walls(m, wall_ring, inner, 0.0, WALL_TOP, granite)
    cap_band(m, wall_ring, inner, WALL_TOP, granite)
    if lod < 2:
        band_walls(m, offset_ring(wall_ring, .12), offset_ring(wall_ring, -.10),
                   WALL_TOP - .55, WALL_TOP, ashlar)
        # Corbelled machicolation course under the walk.
        bn = len(wall_ring)
        for i in range(bn):
            ax, ay = wall_ring[i]
            bx, by = wall_ring[(i + 1) % bn]
            dx, dy = bx - ax, by - ay
            seg = math.hypot(dx, dy)
            if seg < 2.0:
                continue
            ux, uy = dx / seg, dy / seg
            nx, ny = -uy, ux
            cnt = max(1, int(seg / 2.8))
            for k in range(cnt):
                t = (k + .5) / cnt
                px, py = ax + dx * t, ay + dy * t
                m.block(px + nx * 0.30, py + ny * 0.30, WALL_TOP - 1.15,
                        0.42, 0.42, 0.65, ashlar, top=(0.52, 0.52))
        # Crenellated parapet on the outer edge of the walk.
        band_walls(m, offset_ring(wall_ring, 0.06), offset_ring(wall_ring, -.62),
                   9.5, 10.5, granite)
        cap_band(m, offset_ring(wall_ring, 0.06), offset_ring(wall_ring, -.62),
                 10.5, ashlar)
        bn = len(wall_ring)
        for i in range(bn):
            ax, ay = wall_ring[i]
            bx, by = wall_ring[(i + 1) % bn]
            dx, dy = bx - ax, by - ay
            seg = math.hypot(dx, dy)
            if seg < 2.0:
                continue
            ux, uy = dx / seg, dy / seg
            nx, ny = -uy, ux
            cnt = max(1, int(seg / 3.2))
            for k in range(cnt):
                t = (k + .5) / cnt
                px, py = ax + dx * t + nx * 0.06, ay + dy * t + ny * 0.06
                m.block(px, py, 10.5, 0.55, 0.65, 0.85, ashlar)

    # Courtyard floor over the whole ring.
    court_floor(m, wall_ring, court, base=BASE)

    # --- 3. Three cylindrical lake-face keeps ---
    for ti, ((tx, ty), tr, top, ch) in enumerate(TOWERS):
        nseg = 16
        outer = [(tx + math.cos(math.tau * i / nseg) * (tr + .3),
                  ty + math.sin(math.tau * i / nseg) * (tr + .3))
                 for i in range(nseg)][::-1]
        inner_t = [(tx + math.cos(math.tau * i / nseg) * (tr - 2.0),
                    ty + math.sin(math.tau * i / nseg) * (tr - 2.0))
                   for i in range(nseg)][::-1]
        # Battered base.
        m.prism([(tx + math.cos(math.tau * i / nseg) * (tr + 1.05),
                  ty + math.sin(math.tau * i / nseg) * (tr + 1.05), -0.8)
                 for i in range(nseg)],
                [(tx + math.cos(math.tau * i / nseg) * (tr + .30),
                  ty + math.sin(math.tau * i / nseg) * (tr + .30), 3.2)
                 for i in range(nseg)], dark)
        band_walls(m, outer, inner_t, 0.0, top, granite)
        cap_band(m, outer, inner_t, top, granite)
        if lod < 2:
            for z in (5.0, 9.5, 13.5, top - 1.8):
                if z >= top - 0.5:
                    continue
                ring_o = [(tx + math.cos(math.tau * i / nseg) * (tr + .44),
                           ty + math.sin(math.tau * i / nseg) * (tr + .44))
                          for i in range(nseg)]
                ring_i = [(tx + math.cos(math.tau * i / nseg) * (tr + .24),
                           ty + math.sin(math.tau * i / nseg) * (tr + .24))
                          for i in range(nseg)]
                band_walls(m, ring_o, ring_i, z, z + 0.34, ashlar)
            # Recessed arrow loops / embrasures.
            n_loop = 6 if lod == 0 else 3
            for k in range(n_loop):
                a = math.tau * k / n_loop + ti * 0.4
                stone_panel(m, tx, ty, a, tr + .36, 5.6, .42, 1.7, void, ashlar)
                stone_panel(m, tx, ty, a + .18, tr + .36, 11.3, .42, 1.5, void, ashlar)
            # Overhanging corbelled timber hoarding gallery.
            gz = top - 3.3
            for k in range(nseg):
                a = math.tau * k / nseg
                ca, sa = math.cos(a), math.sin(a)
                m.beam((tx + ca * (tr - .1), ty + sa * (tr - .1), gz),
                       (tx + ca * (tr + 1.35), ty + sa * (tr + 1.35), gz + .55),
                       0.30, timber)
                if lod == 0 and k % 2 == 0:
                    m.beam((tx + ca * (tr + .05), ty + sa * (tr + .05), gz - 1.7),
                           (tx + ca * (tr + 1.15), ty + sa * (tr + 1.15), gz + .1),
                           0.22, timber)
            annulus(m, tx, ty, tr + .35, tr + 1.55, gz + .55, 0.35, timber, nseg)
            # Gallery railing.
            for k in range(nseg):
                a = math.tau * k / nseg
                ca, sa = math.cos(a), math.sin(a)
                m.block(tx + ca * (tr + 1.42), ty + sa * (tr + 1.42), gz + .90,
                        0.22, 0.22, 1.05, timber)
                a1 = math.tau * (k + 1) / nseg
                m.beam((tx + ca * (tr + 1.42), ty + sa * (tr + 1.42), gz + 1.88),
                       (tx + math.cos(a1) * (tr + 1.42),
                        ty + math.sin(a1) * (tr + 1.42), gz + 1.88), 0.20, timber)
            # Shallow pent roof over the gallery.
            cone(m, tx, ty, gz + 1.9, tr + 1.7, 1.0, shingle, nseg)
        # Weathered shingle cone with ribs and finial.
        segs = 16 if lod == 0 else 10
        cone(m, tx, ty, top, tr + .6, ch, shingle, segs,
             ribs=segs if lod == 0 else 0, rib_mat=timber)

    # --- 4. Great Hall (Suurtupa) and courtyard ranges ---
    c = Masonry(mesh, lod, stone=(.300, .285, .250), trim=(.405, .380, .325),
                roof=(.105, .085, .070), base=0.0, brick=(.325, .105, .065))
    # Great Hall: stone base, brick upper band, stepped courtyard gables.
    gx0, gx1, gy, gw = -66.0, -48.0, 0.0, 12.0
    c.body(gx0, gx1, gy, gw, 10.0)
    m.block(0.5 * (gx0 + gx1), gy, 10.0, gx1 - gx0, gw, 2.2, brick)
    if lod < 2:
        for gx in (gx0 + 0.4, gx1 - 0.4):
            gable = [(gx - 0.6, gy - gw / 2, 11.8), (gx - 0.6, gy + gw / 2, 11.8),
                     (gx - 0.6, gy + gw / 2, 13.0), (gx - 0.6, gy + gw * .28, 13.0),
                     (gx - 0.6, gy + gw * .28, 14.1), (gx - 0.6, gy, 16.2),
                     (gx - 0.6, gy - gw * .28, 14.1), (gx - 0.6, gy - gw * .28, 13.0),
                     (gx - 0.6, gy - gw / 2, 13.0)]
            m.prism([(x, y, z) for x, y, z in gable],
                    [(x + (1.2 if gx < -50 else -1.2), y, z) for x, y, z in gable],
                    brick)
        # Pitched shingle roof.
        c.gable(gx0 + .2, gx1 - .2, gy, gw - .25, 12.2, 16.0, mat=shingle)
        for wx in (gx0 + 4.0, gx0 + 8.5, gx0 + 13.0):
            c.window(face(wx, gy - gw / 2, 0.0, 0, -1), 0.0, 4.6, 2.4, 5.6, lights=2)
            c.window(face(wx, gy + gw / 2, 0.0, 0, 1), 0.0, 4.6, 2.4, 5.6, lights=2)
        # Great Hall courtyard door.
        c.arch(face(gx1, gy, 0.0, 1, 0), 0.0, 0.0, 3.2, 5.2, pane=void)
        c.arch(face(gx0, gy, 0.0, -1, 0), 0.0, 0.0, 3.2, 5.2, pane=void)

    # Church with slender spire in the church yard.
    chx0, chx1, chy, chw = -42.0, -33.0, 11.0, 10.0
    c.body(chx0, chx1, chy, chw, 10.0)
    m.block(0.5 * (chx0 + chx1), chy, 10.0, chx1 - chx0, chw, 1.6, brick)
    c.gable(chx0 + .2, chx1 - .2, chy, chw - .2, 10.0, 14.0, mat=shingle)
    if lod < 2:
        c.window(face(chx0, chy, 0.0, -1, 0), 0.0, 3.6, 2.2, 5.2, lights=2)
        c.window(face(chx1, chy, 0.0, 1, 0), 0.0, 3.6, 2.2, 5.2, lights=2)
        for wy in (chy - 3.4, chy + 3.4):
            c.window(face(chx0 + 4.5, wy, 0.0, 0, -1), 0.0, 3.6, 2.0, 4.6, lights=2)
    shaft = [(-37.5 + math.cos(t) * 2.6, 11.0 + math.sin(t) * 2.6)
             for t in (math.tau * i / 8 for i in range(8))]
    m.prism([(x, y, 0.0) for x, y in shaft],
            [(x, y, 15.0) for x, y in shaft], granite)
    m.prism([(x, y, 15.0) for x, y in shaft],
            [(x, y, 16.2) for x, y in [(x + (x + 37.5) * .08, y + (y - 11.0) * .08)
                                       for x, y in shaft]], ashlar)
    cone(m, -37.5, 11.0, 16.2, 3.1, 6.8, shingle, 10 if lod == 0 else 6,
         ribs=8 if lod == 0 else 0, rib_mat=timber)
    if lod < 2:
        for k in range(4):
            a = math.tau * k / 4
            stone_panel(m, -37.5, 11.0, a, 2.65, 10.8, .55, 2.0, void, ashlar,
                        arch=False)

    # Low ranges in the south, east and west courts with stepped gables.
    ranges = [(-20.0, 6.0, -21.0, 6.0, 7.0, 9.5),
              (20.0, 44.0, -11.0, 6.0, 7.0, 9.5),
              (55.0, 70.0, 12.0, 8.0, 7.5, 10.0),
              (-58.0, -46.0, -24.0, 6.0, 6.5, 9.0)]
    for ri, (a, b, y, w, top, peak) in enumerate(ranges):
        c.body(a, b, y, w, top)
        m.block((a + b) / 2, y, top - 0.9, b - a, w, 0.9, brick)
        c.gable(a + .2, b - .2, y, w - .2, top, peak, mat=shingle)
        if lod < 2:
            c.window(face(a + 1.5, y - w / 2, 0.0, 0, -1), 0.0, 3.0, 2.0, 3.8,
                     lights=2)
            c.window(face(b - 1.5, y + w / 2, 0.0, 0, 1), 0.0, 3.0, 2.0, 3.8,
                     lights=2)
        # Courtyard-facing stepped gable.
        if lod == 0 and ri < 3:
            gy = y + w / 2 + 0.02
            gwid = min(4.5, (b - a) * .4)
            prof = [(a + (b - a) * .5 - gwid, gy, top - .1),
                    (a + (b - a) * .5 - gwid, gy, top + 1.2),
                    (a + (b - a) * .5 - gwid * .45, gy, top + 1.2),
                    (a + (b - a) * .5, gy, top + 2.6),
                    (a + (b - a) * .5 + gwid * .45, gy, top + 1.2),
                    (a + (b - a) * .5 + gwid, gy, top + 1.2),
                    (a + (b - a) * .5 + gwid, gy, top - .1)]
            m.prism([(x, y0, z) for x, y0, z in prof],
                    [(x, y0 + .35, z) for x, y0, z in prof], brick)

    # Saint Erik's tower stump in the inner court (collapsed 16th c.).
    stump = [(-19 + math.cos(t) * 3.5, -4 + math.sin(t) * 3.5)
             for t in (math.tau * i / 10 for i in range(10))][::-1]
    band_walls(m, stump, offset_ring(stump, -1.2), 0.0, 6.5, granite)
    if lod < 2:
        crest = [(x, y, 6.5 + (1.2 if i % 3 == 0 else 0.0))
                 for i, (x, y) in enumerate(stump)]
        m.prism([(x, y, 5.6) for x, y in stump], crest, dark)
        stone_panel(m, -19.0, -4.0, math.pi * 0.5, 3.45, 1.2, 1.0, 3.4,
                    void, ashlar, arch=False)

    if lod >= 2:
        return

    # Gate house at the west curtain: recessed arch, portcullis and gable.
    f = face(-83.0, 0.0, 0.0, -1, 0)
    c.arch(f, 0.0, 0.0, 3.4, 5.0, pane=void)
    gable_block(c, -83.0, -76.0, 0.0, 12.0, 11.0, 14.0)
    if lod == 0:
        for k in range(6):
            y = -1.7 + k * 0.68
            m.block(-83.35, y, 3.2, 0.18, 0.18, 4.4, timber)
        for z in (3.4, 4.4):
            m.block(-83.35, 0.0, z, 0.18, 3.6, 0.18, timber)
        c.window(face(-83.0, 0.0, 0.0, -1, 0), 0.0, 7.4, 1.8, 2.6, lights=1)

    # Rubble and fallen masonry in the courts.
    if lod == 0:
        for i in range(18):
            x = -58.0 + 110.0 * ((math.sin(i * 12.7) * .5 + .5))
            y = -18.0 + 40.0 * ((math.sin(i * 9.1 + 2.0) * .5 + .5))
            w = 0.8 + 1.8 * ((math.sin(i * 5.3 + 1.0) * .5 + .5))
            m.block(x, y, 0.05, w, w * .75, 0.5 + w * .4, boulder,
                    top=(w * .7, w * .5))


if __name__ == "__main__":
    export("olavinlinna", SIZE, build)
