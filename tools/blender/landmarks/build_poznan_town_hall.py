"""Poznan Old Town Hall (Ratusz w Poznaniu / Posener Rathaus)
(spec 0010 R16b, poland-west-1944).

13th-14th c. Gothic core transformed in 1550-60 by Giovanni Battista di Quadro
into one of Central Europe's finest Italian Renaissance civic buildings, at the
heart of Stary Rynek in Poznan (Posen):
  - Main rectangular Renaissance masonry hall (31 x 18 m) in warm cream-sandstone
    ashlar with classical pilasters, hidden inner roof, and a tall sculpted
    Renaissance attic parapet with Mannerist scroll comb cresting.
  - Iconic three-tier arcaded Italian Renaissance East Loggia frontispiece
    (+X, facing Stary Rynek): five broad arches on ground and first floors, ten
    paired arches on the second floor framed in muted sage-green stone trim,
    an ornamented frescoed attic with the central astronomical clock, two
    flanking octagonal corner turrets with patinated green-copper domes (30 m),
    and the central rectangular goat-belfry turret with green-copper lantern
    (33.8 m).
  - Iconic 61 m Central Clock Tower (offset slightly N of centre per OSM):
    exposed Gothic red-brick lower shaft with tall blind arches and stone
    balustrade (29 m), cream-stone classical clock stage with four gilded clock
    faces (37 m), lower octagonal arched lantern (45 m), upper open colonnaded
    lantern with patinated green-copper cupola (56 m), and slender copper spire
    with gilded finial reaching 61.0 m (1782-84 classical tower crown).

Mid-1944 state: intact (in Jan-Feb 1945 during the Battle of Poznan / Festung
Posen, the tower collapsed and the upper storeys burned; reconstructed
post-war to the historic 1550-60 / 1784 silhouette). Plain architectural
exterior only (no occupation flags, banners or insignia).

OSM anchor: way/30611684 in pinned wielkopolskie-261201.osm.pbf; oriented
envelope 36.740 x 21.220 m, +X bearing 91.4723 deg (East toward the iconic
three-tier Renaissance loggia facade).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 67.91 m MSL,
urban DSM span 65.83..69.01 m). -10.0 m stone footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (36.740, 21.220)
BASE = -10.0


def make_materials():
    return {
        # Warm cream-limestone ashlar (off-white linear RGB to prevent noon glare in Godot)
        "stone": material("PoznanRatuszStone", (0.46, 0.42, 0.35), 0.88),
        "stone_lt": material("PoznanRatuszTrim", (0.50, 0.46, 0.39), 0.86),
        # Muted sage-green Renaissance loggia pilasters & spandrel friezes (poznan_cc0.jpg)
        "sage": material("PoznanRatuszLoggiaSage", (0.22, 0.31, 0.25), 0.86),
        # Warm muted terracotta/ochre attic fresco band
        "fresco": material("PoznanRatuszAtticFresco", (0.42, 0.30, 0.21), 0.88),
        # Exposed Gothic red-brick lower tower stage (prominent in poznan_cc0.jpg!)
        "brick": material("PoznanRatuszTowerBrick", (0.24, 0.085, 0.052), 0.90),
        "brick_dk": material("PoznanRatuszTowerBrickDk", (0.15, 0.055, 0.035), 0.92),
        # Patinated verdigris green-copper tower helmet & turret cupolas
        "copper": material("PoznanRatuszCopper", (0.095, 0.28, 0.21), 0.46, metallic=0.38),
        "tile": material("PoznanRatuszInnerRoof", (0.30, 0.10, 0.052), 0.85),
        "gold": material("PoznanRatuszGold", (0.76, 0.57, 0.15), 0.25, metallic=0.86),
        "dark": material("PoznanRatuszLoggiaShadow", (0.024, 0.026, 0.032), 0.76),
    }


def add_gable_prism_x(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)],
            [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)], mat)


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    m.block((xa + xb) / 2, (ya + yb) / 2, za, xb - xa, yb - ya,
            zb - za, mat)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _taper(m, cx, cy, z0, z1, r0, r1, segs, mat):
    lo = [(cx + r0 * math.cos(math.tau * i / segs),
           cy + r0 * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r1 * math.cos(math.tau * i / segs),
           cy + r1 * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _column(m, cx, cy, z0, z1, r, stone, trim, flute, lod):
    """A tapered classical column: plinth, torus base, fluted shaft, capital."""
    if lod == 2:
        _box(m, cx - r * 1.3, cx + r * 1.3, cy - r * 1.3, cy + r * 1.3,
             z0, z1, stone)
        return
    segs = 12 if lod == 0 else 8
    _box(m, cx - r * 1.45, cx + r * 1.45, cy - r * 1.45, cy + r * 1.45,
         z0, z0 + .18, trim)
    _taper(m, cx, cy, z0 + .18, z0 + .34, r * 1.25, r * 1.04, segs, trim)
    _taper(m, cx, cy, z0 + .34, z0 + .50, r * 1.04, r * .97, segs, trim)
    _taper(m, cx, cy, z0 + .50, z1 - .55, r * .97, r * .84, segs, stone)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            m.block(cx + math.cos(a) * r * .92,
                    cy + math.sin(a) * r * .92, z0 + .62,
                    .065, .065, z1 - z0 - 1.32, flute)
    _taper(m, cx, cy, z1 - .55, z1 - .32, r * .90, r * 1.18, segs, trim)
    _box(m, cx - r * 1.32, cx + r * 1.32, cy - r * 1.32, cy + r * 1.32,
         z1 - .32, z1, trim)
    if lod == 0:
        for sy in (-1, 1):
            m.block(cx, cy + sy * r * 1.02, z1 - .52,
                    r * 1.15, .18, r * .45, stone)


def _pinnacle(m, x, y, z0, h, stone, trim, gold, lod):
    """A comb pinnacle with a moulded base, shaft, cornice and finial."""
    m.block(x, y, z0, .95, .95, .28, stone)
    m.block(x, y, z0 + .28, .66, .66, h * .52, trim)
    m.block(x, y, z0 + .28 + h * .52, .84, .84, .15, stone)
    lo = [(x + .38 * math.cos(math.tau * i / 8),
           y + .38 * math.sin(math.tau * i / 8),
           z0 + .43 + h * .52) for i in range(8)]
    hi = [(x + .05 * math.cos(math.tau * i / 8),
           y + .05 * math.sin(math.tau * i / 8), z0 + h) for i in range(8)]
    m.prism(lo, hi, trim)
    if lod == 0:
        m.block(x, y, z0 + h, .13, .13, .24, gold)


def _baluster(m, x, y, z, stone, trim):
    m.block(x, y, z, .22, .22, .08, stone)
    _taper(m, x, y, z + .08, z + .30, .07, .11, 6, trim)
    m.block(x, y, z + .30, .26, .26, .07, stone)


def _arcade_tier(m, z0, z1, bays, y0, y1, pier_w, x_face, x_back,
                 stone, trim, sage, dark, flute, fresco, lod, *, paired=False):
    """One loggia tier: piers/columns, arched openings and a curved spandrel."""
    pitch = (y1 - y0) / bays
    crown = z1 - .52
    clear = pitch - pier_w
    r = max(clear / 2.0, .18)
    spring = crown - r
    # deep dark portico back wall
    m.block((x_back + x_face - 1.05) / 2, (y0 + y1) / 2, z0,
            x_face - 1.05 - x_back, y1 - y0, z1 - z0, dark)
    # piers and their sculpted columns
    for i in range(bays + 1):
        yp = y0 + i * pitch
        m.block(17.95, yp, z0, .78, pier_w, crown - z0,
                sage if paired else stone)
        _column(m, x_face - .16, yp, z0 + .04, crown - .06,
                .23 if not paired else .17, stone, trim,
                flute if not paired else sage, lod)
        if lod == 0:
            m.block(18.26, yp, spring - .30, .26, pier_w * 1.35, .22, trim)
    # curved haunch fill above each opening, leaving a real arched void
    segs = 8
    for i in range(bays):
        yc = y0 + (i + .5) * pitch
        dy = clear / segs
        for k in range(segs):
            ym = yc - r + dy * (k + .5)
            d = min(abs(ym - yc), r * .999)
            zb = spring + math.sqrt(max(0.0, r * r - d * d))
            if crown - zb > .02:
                m.block(17.95, ym, zb, .78, dy + .015, crown - zb,
                        trim if k in (0, segs - 1) else stone)
        # projecting archivolt following the intrados
        if lod < 2:
            for k in range(segs):
                a0 = math.pi * k / segs
                a1 = math.pi * (k + 1) / segs
                p0 = (x_face, yc + r * math.cos(a0),
                      spring + r * math.sin(a0))
                p1 = (x_face, yc + r * math.cos(a1),
                      spring + r * math.sin(a1))
                m.beam(p0, p1, .14, trim, depth=.30, sides=4)
            m.block(x_face, yc, crown - .16, .22, .42, .34, trim)
        # spandrel medallion between the arches
        if lod == 0 and crown + .35 < z1:
            m.beam((x_face - .03, yc, crown + .34),
                   (x_face + .03, yc, crown + .34), .46, fresco,
                   sides=12)
    # solid band above the crowns, up to the tier cornice
    m.block(17.95, (y0 + y1) / 2, crown, .78, y1 - y0, z1 - crown,
            sage if paired else stone)



def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    stone_lt = mats["stone_lt"]
    sage = mats["sage"]
    fresco = mats["fresco"]
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    copper = mats["copper"]
    tile = mats["tile"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main Renaissance Hall Block (x=-17.4..+13.3, y=-9.1..+9.2) ---
    m.block(-2.05, 0.05, BASE, 30.7, 18.3, -BASE + 16.5, stone)
    # Recessed hidden red-tile roof inside the Renaissance attic parapet
    add_gable_prism_x(m, -17.0, 13.0, 0.05, 16.5, 16.8, 3.6, tile)
    # Sculpted Renaissance attic parapet around north, south & west sides (16.5..20.2 m)
    m.block(-2.05, 9.0, 16.5, 30.8, 0.85, 3.6, stone_lt)
    m.block(-2.05, -8.9, 16.5, 30.8, 0.85, 3.6, stone_lt)
    m.block(-17.15, 0.05, 16.5, 0.90, 18.4, 4.0, stone_lt)
    # Horizontal moulded cornice belts around main hall
    for zc in (5.2, 10.4, 16.2):
        m.block(-2.05, 0.05, zc, 31.1, 18.7, 0.45, stone_lt)
    # Projecting classical masonry buttress bays along North & South flanks (exact OSM ring!)
    for bx, by, bw, bd in (
        (-4.7, -9.55, 3.3, 1.1), (2.8, -9.75, 3.4, 1.4),
        (-3.7, 9.85, 2.8, 1.4), (2.5, 9.85, 3.3, 1.4),
        (-17.25, 8.55, 2.2, 2.5),
    ):
        m.block(bx, by, BASE, bw, bd, -BASE + 17.5, stone)
        m.block(bx, by, 17.5, bw + 0.25, bd + 0.25, 1.2, stone_lt, top=(bw * 0.5, bd * 0.5))
    # Classical side & rear windows + small Renaissance comb pinnacles
    if lod < 2:
        for wx in (-14.2, -10.5, -6.8, -0.5, 6.2, 9.8):
            for sy in (-9.22, 9.28):
                m.block(wx, sy, 2.2, 1.5, 0.28, 2.5, dark)
                m.block(wx, sy, 6.8, 1.6, 0.28, 2.8, dark)
                m.block(wx, sy, 11.8, 1.6, 0.28, 2.8, dark)
        for wy in (-6.0, -2.0, 2.0, 6.0):
            m.block(-17.48, wy, 6.8, 0.28, 1.6, 2.8, dark)
            m.block(-17.48, wy, 11.8, 0.28, 1.6, 2.8, dark)
        # Side attic crenellation pinnacles with moulded finials
        for px in range(-15, 13, 4):
            _pinnacle(m, px, 8.85, 20.1, 1.9, stone_lt, stone_lt,
                      gold, lod)
            _pinnacle(m, px, -8.75, 20.1, 1.9, stone_lt, stone_lt,
                      gold, lod)

    # --- 2. Iconic 3-Tier Renaissance East Loggia Frontispiece (x=+13.0..+18.35, y=-10.6..+10.6) ---
    # Solid lower foundation plinth (BASE..+0.8 m) and rear solid core (x=+13.0..+16.2)
    m.block(15.65, 0.0, BASE, 5.35, 21.2, -BASE + 0.8, stone)
    m.block(14.55, 0.0, 0.8, 3.2, 21.2, 14.2, stone)
    # Corner solid ashlar/frescoed piers framing the 3-tier loggia (y=-10.6..-8.0 & +8.0..+10.6)
    for cy_p in (-9.3, 9.3):
        m.block(16.85, cy_p, 0.8, 3.0, 2.6, 14.2, stone)
        m.block(18.32, cy_p, 1.4, 0.24, 2.1, 13.0, sage)
        m.block(18.40, cy_p, 2.2, 0.16, 1.4, 3.0, fresco)
        m.block(18.40, cy_p, 6.4, 0.16, 1.4, 3.2, fresco)
        m.block(18.40, cy_p, 11.2, 0.16, 1.4, 2.8, fresco)
    # Three horizontal loggia entablature friezes (muted sage-green + cream cornice)
    for zf, hf in ((5.0, 0.75), (10.0, 0.85), (14.4, 0.95)):
        m.block(17.1, 0.0, zf, 2.75, 21.5, hf, sage)
        m.block(17.1, 0.0, zf + hf - 0.15, 2.95, 21.7, 0.32, stone_lt)
        if lod == 0:
            for i in range(15):
                dy = -10.2 + i * (20.4 / 14.0)
                m.block(18.25, dy, zf + hf - 0.32, 0.20, 0.42, 0.24,
                        stone_lt)
    # Three real arcaded tiers: 5 + 5 broad bays and 10 paired bays, each a
    # vaulted portico bay with a dark 1 m deep back wall, fluted columns,
    # capitals, arched archivolts, spandrel medallions and a curved haunch.
    if lod < 2:
        _arcade_tier(m, 0.8, 5.0, 5, -8.2, 8.2, .62, 18.30, 16.10,
                     stone, stone_lt, sage, dark, sage, fresco, lod)
        _arcade_tier(m, 5.75, 10.0, 5, -8.2, 8.2, .56, 18.30, 16.10,
                     stone, stone_lt, sage, dark, sage, fresco, lod)
        _arcade_tier(m, 10.85, 14.4, 10, -8.2, 8.2, .36, 18.30, 16.10,
                     stone, stone_lt, sage, dark, sage, fresco, lod,
                     paired=True)
    else:
        m.block(17.95, 0.0, 0.8, 0.78, 16.4, 13.6, stone)
        for i in (-7.8, -2.6, 2.6, 7.8):
            m.block(17.95, i, 0.8, 0.8, 0.65, 13.7, stone_lt)

    # Tall richly ornamented East Attic Wall (15.0..21.2 m) with fresco band & comb cresting
    m.block(16.6, 0.0, 15.0, 3.6, 21.2, 6.2, stone)
    # Gilded gallery railing + warm fresco band across the attic face
    m.block(18.38, 0.0, 15.2, 0.25, 16.0, 0.65, gold)
    m.block(18.36, 0.0, 16.2, 0.24, 15.6, 4.0, fresco)
    m.block(16.6, 0.0, 20.8, 3.85, 21.5, 0.60, stone_lt)
    # Mannerist comb parapet cresting (21.4..23.0 m) with sculpted finials
    if lod < 2:
        for i in range(13):
            cy_c = -7.6 + i * (15.2 / 12.0)
            if abs(cy_c) < 1.9:
                continue  # space for central clock & goat-belfry turret
            _pinnacle(m, 18.1, cy_c, 21.4, 1.75, stone_lt, stone_lt,
                      gold, lod)
        # continuous dentil course under the attic cornice
        if lod == 0:
            for i in range(26):
                dy = -9.6 + i * (19.2 / 25.0)
                m.block(18.25, dy, 20.46, 0.20, 0.30, 0.20, stone_lt)
    # West and side Gothic gables above the hall parapet
    if lod < 2:
        add_gable_prism_x(m, -17.55, -17.05, 0.05, 20.4, 11.0, 3.1,
                          stone_lt)
        for gy in (8.95, -8.85):
            m.prism([(-11.8, gy - .35, 20.4), (-2.4, gy - .35, 20.4),
                     (-7.1, gy - .35, 22.6)],
                    [(-11.8, gy + .35, 20.4), (-2.4, gy + .35, 20.4),
                     (-7.1, gy + .35, 22.6)], stone_lt)
        for gx, gy, rise in ((-11.0, 8.95, 22.0), (-3.2, 8.95, 22.0),
                             (-11.0, -8.85, 22.0), (-3.2, -8.85, 22.0),
                             (-16.85, 0.05, 23.0)):
            _pinnacle(m, gx, gy, rise - .9, 1.5, stone_lt, stone_lt,
                      gold, lod)
    # Central black-and-gold astronomical clock & royal shield on the east attic
    m.block(18.42, 0.0, 18.6, 0.38, 2.7, 2.7, dark)
    m.block(18.55, 0.0, 19.2, 0.22, 1.5, 1.5, gold)
    m.block(18.45, 0.0, 16.6, 0.35, 1.8, 1.8, gold)

    # --- 3. Three Iconic East Facade Turrets (poznan_cc0.jpg & poznan_1929.jpg) ---
    n_tur = (10, 8, 6)[lod]
    # Two flanking octagonal corner turrets (SE & NE: x=16.5, y=±9.4)
    for ty_c in (-9.4, 9.4):
        section(m, 16.5, ty_c, [(14.8, 2.15), (26.6, 2.05)], stone, n_tur)
        section(m, 16.5, ty_c, [(20.5, 2.30), (21.2, 2.30)], stone_lt, n_tur)
        section(m, 16.5, ty_c, [(26.4, 2.30), (27.0, 2.30)], stone_lt, n_tur)
        # Patinated green-copper bell dome (27.0..30.0 m) + gilded finial
        section(m, 16.5, ty_c, [
            (27.0, 2.20), (28.0, 2.15), (29.2, 1.55), (29.9, 0.45),
        ], copper, n_tur)
        m.beam((16.5, ty_c, 29.8), (16.5, ty_c, 31.0), 0.12, gold, sides=4, end_width=0.04)
    # Central rectangular goat-belfry turret (x=16.8, y=0.0, rising to 33.8 m)
    m.block(16.8, 0.0, 21.0, 3.4, 3.6, 7.6, stone)
    m.block(16.8, 0.0, 28.4, 3.8, 4.0, 0.65, stone_lt)
    if lod < 2:
        m.block(18.55, 0.0, 24.4, 0.25, 1.4, 2.6, dark)
    m.block(16.8, 0.0, 29.0, 3.5, 3.7, 1.8, copper, top=(1.6, 1.6))
    section(m, 16.8, 0.0, [(30.8, 0.95), (32.4, 0.90)], dark, 8)
    section(m, 16.8, 0.0, [(32.3, 1.15), (33.5, 0.14)], copper, 8)
    m.beam((16.8, 0.0, 33.4), (16.8, 0.0, 34.8), 0.10, gold, sides=4, end_width=0.03)

    # --- 4. Iconic 61 m Central Clock Tower (OSM way/245877510..245877504: centre (-4.25, +3.7)) ---
    tx, ty = -4.25, 3.70
    # Stage 1: Exposed Gothic red-brick square shaft rising through the hall to 28.6 m
    m.block(tx, ty, BASE, 9.2, 9.2, -BASE + 28.6, brick)
    if lod < 2:
        # Three tall recessed Gothic blind-arch niches per face (clearly visible in poznan_cc0.jpg!)
        for s in (-2.5, 0.0, 2.5):
            m.block(tx + 4.65, ty + s, 18.0, 0.26, 1.45, 9.0, brick_dk)
            m.block(tx - 4.65, ty + s, 18.0, 0.26, 1.45, 9.0, brick_dk)
            m.block(tx + s, ty + 4.65, 18.0, 1.45, 0.26, 9.0, brick_dk)
            m.block(tx + s, ty - 4.65, 18.0, 1.45, 0.26, 9.0, brick_dk)
    # Projecting cream-stone classical gallery cornice & balustrade (28.4..29.9 m)
    m.block(tx, ty, 28.4, 10.2, 10.2, 1.5, stone_lt)
    if lod < 2:
        for side in range(4):
            for i in range(7):
                t = -4.55 + i * (9.1 / 6.0)
                if side == 0:
                    bx, by = tx + 4.95, ty + t
                elif side == 1:
                    bx, by = tx - 4.95, ty + t
                elif side == 2:
                    bx, by = tx + t, ty + 4.95
                else:
                    bx, by = tx + t, ty - 4.95
                _baluster(m, bx, by, 29.9, stone_lt, stone_lt)
        for dx, dy, w, l in ((0, 5.05, 10.4, .24), (0, -5.05, 10.4, .24),
                             (5.05, 0, .24, 10.4), (-5.05, 0, .24, 10.4)):
            m.block(tx + dx, ty + dy, 30.27, w, l, .15, stone_lt)

    # Stage 2: Cream-limestone classical clock stage (29.8..37.4 m, 7.6 x 7.6 m)
    m.block(tx, ty, 29.8, 7.6, 7.6, 7.6, stone)
    if lod < 2:
        for px in (-3.62, 3.62):
            for py in (-3.62, 3.62):
                m.block(tx + px, ty + py, 30.0, .36, .36, 7.0, stone_lt)
                m.block(tx + px, ty + py, 36.7, .55, .55, .35, stone_lt)
    m.block(tx, ty, 37.1, 8.5, 8.5, 0.85, stone_lt)
    if lod == 0:
        # dentil course under the main cornice
        for face in range(4):
            for i in range(11):
                t = -3.7 + i * (7.4 / 10.0)
                if face < 2:
                    bx, by = tx + t, ty + (4.02 if face == 0 else -4.02)
                    w, l = .34, .20
                else:
                    bx, by = tx + (4.02 if face == 2 else -4.02), ty + t
                    w, l = .20, .34
                m.block(bx, by, 36.82, w, l, .22, stone_lt)
    # Four prominent black-and-gold clock dials on all four faces (poznan_cc0.jpg & poznan_1929.jpg!)
    for dx, dy, cw, cd in ((3.85, 0, 0.28, 3.2), (-3.85, 0, 0.28, 3.2),
                           (0, 3.85, 3.2, 0.28), (0, -3.85, 3.2, 0.28)):
        m.block(tx + dx, ty + dy, 32.0, cw, cd, 3.2, dark)
        m.block(tx + dx * 1.02, ty + dy * 1.02, 32.8, max(0.22, cw * 0.55), max(0.22, cd * 0.55), 1.6, gold)

    # Stage 3: Octagonal classical lower belfry lantern (37.8..46.8 m)
    n_t = (12, 8, 6)[lod]
    # Tapered green-copper collar below the octagon
    section(m, tx, ty, [(37.8, 4.35), (39.6, 3.25)], copper, n_t)
    # Octagonal cream-stone belfry drum with dark arched openings (39.5..45.2 m)
    section(m, tx, ty, [(39.5, 3.20), (45.2, 3.10)], stone, n_t)
    if lod < 2:
        for dx, dy, bw, bd in ((3.05, 0, 0.28, 1.5), (-3.05, 0, 0.28, 1.5),
                               (0, 3.05, 1.5, 0.28), (0, -3.05, 1.5, 0.28)):
            m.block(tx + dx, ty + dy, 40.6, bw, bd, 3.5, dark)
        # engaged columns between the belfry openings, with capitals
        for i in range(8):
            ang = math.tau * i / 8.0 + math.tau / 16.0
            _column(m, tx + math.cos(ang) * 3.02,
                    ty + math.sin(ang) * 3.02, 39.8, 44.9, .15,
                    stone_lt, stone_lt, sage, lod)
        # keystone and impost blocks over the cardinal openings
        for ang in (0.0, .5 * math.pi, math.pi, 1.5 * math.pi):
            kx = tx + math.cos(ang) * 3.18
            ky = ty + math.sin(ang) * 3.18
            m.block(kx, ky, 44.0, .40, .40, .45, stone_lt)
            for da in (-.34, .34):
                aa = ang + da
                m.block(tx + math.cos(aa) * 3.16,
                        ty + math.sin(aa) * 3.16, 40.4, .34, .34, .28,
                        stone_lt)
    # Overhanging classical cornice + green-copper bell roof (45.0..48.2 m)
    section(m, tx, ty, [(45.0, 3.55), (45.7, 3.55)], stone_lt, n_t)
    section(m, tx, ty, [(45.7, 3.45), (47.2, 2.55), (48.2, 1.85)], copper, n_t)

    # Stage 4: Upper slender open colonnaded cupola lantern (48.2..55.8 m)
    section(m, tx, ty, [(48.2, 1.45), (53.2, 1.40)], dark, n_t)
    if lod < 2:
        for i in range(8):
            ang = i * math.tau / 8.0
            px = tx + math.cos(ang) * 1.75
            py = ty + math.sin(ang) * 1.75
            m.beam((px, py, 48.2), (px, py, 53.3), 0.26, stone_lt, sides=4)
            m.block(px, py, 48.2, .40, .40, .22, stone_lt)
            m.block(px, py, 53.05, .44, .44, .26, stone_lt)
        for i in range(8):
            a0 = math.tau * i / 8.0
            a1 = math.tau * (i + 1) / 8.0
            m.beam((tx + math.cos(a0) * 1.75, ty + math.sin(a0) * 1.75, 53.25),
                   (tx + math.cos(a1) * 1.75, ty + math.sin(a1) * 1.75, 53.25),
                   .18, stone_lt, depth=.22, sides=4)
    # Green-copper cupola cap (53.2..55.8 m) + slender needle spire & gilded finial to 61.0 m!
    section(m, tx, ty, [
        (53.2, 2.15), (54.4, 2.05), (55.6, 1.15), (56.4, 0.72), (59.2, 0.16),
    ], copper, n_t)
    m.beam((tx, ty, 59.0), (tx, ty, 61.0), 0.15, gold, sides=4, end_width=0.05)
    # Gilded orb & stylized eagle crest silhouette at top of the 61 m spire
    section(m, tx, ty, [(59.5, 0.34), (59.9, 0.48), (60.3, 0.34)], gold, 6)
    m.block(tx, ty, 60.4, 0.18, 1.15, 0.55, gold)


if __name__ == "__main__":
    export("poznan-town-hall", SIZE, build)
