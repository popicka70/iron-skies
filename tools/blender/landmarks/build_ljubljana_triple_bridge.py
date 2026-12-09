"""Triple Bridge (Tromostovje), Ljubljana — mid-1944 state (spec 0010, yugoslavia-nw-1944).

1842 central twin-arch limestone bridge (Giovanni Picco's Franz Bridge) expanded
1929-1932 by Slovenian architect Jože Plečnik with two asymmetrically fanning
pedestrian footbridges opening onto Prešeren Square (Prešernov trg), unified by
pale artificial-stone balustrades, spherical finials, sculpted lamp columns and
descending riverside stair terraces.

Mid-1944 state: completed 1932, standing intact over the Ljubljanica in mid-1944
(plain architectural exterior, no flags or banners).

Round 43N (wave 43N, model-only): the dressed Karst limestone masonry gains
radial voussoir arch rings on every deck face, coursed abutment and pier
mouldings, cutwater noses with stepped stone courses, carved balustrade rails
with turned balusters, moulded pedestals and Plečnik stone spheres, monumental
conical-topped lamp pedestals with glass lanterns, cambered paved decks with
kerb and cobble courses, and descending riverside stair flights.  The
32.784 x 10.352 m frame, 323 deg heading, Grade marker, -8.0 m footings and
5.2 m lamp apex are unchanged; all stone channels are <= 0.43 linear RGB.

OSM anchor: relation/6583849 (man_made=bridge, Tromostovje) in
slovenia-261204.osm.pbf. The relation has three outer decks; landmarks.py anchors
on the largest central deck (335.6 m2, oriented envelope 32.784 x 10.352 m,
bearing 322.6728 deg, +X NW toward Prešeren Square, -X SE toward Stritarjeva
ulica). All three fanning decks are placed in this exact unified coordinate frame
from the six pinned outer ways (442240121, 442240123, 442240124, 442240126,
442240128, 442240129). Height source: europe-30m-tiles-1944 (centre 288.48 m
MSL, bank span 288.1..290.3 m; RiverCarver carves Ljubljanica below). Deep -8.0 m
abutments and piers; Grade at the SE bank abutment (-16.0, 0.0).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (32.784, 10.352)
BASE = -8.0
DECK_Z = 1.65  # Roadway deck above local bank grade so twin arches clear the Ljubljanica


def _rot(cx: float, cy: float, ang: float, lx: float, ly: float) -> tuple[float, float]:
    c, s = math.cos(ang), math.sin(ang)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _sphere(m, x, y, z, r, mat, lod):
    sides = (10, 8, 6)[lod]
    section(m, x, y, [(z - r, r * .30), (z - r * .62, r * .78), (z, r),
                      (z + r * .62, r * .78), (z + r, r * .30)], mat, sides)


def _pedestal(m, x, y, z, mats, lod, *, sphere=True):
    stone = mats["balustrade"]
    trim = mats["stone"]
    m.block(x, y, z, 0.66, 0.66, 0.28, trim)
    m.block(x, y, z + 0.28, 0.52, 0.52, 0.62, stone)
    m.block(x, y, z + 0.90, 0.62, 0.62, 0.16, trim)
    m.block(x, y, z + 1.06, 0.56, 0.56, 0.10, trim)
    if sphere:
        _sphere(m, x, y, z + 1.16 + 0.20, 0.20, stone, lod)


def _lamp(m, x, y, z, mats, lod):
    """Monumental Plečnik lamp: moulded pedestal, shaft, glass lantern, cone."""
    stone = mats["balustrade"]
    trim = mats["stone"]
    glass = mats["lamp"]
    m.block(x, y, z, 0.82, 0.82, 0.30, trim)
    m.block(x, y, z + 0.30, 0.66, 0.66, 0.30, stone)
    m.block(x, y, z + 0.60, 0.72, 0.72, 0.14, trim)
    section(m, x, y, [(z + 0.74, 0.24), (z + 0.86, 0.28), (z + 1.66, 0.20),
                      (z + 1.82, 0.24)], stone, (8, 8, 6)[lod])
    m.block(x, y, z + 1.82, 0.56, 0.56, 0.18, trim)
    # glass lantern with corner mullions
    section(m, x, y, [(z + 2.00, 0.22), (z + 2.06, 0.30), (z + 2.72, 0.30),
                      (z + 2.78, 0.22)], glass, 8)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            m.beam((x + 0.29 * math.cos(a), y + 0.29 * math.sin(a), z + 2.02),
                   (x + 0.29 * math.cos(a), y + 0.29 * math.sin(a), z + 2.74),
                   0.06, trim, sides=4)
    # conical stone cap and finial orb
    section(m, x, y, [(z + 2.80, 0.34), (z + 3.10, 0.26), (z + 3.30, 0.12)],
            stone, 8)
    _sphere(m, x, y, z + 3.44, 0.11, trim, lod)


def _balustrade(m, p0, p1, z0, mats, lod, *, lamps=True, pedestal_every=5.4):
    """Plečnik pale stone parapet: plinth, turned balusters, rail, spheres, lamps."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 1.0:
        return
    ux, uy = dx / L, dy / L
    stone = mats["balustrade"]
    trim = mats["stone"]
    # continuous plinth and coping rails (embedded into the deck edge)
    m.beam((p0[0], p0[1], z0 + 0.12), (p1[0], p1[1], z0 + 0.12), 0.40, trim,
           depth=0.36, sides=4)
    m.beam((p0[0], p0[1], z0 + 1.04), (p1[0], p1[1], z0 + 1.04), 0.38, stone,
           depth=0.22, sides=4)
    m.beam((p0[0], p0[1], z0 + 1.15), (p1[0], p1[1], z0 + 1.15), 0.30, trim,
           depth=0.28, sides=4)
    if lod == 2:
        m.beam((p0[0], p0[1], z0 + 0.62), (p1[0], p1[1], z0 + 0.62), 0.24, stone,
               depth=0.70, sides=4)
        return

    n_posts = max(2, int(round(L / pedestal_every)))
    for i in range(n_posts + 1):
        t = i / n_posts
        x = p0[0] + dx * t
        y = p0[1] + dy * t
        is_lamp = lamps and (i == 0 or i == n_posts or i == n_posts // 2)
        if is_lamp and lod < 2:
            _lamp(m, x, y, z0, mats, lod)
        else:
            _pedestal(m, x, y, z0, mats, lod)
    # turned balusters between the pedestals
    spacing = 1.15 if lod == 0 else 2.0
    sides = (6, 4, 4)[lod]
    for i in range(n_posts):
        xa = p0[0] + dx * i / n_posts
        ya = p0[1] + dy * i / n_posts
        xb = p0[0] + dx * (i + 1) / n_posts
        yb = p0[1] + dy * (i + 1) / n_posts
        seg = math.hypot(xb - xa, yb - ya)
        n = max(1, int(seg / spacing))
        for k in range(n):
            t = (k + .5) / n
            bx, by = xa + (xb - xa) * t, ya + (yb - ya) * t
            m.beam((bx, by, z0 + 0.28), (bx, by, z0 + 0.96), 0.17, stone,
                   sides=sides)
            if lod == 0:
                m.block(bx, by, z0 + 0.50, 0.24, 0.24, 0.12, stone)
                m.block(bx, by, z0 + 0.74, 0.20, 0.20, 0.10, stone)


def _voussoirs(m, cx, cy, ang, ua, ub, z_spring, z_crown, half_w, mats, lod,
               *, faces=(-1, 1)):
    """Radial dressed voussoirs on the arch faces (proud of the spandrel)."""
    n = (12, 8, 0)[lod]
    if not n:
        return
    stone = mats["balustrade"]
    trim = mats["stone"]
    span_c = 0.5 * (ua + ub)
    span_r = 0.5 * (ub - ua)

    def z_at(u):
        f = 1.0 - ((u - span_c) / span_r) ** 2
        return z_spring + (z_crown - z_spring) * f

    for k in range(n):
        u0 = ua + (ub - ua) * k / n
        u1 = ua + (ub - ua) * (k + 1) / n
        za, zb = z_at(u0), z_at(u1)
        depth = 0.44 if k not in (n // 2 - 1, n // 2) else 0.52
        for sy in faces:
            y0 = sy * (half_w + 0.015)
            y1 = sy * (half_w + 0.105)
            p0 = _rot(cx, cy, ang, u0, y0)
            p1 = _rot(cx, cy, ang, u1, y0)
            p2 = _rot(cx, cy, ang, u1, y1)
            p3 = _rot(cx, cy, ang, u0, y1)
            lo = [(p0[0], p0[1], za), (p1[0], p1[1], zb),
                  (p2[0], p2[1], zb), (p3[0], p3[1], za)]
            hi = [(x, y, z + depth) for x, y, z in lo]
            m.prism(lo, hi, stone if k % 2 == 0 else trim)
    # keystone on both faces
    um = 0.5 * (ua + ub)
    zk = z_at(um)
    for sy in faces:
        p = _rot(cx, cy, ang, um, sy * (half_w + 0.06))
        m.block(p[0], p[1], zk - 0.05, 0.42, 0.20, 0.78, trim)


def _build_arched_span(m, cx: float, cy: float, ang: float, length: float,
                       width: float, mats, lod: int, *, twin_arch: bool = False):
    """One masonry arch bridge deck with open arches, voussoirs and balustrades."""
    hl = 0.5 * length
    hw = 0.5 * width
    stone = mats["stone"]
    dark = mats["stone_dark"]
    deck = mats["paving"]
    trim = mats["balustrade"]

    # 1. Roadway deck slab (z = DECK_Z - 0.55 .. DECK_Z)
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    pts = [_rot(cx, cy, ang, x, y) for x, y in corners]
    m.prism([(x, y, DECK_Z - 0.55) for x, y in pts], [(x, y, DECK_Z) for x, y in pts],
            deck)
    # cambered paving: five shallow strips, highest on the centreline
    if lod < 2:
        for k in range(5):
            y0 = -hw + width * k / 5
            y1 = -hw + width * (k + 1) / 5
            zc = DECK_Z + 0.10 * (1.0 - abs((k + .5) / 5 * 2 - 1))
            for a, b, zz in ((y0, y1, zc),):
                p0 = _rot(cx, cy, ang, -hl + .2, a)
                p1 = _rot(cx, cy, ang, hl - .2, a)
                p2 = _rot(cx, cy, ang, hl - .2, b)
                p3 = _rot(cx, cy, ang, -hl + .2, b)
                m.prism([(p0[0], p0[1], DECK_Z - .05), (p1[0], p1[1], DECK_Z - .05),
                         (p2[0], p2[1], DECK_Z - .05), (p3[0], p3[1], DECK_Z - .05)],
                        [(p0[0], p0[1], zz), (p1[0], p1[1], zz),
                         (p2[0], p2[1], zz), (p3[0], p3[1], zz)], deck)
        # kerb stones and transverse cobble courses
        for sy in (-1, 1):
            p0 = _rot(cx, cy, ang, -hl + .1, sy * (hw - .32))
            p1 = _rot(cx, cy, ang, hl - .1, sy * (hw - .32))
            m.beam((p0[0], p0[1], DECK_Z + .10), (p1[0], p1[1], DECK_Z + .10),
                   0.16, trim, depth=0.34)
        if lod == 0:
            n_course = max(3, int(length / 1.6))
            for k in range(1, n_course):
                u = -hl + length * k / n_course
                p0 = _rot(cx, cy, ang, u, -hw + .55)
                p1 = _rot(cx, cy, ang, u, hw - .55)
                m.beam((p0[0], p0[1], DECK_Z + .101), (p1[0], p1[1], DECK_Z + .101),
                       0.028, dark, depth=0.03)
    # stone string-course fascia cornice along both flanks
    c_f = [(-hl, -hw - 0.22), (hl, -hw - 0.22), (hl, hw + 0.22), (-hl, hw + 0.22)]
    pf = [_rot(cx, cy, ang, x, y) for x, y in c_f]
    m.prism([(x, y, DECK_Z - 0.45) for x, y in pf],
            [(x, y, DECK_Z - 0.03) for x, y in pf], trim)
    # recessed spandrel panels on both faces (proud frames, recessed plane)
    if lod < 2:
        for sy in (-1, 1):
            for u in (-hl + 1.2, 0.0, hl - 1.2):
                p = _rot(cx, cy, ang, u, sy * (hw + .015))
                m.block(p[0], p[1], DECK_Z - 1.05, 0.9, 0.10, 0.62, dark)

    # 2. End abutments down to BASE, with stepped courses
    abut_l = 3.6 if twin_arch else 2.8
    for sgn in (-1, 1):
        u0 = sgn * (hl - abut_l) if sgn > 0 else -hl
        u1 = hl if sgn > 0 else -hl + abut_l
        ap = [_rot(cx, cy, ang, x, y) for x, y in ((u0, -hw), (u1, -hw),
                                                  (u1, hw), (u0, hw))]
        m.prism([(x, y, BASE) for x, y in ap],
                [(x, y, DECK_Z - 0.55) for x, y in ap], dark)
        # stepped coursed bands on the abutment faces
        if lod < 2:
            for k, (z, t) in enumerate(((-6.4, .10), (-4.8, .14), (-3.2, .18),
                                        (-1.6, .22), (0.0, .26))):
                bp = [_rot(cx, cy, ang, x, y) for x, y in
                      ((u0 - .06, -hw - t), (u1 + .06, -hw - t),
                       (u1 + .06, hw + t), (u0 - .06, hw + t))]
                m.prism([(x, y, z) for x, y in bp],
                        [(x, y, z + .30) for x, y in bp], stone)
        # abutment cap moulding under the deck
        cp = [_rot(cx, cy, ang, x, y) for x, y in
              ((u0 - .06, -hw - .26), (u1 + .06, -hw - .26),
               (u1 + .06, hw + .26), (u0 - .06, hw + .26))]
        m.prism([(x, y, DECK_Z - .62) for x, y in cp],
                [(x, y, DECK_Z - .48) for x, y in cp], trim)

    if twin_arch:
        # central 1842 river pier with pointed cutwaters upstream and downstream
        pier_pts = [(-1.7, -hw), (1.7, -hw), (1.7, hw), (-1.7, hw)]
        pp = [_rot(cx, cy, ang, x, y) for x, y in pier_pts]
        m.prism([(x, y, BASE) for x, y in pp],
                [(x, y, DECK_Z - 0.55) for x, y in pp], dark)
        # pier stepped courses and cap
        if lod < 2:
            for z in (-6.0, -4.2, -2.4, -0.6):
                qp = [_rot(cx, cy, ang, x, y) for x, y in
                      ((-1.85, -hw - .12), (1.85, -hw - .12),
                       (1.85, hw + .12), (-1.85, hw + .12))]
                m.prism([(x, y, z) for x, y in qp],
                        [(x, y, z + .28) for x, y in qp], stone)
        cp = [_rot(cx, cy, ang, x, y) for x, y in
              ((-1.95, -hw - .28), (1.95, -hw - .28),
               (1.95, hw + .28), (-1.95, hw + .28))]
        m.prism([(x, y, DECK_Z - .66) for x, y in cp],
                [(x, y, DECK_Z - .50) for x, y in cp], trim)
        # pointed cutwater noses on both sides, stepped courses
        for sy in (-1, 1):
            for k in range(4):
                s = 1.0 - 0.16 * k
                z0 = BASE + 2.2 * k
                z1 = z0 + 2.2
                if z1 > DECK_Z - .8:
                    z1 = DECK_Z - .8
                cw = [_rot(cx, cy, ang, x, y) for x, y in (
                    (-1.45 * s, sy * hw), (1.45 * s, sy * hw),
                    (0.0, sy * (hw + 1.55 * s)))]
                if sy < 0:
                    cw = list(reversed(cw))
                m.prism([(p[0], p[1], z0) for p in cw],
                        [(p[0], p[1], z1) for p in cw], stone if k % 2 else dark)
        arch_spans = [(-hl + abut_l, -1.7), (1.7, hl - abut_l)]
    else:
        arch_spans = [(-hl + abut_l, hl - abut_l)]

    # 3. Open segmental stone arch spandrels (leaving clear space over the water)
    segs = (12, 8, 5)[lod]
    for ua, ub in arch_spans:
        span_c = 0.5 * (ua + ub)
        span_r = 0.5 * (ub - ua)
        z_spring = DECK_Z - 3.6
        z_crown = DECK_Z - 0.72
        for k in range(segs):
            t0 = k / segs
            t1 = (k + 1) / segs
            x0 = ua + (ub - ua) * t0
            x1 = ua + (ub - ua) * t1
            f0 = 1.0 - ((x0 - span_c) / span_r) ** 2
            f1 = 1.0 - ((x1 - span_c) / span_r) ** 2
            za = z_spring + (z_crown - z_spring) * f0
            zb = z_spring + (z_crown - z_spring) * f1
            q0 = _rot(cx, cy, ang, x0, -hw)
            q1 = _rot(cx, cy, ang, x1, -hw)
            q2 = _rot(cx, cy, ang, x1, hw)
            q3 = _rot(cx, cy, ang, x0, hw)
            lo = [(q0[0], q0[1], za), (q1[0], q1[1], zb),
                  (q2[0], q2[1], zb), (q3[0], q3[1], za)]
            hi = [(q0[0], q0[1], DECK_Z - 0.50), (q1[0], q1[1], DECK_Z - 0.50),
                  (q2[0], q2[1], DECK_Z - 0.50), (q3[0], q3[1], DECK_Z - 0.50)]
            m.prism(lo, hi, stone)
        # dressed voussoir arch rings on both faces
        _voussoirs(m, cx, cy, ang, ua, ub, z_spring, z_crown, hw, mats, lod)
        # archivolt imposts at the springing
        if lod < 2:
            for u in (ua, ub):
                for sy in (-1, 1):
                    p = _rot(cx, cy, ang, u, sy * (hw + .06))
                    m.block(p[0], p[1], z_spring - .18, 0.46, 0.24, 0.36, trim)

    # 4. Plečnik balustrades and lamp columns along both deck edges
    for sy in (-1, 1):
        p0 = _rot(cx, cy, ang, -hl + 0.45, sy * (hw - 0.28))
        p1 = _rot(cx, cy, ang, hl - 0.45, sy * (hw - 0.28))
        _balustrade(m, p0, p1, DECK_Z, mats, lod, lamps=True,
                    pedestal_every=5.4 if lod == 0 else 10.8)


def _stairs(m, x0, x1, y0, y1, z_top, z_bottom, mats, lod, *, steps=8):
    """Descending riverside stair flight between two quay levels."""
    if lod == 2:
        return
    stone = mats["stone_dark"]
    trim = mats["balustrade"]
    for k in range(steps):
        t0 = k / steps
        t1 = (k + 1) / steps
        za = z_top + (z_bottom - z_top) * t0
        zb = z_top + (z_bottom - z_top) * t1
        xa = x0 + (x1 - x0) * t0
        xb = x0 + (x1 - x0) * t1
        m.block(0.5 * (xa + xb), 0.5 * (y0 + y1), zb, abs(xb - xa) + .02,
                abs(y1 - y0), za - zb, stone)
        if k < steps - 1:
            m.block(0.5 * (xa + xb), 0.5 * (y0 + y1), za - .04,
                    abs(xb - xa) + .02, abs(y1 - y0), .05, trim)


def build(m, lod: int):
    mats = {
        # Pale warm-grey Karst limestone & Plečnik artificial stone (calibrated
        # against noon glare; every channel <= 0.43 linear RGB).
        "stone": material("TromostovjeStone", (0.330, 0.310, 0.270), 0.86),
        "stone_dark": material("TromostovjeQuayStone", (0.200, 0.190, 0.160), 0.92),
        "balustrade": material("TromostovjeBalustrade", (0.400, 0.380, 0.330), 0.82),
        "paving": material("TromostovjePaving", (0.220, 0.210, 0.190), 0.90),
        "lamp": material("TromostovjeLampGlass", (0.410, 0.400, 0.360), 0.40),
    }

    # 1. Central 1842 twin-arch stone bridge (Deck 0: 32.75 x 10.32 m, along X)
    _build_arched_span(m, 0.0, 0.0, 0.0, 32.75, 10.32, mats, lod, twin_arch=True)

    # 2. SW flanking Plečnik pedestrian bridge
    c1x, c1y = -5.60, 13.65
    ang1 = math.atan2(16.5 - 10.8, 6.0 - (-17.2))
    _build_arched_span(m, c1x, c1y, ang1, 23.9, 6.05, mats, lod, twin_arch=False)

    # 3. NE flanking Plečnik pedestrian bridge
    c2x, c2y = -4.10, -13.80
    ang2 = math.atan2(-16.6 - (-11.0), 7.3 - (-15.5))
    _build_arched_span(m, c2x, c2y, ang2, 23.5, 6.15, mats, lod, twin_arch=False)

    # 4. Connecting embankment parapet walls, quay landings and river stairs
    for sy in (-1, 1):
        # SE bank embankment terrace (x = -16.8..-14.6, linking central to deck)
        m.block(-15.7, sy * 7.2, BASE, 2.4, 4.6, DECK_Z - BASE - 0.1,
                mats["stone_dark"])
        if lod < 2:
            for z in (-5.0, -2.0, 1.0):
                m.block(-15.7, sy * 7.2, z, 2.62, 4.82, .26, mats["stone"])
        _balustrade(m, (-14.8, sy * 5.2), (-15.8, sy * 8.2), DECK_Z, mats, lod,
                    lamps=False, pedestal_every=4.2)
        # descending stair flight on the SE bank (behind the parapet)
        _stairs(m, -16.4, -13.6, sy * 8.4, sy * 10.6, DECK_Z - .1, -1.2, mats,
                lod, steps=8)
        if lod < 2:
            # sloped stone cheek wall along the outer edge of the flight
            for k in range(8):
                t0 = k / 8
                t1 = (k + 1) / 8
                za = DECK_Z - .1 + (-1.2 - (DECK_Z - .1)) * t0
                zb = DECK_Z - .1 + (-1.2 - (DECK_Z - .1)) * t1
                xa = -16.4 + 2.8 * t0
                xb = -16.4 + 2.8 * t1
                m.block(.5 * (xa + xb), sy * 10.72, min(za, zb) - .2,
                        abs(xb - xa) + .06, .26, max(za, zb) - min(za, zb) + .55,
                        mats["balustrade"])
        # NW bank (Prešeren Square side) polygonal quay terrace
        q_pts = [
            (13.2, sy * 5.1), (13.2, sy * 13.8), (6.6, sy * 13.8), (6.6, sy * 13.1),
        ]
        if sy < 0:
            q_pts = list(reversed(q_pts))
        m.prism([(x, y, BASE) for x, y in q_pts],
                [(x, y, DECK_Z - 0.08) for x, y in q_pts], mats["stone_dark"])
        if lod < 2:
            # paved quay stone cap (non-overlapping prism) and low parapet along the square edge
            m.prism([(x, y, DECK_Z - 0.08) for x, y in q_pts],
                    [(x, y, DECK_Z - 0.02) for x, y in q_pts], mats["stone"])
            _balustrade(m, (13.0, sy * 5.3), (6.8, sy * 13.4), DECK_Z, mats, lod,
                        lamps=False, pedestal_every=4.8)
            # stair down from the square terrace to the quay
            _stairs(m, 13.4, 15.6, sy * 6.3, sy * 8.5, DECK_Z - .1, -0.9, mats,
                    lod, steps=7)


if __name__ == "__main__":
    export("ljubljana-triple-bridge", SIZE, build, grade=(-16.0, 0.0))
