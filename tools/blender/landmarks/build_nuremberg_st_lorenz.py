"""St. Lorenz (Lorenzkirche), Nuremberg — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Late-Gothic Lutheran hall-choir basilica in Franconian Keuper sandstone
(west facade and basilican nave c. 1250-1400, monumental late-Gothic Hallenchor
1439-1477 by Konrad Heinzelmann, Konrad Roritzer and Jakob Grimm).
Published dimensions: ~91.2 m length, ~30 m nave/choir width, 9 m diameter west
rose window, twin western towers ~81 m (North 81 m, South 80.5 m).

Mid-1944 state:
- Twin 81 m west towers, rose window, tracery gable, basilican nave and tall
  late-Gothic hall choir standing intact prior to the catastrophic 2 January
  1945 RAF raid.
- Following the 10/11 August 1943 aerial mine strike through the east hall-choir
  roof (which stripped tiles and damaged choir vault bays before emergency
  re-roofing), the south-east hall-choir roof slope carries a darker weathered
  timber/tar-paper emergency repair patch, and removed stained-glass lancets
  read as dark unlit/boarded voids.

OSM anchor: way/144721691 in bayern-261201.osm.pbf (3,051.2 m2, oriented
envelope 95.542 x 42.377 m, +X bearing 72.5693 deg ENE toward the polygonal
hall-choir apse, -X WSW west twin-tower facade facing Lorenzer Platz).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 315.64 m
MSL, footprint span 6.17 m from 310.74 to 316.90 m). Deep -10.0 m sandstone
footings follow the gentle slope without any flat apron.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (95.542, 42.377)
BASE = -10.0
YC = 0.52  # Church longitudinal centreline in OSM OBB local Y


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, hip_east=0.0):
    ym = 0.5 * (y0 + y1)
    xr1 = x1 - hip_east
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (xr1, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1)], mat_gable)
    if hip_east > 0.05:
        m.add_faces(st, [(3, 4, 5)], mat_roof)
    else:
        m.add_faces(st, [(3, 4, 5)], mat_gable)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mat_roof)


def _shed_roof_y(m, x0, x1, y_low, y_high, z_low, z_high, mat_roof):
    t = 0.35
    if y_high > y_low:
        lo = [(x0, y_low, z_low - t), (x1, y_low, z_low - t),
              (x1, y_high, z_high - t), (x0, y_high, z_high - t)]
        hi = [(x0, y_low, z_low), (x1, y_low, z_low),
              (x1, y_high, z_high), (x0, y_high, z_high)]
    else:
        lo = [(x0, y_high, z_high - t), (x1, y_high, z_high - t),
              (x1, y_low, z_low - t), (x0, y_low, z_low - t)]
        hi = [(x0, y_high, z_high), (x1, y_high, z_high),
              (x1, y_low, z_low), (x0, y_low, z_low)]
    m.prism(lo, hi, mat_roof)


def _pointed_lancet(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.72
    off = 0.08
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
        (cx + tx * hw * 0.55 + nx * off, cy + ty * hw * 0.55 + ny * off, z0 + h * 0.89),
        (cx + nx * off, cy + ny * off, z0 + h),
        (cx - tx * hw * 0.55 + nx * off, cy - ty * hw * 0.55 + ny * off, z0 + h * 0.89),
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], mat_void)
    if lod == 0:
        m.beam((cx + nx * 0.12, cy + ny * 0.12, z0),
               (cx + nx * 0.12, cy + ny * 0.12, z0 + h * 0.92), 0.14, mat_trim, sides=4)


def _build_tower(m, cx, cy, is_north, mats, lod):
    """Square 5-stage Gothic tower + octagonal belfry drum + 4 gablets + steep spire (~81 m)."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]
    spire_mat = mats["spire_north"] if is_north else mats["spire_south"]
    gold = mats["gold"]

    w = 8.75
    hw = w * 0.5
    # Deep footing & plinth
    _box(m, cx - hw - 0.35, cx + hw + 0.35, cy - hw - 0.35, cy + hw + 0.35, BASE, 2.6, dark_st)
    # Main square shaft in subtle setback stages (z = 2.6 .. 48.2 m)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 2.6, 28.0, stone)
    _box(m, cx - hw + 0.25, cx + hw - 0.25, cy - hw + 0.25, cy + hw - 0.25, 28.0, 47.6, stone)

    # Projecting west & outer corner buttresses matching OSM way/144721691
    sgn_y = 1.0 if is_north else -1.0
    for by in (cy - hw + 0.65, cy + hw - 0.65):
        _box(m, cx - hw - 2.0, cx - hw + 0.2, by - 0.68, by + 0.68, BASE, 25.0, dark_st)
        if lod < 2:
            _box(m, cx - hw - 1.5, cx - hw + 0.2, by - 0.58, by + 0.58, 25.0, 35.5, trim)
    # Outer lateral buttress + cylindrical/octagonal stair turret on outer flank (x = -39.6, y = +-15.8)
    _box(m, cx - hw + 0.6, cx - hw + 1.9, cy + sgn_y * (hw - 0.2), cy + sgn_y * (hw + 1.9), BASE, 25.0, dark_st)
    n_st = (10, 8, 6)[lod]
    section(m, cx + 1.75, cy + sgn_y * (hw + 0.75), [(BASE, 1.45), (27.5, 1.40), (32.5, 0.12)], dark_st, n_st)

    # Horizontal string courses & Lombard frieze bands (ref_6.jpg: 5 clear stages)
    for sz in (13.5, 20.8, 28.0, 37.8, 46.8):
        pad = 0.38 if sz < 46.0 else 0.75
        hh = 0.65 if sz < 46.0 else 1.25
        _box(m, cx - hw - pad, cx + hw + pad, cy - hw - pad, cy + hw + pad, sz, sz + hh, trim)
    # Openwork stone gallery parapet at z = 47.6 .. 49.4 m
    _box(m, cx - hw - 0.55, cx + hw + 0.55, cy - hw - 0.55, cy + hw + 0.55, 47.8, 49.3, trim)

    # Tall louvered belfry openings on all 4 faces (z = 38.6 .. 46.2 m) + lower arched windows
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            fx = cx + nx * (hw - 0.22)
            fy = cy + ny * (hw - 0.22)
            tx, ty = -ny, nx
            # Belfry triple-lancet dark louver recess
            _pointed_lancet(m, fx, fy, 38.8, 4.4, 7.2, nx, ny, void, trim, lod)
            if lod == 0:
                for off_u in (-1.1, 1.1):
                    m.beam((fx + tx * off_u + nx * 0.14, fy + ty * off_u + ny * 0.14, 38.8),
                           (fx + tx * off_u + nx * 0.14, fy + ty * off_u + ny * 0.14, 45.4), 0.16, trim, sides=4)
            # Lower stage windows on west and outer flank
            if nx == -1 or ny == sgn_y:
                _pointed_lancet(m, cx + nx * hw, cy + ny * hw, 5.2, 2.2, 6.2, nx, ny, void, trim, lod)
                _pointed_lancet(m, cx + nx * hw, cy + ny * hw, 15.0, 1.9, 4.6, nx, ny, void, trim, lod)
                _pointed_lancet(m, cx + nx * hw, cy + ny * hw, 22.0, 2.0, 4.8, nx, ny, void, trim, lod)
                _pointed_lancet(m, cx + nx * (hw - 0.22), cy + ny * (hw - 0.22), 29.8, 2.6, 6.4, nx, ny, void, trim, lod)

    # Octagonal upper stone belfry drum (z = 48.8 .. 59.5 m)
    n_oct = 8
    section(m, cx, cy, [(48.8, 3.65), (58.6, 3.45)], stone, n_oct, math.pi / 8.0)
    section(m, cx, cy, [(58.4, 3.72), (59.2, 3.72)], trim, n_oct, math.pi / 8.0)

    # Four corner stone pinnacles flanking the octagon (z = 48.8 .. 58.2 m)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                px = cx + sx * 3.35
                py = cy + sy * 3.35
                section(m, px, py, [(48.8, 0.85), (54.2, 0.72), (58.5, 0.08)], trim, 4, math.pi / 4.0)

    # Four sharp triangular Wimperg gablets around the octagon base of the spire (z = 56.5 .. 64.5 m)
    for k in range(4):
        ang = k * math.pi * 0.5
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca
        gx, gy = cx + ca * 3.3, cy + sa * 3.3
        # Triangular stone gablet + dark lancet niche
        g_pts = [
            (gx - tx * 1.85, gy - ty * 1.85, 55.0),
            (gx + tx * 1.85, gy + ty * 1.85, 55.0),
            (gx + ca * 0.15, gy + sa * 0.15, 64.2),
            (cx + ca * 1.8, cy + sa * 1.8, 63.5),
            (cx + ca * 1.8 - tx * 1.6, cy + sa * 1.8 - ty * 1.6, 55.0),
            (cx + ca * 1.8 + tx * 1.6, cy + sa * 1.8 + ty * 1.6, 55.0),
        ]
        m.add(g_pts, [
            (0, 1, 2), (5, 4, 3),
            (0, 2, 3, 4), (1, 5, 3, 2),
        ], spire_mat if lod == 2 else trim)
        if lod < 2:
            _pointed_lancet(m, cx + ca * 3.42, cy + sa * 3.42, 51.0, 1.6, 5.2, ca, sa, void, trim, lod)

    # Steep slender octagonal spire (z = 59.0 .. 79.2 m) + gilt finial & orb to 81.0 / 80.5 m
    apex = 81.0 if is_north else 80.5
    spire_top = apex - 2.3
    section(m, cx, cy, [
        (58.8, 3.35),
        (65.5, 2.25),
        (72.5, 1.25),
        (spire_top, 0.24),
    ], spire_mat, n_oct, math.pi / 8.0)
    # Decorative octagonal collar band mid-spire on north tower (ref_6.jpg)
    if is_north and lod < 2:
        section(m, cx, cy, [(67.0, 2.15), (68.0, 2.05)], mats["spire_south"], n_oct, math.pi / 8.0)
    # Gilded orb & finial rod
    section(m, cx, cy, [
        (spire_top - 0.1, 0.16),
        (spire_top + 0.55, 0.48),
        (spire_top + 1.10, 0.14),
        (apex, 0.05),
    ], gold, (8, 6, 4)[lod])


def build(m, lod):
    # Calibrated Franconian Keuper sandstone (warm mottled grey-brown/ochre-brown,
    # non-glaring at noon — ref_6.jpg & ref_7.jpg)
    mats = {
        "stone": material("LorenzSandstone", (0.27, 0.21, 0.15), 0.90),
        "stone_dark": material("LorenzDarkStone", (0.19, 0.14, 0.10), 0.93),
        "trim": material("LorenzTrimStone", (0.33, 0.26, 0.19), 0.88),
        "tile": material("LorenzClayTile", (0.34, 0.085, 0.024), 0.86),
        "patch": material("LorenzTarPatch1944", (0.11, 0.10, 0.09), 0.94),
        "patch_wood": material("LorenzPatchTimber", (0.18, 0.13, 0.09), 0.92),
        "spire_south": material("LorenzCopperSouth", (0.14, 0.34, 0.25), 0.54, metallic=0.32),
        "spire_north": material("LorenzCopperNorth", (0.24, 0.29, 0.20), 0.48, metallic=0.45),
        "gold": material("LorenzGiltFinial", (0.72, 0.56, 0.18), 0.30, metallic=0.85),
        "void": material("LorenzDarkVoid", (0.04, 0.04, 0.05), 0.85),
    }
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    tile = mats["tile"]
    patch = mats["patch"]
    void = mats["void"]

    # --- 1. Twin West Towers (-X = -45.7..-37.0, y = -9.4 and +10.45) ---
    _build_tower(m, -41.35, YC + 9.93, True, mats, lod)
    _build_tower(m, -41.35, YC - 9.93, False, mats, lod)

    # --- 2. Central West Facade Bay (Portal + 9 m Rose Window + Tracery Gable) ---
    xf = -45.75
    _box(m, xf, -37.0, YC - 5.6, YC + 5.6, BASE, 25.5, stone)
    # Recessed pointed west portal (z = 0..13.5 m)
    _pointed_lancet(m, xf, YC, 0.2, 7.6, 13.4, -1, 0, void, trim, lod)
    if lod < 2:
        # Splayed Gothic archivolt surround
        _box(m, xf - 0.65, xf + 0.15, YC - 4.4, YC - 3.6, 0.0, 10.5, trim)
        _box(m, xf - 0.65, xf + 0.15, YC + 3.6, YC + 4.4, 0.0, 10.5, trim)
        # Horizontal traceried gallery above portal
        _box(m, xf - 0.55, xf + 0.15, YC - 5.5, YC + 5.5, 13.8, 15.6, trim)

    # Iconic 9 m diameter West Rose Window (centred at y = YC, z = 20.5 m, r = 4.45 m)
    n_rose = (24, 14, 8)[lod]
    rz = 20.5
    rr = 4.45
    rose_pts = [(xf - 0.08, YC + rr * math.cos(math.tau * i / n_rose), rz + rr * math.sin(math.tau * i / n_rose))
                for i in range(n_rose)]
    m.add(rose_pts, [tuple(reversed(range(n_rose)))], void)
    if lod < 2:
        # Stone outer ring + radial wheel spokes
        for i in range(n_rose):
            j = (i + 1) % n_rose
            a, b = rose_pts[i], rose_pts[j]
            m.beam((a[0] - 0.10, a[1], a[2]), (b[0] - 0.10, b[1], b[2]), 0.34, trim, sides=4)
        n_spokes = 12 if lod == 0 else 6
        for i in range(n_spokes):
            ang = math.tau * i / n_spokes
            m.beam((xf - 0.16, YC, rz),
                   (xf - 0.16, YC + rr * 0.96 * math.cos(ang), rz + rr * 0.96 * math.sin(ang)),
                   0.18, trim, sides=4)
        # Central rosette boss
        m.block(xf - 0.20, YC, rz - 0.55, 0.35, 1.1, 1.1, trim)

    # Steep ornate triangular openwork West Tracery Gable (z = 25.3 .. 39.2 m) + spirelet to 44.2 m
    g_verts = [
        (xf - 0.15, YC - 5.65, 25.3), (xf - 0.15, YC + 5.65, 25.3), (xf - 0.15, YC, 39.2),
        (xf + 1.85, YC - 5.65, 25.3), (xf + 1.85, YC + 5.65, 25.3), (xf + 1.85, YC, 39.2),
    ]
    m.add(g_verts, [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1)], trim)
    if lod == 0:
        # Vertical blind-tracery ribs across gable face
        for dy in (-3.6, -2.4, -1.2, 0.0, 1.2, 2.4, 3.6):
            top_z = 39.0 - abs(dy) * (13.6 / 5.65)
            m.beam((xf - 0.28, YC + dy, 25.5), (xf - 0.28, YC + dy, top_z), 0.22, dark_st, sides=4)
    # Slender verdigris copper central gable spirelet (z = 39.0 .. 44.2 m)
    section(m, xf + 0.4, YC, [(38.8, 0.72), (40.2, 0.52), (44.2, 0.05)], mats["spire_south"], 6)

    # --- 3. Basilican Nave & Side Aisles (x = -37.0 .. +14.0) ---
    # Central high nave walls (y = YC +- 6.0, z = BASE..24.5 m)
    _box(m, -37.0, 14.2, YC - 6.1, YC + 6.1, BASE, 24.5, stone)
    # Steep nave clay-tile gable roof (z = 24.5 .. 38.6 m)
    _gable_roof_x(m, -37.2, 14.4, YC - 6.5, YC + 6.5, 24.4, 38.6, tile, stone)

    # Flanking North & South Side Aisles (y = -15.72..-6.1 and +6.1..+16.75)
    _box(m, -37.0, 14.0, -15.72, YC - 6.0, BASE, 13.6, stone)
    _box(m, -37.0, 14.0, YC + 6.0, 16.75, BASE, 13.6, stone)
    _shed_roof_y(m, -37.0, 14.0, -15.95, YC - 5.9, 13.5, 17.8, tile)
    _shed_roof_y(m, -37.0, 14.0, 16.95, YC + 5.9, 13.5, 17.8, tile)

    # Nave clerestory & aisle windows + exterior aisle buttresses (7 bays from x = -34 to +11)
    bay_xs = [-32.5, -26.0, -19.5, -13.0, -6.5, 0.0, 6.5]
    for bx in bay_xs:
        if lod < 2:
            # Clerestory lancets
            _pointed_lancet(m, bx, YC - 6.1, 18.4, 2.2, 4.8, 0, -1, void, trim, lod)
            _pointed_lancet(m, bx, YC + 6.1, 18.4, 2.2, 4.8, 0, 1, void, trim, lod)
            # Aisle windows
            _pointed_lancet(m, bx, -15.72, 4.0, 2.6, 7.6, 0, -1, void, trim, lod)
            _pointed_lancet(m, bx, 16.75, 4.0, 2.6, 7.6, 0, 1, void, trim, lod)
        # Buttresses between bays
        _box(m, bx - 3.6, bx - 2.6, -16.8, -15.5, BASE, 13.2, dark_st)
        _box(m, bx - 3.6, bx - 2.6, 16.5, 17.8, BASE, 13.2, dark_st)

    # --- 4. North Sacristy (+Y) & South Vestibule Chapel (-Y) at x = +1..+15 ---
    # North sacristy (x = -3.8..+13.1, y = +16.7..+21.19 matching OSM ring!)
    _box(m, -3.8, 13.1, 16.6, 21.15, BASE, 13.2, stone)
    _gable_roof_x(m, -4.0, 13.3, 16.4, 21.3, 13.1, 18.2, tile, stone)
    if lod < 2:
        for wx in (-0.5, 4.5, 9.5):
            _pointed_lancet(m, wx, 21.15, 5.0, 2.0, 5.2, 0, 1, void, trim, lod)
    # South porch/chapel (x = +3.5..+13.1, y = -20.1..-15.7 + canted nose to -21.19)
    _box(m, 3.5, 13.1, -20.1, -15.6, BASE, 12.8, stone)
    _box(m, 6.2, 10.6, -21.18, -19.8, BASE, 12.8, stone)
    _gable_roof_x(m, 3.4, 13.2, -20.6, -15.5, 12.7, 17.6, tile, stone)

    # --- 5. Monumental Late-Gothic Hall Choir (Hallenchor, x = +14.0 .. +47.77) ---
    # Rectangular hall body (x = +14.0..+32.0, y = -15.70..+16.83)
    _box(m, 14.0, 32.0, -15.70, 16.83, BASE, 26.6, stone)
    # Polygonal 9-sided ambulatory east apse tracing exact OSM east vertices!
    apse_pts = [
        (31.5, -15.70), (38.51, -14.49), (44.35, -10.10), (47.50, -3.57),
        (47.64, 3.63), (44.73, 10.15), (39.35, 14.87), (32.42, 16.89),
        (31.5, 16.83),
    ]
    m.prism([(x, y, BASE) for x, y in apse_pts], [(x, y, 26.6) for x, y in apse_pts], stone)
    # Choir plinth & cornice band
    m.prism([(x, y, 26.2) for x, y in apse_pts], [(x, y, 27.1) for x, y in apse_pts], trim)
    _box(m, 13.8, 32.2, -16.1, 17.2, 26.2, 27.1, trim)

    # Monumental steep Hall Choir clay-tile roof (z = 26.8 .. 44.8 m) with polygonal east hip!
    # Rectangular choir roof section (x = 13.8 .. 32.0)
    _gable_roof_x(m, 13.8, 32.0, -16.15, 17.25, 26.8, 44.8, tile, stone)
    # Polygonal east hipped roof closing apse_pts cleanly to east ridge apex (32.0, YC, 44.8)
    ridge_pt = (32.0, YC, 44.8)
    eave_ring = [(x, y, 26.8) for x, y in apse_pts[:8]]
    st = len(m.verts)
    m.verts.extend(eave_ring + [ridge_pt])
    apex_i = len(eave_ring)
    hip_faces = [(i, i + 1, apex_i) for i in range(len(eave_ring) - 1)]
    m.add_faces(st, hip_faces, tile)

    # Mid-1944 wartime detail: stepped dark tar-paper & weathered timber emergency repair
    # patch on SE hall-choir roof slope (10/11 Aug 1943 aerial mine hit, before 2 Jan 1945)
    if lod < 2:
        def _slope_z(y):
            t = (y - (-16.15)) / (YC - (-16.15))
            return 26.8 + t * (44.8 - 26.8)
        for x0p, x1p, py0, py1, pmat in (
            (17.5, 29.8, -13.8, -4.2, patch),
            (20.2, 27.6, -4.5, -1.2, mats["patch_wood"]),
        ):
            pz0, pz1 = _slope_z(py0), _slope_z(py1)
            m.add([
                (x0p, py0, pz0 + 0.14), (x1p, py0, pz0 + 0.14),
                (x1p, py1, pz1 + 0.14), (x0p, py1, pz1 + 0.14),
            ], [(0, 1, 2, 3)], pmat)

    # Hall Choir exterior buttresses (matching OSM projections at x = 25.1 etc.) & 2-tier lancets
    for bx in (19.5, 25.1, 31.3):
        _box(m, bx - 0.65, bx + 0.65, -18.0, -15.5, BASE, 25.8, dark_st)
        _box(m, bx - 0.65, bx + 0.65, 16.6, 19.1, BASE, 25.8, dark_st)
        if lod < 2:
            # Two tiers of tall Gothic hall-choir windows
            for wx in (bx - 2.8,):
                _pointed_lancet(m, wx, -15.70, 3.8, 3.2, 8.2, 0, -1, void, trim, lod)
                _pointed_lancet(m, wx, -15.70, 14.5, 3.2, 10.2, 0, -1, void, trim, lod)
                _pointed_lancet(m, wx, 16.83, 3.8, 3.2, 8.2, 0, 1, void, trim, lod)
                _pointed_lancet(m, wx, 16.83, 14.5, 3.2, 10.2, 0, 1, void, trim, lod)

    # Radial buttresses & tall 2-tier lancet windows around the polygonal east apse
    if lod < 2:
        for i in range(len(apse_pts) - 2):
            p0, p1 = apse_pts[i], apse_pts[i + 1]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            seg_l = math.hypot(dx, dy)
            if seg_l < 1.0:
                continue
            nx, ny = dy / seg_l, -dx / seg_l
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            _pointed_lancet(m, mx, my, 4.0, min(3.0, seg_l * 0.55), 8.0, nx, ny, void, trim, lod)
            _pointed_lancet(m, mx, my, 14.5, min(3.0, seg_l * 0.55), 10.2, nx, ny, void, trim, lod)
            # Corner buttress pier at vertex p1
            if i < len(apse_pts) - 3:
                m.beam((p1[0] + nx * 0.75, p1[1] + ny * 0.75, BASE),
                       (p1[0] + nx * 0.75, p1[1] + ny * 0.75, 25.5), 1.35, dark_st, sides=4)


export("nuremberg-st-lorenz", SIZE, build, grade=(0.0, YC))
