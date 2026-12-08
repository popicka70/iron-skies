"""Rosenkrantz Tower (Rosenkrantztaarnet), Bergenhus Fortress, Bergen (spec 0010 R15, denmark-norway-1944).

Medieval royal keep built in the 1270s by King Magnus Lagaboete and substantially enlarged
and fortified in the 1560s by Governor Erik Rosenkrantz (~21.0 x 13.7 m stone keep and
harbourfront annex, ~23.5 m tall battlemented dressed-stone tower overlooking Vaagen).

Mid-1944 state (post-20 April 1944 Vaagen explosion): the 20 April 1944 explosion of the
ammunition vessel ST Voorbode at Festningskaien ripped the pitched timber roof off
Rosenkrantz Tower and gutted its upper wooden floors, leaving the massive rubble-and-
soapstone rectangular keep and battlemented stone parapet standing roofless and soot-
scarred over Vaagen harbour (restored post-war 1945-66). Plain exterior (no flags).

Round 30 (wave 30A): alternating dressed soapstone corner quoins and horizontal string
courses across the battered Bergen gneiss keep; deeply recessed splayed casement and
gun-embrasure reveals with stone lintels and sills; a battered harbourfront seawall
plinth to -10 m; irregular ragged battlements with a corbelled bartizan base; and a
charred vault springing, fireplace flues and open-deck rubble inside the breached top.

OSM anchor: way/487618640 ('Rosenkrantztaarnet') in the pinned Norway extract
(norway-261204.osm.pbf), 260.3 m2, oriented envelope 21.004 x 13.730 m, +X bearing
208.8530 deg (+X SSW toward Vaagen harbourfront, +Y ESE toward Bryggen, -Y WNW toward
Kommandantboligen & Haakonshallen).

Height source: scandes-south-1944 (50 m Copernicus GLO-30 mountain patch; centre = 2.67 m
MSL, ring = 1.88..3.66 m MSL). Uses ground_fit = "max_skirt" with battered stone harbour
footings to -10.0 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import panel

SIZE = (21.004, 13.730)
BASE = -10.0


def make_materials():
    return {
        # Weathered multi-tone Bergen gneiss rubble masonry (bergenhus_4.jpg; noon-calibrated)
        "stone": material("RosenkrantzStone", (0.20, 0.185, 0.165), 0.91),
        "stone_light": material("RosenkrantzCourse", (0.245, 0.228, 0.205), 0.89),
        "stone_dark": material("RosenkrantzBase", (0.14, 0.135, 0.125), 0.93),
        # Dressed weathered soapstone upper parapet band, corner quoins & window arches (bergenhus_3/4.jpg!)
        "soapstone": material("RosenkrantzSoapstone", (0.30, 0.29, 0.27), 0.86),
        # Fire-scorched open roof deck & damaged battlements (post-20 April 1944 explosion)
        "soot": material("RosenkrantzSoot", (0.12, 0.11, 0.10), 0.95),
        "rubble": material("RosenkrantzRubble", (0.09, 0.08, 0.075), 0.96),
        "void": material("RosenkrantzWindow", (0.025, 0.025, 0.03), 0.96),
    }


def face(x, y, z, nx, ny):
    return lambda u, v, p: (x - ny * u + nx * p, y + nx * u + ny * p, z + v)


def reveal(m, f, w, h, stone, void, lod, *, arched=True, z0=0.0, sill=True):
    """A two-order recessed splayed casement / embrasure with stone sill."""
    if lod >= 2:
        return
    # Outer solid dressed order and its moulded edge.
    panel(m, f, w + 0.62, z0 - 0.22, z0 + h + 0.34, stone, stone, lod, arched=arched)
    # Inner dark opening stepped forward from the outer stone field.
    panel(m, lambda u, v, p: f(u, v, p + 0.06), w, z0, z0 + h,
          void, stone, lod, arched=arched)
    if sill:
        r = w / 2.0
        m.beam(f(-r - 0.42, z0 - 0.14, 0.10), f(r + 0.42, z0 - 0.14, 0.10),
               0.18, stone, depth=0.30)
    if lod == 0 and not arched:
        # Sloped jamb cheeks give the embrasure a real splayed section.
        r = w / 2.0
        for side in (-1.0, 1.0):
            m.beam(f(side * (r + 0.26), z0 + 0.10, 0.02),
                   f(side * (r + 0.04), z0 + 0.10, 0.10), 0.18, stone)


def ragged_run(m, axis, start, end, fixed, z0, stone, lod, *, thickness=1.10,
               seed=0, side=1):
    """Build one irregular, blast-chipped parapet run with attached broken merlons."""
    length = abs(end - start)
    n = max(3, int(round(length / 1.55)))
    for i in range(n):
        if (i * 7 + seed) % 9 == 2:
            continue  # blasted-away bay
        t0, t1 = i / n, (i + 1) / n
        seg = (t1 - t0) * length
        mid = start + (end - start) * (t0 + t1) * 0.5
        h = (1.42, 0.95, 1.28, 0.70, 1.36, 1.08)[(i + seed) % 6]
        if axis == "x":
            m.block(mid, fixed, z0, seg - 0.10, thickness, h, stone)
        else:
            m.block(fixed, mid, z0, thickness, seg - 0.10, h, stone)
        # Broken merlons sit directly on this segment's own top, never over a gap.
        if (i + seed) % 4 == 0:
            continue
        for j in (0, 1):
            mw = 0.58 + 0.10 * ((i + j + seed) % 3)
            mh = (0.60, 0.34, 0.50, 0.28, 0.56)[(i + j + seed) % 5]
            mmid = mid + (j - 0.5) * (seg - mw - 0.14)
            if axis == "x":
                m.block(mmid, fixed, z0 + h, mw, thickness * 0.92, mh, stone,
                        top=(mw * 0.72, thickness * 0.8))
            else:
                m.block(fixed, mmid, z0 + h, thickness * 0.92, mw, mh, stone,
                        top=(thickness * 0.8, mw * 0.72))


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    slight = mats["stone_light"]
    sdark = mats["stone_dark"]
    soap = mats["soapstone"]
    soot = mats["soot"]
    rubble = mats["rubble"]
    void = mats["void"]

    # =========================================================================
    # 1. MAIN RECTANGULAR KEEP (x = -10.4..+10.4 -> 20.8 m, y = -3.1..+6.86 -> 9.96 m, H = 22.8 m)
    #    Matches way/487618640 exact L-stepped footprint!
    # =========================================================================
    kx0, kx1 = -10.4, 10.4
    ky0, ky1 = -3.1, 6.86
    kcx, kcy = 0.0, 0.5 * (ky0 + ky1)
    kl, kw = kx1 - kx0, ky1 - ky0
    z_top = 20.6
    z_para = 22.8

    # Battered harbourfront seawall plinth down to BASE = -10.0 m (solid rock/stone footing).
    m.block(kcx, kcy, BASE, kl + 0.28, kw + 0.28, 2.2, sdark, top=(kl + 0.08, kw + 0.08))
    # Main keep base and slightly battered rubble-stone shaft (z = 2.5..20.6 m)
    m.block(kcx, kcy, BASE + 2.2, kl + 0.28, kw + 0.28, -BASE - 0.2 + 0.5, sdark,
            top=(kl + 0.08, kw + 0.08))
    m.block(kcx, kcy, 2.5, kl, kw, z_top - 2.5, stone, top=(kl - 0.4, kw - 0.3))

    # Coursed gneiss banding and horizontal string courses (proud ashlar bands).
    if lod < 2:
        for z in (4.2, 7.4, 10.6, 13.8, 17.0, 19.8):
            m.block(kcx, ky1 + 0.005, z, kl, 0.20, 0.16, slight)
            m.block(kcx, ky0 - 0.005, z, kl, 0.20, 0.16, slight)
            m.block(kx1 + 0.005, kcy, z, 0.20, kw, 0.16, slight)
            m.block(kx0 - 0.005, kcy, z, 0.20, kw, 0.16, slight)

    # Alternating dressed soapstone corner quoins on all four keep corners.
    if lod < 2:
        for cx, ix in ((kx0, 1.0), (kx1, -1.0)):
            for cy, iy in ((ky0, 1.0), (ky1, -1.0)):
                for k in range(16):
                    z = 2.8 + k * 1.02
                    long = 0.92 if k % 2 == 0 else 0.56
                    m.block(cx, cy + iy * long * 0.5, z, 0.20, long, 0.86, soap)
                    m.block(cx + ix * long * 0.5, cy, z, long, 0.20, 0.86, soap)

    # =========================================================================
    # 2. Dressed pale-grey soapstone upper cornice & roofless parapet
    # =========================================================================
    # Corbelled table under the uppermost band.
    if lod < 2:
        for kx in range(-9, 10, 2):
            m.block(kx, ky1 + 0.06, z_top - 0.72, 0.55, 0.26, 0.34, soap,
                    top=(0.38, 0.20))
            m.block(kx, ky0 - 0.06, z_top - 0.72, 0.55, 0.26, 0.34, soap,
                    top=(0.38, 0.20))
        for ky in range(-2, 7, 2):
            m.block(kx1 + 0.06, ky, z_top - 0.72, 0.26, 0.55, 0.34, soap,
                    top=(0.20, 0.38))
            m.block(kx0 - 0.06, ky, z_top - 0.72, 0.26, 0.55, 0.34, soap,
                    top=(0.20, 0.38))
    m.block(kcx, kcy, z_top, kl - 0.1, kw - 0.1, 0.65, soap)
    # Recessed charred interior deck and rubble inside the broken parapet.
    m.block(kcx, kcy, z_top + 0.45, kl - 2.4, kw - 2.2, 0.35, rubble)
    if lod == 0:
        for mx, my, mw, ml, mh in ((-3.0, 1.4, 5.0, 3.4, 0.65),
                                  (4.8, -1.6, 4.0, 2.6, 0.55),
                                  (-7.2, -1.8, 2.6, 2.2, 0.45)):
            m.block(mx, my, z_top + 0.55, mw, ml, mh, rubble,
                    top=(mw * 0.55, ml * 0.6))

    # Breached irregular parapet runs (blast-chipped along the harbourfront +X).
    if lod < 2:
        ragged_run(m, "x", kx0 + 0.55, kx1 - 0.55, ky0 + 0.55, z_top + 0.65,
                   soap, lod, thickness=1.10, seed=1)
        ragged_run(m, "x", kx0 + 0.55, kx1 - 0.55, ky1 - 0.55, z_top + 0.65,
                   soap, lod, thickness=1.10, seed=3)
        ragged_run(m, "y", ky0 + 0.55, ky1 - 0.55, kx0 + 0.55, z_top + 0.65,
                   soap, lod, thickness=1.10, seed=4)
        ragged_run(m, "y", ky0 + 0.55, ky1 - 0.55, kx1 - 0.55, z_top + 0.65,
                   soap, lod, thickness=1.10, seed=6)
    else:
        m.block(kx1 - 0.75, kcy, z_top + 0.65, 1.35, kw - 0.4, z_para - z_top - 0.65, soap)
        m.block(kx0 + 0.75, kcy, z_top + 0.65, 1.35, kw - 0.4, z_para - z_top - 0.65, soap)
        m.block(kcx, ky1 - 0.75, z_top + 0.65, kl - 0.4, 1.35, z_para - z_top - 0.65, soap)
        m.block(kcx, ky0 + 0.75, z_top + 0.65, kl - 0.4, 1.35, z_para - z_top - 0.65, soap)

    # Corbellied bartizan turret base at the wallhead (SSW/ESE corner, kept inside the envelope).
    if lod < 2:
        bx, by = 8.55, 5.15
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            m.block(bx + 1.05 * math.cos(a), by + 1.05 * math.sin(a), 20.15,
                    0.55, 0.55, 0.62, soap, top=(0.36, 0.36))
        m.block(bx, by, 20.65, 2.10, 2.10, 2.85, stone, top=(1.95, 1.95))
        m.block(bx, by, 23.10, 2.30, 2.30, 0.32, soap)
        if lod == 0:
            for mx in (-0.65, 0.35):
                for my in (-0.65, 0.35):
                    m.block(bx + mx, by + my, 23.42, 0.55, 0.55, 0.22, soap)
        for z in (21.5, 22.4):
            m.block(bx - 1.06, by, z, 0.10, 0.25, 0.85, void)
            m.block(bx, by + 1.06, z, 0.25, 0.10, 0.85, void)

    # =========================================================================
    # 3. CASEMENT AND GUN-EMBRASURE REVEALS
    # =========================================================================
    if lod < 2:
        # ESE (+Y) and WNW (-Y) faces: three storeys of arched casements.
        for wy_face, sgn in ((ky1, 1.0), (ky0, -1.0)):
            for wx in (-5.5, 0.0, 5.5):
                if wy_face == ky0 and wx >= -1.2:
                    continue  # hidden behind the harbourfront annex
                f = face(wx, wy_face, 0.0, 0.0, sgn)
                reveal(m, f, 1.35, 3.0, soap, void, lod, z0=5.4)
                reveal(m, f, 1.55, 3.3, soap, void, lod, z0=9.6)
                reveal(m, f, 1.30, 3.3, soap, void, lod, z0=15.6)
        # SSW harbourfront (+X) and NNE (-X) end faces.
        for gx, sgn in ((kx1, 1.0), (kx0, -1.0)):
            for wy in (-0.6, 2.8, 5.6):
                f = face(gx, wy, 0.0, sgn, 0.0)
                reveal(m, f, 1.25, 2.9, soap, void, lod, z0=5.5)
                reveal(m, f, 1.45, 3.2, soap, void, lod, z0=9.7)
                reveal(m, f, 1.15, 3.2, soap, void, lod, z0=15.7)
        # Wide low gun embrasures on the harbourfront, with heavy lintels and sills.
        for z0 in (6.2, 11.0):
            for wy in (-0.2, 3.0, 5.9):
                f = face(kx1, wy, 0.0, 1.0, 0.0)
                reveal(m, f, 1.55, 0.95, soap, void, lod, arched=False, z0=z0)
                m.block(kx1 + 0.10, wy, z0 + 0.95, 0.22, 1.95, 0.26, soap)
        # Narrow arrow loops in the upper stage.
        if lod == 0:
            for wy in (-1.9, 1.2, 4.2):
                m.block(kx0 - 0.10, wy, 17.7, 0.14, 0.26, 1.7, void)
                m.block(kx0 - 0.06, wy, 17.55, 0.18, 0.46, 0.20, soap)
                m.block(kx0 - 0.06, wy, 19.38, 0.18, 0.46, 0.20, soap)

    # =========================================================================
    # 4. INTERIOR: charred vault springing, fireplace flues and open deck
    # =========================================================================
    if lod == 0:
        # Charred vault springing ribs converging on the broken central boss.
        for a in (0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi):
            p0 = (0.35 * math.cos(a), kcy + 0.35 * math.sin(a), 20.95)
            p1 = (4.6 * math.cos(a), kcy + 4.6 * math.sin(a), 20.55)
            m.beam(p0, p1, 0.34, soot, sides=4, end_width=0.52)
        m.block(0.0, kcy, 20.9, 1.4, 1.1, 0.55, soot, top=(0.7, 0.55))
        # Fireplace flues on the WNW (-Y) wall, with dark hearths and stone lintels.
        for fx, fh in ((-6.7, 4.6), (-3.7, 3.9)):
            m.block(fx, ky0 - 0.22, 14.1, 1.05, 0.45, fh, stone)
            m.block(fx, ky0 - 0.47, 18.35, 1.25, 0.28, 0.28, soap)
            m.block(fx, ky0 - 0.10, 15.0, 0.72, 0.12, 1.55, soot)
        # Joist sockets and floor-beam scars on the inner faces.
        for wx in (-8.4, -6.2, -4.0, 4.0, 6.2, 8.4):
            m.block(wx, ky1 - 0.10, 19.5, 0.34, 0.12, 0.30, soot)
            m.block(wx, ky0 + 0.10, 19.5, 0.34, 0.12, 0.30, soot)

    # =========================================================================
    # 5. SW HARBOURFRONT LOWER FORTIFIED ANNEX (x = -1.2..+10.4, y = -6.86..-3.1, H = 12.2 m)
    #    Fills the exact SW bastion/stair projection of way/487618640!
    # =========================================================================
    ax0, ax1 = -1.2, 10.4
    ay0, ay1 = -6.86, -3.1
    acx, acy = 0.5 * (ax0 + ax1), 0.5 * (ay0 + ay1)
    al, aw = ax1 - ax0, ay1 - ay0
    m.block(acx, acy, BASE, al + 0.22, aw + 0.22, -BASE + 2.4, sdark,
            top=(al + 0.06, aw + 0.06))
    m.block(acx, acy, 2.4, al, aw, 9.8, stone)
    m.block(acx, acy, 12.2, al - 0.6, aw - 0.6, 0.5, soot)  # blast-damaged parapet terrace
    if lod < 2:
        for z in (5.0, 8.0, 10.8):
            m.block(acx, ay0 - 0.005, z, al, 0.18, 0.14, slight)
            m.block(ax1 + 0.005, acy, z, 0.18, aw, 0.14, slight)
        f = face(ax1, acy, 0.0, 1.0, 0.0)
        reveal(m, f, 1.25, 2.4, soap, void, lod, z0=4.6)
        reveal(m, f, 1.35, 2.1, soap, void, lod, z0=8.2)
        f = face(acx - 1.6, ay0, 0.0, 0.0, -1.0)
        reveal(m, f, 1.30, 2.6, soap, void, lod, z0=5.6)
        reveal(m, f, 1.40, 2.4, soap, void, lod, z0=9.0)
        # Small seaward gun loop.
        f = face(ax1, ay0 + 1.4, 0.0, 1.0, 0.0)
        reveal(m, f, 1.0, 0.7, soap, void, lod, arched=False, z0=7.2)

    # Tapered NW spur wall connecting annex to main tower (x = -9.9..-1.2, y = -5.3..-3.1)
    m.block(-5.5, -4.1, BASE + 1.5, 8.6, 2.4, -BASE - 1.0, sdark)
    m.block(-5.5, -4.1, 2.4, 8.4, 2.2, 7.2, stone)
    if lod < 2:
        f = face(-5.5, -5.3, 0.0, 0.0, -1.0)
        reveal(m, f, 1.15, 2.2, soap, void, lod, z0=3.0)


if __name__ == "__main__":
    export("bergen-rosenkrantz-tower", SIZE, build)
