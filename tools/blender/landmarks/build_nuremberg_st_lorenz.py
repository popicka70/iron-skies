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


def _wall_block(m, cx, cy, u0, u1, tx, ty, nx, ny, off0, off1, z0, z1, mat):
    plan = []
    for u, o in ((u0, off0), (u1, off0), (u1, off1), (u0, off1)):
        plan.append((cx + tx * u + nx * o, cy + ty * u + ny * o, 0.0))
    m.prism([(x, y, z0) for x, y, _ in plan],
            [(x, y, z1) for x, y, _ in plan], mat)


def _arch_u(u_half, spring, apex, n=3):
    pts = []
    for k in range(n + 1):
        a = (math.pi * 0.5) * k / n
        pts.append((u_half * math.cos(a), spring + (apex - spring) * math.sin(a)))
    for k in range(n - 1, -1, -1):
        a = (math.pi * 0.5) * k / n
        pts.append((-u_half * math.cos(a), spring + (apex - spring) * math.sin(a)))
    return pts


def _fenestration(m, cx, cy, z0, w, h, nx, ny, void, trim, lod, *,
                  order=0.30, sill=True, mullion=True, transom=False):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.70
    apex = z0 + h
    arc = _arch_u(hw, spring, apex, 3 if lod == 0 else 2)
    outline = [(-hw, z0), (hw, z0)] + arc
    panel = [(cx + tx * u + nx * 0.035, cy + ty * u + ny * 0.035, z)
             for u, z in outline]
    m.add(panel, [tuple(range(len(panel)))], void)
    if lod >= 2:
        return
    if w >= 2.4:
        _wall_block(m, cx, cy, -hw - 0.30, -hw, tx, ty, nx, ny, 0.02, order,
                    z0, spring, trim)
        _wall_block(m, cx, cy, hw, hw + 0.30, tx, ty, nx, ny, 0.02, order,
                    z0, spring, trim)
    for a, b in zip(arc, arc[1:]):
        m.beam((cx + tx * a[0] + nx * order, cy + ty * a[0] + ny * order, a[1]),
               (cx + tx * b[0] + nx * order, cy + ty * b[0] + ny * order, b[1]),
               0.26 if lod == 0 else 0.34, trim)
    for s in (-1, 1):
        m.beam((cx + tx * s * hw + nx * order, cy + ty * s * hw + ny * order, z0),
               (cx + tx * s * hw + nx * order, cy + ty * s * hw + ny * order, spring),
               0.28 if lod == 0 else 0.36, trim)
    if sill and w >= 2.0:
        _wall_block(m, cx, cy, -hw - 0.45, hw + 0.45, tx, ty, nx, ny, 0.02, 0.55,
                    z0 - 0.34, z0, trim)
    if mullion and lod == 0 and w >= 2.4:
        _wall_block(m, cx, cy, -0.10, 0.10, tx, ty, nx, ny, 0.04, 0.34,
                    z0, z0 + h * 0.86, trim)
        if transom and h >= 10.0:
            _wall_block(m, cx, cy, -hw, hw, tx, ty, nx, ny, 0.04, 0.30,
                        z0 + h * 0.48, z0 + h * 0.58, trim)


def _pointed_lancet(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod):
    _fenestration(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod,
                  mullion=False, transom=False)


def _pinnacle(m, cx, cy, z0, r, h, mat, lod, *, crockets=True):
    section(m, cx, cy, [
        (z0, r), (z0 + h * 0.35, r * 0.84), (z0 + h, 0.06),
    ], mat, (6, 4, 4)[lod], math.pi / 4.0)
    if crockets and lod == 0:
        for k in (0, 2):
            a = math.tau * k / 4 + math.pi / 4.0
            rr = r * 0.55
            m.block(cx + math.cos(a) * rr, cy + math.sin(a) * rr,
                    z0 + h * 0.58 - 0.14, 0.28, 0.28, 0.34, mat)


def _stepped_buttress(m, cx, cy, nx, ny, z_top, mats, lod, *, width=1.25, depth=1.7):
    stone = mats["stone_dark"]
    trim = mats["trim"]
    if nx:
        x0, x1 = sorted((cx - nx * 0.35, cx + nx * depth))
        y0, y1 = cy - width / 2, cy + width / 2
    else:
        y0, y1 = sorted((cy - ny * 0.35, cy + ny * depth))
        x0, x1 = cx - width / 2, cx + width / 2
    _box(m, x0, x1, y0, y1, BASE, z_top - 7.0, stone)
    if nx:
        x0, x1 = sorted((cx - nx * 0.30, cx + nx * (depth - 0.55)))
    else:
        y0, y1 = sorted((cy - ny * 0.30, cy + ny * (depth - 0.55)))
    _box(m, x0, x1, y0, y1, z_top - 7.0, z_top - 2.5, stone)
    if nx:
        x0, x1 = sorted((cx - nx * 0.25, cx + nx * 0.75))
    else:
        y0, y1 = sorted((cy - ny * 0.25, cy + ny * 0.75))
    _box(m, x0, x1, y0, y1, z_top - 2.5, z_top, trim)
    if lod == 0:
        _box(m, x0 - 0.18, x1 + 0.18, y0 - 0.18, y1 + 0.18, z_top - 7.3, z_top - 6.8, trim)
        _box(m, x0 - 0.14, x1 + 0.14, y0 - 0.14, y1 + 0.14, z_top - 2.8, z_top - 2.35, trim)
        _pinnacle(m, 0.5 * (x0 + x1), 0.5 * (y0 + y1), z_top - 0.2,
                  0.78, 5.8 if z_top < 20.0 else 7.8, trim, lod)


def _clock(m, cx, cy, z, r, nx, ny, mats, lod):
    """A gilded/white clock dial with a stone ring and iron hands."""
    tx, ty = -ny, nx
    face = mats["clock_face"]
    ring = mats["gold"]
    hand = mats["clock_hand"]
    n = 20 if lod == 0 else 12
    pts = [(cx + tx * r * math.cos(math.tau * i / n) + nx * 0.10,
            cy + ty * r * math.cos(math.tau * i / n) + ny * 0.10,
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], face)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        m.beam(a, b, 0.22, ring)
    hub = (cx + nx * 0.18, cy + ny * 0.18, z)
    m.beam(hub, (cx + tx * r * 0.72 + nx * 0.20, cy + ty * r * 0.72 + ny * 0.20, z), 0.16, hand)
    m.beam(hub, (cx + tx * r * 0.15 + nx * 0.20, cy + ty * r * 0.15 + ny * 0.20,
                z + r * 0.55), 0.14, hand)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *,
                  hip_east=0.0, seam=None, ridge=None):
    ym = 0.5 * (y0 + y1)
    xr1 = x1 - hip_east
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (xr1, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1)], mat_gable)
    m.add_faces(st, [(3, 4, 5)], mat_roof if hip_east > 0.05 else mat_gable)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mat_roof)
    if seam is not None:
        for t in (0.24, 0.50, 0.76):
            zs = z_eave + (z_ridge - z_eave) * t
            for ye, sgn in ((y0, -1), (y1, 1)):
                y = ye + (ym - ye) * t
                m.beam((x0 + 0.6, y, zs + 0.07), (xr1 - 0.6, y, zs + 0.07),
                       0.12, seam)
        m.beam((x0, ym, z_ridge + 0.07), (xr1, ym, z_ridge + 0.07),
               0.34 if ridge is None else ridge, seam)


def _shed_roof_y(m, x0, x1, y_low, y_high, z_low, z_high, mat_roof, seam=None):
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
    if seam is not None:
        for t in (0.30, 0.62):
            y = y_low + (y_high - y_low) * t
            z = z_low + (z_high - z_low) * t
            m.beam((x0 + 0.5, y, z + 0.06), (x1 - 0.5, y, z + 0.06), 0.10, seam)


def _build_tower(m, cx, cy, is_north, mats, lod):
    """Square 5-stage Gothic tower + octagonal belfry drum + 4 gablets + steep spire."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]
    spire_mat = mats["spire_north"] if is_north else mats["spire_south"]
    gold = mats["gold"]

    w = 8.75
    hw = w * 0.5
    _box(m, cx - hw - 0.35, cx + hw + 0.35, cy - hw - 0.35, cy + hw + 0.35, BASE, 2.6, dark_st)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 2.6, 28.0, stone)
    _box(m, cx - hw + 0.25, cx + hw - 0.25, cy - hw + 0.25, cy + hw - 0.25, 28.0, 47.6, stone)

    sgn_y = 1.0 if is_north else -1.0
    # Stepped corner buttresses on the west face.
    for by in (cy - hw + 0.65, cy + hw - 0.65):
        _box(m, cx - hw - 2.0, cx - hw + 0.2, by - 0.68, by + 0.68, BASE, 25.0, dark_st)
        _box(m, cx - hw - 1.55, cx - hw + 0.2, by - 0.58, by + 0.58, 25.0, 35.5, trim)
        _box(m, cx - hw - 1.05, cx - hw + 0.2, by - 0.48, by + 0.48, 35.5, 44.0, trim)
        _pinnacle(m, cx - hw - 1.7, by, 44.0, 0.82, 9.0, trim, lod)
    _box(m, cx - hw + 0.6, cx - hw + 1.9, cy + sgn_y * (hw - 0.2), cy + sgn_y * (hw + 1.9),
         BASE, 25.0, dark_st)
    n_st = (10, 8, 6)[lod]
    section(m, cx + 1.75, cy + sgn_y * (hw + 0.75), [(BASE, 1.45), (27.5, 1.40), (32.5, 0.12)],
            dark_st, n_st)

    for sz in (13.5, 20.8, 28.0, 37.8, 46.8):
        pad = 0.38 if sz < 46.0 else 0.75
        hh = 0.65 if sz < 46.0 else 1.25
        _box(m, cx - hw - pad, cx + hw + pad, cy - hw - pad, cy + hw + pad, sz, sz + hh, trim)

    # Openwork stone gallery parapet: base/top rails and balusters.
    gpad = 0.60
    gx0, gx1 = cx - hw - gpad, cx + hw + gpad
    gy0, gy1 = cy - hw - gpad, cy + hw + gpad
    _box(m, gx0, gx1, gy0, gy1, 47.6, 48.15, trim)
    _box(m, gx0, gx1, gy0, gy1, 49.05, 49.45, trim)
    if lod < 2:
        n_bal = 10 if lod == 0 else 5
        for side in range(4):
            for k in range(n_bal):
                t = (k + 0.5) / n_bal
                if side == 0:
                    bx, by = gx0 + (gx1 - gx0) * t, gy0 + 0.16
                elif side == 1:
                    bx, by = gx0 + (gx1 - gx0) * t, gy1 - 0.16
                elif side == 2:
                    bx, by = gx0 + 0.16, gy0 + (gy1 - gy0) * t
                else:
                    bx, by = gx1 - 0.16, gy0 + (gy1 - gy0) * t
                m.block(bx, by, 48.15, 0.22, 0.22, 0.90, trim)

    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            fx = cx + nx * (hw - 0.22)
            fy = cy + ny * (hw - 0.22)
            tx, ty = -ny, nx
            _fenestration(m, fx, fy, 38.8, 4.4, 7.2, nx, ny, void, trim, lod,
                          order=0.26, mullion=True, transom=True)
            if lod == 0:
                for off_u in (-1.1, 1.1):
                    m.beam((fx + tx * off_u + nx * 0.14, fy + ty * off_u + ny * 0.14, 38.8),
                           (fx + tx * off_u + nx * 0.14, fy + ty * off_u + ny * 0.14, 45.4),
                           0.16, trim, sides=4)
            if nx == -1 or ny == sgn_y:
                _fenestration(m, cx + nx * hw, cy + ny * hw, 5.2, 2.2, 6.2, nx, ny,
                              void, trim, lod, mullion=False)
                _fenestration(m, cx + nx * hw, cy + ny * hw, 15.0, 1.9, 4.6, nx, ny,
                              void, trim, lod, mullion=False)
                _fenestration(m, cx + nx * hw, cy + ny * hw, 22.0, 2.0, 4.8, nx, ny,
                              void, trim, lod, mullion=False)
                _fenestration(m, cx + nx * (hw - 0.22), cy + ny * (hw - 0.22), 29.8,
                              2.6, 6.4, nx, ny, void, trim, lod, mullion=True)

    # Octagonal upper stone belfry drum and clock dials.
    n_oct = 8
    section(m, cx, cy, [(48.8, 3.65), (58.6, 3.45)], stone, n_oct, math.pi / 8.0)
    section(m, cx, cy, [(58.4, 3.72), (59.2, 3.72)], trim, n_oct, math.pi / 8.0)
    if lod < 2:
        _clock(m, cx - 3.44, cy, 54.0, 1.55, -1, 0, mats, lod)
        for k in range(4):
            a = math.tau * k / 4
            _fenestration(m, cx + 3.34 * math.cos(a), cy + 3.34 * math.sin(a),
                          50.0, 1.7, 6.2, math.cos(a), math.sin(a),
                          void, trim, lod, order=0.20, mullion=False)
        for sx in (-1, 1):
            for sy in (-1, 1):
                px = cx + sx * 3.35
                py = cy + sy * 3.35
                section(m, px, py, [(48.8, 0.85), (54.2, 0.72), (58.5, 0.08)],
                        trim, 4, math.pi / 4.0)
                _pinnacle(m, px, py, 58.2, 0.45, 3.6, trim, lod)

    # Four sharp Wimperg gablets around the octagon base of the spire.
    for k in range(4):
        ang = k * math.pi * 0.5
        ca, sa = math.cos(ang), math.sin(ang)
        tx, ty = -sa, ca
        gx, gy = cx + ca * 3.3, cy + sa * 3.3
        g_pts = [
            (gx - tx * 1.85, gy - ty * 1.85, 55.0),
            (gx + tx * 1.85, gy + ty * 1.85, 55.0),
            (gx + ca * 0.15, gy + sa * 0.15, 64.2),
            (cx + ca * 1.8, cy + sa * 1.8, 63.5),
            (cx + ca * 1.8 - tx * 1.6, cy + sa * 1.8 - ty * 1.6, 55.0),
            (cx + ca * 1.8 + tx * 1.6, cy + sa * 1.8 + ty * 1.6, 55.0),
        ]
        m.add(g_pts, [(0, 1, 2), (5, 4, 3), (0, 2, 3, 4), (1, 5, 3, 2)],
              spire_mat if lod == 2 else trim)
        if lod < 2:
            _fenestration(m, cx + ca * 3.42, cy + sa * 3.42, 51.0, 1.6, 5.2,
                          ca, sa, void, trim, lod, order=0.20, mullion=False)
            if lod == 0:
                for u in (-1.2, -0.4, 0.4, 1.2):
                    m.block(gx + tx * u + ca * 0.10, gy + ty * u + sa * 0.10,
                            56.0 + (1.0 - abs(u) / 1.85) * 7.5, 0.26, 0.26, 0.32, trim)

    # Steep octagonal copper spire with arris ribs, collar and gilt finial.
    apex = 81.0 if is_north else 80.5
    spire_top = apex - 2.3
    section(m, cx, cy, [
        (58.8, 3.35), (65.5, 2.25), (72.5, 1.25), (spire_top, 0.24),
    ], spire_mat, n_oct, math.pi / 8.0)
    if is_north and lod < 2:
        section(m, cx, cy, [(67.0, 2.15), (68.0, 2.05)], mats["spire_south"],
                n_oct, math.pi / 8.0)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            ca, sa = math.cos(a), math.sin(a)
            m.beam((cx + 3.15 * ca, cy + 3.15 * sa, 59.4),
                   (cx + 0.38 * ca, cy + 0.38 * sa, spire_top - 0.2),
                   0.20, mats["seam"])
            if lod == 0:
                for t in (0.30, 0.55, 0.78):
                    rr = 3.15 + (0.38 - 3.15) * t
                    m.block(cx + ca * (rr + 0.12), cy + sa * (rr + 0.12),
                            (59.4 + (spire_top - 0.2 - 59.4) * t) - 0.10,
                            0.24, 0.24, 0.28, mats["seam"])
    section(m, cx, cy, [
        (spire_top - 0.1, 0.16), (spire_top + 0.55, 0.48),
        (spire_top + 1.10, 0.14), (apex, 0.05),
    ], gold, (8, 6, 4)[lod])


def _plinth_ring(m, mats):
    trim = mats["trim"]
    pad = 0.26
    _box(m, -45.75 - pad, -37.0, YC - 5.6 - pad, YC + 5.6 + pad, BASE, 2.0, trim)
    _box(m, -37.0, 14.2, YC - 6.1 - pad, YC + 6.1 + pad, BASE, 2.0, trim)
    _box(m, -37.0, 14.0, -15.72 - pad, YC - 6.0 + pad, BASE, 2.0, trim)
    _box(m, -37.0, 14.0, YC + 6.0 - pad, 16.75 + pad, BASE, 2.0, trim)
    _box(m, 13.8 - pad, 32.0, -16.15 - pad, 17.25 + pad, BASE, 2.0, trim)
    _box(m, 3.5, 13.1, -20.1 - pad, -15.6 + pad, BASE, 2.0, trim)
    _box(m, -3.8, 13.1, 16.6 - pad, 21.15 + pad, BASE, 2.0, trim)


def build(m, lod):
    # Calibrated Franconian Keuper sandstone (warm honey-ochre at noon).
    mats = {
        "stone": material("LorenzSandstone", (0.330, 0.255, 0.175), 0.90),
        "stone_dark": material("LorenzDarkStone", (0.225, 0.170, 0.115), 0.93),
        "trim": material("LorenzTrimStone", (0.405, 0.315, 0.210), 0.88),
        "tile": material("LorenzClayTile", (0.340, 0.085, 0.024), 0.86),
        "seam": material("LorenzTileSeam", (0.185, 0.060, 0.030), 0.90),
        "patch": material("LorenzTarPatch1944", (0.085, 0.080, 0.072), 0.94),
        "patch_wood": material("LorenzPatchTimber", (0.140, 0.095, 0.060), 0.92),
        "spire_south": material("LorenzCopperSouth", (0.140, 0.340, 0.250), 0.54, metallic=0.32),
        "spire_north": material("LorenzCopperNorth", (0.240, 0.290, 0.200), 0.48, metallic=0.45),
        "gold": material("LorenzGiltFinial", (0.720, 0.560, 0.180), 0.30, metallic=0.85),
        "clock_face": material("LorenzClockFace", (0.780, 0.740, 0.610), 0.55, double_sided=True),
        "clock_hand": material("LorenzClockHand", (0.055, 0.052, 0.048), 0.60),
        "void": material("LorenzDarkVoid", (0.040, 0.040, 0.050), 0.85, double_sided=True),
    }
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    tile = mats["tile"]
    seam = mats["seam"]
    patch = mats["patch"]
    void = mats["void"]

    # --- 1. Twin West Towers ---
    _build_tower(m, -41.35, YC + 9.93, True, mats, lod)
    _build_tower(m, -41.35, YC - 9.93, False, mats, lod)

    # --- 2. Central West Facade Bay (Portal + 9 m Rose Window + Tracery Gable) ---
    xf = -45.75
    _box(m, xf, -37.0, YC - 5.6, YC + 5.6, BASE, 25.5, stone)
    _fenestration(m, xf, YC, 0.2, 7.6, 12.5, -1, 0, void, trim, lod,
                  order=0.45, mullion=False)
    if lod < 2:
        # Nested archivolts and jamb orders.
        for order, dz in ((0.58, 0.0), (0.84, 0.65), (1.08, 1.25)):
            arc = _arch_u(3.8 + dz * 0.25, 6.6 + dz, 12.9 + dz, 4)
            for a, b in zip(arc, arc[1:]):
                m.beam((xf - order, YC + a[0], a[1]), (xf - order, YC + b[0], b[1]),
                       0.28, trim)
            for s in (-1, 1):
                m.beam((xf - order, YC + s * (3.8 + dz * 0.25), 0.2),
                       (xf - order, YC + s * (3.8 + dz * 0.25), 6.6 + dz),
                       0.28, trim)
        # Tympanum figures in five niches.
        for k in range(5):
            u = -2.8 + k * 1.4
            m.block(xf - 0.42, YC + u, 8.0, 0.55, 0.55, 2.2, trim)
            m.block(xf - 0.38, YC + u, 10.1, 0.70, 0.70, 0.55, trim)
        # Sculpted portal gable, kept below the rose-window sill (16.0 m).
        gx0, gx1 = xf - 1.55, xf - 0.15
        m.prism([(gx0, YC - 4.6, 12.6), (gx0, YC + 4.6, 12.6), (gx0, YC, 15.8)],
                [(gx1, YC - 4.6, 12.6), (gx1, YC + 4.6, 12.6), (gx1, YC, 15.8)], trim)
        for u in (-3.8, -2.6, -1.4, 1.4, 2.6, 3.8):
            m.block(xf - 1.62, YC + u, 12.75 + (1.0 - abs(u) / 4.6) * 2.9,
                    0.34, 0.36, 0.34, trim)
        _pinnacle(m, xf - 1.0, YC, 15.55, 0.55, 3.0, trim, lod)
        # Traceried lintel course below the gable.
        _box(m, xf - 0.55, xf + 0.15, YC - 5.5, YC + 5.5, 12.2, 12.9, trim)
        for k in range(7):
            m.block(xf - 0.64, YC - 4.6 + k * 1.53, 12.3, 0.22, 0.28, 0.6, dark_st)
    # Steps into the west portal.
    for i in range(3):
        _box(m, xf - 2.2 + i * 0.6, xf, YC - 4.6, YC + 4.6, 0.0, 0.38 + i * 0.30, trim)

    # Iconic 9 m diameter West Rose Window.
    n_rose = (32, 18, 10)[lod]
    rz = 20.5
    rr = 4.45
    rose_pts = [(xf - 0.08, YC + rr * math.cos(math.tau * i / n_rose),
                 rz + rr * math.sin(math.tau * i / n_rose)) for i in range(n_rose)]
    m.add(rose_pts, [tuple(reversed(range(n_rose)))], void)
    if lod < 2:
        for i in range(n_rose):
            j = (i + 1) % n_rose
            a, b = rose_pts[i], rose_pts[j]
            m.beam((a[0] - 0.10, a[1], a[2]), (b[0] - 0.10, b[1], b[2]), 0.34, trim)
        n_spokes = 16 if lod == 0 else 8
        for i in range(n_spokes):
            ang = math.tau * i / n_spokes
            m.beam((xf - 0.16, YC, rz),
                   (xf - 0.16, YC + rr * 0.96 * math.cos(ang),
                    rz + rr * 0.96 * math.sin(ang)), 0.16, trim)
        m.block(xf - 0.20, YC, rz - 0.55, 0.35, 1.1, 1.1, trim)
        # Outer stone annulus and gable balustrade.
        for i in range(n_rose):
            j = (i + 1) % n_rose
            m.beam((xf - 0.30, rose_pts[i][1], rose_pts[i][2]),
                   (xf - 0.30, rose_pts[j][1], rose_pts[j][2]), 0.30, trim)

    # Steep ornate openwork West Tracery Gable.
    g_verts = [
        (xf - 0.15, YC - 5.65, 25.3), (xf - 0.15, YC + 5.65, 25.3), (xf - 0.15, YC, 39.2),
        (xf + 1.85, YC - 5.65, 25.3), (xf + 1.85, YC + 5.65, 25.3), (xf + 1.85, YC, 39.2),
    ]
    m.add(g_verts, [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1)], trim)
    if lod == 0:
        for dy in (-3.6, -2.4, -1.2, 0.0, 1.2, 2.4, 3.6):
            top_z = 39.0 - abs(dy) * (13.6 / 5.65)
            m.beam((xf - 0.28, YC + dy, 25.5), (xf - 0.28, YC + dy, top_z), 0.22, dark_st)
        # Central oculus and crocketed sloping edges.
        oc = 7 if lod == 0 else 5
        pts = [(xf - 0.34, YC + 1.05 * math.cos(math.tau * i / oc),
                31.4 + 1.05 * math.sin(math.tau * i / oc)) for i in range(oc)]
        m.add(pts, [tuple(range(oc))], void)
        for i in range(oc):
            m.beam(pts[i], pts[(i + 1) % oc], 0.16, trim)
        for u in (-4.4, -3.2, -2.0, 2.0, 3.2, 4.4):
            m.block(xf - 0.28, YC + u, 25.8 + (1.0 - abs(u) / 5.65) * 12.8,
                    0.30, 0.30, 0.36, trim)
    section(m, xf + 0.4, YC, [(38.8, 0.72), (40.2, 0.52), (44.2, 0.05)],
            mats["spire_south"], 6)

    # --- 3. Basilican Nave & Side Aisles ---
    _box(m, -37.0, 14.2, YC - 6.1, YC + 6.1, BASE, 24.5, stone)
    _gable_roof_x(m, -37.2, 14.4, YC - 6.5, YC + 6.5, 24.4, 38.6, tile, stone,
                  seam=seam)
    _box(m, -37.0, 14.0, -15.72, YC - 6.0, BASE, 13.6, stone)
    _box(m, -37.0, 14.0, YC + 6.0, 16.75, BASE, 13.6, stone)
    _shed_roof_y(m, -37.0, 14.0, -15.95, YC - 5.9, 13.5, 17.8, tile, seam=seam)
    _shed_roof_y(m, -37.0, 14.0, 16.95, YC + 5.9, 13.5, 17.8, tile, seam=seam)

    bay_xs = [-32.5, -26.0, -19.5, -13.0, -6.5, 0.0, 6.5]
    for bx in bay_xs:
        if lod < 2:
            _fenestration(m, bx, YC - 6.1, 17.4, 2.2, 5.4, 0, -1, void, trim, lod,
                          mullion=False)
            _fenestration(m, bx, YC + 6.1, 17.4, 2.2, 5.4, 0, 1, void, trim, lod,
                          mullion=False)
            _fenestration(m, bx, -15.72, 4.0, 2.6, 8.0, 0, -1, void, trim, lod,
                          mullion=True)
            _fenestration(m, bx, 16.75, 4.0, 2.6, 8.0, 0, 1, void, trim, lod,
                          mullion=True)
        _stepped_buttress(m, bx - 3.1, -15.72, 0, -1, 13.2, mats, lod,
                          width=1.0, depth=1.2)
        _stepped_buttress(m, bx - 3.1, 16.75, 0, 1, 13.2, mats, lod,
                          width=1.0, depth=1.2)

    # --- 4. North Sacristy & South Vestibule Chapel ---
    _box(m, -3.8, 13.1, 16.6, 21.15, BASE, 13.2, stone)
    _gable_roof_x(m, -4.0, 13.3, 16.4, 21.3, 13.1, 18.2, tile, stone, seam=seam)
    if lod < 2:
        for wx in (-0.5, 4.5, 9.5):
            _fenestration(m, wx, 21.15, 5.0, 2.0, 5.6, 0, 1, void, trim, lod,
                          mullion=False)
    _box(m, 3.5, 13.1, -20.1, -15.6, BASE, 12.8, stone)
    _box(m, 6.2, 10.6, -21.18, -19.8, BASE, 12.8, stone)
    _gable_roof_x(m, 3.4, 13.2, -20.6, -15.5, 12.7, 17.6, tile, stone, seam=seam)

    # --- 5. Monumental Late-Gothic Hall Choir ---
    _box(m, 14.0, 32.0, -15.70, 16.83, BASE, 26.6, stone)
    apse_pts = [
        (31.5, -15.70), (38.51, -14.49), (44.35, -10.10), (47.50, -3.57),
        (47.64, 3.63), (44.73, 10.15), (39.35, 14.87), (32.42, 16.89),
        (31.5, 16.83),
    ]
    m.prism([(x, y, BASE) for x, y in apse_pts],
            [(x, y, 26.6) for x, y in apse_pts], stone)
    m.prism([(x, y, 26.2) for x, y in apse_pts],
            [(x, y, 27.1) for x, y in apse_pts], trim)
    _box(m, 13.8, 32.2, -16.1, 17.2, 26.2, 27.1, trim)

    _gable_roof_x(m, 13.8, 32.0, -16.15, 17.25, 26.8, 44.8, tile, stone, seam=seam)
    ridge_pt = (32.0, YC, 44.8)
    eave_ring = [(x, y, 26.8) for x, y in apse_pts[:8]]
    st = len(m.verts)
    m.verts.extend(eave_ring + [ridge_pt])
    apex_i = len(eave_ring)
    m.add_faces(st, [(i, i + 1, apex_i) for i in range(len(eave_ring) - 1)], tile)
    for i in range(len(eave_ring) - 1):
        a, b = eave_ring[i], eave_ring[i + 1]
        m.beam((a[0] + (ridge_pt[0] - a[0]) * 0.08, a[1] + (ridge_pt[1] - a[1]) * 0.08,
                26.9 + (44.8 - 26.8) * 0.08),
               (a[0] + (ridge_pt[0] - a[0]) * 0.94, a[1] + (ridge_pt[1] - a[1]) * 0.94,
                26.9 + (44.8 - 26.8) * 0.94), 0.10, seam)
    # Traceried oculus, coping and cross on the visible choir west gable.
    if lod < 2:
        gx = 13.72
        oc = (20, 12, 8)[lod]
        pts = [(gx, YC + 1.35 * math.cos(math.tau * i / oc),
                40.9 + 1.35 * math.sin(math.tau * i / oc)) for i in range(oc)]
        m.add(pts, [tuple(range(oc))], void)
        for i in range(oc):
            m.beam(pts[i], pts[(i + 1) % oc], 0.22, trim)
        for s in (-1, 1):
            m.beam((gx, YC + s * 16.3, 27.2), (gx, YC, 44.6), 0.34, trim)
        m.beam((gx, YC, 44.6), (gx, YC, 47.4), 0.20, mats["gold"])
        m.beam((gx, YC - 0.7, 46.7), (gx, YC + 0.7, 46.7), 0.18, mats["gold"])

    # Central ridge turret (Dachreiter) on the hall-choir ridge.
    if lod < 2:
        tx, ty = 25.0, YC
        _box(m, tx - 1.25, tx + 1.25, ty - 1.25, ty + 1.25, 44.0, 46.2, stone)
        section(m, tx, ty, [(46.2, 1.20), (48.6, 1.05)], stone, 8, math.pi / 8.0)
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            m.block(tx + 1.02 * math.cos(a), ty + 1.02 * math.sin(a), 46.6,
                    0.22, 0.22, 1.5, void)
        section(m, tx, ty, [(48.6, 1.10), (50.6, 0.06)], mats["spire_south"],
                8, math.pi / 8.0)
        section(m, tx, ty, [(50.4, 0.10), (51.2, 0.04)], mats["gold"], 6)

    # Mid-1944 wartime detail: dark tar-paper/timber emergency repair patch,
    # 10/11 Aug 1943 aerial mine hit on the SE hall-choir roof slope.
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
        # Batten border so the patch reads as an emergency repair, not a void.
        for py, zf in ((py0, pz0), (py1, pz1)):
            m.beam((x0p, py, zf + 0.17), (x1p, py, zf + 0.17), 0.12, mats["patch_wood"])
        for px in (x0p, x1p):
            m.beam((px, py0, pz0 + 0.17), (px, py1, pz1 + 0.17), 0.12, mats["patch_wood"])

    # Hall Choir stepped buttresses, gablets, finials and deep lancets.
    for bx in (19.5, 25.1, 31.3):
        _stepped_buttress(m, bx, -15.70, 0, -1, 25.8, mats, lod, width=1.3, depth=1.9)
        _stepped_buttress(m, bx, 16.83, 0, 1, 25.8, mats, lod, width=1.3, depth=1.9)
        for sgn in (-1, 1):
            yw = -15.70 if sgn < 0 else 16.83
            if lod < 2:
                for wx in (bx - 2.8,):
                    _fenestration(m, wx, yw, 3.8, 3.2, 8.6, 0, sgn, void, trim, lod,
                                  mullion=True, transom=True)
                    _fenestration(m, wx, yw, 14.5, 3.2, 10.6, 0, sgn, void, trim, lod,
                                  mullion=True, transom=True)
            # Gablet and finial at the buttress head.
            if lod == 0:
                gy = yw + sgn * 1.3
                m.prism([(bx - 1.35, gy, 25.6), (bx + 1.35, gy, 25.6), (bx, gy, 28.6)],
                        [(bx - 1.35, gy + sgn * 0.55, 25.6), (bx + 1.35, gy + sgn * 0.55, 25.6),
                         (bx, gy + sgn * 0.55, 28.6)], trim)
                _pinnacle(m, bx, gy + sgn * 0.3, 28.4, 0.45, 3.2, trim, lod, crockets=False)

    if lod < 2:
        for i in range(len(apse_pts) - 2):
            p0, p1 = apse_pts[i], apse_pts[i + 1]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            seg_l = math.hypot(dx, dy)
            if seg_l < 1.0:
                continue
            nx, ny = dy / seg_l, -dx / seg_l
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            _fenestration(m, mx, my, 4.0, min(3.0, seg_l * 0.55), 8.4, nx, ny,
                          void, trim, lod, order=0.24, mullion=True)
            _fenestration(m, mx, my, 14.5, min(3.0, seg_l * 0.55), 10.6, nx, ny,
                          void, trim, lod, order=0.24, mullion=True)
            if i < len(apse_pts) - 3:
                m.beam((p1[0] + nx * 0.75, p1[1] + ny * 0.75, BASE),
                       (p1[0] + nx * 0.75, p1[1] + ny * 0.75, 25.5),
                       1.35, dark_st, sides=4)
                if lod == 0:
                    _pinnacle(m, p1[0] + nx * 0.75, p1[1] + ny * 0.75,
                              25.5, 0.62, 4.2, trim, lod, crockets=False)

    # Apse plinth band following the polygonal chevet.
    for i in range(len(apse_pts) - 1):
        p0, p1 = apse_pts[i], apse_pts[i + 1]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        seg = math.hypot(dx, dy)
        if seg < 1.0:
            continue
        nx, ny = dy / seg, -dx / seg
        m.prism([(p0[0] + nx * 0.16, p0[1] + ny * 0.16, BASE),
                 (p1[0] + nx * 0.16, p1[1] + ny * 0.16, BASE),
                 (p1[0] + nx * 0.48, p1[1] + ny * 0.48, BASE),
                 (p0[0] + nx * 0.48, p0[1] + ny * 0.48, BASE)],
                [(p0[0] + nx * 0.16, p0[1] + ny * 0.16, 2.0),
                 (p1[0] + nx * 0.16, p1[1] + ny * 0.16, 2.0),
                 (p1[0] + nx * 0.48, p1[1] + ny * 0.48, 2.0),
                 (p0[0] + nx * 0.48, p0[1] + ny * 0.48, 2.0)], trim)

    _plinth_ring(m, mats)


export("nuremberg-st-lorenz", SIZE, build, grade=(0.0, YC))
