"""Semperoper (Königliches Hoftheater), Dresden (spec 0010 R22, germany-central-1944).

Gottfried and Manfred Semper, 1871-1878 (High Neo-Renaissance opera house on
Theaterplatz: curved two-storey exedra facade with central projecting triumphal-arch
portal crowned by Johannes Schilling's bronze Panther Quadriga, flanking carriage
portico wings, raised curved auditorium clerestory, and monumental pedimented
38.5 m flytower).

Mid-1944 state: standing intact (gutted on 13 February 1945; reopened 1985). Styled
in pre-war weathered, soot-patinated Elbe sandstone with dark oxidized copper/zinc
roofs and dark bronze Quadriga. Plain architectural exterior only — no flags, banners
or regime decorations.

OSM anchor: way/242305584 in the pinned Saxony extract (sachsen-261201.osm.pbf),
5,463.8 m2 footprint, oriented envelope 91.157 x 83.516 m with +X bearing
133.5576 deg (+X SE facing Theaterplatz, -X NW rear stage dock, +Y NE toward Elbe,
-Y SW toward Zwinger).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 113.8 m MSL,
local span 10.6 m). Deep -10.0 m masonry footings, no outer apron.

Round 43J (wave 43J, model-only): inside the unchanged 91.157 x 83.516 m envelope,
134 deg heading, origin and -10.0 m footings the exedra gains rusticated arcade
piers, paired Corinthian pilasters, round-headed gallery windows and a balustraded
cornice with attic statues; the Quadriga loggia gains pedestals, a refined bronze
Panther Quadriga and attic figures; the carriage wings gain entrance stairs,
pediments and balustrades; the auditorium clerestory gains framed windows; and the
flytower gains dentils, pediment relief, roof seams and gable acroteria. Sandstone
linear RGB stays <= 0.43 so noon sunlight never clips.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, section

SIZE = (91.157, 83.516)
BASE = -10.0


def make_materials():
    # Darkened, soot-patinated Elbe sandstone (linear RGB <= 0.43).
    return {
        "stone": material("SemperSandstone", (0.285, 0.262, 0.205), 0.91),
        "stone_light": material("SemperDressedStone", (0.375, 0.345, 0.268), 0.88),
        "rustic": material("SemperRustic", (0.205, 0.187, 0.148), 0.94),
        "trim": material("SemperTrim", (0.405, 0.372, 0.288), 0.86),
        "plinth": material("SemperPlinth", (0.135, 0.126, 0.108), 0.96),
        "roof": material("SemperCopperZinc", (0.105, 0.185, 0.152), 0.58, metallic=0.40),
        "roof_hi": material("SemperCopperRidge", (0.145, 0.235, 0.192), 0.54, metallic=0.36),
        "roof_dark": material("SemperRoofDark", (0.072, 0.132, 0.118), 0.56, metallic=0.44),
        "bronze": material("SemperBronze", (0.082, 0.112, 0.090), 0.42, metallic=0.70),
        "bronze_hi": material("SemperBronzeLight", (0.120, 0.150, 0.115), 0.40, metallic=0.66),
        "dark": material("SemperWindow", (0.040, 0.040, 0.048), 0.84),
        "soot": material("SemperSoot", (0.085, 0.078, 0.070), 0.95),
    }


def add_curved_segment_wall(m, cx, cy, r_in, r_out, a0, a1, z0, z1, mat, n_seg):
    for i in range(n_seg):
        ta = a0 + (a1 - a0) * (i / n_seg)
        tb = a0 + (a1 - a0) * ((i + 1) / n_seg)
        ca, sa = math.cos(ta), math.sin(ta)
        cb, sb = math.cos(tb), math.sin(tb)
        lo = [
            (cx + r_in * ca, cy + r_in * sa, z0),
            (cx + r_out * ca, cy + r_out * sa, z0),
            (cx + r_out * cb, cy + r_out * sb, z0),
            (cx + r_in * cb, cy + r_in * sb, z0),
        ]
        hi = [(p[0], p[1], z1) for p in lo]
        m.prism(lo, hi, mat)


def add_oriented_block(m, cx, cy, z0, w, d, h, mat, tx, ty, nx, ny, *, top=None):
    """Box on a wall plane: w along tangent t, d along normal n, h up."""
    tw, td = top or (1.0, 1.0)

    def ring(z, ww, dd):
        return [
            (cx + tx * dx * ww * 0.5 + nx * dy * dd * 0.5,
             cy + ty * dx * ww * 0.5 + ny * dy * dd * 0.5, z)
            for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]

    m.prism(ring(z0, w, d), ring(z0 + h, w * tw, d * td), mat)


def add_pilaster(m, x, y, z0, h, w, d, shaft, trim, *, tx=1.0, ty=0.0, nx=0.0, ny=1.0):
    add_oriented_block(m, x, y, z0, w * 1.24, d * 1.24, 0.34, trim, tx, ty, nx, ny)
    add_oriented_block(m, x, y, z0 + 0.34, w, d, h - 0.62, shaft, tx, ty, nx, ny)
    add_oriented_block(m, x, y, z0 + h - 0.28, w * 1.34, d * 1.34, 0.28, trim, tx, ty, nx, ny)


def add_attic_figure(m, x, y, z, h, mat, lod):
    """Simplified standing bronze/stone attic figure (no scan, no texture)."""
    m.block(x, y, z, h * 0.30, h * 0.30, h * 0.10, mat)
    section(m, x, y, [(z + h * 0.10, h * 0.105),
                      (z + h * 0.42, h * 0.115),
                      (z + h * 0.62, h * 0.075)], mat, (8, 6, 4)[lod])
    m.block(x, y, z + h * 0.62, h * 0.12, h * 0.12, h * 0.16, mat)
    if lod == 0:
        m.block(x, y, z + h * 0.78, h * 0.075, h * 0.075, h * 0.075, mat)


def add_arch_window(m, mats, wx, wy, tx, ty, nx, ny, z0, w, h, lod, *, depth=0.28,
                    detail=True):
    """Round-headed window void with a stone arch ring on a flat wall face."""
    stone = mats["stone_light"]
    dark = mats["dark"]
    hw = w * 0.5
    z_spring = z0 + h - hw
    # Rectangular lower light, oriented along the wall tangent/normal.
    lo = [
        (wx - tx * hw - nx * depth * 0.5, wy - ty * hw - ny * depth * 0.5, z0),
        (wx + tx * hw - nx * depth * 0.5, wy + ty * hw - ny * depth * 0.5, z0),
        (wx + tx * hw + nx * depth * 0.5, wy + ty * hw + ny * depth * 0.5, z0),
        (wx - tx * hw + nx * depth * 0.5, wy - ty * hw + ny * depth * 0.5, z0),
    ]
    m.prism(lo, [(x, y, z_spring) for x, y, _ in lo], dark)
    # Semicircular upper light as an arch prism.
    n = (9, 7, 5)[lod]
    arc = []
    for k in range(n + 1):
        a = math.pi * k / n
        c = hw * math.cos(a)
        arc.append((wx + tx * c, wy + ty * c, z_spring + hw * math.sin(a)))
    front = [(x + nx * depth * 0.5, y + ny * depth * 0.5, z) for x, y, z in arc]
    back = [(x - nx * depth * 0.5, y - ny * depth * 0.5, z) for x, y, z in arc]
    m.prism(front, back, dark)
    if lod == 0 and detail:
        # Voussoir ring in dressed stone, proud of the wall.
        for k in range(n):
            a0 = math.pi * k / n
            a1 = math.pi * (k + 1) / n
            am = 0.5 * (a0 + a1)
            c = hw + 0.14
            bx = wx + tx * c * math.cos(am) + nx * (depth * 0.5 + 0.03)
            by = wy + ty * c * math.cos(am) + ny * (depth * 0.5 + 0.03)
            add_oriented_block(m, bx, by, z_spring + c * math.sin(am) - 0.09,
                               0.34, 0.16, 0.22, stone, tx, ty, nx, ny)
        # Springing imposts.
        for s in (-1, 1):
            bx = wx + tx * s * (hw + 0.10) + nx * (depth * 0.5 + 0.02)
            by = wy + ty * s * (hw + 0.10) + ny * (depth * 0.5 + 0.02)
            add_oriented_block(m, bx, by, z_spring - 0.14, 0.44, 0.22, 0.20,
                               stone, tx, ty, nx, ny)


def add_balustrade_arc(m, cx, cy, r, a0, a1, z0, mat, lod, *, rail=0.16, height=1.15):
    """Continuous curved handrail with a row of turned (boxed) balusters."""
    n_seg = (24, 14, 8)[lod]
    add_curved_segment_wall(m, cx, cy, r - 0.18, r + 0.18, a0, a1, z0, z0 + rail, mat, n_seg)
    add_curved_segment_wall(m, cx, cy, r - 0.22, r + 0.22, a0, a1, z0 + height - rail,
                            z0 + height, mat, n_seg)
    if lod < 2:
        nb = (36, 18, 0)[lod]
        for i in range(nb):
            a = a0 + (a1 - a0) * (i + 0.5) / nb
            bx, by = cx + r * math.cos(a), cy + r * math.sin(a)
            m.block(bx, by, z0 + rail, 0.14, 0.14, height - 2 * rail, mat)


def add_curved_exedra_front(m, mats, lod):
    """Semper's curved two-storey Neo-Renaissance exedra facing Theaterplatz (+X)."""
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    roof_hi = mats["roof_hi"]
    dark = mats["dark"]

    # Center at (cx = +2.5, cy = 0.0), outer radius R = 37.5 m -> reaches x = +40.0 m
    cx, cy = 2.5, 0.0
    r_out = 37.5
    r_in = 16.0
    a_max = math.radians(56.0)
    n_seg = (20, 14, 8)[lod]

    # Deep footing + rusticated ground arcade (z = BASE .. 8.8)
    add_curved_segment_wall(m, cx, cy, r_in, r_out + 0.4, -a_max, a_max, BASE, 1.4, plinth, n_seg)
    add_curved_segment_wall(m, cx, cy, r_in, r_out, -a_max, a_max, 1.4, 8.6, rustic, n_seg)
    # Stringcourse ledge between lower arcade and piano nobile
    add_curved_segment_wall(m, cx, cy, r_in, r_out + 0.55, -a_max, a_max, 8.6, 9.3, trim, n_seg)
    # Upper gallery storey (z = 9.3 .. 17.6)
    add_curved_segment_wall(m, cx, cy, r_in, r_out - 0.15, -a_max, a_max, 9.3, 17.6, stone, n_seg)
    # Heavy classical entablature cornice & balustrade parapet (z = 17.6 .. 20.5)
    add_curved_segment_wall(m, cx, cy, r_in, r_out + 0.75, -a_max, a_max, 17.6, 18.8, trim, n_seg)
    add_balustrade_arc(m, cx, cy, r_out - 0.5, -a_max + 0.015, a_max - 0.015,
                       18.8, trim, lod)
    # Flat/low sloped copper deck behind exedra balustrade
    add_curved_segment_wall(m, cx, cy, r_in, r_out - 1.1, -a_max, a_max, 18.6, 19.2, roof, n_seg)

    # Rhythm of arched ground doorways & tall piano nobile windows + paired columns
    if lod < 2:
        n_bays = 15
        for i in range(n_bays):
            ang = -a_max * 0.90 + (2.0 * a_max * 0.90) * (i / (n_bays - 1))
            if abs(ang) < math.radians(10.5):
                continue  # covered by central triumphal arch portal
            ca, sa = math.cos(ang), math.sin(ang)
            tx, ty = -sa, ca
            # Rusticated pier between bays, with impost band.
            if i < n_bays - 1:
                ang_m = ang + (a_max * 0.90) / (n_bays - 1)
                if abs(ang_m) >= math.radians(10.0):
                    px, py = cx + (r_out + 0.07) * math.cos(ang_m), cy + (r_out + 0.07) * math.sin(ang_m)
                    m.block(px, py, 1.4, 0.55, 0.62, 7.2, rustic)
                    m.block(px, py, 7.4, 0.72, 0.78, 0.34, stone_light)
            # Lower rusticated arched doorway
            wx, wy = cx + (r_out + 0.12) * ca, cy + (r_out + 0.12) * sa
            hw = 1.25
            m.add([
                (wx - tx * hw, wy - ty * hw, 1.8), (wx + tx * hw, wy + ty * hw, 1.8),
                (wx + tx * hw, wy + ty * hw, 7.2), (wx - tx * hw, wy - ty * hw, 7.2),
            ], [(0, 1, 2, 3)], dark)
            # Upper tall arched gallery window
            add_arch_window(m, mats, cx + (r_out - 0.02) * ca, cy + (r_out - 0.02) * sa,
                            tx, ty, ca, sa, 10.4, 2.5, 6.0, lod)
            # Paired giant Corinthian pilasters flank the gallery window
            if lod == 0:
                for s in (-1, 1):
                    pa = ang + s * math.radians(3.6)
                    px, py = cx + (r_out - 0.02) * math.cos(pa), cy + (r_out - 0.02) * math.sin(pa)
                    add_pilaster(m, px, py, 9.3, 8.3, 0.52, 0.34, stone_light, trim,
                                 tx=-math.sin(pa), ty=math.cos(pa),
                                 nx=math.cos(pa), ny=math.sin(pa))
            elif lod == 1:
                px, py = cx + (r_out + 0.10) * math.cos(ang), cy + (r_out + 0.10) * math.sin(ang)
                column(m, px, py, 9.3, 8.2, 0.36, trim, stone, lod, ornate=False)

    if lod == 0:
        # Attic statues standing on the exedra balustrade between the entrance bays.
        for ang in (-math.radians(43), -math.radians(31), math.radians(31), math.radians(43)):
            px = cx + (r_out - 0.5) * math.cos(ang)
            py = cy + (r_out - 0.5) * math.sin(ang)
            add_attic_figure(m, px, py, 19.9, 2.1, stone_light, lod)
        # Roofline seam ribs on the curved copper deck.
        for k in range(9):
            a = -a_max * 0.9 + 1.8 * a_max * 0.9 * k / 8.0
            ox, oy = cx + (r_out - 1.25) * math.cos(a), cy + (r_out - 1.25) * math.sin(a)
            ix, iy = cx + (r_in + 1.0) * math.cos(a), cy + (r_in + 1.0) * math.sin(a)
            m.beam((ox, oy, 19.2), (ix, iy, 19.2), 0.14, roof_hi, sides=4)


def add_triumphal_portal_and_quadriga(m, mats, lod):
    """Central projecting Triumphal-Arch Portal (+X) & bronze Panther Quadriga."""
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    bronze = mats["bronze"]
    bronze_hi = mats["bronze_hi"]
    dark = mats["dark"]

    # Massive projecting rusticated base & portal piers (x = +34.5 .. +45.4, y = -6.0 .. +6.0)
    m.block(40.0, 0.0, BASE, 11.2, 12.2, -BASE + 1.4, plinth)
    m.block(40.0, 0.0, 1.4, 10.8, 11.8, 7.4, rustic)
    m.block(40.2, 0.0, 8.8, 11.4, 12.4, 0.7, trim)
    # Upper triumphal arch pavilion rising above exedra roofline (z = 9.5 .. 24.0)
    m.block(39.8, 0.0, 9.5, 10.4, 11.4, 14.0, stone)
    m.block(39.9, 0.0, 23.5, 11.4, 12.4, 1.2, trim)
    # Recessed lower entrance arch + grand upper triumphal exedra niche facing +X
    m.block(45.35, 0.0, 1.8, 0.45, 4.8, 6.2, dark)
    m.block(45.15, 0.0, 11.0, 0.55, 5.4, 10.6, dark)
    # Paired giant columns flanking the upper triumphal arch + dressed voussoir band
    if lod < 2:
        for sy in (-1, 1):
            for dy in (3.6, 4.9):
                column(m, 45.25, sy * dy, 9.5, 13.8, 0.44, trim, stone_light, lod, ornate=(lod == 0))
                column(m, 45.25, sy * dy, 1.4, 7.4, 0.44, trim, rustic, lod, ornate=False)
    if lod == 0:
        for k in range(9):
            a = math.pi * k / 8.0
            m.block(45.46, 5.0 * math.cos(a), 23.4, 0.20, 0.34, 0.34, stone_light)
        # Attic statues on the portal parapet
        for sy in (-1, 1):
            add_attic_figure(m, 41.0, sy * 4.8, 24.7, 2.2, stone_light, lod)
            add_attic_figure(m, 41.0, sy * 2.9, 24.7, 1.9, stone_light, lod)

    # Stepped sculptural attic & curved pedestal for the Panther Quadriga (z = 24.7 .. 27.6)
    m.block(40.5, 0.0, 24.7, 7.2, 9.2, 1.5, stone)
    m.block(41.2, 0.0, 26.2, 6.0, 7.0, 1.4, trim, top=(4.8, 5.6))

    # Johannes Schilling's Bronze Panther Quadriga (facing +X toward Theaterplatz, z = 27.6 .. 31.6)
    # Chariot + Dionysus & Ariadne standing figures at x = 40.4
    m.block(40.2, 0.0, 27.6, 2.4, 2.2, 1.8, bronze)
    m.block(40.0, -0.45, 29.4, 0.85, 0.75, 2.2, bronze, top=(0.45, 0.40))
    m.block(40.1, +0.45, 29.4, 0.85, 0.75, 2.0, bronze, top=(0.45, 0.40))
    if lod == 0:
        # carved figure heads and raised arms on the chariot group
        for sy in (-1, 1):
            m.block(40.0, sy * 0.45, 31.5, 0.42, 0.34, 0.32, bronze_hi)
            m.block(39.85, sy * 0.78, 30.5, 0.24, 0.22, 0.95, bronze_hi)
    # Four panthers striding forward along +X (x = 41.6 .. 43.8)
    for py in (-1.65, -0.55, +0.55, +1.65):
        m.block(42.5, py, 27.6, 2.2, 0.52, 1.05, bronze)
        # neck, head and fore/aft paws give the cat silhouette
        m.block(43.55, py, 28.35, 0.72, 0.46, 0.62, bronze, top=(0.45, 0.34))
        m.block(43.95, py, 28.62, 0.42, 0.40, 0.40, bronze_hi, top=(0.30, 0.28))
        if lod == 0:
            for px in (42.0, 42.9):
                m.block(px, py - 0.16, 27.6, 0.22, 0.16, 0.55, bronze)
                m.block(px, py + 0.16, 27.6, 0.22, 0.16, 0.55, bronze)
            # arched tail
            m.beam((41.5, py, 28.3), (40.9, py, 29.2), 0.12, bronze_hi, sides=4)


def add_side_wings(m, mats, lod):
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    roof_hi = mats["roof_hi"]
    dark = mats["dark"]

    for sy in (-1, 1):
        # Main projecting side flank pavilions (x = -4 .. +26.5, y = sy * 34.4)
        wy = sy * 34.4
        m.block(11.0, wy, BASE, 31.0, 14.8, -BASE + 1.4, plinth)
        m.block(11.0, wy, 1.4, 30.6, 14.4, 7.2, rustic)
        m.block(11.0, wy, 8.6, 31.2, 15.0, 0.7, trim)
        # Upper storey steps slightly inward from front porte-cochere terrace
        m.block(8.5, sy * 33.0, 9.3, 25.4, 12.2, 8.3, stone)
        m.block(8.5, sy * 33.0, 17.6, 26.2, 13.0, 1.1, trim)
        # Low hipped oxidized copper roof on each side wing
        m.block(8.5, sy * 33.0, 18.7, 24.4, 11.2, 3.0, roof, top=(16.0, 4.0))
        if lod == 0:
            # roof seam ribs
            for i in range(6):
                rx = -2.5 + i * 4.6
                m.beam((rx, sy * 28.1, 18.8), (rx, sy * 38.0, 18.8), 0.12, roof_hi, sides=4)
        # Open carriage porte-cochere arches on the front (+X) & outer (+/-Y) faces
        m.block(26.4, wy, 1.6, 0.40, 4.8, 6.2, dark)
        m.block(20.5, sy * 41.7, 1.6, 4.8, 0.40, 6.2, dark)
        if lod < 2:
            for ix in range(4):
                wx = -1.5 + ix * 4.9
                add_arch_window(m, mats, wx, sy * 41.68, 1.0, 0.0, 0.0, sy,
                                2.2, 2.1, 5.2, lod)
            for ix in range(5):
                wx = -1.5 + ix * 4.7
                add_arch_window(m, mats, wx, sy * 39.20, 1.0, 0.0, 0.0, sy,
                                10.5, 2.1, 5.8, lod)
        if lod == 0:
            # Entrance staircase and balustraded terrace on the front face.
            for k in range(4):
                m.block(22.8, wy, 1.4 - 0.0, 5.6, 12.4 - 0.7 * k, 0.30, stone)
            # simple straight balustrade rails on the terrace cheeks
            for s in (-1, 1):
                m.block(25.0, wy + s * 6.2, 1.45, 6.0, 0.22, 0.16, trim)
                m.block(25.0, wy + s * 6.2, 2.65, 6.0, 0.22, 0.14, trim)
                for b in range(7):
                    m.block(22.3 + b * 0.9, wy + s * 6.2, 1.61, 0.13, 0.13, 1.04, trim)
            # Pedimented attic over the front pavilion.
            m.block(11.0, sy * 41.0, 18.7, 9.0, 0.55, 0.55, trim)
            for k in range(5):
                m.block(7.4 + k * 1.8, sy * 41.0, 19.25, 0.42, 0.55, 0.55, trim)
            # Attic statues over the pavilion cornice.
            for ax in (5.0, 11.0, 17.0):
                add_attic_figure(m, ax, sy * 30.0, 19.2, 2.0, stone_light, lod)


def add_rear_stage(m, mats, lod):
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    roof_hi = mats["roof_hi"]
    dark = mats["dark"]

    # =========================================================================
    # MAIN REAR STAGE & BACKSTAGE WINGS (x = -38.5 .. +12.0, y = -33.2 .. +33.2)
    # =========================================================================
    m.block(-14.0, 0.0, BASE, 51.0, 66.8, -BASE + 1.4, plinth)
    m.block(-14.0, 0.0, 1.4, 50.6, 66.4, 7.2, rustic)
    m.block(-14.0, 0.0, 8.6, 51.4, 67.2, 0.7, trim)
    m.block(-14.0, 0.0, 9.3, 50.2, 66.0, 8.8, stone)
    m.block(-14.0, 0.0, 18.1, 51.2, 67.0, 1.1, trim)
    # Separate hipped copper roofs over the north, south, and rear backstage wings
    m.block(-17.0, +25.0, 19.2, 43.0, 15.0, 3.4, roof, top=(34.0, 5.0))
    m.block(-17.0, -25.0, 19.2, 43.0, 15.0, 3.4, roof, top=(34.0, 5.0))
    m.block(-33.5, 0.0, 19.2, 11.0, 58.0, 3.4, roof, top=(4.0, 48.0))
    if lod == 0:
        for sy in (-1, 1):
            for i in range(9):
                rx = -37.0 + i * 4.7
                m.beam((rx, sy * 23.4, 19.3), (rx, sy * 26.6, 19.3), 0.11, roof_hi, sides=4)

    # Rear stage dock projection (-X: x = -45.5 .. -38.5, y = -22 .. +22)
    m.block(-42.0, 0.0, BASE, 7.4, 44.0, -BASE + 1.4, plinth)
    m.block(-42.0, 0.0, 1.4, 7.0, 43.6, 7.2, rustic)
    m.block(-42.0, 0.0, 8.6, 7.4, 44.0, 8.2, stone)
    m.block(-42.0, 0.0, 16.8, 7.8, 44.4, 1.0, trim)
    m.block(-42.0, 0.0, 17.8, 6.6, 42.6, 2.4, roof, top=(2.4, 36.0))
    if lod == 0:
        for i in range(10):
            ry = -18.0 + i * 4.0
            m.beam((-44.4, ry, 17.9), (-39.6, ry, 17.9), 0.11, roof_hi, sides=4)

    # Rhythm of windows on north/south flanks and rear facade
    if lod < 2:
        for sy in (-1, 1):
            for ix in range(8):
                wx = -36.0 + ix * 4.4
                add_arch_window(m, mats, wx, sy * 33.30, 1.0, 0.0, 0.0, sy,
                                2.2, 2.0, 5.0, lod, detail=False)
                add_arch_window(m, mats, wx, sy * 33.30, 1.0, 0.0, 0.0, sy,
                                10.6, 2.0, 5.8, lod, detail=False)
        for iy in range(7):
            wy = -18.0 + iy * 6.0
            add_arch_window(m, mats, -45.72, wy, 0.0, 1.0, -1.0, 0.0,
                            2.2, 2.4, 5.0, lod, detail=False)
            add_arch_window(m, mats, -45.72, wy, 0.0, 1.0, -1.0, 0.0,
                            10.2, 2.4, 5.2, lod, detail=False)
    if lod == 0:
        # pilaster rhythm across the rear stage elevation
        for iy in range(7):
            wy = -18.0 + iy * 6.0
            add_pilaster(m, -45.72, wy + 3.0, 9.3, 8.6, 0.55, 0.34, stone_light, trim,
                         tx=0.0, ty=1.0, nx=-1.0, ny=0.0)


def add_auditorium_and_flytower(m, mats, lod):
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    trim = mats["trim"]
    roof = mats["roof"]
    roof_hi = mats["roof_hi"]
    roof_dark = mats["roof_dark"]
    bronze = mats["bronze"]
    bronze_hi = mats["bronze_hi"]
    dark = mats["dark"]

    # =========================================================================
    # RAISED CURVED AUDITORIUM CLERESTORY (z = 18.0 .. 28.4 m)
    # =========================================================================
    n_aud = (18, 12, 8)[lod]
    add_curved_segment_wall(m, 0.5, 0.0, 0.5, 25.0, -math.radians(65), math.radians(65), 18.0, 25.8, stone, n_aud)
    add_curved_segment_wall(m, 0.5, 0.0, 0.5, 25.6, -math.radians(65), math.radians(65), 25.8, 26.8, trim, n_aud)
    # Shallow curved conical copper roof following the semicircular auditorium drum cleanly
    for i in range(n_aud):
        ta = -math.radians(65) + math.radians(130) * (i / n_aud)
        tb = -math.radians(65) + math.radians(130) * ((i + 1) / n_aud)
        ca, sa = math.cos(ta), math.sin(ta)
        cb, sb = math.cos(tb), math.sin(tb)
        m.add([
            (0.5 + 24.8 * ca, 24.8 * sa, 26.8),
            (0.5 + 24.8 * cb, 24.8 * sb, 26.8),
            (0.5, 0.0, 28.8),
        ], [(0, 1, 2)], roof)
    # Close the flat rear chord between the semicircular drum and the flytower (x = -4 .. +11)
    m.block(2.0, 0.0, 18.0, 13.0, 44.0, 8.8, stone)
    m.block(2.0, 0.0, 26.8, 13.0, 44.0, 1.8, roof, top=(4.0, 36.0))
    if lod < 2:
        for i in range(9):
            ang = -math.radians(52) + math.radians(104) * (i / 8.0)
            ca, sa = math.cos(ang), math.sin(ang)
            add_arch_window(m, mats, 0.5 + 25.12 * ca, 25.12 * sa,
                            -sa, ca, ca, sa, 19.4, 2.4, 5.2, lod, depth=0.30, detail=False)
    if lod == 0:
        # pilasters between the clerestory windows and copper roof seams
        for i in range(9):
            ang = -math.radians(52) + math.radians(104) * (i / 8.0)
            pa = ang + math.radians(6.5)
            px, py = 0.5 + 25.05 * math.cos(pa), 25.05 * math.sin(pa)
            add_pilaster(m, px, py, 18.2, 7.6, 0.48, 0.30, stone_light, trim,
                         tx=-math.sin(pa), ty=math.cos(pa),
                         nx=math.cos(pa), ny=math.sin(pa))
        for i in range(11):
            ang = -math.radians(60) + math.radians(120) * i / 10.0
            m.beam((0.5 + 24.8 * math.cos(ang), 24.8 * math.sin(ang), 26.9),
                   (0.5, 0.0, 28.8), 0.13, roof_hi, sides=4)

    # =========================================================================
    # MONUMENTAL PEDIMENTED FLYTOWER (Buehnenhaus, z = 18.0 .. 38.5 m!)
    # =========================================================================
    ft_x, ft_w, ft_d = -15.0, 28.0, 36.0
    m.block(ft_x, 0.0, 18.0, ft_w, ft_d, 13.8, stone)
    m.block(ft_x, 0.0, 31.8, ft_w + 1.4, ft_d + 1.4, 1.4, trim)
    # Classical pitched copper roof with broad triangular pediments on +X (front) and -X (rear)!
    x0, x1 = ft_x - ft_w / 2 - 0.3, ft_x + ft_w / 2 + 0.3
    y0, y1 = -ft_d / 2 - 0.4, ft_d / 2 + 0.4
    z_e, z_r = 33.2, 38.5
    # Two sloped copper roof planes + two stone triangular pediments facing +X and -X
    m.add([
        (x0, y0, z_e), (x1, y0, z_e), (x1, 0.0, z_r), (x0, 0.0, z_r),
        (x1, y1, z_e), (x0, y1, z_e),
    ], [(0, 1, 2, 3), (3, 2, 4, 5)], roof_dark)
    m.add([(x1, y0, z_e), (x1, y1, z_e), (x1, 0.0, z_r)], [(0, 1, 2)], stone)
    m.add([(x0, y1, z_e), (x0, y0, z_e), (x0, 0.0, z_r)], [(0, 1, 2)], stone)
    # Raking cornice trim along front & rear pediment slopes
    for gx in (x1 + 0.15, x0 - 0.15):
        m.block(gx, 0.0, z_e - 0.1, 0.5, ft_d + 1.2, 0.65, trim)
    # Decorative bronze ridge lyre & corner acroteria sculptures on the flytower pediment
    m.block(ft_x + ft_w / 2 + 0.1, 0.0, 38.5, 1.2, 1.4, 2.0, bronze, top=(0.4, 0.5))
    for sy in (-1, 1):
        m.block(ft_x + ft_w / 2 + 0.1, sy * (ft_d / 2 - 0.5), 33.2, 1.4, 1.4, 1.6, bronze, top=(0.6, 0.6))
    # Upper clerestory windows on flytower front (+X), rear (-X), and side (+/-Y) walls
    if lod < 2:
        for iy in range(7):
            wy = -13.5 + iy * 4.5
            add_arch_window(m, mats, ft_x + ft_w / 2 + 0.12, wy, 0.0, 1.0, 1.0, 0.0,
                            26.8, 2.2, 3.8, lod, detail=False)
            add_arch_window(m, mats, ft_x - ft_w / 2 - 0.12, wy, 0.0, 1.0, -1.0, 0.0,
                            26.8, 2.2, 3.8, lod, detail=False)
        for sy in (-1, 1):
            for ix in range(5):
                wx = ft_x - 10.0 + ix * 5.0
                add_arch_window(m, mats, wx, sy * (ft_d / 2 + 0.12), 1.0, 0.0, 0.0, sy,
                                26.8, 2.2, 3.8, lod, detail=False)
    if lod == 0:
        # dentil course under the flytower pediment cornice
        for k in range(15):
            wy = -16.0 + k * 2.2
            m.block(x1 + 0.20, wy, 31.9, 0.28, 0.40, 0.34, trim)
            m.block(x0 - 0.20, wy, 31.9, 0.28, 0.40, 0.34, trim)
        # relief panel and oculus in the pediment tympanum
        m.block(x1 + 0.02, 0.0, 33.9, 0.24, 7.0, 0.34, stone_light)
        section(m, x1 + 0.10, 0.0, [(35.9, 0.7), (36.0, 0.55)], dark, 12, 0.0)
        # roof standing seams
        for k in range(9):
            sy = -16.0 + k * 4.0
            m.beam((x1, sy, z_e), (ft_x, sy, z_r), 0.12, roof_hi, sides=4)
            m.beam((x0, sy, z_e), (ft_x, sy, z_r), 0.12, roof_hi, sides=4)


def build(m, lod):
    mats = make_materials()
    add_curved_exedra_front(m, mats, lod)
    add_triumphal_portal_and_quadriga(m, mats, lod)
    add_side_wings(m, mats, lod)
    add_rear_stage(m, mats, lod)
    add_auditorium_and_flytower(m, mats, lod)


if __name__ == "__main__":
    export("semperoper-dresden", SIZE, build)
