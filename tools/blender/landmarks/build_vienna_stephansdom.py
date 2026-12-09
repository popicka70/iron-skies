"""St. Stephen's Cathedral (Stephansdom), Vienna — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Gothic-Romanesque metropolitan cathedral of Vienna in weathered St. Margarethen
limestone (13th-c. Romanesque west front with Riesentor and twin 65 m
Heidentuerme, 14th-c. Albertine Hall Choir, monumental 60 m steep mosaic glazed-
tile nave roof with side gables, 136.7 m Gothic South Tower 'Steffl' completed
1433, and unfinished 68.3 m North Tower capped with a 1578 green copper
Renaissance cupola). Published dimensions: ~107 m length, ~70 m across towers
(~39 m nave width), 136.7 m south spire, 68.3 m north cupola, 60.0 m nave roof
ridge.

Mid-1944 state:
- Standing completely intact in mid-1944 (the cathedral escaped earlier 1944
  air raids; the catastrophic roof fire that destroyed the medieval timber roof
  truss and shattered the Pummerin bell occurred on 11-12 April 1945 during the
  Battle of Vienna). Weathered pre-cleaning soot-toned Viennese limestone with
  its unmistakable zigzag patterned glazed-tile roof (modelled directly as
  geometric chevron bands, zero textures).

OSM anchor: way/212496461 in austria-261201.osm.pbf (5,830.8 m2, oriented
envelope 112.119 x 73.240 m, +X bearing 110.3697 deg ESE toward the triple-
apsed Albertine east choir, -X WNW Romanesque west front, -Y Steffl 136.7 m
south tower, +Y 68.3 m north tower).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 178.82 m
MSL, local urban DSM span 14.44 m from 176.01 to 190.45 m). Deep -16.0 m stone
footings keep every buttress grounded without lifting the nave onto the DSM
bump at the west corner.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (112.119, 73.240)
BASE = -16.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _wall_block(m, cx, cy, u0, u1, tx, ty, nx, ny, off0, off1, z0, z1, mat):
    """Block in a wall frame: u along the tangent, offset along the normal."""
    plan = []
    for u, o in ((u0, off0), (u1, off0), (u1, off1), (u0, off1)):
        plan.append((cx + tx * u + nx * o, cy + ty * u + ny * o, 0.0))
    lo = [(x, y, z0) for x, y, _ in plan]
    hi = [(x, y, z1) for x, y, _ in plan]
    m.prism(lo, hi, mat)


def _arch_u(u_half, spring, apex, n=5):
    """Two-centred pointed arch outline from +u spring over the apex to -u."""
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
    """Deep pointed Gothic opening: dark panel, reveal jambs, moulded surround."""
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
    # Reveal jambs make the panel sit at the back of a real recess.
    if w >= 2.4:
        _wall_block(m, cx, cy, -hw - 0.30, -hw, tx, ty, nx, ny, 0.02, order,
                    z0, spring, trim)
        _wall_block(m, cx, cy, hw, hw + 0.30, tx, ty, nx, ny, 0.02, order,
                    z0, spring, trim)
    # Moulded arch surround.
    for a, b in zip(arc, arc[1:]):
        m.beam((cx + tx * a[0] + nx * order, cy + ty * a[0] + ny * order, a[1]),
               (cx + tx * b[0] + nx * order, cy + ty * b[0] + ny * order, b[1]),
               0.26 if lod == 0 else 0.34, trim)
    # Vertical outer jambs.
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


def _add_mosaic_gable_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mats, lod, *,
                           hip_east=0.0, bands=8, waves=8):
    """Steep Stephansdom roof with geometric diamond/chevron glazed-tile bands."""
    ym = 0.5 * (y0 + y1)
    xr1 = x1 - hip_east
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (xr1, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1)], mats["stone"])
    m.add_faces(st, [(3, 4, 5)], mats["tile_dark"] if hip_east > 0.5 else mats["stone"])
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mats["tile_dark"])

    if lod == 2:
        return
    palette = [mats["tile_green"], mats["tile_gold"], mats["tile_cream"],
               mats["tile_green"], mats["tile_dark"], mats["tile_cream"],
               mats["tile_gold"], mats["tile_green"]]
    n_w = waves if lod == 0 else max(3, waves // 2)
    n_b = bands if lod == 0 else max(3, bands // 2)
    x_len = xr1 - x0 - 1.0
    xs = [x0 + 0.5 + x_len * (i / (2 * n_w)) for i in range(2 * n_w + 1)]
    amp = 0.115  # zigzag amplitude in slope-t parameter

    for side in (-1, 1):
        y_edge = y0 if side < 0 else y1
        dy = ym - y_edge
        dz = z_ridge - z_eave
        ln = math.hypot(dy, dz)
        ny_o = (-dz / ln) * (1.0 if side < 0 else -1.0)
        nz_o = abs(dy) / ln
        off = 0.16

        for b in range(n_b):
            t0 = 0.045 + 0.89 * (b / n_b)
            t1 = 0.045 + 0.89 * ((b + 0.60) / n_b)
            for i in range(2 * n_w):
                xa, xb = xs[i], xs[i + 1]
                da = amp if (i % 2 == 0) else -amp
                db = amp if ((i + 1) % 2 == 0) else -amp
                ta0 = max(0.01, min(0.98, t0 + da))
                ta1 = max(0.02, min(0.99, t1 + da))
                tb0 = max(0.01, min(0.98, t0 + db))
                tb1 = max(0.02, min(0.99, t1 + db))

                def pt(x, t):
                    yy = y_edge + (ym - y_edge) * t + ny_o * off
                    zz = z_eave + (z_ridge - z_eave) * t + nz_o * off
                    return (x, yy, zz)

                quad = [pt(xa, ta0), pt(xb, tb0), pt(xb, tb1), pt(xa, ta1)]
                bmat = palette[(b + (i // 2)) % len(palette)]
                m.add(quad, [(0, 1, 2, 3) if side < 0 else (1, 0, 3, 2)], bmat)


def _spire_crockets(m, cx, cy, z0, r0, z1, r1, mat, lod):
    """Crocket studs along the eight Steffl spire ribs."""
    if lod != 0:
        return
    for k in range(8):
        a = math.tau * k / 8 + math.pi / 8.0
        ca, sa = math.cos(a), math.sin(a)
        for t in (0.08, 0.17, 0.27, 0.38, 0.50, 0.62, 0.74, 0.85):
            rr = r0 + (r1 - r0) * t + 0.22
            z = z0 + (z1 - z0) * t
            m.block(cx + ca * rr, cy + sa * rr, z - 0.16, 0.34, 0.34, 0.40, mat)


def _build_steffl(m, cx, cy, mats, lod):
    """Iconic 136.7 m Gothic South Tower ('Steffl', 1359-1433)."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]
    gold = mats["gold"]

    hw = 7.75
    _box(m, cx - hw - 0.5, cx + hw + 0.5, cy - hw - 0.5, cy + hw + 0.5, BASE, 4.0, dark_st)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 4.0, 61.5, stone)

    # Corner stepped buttress piers and intermediate vertical ribs
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx, by = cx + sx * (hw - 0.4), cy + sy * (hw - 0.4)
            _box(m, bx - 1.5, bx + 1.5, by - 1.5, by + 1.5, BASE, 30.0, dark_st)
            _box(m, bx - 1.15, bx + 1.15, by - 1.15, by + 1.15, 30.0, 47.0, dark_st)
            _box(m, bx - 0.82, bx + 0.82, by - 0.82, by + 0.82, 47.0, 58.0, dark_st)
            _pinnacle(m, cx + sx * (hw + 0.3), cy + sy * (hw + 0.3), 57.5, 1.55, 16.5, trim, lod)
    # String courses and a traceried gallery band
    for z in (17.5, 30.5, 44.0, 56.0):
        _box(m, cx - hw - 0.45, cx + hw + 0.45, cy - hw - 0.45, cy + hw + 0.45,
             z, z + 0.65, trim)
    # Mid-face buttresses + tall Gothic pointed lancets on all 4 faces
    for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        if lod < 2:
            _fenestration(m, cx + nx * hw, cy + ny * hw, 10.5, 3.6, 16.0,
                          nx, ny, void, trim, lod, mullion=True, transom=True)
            _fenestration(m, cx + nx * hw, cy + ny * hw, 32.0, 3.8, 17.0,
                          nx, ny, void, trim, lod, mullion=True, transom=True)
            tx, ty = -ny, nx
            gx, gy = cx + nx * (hw + 0.2), cy + ny * (hw + 0.2)
            m.add([
                (gx - tx * 5.2, gy - ty * 5.2, 54.0),
                (gx + tx * 5.2, gy + ty * 5.2, 54.0),
                (gx - nx * 1.4, gy - ny * 1.4, 73.5),
            ], [(0, 1, 2)], trim)
            # Crocketed edges and flanking pinnacles on each Wimperg.
            for u in (-4.4, -3.0, -1.6, 1.6, 3.0, 4.4):
                m.block(gx + tx * u + nx * 0.18, gy + ty * u + ny * 0.18,
                        54.3 + (1.0 - abs(u) / 5.2) * 18.0, 0.30, 0.30, 0.38, trim)
            _pinnacle(m, gx - tx * 4.8, gy - ty * 4.8, 59.0, 1.05, 17.0, trim, lod)
            _pinnacle(m, gx + tx * 4.8, gy + ty * 4.8, 59.0, 1.05, 17.0, trim, lod)

    # Octagonal watch-room drum with a pierced traceried bell stage
    section(m, cx, cy, [
        (61.0, 6.95), (71.5, 6.15), (73.0, 6.55), (74.2, 5.75), (83.0, 4.95),
    ], stone, 8, math.pi / 8.0)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            ca, sa = math.cos(a), math.sin(a)
            _fenestration(m, cx + 5.6 * ca, cy + 5.6 * sa, 64.0, 2.3, 10.0,
                          ca, sa, void, trim, lod, order=0.22, mullion=False)
        for k in range(8):
            a = math.tau * k / 8
            _pinnacle(m, cx + 5.25 * math.cos(a), cy + 5.25 * math.sin(a),
                      72.5, 1.05, 16.5, trim, lod)
        # Balustrade at the foot of the great spire.
        for k in range(16):
            a = math.tau * k / 16
            m.block(cx + 4.9 * math.cos(a), cy + 4.9 * math.sin(a),
                    80.6, 0.34, 0.34, 2.1, trim)
        for k in range(16):
            a0 = math.tau * k / 16
            a1 = math.tau * (k + 1) / 16
            m.beam((cx + 4.9 * math.cos(a0), cy + 4.9 * math.sin(a0), 82.6),
                   (cx + 4.9 * math.cos(a1), cy + 4.9 * math.sin(a1), 82.6),
                   0.26, trim)

    # Soaring telescopic octagonal stone spire with collar rings and crockets.
    section(m, cx, cy, [
        (83.0, 4.85), (96.0, 3.45), (110.0, 2.15), (123.0, 1.05),
        (130.5, 0.52), (131.8, 0.88), (132.8, 0.42),
    ], trim, 8, math.pi / 8.0)
    for z, r in ((96.0, 3.45), (110.0, 2.15), (123.0, 1.05)):
        section(m, cx, cy, [(z - 0.22, r + 0.18), (z + 0.22, r + 0.18)],
                dark_st, 8, math.pi / 8.0)
    if lod == 0:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            ca, sa = math.cos(a), math.sin(a)
            m.beam((cx + 4.9 * ca, cy + 4.9 * sa, 83.0),
                   (cx + 0.55 * ca, cy + 0.55 * sa, 130.5), 0.34, stone, sides=4)
        _spire_crockets(m, cx, cy, 84.0, 4.6, 129.0, 0.6, trim, lod)

    # Crowning stone finial flower + gilded Habsburg orb & double cross to 136.7 m.
    section(m, cx, cy, [
        (132.6, 0.25), (133.8, 0.65), (134.8, 0.22), (136.7, 0.06),
    ], gold, (8, 6, 4)[lod])


def _build_north_tower(m, cx, cy, mats, lod):
    """Unfinished 68.3 m North Tower (Adlerturm) with 1578 green copper cupola."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    void = mats["void"]

    hw = 7.6
    _box(m, cx - hw - 0.5, cx + hw + 0.5, cy - hw - 0.5, cy + hw + 0.5, BASE, 4.0, dark_st)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 4.0, 54.0, stone)
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx, by = cx + sx * (hw - 0.4), cy + sy * (hw - 0.4)
            _box(m, bx - 1.4, bx + 1.4, by - 1.4, by + 1.4, BASE, 30.0, dark_st)
            _box(m, bx - 1.05, bx + 1.05, by - 1.05, by + 1.05, 30.0, 53.5, dark_st)
    for z in (18.0, 32.0, 45.0):
        _box(m, cx - hw - 0.4, cx + hw + 0.4, cy - hw - 0.4, cy + hw + 0.4,
             z, z + 0.6, trim)
    # Stone cornice gallery capping the unfinished Gothic shaft.
    _box(m, cx - hw - 0.9, cx + hw + 0.9, cy - hw - 0.9, cy + hw + 0.9, 53.5, 55.6, trim)
    if lod < 2:
        for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            _fenestration(m, cx + nx * hw, cy + ny * hw, 11.0, 3.4, 15.0,
                          nx, ny, void, trim, lod, mullion=True)
            _fenestration(m, cx + nx * hw, cy + ny * hw, 31.0, 3.6, 16.0,
                          nx, ny, void, trim, lod, mullion=True)
        for sx in (-1, 1):
            for sy in (-1, 1):
                _pinnacle(m, cx + sx * (hw + 0.2), cy + sy * (hw + 0.2), 55.5, 1.0, 6.5, trim, lod)

    # Hans Saphoy's 1578 Renaissance green-copper onion cupola on an open lantern.
    n_c = (20, 12, 8)[lod]
    section(m, cx, cy, [
        (55.5, 6.35), (56.4, 6.65), (57.6, 6.30), (59.0, 5.10),
        (60.4, 3.60), (61.4, 2.45),
    ], copper, n_c)
    section(m, cx, cy, [(61.2, 2.30), (64.8, 2.30)], trim, 8, math.pi / 8.0)
    # Lantern openings.
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            m.block(cx + 2.15 * math.cos(a), cy + 2.15 * math.sin(a),
                    62.0, 0.30, 0.30, 2.1, mats["void"])
        for k in range(8):
            a = math.tau * k / 8
            m.beam((cx + 2.3 * math.cos(a), cy + 2.3 * math.sin(a), 61.2),
                   (cx + 2.3 * math.cos(a), cy + 2.3 * math.sin(a), 64.8),
                   0.24, trim)
    section(m, cx, cy, [(64.6, 2.55), (65.6, 2.10), (66.6, 1.05), (67.4, 0.30)],
            copper, n_c)
    # Meridian ribs over the copper onion.
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            prev = None
            for z, r in ((55.6, 6.45), (57.6, 6.30), (59.0, 5.10),
                         (60.4, 3.60), (61.3, 2.45)):
                p = (cx + ca * (r + 0.10), cy + sa * (r + 0.10), z)
                if prev:
                    m.beam(prev, p, 0.28, trim)
                prev = p
                if k % 2 == 0:
                    m.block(p[0], p[1], z - 0.13, 0.28, 0.28, 0.30, trim)
    section(m, cx, cy, [(67.2, 0.18), (68.3, 0.05)], gold, 6)


def _stepped_buttress(m, cx, cy, nx, ny, z_top, mats, lod, *, width=1.25, depth=1.7):
    """Stepped buttress against an axis-aligned wall (nx/ny gives the normal)."""
    stone = mats["stone_dark"]
    trim = mats["trim"]
    # Buried rear stage keeps the pier tied into the wall.
    if nx:
        x0, x1 = sorted((cx - nx * 0.35, cx + nx * depth))
        y0, y1 = cy - width / 2, cy + width / 2
    else:
        y0, y1 = sorted((cy - ny * 0.35, cy + ny * depth))
        x0, x1 = cx - width / 2, cx + width / 2
    _box(m, x0, x1, y0, y1, BASE, z_top - 7.0, stone)
    # Two weathered upper stages.
    if nx:
        xb = cx + nx * (depth - 0.55)
        x0, x1 = sorted((cx - nx * 0.30, xb))
    else:
        yb = cy + ny * (depth - 0.55)
        y0, y1 = sorted((cy - ny * 0.30, yb))
    _box(m, x0, x1, y0, y1, z_top - 7.0, z_top - 2.5, stone)
    if nx:
        x0, x1 = sorted((cx - nx * 0.25, cx + nx * 0.75))
    else:
        y0, y1 = sorted((cy - ny * 0.25, cy + ny * 0.75))
    _box(m, x0, x1, y0, y1, z_top - 2.5, z_top, trim)
    if lod == 0:
        # Sloped weatherings and a crocketed gablet.
        _box(m, x0 - 0.18, x1 + 0.18, y0 - 0.18, y1 + 0.18, z_top - 7.3, z_top - 6.8, trim)
        _box(m, x0 - 0.14, x1 + 0.14, y0 - 0.14, y1 + 0.14, z_top - 2.8, z_top - 2.35, trim)
        _pinnacle(m, 0.5 * (x0 + x1), 0.5 * (y0 + y1), z_top - 0.2,
                  0.72, 5.2 if z_top < 24.0 else 7.5, trim, lod)


def _plinth_ring(m, mats):
    """Projecting weathered plinth course at grade (0.30 m proud, no coplanar faces)."""
    trim = mats["trim"]
    pads = 0.30
    # West front + nave aisles + choir outer walls.
    for y0, y1 in ((-22.0, 22.0),):
        _box(m, -55.1, -40.5 + pads, y0 - pads, y1 + pads, BASE, 2.2, trim)
    _box(m, -41.0 + pads, 20.0 + pads, -21.5 - pads, 21.5 + pads, BASE, 2.2, trim)
    _box(m, 19.5 + pads, 46.5 + pads, -18.8 - pads, 18.8 + pads, BASE, 2.2, trim)
    _box(m, -30.4, -4.0, -30.5 - pads, -21.2 + pads, BASE, 2.2, trim)
    _box(m, -30.4, -4.0, 21.2 - pads, 34.0 + pads, BASE, 2.2, trim)
    # Porch foot.
    _box(m, -56.0 - pads, -54.5, -5.4 - pads, 5.3 + pads, BASE, 2.2, trim)


def build(m, lod):
    # Weathered Viennese Leithakalk limestone (warm grey-buff, soot-toned) plus
    # the cathedral's iconic multi-colour glazed roof tiles.
    mats = {
        "stone": material("StephansdomLimestone", (0.345, 0.315, 0.255), 0.90),
        "stone_dark": material("StephansdomSootStone", (0.225, 0.205, 0.165), 0.94),
        "trim": material("StephansdomCarvedStone", (0.425, 0.385, 0.310), 0.88),
        "tile_dark": material("StephansdomTileSlate", (0.115, 0.135, 0.125), 0.72),
        "tile_green": material("StephansdomTileGreen", (0.085, 0.300, 0.155), 0.62),
        "tile_gold": material("StephansdomTileGold", (0.620, 0.455, 0.105), 0.60),
        "tile_cream": material("StephansdomTileCream", (0.710, 0.670, 0.545), 0.68),
        "copper": material("StephansdomNorthCupola", (0.115, 0.300, 0.215), 0.50, metallic=0.38),
        "gold": material("StephansdomGoldCross", (0.760, 0.580, 0.180), 0.28, metallic=0.86),
        "void": material("StephansdomWindow", (0.040, 0.040, 0.050), 0.85, double_sided=True),
    }
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]

    # --- 1. Romanesque West Front (-X = -55.0 .. -40.5, y = -22.5 .. +22.5) ---
    _box(m, -54.8, -40.5, -22.0, 22.0, BASE, 24.5, stone)
    # Projecting Riesentor (Giant's Door) central west porch.
    _box(m, -56.0, -54.5, -5.4, 5.3, BASE, 15.0, trim)
    _fenestration(m, -56.0, 0.0, 0.4, 5.6, 11.6, -1, 0, void, trim, lod,
                  order=0.40, mullion=False)
    _fenestration(m, -54.8, 0.0, 16.0, 4.4, 7.2, -1, 0, void, trim, lod,
                  mullion=False)
    # Nested archivolts around the Giant's Door.
    if lod < 2:
        for order, dz in ((0.62, 0.0), (0.86, 0.8)):
            arc = _arch_u(3.3 + dz * 0.22, 6.8 + dz, 12.6 + dz, 6)
            for a, b in zip(arc, arc[1:]):
                m.beam((-56.0 - order, a[0], a[1]), (-56.0 - order, b[0], b[1]),
                       0.30, trim)
            for s in (-1, 1):
                m.beam((-56.0 - order, s * (3.3 + dz * 0.22), 0.4),
                       (-56.0 - order, s * (3.3 + dz * 0.22), 6.8 + dz),
                       0.30, trim)
        # Tympanum figures in five blind niches.
        for k in range(5):
            u = -2.6 + k * 1.3
            m.block(-55.6, u, 7.4, 0.55, 0.55, 1.9, trim)
            m.block(-55.55, u, 9.35, 0.70, 0.70, 0.55, trim)
    # Carved steps into the Giant's Door.
    for i, (dx, z) in enumerate(((0.0, 0.0), (0.55, 0.0), (1.10, 0.0))):
        _box(m, -57.5 + i * 0.4, -56.0, -5.2, 5.1, z, 0.42 + i * 0.32, trim)
    # Stepped Romanesque gable over the central bay + crocketed apex.
    gable_profile = [
        (-6.3, 24.3), (-6.3, 27.0), (-4.9, 27.0), (-4.9, 29.6),
        (-3.3, 29.6), (-3.3, 31.6), (0.0, 34.6),
        (3.3, 31.6), (3.3, 29.6), (4.9, 29.6), (4.9, 27.0),
        (6.3, 27.0), (6.3, 24.3),
    ]
    lo = [(-54.95, y, z) for y, z in gable_profile]
    hi = [(-52.6, y, z) for y, z in gable_profile]
    m.prism(lo, hi, trim)
    if lod == 0:
        for k, (y, z) in enumerate(gable_profile[1:-1]):
            m.block(-52.5, y, z - 0.15, 0.35, 0.42, 0.45, trim)
        _pinnacle(m, -53.7, 0.0, 34.2, 0.72, 4.6, trim, lod)
    # Blind arcade under the gable.
    if lod < 2:
        for k in range(5):
            y = -4.2 + k * 2.1
            _fenestration(m, -54.85, y, 18.0, 1.05, 4.5, -1, 0, void, trim, lod,
                          order=0.24, mullion=False)

    # Twin 65 m Romanesque Heidentuerme (Heathen Towers).
    for sgn in (-1, 1):
        ty = sgn * 14.8
        _box(m, -54.6, -42.5, ty - 5.2, ty + 5.2, 0.0, 44.5, stone)
        # Corner shafts and string courses.
        for sx in (-1, 1):
            for sy in (-1, 1):
                _box(m, -54.6 + (0 if sx < 0 else 12.1) - 0.4,
                     -54.6 + (0 if sx < 0 else 12.1) + 0.4,
                     ty + sy * 5.2 - 0.45, ty + sy * 5.2 + 0.45,
                     0.0, 43.8, dark_st)
        for z in (19.0, 30.0, 37.5, 43.6):
            _box(m, -54.9, -42.2, ty - 5.45, ty + 5.45, z, z + 0.55, trim)
        section(m, -48.5, ty, [(44.5, 4.5), (50.5, 4.2)], trim, 8, math.pi / 8.0)
        section(m, -48.5, ty, [(50.5, 4.35), (58.0, 2.2), (65.0, 0.12)],
                trim, 8, math.pi / 8.0)
        if lod < 2:
            _fenestration(m, -54.6, ty, 21.0, 2.2, 6.4, -1, 0, void, trim, lod,
                          mullion=False)
            _fenestration(m, -54.6, ty, 33.0, 2.0, 8.0, -1, 0, void, trim, lod,
                          mullion=False)
            for k in (0, 1, 2, 3):
                a = math.tau * k / 4 + math.pi / 4.0
                _pinnacle(m, -48.5 + 4.05 * math.cos(a), ty + 4.05 * math.sin(a),
                          44.0, 0.70, 5.6, trim, lod)
        if lod == 0:
            for z in (15.0, 25.0, 35.0, 42.0):
                for k in range(8):
                    a = math.tau * k / 8
                    m.block(-48.5 + 3.05 * math.cos(a), ty + 3.05 * math.sin(a),
                            z, 0.34, 0.34, 0.38, dark_st)

    # --- 2. Broad Three-Aisled Gothic Hall Nave (x = -41.0 .. +20.0, y = -22.5 .. +22.5) ---
    _box(m, -41.0, 20.0, -21.5, 21.5, BASE, 23.6, stone)
    _box(m, -30.4, -4.0, -30.5, -21.2, BASE, 15.5, stone)
    _box(m, -30.4, -4.0, 21.2, 34.0, BASE, 15.5, stone)
    _add_mosaic_gable_roof(m, -30.5, -4.0, -30.8, -21.0, 15.5, 21.8, mats, lod,
                           bands=4, waves=4)
    _add_mosaic_gable_roof(m, -30.5, -4.0, 21.0, 34.2, 15.5, 22.5, mats, lod,
                           bands=4, waves=4)
    # Chapel end walls: traceried windows, gables and corner pinnacles.
    for x_end, nx in ((-30.4, -1), (-4.0, 1)):
        for y0, y1 in ((-30.5, -21.2), (21.2, 34.0)):
            _fenestration(m, x_end, 0.5 * (y0 + y1), 4.8, 3.4, 9.4, nx, 0,
                          void, trim, lod, mullion=True, transom=True)
            if lod < 2:
                gx1 = x_end + nx * 1.0
                gy0, gy1 = y0 + 1.2, y1 - 1.2
                gyc = 0.5 * (gy0 + gy1)
                m.prism([(x_end, gy0, 15.2), (x_end, gy1, 15.2), (x_end, gyc, 20.6)],
                        [(gx1, gy0, 15.2), (gx1, gy1, 15.2), (gx1, gyc, 20.6)], trim)
                _pinnacle(m, x_end + nx * 0.55, gy0, 15.2, 0.55, 4.4, trim, lod)
                _pinnacle(m, x_end + nx * 0.55, gy1, 15.2, 0.55, 4.4, trim, lod)

    # Colossal 60.0 m steep glazed-tile nave roof with diamond chevrons.
    _add_mosaic_gable_roof(m, -42.0, 21.0, -21.8, 21.8, 23.6, 60.0, mats, lod,
                           bands=9, waves=10)
    # Ridge cresting.
    if lod < 2:
        for x in range(-40, 20, 4):
            m.block(x, 0.0, 59.7, 0.35, 0.55, 1.15, dark_st)

    # Four tall ornamented Gothic side gables along both nave flanks.
    for sgn in (-1, 1):
        yw = sgn * 21.6
        for gx in (-34.0, -21.5, -9.0, 14.0):
            hw = 5.4
            pts = [
                (gx - hw, yw, 23.4), (gx + hw, yw, 23.4), (gx, yw, 39.5),
                (gx - hw, yw - sgn * 2.2, 23.4), (gx + hw, yw - sgn * 2.2, 23.4),
                (gx, yw - sgn * 2.2, 39.5),
            ]
            m.add(pts, [(0, 1, 2) if sgn < 0 else (1, 0, 2),
                        (4, 3, 5) if sgn < 0 else (3, 4, 5),
                        (0, 2, 5, 3), (1, 4, 5, 2)], trim)
            if lod < 2:
                _pinnacle(m, gx, yw + sgn * 0.2, 39.2, 0.55, 4.2, trim, lod)
                _pinnacle(m, gx - hw, yw + sgn * 0.6, 23.4, 0.85, 11.5, trim, lod)
                _fenestration(m, gx, yw, 7.0, 3.6, 13.5, 0, sgn, void, trim, lod,
                              mullion=True, transom=True)
                for k in (-3.0, -1.5, 0.0, 1.5, 3.0):
                    m.block(gx + k, yw + sgn * 0.15,
                            26.5 + (1.0 - abs(k) / hw) * 10.0,
                            0.32, 0.32, 0.38, trim)

    # --- 3. Iconic 136.7 m South Tower ('Steffl') & 68.3 m North Tower ('Adlerturm') ---
    _build_steffl(m, 4.6, -28.0, mats, lod)
    _build_north_tower(m, 4.6, 28.0, mats, lod)

    # --- 4. Albertine Hall Choir (x = +19.5 .. +55.5, y = -18.8 .. +18.8) ---
    _box(m, 19.5, 46.5, -18.8, 18.8, BASE, 24.2, stone)
    m.prism(
        [(46.0, -7.2, BASE), (52.5, -6.2, BASE), (55.8, -2.8, BASE),
         (55.8, 2.8, BASE), (52.5, 6.2, BASE), (46.0, 7.2, BASE)],
        [(46.0, -7.2, 24.2), (52.5, -6.2, 24.2), (55.8, -2.8, 24.2),
         (55.8, 2.8, 24.2), (52.5, 6.2, 24.2), (46.0, 7.2, 24.2)],
        stone,
    )
    _box(m, 44.0, 51.7, -16.6, -6.8, BASE, 23.0, stone)
    _box(m, 44.0, 55.0, 6.8, 16.5, BASE, 23.0, stone)
    _add_mosaic_gable_roof(m, 19.5, 51.8, -19.0, 19.0, 24.2, 46.5, mats, lod,
                           hip_east=7.8, bands=6, waves=5)

    # Choir exterior stepped buttresses & tall traceried lancets.
    for bx in (26.0, 34.0, 41.5):
        _stepped_buttress(m, bx, -18.8, 0, -1, 23.6, mats, lod)
        _stepped_buttress(m, bx, 18.8, 0, 1, 23.6, mats, lod)
        if lod < 2:
            _fenestration(m, bx - 3.6, -18.8, 5.5, 3.2, 15.0, 0, -1, void, trim, lod,
                          mullion=True, transom=True)
            _fenestration(m, bx - 3.6, 18.8, 5.5, 3.2, 15.0, 0, 1, void, trim, lod,
                          mullion=True, transom=True)
    if lod < 2:
        _fenestration(m, 55.8, 0.0, 5.5, 3.4, 15.5, 1, 0, void, trim, lod,
                      mullion=True, transom=True)
        _fenestration(m, 52.2, 0.0, 12.0, 2.6, 9.5, 1, 0, void, trim, lod,
                      mullion=False)

    # Nave aisle and clerestory windows plus stepped buttresses.
    for sgn in (-1, 1):
        yw = sgn * 21.5
        for bx in (-37.0, -33.0, 1.0, 5.0, 9.0, 13.0, 17.0):
            _fenestration(m, bx, yw, 6.0, 2.8, 10.5, 0, sgn, void, trim, lod,
                          mullion=True)
        for bx in (-34.0, -26.0, -18.0, -10.0, -2.0, 6.0, 14.0):
            _fenestration(m, bx, yw, 17.2, 2.4, 5.2, 0, sgn, void, trim, lod,
                          mullion=False)
        for bx in (-38.0, -32.0, 2.0, 10.0, 18.0):
            _stepped_buttress(m, bx, yw, 0, sgn, 23.2, mats, lod, width=1.1, depth=1.3)
        # Chapel outer wall: stepped buttresses and traceried windows.
        for bx in (-28.0, -20.0, -12.0):
            yc = sgn * 30.5
            _stepped_buttress(m, bx, yc, 0, sgn, 15.2, mats, lod, width=1.0, depth=1.2)
            if lod < 2:
                _fenestration(m, bx + 3.8, yc, 5.0, 2.8, 8.5, 0, sgn, void, trim, lod,
                              mullion=True)

    _plinth_ring(m, mats)


export("vienna-stephansdom", SIZE, build, grade=(0.0, 0.0))
