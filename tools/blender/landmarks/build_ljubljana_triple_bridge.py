"""Triple Bridge (Tromostovje), Ljubljana — mid-1944 state (spec 0010, yugoslavia-nw-1944).

1842 central twin-arch limestone bridge (Giovanni Picco's Franz Bridge) expanded
1929-1932 by Slovenian architect Jože Plečnik with two asymmetrically fanning
pedestrian footbridges opening onto Prešeren Square (Prešernov trg), unified by
pale artificial-stone balustrades, spherical finials, sculpted lamp columns and
descending riverside stair terraces.

Mid-1944 state: completed 1932, standing intact over the Ljubljanica in mid-1944
(plain architectural exterior, no flags or banners).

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


def _add_balustrade(m, p0: tuple[float, float], p1: tuple[float, float], z0: float,
                    mats, lod: int, *, lamps: bool = True):
    """Plečnik pale stone parapet rail, baluster row, ball finials and tall sculpted lamp columns."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 1.0:
        return
    stone = mats["balustrade"]
    trim = mats["stone"]
    globe = mats["lamp"]

    # Lower plinth curb & top stone handrail
    m.beam((p0[0], p0[1], z0 + 0.16), (p1[0], p1[1], z0 + 0.16), 0.36, trim, depth=0.32, sides=4)
    m.beam((p0[0], p0[1], z0 + 1.08), (p1[0], p1[1], z0 + 1.08), 0.34, stone, depth=0.18, sides=4)

    if lod == 2:
        # Solid thin parapet slab at far LOD
        m.beam((p0[0], p0[1], z0 + 0.62), (p1[0], p1[1], z0 + 0.62), 0.24, stone, depth=0.76, sides=4)
        return

    # Baluster posts & corner pedestals with Plečnik spheres / lamps
    n_posts = max(3, int(L / (1.4 if lod == 0 else 2.6)))
    for i in range(n_posts + 1):
        t = i / n_posts
        x = p0[0] + dx * t
        y = p0[1] + dy * t
        is_end = (i == 0 or i == n_posts)
        is_lamp = lamps and (i in (0, n_posts) or (lod == 0 and i == n_posts // 2))
        if is_lamp:
            # Square stone pedestal + Plečnik tapered lamp vase + white glass cylinder (ref_0.jpg!)
            m.block(x, y, z0, 0.56, 0.56, 1.25, stone)
            section(m, x, y, [
                (z0 + 1.25, 0.26), (z0 + 1.75, 0.32), (z0 + 2.25, 0.16),
                (z0 + 2.65, 0.24), (z0 + 2.90, 0.18),
            ], stone, 8 if lod == 0 else 6)
            section(m, x, y, [(z0 + 2.90, 0.16), (z0 + 3.45, 0.16), (z0 + 3.55, 0.06)], globe, 6)
        elif is_end or (i % 4 == 0):
            # Intermediate pedestal with Plečnik stone sphere finial
            m.block(x, y, z0, 0.48, 0.48, 1.18, stone)
            section(m, x, y, [
                (z0 + 1.18, 0.14), (z0 + 1.38, 0.24), (z0 + 1.56, 0.10),
            ], stone, 8 if lod == 0 else 6)
        else:
            # Slender stone baluster
            m.beam((x, y, z0 + 0.24), (x, y, z0 + 1.02), 0.16, stone, sides=4)


def _build_arched_span(m, cx: float, cy: float, ang: float, length: float, width: float,
                       mats, lod: int, *, twin_arch: bool = False):
    """Build one masonry arch bridge deck with open arches underneath + balustrades."""
    hl = 0.5 * length
    hw = 0.5 * width
    stone = mats["stone"]
    dark = mats["stone_dark"]
    deck = mats["paving"]

    # Roadway deck slab (z = DECK_Z - 0.55 .. DECK_Z)
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    pts = [_rot(cx, cy, ang, x, y) for x, y in corners]
    m.prism([(x, y, DECK_Z - 0.55) for x, y in pts], [(x, y, DECK_Z) for x, y in pts], deck)
    # Stone string-course fascia cornice along both flanks
    c_f = [(-hl, -hw - 0.22), (hl, -hw - 0.22), (hl, hw + 0.22), (-hl, hw + 0.22)]
    pf = [_rot(cx, cy, ang, x, y) for x, y in c_f]
    m.prism([(x, y, DECK_Z - 0.45) for x, y in pf], [(x, y, DECK_Z + 0.06) for x, y in pf], mats["balustrade"])

    # End abutments down to BASE = -8.0 m (embedded cleanly into both riverbanks)
    abut_l = 3.2 if twin_arch else 2.6
    for sgn in (-1, 1):
        u0 = sgn * (hl - abut_l) if sgn > 0 else -hl
        u1 = hl if sgn > 0 else -hl + abut_l
        ap = [_rot(cx, cy, ang, x, y) for x, y in ((u0, -hw), (u1, -hw), (u1, hw), (u0, hw))]
        m.prism([(x, y, BASE) for x, y in ap], [(x, y, DECK_Z - 0.55) for x, y in ap], dark)

    if twin_arch:
        # Central 1842 stone river pier with pointed cutwaters upstream & downstream
        pier_pts = [
            (-1.6, -hw), (1.6, -hw), (1.6, hw), (-1.6, hw),
        ]
        pp = [_rot(cx, cy, ang, x, y) for x, y in pier_pts]
        m.prism([(x, y, BASE) for x, y in pp], [(x, y, DECK_Z - 0.55) for x, y in pp], dark)
        # Cutwater noses on both sides of central pier
        for sy in (-1, 1):
            cw = [_rot(cx, cy, ang, x, y) for x, y in (
                (-1.5, sy * hw), (1.5, sy * hw), (0.0, sy * (hw + 1.8))
            )]
            if sy < 0:
                cw = list(reversed(cw))
            m.prism([(x, y, BASE) for x, y in cw], [(x, y, DECK_Z - 1.2) for x, y in cw], stone)
        arch_spans = [(-hl + abut_l, -1.6), (1.6, hl - abut_l)]
    else:
        arch_spans = [(-hl + abut_l, hl - abut_l)]

    # Open segmental stone arch spandrels (leaving clear space over the river water!)
    segs = (10, 6, 4)[lod]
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
            # Segmental parabolic arch intrados
            f0 = 1.0 - ((x0 - span_c) / span_r) ** 2
            f1 = 1.0 - ((x1 - span_c) / span_r) ** 2
            za = z_spring + (z_crown - z_spring) * f0
            zb = z_spring + (z_crown - z_spring) * f1
            # Solid spandrel prism slice from arch intrados up to deck soffit
            q0 = _rot(cx, cy, ang, x0, -hw)
            q1 = _rot(cx, cy, ang, x1, -hw)
            q2 = _rot(cx, cy, ang, x1, hw)
            q3 = _rot(cx, cy, ang, x0, hw)
            lo = [(q0[0], q0[1], za), (q1[0], q1[1], zb), (q2[0], q2[1], zb), (q3[0], q3[1], za)]
            hi = [(q0[0], q0[1], DECK_Z - 0.50), (q1[0], q1[1], DECK_Z - 0.50),
                  (q2[0], q2[1], DECK_Z - 0.50), (q3[0], q3[1], DECK_Z - 0.50)]
            m.prism(lo, hi, stone)

    # Plečnik balustrades & lamp columns along both edges of this bridge deck
    for sy in (-1, 1):
        p0 = _rot(cx, cy, ang, -hl + 0.3, sy * (hw - 0.25))
        p1 = _rot(cx, cy, ang, hl - 0.3, sy * (hw - 0.25))
        _add_balustrade(m, p0, p1, DECK_Z, mats, lod, lamps=True)


def build(m, lod: int):
    mats = {
        # Pale warm-grey Karst limestone & Plečnik artificial stone (calibrated against noon glare)
        "stone": material("TromostovjeStone", (0.33, 0.31, 0.27), 0.86),
        "stone_dark": material("TromostovjeQuayStone", (0.20, 0.19, 0.16), 0.92),
        "balustrade": material("TromostovjeBalustrade", (0.40, 0.38, 0.33), 0.82),
        "paving": material("TromostovjePaving", (0.22, 0.21, 0.19), 0.90),
        "lamp": material("TromostovjeLampGlass", (0.55, 0.54, 0.48), 0.40),
    }

    # 1. Central 1842 twin-arch stone bridge (Deck 0: 32.75 x 10.32 m, aligned to X)
    _build_arched_span(m, 0.0, 0.0, 0.0, 32.75, 10.32, mats, lod, twin_arch=True)

    # 2. SW flanking Plečnik pedestrian bridge (Deck 1: (-17.2, 10.8) -> (+6.0, 16.5), L=23.9, W=6.05 m)
    c1x, c1y = -5.60, 13.65
    ang1 = math.atan2(16.5 - 10.8, 6.0 - (-17.2))  # +13.8 deg fanning outward toward Prešeren Sq
    _build_arched_span(m, c1x, c1y, ang1, 23.9, 6.05, mats, lod, twin_arch=False)

    # 3. NE flanking Plečnik pedestrian bridge (Deck 2: (-15.5, -11.0) -> (+7.3, -16.6), L=23.5, W=6.15 m)
    c2x, c2y = -4.10, -13.80
    ang2 = math.atan2(-16.6 - (-11.0), 7.3 - (-15.5))  # -13.8 deg fanning outward symmetrically
    _build_arched_span(m, c2x, c2y, ang2, 23.5, 6.15, mats, lod, twin_arch=False)

    # 4. Connecting embankment parapet walls & riverside stair landings linking the 3 bridge heads
    for sy in (-1, 1):
        # SE bank embankment terrace (x = -16.8..-14.6, linking central deck to side deck)
        m.block(-15.7, sy * 7.2, BASE, 2.4, 4.6, DECK_Z - BASE - 0.1, mats["stone_dark"])
        _add_balustrade(m, (-14.8, sy * 5.2), (-15.8, sy * 8.2), DECK_Z, mats, lod, lamps=False)
        # NW bank (Prešeren Square side) polygonal quay terrace flush under diagonal balustrade
        q_pts = [
            (13.2, sy * 5.1), (13.2, sy * 13.8), (6.6, sy * 13.8), (6.6, sy * 13.1),
        ]
        if sy < 0:
            q_pts = list(reversed(q_pts))
        m.prism([(x, y, BASE) for x, y in q_pts], [(x, y, DECK_Z - 0.08) for x, y in q_pts], mats["stone_dark"])
        _add_balustrade(m, (13.0, sy * 5.3), (6.8, sy * 13.4), DECK_Z, mats, lod, lamps=False)


if __name__ == "__main__":
    export("ljubljana-triple-bridge", SIZE, build, grade=(-16.0, 0.0))
