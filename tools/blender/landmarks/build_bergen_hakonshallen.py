"""Haakon's Hall (Haakonshallen), Bergenhus Fortress, Bergen (spec 0010 R15, denmark-norway-1944).

Medieval royal stone ceremonial hall built 1247-1261 by King Haakon IV Haakonsson
(~37.0 x 16.4 m main hall, ~23.5 m stone gables), standing on the Holmen headland at
Bergenhus overlooking Vaagen harbour.

Mid-1944 state (post-20 April 1944 Vaagen explosion): on 20 April 1944 the German
ammunition trawler ST Voorbode exploded at Festningskaien ~150 m from Bergenhus,
completely blowing off Haakon's Hall's steep timber roof and gutting the interior by
fire. In mid-1944 (before the 1957-61 restoration) the hall stood as a stark, roofless,
fire-darkened weathered grey-stone shell with its two tall triangular stone end gables
standing open against the sky, shattered Gothic lancet window openings, and charred
rubble inside. Plain exterior (no flags or banners).

Round 30 (wave 30A): coursed ashlar/rubble gneiss banding and alternating soapstone
corner quoins; deeply splayed pointed lancet reveals with soapstone jambs, mullions and
sills on every flank; taller triple-lancet gable openings with oculi; stepped crow-step
coping on the preserved triangular gables; charred corbel ledges, joist sockets and
broken tie beams inside; a pointed undercroft arch, shallow wall buttresses and a corner
stair turret with slit windows. The roofless shell is deliberately kept.

OSM anchor: way/26249100 ('Haakonshallen') in the pinned Norway extract
(norway-261204.osm.pbf), 702.0 m2, oriented envelope 42.711 x 27.726 m, +X bearing
313.2033 deg (+X NW along main hall axis, +Y SW facing Vaagen harbour, -Y NE landward
stair wing).

Height source: scandes-south-1944 (50 m Copernicus GLO-30 mountain patch; centre = 7.28 m
MSL, ring = 5.50..7.65 m MSL, 2.15 m span). Uses ground_fit = "max_skirt" with flared
weathered stone foundation to -10.0 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from gothic import face, lancet

SIZE = (42.711, 27.726)
BASE = -10.0


def make_materials():
    return {
        # Weathered medieval grey-brown Bergen gneiss & rubble stone (bergenhus_1/4.jpg; noon-calibrated)
        "stone": material("HakonGreyStone", (0.20, 0.185, 0.165), 0.91),
        "stone_light": material("HakonAshlarBand", (0.245, 0.228, 0.205), 0.89),
        "stone_dark": material("HakonFoundation", (0.14, 0.135, 0.125), 0.93),
        # Dressed weathered soapstone window jambs, quoins and gable coping
        "soapstone": material("HakonSoapstone", (0.30, 0.29, 0.27), 0.86),
        # Fire-darkened interior masonry & charred roof-beam rubble from 20 April 1944 blast
        "soot": material("HakonSootWall", (0.12, 0.11, 0.10), 0.95),
        "rubble": material("HakonCharredRubble", (0.09, 0.08, 0.07), 0.96),
        "timber": material("HakonCharredBeam", (0.07, 0.055, 0.045), 0.94),
        "void": material("HakonOpenWindow", (0.025, 0.025, 0.03), 0.96),
    }


def lancet_outline(w, h, n=6):
    """Pointed two-centred arch outline, returned as (u, v) pairs."""
    r = w / 2.0
    spring = h - min(r * 0.85, h * 0.29)
    base = [(r, spring)]
    base.extend((r * (1.0 - t * t), spring + (h - spring) * t)
                for t in (i / n for i in range(1, n)))
    outline = [(-r, 0.0), (r, 0.0), *base, (0.0, h)]
    outline.extend((-u, v) for u, v in reversed(base))
    return outline


def framed_lancet(m, f, w, h, glass, stone, lod, *, lights=2):
    """A pointed lancet set in a proud soapstone splayed reveal with sill."""
    lancet(m, f, w, h, glass, stone, lod, lights=lights)
    if lod >= 2:
        return
    n = 6 if lod == 0 else 3
    profile = lancet_outline(w + 0.52, h + 0.26, n)
    thick = 0.17 if lod == 0 else 0.23
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam(f(a[0], a[1], 0.17), f(b[0], b[1], 0.17), thick, stone)
    # Dressed chamfered sill projecting from the wall.
    r = w / 2.0
    m.beam(f(-r - 0.36, -0.06, 0.17), f(r + 0.36, -0.06, 0.17),
           0.23, stone, depth=0.34)
    # Sloped reveal cheeks connecting the proud surround to the dark void.
    if lod == 0:
        for side in (-1.0, 1.0):
            m.beam(f(side * (r + 0.06), 0.15, 0.05),
                   f(side * (r + 0.28), 0.15, 0.17), 0.18, stone)


def disc(m, cx, cy, cz, r, nx, ny, mat, *, thickness=0.18, sides=12):
    """Short cylinder lying along the wall normal (rose windows, oculi)."""
    a = (cx + nx * 0.02, cy + ny * 0.02, cz)
    b = (cx + nx * thickness, cy + ny * thickness, cz)
    m.beam(a, b, 2.0 * r, mat, depth=2.0 * r, sides=sides)


def oculus(m, cx, cy, cz, r, nx, ny, void, stone, lod, sides=10):
    disc(m, cx, cy, cz, r, nx, ny, void, thickness=0.20, sides=sides)
    if lod >= 2:
        return
    ux, uy = -ny, nx
    ring = []
    for i in range(sides):
        a = math.tau * i / sides
        ring.append((cx + nx * 0.24 + ux * r * 1.12 * math.cos(a),
                     cy + ny * 0.24 + uy * r * 1.12 * math.cos(a),
                     cz + r * 1.12 * math.sin(a)))
    for p, q in zip(ring, ring[1:] + ring[:1]):
        m.beam(p, q, 0.17 if lod == 0 else 0.22, stone)


def add_stone_gable(m, x_mid, thick, y0, y1, z_eave, z_peak, mat, trim, lod):
    """Standing triangular medieval stone end gable with stepped crow-step coping."""
    w_tot = y1 - y0
    cy = 0.5 * (y0 + y1)
    h = z_peak - z_eave
    # Clean smooth triangular stone gable prism (real Haakonshallen has straight raked stone gables)
    m.block(x_mid, cy, z_eave, thick, w_tot, h, mat, top=(thick, 0.55))
    if lod < 2:
        # Dressed pale soapstone triangular outer coping rim slightly proud of the masonry
        m.block(x_mid, cy, z_eave, thick + 0.16, w_tot + 0.25, 0.55, trim)
        m.block(x_mid, cy, z_peak - 0.5, thick + 0.16, 0.95, 0.55, trim, top=(thick + 0.16, 0.45))
    if lod == 0:
        # Thick stepped end-wall coping stones climbing both rakes (preserves the crow-step read).
        for y_outer in (y0, y1):
            steps = 11
            for i in range(steps):
                t = (i + 0.5) / steps
                y = y_outer + (cy - y_outer) * t
                z = z_eave + h * t
                length = 0.72
                m.block(x_mid, y, z - 0.22, thick + 0.18, length, 0.44, trim,
                        top=(thick + 0.12, 0.56))
        # Apex finial block (kept at the 23.25 m recorded gable apex).
        m.block(x_mid, cy, z_peak - 0.58, thick + 0.20, 0.8, 0.63, trim,
                top=(thick + 0.10, 0.35))


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    slight = mats["stone_light"]
    sdark = mats["stone_dark"]
    soap = mats["soapstone"]
    soot = mats["soot"]
    rubble = mats["rubble"]
    timber = mats["timber"]
    void = mats["void"]

    # =========================================================================
    # 1. MAIN MEDIEVAL ROYAL HALL (x = -15.55..+21.35 -> L=36.90 m, y = -2.68..+13.86 -> W=16.54 m)
    #    Mid-1944 state: hollow roofless stone shell after 20 April 1944 Vaagen explosion
    # =========================================================================
    hx0, hx1 = -15.55, 21.35
    hy0, hy1 = -2.68, 13.86
    hcx, hcy = 0.5 * (hx0 + hx1), 0.5 * (hy0 + hy1)
    hl, hw = hx1 - hx0, hy1 - hy0
    wt = 1.85  # thick medieval masonry walls
    z_eave = 13.2
    z_peak = 23.2

    # Flared stone basement/plinth down to BASE = -10.0 m
    m.block(hcx, hcy, BASE, hl + 1.2, hw + 1.2, 3.0, sdark, top=(hl + 0.7, hw + 0.7))
    # A second weathered footing course tapers the flare back to the wall base.
    m.block(hcx, hcy, BASE + 3.0, hl + 0.7, hw + 0.7, 2.2 - (BASE + 3.0), sdark,
            top=(hl + 0.2, hw + 0.2))
    # Charred rubble & fallen slate debris floor inside the gutted shell (z = 2.2..3.0 m)
    m.block(hcx, hcy, 2.0, hl - 2.0 * wt + 0.4, hw - 2.0 * wt + 0.4, 1.2, rubble)
    if lod == 0:
        # Irregular rubble mounds inside the roofless hall (visible from above!)
        m.block(-4.0, hcy + 1.2, 2.8, 10.5, 6.2, 1.8, rubble, top=(5.0, 2.5))
        m.block(10.5, hcy - 1.0, 2.8, 11.0, 7.0, 2.1, rubble, top=(4.5, 3.0))
        for mx, my, mw, ml, mh in ((-11.0, 9.2, 2.4, 3.0, 0.7),
                                  (0.5, 9.8, 3.2, 2.4, 0.5),
                                  (16.0, 2.0, 2.6, 2.2, 0.6)):
            m.block(mx, my, 2.4, mw, ml, mh, rubble, top=(mw * 0.6, ml * 0.7))

    # Four thick exterior masonry walls forming a true hollow roofless shell (z = 2.2..z_eave)
    # South-west harbourfront long wall (+Y = +13.86)
    m.block(hcx, hy1 - wt * 0.5, 2.2, hl, wt, z_eave - 2.2, stone)
    m.block(hcx, hy1 - wt + 0.12, 2.8, hl - 2.0 * wt, 0.28, z_eave - 3.2, soot)
    # North-east landward long wall (-Y = -2.68)
    m.block(hcx, hy0 + wt * 0.5, 2.2, hl, wt, z_eave - 2.2, stone)
    m.block(hcx, hy0 + wt - 0.12, 2.8, hl - 2.0 * wt, 0.28, z_eave - 3.2, soot)
    # North-west end wall (+X = +21.35) & standing tall triangular stone gable (up to 23.2 m)
    m.block(hx1 - wt * 0.5, hcy, 2.2, wt, hw, z_eave - 2.2, stone)
    m.block(hx1 - wt + 0.12, hcy, 2.8, 0.28, hw - 2.0 * wt, z_eave - 3.2, soot)
    add_stone_gable(m, hx1 - wt * 0.5, wt, hy0, hy1, z_eave, z_peak, stone, soap, lod)
    # South-east end wall (-X = -15.55) & standing tall triangular stone gable (slightly blast-notched)
    m.block(hx0 + wt * 0.5, hcy, 2.2, wt, hw, z_eave - 2.2, stone)
    m.block(hx0 + wt - 0.12, hcy, 2.8, 0.28, hw - 2.0 * wt, z_eave - 3.2, soot)
    add_stone_gable(m, hx0 + wt * 0.5, wt, hy0, hy1, z_eave, z_peak - 1.2, stone, soap, lod)

    # Coursed gneiss banding: shallow proud ashlar/rubble courses on both long walls and ends.
    if lod < 2:
        for z in (3.6, 5.4, 7.2, 9.0, 10.8, 12.6):
            m.block(hcx, hy1 + 0.005, z, hl, 0.22, 0.15, slight)
            m.block(hcx, hy0 - 0.005, z, hl, 0.22, 0.15, slight)
        for z in (4.5, 6.3, 8.1, 9.9, 11.7):
            m.block(hx1 + 0.005, hcy, z, 0.22, hw, 0.15, slight)
            m.block(hx0 - 0.005, hcy, z, 0.22, hw, 0.15, slight)

    # Alternating dressed soapstone corner quoins on all four corners (long/short courses).
    if lod < 2:
        for cx, ix in ((hx0, 1.0), (hx1, -1.0)):
            for cy, iy in ((hy0, 1.0), (hy1, -1.0)):
                for k in range(14):
                    z = 2.55 + k * 0.76
                    long = 0.95 if k % 2 == 0 else 0.58
                    # Run each quoin inward from the corner so nothing projects past the envelope.
                    m.block(cx, cy + iy * long * 0.5, z, 0.20, long, 0.72, soap)
                    m.block(cx + ix * long * 0.5, cy, z, long, 0.20, 0.72, soap)

    # Tall Gothic pointed-arch lancet windows on both long flanks (bergenhus_1.jpg: 5 bays!)
    if lod < 2:
        for wx in (-9.0, -2.8, 3.4, 9.6, 15.8):
            for wy_face, sgn in ((hy1, 1.0), (hy0, -1.0)):
                f = face(wx, wy_face, 5.2, 0.0, sgn)
                framed_lancet(m, f, 1.65, 6.5, void, soap, lod, lights=2)
        # Small cellar loops below the main lights.
        if lod == 0:
            for wx in (-9.0, 3.4, 15.8):
                for wy_face, sgn in ((hy1, 1.0), (hy0, -1.0)):
                    f = face(wx, wy_face, 2.6, 0.0, sgn)
                    framed_lancet(m, f, 0.75, 1.7, void, soap, lod, lights=1)
        # A wide pointed undercroft portal on the harbourfront.
        f = face(-2.0, hy1, 2.3, 0.0, 1.0)
        framed_lancet(m, f, 2.35, 4.0, void, soap, lod, lights=1)
        # Pointed undercroft arch on the landward flank.
        f = face(8.0, hy0, 2.3, 0.0, -1.0)
        framed_lancet(m, f, 2.05, 3.45, void, soap, lod, lights=1)

        # Tall triplet Gothic gable windows plus rose oculi in both NW (+X) and SE (-X) gables.
        for gx, sgn in ((hx1, 1.0), (hx0, -1.0)):
            f = face(gx, hcy, 7.1, sgn, 0.0)
            framed_lancet(m, f, 4.0, 8.6, void, soap, lod, lights=3)
            oculus(m, gx, hcy, 18.35 if gx > 0 else 17.55, 0.82, sgn, 0.0,
                   void, soap, lod, sides=10)

    # Shallow weathered buttress pilasters between the harbourfront bays.
    if lod < 2:
        for bx in (-13.0, -5.9, 0.3, 6.5, 12.7, 18.9):
            m.block(bx, hy1 + 0.02, 2.2, 1.15, 0.30, 6.6, sdark, top=(0.66, 0.22))
            m.block(bx, hy1 + 0.01, 8.8, 1.22, 0.32, 0.42, soap, top=(0.72, 0.26))
        for bx in (-13.0, 1.0, 13.0, 19.0):
            m.block(bx, hy0 - 0.02, 2.2, 1.10, 0.30, 5.8, sdark, top=(0.62, 0.22))
            m.block(bx, hy0 - 0.01, 8.0, 1.16, 0.32, 0.40, soap, top=(0.70, 0.26))

    # Surviving charred transverse timber tie-beams & broken wall-head coping (mid-1944 gutted roof)
    if lod < 2:
        for bx in (-7.5, 1.5, 11.5):
            m.block(bx, hcy, z_eave - 0.6, 0.45, hw - 1.2, 0.45, timber)
        # Scorched stone cornice/wall-top coping along both long eaves
        m.block(hcx, hy1 - wt * 0.5, z_eave, hl, wt + 0.18, 0.42, soot)
        m.block(hcx, hy0 + wt * 0.5, z_eave, hl, wt + 0.18, 0.42, soot)

    if lod == 0:
        # Joist sockets and charred corbel ledges on the inner faces of the shell.
        for y_inner, sgn in ((hy1 - wt, -1.0), (hy0 + wt, 1.0)):
            for k in range(9):
                bx = hx0 + 3.4 + k * 3.8
                m.block(bx, y_inner + sgn * 0.02, 10.55, 0.34, 0.12, 0.30, timber)
                m.block(bx, y_inner + sgn * 0.18, 11.55, 0.58, 0.42, 0.42, soot,
                        top=(0.38, 0.32))
                m.block(bx, y_inner + sgn * 0.16, 12.55, 0.52, 0.38, 0.38, soot,
                        top=(0.34, 0.28))
        # Broken joist stubs projecting from the wall head.
        for bx in (-11.0, -4.0, 4.5, 13.0, 18.5):
            m.block(bx, hy1 - wt - 0.55, z_eave - 1.15, 0.30, 1.05, 0.30, timber)
            m.block(bx, hy0 + wt + 0.55, z_eave - 1.35, 0.30, 1.05, 0.30, timber)
        # Charred vault springing corbels in the end bays.
        for ex, sgn in ((hx1 - wt, -1.0), (hx0 + wt, 1.0)):
            for yy in (hcy - 4.4, hcy, hcy + 4.4):
                m.block(ex + sgn * 0.22, yy, 11.4, 0.45, 0.55, 0.50, soot,
                        top=(0.30, 0.35))

    # =========================================================================
    # 2. SE ENTRANCE FOREBUILDING (-X: x = -21.35..-15.55, y = +5.6..+12.4, roofless stone annex)
    # =========================================================================
    m.block(-18.45, 9.0, BASE, 6.4, 7.4, -BASE + 2.0, sdark, top=(5.9, 6.9))
    m.block(-18.45, 9.0, 2.0, 5.8, 6.8, 6.8, stone)
    m.block(-18.45, 9.0, 8.8, 4.4, 5.4, 0.3, rubble)  # blast-stripped open top
    if lod < 2:
        # Dressed quoins and a pointed entrance reveal on the west face.
        for k in range(8):
            z = 2.2 + k * 0.85
            long = 0.8 if k % 2 == 0 else 0.5
            for cy, iy in ((5.65, 1.0), (12.35, -1.0)):
                m.block(-21.35, cy + iy * long * 0.5, z, 0.24, long, 0.72, soap)
        f = face(-21.35, 9.0, 2.2, -1.0, 0.0)
        framed_lancet(m, f, 1.9, 4.4, void, soap, lod, lights=1)
        # Corner stair turret with slit windows (rises above the roofless annex).
        tx, ty = -20.55, 11.35
        m.block(tx, ty, BASE, 1.75, 1.75, -BASE + 2.0, sdark, top=(1.55, 1.55))
        m.block(tx, ty, 2.0, 1.5, 1.5, 9.0, stone)
        m.block(tx, ty, 11.0, 1.8, 1.8, 0.42, soap, top=(1.4, 1.4))
        m.block(tx, ty, 11.42, 1.35, 1.35, 0.35, soap, top=(0.65, 0.65))
        for z in (4.2, 6.4, 8.4):
            m.block(tx - 0.77, ty, z, 0.10, 0.22, 1.15, void)
            m.block(tx, ty + 0.77, z, 0.22, 0.10, 1.15, void)
        # A small loop in the annex south wall.
        m.block(-18.0, 12.43, 4.6, 0.42, 0.10, 1.3, void)

    # =========================================================================
    # 3. NE LANDWARD STONE STAIR / BUTTRESS WING (-Y: x = -12.3..-6.4, y = -13.86..-2.68)
    # =========================================================================
    m.block(-9.35, -8.27, BASE, 6.4, 11.8, -BASE + 2.0, sdark, top=(6.0, 11.3))
    m.block(-9.35, -8.27, 2.0, 5.9, 11.2, 7.6, stone)
    m.block(-9.35, -8.27, 9.6, 4.8, 9.8, 0.35, soot)  # blast-damaged flat/open stair head
    if lod == 0:
        for k in range(6):
            z = 2.4 + k * 0.9
            long = 0.72 if k % 2 == 0 else 0.5
            m.block(-12.3, -13.86 + long * 0.5, z, 0.24, long, 0.70, soap)
            m.block(-6.4, -13.86 + long * 0.5, z, 0.24, long, 0.70, soap)
        # Slit loops in the stair wing.
        for z in (3.8, 5.9):
            m.block(-12.33, -10.0, z, 0.10, 0.28, 1.2, void)
            m.block(-6.37, -6.4, z, 0.10, 0.28, 1.2, void)


if __name__ == "__main__":
    export("bergen-hakonshallen", SIZE, build)
