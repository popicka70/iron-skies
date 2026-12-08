"""Trakai Island Castle — Inner Ducal Palace & Donjon (1944 ruin), Lithuania (spec 0010 R20a, baltics-1944).

14th-15th century Brick Gothic insular Ducal Palace of Grand Duke Vytautas
on Castle Island in Lake Galve (lower fieldstone masonry supporting deep red
Gothic brick palace wings and a square gatehouse donjon keep, originally
33-35 m high).

Mid-1944 state: ROOFLESS MEDIEVAL RUIN. Devastated in the 1655-61 war with
Muscovy and abandoned for nearly three centuries; only localized conservation
stabilized the lower walls and SE forecourt bastion in 1935-41. Systematic
post-war reconstruction did not begin until 1951-62. The model depicts the
jagged, roofless fieldstone-and-brick shells of the north and south palace
wings, collapsed vaults/rubble inside, and the broken roofless ~24 m donjon
stump (companion entry trakai-forecourt-ruin models the outer forecourt
relation/3111262).

OSM anchor: relation/3111261 (Traku salos pilis, historic=castle) in
lithuania-261204.osm.pbf; oriented envelope 36.735 x 39.501 m, heading
40.3880 deg (+X NE toward east palace wall, -X SW donjon facing forecourt).

Height source: europe-30m-tiles-1944 (tile 55,16; H0 = 155.30 m MSL, flat
island 154.16..155.70 m MSL). Deep -6.0 m stone footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (36.735, 39.501)
BASE = -6.0


def make_materials():
    return {
        # Dark glacial-boulder fieldstone lower walls (linear RGB calibrated from in-game capture)
        "fieldstone": material("TrakaiFieldstone", (0.135, 0.122, 0.105), 0.96),
        # Deep weathered Gothic red-brown brick upper walls (linear RGB, zero pinkness)
        "brick": material("TrakaiGothicBrick", (0.185, 0.036, 0.018), 0.92),
        # Weathered, moss-darkened broken wall crests and interior collapse rubble
        "ruin_top": material("TrakaiRuinCrest", (0.105, 0.072, 0.055), 0.97),
        "rubble": material("TrakaiRubble", (0.115, 0.068, 0.048), 0.97),
        "yard": material("TrakaiCourtyard", (0.095, 0.102, 0.075), 0.96),
        "dress": material("TrakaiDressedStone", (0.205, 0.185, 0.155), 0.94),
        "void": material("TrakaiWindowVoid", (0.045, 0.040, 0.035), 0.98,
                         double_sided=True),
        "cobble": material("TrakaiCobbles", (0.155, 0.150, 0.132), 0.97),
        "step": material("TrakaiWeatheredStep", (0.195, 0.185, 0.158), 0.96),
    }


def _stepped_gable(m, x0, x1, y0, y1, z0, mats, *, steps=4, rise=4.4):
    """Broken stepped brick gable on a roofless palace end wall."""
    ym = 0.5 * (y0 + y1)
    half = 0.5 * (y1 - y0)
    for k in range(steps):
        w = half * (1.0 - k / (steps + 1.0))
        z = z0 + rise * k / steps
        m.block(0.5 * (x0 + x1), ym, z, x1 - x0, 2.0 * w,
                0.85 if k else rise / steps, mats["brick"])
        m.block(0.5 * (x0 + x1), ym, z + (0.85 if k else rise / steps),
                x1 - x0 + 0.10, 2.0 * w + 0.10, 0.22, mats["step"])


def _joist_ledges(m, x0, x1, y, z, mats, *, n=8, step=2.2, inward=1.0):
    """Broken stone corbels / rotted joist ledges inside an unroofed hall."""
    for k in range(n):
        cx = x0 + (x1 - x0) * (k + .5) / n
        ln = 0.55 + 0.55 * (0.5 + 0.5 * math.sin((k + 1) * 2.1))
        m.block(cx, y, z, 0.36, ln, 0.32, mats["fieldstone"])
        if k % 3 == 0:
            m.block(cx, y + inward * (0.4 + ln), z - 0.5, 0.30,
                    0.55, 0.95, mats["ruin_top"])


def _cobble_steps(m, x0, x1, y, z0, mats, *, steps=3):
    """Weathered cobbled step flight on the courtyard/shore edge."""
    for k in range(steps):
        m.block(0.5 * (x0 + x1), y - k * 0.75, z0 + k * 0.24,
                x1 - x0, 0.95, 0.24, mats["cobble"])
        m.block(0.5 * (x0 + x1), y - k * 0.75, z0 + k * 0.24 + 0.24,
                x1 - x0 + 0.06, 1.01, 0.05, mats["step"])


def _disc(m, cx, cy, nx, ny, z, r, mat, sides=8):
    tx, ty = -ny, nx
    m.add([(cx + tx * r * math.cos(math.tau * i / sides),
            cy + ty * r * math.cos(math.tau * i / sides),
            z + r * math.sin(math.tau * i / sides)) for i in range(sides)],
          [tuple(range(sides))], mat)


def add_ruin_wall(m, x0, y0, x1, y1, z_stone, z_brick, thick, n_bays, mats, *, lod=0, seed=0, broken=True, keep=False):
    """Fieldstone-base + Gothic red-brick roofless ruin wall with jagged crest & empty openings."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.4:
        return
    ux, uy = dx / L, dy / L
    nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)

    def seg(t0, t1, za, zb, mat):
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        lo = [(ax - nx, ay - ny, za), (bx - nx, by - ny, za),
              (bx + nx, by + ny, za), (ax + nx, ay + ny, za)]
        hi = [(ax - nx, ay - ny, zb), (bx - nx, by - ny, zb),
              (bx + nx, by + ny, zb), (ax + nx, ay + ny, zb)]
        m.prism(lo, hi, mat)

    # Solid fieldstone lower masonry base (-6.0 .. z_stone)
    seg(0.0, 1.0, BASE, z_stone, mats["fieldstone"])
    if lod == 2 or n_bays <= 0:
        seg(0.0, 1.0, z_stone, z_brick, mats["brick"])
        seg(0.0, 1.0, z_brick, z_brick + 0.45, mats["ruin_top"])
        return

    # Upper red-brick walls with empty burnt/collapsed Gothic window openings & jagged top
    sill = z_stone + (3.2 if keep else 1.4)
    for b in range(n_bays):
        u0, u1 = b / n_bays, (b + 1) / n_bays
        pw = (0.37 if keep else 0.28) / n_bays
        dz = (math.sin((b + seed) * 2.4) * 1.8 - (1.2 if (b % 3 == 1 and broken) else 0.0)) if broken else 0.0
        top_h = max(sill + 1.8, z_brick + dz)
        seg(u0, u1, z_stone, sill, mats["brick"])
        seg(u0, u0 + pw, sill, top_h, mats["brick"])
        seg(u1 - pw, u1, sill, top_h, mats["brick"])
        if keep and top_h > sill + 6.5:
            # Intermediate storey spandrel separating two narrow keep tiers
            seg(u0, u1, sill + 3.2, sill + 5.6, mats["brick"])
        if top_h > sill + 4.0:
            seg(u0, u1, top_h - 1.4, top_h, mats["brick"])
        seg(u0, u1, top_h, top_h + 0.45, mats["ruin_top"])
        if lod == 0:
            # Stepped broken-brick corbels / interior pier ribs at bay divisions
            seg(u0, u0 + pw * 0.65, z_stone, sill + 0.35, mats["ruin_top"])
            seg(u1 - pw * 0.65, u1, z_stone, sill + 0.35, mats["ruin_top"])

        # --- Pointed Brick-Gothic lancet reveal --------------------------
        # A stone sill, two raking brick orders meeting at a point, and a
        # trefoil oculus at the apex.  The reveal stays inside the wall.
        if lod < 2:
            ox_, oy_ = nx / (thick / 2.0), ny / (thick / 2.0)
            oa, ob = u0 + pw * 0.9, u1 - pw * 0.9
            cxa, cya = x0 + dx * oa, y0 + dy * oa
            cxb, cyb = x0 + dx * ob, y0 + dy * ob
            seg(oa, ob, sill - 0.35, sill + 0.12, mats["dress"])
            spring = sill + max(1.2, (top_h - 1.4 - sill) * 0.52)
            apex = top_h - 1.55
            cmx, cmy = x0 + dx * (0.5 * (oa + ob)), y0 + dy * (0.5 * (oa + ob))
            for sgn in (-1, 1):
                offx, offy = ox_ * (thick / 2.0 + 0.02) * sgn, oy_ * (thick / 2.0 + 0.02) * sgn
                m.beam((cxa + offx, cya + offy, spring),
                       (cmx + offx, cmy + offy, apex), .34, mats["brick"],
                       depth=.30)
                m.beam((cmx + offx, cmy + offy, apex),
                       (cxb + offx, cyb + offy, spring), .34, mats["brick"],
                       depth=.30)
                if lod == 0:
                    m.beam((cxa + offx, cya + offy, spring + .02),
                           (cmx + offx, cmy + offy, apex + .02), .16,
                           mats["ruin_top"], depth=.16)
                    m.beam((cmx + offx, cmy + offy, apex + .02),
                           (cxb + offx, cyb + offy, spring + .02), .16,
                           mats["ruin_top"], depth=.16)
                    _disc(m, cmx + offx, cmy + offy, ox_, oy_, apex - 0.55,
                          .30, mats["void"], 8)
                    # two small side cusps make the trefoil read at close range
                    _disc(m, cmx + offx - ux * .34, cmy + offy - uy * .34,
                          ox_, oy_, apex - 0.72, .20, mats["void"], 8)
                    _disc(m, cmx + offx + ux * .34, cmy + offy + uy * .34,
                          ox_, oy_, apex - 0.72, .20, mats["void"], 8)


def build(m, lod):
    mats = make_materials()

    # --- 1. Broken Roofless Square Donjon Keep (x = -18.4..-4.9, y = -5.4..+6.7) ---
    # Originally 35 m; in 1944 stood as a hollow roofless brick-and-stone stump (~22-24.5 m jagged crest)
    # Four hollow standing walls around open interior
    add_ruin_wall(m, -18.3, -5.4, -18.3, +6.7, 6.0, 23.5, 2.1, 2, mats, lod=lod, seed=1, keep=True)
    add_ruin_wall(m, -5.0, -5.4, -5.0, +6.7, 6.0, 21.5, 2.1, 2, mats, lod=lod, seed=3, keep=True)
    add_ruin_wall(m, -18.3, -5.4, -5.0, -5.4, 6.0, 24.2, 2.1, 2, mats, lod=lod, seed=5, keep=True)
    add_ruin_wall(m, -18.3, +6.7, -5.0, +6.7, 6.0, 22.0, 2.1, 2, mats, lod=lod, seed=7, keep=True)
    # Donjon interior rubble base
    m.block(-11.6, +0.6, BASE, 11.2, 10.0, -BASE + 2.4, mats["rubble"])
    if lod == 0:
        # Recessed dark gatehouse archway on west (forecourt-facing) donjon wall
        m.block(-19.25, +0.6, 0.0, 0.5, 3.6, 4.8, mats["ruin_top"])
        # Corner brick buttress quoins on donjon
        for bx in (-18.6, -4.8):
            for by in (-5.7, +7.0):
                m.block(bx, by, BASE, 1.3, 1.3, -BASE + 16.0, mats["fieldstone"])
                m.block(bx, by, 6.0, 1.2, 1.2, 14.0, mats["brick"])

    # --- 2. North Ducal Palace Wing Ruin (x = -10.8..+18.3, y = +4.4..+19.8) ---
    add_ruin_wall(m, -10.8, +19.5, +18.3, +19.5, 5.8, 14.5, 1.8, 5, mats, lod=lod, seed=11)
    add_ruin_wall(m, -10.8, +4.7, +12.8, +4.7, 5.2, 11.8, 1.6, 4, mats, lod=lod, seed=13)
    add_ruin_wall(m, -10.5, +4.7, -10.5, +19.5, 5.8, 15.2, 1.8, 2, mats, lod=lod, seed=15)
    add_ruin_wall(m, +18.0, +4.7, +18.0, +19.5, 5.8, 13.8, 1.8, 2, mats, lod=lod, seed=17)
    # Collapsed vault rubble floor inside roofless north wing
    m.block(+3.8, +12.1, BASE, 27.0, 13.5, -BASE + 1.8, mats["rubble"])
    if lod < 2:
        m.block(-1.5, +12.5, 1.6, 11.0, 8.0, 2.4, mats["rubble"], top=(4.5, 3.2))
        m.block(+10.5, +11.2, 1.6, 9.5, 7.2, 2.1, mats["rubble"], top=(3.8, 2.8))
    if lod == 0:
        # Interior broken cross-wall stubs (Ducal Hall bay partitions) & exterior lake-side buttresses
        m.block(+3.5, +12.1, 1.5, 1.1, 12.6, 6.2, mats["brick"])
        for bx in (-7.0, +0.0, +7.0, +14.0):
            m.block(bx, +20.2, BASE, 1.2, 1.1, -BASE + 10.5, mats["fieldstone"])

    # --- 3. South Ducal Palace Wing Ruin (x = -9.4..+18.4, y = -19.8..-3.1) ---
    add_ruin_wall(m, -9.4, -19.5, +18.4, -19.5, 5.8, 13.5, 1.8, 5, mats, lod=lod, seed=19)
    add_ruin_wall(m, -9.4, -3.4, +12.8, -3.4, 5.2, 11.2, 1.6, 4, mats, lod=lod, seed=21)
    add_ruin_wall(m, -9.2, -19.5, -9.2, -3.4, 5.8, 14.8, 1.8, 2, mats, lod=lod, seed=23)
    add_ruin_wall(m, +18.1, -19.5, +18.1, -3.4, 5.8, 12.8, 1.8, 2, mats, lod=lod, seed=25)
    m.block(+4.5, -11.5, BASE, 25.8, 14.6, -BASE + 1.8, mats["rubble"])
    if lod < 2:
        m.block(+0.5, -12.0, 1.6, 12.0, 8.5, 2.6, mats["rubble"], top=(4.8, 3.5))
        m.block(+11.8, -10.5, 1.6, 8.8, 6.8, 1.9, mats["rubble"], top=(3.5, 2.6))
    if lod == 0:
        m.block(+4.2, -11.5, 1.5, 1.1, 13.6, 5.8, mats["brick"])
        for bx in (-6.0, +1.0, +8.0, +14.5):
            m.block(bx, -20.2, BASE, 1.2, 1.1, -BASE + 10.0, mats["fieldstone"])

    # --- 4. East Transverse Wall & Inner Courtyard Floor ---
    add_ruin_wall(m, +18.0, -3.4, +18.0, +4.7, 5.5, 10.5, 1.8, 2, mats, lod=lod, seed=29)
    add_ruin_wall(m, +13.0, -3.4, +13.0, +4.7, 4.5, 8.5, 1.4, 1, mats, lod=lod, seed=31)
    # Grass/earth courtyard floor inside inner court
    m.block(+4.0, +0.6, BASE, 18.0, 8.2, -BASE + 0.15, mats["yard"])

    # --- 5. Round-13 masonry articulation --------------------------------
    if lod < 2:
        # Broken stepped brick gables on the four palace end walls.
        _stepped_gable(m, 17.0, 18.9, 4.7, 19.5, 13.6, mats,
                       steps=5 if lod == 0 else 3, rise=4.4)
        _stepped_gable(m, -11.4, -9.6, 4.7, 19.5, 14.8, mats,
                       steps=5 if lod == 0 else 3, rise=3.9)
        _stepped_gable(m, 17.1, 19.0, -19.5, -3.4, 12.6, mats,
                       steps=5 if lod == 0 else 3, rise=4.0)
        _stepped_gable(m, -10.1, -8.3, -19.5, -3.4, 14.6, mats,
                       steps=5 if lod == 0 else 3, rise=3.8)
        # Broken stone corbels / rotted joist ledges inside the unroofed halls.
        _joist_ledges(m, -8.0, 16.5, 18.6, 8.4, mats, n=9, inward=-1)
        _joist_ledges(m, -8.0, 16.5, 5.5, 9.2, mats, n=9, inward=1)
        _joist_ledges(m, -7.0, 17.0, -18.6, 8.0, mats, n=9, inward=1)
        _joist_ledges(m, -7.0, 17.0, -4.2, 8.8, mats, n=9, inward=-1)
        if lod == 0:
            _joist_ledges(m, -17.4, -5.6, 6.0, 13.4, mats, n=4, inward=-1)
            _joist_ledges(m, -17.4, -5.6, -4.8, 13.0, mats, n=4, inward=1)
        # Weathered cobbled courtyard and shoreline masonry steps.
        _cobble_steps(m, 5.0, 17.2, 4.2, 0.10, mats, steps=3)
        _cobble_steps(m, 5.0, 17.2, -3.2, 0.10, mats, steps=3)
        _cobble_steps(m, 16.4, 17.9, 2.0, 0.10, mats, steps=4)
        if lod == 0:
            # A short broken flight down from the north hall into the court.
            for k in range(4):
                m.block(12.6, 4.7 - k * 0.42, 0.20 + k * 0.30,
                        2.4, 0.46, 0.30, mats["cobble"])
            # Shoreline revetment coping along the east island edge.
            for k in range(5):
                m.block(17.65, -2.6 + k * 1.55, 0.0, 0.55, 1.5, 0.55,
                        mats["step"])


if __name__ == "__main__":
    export("trakai-island-castle", SIZE, build)
