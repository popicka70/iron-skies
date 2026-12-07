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
    return {
        "stone": material("SemperSandstone", (0.19, 0.18, 0.14), 0.91),
        "rustic": material("SemperRustic", (0.14, 0.13, 0.11), 0.94),
        "trim": material("SemperTrim", (0.25, 0.23, 0.19), 0.88),
        "plinth": material("SemperPlinth", (0.11, 0.10, 0.09), 0.96),
        "roof": material("SemperCopperZinc", (0.10, 0.18, 0.15), 0.58, metallic=0.40),
        "roof_dark": material("SemperRoofDark", (0.07, 0.13, 0.12), 0.56, metallic=0.44),
        "bronze": material("SemperBronze", (0.08, 0.11, 0.09), 0.42, metallic=0.70),
        "dark": material("SemperWindow", (0.04, 0.04, 0.05), 0.84),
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


def add_curved_exedra_front(m, mats, lod):
    """Semper's famous curved two-storey Neo-Renaissance exedra facing Theaterplatz (+X)."""
    stone = mats["stone"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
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
    # Heavy classical entablature cornice & balustrade parapet (z = 17.6 .. 20.0)
    add_curved_segment_wall(m, cx, cy, r_in, r_out + 0.75, -a_max, a_max, 17.6, 18.8, trim, n_seg)
    add_curved_segment_wall(m, cx, cy, r_out - 1.2, r_out + 0.15, -a_max, a_max, 18.8, 20.0, trim, n_seg)
    # Flat/low sloped copper deck behind exedra balustrade
    add_curved_segment_wall(m, cx, cy, r_in, r_out - 1.1, -a_max, a_max, 18.6, 19.2, roof, n_seg)

    # Rhythm of arched ground doorways & tall piano nobile windows + paired columns along the curve
    if lod < 2:
        n_bays = 15
        for i in range(n_bays):
            ang = -a_max * 0.90 + (2.0 * a_max * 0.90) * (i / (n_bays - 1))
            if abs(ang) < math.radians(10.5):
                continue  # covered by central triumphal arch portal
            ca, sa = math.cos(ang), math.sin(ang)
            tx, ty = -sa, ca
            # Lower rusticated arched doorway
            wx, wy = cx + (r_out + 0.12) * ca, cy + (r_out + 0.12) * sa
            hw = 1.25
            m.add([
                (wx - tx * hw, wy - ty * hw, 1.8), (wx + tx * hw, wy + ty * hw, 1.8),
                (wx + tx * hw, wy + ty * hw, 7.2), (wx - tx * hw, wy - ty * hw, 7.2),
            ], [(0, 1, 2, 3)], dark)
            # Upper tall arched gallery window
            wx2, wy2 = cx + (r_out - 0.02) * ca, cy + (r_out - 0.02) * sa
            m.add([
                (wx2 - tx * hw, wy2 - ty * hw, 10.4), (wx2 + tx * hw, wy2 + ty * hw, 10.4),
                (wx2 + tx * hw, wy2 + ty * hw, 16.4), (wx2 - tx * hw, wy2 - ty * hw, 16.4),
            ], [(0, 1, 2, 3)], dark)
            # Classical half-column pier between bays
            if lod == 0 and i < n_bays - 1:
                ang_m = ang + (a_max * 0.90) / (n_bays - 1)
                if abs(ang_m) >= math.radians(10.0):
                    px, py = cx + (r_out + 0.10) * math.cos(ang_m), cy + (r_out + 0.10) * math.sin(ang_m)
                    column(m, px, py, 9.3, 8.2, 0.36, trim, stone, lod, ornate=False)


def add_triumphal_portal_and_quadriga(m, mats, lod):
    """Central projecting Triumphal-Arch Portal (+X) & bronze Panther Quadriga."""
    stone = mats["stone"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    bronze = mats["bronze"]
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
    # Paired giant columns flanking the upper triumphal arch
    if lod < 2:
        for sy in (-1, 1):
            for dy in (3.6, 4.9):
                column(m, 45.25, sy * dy, 9.5, 13.8, 0.44, trim, stone, lod, ornate=False)
                column(m, 45.25, sy * dy, 1.4, 7.4, 0.44, trim, rustic, lod, ornate=False)
    # Stepped sculptural attic & curved pedestal for the Panther Quadriga (z = 24.7 .. 27.6)
    m.block(40.5, 0.0, 24.7, 7.2, 9.2, 1.5, stone)
    m.block(41.2, 0.0, 26.2, 6.0, 7.0, 1.4, trim, top=(4.8, 5.6))

    # Johannes Schilling's Bronze Panther Quadriga (facing +X toward Theaterplatz, z = 27.6 .. 31.6)
    # Chariot + Dionysus & Ariadne standing figures at x = 40.4
    m.block(40.2, 0.0, 27.6, 2.4, 2.2, 1.8, bronze)
    m.block(40.0, -0.45, 29.4, 0.85, 0.75, 2.2, bronze, top=(0.45, 0.40))
    m.block(40.1, +0.45, 29.4, 0.85, 0.75, 2.0, bronze, top=(0.45, 0.40))
    # Four panthers striding forward along +X (x = 41.6 .. 43.8)
    for py in (-1.65, -0.55, +0.55, +1.65):
        m.block(42.5, py, 27.6, 2.2, 0.52, 1.35, bronze)
        m.block(43.5, py, 28.4, 0.75, 0.48, 0.95, bronze, top=(0.45, 0.35))


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    roof_dark = mats["roof_dark"]
    bronze = mats["bronze"]
    dark = mats["dark"]

    # =========================================================================
    # 1. CURVED EXEDRA FRONT & CENTRAL TRIUMPHAL PORTAL (+X -> Theaterplatz)
    # =========================================================================
    add_curved_exedra_front(m, mats, lod)
    add_triumphal_portal_and_quadriga(m, mats, lod)

    # =========================================================================
    # 2. SYMMETRICAL SIDE CARRIAGE PORTICO WINGS (y = +/-27 .. +/-41.8, x = -2 .. +27.5)
    # =========================================================================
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
        # Open carriage porte-cochere arches on the front (+X) & outer (+/-Y) faces
        m.block(26.4, wy, 1.6, 0.40, 4.8, 6.2, dark)
        m.block(20.5, sy * 41.7, 1.6, 4.8, 0.40, 6.2, dark)
        if lod < 2:
            for ix in range(4):
                wx = -1.5 + ix * 4.9
                m.block(wx, sy * 41.68, 2.2, 2.1, 0.30, 5.2, dark)
            for ix in range(5):
                wx = -1.5 + ix * 4.7
                m.block(wx, sy * 39.20, 10.5, 2.1, 0.30, 5.8, dark)

    # =========================================================================
    # 3. MAIN REAR STAGE & BACKSTAGE WINGS (x = -38.5 .. +12.0, y = -33.2 .. +33.2)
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

    # Rear stage dock projection (-X: x = -45.5 .. -38.5, y = -22 .. +22)
    m.block(-42.0, 0.0, BASE, 7.4, 44.0, -BASE + 1.4, plinth)
    m.block(-42.0, 0.0, 1.4, 7.0, 43.6, 7.2, rustic)
    m.block(-42.0, 0.0, 8.6, 7.4, 44.0, 8.2, stone)
    m.block(-42.0, 0.0, 16.8, 7.8, 44.4, 1.0, trim)
    m.block(-42.0, 0.0, 17.8, 6.6, 42.6, 2.4, roof, top=(2.4, 36.0))

    # Rhythm of windows on north/south flanks and rear facade
    if lod < 2:
        for sy in (-1, 1):
            for ix in range(8):
                wx = -36.0 + ix * 4.4
                m.block(wx, sy * 33.30, 2.2, 2.0, 0.28, 5.0, dark)
                m.block(wx, sy * 33.30, 10.6, 2.0, 0.28, 5.8, dark)
        for iy in range(7):
            wy = -18.0 + iy * 6.0
            m.block(-45.55, wy, 2.2, 0.28, 2.4, 5.0, dark)
            m.block(-45.55, wy, 10.2, 0.28, 2.4, 5.2, dark)

    # =========================================================================
    # 4. RAISED CURVED AUDITORIUM CLERESTORY (z = 18.0 .. 28.4 m)
    # =========================================================================
    # Semicircular upper auditorium drum rising right behind the exedra balustrade!
    n_aud = (18, 12, 8)[lod]
    add_curved_segment_wall(m, 0.5, 0.0, 0.5, 25.0, -math.radians(65), math.radians(65), 18.0, 25.8, stone, n_aud)
    add_curved_segment_wall(m, 0.5, 0.0, 0.5, 25.6, -math.radians(65), math.radians(65), 25.8, 26.8, trim, n_aud)
    # Shallow curved conical copper roof following the semicircular auditorium drum cleanly (z = 26.8 .. 28.8)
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
            tx, ty = -sa * 0.95, ca * 0.95
            wx, wy = 0.5 + 25.12 * ca, 25.12 * sa
            m.add([
                (wx - tx, wy - ty, 20.6), (wx + tx, wy + ty, 20.6),
                (wx + tx, wy + ty, 24.4), (wx - tx, wy - ty, 24.4),
            ], [(0, 1, 2, 3)], dark)

    # =========================================================================
    # 5. MONUMENTAL PEDIMENTED FLYTOWER (Buehnenhaus, z = 18.0 .. 38.5 m!)
    # =========================================================================
    # Iconic high sandstone stagehouse with classical triangular pediment facing +X (Theaterplatz)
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
            m.block(ft_x + ft_w / 2 + 0.12, wy, 26.8, 0.25, 2.2, 3.8, dark)
            m.block(ft_x - ft_w / 2 - 0.12, wy, 26.8, 0.25, 2.2, 3.8, dark)
        for sy in (-1, 1):
            for ix in range(5):
                wx = ft_x - 10.0 + ix * 5.0
                m.block(wx, sy * (ft_d / 2 + 0.12), 26.8, 2.2, 0.25, 3.8, dark)


if __name__ == "__main__":
    export("semperoper-dresden", SIZE, build)
