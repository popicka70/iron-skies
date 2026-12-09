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

Round 43J (wave 43J, model-only): inside the unchanged 36.735 x 39.501 m
envelope, 40 deg heading and -6.0 m footings the ruin gains coursed granite
fieldstone with brick string courses, stepped dressed quoins, broken brick
crest merlons and corbels, pointed-arch openings with dressed jambs and
keystones, battered two-tier palace buttresses, timber-socket recesses, and
richer interior masonry rubble. No roofs, turrets or other post-1951 fabric
are added.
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
        # Dark glacial-boulder fieldstone lower walls (linear RGB calibrated in-game)
        "fieldstone": material("TrakaiFieldstone", (0.135, 0.122, 0.105), 0.96),
        "fieldstone_hi": material("TrakaiFieldstoneLight", (0.165, 0.152, 0.132), 0.95),
        # Deep weathered Gothic red-brown brick upper walls (zero pinkness)
        "brick": material("TrakaiGothicBrick", (0.185, 0.036, 0.018), 0.92),
        "brick_light": material("TrakaiBrickLight", (0.255, 0.072, 0.042), 0.91),
        "brick_dark": material("TrakaiBrickDark", (0.125, 0.024, 0.012), 0.93),
        # Weathered, moss-darkened broken wall crests and interior collapse rubble
        "ruin_top": material("TrakaiRuinCrest", (0.105, 0.072, 0.055), 0.97),
        "rubble": material("TrakaiRubble", (0.115, 0.068, 0.048), 0.97),
        "rubble_hi": material("TrakaiRubbleLight", (0.155, 0.100, 0.072), 0.96),
        "yard": material("TrakaiCourtyard", (0.095, 0.102, 0.075), 0.96),
        "dress": material("TrakaiDressedStone", (0.235, 0.215, 0.182), 0.94),
        "mortar": material("TrakaiMortar", (0.220, 0.192, 0.160), 0.97),
        "moss": material("TrakaiMoss", (0.095, 0.115, 0.062), 0.98),
        "void": material("TrakaiWindowVoid", (0.042, 0.038, 0.034), 0.98,
                         double_sided=True),
        "cobble": material("TrakaiCobbles", (0.155, 0.150, 0.132), 0.97),
        "step": material("TrakaiWeatheredStep", (0.195, 0.183, 0.156), 0.96),
    }


def _stepped_gable(m, x0, x1, y0, y1, z0, mats, *, steps=4, rise=4.4,
                   z_brick=None):
    """Broken stepped brick gable seated on the roofless palace end wall."""
    cx = 0.5 * (x0 + x1)
    ym = 0.5 * (y0 + y1)
    half = 0.5 * (y1 - y0)
    step_h = rise / steps
    if z_brick is not None:
        base_bottom = z0 - 0.55
        m.block(cx, ym, base_bottom, x1 - x0 - 0.22, y1 - y0 - 0.22,
                z0 - base_bottom, mats["brick"])
        m.block(cx, ym, z0 - 0.26, x1 - x0 + 0.14, y1 - y0 + 0.14,
                0.26, mats["step"])
    for k in range(steps):
        w = half * (1.0 - k / (steps + 1.0))
        z = z0 + step_h * k
        m.block(cx, ym, z, x1 - x0 - 0.22, 2.0 * w, step_h,
                mats["brick"])
        m.block(cx, ym, z + step_h, x1 - x0 + 0.12, 2.0 * w + 0.12,
                0.22, mats["step"])


def _joist_ledges(m, x0, x1, y, z, mats, *, n=8, step=2.2, inward=1.0):
    """Broken stone corbels / rotted joist ledges inside an unroofed hall."""
    for k in range(n):
        cx = x0 + (x1 - x0) * (k + .5) / n
        ln = 0.55 + 0.55 * (0.5 + 0.5 * math.sin((k + 1) * 2.1))
        m.block(cx, y, z, 0.36, ln, 0.32, mats["fieldstone"])
        if k % 3 == 0:
            # Corbels ride directly on the wall face under the ledge.
            m.block(cx, y + inward * 0.12, z - 0.52, 0.30,
                    0.70, 0.88, mats["ruin_top"])


def _cobble_steps(m, x0, x1, y, z0, mats, *, steps=3):
    """Weathered cobbled step flight on the courtyard/shore edge."""
    for k in range(steps):
        m.block(0.5 * (x0 + x1), y - k * 0.75, z0 + k * 0.24,
                x1 - x0, 0.95, 0.24, mats["cobble"])
        m.block(0.5 * (x0 + x1), y - k * 0.75, z0 + k * 0.24 + 0.24,
                x1 - x0 + 0.06, 1.01, 0.05, mats["step"])


def _corner_quoins(m, x, y, z0, z1, thick, mats, *, lod, alternating=True):
    """Stepped dressed quoins on a wall corner, fieldstone below and brick above."""
    n = int((z1 - z0) / 1.05) if lod == 0 else int((z1 - z0) / 2.1)
    for k in range(n):
        z = z0 + (z1 - z0) * k / max(1, n)
        if alternating and k % 2:
            mat = mats["brick_dark"] if z > 6.0 else mats["fieldstone_hi"]
        else:
            mat = mats["dress"] if z > 6.0 else mats["fieldstone_hi"]
        m.block(x, y, z, thick * 1.18, 0.95, min(1.05, z1 - z),
                mat, top=(0.92, 0.92))


def add_ruin_wall(m, x0, y0, x1, y1, z_stone, z_brick, thick, n_bays, mats, *,
                  lod=0, seed=0, broken=True, keep=False, quoins=False):
    """Fieldstone-base + Gothic red-brick roofless ruin wall with jagged crest."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.4:
        return
    nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)

    def seg(t0, t1, za, zb, mat, extra=0.0):
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        ew = (thick + extra) / (2.0 * (thick / 2.0))
        lo = [(ax - nx * ew, ay - ny * ew, za), (bx - nx * ew, by - ny * ew, za),
              (bx + nx * ew, by + ny * ew, za), (ax + nx * ew, ay + ny * ew, za)]
        hi = [(ax - nx * ew, ay - ny * ew, zb), (bx - nx * ew, by - ny * ew, zb),
              (bx + nx * ew, by + ny * ew, zb), (ax + nx * ew, ay + ny * ew, zb)]
        m.prism(lo, hi, mat)

    # Coursed granite rubble base (-6.0 .. z_stone), alternating tone courses.
    if lod == 2:
        seg(0.0, 1.0, BASE, z_stone, mats["fieldstone"])
        seg(0.0, 1.0, z_stone, z_brick, mats["brick"])
        seg(0.0, 1.0, z_brick, z_brick + 0.45, mats["ruin_top"])
        return
    n_course = 5 if lod == 0 else 3
    for k in range(n_course):
        za = BASE + (z_stone - BASE) * k / n_course
        zb = BASE + (z_stone - BASE) * (k + 1) / n_course
        mat = mats["fieldstone"] if k % 2 == 0 else mats["fieldstone_hi"]
        seg(0.0, 1.0, za, zb, mat, extra=0.025 if k % 2 else 0.0)
    # dressed string course at the brick springing
    seg(0.0, 1.0, z_stone - 0.13, z_stone + 0.13, mats["dress"], extra=0.07)
    if n_bays <= 0:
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
        if keep:
            # The donjon crest stays at the documented ~24.5 m stump.
            top_h = min(top_h, z_brick - 0.15)
        seg(u0, u1, z_stone, sill, mats["brick"])
        seg(u0, u0 + pw, sill, top_h, mats["brick"])
        seg(u1 - pw, u1, sill, top_h, mats["brick"])
        if keep and top_h > sill + 6.5:
            seg(u0 + pw, u1 - pw, sill + 3.2, sill + 5.6, mats["brick"])
        if top_h > sill + 4.0:
            seg(u0 + pw, u1 - pw, top_h - 1.4, top_h, mats["brick"])
        seg(u0, u1, top_h, top_h + 0.45, mats["ruin_top"])
        if lod == 0:
            # Stepped broken-brick corbels / interior pier ribs at bay divisions
            seg(u0, u0 + pw * 0.65, z_stone, sill + 0.35, mats["ruin_top"], extra=0.06)
            seg(u1 - pw * 0.65, u1, z_stone, sill + 0.35, mats["ruin_top"], extra=0.06)
            # Flemish-bond tone bands across solid wall sections (never spanning open windows).
            for kb in range(3):
                zb = z_stone + (top_h - z_stone) * (0.18 + 0.27 * kb)
                if zb + 0.12 < top_h:
                    mat = mats["brick_light"] if (b + kb) % 2 else mats["brick_dark"]
                    if zb + 0.12 <= sill:
                        seg(u0, u1, zb, zb + 0.12, mat, extra=0.035)
                    else:
                        seg(u0, u0 + pw, zb, zb + 0.12, mat, extra=0.035)
                        seg(u1 - pw, u1, zb, zb + 0.12, mat, extra=0.035)
            # broken brick merlon stubs on top of ruin_top crest (palace walls only;
            # the donjon crest stays at its documented ~24.5 m stump)
            if b % 3 == 1 and not keep:
                seg(u0 + 0.15 * (u1 - u0), u0 + 0.42 * (u1 - u0),
                    top_h + 0.45, top_h + 0.90, mats["brick_dark"])

        # --- Pointed Brick-Gothic lancet head ----------------------------
        # Solid full-thickness brick head above the springing line, with the
        # pointed opening left out and dressed jambs / a keystone added.
        if lod < 2:
            oa, ob = u0 + pw * 0.9, u1 - pw * 0.9
            seg(oa, ob, sill - 0.35, sill + 0.12, mats["dress"], extra=0.04)
            spring = sill + max(1.2, (top_h - 1.4 - sill) * 0.52)
            apex = top_h - 1.55
            if apex - spring > 0.5:
                mid = 0.5 * (oa + ob)
                ring = ((oa, spring), (oa, top_h + 0.10),
                        (ob, top_h + 0.10), (ob, spring), (mid, apex))
                inset = 0.985
                back = [(x0 + dx * u - nx * inset,
                         y0 + dy * u - ny * inset, z) for u, z in ring]
                front = [(x0 + dx * u + nx * inset,
                          y0 + dy * u + ny * inset, z) for u, z in ring]
                m.prism(back, front, mats["brick"])
                if lod == 0:
                    jw = 0.13 / L
                    for u in (oa, ob):
                        seg(u - jw, u + jw, sill - 0.30, spring + 0.10,
                            mats["dress"], extra=0.045)
                    # keystone at the head of the pointed arch
                    ax = x0 + dx * mid
                    ay = y0 + dy * mid
                    m.block(ax, ay, apex - 0.42, 0.30, 0.30, 0.52,
                            mats["dress"], top=(0.20, 0.20))
            if lod == 0:
                # Putlog/beam-socket recesses in the brick face.
                for k in range(2):
                    u = u0 + (0.32 + 0.36 * k) * (u1 - u0)
                    px, py = x0 + dx * u + nx * 0.02, y0 + dy * u + ny * 0.02
                    m.block(px, py, sill + 0.55 + 0.9 * k, 0.22, 0.22, 0.20,
                            mats["void"])

    if quoins and lod < 2:
        _corner_quoins(m, x0, y0, BASE + 0.5, z_brick, thick, mats, lod=lod)
        _corner_quoins(m, x1, y1, BASE + 0.5, z_brick, thick, mats, lod=lod)


def _donjon_detail(m, mats, lod):
    """Pointed gate doorway, embrasures, corbels and floor sockets on the donjon."""
    if lod >= 2:
        return
    # Recessed pointed gate arch on the west (forecourt-facing) wall.
    x, cy = -19.34, 0.6
    m.block(x, cy, 0.0, 0.55, 3.4, 4.6, mats["void"])
    spring, apex = 3.1, 4.85
    ring = [(-1.7, 0.0), (1.7, 0.0), (1.7, spring), (0.0, apex), (-1.7, spring)]
    lo = [(x - 0.15, cy + u, z) for u, z in ring]
    hi = [(x + 0.28, cy + u, z) for u, z in ring]
    m.prism(lo, hi, mats["dress"])
    if lod == 0:
        for k in range(5):
            m.block(x - 0.10, cy - 1.5 + k * 0.75, 4.35,
                    0.34, 0.30, 0.34, mats["dress"], top=(0.24, 0.24))
        # slit embrasures on the outer faces of the four donjon walls
        for sy in (-3.0, 0.6, 4.2):
            m.block(-19.34, sy + 0.6, 9.0, 0.22, 0.24, 1.15, mats["void"])
            m.block(-3.96, sy + 0.6, 9.0, 0.22, 0.24, 1.15, mats["void"])
        for sx in (-16.4, -12.9, -9.4, -6.6):
            m.block(sx, 7.74, 9.0, 0.24, 0.22, 1.15, mats["void"])
            m.block(sx, -6.44, 9.0, 0.24, 0.22, 1.15, mats["void"])
        for k in range(3):
            for sy in (-3.0, 0.6, 4.2):
                m.block(-19.34, sy + 0.6, 13.1 + k * 3.3, 0.22, 0.24, 1.0,
                        mats["void"])
                m.block(-3.96, sy + 0.6, 13.1 + k * 3.3, 0.22, 0.24, 1.0,
                        mats["void"])
        # projecting stepped brick corbels under the outer west crest
        for k in range(9):
            m.block(-19.30, -4.9 + k * 1.35, 21.0 + 0.25 * (k % 2),
                    0.32, 0.34, 0.55, mats["brick_dark"], top=(0.22, 0.24))
        # rotted floor-beam sockets on the inner faces
        for k in range(5):
            for sy in (-4.33, 5.63):
                m.block(-17.20, sy, 4.2 + k * 3.2, 0.28, 0.24, 0.30, mats["void"])


def _palace_buttresses(m, mats, lod, x_list, y, sign):
    """Battered two-tier fieldstone/brick buttresses on a palace outer wall."""
    if lod >= 2:
        return
    for bx in x_list:
        m.block(bx, y, BASE, 1.35, 1.45, -BASE + 8.4, mats["fieldstone_hi"],
                top=(1.05, 1.10))
        m.block(bx, y + sign * 0.15, 8.0, 1.10, 1.10, 5.4, mats["brick"])
        if lod == 0:
            m.block(bx, y + sign * 0.15, 13.4, 0.96, 0.96, 1.1, mats["brick_dark"],
                    top=(0.72, 0.72))
            m.block(bx, y + sign * 0.22, 14.5, 0.78, 0.78, 0.55, mats["ruin_top"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Broken Roofless Square Donjon Keep (x = -18.4..-4.9, y = -5.4..+6.7) ---
    add_ruin_wall(m, -18.3, -6.45, -18.3, +7.75, 6.0, 23.5, 2.1, 2, mats,
                  lod=lod, seed=1, keep=True, quoins=True)
    add_ruin_wall(m, -5.0, -6.45, -5.0, +7.75, 6.0, 21.5, 2.1, 2, mats,
                  lod=lod, seed=3, keep=True, quoins=True)
    add_ruin_wall(m, -17.24, -5.4, -6.06, -5.4, 6.0, 24.2, 2.1, 2, mats,
                  lod=lod, seed=5, keep=True, quoins=False)
    add_ruin_wall(m, -17.24, +6.7, -6.06, +6.7, 6.0, 22.0, 2.1, 2, mats,
                  lod=lod, seed=7, keep=True, quoins=False)
    # Donjon interior rubble base
    m.block(-11.6, +0.6, BASE, 11.2, 10.0, -BASE + 2.4, mats["rubble"])
    if lod == 0:
        m.block(-12.0, -1.0, 1.6, 7.0, 5.4, 2.6, mats["rubble_hi"], top=(5.0, 4.0))
        m.block(-9.0, 3.2, 1.6, 4.2, 3.6, 1.7, mats["rubble"], top=(3.0, 2.6))
    _donjon_detail(m, mats, lod)

    # --- 2. North Ducal Palace Wing Ruin (x = -10.8..+18.3, y = +4.4..+19.8) ---
    add_ruin_wall(m, -11.4, +19.5, +18.9, +19.5, 5.8, 14.5, 1.8, 5, mats,
                  lod=lod, seed=11, quoins=True)
    add_ruin_wall(m, -9.59, +4.7, +12.8, +4.7, 5.2, 11.8, 1.6, 4, mats,
                  lod=lod, seed=13)
    add_ruin_wall(m, -10.5, +3.9, -10.5, +18.59, 5.8, 15.2, 1.8, 2, mats,
                  lod=lod, seed=15, quoins=False)
    add_ruin_wall(m, +18.0, +4.7, +18.0, +18.59, 5.8, 13.8, 1.8, 2, mats,
                  lod=lod, seed=17, quoins=False)
    _palace_buttresses(m, mats, lod, (-7.0, 0.0, 7.0, 14.0), 20.15, +1)
    # Collapsed vault rubble floor inside roofless north wing
    m.block(+3.8, +12.1, BASE, 27.0, 13.5, -BASE + 1.8, mats["rubble"])
    if lod < 2:
        m.block(-1.5, +12.5, 1.6, 11.0, 8.0, 2.4, mats["rubble"], top=(4.5, 3.2))
        m.block(+10.5, +11.2, 1.6, 9.5, 7.2, 2.1, mats["rubble"], top=(3.8, 2.8))
    if lod == 0:
        # Interior broken cross-wall stubs and a charred fallen beam
        m.block(+3.5, +12.1, 1.5, 1.1, 12.6, 6.2, mats["brick"])
        m.block(+9.2, +12.6, 1.8, 0.5, 0.5, 7.4, mats["brick_dark"])
        m.block(-4.0, +15.8, 1.8, 6.0, 0.46, 0.42, mats["ruin_top"],
                top=(4.0, 0.32))

    # --- 3. South Ducal Palace Wing Ruin (x = -9.4..+18.4, y = -19.8..-3.1) ---
    add_ruin_wall(m, -10.1, -19.5, +19.0, -19.5, 5.8, 13.5, 1.8, 5, mats,
                  lod=lod, seed=19, quoins=True)
    add_ruin_wall(m, -8.29, -3.4, +12.8, -3.4, 5.2, 11.2, 1.6, 4, mats,
                  lod=lod, seed=21)
    add_ruin_wall(m, -9.2, -18.59, -9.2, -2.6, 5.8, 14.8, 1.8, 2, mats,
                  lod=lod, seed=23, quoins=False)
    add_ruin_wall(m, +18.1, -18.59, +18.1, -3.4, 5.8, 12.8, 1.8, 2, mats,
                  lod=lod, seed=25, quoins=False)
    _palace_buttresses(m, mats, lod, (-6.0, 1.0, 8.0, 14.5), -20.15, -1)
    m.block(+4.5, -11.5, BASE, 25.8, 14.6, -BASE + 1.8, mats["rubble"])
    if lod < 2:
        m.block(+0.5, -12.0, 1.6, 12.0, 8.5, 2.6, mats["rubble"], top=(4.8, 3.5))
        m.block(+11.8, -10.5, 1.6, 8.8, 6.8, 1.9, mats["rubble"], top=(3.5, 2.6))
    if lod == 0:
        m.block(+4.2, -11.5, 1.5, 1.1, 13.6, 5.8, mats["brick"])
        m.block(+10.0, -10.0, 1.8, 0.5, 0.5, 6.8, mats["brick_dark"])
        m.block(-2.0, -15.0, 1.8, 5.0, 0.44, 0.40, mats["ruin_top"],
                top=(3.4, 0.30))

    # --- 4. East Transverse Wall & Inner Courtyard Floor ---
    add_ruin_wall(m, +18.0, -3.4, +18.0, +4.7, 5.5, 10.5, 1.8, 2, mats,
                  lod=lod, seed=29)
    add_ruin_wall(m, +13.0, -3.4, +13.0, +4.7, 4.5, 8.5, 1.4, 1, mats,
                  lod=lod, seed=31)
    # Grass/earth courtyard floor inside inner court
    m.block(+4.0, +0.6, BASE, 18.0, 8.2, -BASE + 0.15, mats["yard"])
    if lod == 0:
        # mossy patches and scattered fallen blocks on the courtyard
        for k, (mx, my, mw, ml) in enumerate(((8.0, 1.5, 3.2, 2.4),
                                              (12.5, -1.6, 2.6, 2.0),
                                              (15.6, 2.4, 2.0, 1.7))):
            m.block(mx, my, 0.16, mw, ml, 0.07, mats["moss"])
        for k in range(6):
            m.block(6.2 + (k % 3) * 3.3, -2.0 + (k // 3) * 3.4, 0.2,
                    0.7 + 0.12 * (k % 2), 0.55, 0.4, mats["fieldstone_hi"],
                    top=(0.8, 0.8))

    # --- 5. Masonry articulation -----------------------------------------
    if lod < 2:
        # Broken stepped brick gables on the four palace end walls.
        _stepped_gable(m, 17.0, 18.9, 4.7, 19.5, 13.6, mats,
                       steps=5 if lod == 0 else 3, rise=4.4, z_brick=13.8)
        _stepped_gable(m, -11.4, -9.6, 4.7, 19.5, 14.8, mats,
                       steps=5 if lod == 0 else 3, rise=3.9, z_brick=15.2)
        _stepped_gable(m, 17.1, 19.0, -19.5, -3.4, 12.6, mats,
                       steps=5 if lod == 0 else 3, rise=4.0, z_brick=12.8)
        _stepped_gable(m, -10.1, -8.3, -19.5, -3.4, 14.6, mats,
                       steps=5 if lod == 0 else 3, rise=3.8, z_brick=14.8)
        # Broken stone corbels / rotted joist ledges inside the unroofed halls.
        _joist_ledges(m, -8.0, 16.5, 18.6, 6.35, mats, n=9, inward=-1)
        _joist_ledges(m, -8.0, 16.5, 5.5, 5.75, mats, n=9, inward=1)
        _joist_ledges(m, -7.0, 17.0, -18.6, 6.35, mats, n=9, inward=1)
        _joist_ledges(m, -7.0, 17.0, -4.2, 5.75, mats, n=9, inward=-1)
        if lod == 0:
            _joist_ledges(m, -17.4, -5.6, 6.0, 6.55, mats, n=4, inward=-1)
            _joist_ledges(m, -17.4, -5.6, -4.8, 6.55, mats, n=4, inward=1)
        # Weathered cobbled courtyard and shoreline masonry steps.
        _cobble_steps(m, 5.0, 17.2, 4.2, 0.10, mats, steps=3)
        _cobble_steps(m, 5.0, 17.2, -3.2, 0.10, mats, steps=3)
        _cobble_steps(m, 16.4, 17.9, 2.0, 0.10, mats, steps=4)
        if lod == 0:
            for k in range(4):
                m.block(12.6, 4.7 - k * 0.42, 0.20 + k * 0.30,
                        2.4, 0.46, 0.30, mats["cobble"])
            for k in range(5):
                m.block(17.65, -2.6 + k * 1.55, 0.0, 0.55, 1.5, 0.55,
                        mats["step"])


if __name__ == "__main__":
    export("trakai-island-castle", SIZE, build)
