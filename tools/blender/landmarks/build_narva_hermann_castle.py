"""Narva Hermann Castle (Hermanni linnus) — mid-1944 battle-damaged state, Estonia (spec 0010 R20a).

13th-16th century Danish / Livonian Order fortress on the steep western limestone
bluff overlooking the Narva River directly opposite Ivangorod Fortress. Dominated by
the massive buff-limestone Convent Quadrangle, the ~42.5 m square white-plastered Tall
Hermann (Pikk Hermann) donjon, riverside Dansker tower, and northern outer bailey.

Mid-1944 state: SHELLED / ROOFLESS FRONT-LINE FORTRESS RUIN. Old Narva was
devastated by Soviet air raids on 6-8 March 1944, and the castle stood on the German
Narva River front line under heavy artillery bombardment throughout spring-July 1944
(culminating in the 25-26 July assault). The model depicts the post-March/summer 1944
war-damaged state: all timber roofs and Tall Hermann's overhanging timber hoarding
and gable roof destroyed/burnt (those seen today are 1950-1986 reconstructions),
leaving the monumental ~42.5 m white-plastered square Hermann tower shaft with a
broken roofless masonry crest, the roofless buff-limestone Convent walls, riverside
battered escarpment and triple-arched buttress wall, Dansker stump, SE turret stub,
and northern bailey curtain walls enclosing the courtyard terraces. No flags.

Round 38 (wave 38A, model-only polish): warmer Ordovician limestone, chamfered
dressed quoins, recessed embrasures and gun loops, vaulted courtyard casemate
openings, stepped cliff-course bands and battered river-bastion buttresses, jagged
fractured crests with charred timber beam stubs, richer Tall Hermann cornice scars /
crenellation stubs and interior rubble heaps. Footprint, origin, heading and height
envelope are unchanged.

OSM anchor: relation/5434281 (Narva Hermanni linnus) + relation/5434278 (Tall
Hermann) in estonia-261204.osm.pbf; oriented envelope 108.938 x 61.415 m, heading
341.4439 deg (+X NNW toward north bailey, -X SSE toward convent south wall, -Y ENE
down the 20 m cliff to the Narva River, +Y WSW toward Tall Hermann).

Height source: europe-30m-tiles-1944 (tile 55,7; outer ring 5.98..25.98 m MSL,
centre 19.56 m MSL). Uses ground_fit = "max_skirt" with -24.0 m battered limestone
cliff footings down to river level.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (108.938, 61.415)
BASE = -24.0  # Reaches below 5.98 m river shore from 25.98 m max_skirt crown

# Exact relation/5434281 outer ring in heading 341.4439 deg local coords
OUTER_RING = [
    (-53.3, -2.4), (-48.6, 30.7), (-18.2, 26.9), (-17.9, 30.7),
    (5.6, 28.9), (5.4, 26.1), (51.5, 21.9), (52.9, 21.8),
    (48.7, -14.9), (54.3, -23.0), (54.5, -30.2), (48.3, -29.7),
    (44.5, -25.7), (40.9, -21.9), (-5.9, -21.6), (-26.7, -20.0),
    (-27.7, -26.1), (-28.4, -30.7), (-40.6, -28.7), (-38.9, -17.8),
    (-54.5, -15.3), (-53.9, -6.7),
]

YARD = -1.05  # Courtyard terrace top


def make_materials():
    return {
        # Narva warm honey-buff Ordovician limestone walls (linear RGB calibrated for noon sun)
        "limestone": material("NarvaLimestone", (0.410, 0.300, 0.180), 0.93),
        # Pale dressed quoin / surround ashlar
        "dressed": material("NarvaDressedAshlar", (0.510, 0.420, 0.285), 0.90),
        # Darker weathered cliff escarpment / lower retaining bastion masonry
        "cliff": material("NarvaCliffStone", (0.270, 0.205, 0.135), 0.96),
        # Tall Hermann weathered off-white limewash plaster (muted against noon glare)
        "plaster": material("NarvaHermannPlaster", (0.540, 0.520, 0.480), 0.91),
        # Charred/broken roofless wall crests & shell damage
        "ruin": material("NarvaRuinCrest", (0.180, 0.155, 0.130), 0.97),
        # Shadowed riverside blind-arch / casemate recesses (warm dark stone)
        "void": material("NarvaArchVoid", (0.062, 0.050, 0.038), 0.97, double_sided=True),
        # Muted courtyard gravel/earth terrace
        "yard": material("NarvaYard", (0.135, 0.130, 0.100), 0.96),
        # Charred roof-truss / joist stubs
        "timber": material("NarvaCharredTimber", (0.048, 0.040, 0.032), 0.98),
        # Fallen limestone rubble
        "rubble": material("NarvaRubble", (0.240, 0.200, 0.150), 0.97),
    }


def _rot_pt(cx, cy, lx, ly, ang_deg):
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)


def rb(m, cx, cy, ang_deg, length, thick, z0, z1, mat):
    """Rotated masonry block: length along the wall, thick normal to it."""
    hl, hw = length * 0.5, thick * 0.5
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    lo = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z0) for lx, ly in corners]
    hi = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z1) for lx, ly in corners]
    m.prism(lo, hi, mat)


def stone_seg(m, a, b, normal, width, depth, mat):
    """Box following segment a->b, `width` in the wall plane, `depth` along normal."""
    ax, ay, az = a
    bx, by, bz = b
    axis = (bx - ax, by - ay, bz - az)
    L = math.sqrt(sum(c * c for c in axis))
    if L < 1e-4:
        return
    axis = tuple(c / L for c in axis)
    nx, ny, nz = normal
    # in-plane perpendicular = normal x axis
    px = ny * axis[2] - nz * axis[1]
    py = nz * axis[0] - nx * axis[2]
    pz = nx * axis[1] - ny * axis[0]
    pl = math.sqrt(px * px + py * py + pz * pz) or 1.0
    px, py, pz = px / pl, py / pl, pz / pl
    hw, hd = width * 0.5, depth * 0.5
    lo = []
    hi = []
    for s in (-1, 1):
        for t in (-1, 1):
            ox = nx * hd * t + px * hw * s
            oy = ny * hd * t + py * hw * s
            oz = nz * hd * t + pz * hw * s
            lo.append((ax + ox, ay + oy, az + oz))
            hi.append((bx + ox, by + oy, bz + oz))
    m.prism([lo[0], lo[1], lo[3], lo[2]], [hi[0], hi[1], hi[3], hi[2]], mat)


def arch_panel(m, cx, cy, ang_deg, side, thick, u_half, z_base, z_spring, mat):
    """Flat dark arched recess panel just proud of a wall face (double-sided)."""
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    off = thick * 0.5 + 0.02
    cx0 = cx + nx * off
    cy0 = cy + ny * off
    n = 9
    pts = [(-u_half, z_base), (u_half, z_base), (u_half, z_spring)]
    for k in range(1, n):
        a = math.pi * (1.0 - k / n)
        pts.append((u_half * math.cos(a), z_spring + u_half * math.sin(a)))
    pts.append((-u_half, z_spring))
    verts = [(cx0 + ca * u, cy0 + sa * u, z) for u, z in pts]
    mid = (cx0, cy0, 0.5 * (z_base + z_spring + u_half))
    verts.append(mid)
    c = len(verts) - 1
    faces = [(c, i, (i + 1) % len(pts)) for i in range(len(pts))]
    m.add(verts, faces, mat)


def arch_ring(m, cx, cy, ang_deg, side, thick, u_half, z_base, z_spring, mat, *, lodge=0.16):
    """Dressed stone voussoir ring around an arched opening."""
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    off = thick * 0.5 + lodge * 0.5
    n = 7
    pts = [(cx + nx * off + ca * u_half, cy + ny * off + sa * u_half, z_spring)]
    for k in range(1, n + 1):
        a = math.pi * (1.0 - k / n)
        pts.append((cx + nx * off + ca * u_half * math.cos(a),
                    cy + ny * off + sa * u_half * math.cos(a),
                    z_spring + u_half * math.sin(a)))
    pts.append((cx + nx * off - ca * u_half, cy + ny * off - sa * u_half, z_base))
    pts.insert(0, (cx + nx * off + ca * u_half, cy + ny * off + sa * u_half, z_base))
    normal = (nx, ny, 0.0)
    for a, b in zip(pts, pts[1:]):
        stone_seg(m, a, b, normal, 0.62, 0.34, mat)


def embrasure(m, cx, cy, ang_deg, side, thick, z0, mat_void, mat_trim, *, w=1.05, h=1.9, lod=0):
    """Recessed dark window / embrasure with a dressed surround."""
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    fx, fy = cx + nx * (thick * 0.5), cy + ny * (thick * 0.5)
    # dark panel sits just proud of the face
    rb(m, fx + nx * 0.02, fy + ny * 0.02, ang_deg, w, 0.18, z0, z0 + h, mat_void)
    if lod > 0:
        return
    # dressed jambs, sill and lintel stand proud around the recess
    for u in (-(w * 0.5 + 0.15), (w * 0.5 + 0.15)):
        px, py = fx + ca * u, fy + sa * u
        rb(m, px + nx * 0.10, py + ny * 0.10, ang_deg, 0.30, 0.30, z0 - 0.12, z0 + h + 0.12, mat_trim)
    rb(m, fx + nx * 0.10, fy + ny * 0.10, ang_deg, w + 0.60, 0.30, z0 + h, z0 + h + 0.28, mat_trim)
    rb(m, fx + nx * 0.12, fy + ny * 0.12, ang_deg, w + 0.70, 0.36, z0 - 0.28, z0, mat_trim)


def gun_loop(m, cx, cy, ang_deg, side, thick, z0, mat_void, mat_trim):
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    fx, fy = cx + nx * (thick * 0.5), cy + ny * (thick * 0.5)
    rb(m, fx + nx * 0.02, fy + ny * 0.02, ang_deg, 0.28, 0.18, z0, z0 + 1.35, mat_void)
    rb(m, fx + nx * 0.08, fy + ny * 0.08, ang_deg, 0.64, 0.28, z0 - 0.20, z0, mat_trim)
    rb(m, fx + nx * 0.08, fy + ny * 0.08, ang_deg, 0.52, 0.28, z0 + 1.35, z0 + 1.52, mat_trim)


def quoins(m, x, y, ang_deg, thick, z0, z1, mat, *, inward_sign=1):
    """Alternating dressed corner quoins, flush with the corner and proud of both faces."""
    ux = math.cos(math.radians(ang_deg)) * inward_sign
    uy = math.sin(math.radians(ang_deg)) * inward_sign
    n = max(1, int((z1 - z0) / 1.12))
    for k in range(n):
        ln = 1.55 if k % 2 == 0 else 1.05
        zz0 = z0 + (z1 - z0) * k / n
        zz1 = min(z1, z0 + (z1 - z0) * (k + 1) / n) - 0.05
        if zz1 <= zz0 + 0.1:
            continue
        rb(m, x + ux * ln * 0.5, y + uy * ln * 0.5, ang_deg, ln, thick + 0.20, zz0, zz1, mat)


def wall(m, x0, y0, x1, y1, z0, z1, thick, mat, crest_mat, mats, *,
         lod=0, bays=4, seed=0, embrasures=0, loops=0, quoin=True, both=True):
    """Roofless limestone wall with fractured crest, quoins, embrasures and gun loops."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.3:
        return
    ang = math.degrees(math.atan2(dy, dx))
    r = math.radians(ang)
    ca, sa = math.cos(r), math.sin(r)
    nb = 1 if lod == 2 else bays
    top_heights = []
    for i in range(nb):
        u0, u1 = i / nb, (i + 1) / nb
        ax, ay = x0 + dx * u0, y0 + dy * u0
        bx, by = x0 + dx * u1, y0 + dy * u1
        dz = (math.sin((i + seed) * 2.27) * 0.9
              - (1.35 if (i + seed) % 5 == 3 else 0.0)
              - (0.75 if (i * 3 + seed) % 7 == 2 else 0.0))
        zh = max(z0 + 3.0, z1 + dz) if lod < 2 else z1
        top_heights.append(zh)
        m.prism(
            [(ax - sa * thick * 0.5, ay + ca * thick * 0.5, z0),
             (bx - sa * thick * 0.5, by + ca * thick * 0.5, z0),
             (bx + sa * thick * 0.5, by - ca * thick * 0.5, z0),
             (ax + sa * thick * 0.5, ay - ca * thick * 0.5, z0)],
            [(ax - sa * thick * 0.5, ay + ca * thick * 0.5, zh),
             (bx - sa * thick * 0.5, by + ca * thick * 0.5, zh),
             (bx + sa * thick * 0.5, by - ca * thick * 0.5, zh),
             (ax + sa * thick * 0.5, ay - ca * thick * 0.5, zh)],
            mat)
        if crest_mat is not None:
            ct = thick + 0.16
            m.prism(
                [(ax - sa * ct * 0.5, ay + ca * ct * 0.5, zh),
                 (bx - sa * ct * 0.5, by + ca * ct * 0.5, zh),
                 (bx + sa * ct * 0.5, by - ca * ct * 0.5, zh),
                 (ax + sa * ct * 0.5, ay - ca * ct * 0.5, zh)],
                [(ax - sa * ct * 0.5, ay + ca * ct * 0.5, zh + 0.42),
                 (bx - sa * ct * 0.5, by + ca * ct * 0.5, zh + 0.42),
                 (bx + sa * ct * 0.5, by - ca * ct * 0.5, zh + 0.42),
                 (ax + sa * ct * 0.5, ay - ca * ct * 0.5, zh + 0.42)],
                crest_mat)

    if lod == 2:
        return

    sides = (1, -1) if both else (1,)
    for i in range(embrasures):
        t = (i + 0.5) / max(1, embrasures)
        px, py = x0 + dx * t, y0 + dy * t
        zz = z1 - 5.2 - 0.9 * (i % 2)
        for s in sides:
            embrasure(m, px, py, ang, s, thick, zz, mats["void"], mats["dressed"], lod=lod)
    if lod == 0:
        for i in range(loops):
            t = (i + 0.5) / max(1, loops)
            px, py = x0 + dx * t, y0 + dy * t
            for s in sides:
                gun_loop(m, px, py, ang, s, thick, z1 - 2.4, mats["void"], mats["dressed"])
        if quoin:
            quoins(m, x0, y0, ang, thick, z0, top_heights[0], mats["dressed"], inward_sign=1)
            quoins(m, x1, y1, ang, thick, z0, top_heights[-1], mats["dressed"], inward_sign=-1)
        # charred roof-truss / joist stubs on the broken crest
        stubs = max(1, int(L / 9.0))
        for i in range(stubs):
            t = (i + 0.5) / stubs
            px, py = x0 + dx * t, y0 + dy * t
            bz = top_heights[min(nb - 1, int(t * nb))] + 0.10
            if (i + seed) % 3 == 0:
                m.block(px, py, bz - 0.55, 0.34, 0.34, 1.65, mats["timber"])


def heap(m, x, y, w, l, h, mat, *, seed=0):
    """Tapered fallen-masonry heap seated on the courtyard terrace."""
    m.block(x, y, YARD - 0.15, w, l, h, mat, top=(w * 0.62, l * 0.60))
    m.block(x + w * 0.18, y - l * 0.10, YARD - 0.1, w * 0.55, l * 0.50, h * 0.62, mat,
            top=(w * 0.30, l * 0.28))
    for k in range(3):
        ox = (math.sin(seed + k * 2.1) * 0.5) * w
        oy = (math.cos(seed + k * 1.7) * 0.5) * l
        m.block(x + ox, y + oy, YARD - 0.08, 1.4 + 0.4 * k, 1.0 + 0.3 * k, 0.55, mat,
                top=(0.7, 0.5))


def build(m, lod):
    mats = make_materials()

    # Ensure OUTER_RING is CCW so cliff skirt normals point outward
    area2 = sum(
        OUTER_RING[i][0] * OUTER_RING[(i + 1) % len(OUTER_RING)][1]
        - OUTER_RING[(i + 1) % len(OUTER_RING)][0] * OUTER_RING[i][1]
        for i in range(len(OUTER_RING))
    )
    ring = list(OUTER_RING) if area2 > 0 else list(reversed(OUTER_RING))

    # --- 1. Flared Battered Limestone Riverbank Escarpment & Courtyard Terrace (-24.0 .. -1.0 m) ---
    cx_r = sum(x for x, _ in ring) / len(ring)
    cy_r = sum(y for _, y in ring) / len(ring)

    def scaled(sf, z):
        return [(cx_r + (x - cx_r) * sf, cy_r + (y - cy_r) * sf, z) for x, y in ring]

    lo_b = scaled(1.045, BASE)
    hi_b = scaled(1.020, -1.0)
    nr = len(ring)
    m.add(lo_b + hi_b, [(i, (i + 1) % nr, nr + (i + 1) % nr, nr + i) for i in range(nr)], mats["cliff"])

    # Stepped natural limestone / masonry course bands down the battered river bluff
    if lod < 2:
        n_band = 4 if lod == 0 else 2
        for k in range(n_band):
            t0 = k / n_band
            t1 = (k + 0.62) / n_band
            z0 = BASE + (-1.0 - BASE) * t0
            z1 = BASE + (-1.0 - BASE) * t1
            sf0 = 1.045 - (1.045 - 1.020) * t0
            sf1 = 1.045 - (1.045 - 1.020) * t1
            band0 = scaled(sf0 + 0.004, z0)
            band1 = scaled(sf1 + 0.004, z1 + 0.28)
            m.add(band0 + band1,
                  [(i, (i + 1) % nr, nr + (i + 1) % nr, nr + i) for i in range(nr)],
                  mats["rubble"] if k % 2 else mats["cliff"])
        # Battered river-bastion buttresses rooted in the cliff face
        for i in range(0, nr, 3):
            j = (i + 1) % nr
            mx = 0.5 * (ring[i][0] + ring[j][0])
            my = 0.5 * (ring[i][1] + ring[j][1])
            d = math.hypot(mx - cx_r, my - cy_r) or 1.0
            nx, ny = (mx - cx_r) / d, (my - cy_r) / d
            ang = math.degrees(math.atan2(ring[j][1] - ring[i][1], ring[j][0] - ring[i][0]))
            seg = math.hypot(ring[j][0] - ring[i][0], ring[j][1] - ring[i][1])
            for zz in (-19.0, -13.5, -8.0):
                wd = 2.0
                rb(m, mx + nx * 0.55, my + ny * 0.55, ang, min(seg * 0.8, 4.2), wd,
                   zz, zz + 4.6, mats["cliff"])
                rb(m, mx + nx * 0.62, my + ny * 0.62, ang, min(seg * 0.8, 4.2), wd + 0.25,
                   zz + 4.6, zz + 5.0, mats["rubble"])

    convent_quad = [(-53.5, -16.0), (-5.0, -21.2), (-5.0, +29.0), (-48.6, +30.5)]
    bailey_quad = [(-5.5, -21.4), (+48.5, -21.0), (+52.5, +21.8), (-5.5, +28.5)]
    for quad in (convent_quad, bailey_quad):
        m.prism([(x, y, -1.6) for x, y in quad], [(x, y, YARD) for x, y in quad], mats["yard"])

    # --- 2. Monumental Convent Quadrangle (South half: x = -53..-3, y = -21..+29) ---
    # Four massive roofless buff-limestone fortress wings (~16.5 m above yard)
    wall(m, -48.5, +26.5, -18.5, +23.5, -1.2, 15.5, 7.2, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=6, seed=1, embrasures=3, loops=2)
    wall(m, -47.5, -14.5, -45.5, +27.5, -1.2, 15.8, 9.5, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=7, seed=3, embrasures=3, loops=2)
    wall(m, -52.5, -16.0, -5.0, -17.5, -1.2, 16.5, 8.0, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=8, seed=5, embrasures=4, loops=3)
    wall(m, -10.0, -17.0, -10.5, +13.0, -1.2, 14.2, 7.5, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=5, seed=7, embrasures=2, loops=2)

    # Courtyard (inner) elevations: articulated vaulted casemate openings
    if lod == 0:
        for i in range(4):
            x = -46.5 + i * 8.0
            arch_panel(m, x, -13.6, 0.0, 1, 8.0, 1.55, -1.2, 3.6, mats["void"])
            arch_ring(m, x, -13.6, 0.0, 1, 8.0, 1.55, -1.2, 3.6, mats["dressed"])
        for i in range(3):
            y = 2.0 + i * 8.0
            arch_panel(m, -16.6, y, 90.0, -1, 7.5, 1.35, -1.2, 3.2, mats["void"])
            arch_ring(m, -16.6, y, 90.0, -1, 7.5, 1.35, -1.2, 3.2, mats["dressed"])

    # Collapsed interior vault rubble inside the four gutted Convent wings
    if lod < 2:
        m.block(-28.0, -14.0, -1.2, 34.0, 5.0, 3.2, mats["rubble"], top=(26.0, 2.5))
        m.block(-46.5, +6.0, -1.2, 6.0, 30.0, 3.0, mats["rubble"], top=(3.0, 22.0))
        heap(m, -25.0, 8.0, 9.0, 6.0, 2.2, mats["rubble"], seed=2)
        heap(m, -39.0, -9.0, 7.0, 5.0, 1.8, mats["rubble"], seed=5)

    # --- 3. Tall Hermann (Pikk Hermann) Square Donjon Tower (x = -17.5..-2.5, y = +13.0..+28.0) ---
    m.block(-10.0, +20.5, -1.2, 15.4, 15.4, 15.7, mats["limestone"])
    # Battered dressed plinth and cornice scar rings
    m.block(-10.0, +20.5, -1.2, 16.0, 16.0, 1.3, mats["dressed"], top=(15.5, 15.5))
    m.block(-10.0, +20.5, 14.4, 15.8, 15.8, 1.3, mats["dressed"], top=(15.2, 15.2))
    m.block(-10.0, +20.5, 28.2, 15.5, 15.5, 0.9, mats["dressed"], top=(15.0, 15.0))
    # Hollow roofless upper plastered shaft (four thick walls around burnt interior)
    t_h = 41.0
    wall(m, -17.4, +13.2, -2.6, +13.2, 14.5, t_h, 2.4, mats["plaster"], mats["ruin"], mats,
         lod=lod, bays=4, seed=11, embrasures=2, loops=1)
    wall(m, -17.4, +27.8, -2.6, +27.8, 14.5, t_h - 0.8, 2.4, mats["plaster"], mats["ruin"], mats,
         lod=lod, bays=4, seed=13, embrasures=2, loops=1)
    wall(m, -17.4, +13.2, -17.4, +27.8, 14.5, t_h - 0.5, 2.4, mats["plaster"], mats["ruin"], mats,
         lod=lod, bays=3, seed=15, embrasures=1, loops=1)
    wall(m, -2.6, +13.2, -2.6, +27.8, 14.5, t_h + 0.4, 2.4, mats["plaster"], mats["ruin"], mats,
         lod=lod, bays=3, seed=17, embrasures=1, loops=1)
    if lod == 0:
        # Broken crenellation scars: surviving merlon teeth on the roofless crest
        for i, h in enumerate((1.15, 0.0, 1.5, 0.85, 0.0, 1.35)):
            zz = 41.0 + (0.4 if i > 2 else 0.0)
            m.block(-16.1 + i * 2.4, +12.1, zz - 0.2, 1.15, 0.9, h + 0.2, mats["plaster"])
        # Recessed tower window tiers on all four plaster faces
        for zz in (18.5, 24.0, 31.0):
            for (px, py, ang) in ((-10.0, +12.0, 0.0), (-10.0, +29.0, 0.0),
                                  (-18.0, +20.5, 90.0), (-2.0, +20.5, 90.0)):
                s = 1 if (ang == 0.0 and py < 20.0) or (ang == 90.0 and px < -10.0) else -1
                embrasure(m, px, py, ang, s, 2.4, zz, mats["void"], mats["dressed"],
                          w=0.85, h=1.7, lod=0)
    # Recessed interior floor slab inside burnt tower top
    m.block(-10.0, +20.5, 34.0, 11.0, 11.0, 2.5, mats["rubble"])
    heap(m, -10.0, +20.5, 7.0, 7.0, 2.2, mats["rubble"], seed=9)
    if lod == 0:
        for i in range(5):
            px = -15.0 + i * 2.6
            m.block(px, +18.0, 35.6, 0.42, 0.42, 2.0, mats["timber"])
    # Adjacent stair/gateway annex filling east side of tower footprint
    wall(m, +1.5, +13.0, +1.5, +27.5, -1.2, 15.0, 7.2, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=3, seed=19, embrasures=1, loops=1)
    if lod == 0:
        # Pointed gateway recess on the annex's north-east face
        arch_panel(m, +1.5, +20.2, 90.0, 1, 7.2, 1.7, -1.2, 4.3, mats["void"])
        arch_ring(m, +1.5, +20.2, 90.0, 1, 7.2, 1.7, -1.2, 4.3, mats["dressed"])

    # --- 4. SE Corner Round Watch Turret Stub (x = -52.5, y = -15.0) ---
    n_tur = 14 if lod == 0 else (10 if lod == 1 else 8)
    r_tur = 2.6
    m.prism(
        [(-52.8 + r_tur * math.cos(2 * math.pi * i / n_tur),
          -15.2 + r_tur * math.sin(2 * math.pi * i / n_tur), 4.0) for i in range(n_tur)],
        [(-52.8 + r_tur * math.cos(2 * math.pi * i / n_tur),
          -15.2 + r_tur * math.sin(2 * math.pi * i / n_tur), 19.5) for i in range(n_tur)],
        mats["limestone"])
    m.prism(
        [(-52.8 + r_tur * math.cos(2 * math.pi * i / n_tur),
          -15.2 + r_tur * math.sin(2 * math.pi * i / n_tur), 19.5) for i in range(n_tur)],
        [(-52.8 + (r_tur * 0.9) * math.cos(2 * math.pi * i / n_tur),
          -15.2 + (r_tur * 0.9) * math.sin(2 * math.pi * i / n_tur), 20.1) for i in range(n_tur)],
        mats["ruin"])
    if lod == 0:
        for k in range(4):
            a = math.tau * k / 4
            embrasure(m, -52.8 + r_tur * math.cos(a) * 0.98,
                      -15.2 + r_tur * math.sin(a) * 0.98,
                      math.degrees(a) + 90.0, 1, 1.0, 15.0, mats["void"], mats["dressed"],
                      w=0.5, h=1.1, lod=0)

    # --- 5. Riverside Dansker Tower & Triple-Arched Buttress Wall (x = -40..-27, y = -30..-19) ---
    # Battered limestone pier descending to the river shore
    m.prism(
        [(-34.0 + 6.6 * math.cos(2 * math.pi * i / 10), -25.0 + 5.8 * math.sin(2 * math.pi * i / 10), BASE)
         for i in range(10)],
        [(-34.0 + 5.6 * math.cos(2 * math.pi * i / 10), -25.0 + 4.8 * math.sin(2 * math.pi * i / 10), 7.5)
         for i in range(10)],
        mats["cliff"])
    wall(m, -39.0, -29.0, -29.0, -29.0, 7.0, 12.0, 1.6, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=3, seed=21, embrasures=1)
    wall(m, -39.0, -29.0, -39.0, -20.5, 7.0, 11.5, 1.6, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=3, seed=22)
    wall(m, -29.0, -29.0, -29.0, -20.5, 7.0, 11.8, 1.6, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=3, seed=23, embrasures=1)
    if lod == 0:
        for ax in (-22.0, -16.5, -11.0):
            arch_panel(m, ax, -21.5, 0.0, 1, 1.2, 1.25, -9.0, -1.5, mats["void"])
            arch_ring(m, ax, -21.5, 0.0, 1, 1.2, 1.25, -9.0, -1.5, mats["dressed"], lodge=0.22)
            m.block(ax, -21.3, -1.8, 4.4, 1.8, 1.0, mats["limestone"])
        # broken crest teeth on the Dansker box
        for i in range(6):
            m.block(-38.4 + i * 1.7, -29.0, 11.9 - (0.9 if i % 3 == 1 else 0.0),
                    0.9, 1.2, 1.0, mats["limestone"])

    # --- 6. North Outer Bailey Curtain Walls & NE Riverside Bastion (x = +5..+53, y = -22..+22) ---
    wall(m, +5.4, +24.0, +51.8, +20.2, -1.2, 9.5, 3.2, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=7, seed=25, embrasures=3, loops=3)
    wall(m, +51.2, +20.5, +47.8, -14.8, -1.2, 9.8, 3.4, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=6, seed=27, embrasures=2, loops=3)
    wall(m, -5.0, -19.5, +41.5, -19.8, -1.2, 9.2, 3.6, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=7, seed=29, embrasures=3, loops=3)
    # NE corner projecting riverside bastion
    m.block(+49.5, -25.8, BASE, 9.6, 8.8, -BASE + 9.0, mats["cliff"], top=(8.6, 7.8))
    wall(m, +45.5, -29.5, +53.5, -29.5, 8.5, 11.8, 1.8, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=3, seed=31)
    wall(m, +53.5, -29.5, +53.5, -22.0, 8.5, 11.4, 1.8, mats["limestone"], mats["ruin"], mats,
         lod=lod, bays=3, seed=32)

    if lod == 0:
        # Arched gate passage in the north curtain wall
        arch_panel(m, +28.0, +22.4, 0.0, 1, 3.2, 1.8, -1.2, 4.0, mats["void"])
        arch_ring(m, +28.0, +22.4, 0.0, 1, 3.2, 1.8, -1.2, 4.0, mats["dressed"])
        # Bailey rubble and broken wall-foot heaps
        heap(m, +18.0, +4.0, 8.0, 5.0, 1.9, mats["rubble"], seed=11)
        heap(m, +38.0, -2.0, 7.0, 5.0, 1.6, mats["rubble"], seed=14)
        heap(m, +8.0, -12.0, 6.0, 4.0, 1.5, mats["rubble"], seed=17)


if __name__ == "__main__":
    export("narva-hermann-castle", SIZE, build)
